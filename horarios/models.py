"""Clases que usan el taller, por día y hora.

Cada clase cuelga de una materia, y la materia de un periodo. Por eso al
cerrar el periodo sus clases salen del horario sin borrarse.
"""

from datetime import datetime, date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Area(models.Model):
    """Lugar donde se da una clase: tornos, soldadura, un salón, etc.

    El encargado las administra. No se borran: se desactivan, para que las
    clases que ya las usan conserven su dato.
    """

    nombre = models.CharField(max_length=60, unique=True)

    es_taller = models.BooleanField(
        "Cuenta como uso del taller",
        default=True,
        help_text=(
            "Desmárcala en los salones: las clases que solo usan salón salen en "
            "el horario, pero no suman horas de uso del taller."
        ),
    )

    orden = models.PositiveSmallIntegerField(default=10)

    activa = models.BooleanField(
        default=True,
        help_text="Desmárcala para que ya no se pueda elegir en clases nuevas.",
    )

    def __str__(self):
        return self.nombre

    class Meta:
        verbose_name = "Área"
        verbose_name_plural = "Áreas"
        ordering = ["orden", "nombre"]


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
        return self.select_related(
            "materia__periodo__nivel", "profesor"
        ).prefetch_related("areas")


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

    areas = models.ManyToManyField(
        Area,
        related_name="clases",
        verbose_name="Áreas que usa",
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
        return ", ".join(a.nombre for a in self.areas.all())

    @property
    def usa_taller(self):
        return any(a.es_taller for a in self.areas.all())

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


class SesionClase(models.Model):
    """Si una clase se dio o no en una fecha.

    Sin registro se supone que sí se dio; solo se guarda cuando alguien
    marca que no.
    """

    clase = models.ForeignKey(Clase, on_delete=models.CASCADE, related_name="sesiones")

    fecha = models.DateField()

    impartida = models.BooleanField(default=True)

    motivo = models.CharField(max_length=150, blank=True)

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="sesiones_registradas",
    )

    def __str__(self):
        return f"{self.clase}, {self.fecha:%d/%m/%Y}: {'sí' if self.impartida else 'no'} se dio"

    class Meta:
        verbose_name = "Sesión de clase"
        verbose_name_plural = "Sesiones de clase"
        ordering = ["-fecha"]
        constraints = [
            models.UniqueConstraint(fields=["clase", "fecha"], name="sesion_unica_por_clase_y_fecha"),
        ]
