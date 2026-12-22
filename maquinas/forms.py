from django import forms
from django.utils import timezone

from .models import Checklist, Mantenimiento, RelojMantenimiento
from .servicios import momento_de


class CampoFecha(forms.DateField):
    """Fecha con calendario. Con ``pasada=True`` no acepta días futuros."""

    def __init__(self, *args, pasada=False, **kwargs):
        self.pasada = pasada
        kwargs.setdefault("widget", forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
        super().__init__(*args, **kwargs)

    def clean(self, valor):
        fecha = super().clean(valor)
        if self.pasada and fecha and fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha


class ChecklistForm(forms.ModelForm):

    fecha = CampoFecha(label="Fecha de revisión", pasada=True, initial=timezone.localdate)
    proxima_fecha = CampoFecha(label="Próxima revisión (opcional)", required=False)

    class Meta:
        model = Checklist
        fields = ["fecha", "proxima_fecha", "reviso", "cargo", "supervisor", "observaciones"]
        labels = {
            "cargo": "Grado y grupo o cargo (opcional)",
            "supervisor": "Supervisor a cargo (opcional)",
            "observaciones": "Observaciones generales (opcional)",
        }
        widgets = {"observaciones": forms.Textarea(attrs={"rows": 3})}

    def clean(self):
        datos = super().clean()
        fecha, proxima = datos.get("fecha"), datos.get("proxima_fecha")
        if fecha and proxima and proxima <= fecha:
            self.add_error("proxima_fecha", "Debe ser posterior a la fecha de revisión.")
        return datos


class RelojForm(forms.ModelForm):

    ultimo = CampoFecha(
        label="Último mantenimiento", pasada=True, initial=timezone.localdate,
    )
    en_todas = forms.BooleanField(required=False)

    class Meta:
        model = RelojMantenimiento
        fields = ["tarea", "cada_horas", "cada_dias", "horas_previas", "activo"]
        labels = {"horas_previas": "Horas que ya lleva desde entonces"}
        help_texts = {"horas_previas": "Solo las que el sistema no registró. Déjalo en 0 si no se sabe."}
        widgets = {"tarea": forms.TextInput(attrs={"placeholder": "Cambio de aceite"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["ultimo"] = timezone.localdate(self.instance.desde)
            del self.fields["en_todas"]
        else:
            del self.fields["activo"]
            self.fields["en_todas"].label = (
                f"Crear el mismo reloj en todas las máquinas de tipo "
                f"{self.instance.maquina.get_tipo_display().lower()}"
            )

    def clean_tarea(self):
        tarea = self.cleaned_data["tarea"].strip()
        repetido = RelojMantenimiento.objects.filter(
            maquina=self.instance.maquina, tarea__iexact=tarea,
        ).exclude(pk=self.instance.pk)
        if repetido.exists():
            raise forms.ValidationError("Esta máquina ya tiene un reloj con esa tarea.")
        return tarea

    def clean(self):
        datos = super().clean()
        if not self.errors and not datos.get("cada_horas") and not datos.get("cada_dias"):
            raise forms.ValidationError("Escribe cada cuántas horas, cada cuántos días, o ambos.")
        return datos

    def save(self, commit=False):
        """Regresa el reloj sin guardar: lo guarda ``servicios.guardar_reloj``."""
        reloj = super().save(commit=False)
        # Si la fecha no cambió se conserva la hora exacta del último servicio.
        if not reloj.pk or "ultimo" in self.changed_data:
            reloj.desde = momento_de(self.cleaned_data["ultimo"])
        return reloj


class MantenimientoForm(forms.ModelForm):

    fecha = CampoFecha(label="Fecha", pasada=True, initial=timezone.localdate)
    dejar_operativa = forms.BooleanField(
        label="Dejar la máquina como operativa", required=False, initial=True,
    )

    class Meta:
        model = Mantenimiento
        fields = ["fecha", "realizado_por", "notas"]
        labels = {"notas": "Notas (opcional)"}
        widgets = {"notas": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, maquina, **kwargs):
        super().__init__(*args, **kwargs)
        if maquina.estado == maquina.Estado.OPERATIVA:
            del self.fields["dejar_operativa"]
