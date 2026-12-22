"""Máquinas del taller: fichas, checklists, horas de uso y mantenimiento.

El almacenista asigna la máquina al entregar el vale. De ahí salen las horas
de uso, y esas horas mueven los relojes de mantenimiento. Las reglas están en
``servicios.py``.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import DecimalField, F, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone


def _suma_de_horas(**filtros):
    """Horas de uso que cuentan para la máquina de cada renglón."""
    return Coalesce(
        Subquery(
            UsoMaquina.objects.filter(anulado=False, **filtros)
            .order_by()
            .values("maquina")
            .annotate(suma=Sum("horas"))
            .values("suma")
        ),
        Value(Decimal(0)),
        output_field=DecimalField(max_digits=10, decimal_places=2),
    )


class MaquinaQuerySet(models.QuerySet):

    def con_horas(self):
        """Agrega ``horas_totales``: las iniciales más las registradas."""
        return self.annotate(
            horas_totales=F("horas_iniciales") + _suma_de_horas(maquina=OuterRef("pk"))
        )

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

    horas_iniciales = models.DecimalField(
        "Horas de uso iniciales",
        max_digits=8,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        help_text="Horas que la máquina ya llevaba antes de usar este sistema. Déjalo en 0 si no se sabe.",
    )

    notas = models.TextField(blank=True)

    activa = models.BooleanField(
        default=True,
        help_text="Desmárcala si la máquina ya no está en el taller.",
    )

    objects = MaquinaQuerySet.as_manager()

    def save(self, *args, update_fields=None, **kwargs):
        with transaction.atomic():
            super().save(*args, update_fields=update_fields, **kwargs)
            if update_fields is None or "estado" in update_fields:
                self._anotar_estado()

    def _anotar_estado(self):
        """Deja historial si el estado cambió, sin importar desde qué pantalla."""
        ultimo = self.cambios_estado.last()
        if ultimo is None or ultimo.estado != self.estado:
            self.cambios_estado.create(estado=self.estado, desde=timezone.now())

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


class CambioEstado(models.Model):
    """Desde cuándo está una máquina en un estado.

    Se guarda solo (ver ``Maquina.save``) y sirve para contar los días fuera
    de servicio. Cada estado dura hasta el siguiente cambio.
    """

    maquina = models.ForeignKey(
        Maquina, on_delete=models.CASCADE, related_name="cambios_estado",
    )

    estado = models.CharField(max_length=20, choices=Maquina.Estado.choices)

    desde = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.maquina}: {self.get_estado_display()} desde {self.desde:%d/%m/%Y}"

    class Meta:
        verbose_name = "Cambio de estado"
        verbose_name_plural = "Cambios de estado"
        ordering = ["desde", "id"]


# =================================================================
# CHECKLISTS
# =================================================================

class PuntoChecklist(models.Model):
    """Un renglón del formato de revisión de un tipo de máquina.

    El encargado los administra. No se borran: se desactivan. Las revisiones
    guardan su propia copia del texto, así que cambiar un punto no las altera.
    """

    tipo = models.CharField("Tipo de máquina", max_length=20, choices=Maquina.Tipo.choices)

    seccion = models.CharField("Parte de la máquina", max_length=100)

    referencia = models.CharField("No. ref.", max_length=10, blank=True)

    texto = models.CharField("Punto a revisar", max_length=200)

    orden = models.PositiveSmallIntegerField(
        default=1000,
        help_text="Los puntos salen de menor a mayor. Deja juntos los de la misma parte.",
    )

    activo = models.BooleanField(
        default=True,
        help_text="Desmárcalo para que ya no salga en revisiones nuevas.",
    )

    def __str__(self):
        return f"{self.referencia} {self.texto}".strip()

    class Meta:
        verbose_name = "Punto de checklist"
        verbose_name_plural = "Puntos de checklist"
        ordering = ["tipo", "orden", "id"]


class Checklist(models.Model):
    """Una revisión hecha a una máquina. No se edita ni se borra."""

    maquina = models.ForeignKey(
        Maquina, on_delete=models.PROTECT, related_name="checklists",
    )

    fecha = models.DateField("Fecha de revisión", default=timezone.localdate)

    proxima_fecha = models.DateField("Próxima revisión", null=True, blank=True)

    reviso = models.CharField("Quién revisó", max_length=150)

    cargo = models.CharField("Grado y grupo o cargo", max_length=100, blank=True)

    supervisor = models.CharField("Supervisor a cargo", max_length=150, blank=True)

    observaciones = models.TextField("Observaciones generales", blank=True)

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="checklists_registrados",
    )

    creado = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.maquina}, revisión del {self.fecha:%d/%m/%Y}"

    class Meta:
        verbose_name = "Checklist"
        verbose_name_plural = "Checklists"
        ordering = ["-fecha", "-id"]


class RespuestaChecklist(models.Model):

    class Resultado(models.TextChoices):
        BIEN = "BIEN", "Bien"
        MAL = "MAL", "Mal"

    checklist = models.ForeignKey(
        Checklist, on_delete=models.CASCADE, related_name="respuestas",
    )

    punto = models.ForeignKey(
        PuntoChecklist, on_delete=models.SET_NULL, null=True, related_name="respuestas",
    )

    # Copia del punto como estaba el día de la revisión.
    seccion = models.CharField(max_length=100)
    referencia = models.CharField(max_length=10, blank=True)
    texto = models.CharField(max_length=200)

    resultado = models.CharField(max_length=10, choices=Resultado.choices)

    grave = models.BooleanField(default=False)

    observacion = models.CharField(max_length=300, blank=True)

    incidencia = models.ForeignKey(
        "incidencias.Incidencia",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="respuestas_checklist",
    )

    class Meta:
        verbose_name = "Respuesta de checklist"
        verbose_name_plural = "Respuestas de checklist"
        ordering = ["id"]


# =================================================================
# HORAS DE USO
# =================================================================

class UsoMaquina(models.Model):
    """Horas que trabajó una máquina.

    Los vales de la misma clase, el mismo día y en la misma máquina comparten
    un solo registro, para que sus horas cuenten una vez.
    """

    class Origen(models.TextChoices):
        CLASE = "CLASE", "Clase del horario"
        VALE = "VALE", "Entrega y devolución"
        MANUAL = "MANUAL", "Anotado a mano"

    maquina = models.ForeignKey(Maquina, on_delete=models.PROTECT, related_name="usos")

    fecha = models.DateField(default=timezone.localdate)

    horas = models.DecimalField(
        max_digits=6, decimal_places=2, validators=[MinValueValidator(0)],
    )

    # ``inicio`` queda vacío si solo se anotaron las horas. ``fin`` dice si el
    # uso fue antes o después del último mantenimiento.
    inicio = models.DateTimeField(null=True, blank=True)
    fin = models.DateTimeField(default=timezone.now)

    origen = models.CharField(max_length=10, choices=Origen.choices)

    clase = models.ForeignKey(
        "horarios.Clase",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="usos_maquina",
    )

    vales = models.ManyToManyField("vales.Vale", blank=True, related_name="usos_maquina")

    corregido = models.BooleanField(
        default=False, help_text="Alguien escribió las horas en lugar de dejar las calculadas.",
    )

    anulado = models.BooleanField(
        default=False, help_text="No suma: la clase se marcó como no impartida.",
    )

    nota = models.CharField(max_length=200, blank=True)

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="usos_maquina_registrados",
    )

    def __str__(self):
        return f"{self.maquina}, {self.fecha:%d/%m/%Y}: {self.horas} h"

    class Meta:
        verbose_name = "Uso de máquina"
        verbose_name_plural = "Usos de máquina"
        ordering = ["-fecha", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["maquina", "clase", "fecha"],
                name="uso_unico_por_maquina_y_clase",
            ),
        ]


# =================================================================
# MANTENIMIENTO
# =================================================================

class RelojQuerySet(models.QuerySet):

    def con_horas(self):
        """Agrega ``horas_uso``: las que lleva desde el último mantenimiento."""
        return self.select_related("maquina").annotate(
            horas_uso=F("horas_previas") + _suma_de_horas(
                maquina=OuterRef("maquina"), fin__gt=OuterRef("desde"),
            )
        )

    def en_marcha(self):
        return self.filter(activo=True, maquina__activa=True)


class RelojMantenimiento(models.Model):
    """Una tarea que se repite cada cierto número de horas, de días o ambos."""

    class Nivel(models.IntegerChoices):
        EN_ORDEN = 0, "En orden"
        POR_VENCER = 1, "Por vencer"
        VENCIDO = 2, "Vencido"

    maquina = models.ForeignKey(Maquina, on_delete=models.PROTECT, related_name="relojes")

    tarea = models.CharField(max_length=150)

    cada_horas = models.PositiveIntegerField(
        "Cada cuántas horas de uso", null=True, blank=True, validators=[MinValueValidator(1)],
    )

    cada_dias = models.PositiveIntegerField(
        "Cada cuántos días", null=True, blank=True, validators=[MinValueValidator(1)],
    )

    desde = models.DateTimeField(
        "Último mantenimiento", default=timezone.now,
    )

    horas_previas = models.DecimalField(
        "Horas que ya lleva",
        max_digits=8,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        help_text="Horas de uso desde el último mantenimiento que el sistema no registró.",
    )

    # Hasta qué nivel ya se avisó, para no repetir el mensaje.
    avisado = models.PositiveSmallIntegerField(
        choices=Nivel.choices, default=Nivel.EN_ORDEN, editable=False,
    )

    activo = models.BooleanField(
        default=True, help_text="Desmárcalo para detener este reloj sin perder su historial.",
    )

    objects = RelojQuerySet.as_manager()

    # Las propiedades de avance necesitan ``horas_uso`` (ver con_horas).

    @property
    def dias(self):
        return max((timezone.localdate() - timezone.localdate(self.desde)).days, 0)

    @property
    def avance(self):
        """Porcentaje recorrido: el mayor entre horas y días."""
        partes = []
        if self.cada_horas:
            partes.append(100 * self.horas_uso / self.cada_horas)
        if self.cada_dias:
            partes.append(Decimal(100 * self.dias) / self.cada_dias)
        return max(partes, default=Decimal(0))

    @property
    def porcentaje(self):
        """Entero para mostrar. Se trunca: 99.9 no debe leerse como vencido."""
        return int(self.avance)

    @property
    def nivel(self):
        if self.avance >= 100:
            return self.Nivel.VENCIDO
        if self.avance >= 90:
            return self.Nivel.POR_VENCER
        return self.Nivel.EN_ORDEN

    @property
    def intervalo(self):
        partes = []
        if self.cada_horas:
            partes.append(f"{self.cada_horas} h de uso")
        if self.cada_dias:
            partes.append("1 día" if self.cada_dias == 1 else f"{self.cada_dias} días")
        return "cada " + " o ".join(partes)

    def __str__(self):
        return f"{self.maquina}: {self.tarea}"

    class Meta:
        verbose_name = "Reloj de mantenimiento"
        verbose_name_plural = "Relojes de mantenimiento"
        ordering = ["maquina", "tarea"]
        constraints = [
            models.UniqueConstraint(
                fields=["maquina", "tarea"], name="reloj_unico_por_maquina_y_tarea",
            ),
            models.CheckConstraint(
                condition=Q(cada_horas__isnull=False) | Q(cada_dias__isnull=False),
                name="reloj_con_horas_o_dias",
            ),
        ]


class Mantenimiento(models.Model):
    """Un mantenimiento hecho. Al registrarlo, su reloj vuelve a cero."""

    maquina = models.ForeignKey(
        Maquina, on_delete=models.PROTECT, related_name="mantenimientos",
    )

    reloj = models.ForeignKey(
        RelojMantenimiento,
        on_delete=models.SET_NULL,
        null=True,
        related_name="mantenimientos",
    )

    # Copia, por si después cambia el reloj.
    tarea = models.CharField(max_length=150)

    fecha = models.DateField(default=timezone.localdate)

    horas_uso = models.DecimalField(
        "Horas desde el anterior", max_digits=8, decimal_places=2, default=0,
    )

    realizado_por = models.CharField("Quién lo hizo", max_length=150)

    notas = models.TextField("Notas", blank=True)

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="mantenimientos_registrados",
    )

    creado = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.maquina}: {self.tarea}, {self.fecha:%d/%m/%Y}"

    class Meta:
        verbose_name = "Mantenimiento"
        verbose_name_plural = "Mantenimientos"
        ordering = ["-fecha", "-id"]
