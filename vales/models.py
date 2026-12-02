from django.db import models
from django.utils import timezone


class Vale(models.Model):

    # ============================================================
    # PROFESORES RESPONSABLES
    # ============================================================

    class ProfesorResponsable(models.TextChoices):

        MANUEL_CASTILLO = (
            "MANUEL_CASTILLO",
            "Ing. Manuel Castillo",
        )

        MARCELINO_RODRIGUEZ = (
            "MARCELINO_RODRIGUEZ",
            "Marcelino Rodríguez",
        )

        ERICK_MORENO = (
            "ERICK_MORENO",
            "Erick Moreno",
        )

        RODOLFO = (
            "RODOLFO",
            "Rodolfo",
        )

        CRISTY = (
            "CRISTY",
            "Cristy",
        )

        MAR = (
            "MAR",
            "Mar",
        )

        MANUEL_LEYVA = (
            "MANUEL_LEYVA",
            "Manuel Leyva",
        )


    # ============================================================
    # ESTADOS DEL VALE
    # ============================================================

    class Estado(models.TextChoices):

        PENDIENTE = (
            "PENDIENTE",
            "Pendiente",
        )

        PREPARADO = (
            "PREPARADO",
            "Preparado",
        )

        ENTREGADO = (
            "ENTREGADO",
            "Entregado",
        )

        DEVOLUCION_PARCIAL = (
            "DEVOLUCION_PARCIAL",
            "Devolución parcial",
        )

        DEVUELTO = (
            "DEVUELTO",
            "Devuelto",
        )

        CANCELADO = (
            "CANCELADO",
            "Cancelado",
        )


    # ============================================================
    # INFORMACIÓN GENERAL DEL VALE
    # ============================================================

    folio = models.CharField(
        max_length=25,
        unique=True,
        null=True,
        blank=True,
        editable=False,
    )


    alumno = models.ForeignKey(
        "alumnos.Alumno",
        on_delete=models.PROTECT,
        related_name="vales",
        verbose_name="Alumno",
    )


    # ============================================================
    # DATOS DE LA PRÁCTICA
    # ============================================================

    materia = models.CharField(
        max_length=150,
        blank=True,
        default="",
        verbose_name="Materia",
    )


    profesor_responsable = models.CharField(
        max_length=40,
        choices=ProfesorResponsable.choices,
        blank=True,
        default="",
        verbose_name="Profesor responsable",
    )


    # Día en que el alumno deberá recoger el material.
    # Normalmente será el día siguiente a la solicitud.

    fecha_entrega_programada = models.DateField(
        null=True,
        blank=True,
        verbose_name="Fecha programada de entrega",
    )


    # ============================================================
    # ESTADO
    # ============================================================

    estado = models.CharField(
        max_length=30,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
        verbose_name="Estado",
    )


    # ============================================================
    # FECHAS
    # ============================================================

    fecha_solicitud = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Fecha de solicitud",
    )


    fecha_preparado = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Fecha de preparación",
    )


    fecha_entrega = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Fecha de entrega",
    )


    fecha_cierre = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Fecha de cierre",
    )


    # ============================================================
    # OBSERVACIONES
    # ============================================================

    observaciones = models.TextField(
        blank=True,
        verbose_name="Observaciones",
    )


    # ============================================================
    # GENERACIÓN AUTOMÁTICA DEL FOLIO
    # ============================================================

    def save(self, *args, **kwargs):

        # Primero guardamos para obtener:
        # self.pk
        # self.fecha_solicitud

        super().save(*args, **kwargs)


        # Si todavía no existe folio, lo generamos.

        if not self.folio:

            fecha_local = timezone.localtime(
                self.fecha_solicitud
            )

            folio = (
                f"VA-"
                f"{fecha_local.year}-"
                f"{self.pk:06d}"
            )

            type(self).objects.filter(
                pk=self.pk
            ).update(
                folio=folio
            )

            self.folio = folio


    # ============================================================
    # REPRESENTACIÓN
    # ============================================================

    def __str__(self):

        if self.folio:
            return self.folio

        return f"Vale {self.pk}"


    # ============================================================
    # CONFIGURACIÓN
    # ============================================================

    class Meta:

        ordering = [
            "-fecha_solicitud"
        ]

        verbose_name = "Vale"
        verbose_name_plural = "Vales"



# =================================================================
# DETALLE DEL VALE
# =================================================================

class DetalleVale(models.Model):


    # =============================================================
    # ESTADOS DE CADA MATERIAL
    # =============================================================

    class Estado(models.TextChoices):

        SOLICITADO = (
            "SOLICITADO",
            "Solicitado",
        )

        ENTREGADO = (
            "ENTREGADO",
            "Entregado",
        )

        DEVUELTO = (
            "DEVUELTO",
            "Devuelto",
        )

        DANADO = (
            "DANADO",
            "Dañado",
        )

        PERDIDO = (
            "PERDIDO",
            "Perdido",
        )


    # =============================================================
    # RELACIONES
    # =============================================================

    vale = models.ForeignKey(
        Vale,
        on_delete=models.CASCADE,
        related_name="detalles",
        verbose_name="Vale",
    )


    material = models.ForeignKey(
        "materiales.Material",
        on_delete=models.PROTECT,
        related_name="detalles_vale",
        verbose_name="Material",
    )


    # =============================================================
    # COPIA HISTÓRICA
    # =============================================================
    #
    # Estos campos conservan la información original del material
    # aunque posteriormente se modifique el catálogo.
    #

    nombre_material = models.CharField(
        max_length=150,
        verbose_name="Nombre del material",
    )


    nombre_seccion = models.CharField(
        max_length=100,
        verbose_name="Sección",
    )


    color_seccion = models.CharField(
        max_length=7,
        default="#FFFFFF",
        verbose_name="Color de sección",
    )


    tipo_material = models.CharField(
        max_length=20,
        verbose_name="Tipo de material",
    )


    # =============================================================
    # CANTIDADES
    # =============================================================

    cantidad_solicitada = models.PositiveIntegerField(
        default=1,
        verbose_name="Cantidad solicitada",
    )


    cantidad_entregada = models.PositiveIntegerField(
        default=0,
        verbose_name="Cantidad entregada",
    )


    cantidad_devuelta = models.PositiveIntegerField(
        default=0,
        verbose_name="Cantidad devuelta",
    )


    # =============================================================
    # ESTADO
    # =============================================================

    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.SOLICITADO,
        verbose_name="Estado",
    )


    # =============================================================
    # CONTENIDO DEL KIT
    # =============================================================

    contenido_kit = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Contenido del kit",
    )


    # =============================================================
    # OBSERVACIONES
    # =============================================================

    observaciones = models.TextField(
        blank=True,
        verbose_name="Observaciones",
    )


    # =============================================================
    # REPRESENTACIÓN
    # =============================================================

    def __str__(self):

        return (
            f"{self.vale.folio} - "
            f"{self.nombre_material}"
        )


    # =============================================================
    # CONFIGURACIÓN
    # =============================================================

    class Meta:

        verbose_name = "Detalle de vale"
        verbose_name_plural = "Detalles de vale"