"""Reglas del horario: empalmes, horas de uso, cierre de periodo y clase de un vale."""

from collections import defaultdict

from django.db import transaction

from catalogos.models import Nivel
from vales.models import Vale

from .models import Clase


# =================================================================
# EMPALMES
# =================================================================

def _se_empalman(a, b):
    """Misma hora y mismo profesor o área, en periodos que coinciden en fechas."""
    pa, pb = a.materia.periodo, b.materia.periodo
    return (
        a.pk != b.pk
        and a.dia == b.dia
        and a.hora_inicio < b.hora_fin
        and b.hora_inicio < a.hora_fin
        and pa.fecha_inicio <= pb.fecha_fin
        and pb.fecha_inicio <= pa.fecha_fin
        and (a.profesor_id == b.profesor_id or bool(set(a.areas) & set(b.areas)))
    )


def _motivo(a, b):
    motivos = []
    if a.profesor_id == b.profesor_id:
        motivos.append("mismo profesor")
    if set(a.areas) & set(b.areas):
        motivos.append("misma área")
    return " y ".join(motivos)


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
            f"{otra} ({_motivo(clase, otra)})"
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
def guardar(clase):
    """Guarda la clase. Regresa True si agregó al profesor a su materia.

    Si la materia tiene lista de profesores, el vale solo acepta a los de la
    lista; sin esto el alumno no podría elegir al profesor que da la clase.
    """
    clase.save()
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
    """Horas programadas por semana de cada nivel y ocupación de cada día."""
    clases = list(clases)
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

def _sin_adornos(grupo):
    """«5.º A», «5° A» y «5a» se comparan como iguales."""
    return "".join(c for c in grupo.upper() if c.isascii() and c.isalnum())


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
        grupo = _sin_adornos(vale.alumno.grupo or "")
        vale.clases_del_dia = (
            [c for c in clases if grupo and _sin_adornos(c.grupo) == grupo]
            or [c for c in clases if c.profesor_id == vale.profesor_id]
            or clases
        )
        vale.materia_con_horario = vale.materia_catalogo_id in por_materia
    return vales
