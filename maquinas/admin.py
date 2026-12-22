from django.contrib import admin

from .models import Maquina, PuntoChecklist


@admin.register(Maquina)
class MaquinaAdmin(admin.ModelAdmin):
    list_display = ("__str__", "descripcion", "seccion", "estado", "activa")
    list_filter = ("tipo", "estado", "activa")
    list_editable = ("estado",)
    search_fields = ("descripcion", "notas")


@admin.register(PuntoChecklist)
class PuntoChecklistAdmin(admin.ModelAdmin):
    list_display = ("texto", "referencia", "seccion", "tipo", "orden", "activo")
    list_editable = ("orden", "activo")
    list_filter = ("tipo", "activo")
    list_per_page = 150
    search_fields = ("texto", "seccion")

    def has_delete_permission(self, request, obj=None):
        # Las revisiones anteriores apuntan a él; para eso está «activo».
        return False
