"""Puntos de revisión del formato de Excel «FORMATOS ACTUALES DE MAQUINARIA».

Solo se usan para llenar la base la primera vez (migración 0003). Después los
puntos se cambian en Administración → Puntos de checklist.
"""

TORNO = [
    ("Cabezal o caja Norton", [
        "Limpieza y lubricación",
        "Revisar selector de velocidades (simbología)",
        "Botón de encendido y apagado",
        "Revisión del nivel de aceite",
    ]),
    ("Carro auxiliar", [
        "Limpieza y lubricación",
        "Torre portaherramientas con tornillería completa",
        "Revisión de la lámpara de trabajo",
        "Revisión de manivelas del carro auxiliar",
        "Revisión del tambor graduado del carro auxiliar",
    ]),
    ("Carro transversal", [
        "Limpieza y lubricación",
        "Manivela y perilla en buen estado",
        "Revisión del tambor de la manivela graduada",
        "Revisión de la regleta para grados",
        "Revisión de tornillería",
    ]),
    ("Carro longitudinal", [
        "Limpieza y lubricación",
        "Revisión de la manivela graduada",
        "Revisión del opresor de la manivela graduada",
        "Revisión de la perilla de manivelas",
        "Revisión de la palanca de arranque",
        "Revisión de opresores y tornillería",
    ]),
    ("Contrapunto", [
        "Limpieza y lubricación",
        "Revisión del freno del husillo del contrapunto",
        "Revisión del freno y la palanca del contrapunto",
        "Revisión de la manivela del contrapunto",
        "Revisión del tambor graduado de la manivela del contrapunto",
        "Tornillería completa del contrapunto",
        "Revisión de la base y el tornillo del contrapunto",
        "Revisión del tornillo de tope del contrapunto",
        "Revisión de la base de apoyo del contrapunto",
    ]),
    ("Bancada", [
        "Limpieza y lubricación",
        "Limpieza y lubricación de la barra y el tornillo sinfín",
        "Revisión del freno de emergencia",
        "Nivelación y estabilidad",
    ]),
    ("Bandeja, área de la máquina y kit de herramienta", [
        "Bandeja limpia, sin rebaba ni viruta",
        "Mesa y área de la máquina limpias",
        "Kit de herramienta completo y en condiciones de uso",
    ]),
]

TALADRO_FRESADOR = [
    ("Tapa", ["Fracturas", "Opresor"]),
    ("Columna", ["Limpieza y lubricación"]),
    ("Aro interior", ["Suciedad", "Fracturas"]),
    ("Cremallera", ["Limpieza y lubricación", "Deformaciones, rupturas"]),
    ("Fijación / columna", ["Tuercas y tornillos"]),
    ("Palanca subir / bajar", ["Giro de manivela", "Placa base"]),
    ("Inclinación del cabezal", ["Tuercas y tornillos", "Regleta graduada"]),
    ("Cabezal", [
        "Nivel de aceite",
        "Encendido / apagado",
        "Palanca RPM",
        "Varilla de profundidad",
        "Bloqueo del husillo",
    ]),
    ("Volante del husillo (2)", [
        "Giro de manivela", "Tambor graduado", "Tornillo de fijación del tambor",
    ]),
    ("Palancas del husillo (Z)", ["Daños o deformaciones", "Estado / función de la perilla"]),
    ("Husillo principal", ["Limpieza y lubricación"]),
    ("Chumacera del husillo", ["Fijación"]),
    ("Volantes de carro X, Y", [
        "Fijación",
        "Fracturas",
        "Giro de manivela",
        "Visibilidad del tambor graduado",
        "Fijación del tambor",
    ]),
    ("Husillo roscado X, Y", ["Limpieza y lubricación", "Fijación de la tuerca transversal (Y)"]),
    ("Guías, carros", [
        "Limpieza y lubricación",
        "Ajuste de cuñas",
        "Bloqueo de carro",
        "Limitadores de carrera (topes)",
        "Nivelación y estabilidad",
    ]),
    ("Otros", [
        "Prensa en buen estado",
        "Kit de herramienta completo",
        "Banco o base de madera",
    ]),
]

# La hoja de fresadoras del Excel trae la misma lista que la de taladros
# fresadores. Se guarda aparte para poder cambiarla sin afectar a la otra.
LISTAS = {
    "TORNO": TORNO,
    "TALADRO_FRESADOR": TALADRO_FRESADOR,
    "FRESADORA": TALADRO_FRESADOR,
}


def cargar(PuntoChecklist):
    """Crea los puntos de los tipos de máquina que aún no tienen ninguno."""
    for tipo, secciones in LISTAS.items():
        if PuntoChecklist.objects.filter(tipo=tipo).exists():
            continue
        PuntoChecklist.objects.bulk_create(
            PuntoChecklist(
                tipo=tipo,
                seccion=f"{n}. {seccion}",
                referencia=f"{n}.{i}",
                texto=texto,
                # De 10 en 10 para poder intercalar puntos nuevos.
                orden=n * 100 + i * 10,
            )
            for n, (seccion, textos) in enumerate(secciones, start=1)
            for i, texto in enumerate(textos, start=1)
        )
