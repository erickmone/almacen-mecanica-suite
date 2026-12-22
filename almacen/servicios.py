"""Reglas del almacén: atender vales y mover el inventario.

Las pantallas llaman a estas funciones; aquí está toda la lógica para que
se pueda probar sin pasar por formularios. Cada función trabaja dentro de
una transacción: si algo falla, no se guarda nada a medias.
"""

from django.db import transaction
from django.utils import timezone

from adeudos.servicios import crear_por_perdida
from incidencias.servicios import abrir_por_devolucion
from maquinas.servicios import (
    ErrorMaquina,
    anotar_horas_de_vale,
    leer_horas,
    usar_en_clase,
    usar_hasta_devolver,
)
from materiales.models import Material
from vales.models import DetalleVale, Vale

from .models import MovimientoInventario


class ErrorAlmacen(Exception):
    """Algo que el almacenista debe corregir; el mensaje se le muestra tal cual."""


Tipo = MovimientoInventario.Tipo

# Cómo cambia cada tipo de movimiento la existencia.
_SIGNO = {
    Tipo.ENTRADA: +1,
    Tipo.DEVOLUCION: +1,
    Tipo.SALIDA: -1,
    Tipo.CONSUMO: -1,
    Tipo.BAJA: -1,
    Tipo.DANO_PERDIDA: 0,  # Ya habían salido con el préstamo.
}

# Movimientos que vienen de un vale: si el material aún no tiene conteo,
# no se registran (no hay existencia que mover).
_DE_VALE = {Tipo.SALIDA, Tipo.DEVOLUCION, Tipo.CONSUMO, Tipo.DANO_PERDIDA}


# =================================================================
# INVENTARIO
# =================================================================

def registrar_movimiento(material, tipo, cantidad, usuario=None, vale=None, nota=""):
    """Registra un movimiento y actualiza la existencia del material.

    En un AJUSTE, ``cantidad`` es lo que se contó físicamente y la
    existencia queda igual a ese número.
    """
    try:
        cantidad = int(cantidad)
    except (TypeError, ValueError):
        raise ErrorAlmacen("La cantidad debe ser un número entero.")

    if cantidad < 0 or (cantidad == 0 and tipo != Tipo.AJUSTE):
        raise ErrorAlmacen("La cantidad debe ser mayor que cero.")

    with transaction.atomic():
        material = Material.objects.select_for_update().get(pk=material.pk)
        anterior = material.existencia

        if anterior is None:
            if tipo in _DE_VALE:
                return None
            if tipo == Tipo.BAJA:
                raise ErrorAlmacen(
                    f"«{material.nombre}» aún no tiene conteo. Registra primero un ajuste por conteo o una entrada."
                )
            base = 0
        else:
            base = anterior

        if tipo == Tipo.AJUSTE:
            nueva = cantidad
        else:
            nueva = base + _SIGNO[tipo] * cantidad

        if nueva < 0:
            raise ErrorAlmacen(
                f"Solo hay {base} de «{material.nombre}» en el almacén."
            )

        material.existencia = nueva
        material.save(update_fields=["existencia"])

        return MovimientoInventario.objects.create(
            material=material,
            tipo=tipo,
            cantidad=cantidad,
            existencia_anterior=anterior,
            existencia_nueva=nueva,
            vale=vale,
            usuario=usuario,
            nota=nota[:250],
        )


# =================================================================
# VALES
# =================================================================

def _bloquear(vale):
    return Vale.objects.select_for_update().get(pk=vale.pk)


def _agregar_observacion(vale, texto):
    texto = texto.strip()
    if not texto:
        return
    marca = timezone.localtime().strftime("%d/%m/%Y %H:%M")
    vale.observaciones = (
        f"{vale.observaciones}\n[{marca}] {texto}".strip()
    )


def preparar(vale, usuario):
    with transaction.atomic():
        vale = _bloquear(vale)
        if not vale.puede_prepararse:
            raise ErrorAlmacen(
                f"El vale {vale.folio} está {vale.get_estado_display().lower()}; solo se preparan vales pendientes."
            )
        vale.estado = Vale.Estado.PREPARADO
        vale.fecha_preparado = timezone.now()
        vale.preparado_por = usuario
        vale.save()
        return vale


def cancelar(vale, usuario=None, motivo="", por_alumno=False):
    with transaction.atomic():
        vale = _bloquear(vale)
        if por_alumno and vale.estado != Vale.Estado.PENDIENTE:
            raise ErrorAlmacen(
                "El almacén ya está preparando tu vale. Pide la cancelación en ventanilla."
            )
        if not vale.puede_cancelarse:
            raise ErrorAlmacen(
                f"El vale {vale.folio} ya fue entregado; no se puede cancelar."
            )
        quien = "el alumno" if por_alumno else (
            usuario.get_full_name() or usuario.username if usuario else "el personal"
        )
        _agregar_observacion(
            vale, f"Cancelado por {quien}." + (f" Motivo: {motivo.strip()}" if motivo.strip() else "")
        )
        vale.estado = Vale.Estado.CANCELADO
        vale.fecha_cierre = timezone.now()
        vale.save()
        return vale


def entregar(vale, usuario, cantidades, maquina=None, observaciones=""):
    """Entrega el material al alumno.

    ``cantidades`` es ``{id_detalle: unidades_entregadas}``. Se puede
    entregar menos de lo pedido (0 = no se entregó ese material).
    """
    with transaction.atomic():
        vale = _bloquear(vale)
        if not vale.puede_entregarse:
            raise ErrorAlmacen(
                f"El vale {vale.folio} está {vale.get_estado_display().lower()}; no se puede entregar."
            )

        if maquina is not None and not maquina.disponible:
            raise ErrorAlmacen(
                f"{maquina} está {maquina.get_estado_display().lower()}; elige otra máquina."
            )

        detalles = list(vale.detalles.select_related("material"))
        total = 0
        for detalle in detalles:
            try:
                unidades = int(cantidades.get(detalle.pk, detalle.cantidad_solicitada))
            except (TypeError, ValueError):
                raise ErrorAlmacen(f"Cantidad no válida para «{detalle.nombre_material}».")
            if unidades < 0 or unidades > detalle.cantidad_solicitada:
                raise ErrorAlmacen(
                    f"«{detalle.nombre_material}»: puedes entregar de 0 a {detalle.cantidad_solicitada}."
                )
            detalle.cantidad_entregada = unidades
            total += unidades

        if total == 0:
            raise ErrorAlmacen(
                "No se entregó ningún material. Si el vale no se va a atender, cancélalo."
            )

        for detalle in detalles:
            material = detalle.material
            detalle.consumible = material.consumible
            if detalle.cantidad_entregada:
                registrar_movimiento(
                    material,
                    Tipo.CONSUMO if material.consumible else Tipo.SALIDA,
                    detalle.cantidad_entregada,
                    usuario=usuario,
                    vale=vale,
                )
                detalle.estado = DetalleVale.Estado.ENTREGADO
            detalle.save()

        ahora = timezone.now()
        vale.maquina = maquina
        vale.entregado_por = usuario
        vale.fecha_entrega = ahora
        _agregar_observacion(vale, observaciones)

        if any(d.cantidad_pendiente for d in detalles):
            vale.estado = Vale.Estado.ENTREGADO
        else:
            # Todo lo entregado era consumible: no hay nada que devolver.
            vale.estado = Vale.Estado.DEVUELTO
            vale.fecha_cierre = ahora
        vale.save()
        vale.uso_maquina = usar_en_clase(vale, usuario) if maquina else None
        return vale


def _registrar_uso(vale, usuario, horas_maquina):
    if vale.maquina is None:
        return None
    try:
        horas = leer_horas(horas_maquina)
        if horas is None:
            return usar_hasta_devolver(vale, usuario)
        return anotar_horas_de_vale(vale, horas, usuario)
    except ErrorMaquina as e:
        raise ErrorAlmacen(str(e))


def recibir(vale, usuario, devoluciones, observaciones="", horas_maquina=None):
    """Recibe material de regreso.

    ``devoluciones`` es ``{id_detalle: (buenas, dañadas, perdidas)}``.
    Se puede recibir por partes; el vale se cierra cuando ya no queda
    nada pendiente. Lo dañado o perdido abre incidencias y lo perdido crea un
    adeudo del alumno. Quedan en ``vale.incidencias_abiertas`` y
    ``vale.adeudos_creados`` para mostrarlos en la pantalla.

    ``horas_maquina`` son las horas que escribió el almacenista. Vacío deja las
    de la clase o calcula el tiempo desde la entrega.
    """
    with transaction.atomic():
        vale = _bloquear(vale)
        if not vale.puede_recibirse:
            raise ErrorAlmacen(
                f"El vale {vale.folio} está {vale.get_estado_display().lower()}; no hay material por recibir."
            )

        detalles = list(vale.detalles.select_related("material"))
        recibido = 0
        cambios = []
        for detalle in detalles:
            buenas, danadas, perdidas = devoluciones.get(detalle.pk, (0, 0, 0))
            try:
                buenas, danadas, perdidas = int(buenas or 0), int(danadas or 0), int(perdidas or 0)
            except (TypeError, ValueError):
                raise ErrorAlmacen(f"Cantidad no válida para «{detalle.nombre_material}».")
            if min(buenas, danadas, perdidas) < 0:
                raise ErrorAlmacen(f"«{detalle.nombre_material}»: las cantidades no pueden ser negativas.")
            suma = buenas + danadas + perdidas
            if suma > detalle.cantidad_pendiente:
                raise ErrorAlmacen(
                    f"«{detalle.nombre_material}»: solo quedan {detalle.cantidad_pendiente} por devolver."
                )
            if suma:
                cambios.append((detalle, buenas, danadas, perdidas))
                recibido += suma

        if recibido == 0:
            raise ErrorAlmacen("Indica cuántas unidades se reciben.")

        abiertas, adeudos = [], []
        for detalle, buenas, danadas, perdidas in cambios:
            if buenas:
                registrar_movimiento(
                    detalle.material, Tipo.DEVOLUCION, buenas, usuario=usuario, vale=vale
                )
            if danadas:
                registrar_movimiento(
                    detalle.material, Tipo.DANO_PERDIDA, danadas, usuario=usuario, vale=vale,
                    nota="Dañado",
                )
            if perdidas:
                registrar_movimiento(
                    detalle.material, Tipo.DANO_PERDIDA, perdidas, usuario=usuario, vale=vale,
                    nota="Perdido",
                )
                adeudos.append(crear_por_perdida(detalle, vale, usuario, perdidas, observaciones))
            abiertas += abrir_por_devolucion(
                detalle, vale, usuario,
                danadas=danadas, perdidas=perdidas, nota=observaciones,
            )
            detalle.cantidad_devuelta += buenas
            detalle.cantidad_danada += danadas
            detalle.cantidad_perdida += perdidas
            if detalle.cantidad_pendiente == 0:
                if detalle.cantidad_perdida:
                    detalle.estado = DetalleVale.Estado.PERDIDO
                elif detalle.cantidad_danada:
                    detalle.estado = DetalleVale.Estado.DANADO
                else:
                    detalle.estado = DetalleVale.Estado.DEVUELTO
            detalle.save()

        vale.recibido_por = usuario
        _agregar_observacion(vale, observaciones)
        if any(d.cantidad_pendiente for d in detalles):
            vale.estado = Vale.Estado.DEVOLUCION_PARCIAL
        else:
            vale.estado = Vale.Estado.DEVUELTO
            vale.fecha_cierre = timezone.now()
        vale.save()
        vale.incidencias_abiertas = abiertas
        vale.adeudos_creados = adeudos
        vale.uso_maquina = _registrar_uso(vale, usuario, horas_maquina)
        return vale
