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
        "cantidad_danada",
        "cantidad_perdida",
        "consumible",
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
        "materia",
        "profesor_responsable",
        "fecha_entrega_programada",
        "fecha_solicitud",
        "estado",
        "maquina",
    )

    list_filter = (
        "estado",
        "fecha_entrega_programada",
        "materia_catalogo__periodo__nivel",
        "profesor",
        "fecha_solicitud",
    )

    raw_id_fields = (
        "materia_catalogo",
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
        "preparado_por",
        "entregado_por",
        "recibido_por",
    )

    inlines = [
        DetalleValeInline,
    ]