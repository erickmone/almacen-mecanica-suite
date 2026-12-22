from functools import wraps
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from personal.roles import ALMACENISTA, ENCARGADO, ROLES_INCIDENCIAS, tiene_rol
from personal.tablas import respuesta_excel

from . import servicios
from .exportar import libro_de_incidencias
from .forms import NuevaIncidenciaForm, SeguimientoForm
from .models import FotoIncidencia, Incidencia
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


def _filtrar(request):
    """Las incidencias que coinciden con el filtro de la lista, y el filtro."""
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
    return lista, {"q": q, "estado": estado, "prioridad": prioridad, "asignado": asignado}


@solo_incidencias
def tablero(request):
    lista, filtros = _filtrar(request)
    por_responsable = _por_responsable()

    return render(request, "incidencias/tablero.html", {
        "total": Incidencia.objects.count(),
        "por_estado": _conteo("estado", Incidencia.Estado.choices),
        "por_prioridad": _conteo("prioridad", Incidencia.Prioridad.choices),
        "por_responsable": por_responsable,
        "pagina": Paginator(lista, 50).get_page(request.GET.get("pagina")),
        "estados": Incidencia.Estado.choices,
        "prioridades": Incidencia.Prioridad.choices,
        "filtros": filtros,
        "consulta": urlencode(filtros),
        "hay_filtros": any(filtros.values()),
    })


@solo_incidencias
def excel(request):
    """La misma lista de la pantalla, completa y con sus filtros."""
    lista, filtros = _filtrar(request)
    textos = []
    if filtros["q"]:
        textos.append(f"Busca: {filtros['q']}")
    if filtros["estado"] in Incidencia.Estado.values:
        textos.append(f"Estado: {Incidencia.Estado(filtros['estado']).label}")
    if filtros["prioridad"] in Incidencia.Prioridad.values:
        textos.append(f"Prioridad: {Incidencia.Prioridad(filtros['prioridad']).label}")
    if filtros["asignado"] == "nadie":
        textos.append("Sin asignar")
    elif filtros["asignado"].isdecimal():
        persona = get_user_model().objects.filter(pk=int(filtros["asignado"])).first()
        textos.append(f"Asignado a: {nombre_usuario(persona) if persona else '—'}")
    return respuesta_excel(
        libro_de_incidencias(lista, textos), f"incidencias_{timezone.localdate():%Y-%m-%d}",
    )


# =================================================================
# ALTA Y SEGUIMIENTO
# =================================================================

def _avisar_fotos_perdidas(request, form):
    """El navegador no conserva los archivos al regresar un formulario con error."""
    if request.FILES and form.errors and "fotos" not in form.errors:
        form.add_error("fotos", "Vuelve a elegir las fotos: no se conservan al corregir un dato.")


@solo_incidencias
def nueva(request):
    form = NuevaIncidenciaForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        incidencia = servicios.abrir(form.save(), request.user, form.cleaned_data["fotos"])
        messages.success(request, f"Incidencia {incidencia.folio} registrada.")
        return redirect("incidencias:detalle", pk=incidencia.pk)
    _avisar_fotos_perdidas(request, form)
    return render(request, "incidencias/nueva.html", {"form": form})


@solo_incidencias
def detalle(request, pk):
    incidencia = get_object_or_404(
        Incidencia.objects.select_related(
            "creado_por", "asignado_a", "maquina", "material__seccion", "vale", "alumno",
        ),
        pk=pk,
    )

    form = SeguimientoForm(request.POST or None, request.FILES or None, incidencia=incidencia)
    if request.method == "POST" and form.is_valid():
        try:
            servicios.dar_seguimiento(incidencia, request.user, **form.cleaned_data)
        except ErrorIncidencia as e:
            messages.error(request, str(e))
        else:
            messages.success(request, "Seguimiento guardado.")
        return redirect("incidencias:detalle", pk=incidencia.pk)

    _avisar_fotos_perdidas(request, form)
    # Las fotos del reporte van junto a la descripción; las demás, en el historial.
    seguimientos = list(incidencia.seguimientos.select_related("usuario").prefetch_related("fotos"))

    return render(request, "incidencias/detalle.html", {
        "incidencia": incidencia,
        "creado_por": nombre_usuario(incidencia.creado_por) if incidencia.creado_por else "—",
        "asignado_a": nombre_usuario(incidencia.asignado_a),
        "seguimientos": seguimientos,
        "fotos_reporte": seguimientos[0].fotos.all() if seguimientos else [],
        "form": form,
        # El vale y el inventario son pantallas solo del almacén.
        "ve_almacen": tiene_rol(request.user, ALMACENISTA, ENCARGADO),
    })


# =================================================================
# FOTOS
# =================================================================

@solo_incidencias
def foto(request, pk, miniatura=False):
    """El archivo de una foto. No hay otra forma de abrirlo."""
    guardada = get_object_or_404(FotoIncidencia, pk=pk)
    archivo = guardada.miniatura if miniatura else guardada.imagen
    try:
        respuesta = FileResponse(archivo.open("rb"), content_type="image/jpeg")
    except FileNotFoundError:
        raise Http404("La foto ya no está en la carpeta de fotos.")
    # Una foto no cambia, así que el celular puede guardarla un día.
    respuesta["Cache-Control"] = "private, max-age=86400"
    return respuesta
