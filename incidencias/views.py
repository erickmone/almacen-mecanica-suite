from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from personal.roles import ALMACENISTA, ENCARGADO, ROLES_INCIDENCIAS, tiene_rol

from . import servicios
from .forms import NuevaIncidenciaForm, SeguimientoForm
from .models import Incidencia
from .servicios import ErrorIncidencia, nombre_usuario


def solo_incidencias(vista):
    """Solo almacenista, acceso especial y encargado (o superusuario)."""

    @login_required
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        if not tiene_rol(request.user, *ROLES_INCIDENCIAS):
            raise PermissionDenied("Tu cuenta no tiene acceso a las incidencias.")
        return vista(request, *args, **kwargs)

    return envoltura


# =================================================================
# TABLERO Y LISTA
# =================================================================

def _conteo(campo, opciones):
    """Cuántas incidencias hay de cada opción, con su porcentaje."""
    totales = dict(
        Incidencia.objects.order_by().values_list(campo).annotate(Count("pk"))
    )
    suma = sum(totales.values())
    return [
        {
            "valor": valor,
            "titulo": titulo,
            "total": totales.get(valor, 0),
            "porcentaje": round(100 * totales.get(valor, 0) / suma) if suma else 0,
        }
        for valor, titulo in opciones
    ]


def _por_responsable():
    renglones = (
        Incidencia.objects.filter(asignado_a__isnull=False)
        .order_by()
        .values(
            "asignado_a", "asignado_a__first_name", "asignado_a__last_name",
            "asignado_a__username",
        )
        .annotate(
            asignadas=Count("pk"),
            cerradas=Count("pk", filter=Q(estado=Incidencia.Estado.CERRADO)),
        )
        .order_by("-cerradas", "asignado_a__username")
    )
    return [
        {
            "pk": r["asignado_a"],
            "nombre": (
                f"{r['asignado_a__first_name']} {r['asignado_a__last_name']}".strip()
                or r["asignado_a__username"]
            ),
            "asignadas": r["asignadas"],
            "cerradas": r["cerradas"],
        }
        for r in renglones
    ]


@solo_incidencias
def tablero(request):
    q = request.GET.get("q", "").strip()
    estado = request.GET.get("estado", "")
    prioridad = request.GET.get("prioridad", "")
    asignado = request.GET.get("asignado", "")

    lista = Incidencia.objects.select_related("creado_por", "asignado_a")
    if q:
        lista = lista.filter(
            Q(folio__icontains=q)
            | Q(descripcion__icontains=q)
            | Q(vale__folio__icontains=q)
            | Q(alumno__matricula__icontains=q)
        )
    if estado in Incidencia.Estado.values:
        lista = lista.filter(estado=estado)
    if prioridad in Incidencia.Prioridad.values:
        lista = lista.filter(prioridad=prioridad)
    if asignado == "nadie":
        lista = lista.filter(asignado_a__isnull=True)
    elif asignado.isdecimal():
        lista = lista.filter(asignado_a_id=int(asignado))

    por_responsable = _por_responsable()

    return render(request, "incidencias/tablero.html", {
        "total": Incidencia.objects.count(),
        "por_estado": _conteo("estado", Incidencia.Estado.choices),
        "por_prioridad": _conteo("prioridad", Incidencia.Prioridad.choices),
        "por_responsable": por_responsable,
        "pagina": Paginator(lista, 50).get_page(request.GET.get("pagina")),
        "estados": Incidencia.Estado.choices,
        "prioridades": Incidencia.Prioridad.choices,
        "filtros": {
            "q": q, "estado": estado, "prioridad": prioridad, "asignado": asignado,
        },
        "hay_filtros": any((q, estado, prioridad, asignado)),
    })


# =================================================================
# ALTA Y SEGUIMIENTO
# =================================================================

@solo_incidencias
def nueva(request):
    form = NuevaIncidenciaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        incidencia = servicios.abrir(form.save(), request.user)
        messages.success(request, f"Incidencia {incidencia.folio} registrada.")
        return redirect("incidencias:detalle", pk=incidencia.pk)
    return render(request, "incidencias/nueva.html", {"form": form})


@solo_incidencias
def detalle(request, pk):
    incidencia = get_object_or_404(
        Incidencia.objects.select_related(
            "creado_por", "asignado_a", "maquina", "material__seccion", "vale", "alumno",
        ),
        pk=pk,
    )

    form = SeguimientoForm(request.POST or None, incidencia=incidencia)
    if request.method == "POST" and form.is_valid():
        try:
            servicios.dar_seguimiento(incidencia, request.user, **form.cleaned_data)
        except ErrorIncidencia as e:
            messages.error(request, str(e))
        else:
            messages.success(request, "Seguimiento guardado.")
        return redirect("incidencias:detalle", pk=incidencia.pk)

    return render(request, "incidencias/detalle.html", {
        "incidencia": incidencia,
        "creado_por": nombre_usuario(incidencia.creado_por) if incidencia.creado_por else "—",
        "asignado_a": nombre_usuario(incidencia.asignado_a),
        "seguimientos": incidencia.seguimientos.select_related("usuario"),
        "form": form,
        # El vale y el inventario son pantallas solo del almacén.
        "ve_almacen": tiene_rol(request.user, ALMACENISTA, ENCARGADO),
    })
