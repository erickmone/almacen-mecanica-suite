from django.db import migrations


NIVELES = [
    # nombre, clave, tipo de periodo, orden
    ("Bachillerato Tecnológico", "BT", "SEMESTRE", 1),
    ("Técnico Superior Universitario", "TSU", "CUATRIMESTRE", 2),
    ("Ingeniería", "ING", "CUATRIMESTRE", 3),
    ("Centro de Capacitación", "CC", "CURSO", 4),
]

# Las mismas especialidades que ya usa el registro de alumnos.
ESPECIALIDADES_BT = [
    "Mecánica",
    "Electrónica",
    "Informática Administrativa",
    "Computación",
    "Laboratorista Químico",
]

# La lista que antes estaba fija en el código del vale.
PROFESORES = [
    "Ing. Manuel Castillo",
    "Marcelino Rodríguez",
    "Erick Moreno",
    "Rodolfo",
    "Cristy",
    "Mar",
    "Manuel Leyva",
]


def cargar(apps, schema_editor):
    Nivel = apps.get_model("catalogos", "Nivel")
    Carrera = apps.get_model("catalogos", "Carrera")
    Profesor = apps.get_model("catalogos", "Profesor")

    for nombre, clave, tipo, orden in NIVELES:
        Nivel.objects.get_or_create(
            clave=clave,
            defaults={"nombre": nombre, "tipo_periodo": tipo, "orden": orden},
        )

    bt = Nivel.objects.get(clave="BT")
    for nombre in ESPECIALIDADES_BT:
        Carrera.objects.get_or_create(nivel=bt, nombre=nombre)

    for nombre in PROFESORES:
        Profesor.objects.get_or_create(nombre=nombre)


class Migration(migrations.Migration):

    dependencies = [
        ("catalogos", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(cargar, migrations.RunPython.noop),
    ]
