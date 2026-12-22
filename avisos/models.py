"""Destinatarios de los avisos y registro de cada mensaje enviado."""

from django.db import models


class Canal(models.TextChoices):
    TELEGRAM = "TELEGRAM", "Telegram"
    # WHATSAPP = "WHATSAPP", "WhatsApp"   <- se agregará después


class Destinatario(models.Model):
    """Persona que recibe avisos en su teléfono."""

    nombre = models.CharField(max_length=100)
    canal = models.CharField(
        max_length=20,
        choices=Canal.choices,
        default=Canal.TELEGRAM,
    )
    chat_id = models.CharField(
        "número de chat",
        max_length=40,
        help_text=(
            "En Telegram es el número que da el comando "
            "«python manage.py telegram_chats» después de que la persona "
            "le escribe al bot. Ejemplo: 123456789."
        ),
    )
    activo = models.BooleanField(
        default=True,
        help_text="Desmárcalo para dejar de enviarle avisos sin borrarlo.",
    )
    recibe_vales_nuevos = models.BooleanField(
        "recibe aviso de vale nuevo",
        default=True,
    )
    recibe_resumen = models.BooleanField(
        "recibe resumen de las 20:00",
        default=True,
    )
    recibe_incidencias = models.BooleanField(
        "recibe incidencias de prioridad alta",
        default=True,
    )
    recibe_mantenimiento = models.BooleanField(
        "recibe avisos de mantenimiento",
        default=True,
    )
    notas = models.CharField(max_length=200, blank=True)
    fecha_alta = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "destinatario de avisos"
        verbose_name_plural = "destinatarios de avisos"
        constraints = [
            models.UniqueConstraint(
                fields=["canal", "chat_id"],
                name="destinatario_unico_por_canal",
            )
        ]

    def __str__(self):
        return f"{self.nombre} ({self.get_canal_display()})"


class Aviso(models.Model):
    """Registro de un mensaje: a quién, qué y si llegó."""

    class Tipo(models.TextChoices):
        VALE_NUEVO = "VALE_NUEVO", "Vale nuevo"
        RESUMEN = "RESUMEN", "Resumen de las 20:00"
        INCIDENCIA = "INCIDENCIA", "Incidencia de prioridad alta"
        MANTENIMIENTO = "MANTENIMIENTO", "Mantenimiento de máquinas"
        PRUEBA = "PRUEBA", "Mensaje de prueba"

    class Estado(models.TextChoices):
        ENVIADO = "ENVIADO", "Enviado"
        FALLIDO = "FALLIDO", "Falló"

    destinatario = models.ForeignKey(
        Destinatario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="avisos",
    )
    # Copia del nombre para que el historial se entienda aunque se borre
    # al destinatario.
    nombre_destinatario = models.CharField(max_length=100)
    canal = models.CharField(max_length=20, choices=Canal.choices)
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    vale = models.ForeignKey(
        "vales.Vale",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="avisos",
    )
    texto = models.TextField()
    estado = models.CharField(max_length=20, choices=Estado.choices)
    error = models.TextField(blank=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "aviso enviado"
        verbose_name_plural = "historial de avisos"

    def __str__(self):
        return f"{self.get_tipo_display()} a {self.nombre_destinatario}"
