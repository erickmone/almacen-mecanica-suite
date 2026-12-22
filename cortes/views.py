from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import render
from django.utils import timezone

from catalogos.models import Nivel, Periodo
from materiales.models import SeccionMaterial
from personal.roles import ROLES_CORTES, tiene_rol
from personal.tablas import escribir_hoja, libro_vacio, respuesta_excel

from .filtros import RANGOS, Filtro
from .reportes import REPORTES, calcular, permitidos


def ve_cortes(vista):
    """Solo encargado y almacenista, y cada quien sus reportes.

    La vista recibe las definiciones que puede ver el usuario; si la dirección
    pide un reporte, solo ese.
    """

    @login_required
    @wraps(vista)
    def envoltura(request, clave=None):
        if not tiene_rol(request.user, *ROLES_CORTES):
            raise PermissionDenied("Tu cuenta no tiene acceso a los cortes.")
        definiciones = permitidos(request.user)
        if clave is not None:
            if clave not in REPORTES:
                raise Http404("Ese reporte no existe.")
            definiciones = [d for d in definiciones if d.clave == clave]
            if not definiciones:
                raise PermissionDenied("Ese reporte es solo para el encargado de talleres.")
        return vista(request, definiciones)

    return envoltura


def _contexto(request, filtro):
    """Lo que necesitan las pestañas y el formulario de filtros."""
    return {
        "filtro": filtro,
        "pestanas": permitidos(request.user),
        "rangos": RANGOS,
        "periodos": Periodo.objects.select_related("nivel"),
        "niveles": Nivel.objects.all(),
        "areas": SeccionMaterial.objects.all(),
    }


@ve_cortes
def tablero(request, definiciones):
    filtro = Filtro(request.GET)
    return render(request, "cortes/tablero.html", {
        **_contexto(request, filtro),
        "reportes": [calcular(d, filtro) for d in definiciones],
    })


@ve_cortes
def reporte(request, definiciones):
    filtro = Filtro(request.GET)
    return render(request, "cortes/reporte.html", {
        **_contexto(request, filtro),
        "reporte": calcular(definiciones[0], filtro),
    })


@ve_cortes
def imprimir(request, definiciones):
    filtro = Filtro(request.GET)
    return render(request, "cortes/imprimir.html", {
        "reportes": [calcular(d, filtro) for d in definiciones],
        "ahora": timezone.now(),
    })


@ve_cortes
def excel(request, definiciones):
    filtro = Filtro(request.GET)
    libro = libro_vacio()
    generado = f"Generado el {timezone.localtime():%d/%m/%Y a las %H:%M}"
    for definicion in definiciones:
        reporte = calcular(definicion, filtro)
        escribir_hoja(
            libro.create_sheet(reporte.titulo), reporte.titulo,
            [reporte.alcance, generado, *reporte.notas],
            reporte.tablas, reporte.cifras,
        )
    nombre = definiciones[0].clave if len(definiciones) == 1 else "completo"
    return respuesta_excel(
        libro, f"corte_{nombre}_{filtro.desde:%Y-%m-%d}_a_{filtro.hasta:%Y-%m-%d}",
    )
