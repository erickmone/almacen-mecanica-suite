"""Reglas de las incidencias: abrir, dar seguimiento y avisar.

Las pantallas y el almacén llaman a estas funciones, así toda incidencia
queda con su historial sin importar de dónde venga.
"""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from avisos.servicios import avisar_incidencia
from personal.roles import ROLES_INCIDENCIAS

from .models import FotoIncidencia, Incidencia, Seguimiento


class ErrorIncidencia(Exception):
    """Algo que la persona debe corregir; el mensaje se le muestra tal cual."""


Estado = Incidencia.Estado
Origen = Incidencia.Origen
Prioridad = Incidencia.Prioridad


def nombre_usuario(usuario):
    if usuario is None:
        return "Sin asignar"
    return usuario.get_full_name() or usuario.username


def responsables():
    """Personas a las que se les puede asignar una incidencia."""
    return (
        get_user_model()
        .objects.filter(is_active=True)
        .filter(Q(is_superuser=True) | Q(groups__name__in=ROLES_INCIDENCIAS))
        .distinct()
        .order_by("first_name", "last_name", "username")
    )


def _avisar_si_es_alta(incidencia):
    # Se avisa hasta que todo quedó guardado. Con robust=True, un error al
    # avisar no afecta a quien está registrando la incidencia.
    if incidencia.prioridad == Prioridad.ALTA:
        transaction.on_commit(lambda: avisar_incidencia(incidencia), robust=True)


def _guardar_fotos(seguimiento, fotos):
    """``fotos`` son las que regresa ``fotos.preparar``."""
    guardadas = []
    try:
        for lista in fotos:
            foto = FotoIncidencia(seguimiento=seguimiento)
            guardadas.append(foto)
            foto.imagen.save("foto.jpg", lista.imagen, save=False)
            foto.miniatura.save("miniatura.jpg", lista.miniatura, save=False)
            foto.save()
    except Exception:
        # La base deshace sus cambios sola; los archivos no.
        for foto in guardadas:
            for archivo in (foto.imagen, foto.miniatura):
                if archivo:
                    archivo.delete(save=False)
        raise


def abrir(incidencia, usuario, fotos=()):
    """Guarda una incidencia nueva, con sus fotos, y anota quién la abrió."""
    incidencia.creado_por = usuario
    if incidencia.vale:
        incidencia.alumno = incidencia.vale.alumno
        incidencia.maquina = incidencia.maquina or incidencia.vale.maquina
    with transaction.atomic():
        incidencia.save()
        apertura = Seguimiento.objects.create(
            incidencia=incidencia, usuario=usuario, cambios="Incidencia abierta",
        )
        _guardar_fotos(apertura, fotos)
        _avisar_si_es_alta(incidencia)
    return incidencia


def abrir_por_devolucion(detalle, vale, usuario, danadas=0, perdidas=0, nota=""):
    """Abre las incidencias de un material que no regresó bien.

    Una por lo dañado y otra por lo perdido. Regresa las que se abrieron.
    """
    abiertas = []
    for cantidad, origen, palabra in (
        (danadas, Origen.DANADO, "dañado"),
        (perdidas, Origen.PERDIDO, "perdido"),
    ):
        if not cantidad:
            continue
        unidades = "1 unidad" if cantidad == 1 else f"{cantidad} unidades"
        descripcion = (
            f"Material {palabra}: {detalle.nombre_material} ({unidades}), "
            f"al recibir el vale {vale.folio}."
        )
        if nota.strip():
            descripcion += f"\nNota del almacén: {nota.strip()}"
        abiertas.append(abrir(
            Incidencia(
                descripcion=descripcion,
                origen=origen,
                material=detalle.material,
                vale=vale,
            ),
            usuario,
        ))
    return abiertas


def dar_seguimiento(incidencia, usuario, estado, prioridad, asignado_a, comentario="", fotos=()):
    """Aplica los cambios y deja un renglón en el historial."""
    comentario = comentario.strip()
    with transaction.atomic():
        incidencia = Incidencia.objects.select_for_update().get(pk=incidencia.pk)
        cambios = []

        if estado != incidencia.estado:
            cambios.append(
                f"Estado: {incidencia.get_estado_display()} → {Estado(estado).label}"
            )
            incidencia.estado = estado
            incidencia.fecha_resolucion = (
                timezone.now() if estado == Estado.CERRADO else None
            )

        sube_a_alta = False
        if prioridad != incidencia.prioridad:
            cambios.append(
                f"Prioridad: {incidencia.get_prioridad_display()} → {Prioridad(prioridad).label}"
            )
            incidencia.prioridad = prioridad
            sube_a_alta = prioridad == Prioridad.ALTA

        if asignado_a != incidencia.asignado_a:
            cambios.append(
                f"Asignado a: {nombre_usuario(incidencia.asignado_a)} → {nombre_usuario(asignado_a)}"
            )
            incidencia.asignado_a = asignado_a

        if not cambios and not comentario and not fotos:
            raise ErrorIncidencia("Escribe un comentario, agrega una foto o cambia algún dato antes de guardar.")

        incidencia.save()
        seguimiento = Seguimiento.objects.create(
            incidencia=incidencia,
            usuario=usuario,
            cambios="\n".join(cambios),
            comentario=comentario,
        )
        _guardar_fotos(seguimiento, fotos)
        if sube_a_alta and incidencia.estado != Estado.CERRADO:
            _avisar_si_es_alta(incidencia)
    return incidencia
