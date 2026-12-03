from django.db import models


class SeccionMaterial(models.Model):

    nombre = models.CharField(
        max_length=100,
        unique=True,
        verbose_name="Nombre",
    )

    slug = models.SlugField(
        max_length=100,
        unique=True,
    )

    descripcion = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Descripción",
    )

    color_fondo = models.CharField(
        max_length=7,
        default="#FFFFFF",
        verbose_name="Color de fondo",
    )

    orden = models.PositiveSmallIntegerField(
        default=0,
    )

    activa = models.BooleanField(
        default=True,
    )

    def __str__(self):
        return self.nombre

    class Meta:
        verbose_name = "Sección de material"
        verbose_name_plural = "Secciones de material"
        ordering = ["orden", "nombre"]

class Material(models.Model):

    TIPO_INDIVIDUAL = "INDIVIDUAL"
    TIPO_KIT = "KIT"

    TIPOS = [
        (TIPO_INDIVIDUAL, "Material individual"),
        (TIPO_KIT, "Kit"),
    ]

    seccion = models.ForeignKey(
        SeccionMaterial,
        on_delete=models.CASCADE,
        related_name="materiales",
        verbose_name="Sección",
    )

    nombre = models.CharField(
        max_length=150,
        verbose_name="Nombre",
    )

    tipo = models.CharField(
        max_length=20,
        choices=TIPOS,
        default=TIPO_INDIVIDUAL,
    )

    permite_cantidad = models.BooleanField(
        default=True,
        verbose_name="Permite solicitar varias unidades",
    )

    orden = models.PositiveSmallIntegerField(
        default=0,
    )

    activo = models.BooleanField(
        default=True,
    )

    # ------------------------------------------------------------
    # INVENTARIO (fase 2)
    # ------------------------------------------------------------
    #
    # "existencia" son las unidades que hay en el almacén en este
    # momento (no cuenta lo que está prestado). Vacío significa que
    # todavía no se ha hecho el conteo de ese material: mientras
    # tanto se presta sin descontar nada.
    #
    # La existencia solo cambia con movimientos de inventario
    # (pantalla de Inventario), para que siempre quede registro.

    existencia = models.PositiveIntegerField(
        "Unidades en almacén",
        null=True,
        blank=True,
        editable=False,
    )

    stock_minimo = models.PositiveIntegerField(
        "Existencia mínima",
        default=0,
        help_text="Si la existencia baja de este número, sale como stock bajo. 0 = sin aviso.",
    )

    consumible = models.BooleanField(
        default=False,
        help_text="Se gasta al usarse (electrodos, lijas...). No se espera devolución.",
    )

    ubicacion = models.CharField(
        "Ubicación",
        max_length=100,
        blank=True,
        help_text="Anaquel, gaveta o caja donde se guarda.",
    )

    @property
    def lleva_conteo(self):
        return self.existencia is not None

    @property
    def stock_bajo(self):
        return (
            self.existencia is not None
            and self.stock_minimo > 0
            and self.existencia < self.stock_minimo
        )

    def __str__(self):
        return f"{self.seccion.nombre} - {self.nombre}"

    class Meta:
        verbose_name = "Material"
        verbose_name_plural = "Materiales"

        ordering = [
            "seccion__orden",
            "orden",
            "nombre",
        ]


class ComponenteKit(models.Model):

    kit = models.ForeignKey(
        Material,
        on_delete=models.CASCADE,
        related_name="componentes",
    )

    nombre = models.CharField(
        max_length=150,
    )

    cantidad = models.PositiveSmallIntegerField(
        default=1,
    )

    orden = models.PositiveSmallIntegerField(
        default=0,
    )

    def __str__(self):
        return f"{self.cantidad} × {self.nombre}"

    class Meta:
        verbose_name = "Componente de kit"
        verbose_name_plural = "Componentes de kit"

        ordering = [
            "orden",
            "nombre",
        ]