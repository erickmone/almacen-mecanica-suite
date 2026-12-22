from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from incidencias.models import Incidencia
from incidencias.servicios import nombre_usuario
from personal.roles import ENCARGADO, ROLES_MANTENIMIENTO, ROLES_MAQUINAS, tiene_rol
from personal.tablas import respuesta_excel
from vales.models import Vale

from . import servicios
from .exportar import libro_de_checklist
from .forms import ChecklistForm, MantenimientoForm, RelojForm
from .models import Checklist, Maquina, RelojMantenimiento, RespuestaChecklist, UsoMaquina
from .servicios import ErrorMaquina

INCIDENCIA_ABIERTA = [Incidencia.Estado.SIN_EMPEZAR, Incidencia.Estado.EN_PROCESO]


def solo_con_rol(*roles):
    def decorador(vista):
        @login_required
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not tiene_rol(request.user, *roles):
                raise PermissionDenied("Tu cuenta no tiene acceso a esta pantalla de máquinas.")
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador


ve_maquinas = solo_con_rol(*ROLES_MAQUINAS)
da_mantenimiento = solo_con_rol(*ROLES_MANTENIMIENTO)
solo_encargado = solo_con_rol(ENCARGADO)


def _permisos(request):
    """Lo que las plantillas necesitan para mostrar botones."""
    return {
        "puede_mantener": tiene_rol(request.user, *ROLES_MANTENIMIENTO),
        "puede_configurar": tiene_rol(request.user, ENCARGADO),
    }


# =================================================================
# LISTA Y FICHA
# =================================================================

@ve_maquinas
def lista(request):
    tipo = request.GET.get("tipo", "")
    maquinas = Maquina.objects.filter(activa=True).con_horas().annotate(
        incidencias_abiertas=Count(
            "incidencias", filter=Q(incidencias__estado__in=INCIDENCIA_ABIERTA),
        ),
    )
    if tipo in Maquina.Tipo.values:
        maquinas = maquinas.filter(tipo=tipo)

    # Vienen del más urgente al menos urgente: se queda el primero.
    relojes = {}
    for reloj in servicios.relojes_por_urgencia():
        relojes.setdefault(reloj.maquina_id, reloj)
    revisiones = servicios.ultimo_checklist_por_maquina()
    maquinas = list(maquinas)
    for maquina in maquinas:
        maquina.reloj = relojes.get(maquina.pk)
        maquina.revision = revisiones.get(maquina.pk)

    return render(request, "maquinas/lista.html", {
        **_permisos(request),
        "maquinas": maquinas,
        "tipo": tipo,
        "tipos": Maquina.Tipo.choices,
        "hoy": timezone.localdate(),
    })


@ve_maquinas
def ficha(request, pk):
    maquina = get_object_or_404(Maquina.objects.con_horas(), pk=pk)
    return render(request, "maquinas/ficha.html", {
        **_permisos(request),
        "maquina": maquina,
        "estados": Maquina.Estado.choices,
        "tiene_checklist": servicios.puntos_para(maquina).exists(),
        "relojes": sorted(
            maquina.relojes.con_horas(), key=lambda r: (not r.activo, -r.avance),
        ),
        "checklists": maquina.checklists.annotate(
            malos=Count("respuestas", filter=Q(respuestas__resultado="MAL")),
        )[:10],
        "usos": maquina.usos.select_related("clase__materia").prefetch_related("vales")[:15],
        "mantenimientos": maquina.mantenimientos.all()[:15],
        "incidencias": maquina.incidencias.all()[:10],
        "hoy": timezone.localdate(),
    })


@require_POST
@da_mantenimiento
def estado(request, pk):
    maquina = get_object_or_404(Maquina, pk=pk)
    try:
        servicios.cambiar_estado(maquina, request.POST.get("estado"))
        messages.success(request, f"{maquina} quedó como {maquina.get_estado_display().lower()}.")
    except ErrorMaquina as e:
        messages.error(request, str(e))
    return redirect("maquinas:ficha", pk=maquina.pk)


# =================================================================
# HORAS DE USO
# =================================================================

@require_POST
@da_mantenimiento
def anotar_horas(request, pk):
    maquina = get_object_or_404(Maquina, pk=pk)
    try:
        fecha = parse_date(request.POST.get("fecha", ""))
    except ValueError:
        fecha = None
    try:
        uso = servicios.anotar_uso_a_mano(
            maquina, fecha, servicios.leer_horas(request.POST.get("horas")),
            request.user, request.POST.get("nota", ""),
        )
        messages.success(request, f"Se anotaron {uso.horas.normalize():f} h a {maquina}.")
    except ErrorMaquina as e:
        messages.error(request, str(e))
    return redirect("maquinas:ficha", pk=maquina.pk)


@require_POST
@da_mantenimiento
def corregir_uso(request, pk):
    uso = get_object_or_404(UsoMaquina.objects.select_related("maquina"), pk=pk)
    try:
        servicios.corregir_uso(uso, servicios.leer_horas(request.POST.get("horas")), request.user)
        messages.success(request, "Horas corregidas.")
    except ErrorMaquina as e:
        messages.error(request, str(e))
    return redirect("maquinas:ficha", pk=uso.maquina_id)


@require_POST
@da_mantenimiento
def horas_vale(request, pk):
    vale = get_object_or_404(Vale.objects.select_related("maquina"), pk=pk)
    try:
        servicios.anotar_horas_de_vale(
            vale, servicios.leer_horas(request.POST.get("horas")), request.user,
        )
        messages.success(request, f"Horas de {vale.maquina} guardadas.")
    except ErrorMaquina as e:
        messages.error(request, str(e))
    return redirect("almacen:vale", pk=vale.pk)


# =================================================================
# CHECKLISTS
# =================================================================

def _leer_respuestas(request, puntos):
    """Lo marcado en cada punto y cuántos quedaron sin marcar."""
    respuestas, faltan = {}, 0
    for punto in puntos:
        punto.resultado = request.POST.get(f"resultado_{punto.pk}", "")
        punto.grave = request.POST.get(f"grave_{punto.pk}") == "on"
        punto.observacion = request.POST.get(f"observacion_{punto.pk}", "").strip()[:300]
        punto.falta = punto.resultado not in RespuestaChecklist.Resultado.values
        faltan += punto.falta
        respuestas[punto] = (punto.resultado, punto.grave, punto.observacion)
    return respuestas, faltan


def _folios(incidencias):
    return ", ".join(i.folio for i in incidencias)


@ve_maquinas
def nuevo_checklist(request, pk):
    maquina = get_object_or_404(Maquina, pk=pk, activa=True)
    puntos = list(servicios.puntos_para(maquina))
    if not puntos:
        messages.warning(
            request, f"Las máquinas de tipo {maquina.get_tipo_display().lower()} no llevan checklist.",
        )
        return redirect("maquinas:ficha", pk=maquina.pk)

    form = ChecklistForm(
        request.POST or None, instance=Checklist(maquina=maquina),
        initial={"reviso": nombre_usuario(request.user)},
    )
    faltan = 0
    if request.method == "POST":
        respuestas, faltan = _leer_respuestas(request, puntos)
        if form.is_valid() and not faltan:
            revision = form.save(commit=False)
            nuevas, repetidas = servicios.guardar_checklist(revision, respuestas, request.user)
            messages.success(request, f"Revisión de {maquina} guardada.")
            if nuevas:
                messages.warning(request, f"Incidencias abiertas: {_folios(nuevas)}.")
            if repetidas:
                messages.warning(
                    request, f"Ya tenían incidencia y se agregó un comentario: {_folios(repetidas)}.",
                )
            if any(mal == "MAL" and grave for mal, grave, _ in respuestas.values()):
                messages.error(request, f"{maquina} quedó fuera de servicio por un punto grave.")
            return redirect("maquinas:checklist", pk=revision.pk)

    return render(request, "maquinas/nuevo_checklist.html", {
        **_permisos(request),
        "maquina": maquina,
        "form": form,
        "puntos": puntos,
        "faltan": faltan,
    })


def _revision(pk):
    revision = get_object_or_404(
        Checklist.objects.select_related("maquina", "registrado_por"), pk=pk,
    )
    return revision, list(revision.respuestas.select_related("incidencia"))


@ve_maquinas
def checklist(request, pk):
    revision, respuestas = _revision(pk)
    return render(request, "maquinas/checklist.html", {
        **_permisos(request),
        "revision": revision,
        "respuestas": respuestas,
        "malos": sum(r.resultado == RespuestaChecklist.Resultado.MAL for r in respuestas),
        "registrado_por": nombre_usuario(revision.registrado_por) if revision.registrado_por else "—",
    })


@ve_maquinas
def checklist_imprimir(request, pk):
    revision, respuestas = _revision(pk)
    return render(request, "maquinas/checklist_imprimir.html", {
        "revision": revision, "respuestas": respuestas,
    })


@ve_maquinas
def checklist_excel(request, pk):
    revision, respuestas = _revision(pk)
    maquina = revision.maquina
    return respuesta_excel(
        libro_de_checklist(revision, respuestas),
        f"checklist_{maquina.tipo.lower()}_{maquina.numero}_{revision.fecha:%Y-%m-%d}",
    )


# =================================================================
# RELOJES Y MANTENIMIENTO
# =================================================================

@ve_maquinas
def mantenimiento(request):
    return render(request, "maquinas/mantenimiento.html", {
        **_permisos(request),
        "relojes": servicios.relojes_por_urgencia(),
        "hay_maquinas": Maquina.objects.filter(activa=True).exists(),
    })


@solo_encargado
def nuevo_reloj(request, pk):
    maquina = get_object_or_404(Maquina, pk=pk)
    form = RelojForm(request.POST or None, instance=RelojMantenimiento(maquina=maquina))
    if request.method == "POST" and form.is_valid():
        total = servicios.guardar_reloj(form.save(), en_todas=form.cleaned_data["en_todas"])
        messages.success(
            request,
            "Reloj creado." if total == 1 else f"Reloj creado en {total} máquinas.",
        )
        return redirect("maquinas:ficha", pk=maquina.pk)
    return render(request, "maquinas/reloj.html", {
        **_permisos(request), "maquina": maquina, "form": form,
    })


@solo_encargado
def editar_reloj(request, pk):
    reloj = get_object_or_404(RelojMantenimiento.objects.select_related("maquina"), pk=pk)
    form = RelojForm(request.POST or None, instance=reloj)
    if request.method == "POST" and form.is_valid():
        servicios.guardar_reloj(form.save())
        messages.success(request, "Cambios guardados.")
        return redirect("maquinas:ficha", pk=reloj.maquina_id)
    return render(request, "maquinas/reloj.html", {
        **_permisos(request), "maquina": reloj.maquina, "form": form, "reloj": reloj,
    })


@da_mantenimiento
def registrar_mantenimiento(request, pk):
    reloj = get_object_or_404(RelojMantenimiento.objects.con_horas(), pk=pk)
    form = MantenimientoForm(
        request.POST or None, maquina=reloj.maquina,
        initial={"realizado_por": nombre_usuario(request.user)},
    )
    if request.method == "POST" and form.is_valid():
        try:
            servicios.registrar_mantenimiento(
                reloj, form.save(commit=False), request.user,
                dejar_operativa=form.cleaned_data.get("dejar_operativa", False),
            )
        except ErrorMaquina as e:
            form.add_error("fecha", str(e))
        else:
            messages.success(request, f"Mantenimiento registrado. El reloj de «{reloj.tarea}» volvió a cero.")
            return redirect("maquinas:ficha", pk=reloj.maquina_id)
    return render(request, "maquinas/registrar_mantenimiento.html", {
        **_permisos(request), "reloj": reloj, "maquina": reloj.maquina, "form": form,
    })
