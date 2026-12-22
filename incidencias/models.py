"""Incidencias del taller y su seguimiento.

Los datos son los del formato «Reporte de Incidencias» de Excel: problema,
prioridad, fecha, creado por, asignado a, fecha de resolución y estado.
"""

from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils import timezone


class Incidencia(models.Model):

    class Prioridad(models.TextChoices):
        ALTA = "ALTA", "Alta"
        MEDIA = "MEDIA", "Media"
        BAJA = "BAJA", "Baja"

    class Estado(models.TextChoices):
        SIN_EMPEZAR = "SIN_EMPEZAR", "Sin empezar"
        EN_PROCESO = "EN_PROCESO", "En proceso"
        CERRADO = "CERRADO", "Cerrado"
        BLOQUEADO = "BLOQUEADO", "Bloqueado"

    class Origen(models.TextChoices):
        MANUAL = "MANUAL", "Reporte del personal"
        DANADO = "DANADO", "Material dañado"
        PERDIDO = "PERDIDO", "Material perdido"
        CHECKLIST = "CHECKLIST", "Checklist de máquina"

    folio = models.CharField(
        max_length=25,
        unique=True,
        null=True,
        blank=True,
        editable=False,
    )

    descripcion = models.TextField("Incidencia o problema")

    prioridad = models.CharField(
        max_length=10,
        choices=Prioridad.choices,
        default=Prioridad.MEDIA,
    )

    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.SIN_EMPEZAR,
    )

    origen = models.CharField(
        max_length=20,
        choices=Origen.choices,
        default=Origen.MANUAL,
        editable=False,
    )

    fecha_apertura = models.DateTimeField("Fecha", default=timezone.now)

    # Se pone sola al cerrar y se borra al reabrir (ver servicios.py).
    fecha_resolucion = models.DateTimeField("Fecha de resolución", null=True, blank=True)

    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incidencias_creadas",
    )

    asignado_a = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incidencias_asignadas",
        verbose_name="Asignado a",
    )

    # Con qué se relaciona (todo opcional).

    maquina = models.ForeignKey(
        "maquinas.Maquina",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incidencias",
        verbose_name="Máquina",
    )

    material = models.ForeignKey(
        "materiales.Material",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incidencias",
    )

    vale = models.ForeignKey(
        "vales.Vale",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incidencias",
    )

    alumno = models.ForeignKey(
        "alumnos.Alumno",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incidencias",
    )

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.folio:
            # El número sale del id, igual que en los vales.
            anio = timezone.localtime(self.fecha_apertura).year
            self.folio = f"INC-{anio}-{self.pk:06d}"
            type(self).objects.filter(pk=self.pk).update(folio=self.folio)

    def __str__(self):
        return self.folio or f"Incidencia {self.pk}"

    class Meta:
        verbose_name = "Incidencia"
        verbose_name_plural = "Incidencias"
        ordering = ["-fecha_apertura", "-id"]


class Seguimiento(models.Model):
    """Un comentario o un cambio en la incidencia. No se edita ni se borra."""

    incidencia = models.ForeignKey(
        Incidencia,
        on_delete=models.CASCADE,
        related_name="seguimientos",
    )

    fecha = models.DateTimeField(auto_now_add=True)

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="seguimientos_incidencia",
    )

    cambios = models.TextField(
        blank=True,
        help_text="Un cambio por renglón, por ejemplo «Estado: Sin empezar → En proceso».",
    )

    comentario = models.TextField(blank=True)

    def __str__(self):
        return f"{self.incidencia} · {self.fecha:%d/%m/%Y}"

    class Meta:
        verbose_name = "Seguimiento"
        verbose_name_plural = "Seguimientos"
        ordering = ["fecha", "id"]


def _ruta_foto(foto, nombre):
    return f"incidencias/{timezone.localdate():%Y/%m}/{uuid4().hex}.jpg"


class FotoIncidencia(models.Model):
    """Una foto del reporte o de un seguimiento. No se edita ni se borra.

    Los archivos no tienen dirección pública: los entrega ``views.foto``, que
    revisa el rol.
    """

    seguimiento = models.ForeignKey(
        Seguimiento,
        on_delete=models.CASCADE,
        related_name="fotos",
    )

    imagen = models.FileField(upload_to=_ruta_foto)

    miniatura = models.FileField(upload_to=_ruta_foto)

    def __str__(self):
        return f"Foto {self.pk} de {self.seguimiento.incidencia}"

    class Meta:
        verbose_name = "Foto"
        verbose_name_plural = "Fotos"
        ordering = ["id"]
