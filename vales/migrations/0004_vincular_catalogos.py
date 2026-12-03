from django.db import migrations


# Claves que guardaba la lista fija anterior -> nombre en el catálogo.
CLAVES = {
    "MANUEL_CASTILLO": "Ing. Manuel Castillo",
    "MARCELINO_RODRIGUEZ": "Marcelino Rodríguez",
    "ERICK_MORENO": "Erick Moreno",
    "RODOLFO": "Rodolfo",
    "CRISTY": "Cristy",
    "MAR": "Mar",
    "MANUEL_LEYVA": "Manuel Leyva",
}


def vincular(apps, schema_editor):
    Vale = apps.get_model("vales", "Vale")
    Profesor = apps.get_model("catalogos", "Profesor")

    for clave, nombre in CLAVES.items():
        profesor = Profesor.objects.filter(nombre=nombre).first()
        Vale.objects.filter(profesor_responsable=clave).update(
            profesor_responsable=nombre,
            profesor=profesor,
        )


def desvincular(apps, schema_editor):
    Vale = apps.get_model("vales", "Vale")
    for clave, nombre in CLAVES.items():
        Vale.objects.filter(profesor_responsable=nombre).update(
            profesor_responsable=clave,
            profesor=None,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("vales", "0003_vale_materia_catalogo_vale_profesor_and_more"),
        ("catalogos", "0002_datos_iniciales"),
    ]

    operations = [
        migrations.RunPython(vincular, desvincular),
    ]
