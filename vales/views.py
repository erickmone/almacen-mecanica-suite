from datetime import time, timedelta

from django.contrib import messages
from django.db import transaction
from django.shortcuts import (
    get_object_or_404,
    redirect,
    render,
)
from django.utils import timezone
from django.views.decorators.http import require_POST

from alumnos.models import Alumno
from materiales.models import Material

from .models import DetalleVale, Vale


# ============================================================
# GENERAR VALE
# ============================================================

@require_POST
def generar(request):

    # ========================================================
    # IDENTIFICAR ALUMNO
    # ========================================================

    alumno_id = request.session.get(
        "alumno_id"
    )

    if not alumno_id:

        return redirect(
            "alumnos:identificar"
        )

    alumno = get_object_or_404(
        Alumno,
        id=alumno_id,
    )


    # ========================================================
    # OBTENER CARRITO
    # ========================================================

    carrito = request.session.get(
        "carrito",
        {},
    )

    if not carrito:

        messages.error(
            request,
            "Tu solicitud está vacía.",
        )

        return redirect(
            "materiales:solicitud"
        )


    # ========================================================
    # MATERIA Y PROFESOR
    # ========================================================

    materia = request.POST.get(
        "materia",
        "",
    ).strip()

    profesor_responsable = request.POST.get(
        "profesor_responsable",
        "",
    ).strip()


    # Si vienen del formulario, los guardamos
    # también temporalmente en la sesión.

    if materia:

        request.session[
            "materia_vale"
        ] = materia


    if profesor_responsable:

        request.session[
            "profesor_vale"
        ] = profesor_responsable


    # Si por alguna razón no llegaron en el POST,
    # intentamos recuperarlos de la sesión.

    if not materia:

        materia = request.session.get(
            "materia_vale",
            "",
        )


    if not profesor_responsable:

        profesor_responsable = (
            request.session.get(
                "profesor_vale",
                "",
            )
        )


    # ========================================================
    # VALIDAR MATERIA
    # ========================================================

    if not materia:

        messages.error(
            request,
            "Debes indicar la materia.",
        )

        return redirect(
            "materiales:solicitud"
        )


    # ========================================================
    # VALIDAR PROFESOR
    # ========================================================

    profesores_validos = {
        valor
        for valor, etiqueta
        in Vale.ProfesorResponsable.choices
    }


    if (
        profesor_responsable
        not in profesores_validos
    ):

        messages.error(
            request,
            "Selecciona un profesor responsable válido.",
        )

        return redirect(
            "materiales:solicitud"
        )


    # ========================================================
    # HORA LOCAL DE CIUDAD DE MÉXICO
    # ========================================================

    ahora = timezone.localtime()


    # ========================================================
    # HORARIO DE RECEPCIÓN
    #
    # 00:00:00 - 20:00:00  -> permitido
    # Después de 20:00:00 -> bloqueado
    # ========================================================

    hora_corte = time(
        hour=20,
        minute=0,
        second=0,
    )


    if ahora.time() > hora_corte:

        messages.error(
            request,
            (
                "El horario de recepción de vales "
                "ha finalizado. "
                "Los vales se reciben de "
                "00:00 a 20:00 hrs."
            ),
        )

        return redirect(
            "materiales:solicitud"
        )


    # ========================================================
    # FECHA PROGRAMADA DE ENTREGA
    #
    # Por ahora:
    # día calendario siguiente.
    # ========================================================

    fecha_entrega_programada = (
        ahora.date()
        + timedelta(days=1)
    )


    # ========================================================
    # RECUPERAR MATERIALES
    # ========================================================

    ids_materiales = []

    for material_id in carrito.keys():

        try:

            ids_materiales.append(
                int(material_id)
            )

        except (TypeError, ValueError):
            pass


    materiales = list(
        Material.objects
        .filter(
            id__in=ids_materiales,
            activo=True,
        )
        .select_related("seccion")
        .prefetch_related("componentes")
    )


    # ========================================================
    # ACTUALIZAR CANTIDADES CON LOS DATOS ACTUALES
    # DEL FORMULARIO
    # ========================================================

    for material in materiales:

        clave = str(material.id)

        # ----------------------------------------------------
        # QUITAR
        # ----------------------------------------------------

        eliminar = (
            request.POST.get(
                f"eliminar_{material.id}"
            )
            is not None
        )


        if eliminar:

            carrito.pop(
                clave,
                None,
            )

            continue


        # ----------------------------------------------------
        # CANTIDAD
        # ----------------------------------------------------

        if material.tipo == Material.TIPO_KIT:

            cantidad = 1

        else:

            try:

                cantidad = int(
                    request.POST.get(
                        f"cantidad_{material.id}",
                        carrito[
                            clave
                        ].get(
                            "cantidad",
                            1,
                        ),
                    )
                )

            except (
                TypeError,
                ValueError,
                KeyError,
            ):

                cantidad = 1


            cantidad = max(
                cantidad,
                1,
            )


        if clave in carrito:

            carrito[
                clave
            ]["cantidad"] = cantidad


    request.session[
        "carrito"
    ] = carrito

    request.session.modified = True


    # ========================================================
    # VERIFICAR QUE SIGA HABIENDO MATERIALES
    # ========================================================

    if not carrito:

        messages.error(
            request,
            "No quedaron materiales en la solicitud.",
        )

        return redirect(
            "materiales:solicitud"
        )


    # ========================================================
    # RECUPERAR LISTA FINAL
    # ========================================================

    ids_finales = []

    for material_id in carrito.keys():

        try:

            ids_finales.append(
                int(material_id)
            )

        except (TypeError, ValueError):
            pass


    materiales_finales = list(
        Material.objects
        .filter(
            id__in=ids_finales,
            activo=True,
        )
        .select_related("seccion")
        .prefetch_related("componentes")
        .order_by(
            "seccion__orden",
            "orden",
            "nombre",
        )
    )


    if not materiales_finales:

        messages.error(
            request,
            "No fue posible encontrar los materiales seleccionados.",
        )

        return redirect(
            "materiales:solicitud"
        )


    # ========================================================
    # GENERAR VALE PERMANENTE
    # ========================================================

    with transaction.atomic():


        vale = Vale.objects.create(

            alumno=alumno,

            materia=materia,

            profesor_responsable=(
                profesor_responsable
            ),

            fecha_entrega_programada=(
                fecha_entrega_programada
            ),
        )


        # ----------------------------------------------------
        # CREAR DETALLE DE CADA MATERIAL
        # ----------------------------------------------------

        for material in materiales_finales:


            clave = str(material.id)


            cantidad = carrito[
                clave
            ].get(
                "cantidad",
                1,
            )


            # ------------------------------------------------
            # COPIA HISTÓRICA DEL KIT
            # ------------------------------------------------

            contenido_kit = []


            if material.tipo == Material.TIPO_KIT:

                contenido_kit = [

                    {
                        "nombre":
                            componente.nombre,

                        "cantidad":
                            componente.cantidad,
                    }

                    for componente
                    in material.componentes.all()

                ]


            # ------------------------------------------------
            # DETALLE DEL VALE
            # ------------------------------------------------

            DetalleVale.objects.create(

                vale=vale,

                material=material,

                nombre_material=(
                    material.nombre
                ),

                nombre_seccion=(
                    material.seccion.nombre
                ),

                color_seccion=(
                    material.seccion.color_fondo
                ),

                tipo_material=(
                    material.tipo
                ),

                cantidad_solicitada=(
                    cantidad
                ),

                contenido_kit=(
                    contenido_kit
                ),
            )


    # ========================================================
    # LIMPIAR DATOS TEMPORALES
    # ========================================================

    request.session[
        "carrito"
    ] = {}


    request.session.pop(
        "materia_vale",
        None,
    )


    request.session.pop(
        "profesor_vale",
        None,
    )


    request.session[
        "ultimo_vale_id"
    ] = vale.id


    request.session.modified = True


    # ========================================================
    # CONFIRMACIÓN
    # ========================================================

    return redirect(
        "vales:confirmacion",
        pk=vale.pk,
    )


# ============================================================
# PANTALLA DE CONFIRMACIÓN
# ============================================================

def confirmacion(request, pk):

    alumno_id = request.session.get(
        "alumno_id"
    )

    if not alumno_id:

        return redirect(
            "alumnos:identificar"
        )


    vale = get_object_or_404(

        Vale.objects
        .select_related(
            "alumno"
        )
        .prefetch_related(
            "detalles"
        ),

        pk=pk,

        alumno_id=alumno_id,
    )


    total_unidades = sum(

        detalle.cantidad_solicitada

        for detalle
        in vale.detalles.all()

    )


    return render(
        request,
        "vales/confirmacion.html",
        {
            "vale": vale,
            "total_unidades":
                total_unidades,
        },
    )