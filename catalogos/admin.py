from django import forms
from django.contrib import admin, messages
from django.db import transaction

from horarios.models import Clase

from .models import Carrera, Materia, Nivel, Periodo, Profesor


@admin.register(Nivel)
class NivelAdmin(admin.ModelAdmin):
    list_display = ("nombre", "clave", "tipo_periodo", "orden", "activo")
    list_editable = ("orden", "activo")


@admin.register(Carrera)
class CarreraAdmin(admin.ModelAdmin):
    list_display = ("nombre", "nivel", "activa")
    list_filter = ("nivel", "activa")
    search_fields = ("nombre",)


# -----------------------------------------------------------------
# PERIODOS
# -----------------------------------------------------------------

class PeriodoForm(forms.ModelForm):

    copiar_materias_de = forms.ModelChoiceField(
        queryset=Periodo.objects.select_related("nivel"),
        required=False,
        label="Copiar materias de",
        help_text=(
            "Opcional. Al crear el periodo nuevo se copian las materias "
            "activas (con sus profesores y sus clases del horario) del periodo que elijas. "
            "Después puedes quitar o agregar las que cambien."
        ),
    )

    class Meta:
        model = Periodo
        fields = ["nivel", "nombre", "fecha_inicio", "fecha_fin", "cerrado"]


class MateriaInline(admin.TabularInline):
    model = Materia
    extra = 0
    fields = ("nombre", "carrera", "profesores", "usa_taller", "activa")
    autocomplete_fields = ("profesores",)
    show_change_link = True


@admin.register(Periodo)
class PeriodoAdmin(admin.ModelAdmin):
    form = PeriodoForm
    list_display = (
        "nombre",
        "nivel",
        "fecha_inicio",
        "fecha_fin",
        "estado",
        "numero_materias",
    )
    list_filter = ("nivel", "cerrado")
    search_fields = ("nombre",)
    inlines = [MateriaInline]
    actions = ["cerrar_periodos", "reabrir_periodos"]

    @admin.display(description="Estado")
    def estado(self, obj):
        if obj.cerrado:
            return "Cerrado"
        return "Vigente" if obj.vigente else "Fuera de fechas"

    @admin.display(description="Materias")
    def numero_materias(self, obj):
        return obj.materias.count()

    def get_fields(self, request, obj=None):
        campos = ["nivel", "nombre", "fecha_inicio", "fecha_fin", "cerrado"]
        if obj is None:
            campos.append("copiar_materias_de")
        return campos

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        origen = form.cleaned_data.get("copiar_materias_de")
        if change or not origen:
            return
        destino = form.instance
        copiadas = copiar_materias(origen, destino)
        clases = Clase.objects.filter(materia__periodo=destino).count()
        self.message_user(
            request,
            f"Se copiaron {copiadas} materias de «{origen}» "
            f"con {clases} clases del horario.",
            messages.SUCCESS,
        )

    @admin.action(description="Cerrar periodos seleccionados (sus materias dejan de salir en el vale)")
    def cerrar_periodos(self, request, queryset):
        total = queryset.update(cerrado=True)
        self.message_user(request, f"{total} periodo(s) cerrado(s).", messages.SUCCESS)

    @admin.action(description="Reabrir periodos seleccionados")
    def reabrir_periodos(self, request, queryset):
        total = queryset.update(cerrado=False)
        self.message_user(request, f"{total} periodo(s) reabierto(s).", messages.SUCCESS)


@transaction.atomic
def copiar_materias(origen, destino):
    """Copia las materias activas de un periodo a otro, con su horario.

    Devuelve cuántas materias copió. Las que ya existen en el destino no se tocan.
    """
    existentes = set(destino.materias.values_list("nombre", flat=True))
    copiadas = 0
    for materia in origen.materias.filter(activa=True).prefetch_related("profesores", "clases"):
        if materia.nombre in existentes:
            continue
        nueva = Materia.objects.create(
            nombre=materia.nombre,
            periodo=destino,
            carrera=materia.carrera,
            usa_taller=materia.usa_taller,
        )
        nueva.profesores.set(materia.profesores.all())
        Clase.objects.bulk_create(
            Clase(
                materia=nueva,
                profesor_id=clase.profesor_id,
                grupo=clase.grupo,
                dia=clase.dia,
                hora_inicio=clase.hora_inicio,
                hora_fin=clase.hora_fin,
                areas=clase.areas,
            )
            for clase in materia.clases.all()
        )
        copiadas += 1
    return copiadas


# -----------------------------------------------------------------
# PROFESORES Y MATERIAS
# -----------------------------------------------------------------

@admin.register(Profesor)
class ProfesorAdmin(admin.ModelAdmin):
    list_display = ("nombre", "usuario", "activo")
    list_editable = ("activo",)
    list_filter = ("activo",)
    search_fields = ("nombre",)


@admin.register(Materia)
class MateriaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "periodo", "carrera", "lista_profesores", "usa_taller", "activa")
    list_filter = ("periodo__nivel", "periodo", "usa_taller", "activa")
    search_fields = ("nombre",)
    autocomplete_fields = ("profesores",)
    list_select_related = ("periodo__nivel", "carrera")

    @admin.display(description="Profesores")
    def lista_profesores(self, obj):
        return ", ".join(p.nombre for p in obj.profesores.all())

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("profesores")


admin.site.site_header = "Almacén de Mecánica"
admin.site.site_title = "Almacén de Mecánica"
admin.site.index_title = "Administración"
admin.site.site_url = "/personal/"
