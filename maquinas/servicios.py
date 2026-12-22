"""Reglas de las máquinas: horas de uso, relojes, mantenimiento y checklists.

Las pantallas y el almacén llaman a estas funciones; así toda hora anotada
mueve los relojes y todo punto en MAL llega a las incidencias.
"""

from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from avisos.servicios import avisar_mantenimiento
from horarios.servicios import clase_en_curso
from incidencias import servicios as incidencias
from incidencias.models import Incidencia

from .models import (
    CambioEstado,
    Checklist,
    Mantenimiento,
    Maquina,
    PuntoChecklist,
    RelojMantenimiento,
    RespuestaChecklist,
    UsoMaquina,
)


class ErrorMaquina(Exception):
    """Algo que la persona debe corregir; el mensaje se le muestra tal cual."""


Origen = UsoMaquina.Origen
Resultado = RespuestaChecklist.Resultado

MAXIMO_HORAS = 24


# =================================================================
# HORAS DE USO
# =================================================================

def leer_horas(valor):
    """Convierte lo escrito en horas. Regresa None si se dejó vacío."""
    texto = str(valor if valor is not None else "").strip().replace(",", ".")
    if not texto:
        return None
    try:
        horas = Decimal(texto)
        if not 0 <= horas <= MAXIMO_HORAS:
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ErrorMaquina(f"Las horas de uso van de 0 a {MAXIMO_HORAS}. Ejemplo: 1.5.")
    return _redondear(horas)


def _redondear(horas):
    return Decimal(horas).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _horas_sin_repetir(maquina, inicio, fin):
    """Horas entre ``inicio`` y ``fin`` que otro uso de la máquina no cubre ya.

    Así, dos alumnos que comparten la máquina no suman el doble.
    """
    ocupados = (
        maquina.usos.filter(anulado=False, inicio__lt=fin, fin__gt=inicio)
        .order_by("inicio")
        .values_list("inicio", "fin")
    )
    segundos, desde = 0, inicio
    for otro_inicio, otro_fin in ocupados:
        if otro_inicio > desde:
            segundos += (otro_inicio - desde).total_seconds()
        desde = max(desde, otro_fin)
    if fin > desde:
        segundos += (fin - desde).total_seconds()
    return _redondear(Decimal(segundos) / 3600)


def uso_de(vale):
    return vale.usos_maquina.select_related("maquina", "clase").first()


def _guardar_uso(uso, vale=None):
    uso.save()
    if vale:
        uso.vales.add(vale)
    _revisar_al_guardar(uso.maquina)
    return uso


def usar_en_clase(vale, usuario):
    """Al entregar: anota las horas de la clase del vale, si está en el horario.

    Regresa el uso, o None si el vale no coincide con ninguna clase.
    """
    clase = clase_en_curso(vale, vale.fecha_entrega)
    if clase is None:
        return None
    fecha = timezone.localdate(vale.fecha_entrega)
    uso = UsoMaquina.objects.filter(maquina=vale.maquina, clase=clase, fecha=fecha).first()
    if uso:
        uso.vales.add(vale)
        return uso
    inicio = timezone.make_aware(datetime.combine(fecha, clase.hora_inicio))
    fin = timezone.make_aware(datetime.combine(fecha, clase.hora_fin))
    return _guardar_uso(
        UsoMaquina(
            maquina=vale.maquina, clase=clase, fecha=fecha, inicio=inicio, fin=fin,
            horas=_horas_sin_repetir(vale.maquina, inicio, fin),
            origen=Origen.CLASE, registrado_por=usuario,
        ),
        vale,
    )


def usar_hasta_devolver(vale, usuario):
    """Al recibir: anota el tiempo desde la entrega, si aún no hay horas.

    Si el material regresa otro día no se puede saber cuánto trabajó la
    máquina; regresa None para que alguien anote las horas.
    """
    uso = uso_de(vale)
    if uso:
        return uso
    ahora = timezone.now()
    fecha = timezone.localdate(vale.fecha_entrega)
    if fecha != timezone.localdate(ahora):
        return None
    return _guardar_uso(
        UsoMaquina(
            maquina=vale.maquina, fecha=fecha, inicio=vale.fecha_entrega, fin=ahora,
            horas=_horas_sin_repetir(vale.maquina, vale.fecha_entrega, ahora),
            origen=Origen.VALE, registrado_por=usuario,
        ),
        vale,
    )


def corregir_uso(uso, horas, usuario):
    """Cambia las horas de un uso. Vuelve a contar si estaba anulado."""
    if horas is None:
        raise ErrorMaquina("Escribe las horas de uso.")
    uso.horas = horas
    uso.corregido = True
    uso.anulado = False
    uso.registrado_por = usuario
    return _guardar_uso(uso)


def anotar_horas_de_vale(vale, horas, usuario):
    """Corrige las horas del vale, o las anota si todavía no tenía."""
    if vale.maquina is None or vale.fecha_entrega is None:
        raise ErrorMaquina("Este vale no tiene máquina asignada.")
    uso = uso_de(vale)
    if uso:
        return corregir_uso(uso, horas, usuario)
    if horas is None:
        raise ErrorMaquina("Escribe las horas de uso.")
    return _guardar_uso(
        UsoMaquina(
            maquina=vale.maquina, fecha=timezone.localdate(vale.fecha_entrega),
            fin=vale.fecha_entrega, horas=horas, corregido=True,
            origen=Origen.VALE, registrado_por=usuario,
        ),
        vale,
    )


def momento_de(fecha):
    """Hoy es ahora; un día pasado cuenta completo."""
    if fecha == timezone.localdate():
        return timezone.now()
    return timezone.make_aware(datetime.combine(fecha, time(23, 59, 59)))


def anotar_uso_a_mano(maquina, fecha, horas, usuario, nota=""):
    if horas is None:
        raise ErrorMaquina("Escribe las horas de uso.")
    if fecha is None or fecha > timezone.localdate():
        raise ErrorMaquina("Elige la fecha del uso; no puede ser futura.")
    return _guardar_uso(UsoMaquina(
        maquina=maquina, fecha=fecha, fin=momento_de(fecha), horas=horas,
        origen=Origen.MANUAL, nota=nota.strip()[:200], registrado_por=usuario,
    ))


def anular_por_clase(clase, fecha, anular):
    """Una clase que no se dio no suma horas, salvo las escritas a mano."""
    usos = UsoMaquina.objects.filter(clase=clase, fecha=fecha, corregido=False)
    maquinas = list(Maquina.objects.filter(pk__in=usos.values("maquina")))
    usos.update(anulado=anular)
    for maquina in maquinas:
        _revisar_al_guardar(maquina)


# =================================================================
# RELOJES
# =================================================================

def relojes_por_urgencia(**filtros):
    relojes = RelojMantenimiento.objects.con_horas().en_marcha().filter(**filtros)
    return sorted(relojes, key=lambda r: -r.avance)


def _revisar_al_guardar(maquina):
    # Se avisa hasta que todo quedó guardado. Con robust=True, un error al
    # avisar no afecta a quien está registrando.
    transaction.on_commit(lambda: revisar_relojes(maquina), robust=True)


def revisar_relojes(maquina=None, en_segundo_plano=True):
    """Avisa de los relojes que llegaron al 90 % o vencieron, una vez cada uno.

    Regresa los relojes de los que se avisó.
    """
    filtros = {"maquina": maquina} if maquina else {}
    pendientes = []
    for reloj in relojes_por_urgencia(**filtros):
        if reloj.nivel > reloj.avisado:
            pendientes.append(reloj)
        elif reloj.nivel < reloj.avisado:
            # Se corrigieron horas o el intervalo: podrá avisar otra vez.
            _marcar_avisado([reloj])
    if pendientes:
        # Se marca solo si el mensaje llegó; si no, se reintenta en la
        # siguiente revisión (a más tardar, con el resumen de las 20:00).
        avisar_mantenimiento(
            pendientes, lambda: _marcar_avisado(pendientes), en_segundo_plano,
        )
    return pendientes


def _marcar_avisado(relojes):
    for reloj in relojes:
        # Con ``desde`` no se toca un reloj que se reinició mientras tanto.
        RelojMantenimiento.objects.filter(pk=reloj.pk, desde=reloj.desde).update(
            avisado=reloj.nivel
        )


@transaction.atomic
def guardar_reloj(reloj, en_todas=False):
    """Guarda el reloj. Con ``en_todas`` lo copia a las máquinas de su tipo.

    Regresa cuántas máquinas quedaron con el reloj nuevo.
    """
    reloj.save()
    _revisar_al_guardar(reloj.maquina)
    creados = 1
    if en_todas:
        otras = Maquina.objects.filter(activa=True, tipo=reloj.maquina.tipo).exclude(
            pk=reloj.maquina_id
        ).exclude(relojes__tarea=reloj.tarea)
        for maquina in otras:
            # Las horas que ya llevaba son de cada máquina: no se copian.
            RelojMantenimiento.objects.create(
                maquina=maquina, tarea=reloj.tarea, desde=reloj.desde,
                cada_horas=reloj.cada_horas, cada_dias=reloj.cada_dias,
            )
            _revisar_al_guardar(maquina)
            creados += 1
    return creados


@transaction.atomic
def registrar_mantenimiento(reloj, mantenimiento, usuario, dejar_operativa=False):
    """Guarda el mantenimiento y pone su reloj en cero."""
    reloj = RelojMantenimiento.objects.con_horas().get(pk=reloj.pk)
    if mantenimiento.fecha < timezone.localdate(reloj.desde):
        raise ErrorMaquina(
            f"El último mantenimiento es del {timezone.localdate(reloj.desde):%d/%m/%Y}; "
            "la fecha no puede ser anterior."
        )
    mantenimiento.maquina = reloj.maquina
    mantenimiento.reloj = reloj
    mantenimiento.tarea = reloj.tarea
    mantenimiento.horas_uso = reloj.horas_uso
    mantenimiento.registrado_por = usuario
    mantenimiento.save()

    reloj.desde = momento_de(mantenimiento.fecha)
    # Una clase en curso ya sumó sus horas completas: también quedan atrás.
    ultimo = reloj.maquina.usos.filter(fecha=mantenimiento.fecha).order_by("-fin").first()
    if ultimo:
        reloj.desde = max(reloj.desde, ultimo.fin)
    reloj.horas_previas = 0
    reloj.avisado = RelojMantenimiento.Nivel.EN_ORDEN
    reloj.save(update_fields=["desde", "horas_previas", "avisado"])
    if dejar_operativa:
        cambiar_estado(reloj.maquina, Maquina.Estado.OPERATIVA)
    _revisar_al_guardar(reloj.maquina)
    return mantenimiento


# =================================================================
# ESTADO
# =================================================================

def cambiar_estado(maquina, estado):
    if estado not in Maquina.Estado.values:
        raise ErrorMaquina("Elige un estado de la lista.")
    maquina.estado = estado
    maquina.save(update_fields=["estado"])


def dias_por_estado(desde, hasta):
    """{pk de la máquina: {estado: días que pasó en él}} entre dos fechas."""
    inicio = timezone.make_aware(datetime.combine(desde, time.min))
    fin = min(
        timezone.make_aware(datetime.combine(hasta + timedelta(days=1), time.min)),
        timezone.now(),
    )
    cambios = defaultdict(list)
    for cambio in CambioEstado.objects.all():
        cambios[cambio.maquina_id].append(cambio)
    dias = {}
    for maquina, lista in cambios.items():
        suma = dias[maquina] = defaultdict(float)
        finales = [c.desde for c in lista[1:]] + [fin]
        for cambio, termina in zip(lista, finales):
            segundos = (min(termina, fin) - max(cambio.desde, inicio)).total_seconds()
            if segundos > 0:
                suma[cambio.estado] += segundos / 86400
    return dias


# =================================================================
# CHECKLISTS
# =================================================================

def puntos_para(maquina):
    return PuntoChecklist.objects.filter(tipo=maquina.tipo, activo=True)


def _incidencia_abierta(maquina, punto):
    """La incidencia sin resolver que ya existe para ese punto de la máquina."""
    return Incidencia.objects.filter(
        respuestas_checklist__punto=punto,
        respuestas_checklist__checklist__maquina=maquina,
        estado__in=[Incidencia.Estado.SIN_EMPEZAR, Incidencia.Estado.EN_PROCESO],
    ).order_by("-pk").first()


def _reportar(respuesta, usuario):
    """Abre la incidencia de un punto en MAL o comenta la que ya existe.

    Regresa (incidencia, es_nueva).
    """
    checklist = respuesta.checklist
    prioridad = Incidencia.Prioridad.ALTA if respuesta.grave else Incidencia.Prioridad.MEDIA
    detalle = f"\nObservación: {respuesta.observacion}" if respuesta.observacion else ""
    grave = " Marcado como grave." if respuesta.grave else ""

    abierta = _incidencia_abierta(checklist.maquina, respuesta.punto)
    if abierta:
        incidencias.dar_seguimiento(
            abierta, usuario,
            estado=abierta.estado,
            prioridad=prioridad if respuesta.grave else abierta.prioridad,
            asignado_a=abierta.asignado_a,
            comentario=(
                f"Sigue en MAL en la revisión del {checklist.fecha:%d/%m/%Y}.{grave}{detalle}"
            ),
        )
        return abierta, False
    return incidencias.abrir(
        Incidencia(
            descripcion=(
                f"{checklist.maquina}: {respuesta.referencia} {respuesta.texto} "
                f"({respuesta.seccion}) salió en MAL en la revisión del "
                f"{checklist.fecha:%d/%m/%Y}.{grave}{detalle}"
            ),
            origen=Incidencia.Origen.CHECKLIST,
            prioridad=prioridad,
            maquina=checklist.maquina,
        ),
        usuario,
    ), True


@transaction.atomic
def guardar_checklist(checklist, respuestas, usuario):
    """Guarda la revisión y reporta sus puntos en MAL.

    ``respuestas`` es ``{punto: (resultado, grave, observacion)}``. Regresa las
    listas de incidencias nuevas y de las que ya existían.
    """
    checklist.registrado_por = usuario
    checklist.save()
    nuevas, repetidas = [], []
    hay_grave = False
    for punto, (resultado, grave, observacion) in respuestas.items():
        mal = resultado == Resultado.MAL
        respuesta = RespuestaChecklist(
            checklist=checklist, punto=punto, seccion=punto.seccion,
            referencia=punto.referencia, texto=punto.texto,
            resultado=resultado, grave=mal and grave, observacion=observacion,
        )
        if mal:
            respuesta.incidencia, es_nueva = _reportar(respuesta, usuario)
            (nuevas if es_nueva else repetidas).append(respuesta.incidencia)
            hay_grave = hay_grave or grave
        respuesta.save()
    if hay_grave:
        cambiar_estado(checklist.maquina, Maquina.Estado.FUERA_SERVICIO)
    return nuevas, repetidas


def ultimo_checklist_por_maquina():
    """{pk de la máquina: su revisión más reciente}."""
    ultimos = {}
    for checklist in Checklist.objects.order_by("fecha", "id"):
        ultimos[checklist.maquina_id] = checklist
    return ultimos
