"""Catálogo inicial de secciones, materiales y kits del almacén.

Lo usan:
- la migración 0003, que lo carga solo en una base de datos nueva (sin secciones);
- el comando ``python manage.py cargar_materiales``, que lo vuelve a aplicar
  cuando se quiera restaurar o actualizar el catálogo.
"""

SECCIONES = [
    # slug, nombre, descripción, color, orden
    ("torno", "Torno", "Material y herramienta para trabajos en torno.", "#DFF3E4", 1),
    ("taladro-fresador", "Taladro Fresador", "Material y herramienta para taladro fresador.", "#F9E0EA", 2),
    ("herramienta-uso-general", "Herramienta de Uso General", "Herramientas de uso general disponibles en el almacén.", "#FFF4C7", 3),
    ("fresadora", "Fresadora", "Material y herramienta para trabajos en fresadora.", "#E8E3F8", 4),
    ("soldadura", "Soldadura", "Material y herramienta para procesos de soldadura.", "#DCEEFF", 5),
]

# Materiales individuales por sección: (nombre, orden)
INDIVIDUALES = {
    "herramienta-uso-general": [
        "Arco Segueta",
        "Escuadra",
        "Martillo Bola",
        "Punto de Golpe",
        "Cincel",
        "Lima Muza",
        "Lima Bastarda",
        "Pinzas Mecánicas",
    ],
    "soldadura": [
        "Cable",
        "Pinzas de Presión",
        "Pinzas Mecánicas",
        "Cincel",
        "Punto Golpe",
        "Martillo Bola",
        'Escuadra 6"',
        "Escuadra Magnética",
        "Careta Facial",
        "Rayador",
        "Cepillo de Alambre",
        "Extensión",
    ],
}

# Kits: sección -> (nombre del kit, componentes). Un componente puede ser
# texto (cantidad 1) o una pareja (texto, cantidad).
KITS = {
    "taladro-fresador": ("Kit Taladro Fresador", [
        "Broquero R-8 c/piñón",
        "Boquilla cambio",
        'Boquilla ER-40 1"',
        "Lima de triángulo",
        "Llave allen 9mm",
        "Llave española 22-24mm",
        'Llave española 3/4"',
        "Llave nariz",
        "Manivela para prensa",
        "Volador",
    ]),
    "torno": ("Kit Torno", [
        "Broquero zc-piñón",
        "Desarmador",
        "Llave Allen",
        "Llave española",
        "Llave para torreta",
        "Llave T para chuck",
        "Martillo de goma",
        "Punto giratorio",
    ]),
    "fresadora": ("Kit Fresadora", [
        "Broquero R-8 c/piñón",
        'Boquilla ER-40 1"',
        "Boquilla R-8 de cambio",
        "Lima triángulo",
        "Llave española 17-19",
        ("Llave nariz", 2),
        "Llaves allen 9mm",
        "Manivela para máquina",
        "Volador",
    ]),
}

# Materiales individuales que van después del kit en su sección.
INDIVIDUALES_TRAS_KIT = {
    "taladro-fresador": ['Escuadra combinada 6"'],
    "fresadora": ["Escuadra combinada"],
}


def cargar(SeccionMaterial, Material, ComponenteKit):
    """Crea o actualiza todo el catálogo. Devuelve cuántos materiales quedaron."""
    secciones = {}
    for slug, nombre, descripcion, color, orden in SECCIONES:
        secciones[slug], _ = SeccionMaterial.objects.update_or_create(
            slug=slug,
            defaults={
                "nombre": nombre,
                "descripcion": descripcion,
                "color_fondo": color,
                "orden": orden,
                "activa": True,
            },
        )

    def individual(seccion, nombre, orden):
        Material.objects.update_or_create(
            seccion=seccion,
            nombre=nombre,
            defaults={
                "tipo": "INDIVIDUAL",
                "permite_cantidad": True,
                "orden": orden,
                "activo": True,
            },
        )

    for slug, nombres in INDIVIDUALES.items():
        for orden, nombre in enumerate(nombres, start=1):
            individual(secciones[slug], nombre, orden)

    for slug, (nombre_kit, componentes) in KITS.items():
        kit, _ = Material.objects.update_or_create(
            seccion=secciones[slug],
            nombre=nombre_kit,
            defaults={
                "tipo": "KIT",
                "permite_cantidad": False,
                "orden": 1,
                "activo": True,
            },
        )
        kit.componentes.all().delete()
        for numero, componente in enumerate(componentes, start=1):
            nombre, cantidad = (
                componente if isinstance(componente, tuple) else (componente, 1)
            )
            ComponenteKit.objects.create(
                kit=kit,
                nombre=nombre,
                cantidad=cantidad,
                orden=numero,
            )

    for slug, nombres in INDIVIDUALES_TRAS_KIT.items():
        for orden, nombre in enumerate(nombres, start=2):
            individual(secciones[slug], nombre, orden)

    return Material.objects.count()
