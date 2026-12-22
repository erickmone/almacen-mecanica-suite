"""Textos de los avisos. Texto simple, sin formato, para que se lea igual
en Telegram y, después, en WhatsApp."""

from datetime import timedelta

from django.utils import timezone

from vales.models import Vale

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]

# Para no hacer mensajes enormes en el resumen.
MAXIMO_EN_LISTA = 15


def fecha_larga(fecha):
    return f"{DIAS[fecha.weekday()]} {fecha.day} de {MESES[fecha.month - 1]}"


def nombre_alumno(alumno):
    partes = [alumno.nombre, alumno.apellido_paterno, alumno.apellido_materno]
    return " ".join(p for p in partes if p)


def texto_vale_nuevo(vale):
    alumno = vale.alumno
    lineas = [
        f"📋 Vale nuevo {vale.folio or vale.pk}",
        "",
        f"Alumno: {nombre_alumno(alumno)} ({alumno.matricula})",
    ]
    if alumno.grupo:
        lineas.append(f"Grupo: {alumno.grupo}")
    if vale.materia:
        lineas.append(f"Materia: {vale.materia}")
    profesor = vale.profesor.nombre if vale.profesor else vale.profesor_responsable
    if profesor:
        lineas.append(f"Profesor: {profesor}")
    if vale.fecha_entrega_programada:
        lineas.append(f"Entrega: {fecha_larga(vale.fecha_entrega_programada)}")

    lineas += ["", "Material:"]
    for detalle in vale.detalles.all():
        lineas.append(f"• {detalle.cantidad_solicitada} × {detalle.nombre_material}")
        for componente in detalle.contenido_kit or []:
            lineas.append(
                f"    - {componente.get('cantidad', '')} {componente.get('nombre', '')}"
            )
    return "\n".join(lineas)


def _lista(vales):
    lineas = []
    for vale in vales[:MAXIMO_EN_LISTA]:
        piezas = sum(d.cantidad_solicitada for d in vale.detalles.all())
        lineas.append(
            f"• {vale.folio or vale.pk} · {nombre_alumno(vale.alumno)} · "
            f"{piezas} pza{'s' if piezas != 1 else ''}"
            f"{' · preparado' if vale.estado == Vale.Estado.PREPARADO else ''}"
        )
    sobrantes = len(vales) - MAXIMO_EN_LISTA
    if sobrantes > 0:
        lineas.append(f"… y {sobrantes} más (velos en /almacen/)")
    return lineas


def texto_resumen(hoy=None):
    """Resumen del día: lo que hay que entregar mañana y lo pendiente."""
    hoy = hoy or timezone.localdate()
    manana = hoy + timedelta(days=1)

    abiertos = (
        Vale.objects.filter(estado__in=Vale.ESTADOS_ABIERTOS)
        .select_related("alumno")
        .prefetch_related("detalles")
        .order_by("fecha_solicitud")
    )
    para_manana = list(abiertos.filter(fecha_entrega_programada=manana))
    sin_entregar = list(abiertos.filter(fecha_entrega_programada__lte=hoy))
    prestados = Vale.objects.filter(estado__in=Vale.ESTADOS_PRESTADOS).count()

    lineas = [
        f"🕗 Resumen del almacén · {fecha_larga(hoy)}",
        "",
        f"Para entregar mañana ({fecha_larga(manana)}): {len(para_manana)}",
    ]
    lineas += _lista(para_manana)

    if sin_entregar:
        lineas += ["", f"⚠️ Atrasados, sin entregar: {len(sin_entregar)}"]
        lineas += _lista(sin_entregar)

    lineas += ["", f"Vales con material prestado sin devolver: {prestados}"]
    return "\n".join(lineas)


def texto_incidencia(incidencia):
    lineas = [
        f"🔴 Incidencia de prioridad alta {incidencia.folio}",
        "",
        incidencia.descripcion,
        "",
    ]
    if incidencia.maquina:
        lineas.append(f"Máquina: {incidencia.maquina}")
    if incidencia.material:
        lineas.append(f"Material: {incidencia.material.nombre}")
    if incidencia.vale:
        lineas.append(f"Vale: {incidencia.vale.folio}")
    creador, asignado = incidencia.creado_por, incidencia.asignado_a
    if creador:
        lineas.append(f"Reportó: {creador.get_full_name() or creador.username}")
    lineas.append(
        f"Asignada a: {asignado.get_full_name() or asignado.username}"
        if asignado else "Sin asignar"
    )
    return "\n".join(lineas)


def texto_mantenimiento(relojes):
    vencidos = [r for r in relojes if r.nivel == r.Nivel.VENCIDO]
    por_vencer = [r for r in relojes if r.nivel == r.Nivel.POR_VENCER]
    lineas = ["🔧 Mantenimiento de máquinas"]
    for titulo, grupo in (("⚠️ Vencido:", vencidos), ("Por vencer:", por_vencer)):
        if not grupo:
            continue
        lineas += ["", titulo]
        for reloj in grupo[:MAXIMO_EN_LISTA]:
            lleva = []
            if reloj.cada_horas:
                lleva.append(f"{reloj.horas_uso.normalize():f} de {reloj.cada_horas} h")
            if reloj.cada_dias:
                lleva.append(f"{reloj.dias} de {reloj.cada_dias} días")
            lineas.append(f"• {reloj.maquina} · {reloj.tarea} · lleva {' y '.join(lleva)}")
        sobrantes = len(grupo) - MAXIMO_EN_LISTA
        if sobrantes > 0:
            lineas.append(f"… y {sobrantes} más (velos en /maquinas/mantenimiento/)")
    return "\n".join(lineas)


def texto_prueba(destinatario):
    return (
        f"✅ Hola, {destinatario.nombre}. Este es un mensaje de prueba del "
        "almacén del taller de Mecánica. Si lo lees, los avisos ya te llegan."
    )
