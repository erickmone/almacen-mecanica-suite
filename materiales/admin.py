from django.contrib import admin

from .models import (
    ComponenteKit,
    Material,
    SeccionMaterial,
)


@admin.register(SeccionMaterial)
class SeccionMaterialAdmin(admin.ModelAdmin):

    list_display = (
        "nombre",
        "orden",
        "color_fondo",
        "activa",
    )

    list_editable = (
        "orden",
        "activa",
    )

    search_fields = (
        "nombre",
    )

    prepopulated_fields = {
        "slug": ("nombre",),
    }


class ComponenteKitInline(admin.TabularInline):

    model = ComponenteKit

    extra = 0


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):

    list_display = (
        "nombre",
        "seccion",
        "tipo",
        "permite_cantidad",
        "existencia",
        "stock_minimo",
        "consumible",
        "orden",
        "activo",
    )

    list_filter = (
        "seccion",
        "tipo",
        "consumible",
        "activo",
    )

    # La existencia solo cambia con movimientos (pantalla de Inventario).
    readonly_fields = (
        "existencia",
    )

    list_editable = (
        "orden",
        "activo",
    )

    search_fields = (
        "nombre",
    )

    inlines = [
        ComponenteKitInline,
    ]