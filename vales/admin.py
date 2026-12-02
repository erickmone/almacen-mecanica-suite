from django.contrib import admin

from .models import DetalleVale, Vale


class DetalleValeInline(admin.TabularInline):

    model = DetalleVale

    extra = 0

    fields = (
        "nombre_seccion",
        "nombre_material",
        "cantidad_solicitada",
        "cantidad_entregada",
        "cantidad_devuelta",
        "estado",
    )

    readonly_fields = (
        "nombre_seccion",
        "nombre_material",
        "cantidad_solicitada",
    )


@admin.register(Vale)
class ValeAdmin(admin.ModelAdmin):

    list_display = (
        "folio",
        "alumno",
        "fecha_solicitud",
        "estado",
    )

    list_filter = (
        "estado",
        "fecha_solicitud",
    )

    search_fields = (
        "folio",
        "alumno__matricula",
        "alumno__nombre",
        "alumno__apellido_paterno",
    )

    readonly_fields = (
        "folio",
        "fecha_solicitud",
    )

    inlines = [
        DetalleValeInline,
    ]