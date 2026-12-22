from django.contrib import admin

from .models import Area


@admin.register(Area)
class AreaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "es_taller", "orden", "activa")
    list_editable = ("es_taller", "orden", "activa")
    search_fields = ("nombre",)

    def has_delete_permission(self, request, obj=None):
        # Borrarla dejaría clases sin área; para eso está «activa».
        return False
