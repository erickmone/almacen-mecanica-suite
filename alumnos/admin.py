from django.contrib import admin

from .models import Alumno


@admin.register(Alumno)
class AlumnoAdmin(admin.ModelAdmin):

    list_display = (
        "matricula",
        "nombre",
        "apellido_paterno",
        "especialidad",
        "grupo",
        "activo",
        "fecha_registro",
    )

    search_fields = (
        "matricula",
        "nombre",
        "apellido_paterno",
        "apellido_materno",
        "correo",
    )

    list_filter = (
        "especialidad",
        "grupo",
        "activo",
    )