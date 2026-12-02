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