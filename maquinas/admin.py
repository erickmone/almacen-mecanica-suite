from django.contrib import admin

from .models import Maquina


@admin.register(Maquina)
class MaquinaAdmin(admin.ModelAdmin):
    list_display = ("__str__", "descripcion", "seccion", "estado", "activa")
    list_filter = ("tipo", "estado", "activa")
    list_editable = ("estado",)
    search_fields = ("descripcion", "notas")
