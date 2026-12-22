from django.contrib import admin

from .models import Incidencia


@admin.register(Incidencia)
class IncidenciaAdmin(admin.ModelAdmin):
    """Solo consulta: se registran y se atienden desde la pantalla de Incidencias."""

    list_display = ("folio", "fecha_apertura", "prioridad", "estado", "asignado_a", "origen")
    list_filter = ("estado", "prioridad", "origen")
    search_fields = ("folio", "descripcion", "vale__folio")
    date_hierarchy = "fecha_apertura"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
