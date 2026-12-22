from django import forms
from django.db.models import Q
from django.utils import timezone

from catalogos.models import Materia, Profesor

from .models import Area, Clase


class CampoMateria(forms.ModelChoiceField):
    def label_from_instance(self, materia):
        return f"{materia.nombre} ({materia.periodo})"


class ClaseForm(forms.ModelForm):

    materia = CampoMateria(queryset=None, empty_label="Elige la materia")
    areas = forms.ModelMultipleChoiceField(
        label="Áreas que usa",
        queryset=None,
        widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Marca al menos un área."},
    )

    class Meta:
        model = Clase
        fields = ["materia", "profesor", "grupo", "dia", "hora_inicio", "hora_fin", "areas"]
        labels = {"grupo": "Grupo (opcional)"}
        widgets = {
            "grupo": forms.TextInput(attrs={"placeholder": "5.º A"}),
            "hora_inicio": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "hora_fin": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        }
        error_messages = {
            "__all__": {
                "unique_together": "Ese grupo ya tiene esta materia ese día a esa hora.",
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Periodos vigentes y también los que aún no empiezan, para poder
        # preparar el horario con tiempo. Al editar se conserva lo que ya tenía.
        self.fields["materia"].queryset = (
            Materia.objects.filter(
                Q(
                    activa=True,
                    usa_taller=True,
                    periodo__cerrado=False,
                    periodo__fecha_fin__gte=timezone.localdate(),
                )
                | Q(pk=self.instance.materia_id)
            )
            .select_related("periodo__nivel")
            .order_by("periodo__nivel__orden", "nombre", "periodo__fecha_inicio")
        )
        self.fields["profesor"].queryset = Profesor.objects.filter(
            Q(activo=True) | Q(pk=self.instance.profesor_id)
        )
        usadas = self.instance.areas.values("pk") if self.instance.pk else []
        self.fields["areas"].queryset = Area.objects.filter(Q(activa=True) | Q(pk__in=usadas))
        self.fields["profesor"].empty_label = "Elige al profesor"

    def clean_grupo(self):
        return self.cleaned_data["grupo"].strip()
