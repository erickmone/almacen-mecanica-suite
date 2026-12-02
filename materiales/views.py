from django.contrib import messages
from django.shortcuts import (
    get_object_or_404,
    redirect,
    render,
)

from alumnos.models import Alumno

from .models import Material, SeccionMaterial


# ============================================================
# FUNCIONES AUXILIARES
# ============================================================

def obtener_cantidad_carrito(carrito):
    """
    Devuelve el número total de unidades solicitadas.
    """

    return sum(
        item.get("cantidad", 0)
        for item in carrito.values()
    )


def obtener_numero_materiales(carrito):
    """
    Devuelve cuántos tipos diferentes de material
    hay dentro de la solicitud.
    """

    return len(carrito)


# ============================================================
# PANTALLA DE SECCIONES
# ============================================================

def secciones(request):

    alumno_id = request.session.get("alumno_id")

    if not alumno_id:
        return redirect("alumnos:identificar")

    alumno = get_object_or_404(
        Alumno,
        id=alumno_id,
    )

    secciones_disponibles = (
        SeccionMaterial.objects
        .filter(activa=True)
        .order_by("orden", "nombre")
    )

    carrito = request.session.get(
        "carrito",
        {},
    )

    return render(
        request,
        "materiales/secciones.html",
        {
            "alumno": alumno,
            "secciones": secciones_disponibles,
            "cantidad_carrito":
                obtener_cantidad_carrito(carrito),
            "numero_materiales":
                obtener_numero_materiales(carrito),
        },
    )


# ============================================================
# DETALLE DE UNA SECCIÓN
# ============================================================

def detalle_seccion(request, slug):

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

    seccion = get_object_or_404(
        SeccionMaterial,
        slug=slug,
        activa=True,
    )

    materiales = list(
        seccion.materiales
        .filter(activo=True)
        .prefetch_related("componentes")
        .order_by("orden", "nombre")
    )

    carrito = request.session.get(
        "carrito",
        {},
    )

    # ========================================================
    # GUARDAR LA SELECCIÓN DE LA SECCIÓN
    # ========================================================

    if request.method == "POST":

        for material in materiales:

            material_id = str(material.id)

            seleccionado = (
                request.POST.get(
                    f"material_{material.id}"
                )
                is not None
            )

            if seleccionado:

                # Los kits siempre se solicitan
                # como una sola unidad.
                if material.tipo == Material.TIPO_KIT:

                    cantidad = 1

                else:

                    try:
                        cantidad = int(
                            request.POST.get(
                                f"cantidad_{material.id}",
                                1,
                            )
                        )

                    except (TypeError, ValueError):
                        cantidad = 1

                    cantidad = max(
                        1,
                        cantidad,
                    )

                carrito[material_id] = {
                    "cantidad": cantidad,
                }

            else:

                # Si previamente estaba seleccionado
                # y ahora fue desmarcado, lo quitamos.
                carrito.pop(
                    material_id,
                    None,
                )

        request.session["carrito"] = carrito
        request.session.modified = True

        messages.success(
            request,
            "Tu selección fue guardada correctamente.",
        )

        return redirect(
            "materiales:detalle_seccion",
            slug=seccion.slug,
        )

    # ========================================================
    # MARCAR VISUALMENTE LO QUE YA ESTÁ EN EL CARRITO
    # ========================================================

    for material in materiales:

        material_id = str(material.id)

        material.en_carrito = (
            material_id in carrito
        )

        if material.en_carrito:

            material.cantidad_carrito = (
                carrito[material_id]
                .get(
                    "cantidad",
                    1,
                )
            )

        else:

            material.cantidad_carrito = 1

    return render(
        request,
        "materiales/detalle_seccion.html",
        {
            "alumno": alumno,
            "seccion": seccion,
            "materiales": materiales,
            "cantidad_carrito":
                obtener_cantidad_carrito(carrito),
            "numero_materiales":
                obtener_numero_materiales(carrito),
        },
    )


# ============================================================
# MI SOLICITUD
# ============================================================

def solicitud(request):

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

    carrito = request.session.get(
        "carrito",
        {},
    )

    # ========================================================
    # DATOS TEMPORALES DE LA PRÁCTICA
    # ========================================================

    materia_actual = request.session.get(
        "materia_vale",
        "",
    )

    profesor_actual = request.session.get(
        "profesor_vale",
        "",
    )

    # ========================================================
    # RECUPERAR MATERIALES DEL CARRITO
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
        .order_by(
            "seccion__orden",
            "orden",
            "nombre",
        )
    )

    # ========================================================
    # GUARDAR CAMBIOS
    # ========================================================

    if request.method == "POST":

        # ----------------------------------------------------
        # Guardar materia temporalmente
        # ----------------------------------------------------

        materia_post = request.POST.get(
            "materia",
            "",
        ).strip()

        profesor_post = request.POST.get(
            "profesor_responsable",
            "",
        ).strip()

        if materia_post:

            request.session[
                "materia_vale"
            ] = materia_post

        if profesor_post:

            request.session[
                "profesor_vale"
            ] = profesor_post

        # ----------------------------------------------------
        # Actualizar cantidades o quitar materiales
        # ----------------------------------------------------

        for material in materiales:

            material_id = str(material.id)

            eliminar = (
                request.POST.get(
                    f"eliminar_{material.id}"
                )
                is not None
            )

            if eliminar:

                carrito.pop(
                    material_id,
                    None,
                )

                continue

            # Kit = siempre 1
            if material.tipo == Material.TIPO_KIT:

                cantidad = 1

            else:

                try:

                    cantidad = int(
                        request.POST.get(
                            f"cantidad_{material.id}",
                            carrito[
                                material_id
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
                    1,
                    cantidad,
                )

            if material_id in carrito:

                carrito[
                    material_id
                ]["cantidad"] = cantidad

        request.session[
            "carrito"
        ] = carrito

        request.session.modified = True

        messages.success(
            request,
            "Tu solicitud fue actualizada.",
        )

        return redirect(
            "materiales:solicitud"
        )

    # ========================================================
    # CANTIDAD DE CADA MATERIAL
    # ========================================================

    for material in materiales:

        material_id = str(material.id)

        if material_id in carrito:

            material.cantidad_solicitada = (
                carrito[
                    material_id
                ].get(
                    "cantidad",
                    1,
                )
            )

        else:

            material.cantidad_solicitada = 1

    # ========================================================
    # RENDER
    # ========================================================

    return render(
        request,
        "materiales/solicitud.html",
        {
            "alumno": alumno,
            "materiales": materiales,

            "cantidad_carrito":
                obtener_cantidad_carrito(carrito),

            "numero_materiales":
                obtener_numero_materiales(carrito),

            "materia_actual":
                request.session.get(
                    "materia_vale",
                    materia_actual,
                ),

            "profesor_actual":
                request.session.get(
                    "profesor_vale",
                    profesor_actual,
                ),
        },
    )