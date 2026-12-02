from materiales.models import (
    ComponenteKit,
    Material,
    SeccionMaterial,
)


def crear_individual(
    seccion,
    nombre,
    orden,
    permite_cantidad=True,
):

    material, _ = Material.objects.update_or_create(
        seccion=seccion,
        nombre=nombre,
        defaults={
            "tipo": Material.TIPO_INDIVIDUAL,
            "permite_cantidad": permite_cantidad,
            "orden": orden,
            "activo": True,
        },
    )

    return material


def crear_kit(
    seccion,
    nombre,
    orden,
    componentes,
):

    kit, _ = Material.objects.update_or_create(
        seccion=seccion,
        nombre=nombre,
        defaults={
            "tipo": Material.TIPO_KIT,
            "permite_cantidad": False,
            "orden": orden,
            "activo": True,
        },
    )

    kit.componentes.all().delete()

    for numero, componente in enumerate(
        componentes,
        start=1,
    ):

        if isinstance(componente, tuple):
            nombre_componente = componente[0]
            cantidad = componente[1]

        else:
            nombre_componente = componente
            cantidad = 1

        ComponenteKit.objects.create(
            kit=kit,
            nombre=nombre_componente,
            cantidad=cantidad,
            orden=numero,
        )

    return kit


# ============================================================
# SECCIONES
# ============================================================

torno = SeccionMaterial.objects.get(
    slug="torno"
)

taladro = SeccionMaterial.objects.get(
    slug="taladro-fresador"
)

general = SeccionMaterial.objects.get(
    slug="herramienta-uso-general"
)

fresadora = SeccionMaterial.objects.get(
    slug="fresadora"
)

soldadura = SeccionMaterial.objects.get(
    slug="soldadura"
)


# ============================================================
# HERRAMIENTA DE USO GENERAL
# ============================================================

herramientas_generales = [
    "Arco Segueta",
    "Escuadra",
    "Martillo Bola",
    "Punto de Golpe",
    "Cincel",
    "Lima Muza",
    "Lima Bastarda",
    "Pinzas Mecánicas",
]


for orden, nombre in enumerate(
    herramientas_generales,
    start=1,
):

    crear_individual(
        general,
        nombre,
        orden,
        permite_cantidad=True,
    )


# ============================================================
# SOLDADURA
# ============================================================

herramientas_soldadura = [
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
]


for orden, nombre in enumerate(
    herramientas_soldadura,
    start=1,
):

    crear_individual(
        soldadura,
        nombre,
        orden,
        permite_cantidad=True,
    )


# ============================================================
# TALADRO FRESADOR
# ============================================================

crear_kit(
    taladro,
    "Kit Taladro Fresador",
    1,
    [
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
    ],
)


crear_individual(
    taladro,
    'Escuadra combinada 6"',
    2,
    permite_cantidad=True,
)


# ============================================================
# TORNO
# ============================================================

crear_kit(
    torno,
    "Kit Torno",
    1,
    [
        "Broquero zc-piñón",
        "Desarmador",
        "Llave Allen",
        "Llave española",
        "Llave para torreta",
        "Llave T para chuck",
        "Martillo de goma",
        "Punto giratorio",
    ],
)


# ============================================================
# FRESADORA
# ============================================================

crear_kit(
    fresadora,
    "Kit Fresadora",
    1,
    [
        "Broquero R-8 c/piñón",
        'Boquilla ER-40 1"',
        "Boquilla R-8 de cambio",
        "Lima triángulo",
        "Llave española 17-19",
        ("Llave nariz", 2),
        "Llaves allen 9mm",
        "Manivela para máquina",
        "Volador",
    ],
)


crear_individual(
    fresadora,
    "Escuadra combinada",
    2,
    permite_cantidad=True,
)


print("Materiales cargados correctamente.")