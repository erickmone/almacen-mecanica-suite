from django import forms
from django.utils import timezone

from alumnos.models import Alumno
from materiales.models import Material
from vales.models import Vale

from .models import Adeudo


class AdeudoForm(forms.ModelForm):

    matricula = forms.CharField(
        label="Matrícula del alumno", max_length=20,
        widget=forms.TextInput(attrs={"list": "alumnos", "autocomplete": "off"}),
    )
    concepto = forms.CharField(
        label="Si no está en la lista, escríbelo", required=False, max_length=200,
    )
    folio_vale = forms.CharField(
        label="Folio del vale (opcional)", required=False, max_length=25,
        widget=forms.TextInput(attrs={"placeholder": "VA-2026-000001"}),
    )

    class Meta:
        model = Adeudo
        fields = ["material", "cantidad", "motivo", "costo", "fecha", "nota"]
        labels = {
            "material": "Qué debe",
            "costo": "Costo en pesos (opcional)",
            "nota": "Nota (opcional)",
        }
        widgets = {
            "cantidad": forms.NumberInput(attrs={"min": 1, "inputmode": "numeric"}),
            "costo": forms.NumberInput(attrs={"min": 0, "step": "0.01", "inputmode": "decimal"}),
            "fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "nota": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["material"].queryset = (
            Material.objects.filter(activo=True).select_related("seccion")
        )
        self.fields["material"].empty_label = "Otra cosa"

    def clean_matricula(self):
        matricula = self.cleaned_data["matricula"].strip()
        self.alumno = Alumno.objects.filter(matricula__iexact=matricula).first()
        if self.alumno is None:
            raise forms.ValidationError(
                "No hay un alumno registrado con esa matrícula. Revísala, o pide al alumno que se registre."
            )
        return matricula

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha

    def clean_folio_vale(self):
        folio = self.cleaned_data["folio_vale"].strip()
        if not folio:
            return None
        vale = Vale.objects.filter(folio__iexact=folio).first()
        if vale is None:
            raise forms.ValidationError("No existe un vale con ese folio. Revísalo o déjalo vacío.")
        return vale

    def clean(self):
        datos = super().clean()
        concepto = (datos.get("concepto") or "").strip()
        material = datos.get("material")
        if material and concepto:
            self.add_error("concepto", "Elige el material de la lista o escríbelo, pero no las dos cosas.")
        elif not material and not concepto and "material" not in self.errors:
            self.add_error("material", "Elige qué debe, o escríbelo abajo.")
        datos["concepto"] = concepto or (material.nombre if material else "")

        vale, alumno = datos.get("folio_vale"), getattr(self, "alumno", None)
        if vale and alumno and vale.alumno_id != alumno.pk:
            self.add_error("folio_vale", "Ese vale es de otro alumno.")
        return datos

    def save(self, commit=False):
        """Regresa el adeudo sin guardar: lo guarda ``servicios.registrar``."""
        adeudo = super().save(commit=False)
        adeudo.alumno = self.alumno
        adeudo.concepto = self.cleaned_data["concepto"]
        adeudo.vale = self.cleaned_data["folio_vale"]
        return adeudo
