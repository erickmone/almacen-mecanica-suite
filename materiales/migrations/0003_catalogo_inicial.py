from django.db import migrations

from materiales.catalogo_inicial import cargar


def cargar_si_vacio(apps, schema_editor):
    """Solo en una base de datos nueva: si ya hay secciones, no toca nada."""
    SeccionMaterial = apps.get_model("materiales", "SeccionMaterial")
    if SeccionMaterial.objects.exists():
        return
    cargar(
        SeccionMaterial,
        apps.get_model("materiales", "Material"),
        apps.get_model("materiales", "ComponenteKit"),
    )


class Migration(migrations.Migration):

    dependencies = [
        ("materiales", "0002_material_componentekit"),
    ]

    operations = [
        migrations.RunPython(cargar_si_vacio, migrations.RunPython.noop),
    ]
