"""La lista de incidencias en Excel, con las columnas del formato original."""

from django.utils import timezone

from personal.tablas import Columna, Tabla, escribir_hoja, libro_vacio

from .servicios import nombre_usuario


def libro_de_incidencias(incidencias, filtros=()):
    """``filtros`` son textos como «Estado: Cerrado», para dejar constancia."""
    tabla = Tabla("", [
        Columna("N°"), Columna("Incidencia/Problema"), Columna("Prioridad/Impacto"),
        Columna("Fecha apertura", "fecha"), Columna("Creado por"), Columna("Asignado a"),
        Columna("Fecha de resolución", "fecha"), Columna("Estado"),
        Columna("Origen"), Columna("Máquina"), Columna("Material"),
    ], [
        [
            i.folio, i.descripcion, i.get_prioridad_display(),
            timezone.localtime(i.fecha_apertura),
            nombre_usuario(i.creado_por) if i.creado_por else None,
            nombre_usuario(i.asignado_a),
            timezone.localtime(i.fecha_resolucion) if i.fecha_resolucion else None,
            i.get_estado_display(), i.get_origen_display(),
            str(i.maquina) if i.maquina else None,
            i.material.nombre if i.material else None,
        ]
        for i in incidencias.select_related("creado_por", "asignado_a", "maquina", "material")
    ], vacio="Ninguna incidencia coincide con el filtro.")
    libro = libro_vacio()
    escribir_hoja(
        libro.create_sheet("Reporte de incidencias"), "Reporte de incidencias",
        [
            " · ".join(filtros) or "Todas las incidencias",
            f"Generado el {timezone.localtime():%d/%m/%Y a las %H:%M}. "
            f"Incidencias: {len(tabla.filas)}",
        ],
        [tabla],
    )
    return libro
