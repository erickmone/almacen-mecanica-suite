"""Máquinas del taller.

En la fase 2 solo se usa para que el almacenista asigne la máquina donde
trabajará el alumno al entregar el vale. En la fase 6 se agregan los
checklists y los relojes de mantenimiento.
"""

from django.db import models


class MaquinaQuerySet(models.QuerySet):

    def disponibles(self):
        return self.filter(activa=True, estado=Maquina.Estado.OPERATIVA)


class Maquina(models.Model):

    class Tipo(models.TextChoices):
        TORNO = "TORNO", "Torno"
        TALADRO_FRESADOR = "TALADRO_FRESADOR", "Taladro fresador"
        FRESADORA = "FRESADORA", "Fresadora"
        SOLDADORA = "SOLDADORA", "Soldadora"
        OTRA = "OTRA", "Otra"

    class Estado(models.TextChoices):
        OPERATIVA = "OPERATIVA", "Operativa"
        MANTENIMIENTO = "MANTENIMIENTO", "En mantenimiento"
        FUERA_SERVICIO = "FUERA_SERVICIO", "Fuera de servicio"

    tipo = models.CharField(max_length=20, choices=Tipo.choices)

    numero = models.PositiveSmallIntegerField(
        "Número",
        help_text="El número pintado en la máquina, por ejemplo 3 para el Torno 3.",
    )

    descripcion = models.CharField(
        "Marca o modelo",
        max_length=150,
        blank=True,
    )

    seccion = models.ForeignKey(
        "materiales.SeccionMaterial",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="maquinas",
        verbose_name="Sección de material",
        help_text="Sección del vale que se trabaja en esta máquina. Sirve para sugerirla al entregar.",
    )

    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.OPERATIVA,
        help_text="Solo las máquinas operativas se pueden asignar en un vale.",
    )

    notas = models.TextField(blank=True)

    activa = models.BooleanField(
        default=True,
        help_text="Desmárcala si la máquina ya no está en el taller.",
    )

    objects = MaquinaQuerySet.as_manager()

    @property
    def disponible(self):
        return self.activa and self.estado == self.Estado.OPERATIVA

    def __str__(self):
        return f"{self.get_tipo_display()} {self.numero}"

    class Meta:
        verbose_name = "Máquina"
        verbose_name_plural = "Máquinas"
        ordering = ["tipo", "numero"]
        constraints = [
            models.UniqueConstraint(
                fields=["tipo", "numero"],
                name="maquina_unica_por_tipo_y_numero",
            ),
        ]
