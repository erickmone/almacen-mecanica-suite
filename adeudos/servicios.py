"""Reglas de los adeudos: registrar, saldar, cancelar y avisar."""

from django.db import transaction
from django.utils import timezone

from vales.models import DetalleVale, Vale

from .models import Adeudo


class ErrorAdeudo(Exception):
    """Algo que la persona debe corregir; el mensaje se le muestra tal cual."""


Estado = Adeudo.Estado


def registrar(adeudo, usuario):
    adeudo.creado_por = usuario
    adeudo.save()
    return adeudo


def crear_por_perdida(detalle, vale, usuario, perdidas, nota=""):
    """El adeudo de lo que se marcó como perdido al recibir un vale."""
    return registrar(
        Adeudo(
            alumno=vale.alumno, vale=vale, material=detalle.material,
            concepto=detalle.nombre_material, cantidad=perdidas,
            motivo=Adeudo.Motivo.PERDIDO, nota=nota.strip(),
        ),
        usuario,
    )


def _cerrar(adeudo, usuario, estado, nota):
    with transaction.atomic():
        adeudo = Adeudo.objects.select_for_update().get(pk=adeudo.pk)
        if not adeudo.pendiente:
            raise ErrorAdeudo(f"{adeudo.folio} ya está {adeudo.get_estado_display().lower()}.")
        adeudo.estado = estado
        adeudo.nota_cierre = nota.strip()
        adeudo.fecha_cierre = timezone.now()
        adeudo.cerrado_por = usuario
        adeudo.save()
    return adeudo


def saldar(adeudo, usuario, nota=""):
    return _cerrar(adeudo, usuario, Estado.SALDADO, nota)


def cancelar(adeudo, usuario, nota):
    if not nota.strip():
        raise ErrorAdeudo("Escribe por qué se cancela el adeudo.")
    return _cerrar(adeudo, usuario, Estado.CANCELADO, nota)


def sin_devolver(**filtros):
    """Renglones de vales con material prestado que aún no regresa.

    A cada uno le pone ``dias``: cuántos lleva prestado (0 si salió hoy).
    """
    hoy = timezone.localdate()
    detalles = (
        DetalleVale.objects.filter(vale__estado__in=Vale.ESTADOS_PRESTADOS, **filtros)
        .select_related("vale__alumno")
        .order_by("vale__fecha_entrega", "vale_id", "id")
    )
    lista = [d for d in detalles if d.cantidad_pendiente]
    for d in lista:
        entrega = d.vale.fecha_entrega
        d.dias = (hoy - timezone.localdate(entrega)).days if entrega else 0
    return lista


def alumnos_que_deben(alumnos):
    """De esos alumnos, los que tienen un adeudo o material de días anteriores.

    El material prestado hoy no cuenta: lo normal es que lo estén usando.
    """
    alumnos = list(alumnos)
    con_adeudo = set(
        Adeudo.objects.filter(alumno__in=alumnos, estado=Estado.PENDIENTE)
        .values_list("alumno_id", flat=True)
    )
    return con_adeudo | {
        d.vale.alumno_id for d in sin_devolver(vale__alumno__in=alumnos) if d.dias
    }
