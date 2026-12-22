"""Clases que usan el taller, por día y hora.

Cada clase cuelga de una materia, y la materia de un periodo. Por eso al
cerrar el periodo sus clases salen del horario sin borrarse.
"""

from datetime import datetime, date

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from maquinas.models import Maquina


# Las áreas del taller son los mismos tipos que ya tienen las máquinas.
AREAS = [
    (valor, "Otra área" if valor == Maquina.Tipo.OTRA else titulo)
    for valor, titulo in Maquina.Tipo.choices
]


class ClaseQuerySet(models.QuerySet):

    def vigentes(self, fecha=None):
        fecha = fecha or timezone.localdate()
        return self.filter(
            materia__activa=True,
            materia__periodo__cerrado=False,
            materia__periodo__fecha_inicio__lte=fecha,
            materia__periodo__fecha_fin__gte=fecha,
        )

    def con_datos(self):
        return self.select_related("materia__periodo__nivel", "profesor")


class Clase(models.Model):

    class Dia(models.IntegerChoices):
        # Mismos números que date.weekday().
        LUNES = 0, "Lunes"
        MARTES = 1, "Martes"
        MIERCOLES = 2, "Miércoles"
        JUEVES = 3, "Jueves"
        VIERNES = 4, "Viernes"
        SABADO = 5, "Sábado"

    materia = models.ForeignKey(
        "catalogos.Materia",
        on_delete=models.PROTECT,
        related_name="clases",
    )

    profesor = models.ForeignKey(
        "catalogos.Profesor",
        on_delete=models.PROTECT,
        related_name="clases",
    )

    grupo = models.CharField(
        max_length=30,
        blank=True,
        help_text="Por ejemplo 5.º A. Puede quedar vacío en los cursos.",
    )

    dia = models.PositiveSmallIntegerField("Día", choices=Dia.choices)

    hora_inicio = models.TimeField("Empieza")

    hora_fin = models.TimeField("Termina")

    areas = models.JSONField(
        "Áreas que usa",
        default=list,
        help_text="Lista de tipos de máquina (ver AREAS).",
    )

    objects = ClaseQuerySet.as_manager()

    def clean(self):
        if self.hora_inicio and self.hora_fin and self.hora_fin <= self.hora_inicio:
            raise ValidationError(
                {"hora_fin": "La hora en que termina debe ser posterior a la de inicio."}
            )

    @property
    def nivel(self):
        return self.materia.periodo.nivel

    @property
    def horas(self):
        """Duración en horas."""
        inicio = datetime.combine(date.min, self.hora_inicio)
        fin = datetime.combine(date.min, self.hora_fin)
        return (fin - inicio).total_seconds() / 3600

    @property
    def horario(self):
        return f"{self.hora_inicio:%H:%M} a {self.hora_fin:%H:%M}"

    @property
    def areas_texto(self):
        titulos = dict(AREAS)
        return ", ".join(titulos.get(a, a) for a in self.areas)

    def __str__(self):
        grupo = f" {self.grupo}" if self.grupo else ""
        return f"{self.materia.nombre}{grupo}, {self.get_dia_display().lower()} de {self.horario}"

    class Meta:
        verbose_name = "Clase del taller"
        verbose_name_plural = "Clases del taller"
        ordering = ["dia", "hora_inicio", "materia__nombre", "grupo"]
        constraints = [
            models.UniqueConstraint(
                fields=["materia", "grupo", "dia", "hora_inicio"],
                name="clase_unica_por_grupo_y_hora",
            ),
            models.CheckConstraint(
                condition=models.Q(hora_fin__gt=models.F("hora_inicio")),
                name="clase_termina_despues_de_empezar",
            ),
        ]
