from django.contrib import admin

from .models import MovimientoInventario


@admin.register(MovimientoInventario)
class MovimientoInventarioAdmin(admin.ModelAdmin):
    """Solo consulta: los movimientos se registran desde la pantalla de Inventario."""

    list_display = ("fecha", "material", "tipo", "cantidad", "existencia_nueva", "vale", "usuario")
    list_filter = ("tipo", "fecha", "material__seccion")
    search_fields = ("material__nombre", "vale__folio", "nota")
    date_hierarchy = "fecha"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
