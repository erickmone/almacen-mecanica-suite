from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q

from maquinas.models import Maquina
from materiales.models import Material
from vales.models import Vale

from .models import Incidencia
from .servicios import nombre_usuario, responsables


class CampoResponsable(forms.ModelChoiceField):
    def label_from_instance(self, usuario):
        return nombre_usuario(usuario)


class NuevaIncidenciaForm(forms.ModelForm):

    asignado_a = CampoResponsable(
        label="Asignar a (opcional)", queryset=None, required=False, empty_label="Sin asignar",
    )
    folio_vale = forms.CharField(
        label="Folio del vale (opcional)", required=False, max_length=25,
        widget=forms.TextInput(attrs={"placeholder": "VA-2026-000001"}),
    )

    class Meta:
        model = Incidencia
        fields = ["descripcion", "prioridad", "asignado_a", "maquina", "material"]
        labels = {
            "descripcion": "¿Qué pasó?",
            "maquina": "Máquina (opcional)",
            "material": "Material (opcional)",
        }
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["asignado_a"].queryset = responsables()
        # Todas las que siguen en el taller, también las descompuestas.
        self.fields["maquina"].queryset = Maquina.objects.filter(activa=True)
        self.fields["material"].queryset = (
            Material.objects.filter(activo=True).select_related("seccion")
        )
        self.fields["maquina"].empty_label = "Ninguna"
        self.fields["material"].empty_label = "Ninguno"

    def clean_folio_vale(self):
        folio = self.cleaned_data["folio_vale"].strip()
        if not folio:
            return None
        vale = Vale.objects.filter(folio__iexact=folio).first()
        if vale is None:
            raise forms.ValidationError("No existe un vale con ese folio. Revísalo o déjalo vacío.")
        return vale

    def save(self, commit=False):
        """Regresa la incidencia sin guardar: la guarda ``servicios.abrir``."""
        incidencia = super().save(commit=False)
        incidencia.vale = self.cleaned_data["folio_vale"]
        return incidencia


class SeguimientoForm(forms.Form):

    estado = forms.ChoiceField(choices=Incidencia.Estado.choices)
    prioridad = forms.ChoiceField(choices=Incidencia.Prioridad.choices)
    asignado_a = CampoResponsable(
        label="Asignado a", queryset=None, required=False, empty_label="Sin asignar",
    )
    comentario = forms.CharField(
        label="Comentario (opcional)", required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, incidencia, **kwargs):
        kwargs.setdefault("initial", {
            "estado": incidencia.estado,
            "prioridad": incidencia.prioridad,
            "asignado_a": incidencia.asignado_a_id,
        })
        super().__init__(*args, **kwargs)
        # Quien ya la tiene asignada sigue en la lista aunque haya perdido
        # el rol; si no, guardar un comentario le quitaría la incidencia.
        self.fields["asignado_a"].queryset = get_user_model().objects.filter(
            Q(pk__in=responsables().order_by().values("pk")) | Q(pk=incidencia.asignado_a_id)
        ).order_by("first_name", "last_name", "username")
