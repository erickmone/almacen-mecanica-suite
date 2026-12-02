
from django import forms

from .models import Alumno


class RegistroAlumnoForm(forms.ModelForm):

    password = forms.CharField(
        label="Contraseña personal",
        min_length=6,
        widget=forms.PasswordInput(
            attrs={
                "placeholder": "Crea una contraseña",
                "autocomplete": "new-password",
            }
        ),
    )

    confirmar_password = forms.CharField(
        label="Confirmar contraseña",
        min_length=6,
        widget=forms.PasswordInput(
            attrs={
                "placeholder": "Repite tu contraseña",
                "autocomplete": "new-password",
            }
        ),
    )

    class Meta:

        model = Alumno

        fields = [
            "matricula",
            "nombre",
            "apellido_paterno",
            "apellido_materno",
            "especialidad",
            "grupo",
            "correo",
        ]

        widgets = {

            "matricula": forms.TextInput(
                attrs={
                    "placeholder": "Ej. 202612345",
                    "autocomplete": "off",
                }
            ),

            "nombre": forms.TextInput(
                attrs={
                    "placeholder": "Nombre",
                }
            ),

            "apellido_paterno": forms.TextInput(
                attrs={
                    "placeholder": "Apellido paterno",
                }
            ),

            "apellido_materno": forms.TextInput(
                attrs={
                    "placeholder": "Apellido materno",
                }
            ),

            "grupo": forms.TextInput(
                attrs={
                    "placeholder": "Ej. 3A",
                }
            ),

            "correo": forms.EmailInput(
                attrs={
                    "placeholder": "correo@esemtia.com",
                }
            ),
        }

    def clean(self):

        cleaned_data = super().clean()

        password = cleaned_data.get("password")
        confirmar = cleaned_data.get(
            "confirmar_password"
        )

        if password and confirmar:

            if password != confirmar:

                self.add_error(
                    "confirmar_password",
                    "Las contraseñas no coinciden.",
                )

        return cleaned_data

    def save(self, commit=True):

        alumno = super().save(
            commit=False
        )

        alumno.set_password(
            self.cleaned_data["password"]
        )

        if commit:
            alumno.save()

        return alumno