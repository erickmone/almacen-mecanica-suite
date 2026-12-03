from django.conf import settings
from django.db import models


class MovimientoInventario(models.Model):
    """Cada cambio en la existencia de un material queda registrado aquí.

    ``cantidad`` siempre es positiva (las unidades que se movieron) y
    ``existencia_anterior`` / ``existencia_nueva`` dicen cómo quedó el
    almacén. Los préstamos de materiales que aún no tienen conteo no se
    registran porque no hay existencia que mover.
    """

    class Tipo(models.TextChoices):
        ENTRADA = "ENTRADA", "Entrada"
        SALIDA = "SALIDA", "Préstamo"
        DEVOLUCION = "DEVOLUCION", "Devolución"
        CONSUMO = "CONSUMO", "Consumo"
        DANO_PERDIDA = "DANO_PERDIDA", "Dañado o perdido en préstamo"
        BAJA = "BAJA", "Baja"
        AJUSTE = "AJUSTE", "Ajuste por conteo"

    material = models.ForeignKey(
        "materiales.Material",
        on_delete=models.PROTECT,
        related_name="movimientos",
    )

    tipo = models.CharField(max_length=20, choices=Tipo.choices)

    cantidad = models.PositiveIntegerField()

    existencia_anterior = models.PositiveIntegerField(null=True, blank=True)

    existencia_nueva = models.PositiveIntegerField(null=True, blank=True)

    vale = models.ForeignKey(
        "vales.Vale",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos",
    )

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos_inventario",
    )

    nota = models.CharField(max_length=250, blank=True)

    fecha = models.DateTimeField(auto_now_add=True)

    @property
    def diferencia(self):
        if self.existencia_anterior is None or self.existencia_nueva is None:
            return 0
        return self.existencia_nueva - self.existencia_anterior

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.material.nombre} · {self.cantidad}"

    class Meta:
        verbose_name = "Movimiento de inventario"
        verbose_name_plural = "Movimientos de inventario"
        ordering = ["-fecha", "-id"]
