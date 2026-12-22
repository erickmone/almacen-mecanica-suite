"""Lo que un alumno debe reponer al almacén.

El material prestado que todavía no regresa no se guarda aquí: se calcula de los
vales. Aquí está lo que ya no va a regresar igual (se perdió o se dañó) y lo que
el almacén anota a mano.
"""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Adeudo(models.Model):

    class Motivo(models.TextChoices):
        PERDIDO = "PERDIDO", "Material perdido"
        DANADO = "DANADO", "Material dañado"
        NO_DEVUELTO = "NO_DEVUELTO", "No lo devolvió"
        OTRO = "OTRO", "Otro"

    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        SALDADO = "SALDADO", "Saldado"
        CANCELADO = "CANCELADO", "Cancelado"

    folio = models.CharField(max_length=25, unique=True, null=True, blank=True, editable=False)

    alumno = models.ForeignKey(
        "alumnos.Alumno", on_delete=models.PROTECT, related_name="adeudos",
    )

    # Se copia del material para que no cambie si después le cambian el nombre.
    concepto = models.CharField("Qué debe", max_length=200)

    material = models.ForeignKey(
        "materiales.Material", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="adeudos",
    )

    cantidad = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    motivo = models.CharField(max_length=15, choices=Motivo.choices, default=Motivo.PERDIDO)

    # Solo es un dato: el sistema no cobra ni lleva pagos.
    costo = models.DecimalField(
        "Costo", max_digits=9, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )

    fecha = models.DateField(default=timezone.localdate)

    nota = models.TextField(blank=True)

    vale = models.ForeignKey(
        "vales.Vale", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="adeudos",
    )

    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)

    creado = models.DateTimeField(auto_now_add=True)

    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="adeudos_creados",
    )

    # Cuándo y quién lo marcó como saldado o cancelado, y por qué.
    fecha_cierre = models.DateTimeField(null=True, blank=True)

    cerrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="adeudos_cerrados",
    )

    nota_cierre = models.TextField(blank=True)

    @property
    def pendiente(self):
        return self.estado == self.Estado.PENDIENTE

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.folio:
            # El número sale del id, igual que en los vales.
            self.folio = f"AD-{timezone.localtime(self.creado).year}-{self.pk:06d}"
            type(self).objects.filter(pk=self.pk).update(folio=self.folio)

    def __str__(self):
        return self.folio or f"Adeudo {self.pk}"

    class Meta:
        verbose_name = "Adeudo"
        verbose_name_plural = "Adeudos"
        ordering = ["-fecha", "-id"]
