from django.contrib import admin, messages

from . import servicios
from .models import Aviso, Destinatario


@admin.register(Destinatario)
class DestinatarioAdmin(admin.ModelAdmin):
    list_display = (
        "nombre",
        "canal",
        "chat_id",
        "activo",
        "recibe_vales_nuevos",
        "recibe_resumen",
        "recibe_incidencias",
        "recibe_mantenimiento",
    )
    list_filter = ("activo", "canal", "recibe_vales_nuevos", "recibe_resumen", "recibe_incidencias", "recibe_mantenimiento")
    search_fields = ("nombre", "chat_id", "notas")
    actions = ("enviar_mensaje_de_prueba",)
    fields = (
        "nombre",
        "canal",
        "chat_id",
        "activo",
        "recibe_vales_nuevos",
        "recibe_resumen",
        "recibe_incidencias",
        "recibe_mantenimiento",
        "notas",
    )

    @admin.action(description="Enviar mensaje de prueba")
    def enviar_mensaje_de_prueba(self, request, queryset):
        for destinatario in queryset:
            aviso = servicios.enviar_prueba(destinatario)
            if aviso.estado == aviso.Estado.ENVIADO:
                self.message_user(
                    request,
                    f"Mensaje de prueba enviado a {destinatario.nombre}.",
                    messages.SUCCESS,
                )
            else:
                self.message_user(
                    request,
                    f"No llegó a {destinatario.nombre}: {aviso.error}",
                    messages.ERROR,
                )


@admin.register(Aviso)
class AvisoAdmin(admin.ModelAdmin):
    list_display = ("fecha", "tipo", "nombre_destinatario", "vale", "estado", "error_corto")
    list_filter = ("estado", "tipo", "canal")
    search_fields = ("nombre_destinatario", "vale__folio", "texto", "error")
    date_hierarchy = "fecha"
    readonly_fields = (
        "fecha",
        "tipo",
        "destinatario",
        "nombre_destinatario",
        "canal",
        "vale",
        "estado",
        "error",
        "texto",
    )
    fields = readonly_fields

    @admin.display(description="motivo del fallo")
    def error_corto(self, obj):
        return (obj.error[:80] + "…") if len(obj.error) > 80 else obj.error

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
