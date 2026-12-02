from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


# =================================================================
# NIVEL EDUCATIVO
# =================================================================
#
# Bachillerato Tecnológico, Técnico Superior Universitario,
# Ingeniería y Centro de Capacitación. Cada nivel trabaja con un
# tipo de periodo distinto (semestre, cuatrimestre o curso).
#

class Nivel(models.Model):

    class TipoPeriodo(models.TextChoices):
        SEMESTRE = "SEMESTRE", "Semestre"
        CUATRIMESTRE = "CUATRIMESTRE", "Cuatrimestre"
        CURSO = "CURSO", "Curso"

    nombre = models.CharField(
        max_length=100,
        unique=True,
    )

    clave = models.CharField(
        max_length=10,
        unique=True,
        help_text="Abreviatura corta, por ejemplo BT o TSU.",
    )

    tipo_periodo = models.CharField(
        "Tipo de periodo",
        max_length=20,
        choices=TipoPeriodo.choices,
    )

    orden = models.PositiveSmallIntegerField(default=0)

    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre

    class Meta:
        verbose_name = "Nivel educativo"
        verbose_name_plural = "Niveles educativos"
        ordering = ["orden", "nombre"]


# =================================================================
# CARRERA / ESPECIALIDAD
# =================================================================

class Carrera(models.Model):

    nivel = models.ForeignKey(
        Nivel,
        on_delete=models.PROTECT,
        related_name="carreras",
    )

    nombre = models.CharField(max_length=150)

    activa = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.nombre} ({self.nivel.clave})"

    class Meta:
        verbose_name = "Carrera o especialidad"
        verbose_name_plural = "Carreras y especialidades"
        ordering = ["nivel__orden", "nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["nivel", "nombre"],
                name="carrera_unica_por_nivel",
            ),
        ]


# =================================================================
# PERIODO ESCOLAR
# =================================================================
#
# Las materias cuelgan de un periodo. Cuando el periodo termina
# (o se cierra a mano), sus materias dejan de aparecer en la
# solicitud de vales, pero se conservan para los reportes.
#

class PeriodoQuerySet(models.QuerySet):

    def vigentes(self, fecha=None):
        fecha = fecha or timezone.localdate()
        return self.filter(
            cerrado=False,
            fecha_inicio__lte=fecha,
            fecha_fin__gte=fecha,
        )


class Periodo(models.Model):

    nivel = models.ForeignKey(
        Nivel,
        on_delete=models.PROTECT,
        related_name="periodos",
    )

    nombre = models.CharField(
        max_length=100,
        help_text="Por ejemplo: Enero-Junio 2027, Ene-Abr 2027 o Curso de soldadura marzo.",
    )

    fecha_inicio = models.DateField("Fecha de inicio")

    fecha_fin = models.DateField("Fecha de fin")

    cerrado = models.BooleanField(
        default=False,
        help_text="Un periodo cerrado ya no muestra sus materias aunque no haya llegado su fecha de fin.",
    )

    objects = PeriodoQuerySet.as_manager()

    def clean(self):
        if (
            self.fecha_inicio
            and self.fecha_fin
            and self.fecha_fin < self.fecha_inicio
        ):
            raise ValidationError(
                {"fecha_fin": "La fecha de fin no puede ser anterior a la de inicio."}
            )

    @property
    def vigente(self):
        hoy = timezone.localdate()
        return (
            not self.cerrado
            and self.fecha_inicio <= hoy <= self.fecha_fin
        )

    def __str__(self):
        return f"{self.nivel.clave} · {self.nombre}"

    class Meta:
        verbose_name = "Periodo escolar"
        verbose_name_plural = "Periodos escolares"
        ordering = ["-fecha_inicio", "nivel__orden"]


# =================================================================
# PROFESOR
# =================================================================

class Profesor(models.Model):

    nombre = models.CharField(
        "Nombre como aparece en el vale",
        max_length=150,
        unique=True,
    )

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="profesor",
        help_text="Opcional: cuenta del sistema si el profesor también entra al panel del personal.",
    )

    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre

    class Meta:
        verbose_name = "Profesor"
        verbose_name_plural = "Profesores"
        ordering = ["nombre"]


# =================================================================
# MATERIA
# =================================================================

class MateriaQuerySet(models.QuerySet):

    def vigentes(self, fecha=None):
        fecha = fecha or timezone.localdate()
        return self.filter(
            activa=True,
            periodo__cerrado=False,
            periodo__fecha_inicio__lte=fecha,
            periodo__fecha_fin__gte=fecha,
        )


class Materia(models.Model):

    nombre = models.CharField(max_length=150)

    periodo = models.ForeignKey(
        Periodo,
        on_delete=models.PROTECT,
        related_name="materias",
    )

    carrera = models.ForeignKey(
        Carrera,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="materias",
    )

    profesores = models.ManyToManyField(
        Profesor,
        blank=True,
        related_name="materias",
        help_text="Profesores que pueden aparecer como responsables en el vale de esta materia.",
    )

    usa_taller = models.BooleanField(
        "Usa el taller de mecánica",
        default=True,
    )

    activa = models.BooleanField(default=True)

    objects = MateriaQuerySet.as_manager()

    @property
    def nivel(self):
        return self.periodo.nivel

    def __str__(self):
        return f"{self.nombre} ({self.periodo.nivel.clave})"

    class Meta:
        verbose_name = "Materia o curso"
        verbose_name_plural = "Materias y cursos"
        ordering = ["periodo__nivel__orden", "nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["periodo", "nombre"],
                name="materia_unica_por_periodo",
            ),
        ]
