from django.db import migrations, models


# (valor anterior, nombre, cuenta como taller)
AREAS = [
    ("TORNO", "Torno", True),
    ("TALADRO_FRESADOR", "Taladro fresador", True),
    ("FRESADORA", "Fresadora", True),
    ("SOLDADORA", "Soldadora", True),
    ("OTRA", "Otra área", True),
    (None, "Salón", False),
]


def pasar_areas(apps, schema_editor):
    """Crea las áreas de inicio y conserva las que ya tenía cada clase."""
    Area = apps.get_model("horarios", "Area")
    Clase = apps.get_model("horarios", "Clase")
    por_valor = {
        valor: Area.objects.create(nombre=nombre, es_taller=es_taller, orden=orden)
        for orden, (valor, nombre, es_taller) in enumerate(AREAS, start=1)
    }
    for clase in Clase.objects.all():
        clase.areas.set([por_valor[v] for v in clase.areas_anteriores if v in por_valor])


class Migration(migrations.Migration):

    dependencies = [
        ("horarios", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Area",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=60, unique=True)),
                ("es_taller", models.BooleanField(
                    default=True,
                    help_text="Desmárcala en los salones: las clases que solo usan salón salen en el horario, pero no suman horas de uso del taller.",
                    verbose_name="Cuenta como uso del taller",
                )),
                ("orden", models.PositiveSmallIntegerField(default=10)),
                ("activa", models.BooleanField(
                    default=True,
                    help_text="Desmárcala para que ya no se pueda elegir en clases nuevas.",
                )),
            ],
            options={
                "verbose_name": "Área",
                "verbose_name_plural": "Áreas",
                "ordering": ["orden", "nombre"],
            },
        ),
        migrations.RenameField("clase", "areas", "areas_anteriores"),
        migrations.AddField(
            model_name="clase",
            name="areas",
            field=models.ManyToManyField(
                related_name="clases", to="horarios.area", verbose_name="Áreas que usa",
            ),
        ),
        migrations.RunPython(pasar_areas, migrations.RunPython.noop),
        migrations.RemoveField("clase", "areas_anteriores"),
    ]
