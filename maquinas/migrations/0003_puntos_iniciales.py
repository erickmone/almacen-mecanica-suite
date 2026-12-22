from django.db import migrations

from maquinas.checklist_inicial import cargar


def cargar_puntos(apps, schema_editor):
    cargar(apps.get_model("maquinas", "PuntoChecklist"))


class Migration(migrations.Migration):

    dependencies = [
        ("maquinas", "0002_checklists_y_mantenimiento"),
    ]

    operations = [
        migrations.RunPython(cargar_puntos, migrations.RunPython.noop),
    ]
