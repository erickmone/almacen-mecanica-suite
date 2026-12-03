from django.conf import settings
from django.db import models
from django.utils import timezone


class Vale(models.Model):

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

    # Referencias a los catálogos (materia vigente y profesor).
    # Pueden quedar vacías en vales anteriores a la fase 1.

    materia_catalogo = models.ForeignKey(
        "catalogos.Materia",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vales",
        verbose_name="Materia (catálogo)",
    )


    profesor = models.ForeignKey(
        "catalogos.Profesor",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vales",
        verbose_name="Profesor (catálogo)",
    )


    # Copia histórica en texto: se conserva aunque después cambie
    # o se borre la materia o el profesor del catálogo.

    materia = models.CharField(
        max_length=150,
        blank=True,
        default="",
        verbose_name="Materia",
    )


    profesor_responsable = models.CharField(
        max_length=150,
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
    # ATENCIÓN EN EL ALMACÉN (fase 2)
    # ============================================================

    # Máquina donde trabaja el alumno. La asigna el almacenista
    # al entregar el material.

    maquina = models.ForeignKey(
        "maquinas.Maquina",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vales",
        verbose_name="Máquina asignada",
    )


    preparado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vales_preparados",
        verbose_name="Preparado por",
    )


    entregado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vales_entregados",
        verbose_name="Entregado por",
    )


    recibido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vales_recibidos",
        verbose_name="Recibido por",
        help_text="Quien recibió la última devolución.",
    )


    # ============================================================
    # OBSERVACIONES
    # ============================================================

    observaciones = models.TextField(
        blank=True,
        verbose_name="Observaciones",
    )


    # ============================================================
    # AYUDAS PARA LAS PANTALLAS
    # ============================================================

    ESTADOS_ABIERTOS = (
        Estado.PENDIENTE,
        Estado.PREPARADO,
    )

    ESTADOS_PRESTADOS = (
        Estado.ENTREGADO,
        Estado.DEVOLUCION_PARCIAL,
    )

    @property
    def puede_prepararse(self):
        return self.estado == self.Estado.PENDIENTE

    @property
    def puede_entregarse(self):
        return self.estado in self.ESTADOS_ABIERTOS

    @property
    def puede_cancelarse(self):
        return self.estado in self.ESTADOS_ABIERTOS

    @property
    def puede_recibirse(self):
        return self.estado in self.ESTADOS_PRESTADOS

    @property
    def atrasado(self):
        """Pendiente o preparado con fecha de entrega ya pasada."""
        return (
            self.estado in self.ESTADOS_ABIERTOS
            and self.fecha_entrega_programada is not None
            and self.fecha_entrega_programada < timezone.localdate()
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
        help_text="Unidades que regresaron en buen estado.",
    )


    cantidad_danada = models.PositiveIntegerField(
        default=0,
        verbose_name="Cantidad dañada",
    )


    cantidad_perdida = models.PositiveIntegerField(
        default=0,
        verbose_name="Cantidad perdida",
    )


    # Se copia del material al entregar. Lo consumible no se devuelve.

    consumible = models.BooleanField(
        default=False,
        verbose_name="Consumible",
    )


    @property
    def cantidad_pendiente(self):
        """Unidades prestadas que aún no regresan (ni buenas ni reportadas)."""
        if self.consumible:
            return 0
        return max(
            self.cantidad_entregada
            - self.cantidad_devuelta
            - self.cantidad_danada
            - self.cantidad_perdida,
            0,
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