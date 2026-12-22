import logging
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

from almacen.servicios import ErrorAlmacen, cancelar as cancelar_vale
from avisos.servicios import avisar_vale_nuevo

from .models import DetalleVale, Vale
from .practica import leer_y_validar, limpiar_sesion

logger = logging.getLogger(__name__)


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

    practica = leer_y_validar(request)

    if practica.error:

        messages.error(
            request,
            practica.error,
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

            materia_catalogo=practica.materia,

            materia=practica.nombre_materia,

            profesor=practica.profesor,

            profesor_responsable=(
                practica.profesor.nombre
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
    # AVISO AL ALMACENISTA (Telegram)
    # Si falla, el vale ya quedó guardado; el fallo se ve en
    # Administración -> Historial de avisos.
    # ========================================================

    try:
        avisar_vale_nuevo(vale)
    except Exception:
        logger.exception("No se pudo preparar el aviso del vale %s", vale.pk)


    # ========================================================
    # LIMPIAR DATOS TEMPORALES
    # ========================================================

    request.session[
        "carrito"
    ] = {}


    limpiar_sesion(request)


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


    # Recién generado: se muestra el mensaje de "Tu vale fue generado".
    # Si el alumno vuelve después desde "Mis vales", se muestra su estado.

    recien_generado = (
        request.session.get("ultimo_vale_id") == vale.pk
        and vale.estado == Vale.Estado.PENDIENTE
    )


    return render(
        request,
        "vales/confirmacion.html",
        {
            "vale": vale,
            "total_unidades":
                total_unidades,
            "recien_generado":
                recien_generado,
        },
    )


# ============================================================
# MIS VALES (ALUMNO)
# ============================================================

def mis_vales(request):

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


    vales = (
        alumno.vales
        .prefetch_related("detalles")
        .order_by("-fecha_solicitud")
    )


    adeudo = [
        vale for vale in vales
        if vale.estado in Vale.ESTADOS_PRESTADOS
    ]


    return render(
        request,
        "vales/mis_vales.html",
        {
            "alumno": alumno,
            "vales": vales,
            "adeudo": adeudo,
            "por_reponer": alumno.adeudos.filter(
                estado="PENDIENTE"
            ).select_related("vale"),
        },
    )


@require_POST
def cancelar(request, pk):

    alumno_id = request.session.get(
        "alumno_id"
    )

    if not alumno_id:

        return redirect(
            "alumnos:identificar"
        )


    vale = get_object_or_404(
        Vale,
        pk=pk,
        alumno_id=alumno_id,
    )


    try:

        cancelar_vale(
            vale,
            por_alumno=True,
        )

        messages.success(
            request,
            f"Cancelaste el vale {vale.folio}.",
        )

    except ErrorAlmacen as error:

        messages.error(
            request,
            str(error),
        )


    return redirect(
        "vales:mis_vales"
    )