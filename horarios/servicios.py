"""Reglas del horario: empalmes, horas de uso, cierre de periodo y clase de un vale."""

from collections import defaultdict
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from catalogos.models import Nivel
from vales.models import Vale

from .models import Clase, SesionClase


# =================================================================
# EMPALMES
# =================================================================

def _se_empalman(a, b):
    """Mismo profesor a la misma hora, en periodos que coinciden en fechas.

    Compartir área no es empalme: dos grupos pueden trabajar juntos.
    """
    pa, pb = a.materia.periodo, b.materia.periodo
    return (
        a.pk != b.pk
        and a.dia == b.dia
        and a.hora_inicio < b.hora_fin
        and b.hora_inicio < a.hora_fin
        and pa.fecha_inicio <= pb.fecha_fin
        and pb.fecha_inicio <= pa.fecha_fin
        and a.profesor_id == b.profesor_id
    )


def empalmes(clases):
    """{pk de la clase: [textos de las clases con que se empalma]}."""
    por_dia = defaultdict(list)
    for otra in Clase.objects.con_datos().filter(
        materia__activa=True, materia__periodo__cerrado=False
    ):
        por_dia[otra.dia].append(otra)

    resultado = {}
    for clase in clases:
        if clase.materia.periodo.cerrado or not clase.materia.activa:
            continue
        choques = [
            str(otra)
            for otra in por_dia[clase.dia]
            if _se_empalman(clase, otra)
        ]
        if choques:
            resultado[clase.pk] = choques
    return resultado


# =================================================================
# ALTA Y CAMBIOS
# =================================================================

@transaction.atomic
def guardar(clase, areas):
    """Guarda la clase. Regresa True si agregó al profesor a su materia.

    Si la materia tiene lista de profesores, el vale solo acepta a los de la
    lista; sin esto el alumno no podría elegir al profesor que da la clase.
    """
    clase.save()
    clase.areas.set(areas)
    profesores = clase.materia.profesores
    if profesores.exists() and not profesores.filter(pk=clase.profesor_id).exists():
        profesores.add(clase.profesor)
        return True
    return False


# =================================================================
# USO DEL TALLER POR NIVEL
# =================================================================

def _horas_ocupadas(clases):
    """Horas con al menos una clase: lo simultáneo cuenta una sola vez."""
    total, inicio, fin = 0, None, None
    for c in sorted(clases, key=lambda c: c.hora_inicio):
        desde = c.hora_inicio.hour + c.hora_inicio.minute / 60
        hasta = desde + c.horas
        if fin is None or desde > fin:
            total += (fin - inicio) if fin is not None else 0
            inicio, fin = desde, hasta
        else:
            fin = max(fin, hasta)
    return total + ((fin - inicio) if fin is not None else 0)


def uso_por_nivel(clases):
    """Horas programadas por semana de cada nivel y ocupación de cada día.

    Las clases que solo usan salón no cuentan como uso del taller.
    """
    clases = [c for c in clases if c.usa_taller]
    por_celda = defaultdict(float)
    por_dia = defaultdict(list)
    con_clases = set()
    for c in clases:
        por_celda[c.nivel.pk, c.dia] += c.horas
        por_dia[c.dia].append(c)
        con_clases.add(c.nivel.pk)

    dias = Clase.Dia.values
    total = sum(por_celda.values())
    niveles = []
    for nivel in Nivel.objects.all():
        if not nivel.activo and nivel.pk not in con_clases:
            continue
        horas = [por_celda[nivel.pk, d] for d in dias]
        niveles.append({
            "nivel": nivel,
            "por_dia": horas,
            "total": sum(horas),
            "porcentaje": round(100 * sum(horas) / total) if total else 0,
        })
    ocupado = [_horas_ocupadas(por_dia[d]) for d in dias]
    return {
        "niveles": niveles,
        "total": total,
        "ocupado_por_dia": ocupado,
        "ocupado_total": sum(ocupado),
    }


# =================================================================
# CLASES IMPARTIDAS
# =================================================================

def _en_fecha(clase, fecha):
    periodo = clase.materia.periodo
    return clase.dia == fecha.weekday() and periodo.fecha_inicio <= fecha <= periodo.fecha_fin


def clases_de_la_fecha(fecha):
    """Clases de ese día. Cada una lleva ``sesion`` (None si no hay registro)."""
    clases = [
        c for c in Clase.objects.con_datos().filter(
            dia=fecha.weekday(), materia__activa=True,
        ).order_by("hora_inicio", "materia__nombre")
        if _en_fecha(c, fecha)
    ]
    sesiones = {s.clase_id: s for s in SesionClase.objects.filter(fecha=fecha)}
    for clase in clases:
        clase.sesion = sesiones.get(clase.pk)
        clase.no_impartida = clase.sesion is not None and not clase.sesion.impartida
    return clases


@transaction.atomic
def marcar_sesion(clase, fecha, impartida, usuario, motivo=""):
    """Anota si la clase se dio y ajusta las horas de máquina de esa clase."""
    # Aquí adentro porque ``maquinas.servicios`` usa este módulo.
    from maquinas.servicios import anular_por_clase

    SesionClase.objects.update_or_create(
        clase=clase, fecha=fecha,
        defaults={
            "impartida": impartida,
            "motivo": "" if impartida else motivo.strip()[:150],
            "registrado_por": usuario,
        },
    )
    anular_por_clase(clase, fecha, anular=not impartida)


def sesiones_en_rango(desde, hasta, periodo=None, nivel=None, hoy=None):
    """Clases del taller que tocaron entre dos fechas: (clase, fecha, no_dada).

    ``no_dada`` es el registro de la clase que no se impartió, o None si se dio.
    Solo cuentan los días que ya llegaron y las clases que usan el taller.
    """
    hasta = min(hasta, hoy or timezone.localdate())
    clases = Clase.objects.con_datos().filter(materia__activa=True)
    if periodo:
        clases = clases.filter(materia__periodo=periodo)
    elif nivel:
        clases = clases.filter(materia__periodo__nivel=nivel)
    no_dadas = {
        (s.clase_id, s.fecha): s
        for s in SesionClase.objects.filter(fecha__range=(desde, hasta), impartida=False)
    }
    sesiones = []
    for clase in clases:
        if not clase.usa_taller:
            continue
        del_periodo = clase.materia.periodo
        fecha = max(desde, del_periodo.fecha_inicio)
        fecha += timedelta(days=(clase.dia - fecha.weekday()) % 7)
        ultima = min(hasta, del_periodo.fecha_fin)
        while fecha <= ultima:
            sesiones.append((clase, fecha, no_dadas.get((clase.pk, fecha))))
            fecha += timedelta(days=7)
    return sesiones


def impartidas_por_nivel(sesiones):
    """Clases y horas programadas, no impartidas e impartidas de cada nivel."""
    por_nivel = {}
    for clase, _, no_dada in sesiones:
        fila = por_nivel.setdefault(clase.nivel.pk, {
            "nivel": clase.nivel, "clases": 0, "programadas": 0, "no_impartidas": 0,
        })
        fila["clases"] += 1
        fila["programadas"] += clase.horas
        if no_dada:
            fila["no_impartidas"] += clase.horas
    filas = sorted(por_nivel.values(), key=lambda f: f["nivel"].orden)
    for fila in filas:
        fila["impartidas"] = fila["programadas"] - fila["no_impartidas"]
    return filas


def impartidas_en_semana(lunes, periodo=None, hoy=None):
    return impartidas_por_nivel(
        sesiones_en_rango(lunes, lunes + timedelta(days=6), periodo=periodo, hoy=hoy)
    )


# =================================================================
# CIERRE DE PERIODO
# =================================================================

def resumen_cierre(periodo):
    vales = (
        Vale.objects.filter(materia_catalogo__periodo=periodo)
        .select_related("alumno")
        .order_by("fecha_solicitud")
    )
    return {
        "materias": periodo.materias.prefetch_related("clases").order_by("nombre"),
        "total_clases": Clase.objects.filter(materia__periodo=periodo).count(),
        "sin_devolver": vales.filter(estado__in=Vale.ESTADOS_PRESTADOS),
        "sin_entregar": vales.filter(estado__in=Vale.ESTADOS_ABIERTOS),
    }


def cambiar_cierre(periodo, cerrado):
    periodo.cerrado = cerrado
    periodo.save(update_fields=["cerrado"])


# =================================================================
# LA CLASE DE UN VALE
# =================================================================

def sin_adornos(grupo):
    """«5.º A», «5° A» y «5a» se comparan como iguales."""
    return "".join(c for c in grupo.upper() if c.isascii() and c.isalnum())


def _clase_del_alumno(clases, vale):
    """De las clases de su materia, las del grupo del alumno o su profesor."""
    grupo = sin_adornos(vale.alumno.grupo or "")
    return (
        [c for c in clases if grupo and sin_adornos(c.grupo) == grupo]
        or [c for c in clases if c.profesor_id == vale.profesor_id]
        or clases
    )


def clase_en_curso(vale, momento):
    """La clase para la que se entregó el vale, o None.

    Es la clase de su materia ese día que está en curso o la siguiente por
    empezar. No cuentan las que ya terminaron ni las que no se dieron.
    """
    if not vale.materia_catalogo_id:
        return None
    local = timezone.localtime(momento)
    clases = Clase.objects.filter(
        materia=vale.materia_catalogo_id,
        materia__periodo__fecha_inicio__lte=local.date(),
        materia__periodo__fecha_fin__gte=local.date(),
        dia=local.weekday(),
        hora_fin__gt=local.time(),
    ).exclude(
        pk__in=SesionClase.objects.filter(fecha=local.date(), impartida=False).values("clase")
    ).order_by("hora_inicio")
    return next(iter(_clase_del_alumno(list(clases), vale)), None)


def agregar_clases(vales):
    """Pone en cada vale ``clases_del_dia``: las de su materia el día de entrega.

    Si la materia tiene varias clases ese día, se dejan las del grupo del
    alumno o, si ninguna coincide, las del profesor que eligió.
    """
    vales = list(vales)
    por_materia = defaultdict(list)
    materias = {v.materia_catalogo_id for v in vales if v.materia_catalogo_id}
    for clase in Clase.objects.filter(materia__in=materias):
        por_materia[clase.materia_id].append(clase)

    for vale in vales:
        dia = vale.fecha_entrega_programada
        clases = [
            c for c in por_materia.get(vale.materia_catalogo_id, [])
            if dia and c.dia == dia.weekday()
        ]
        vale.clases_del_dia = _clase_del_alumno(clases, vale)
        vale.materia_con_horario = vale.materia_catalogo_id in por_materia
    return vales
