from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from alumnos.models import Alumno
from incidencias.servicios import nombre_usuario
from personal.roles import ENCARGADO, ROLES_ADEUDOS, tiene_rol
from vales.models import Vale

from . import servicios
from .forms import AdeudoForm
from .models import Adeudo
from .servicios import ErrorAdeudo


def solo_con_rol(*roles):
    def decorador(vista):
        @login_required
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not tiene_rol(request.user, *roles):
                raise PermissionDenied("Tu cuenta no tiene permiso para esto en los adeudos.")
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador


solo_adeudos = solo_con_rol(*ROLES_ADEUDOS)

PESTANAS = {
    "pendientes": ("Pendientes", Adeudo.Estado.PENDIENTE),
    "saldados": ("Saldados", Adeudo.Estado.SALDADO),
    "cancelados": ("Cancelados", Adeudo.Estado.CANCELADO),
}


def _alumnos_que_coinciden(q):
    """Cada palabra debe estar en la matrícula, el nombre o los apellidos."""
    alumnos = Alumno.objects.all()
    for palabra in q.split():
        alumnos = alumnos.filter(
            Q(matricula__icontains=palabra)
            | Q(nombre__icontains=palabra)
            | Q(apellido_paterno__icontains=palabra)
            | Q(apellido_materno__icontains=palabra)
        )
    return alumnos


@solo_adeudos
def lista(request):
    ver = request.GET.get("ver", "pendientes")
    if ver not in PESTANAS:
        ver = "pendientes"
    q = request.GET.get("q", "").strip()

    base = Adeudo.objects.select_related("alumno", "vale")
    prestado = {}
    if q:
        alumnos = _alumnos_que_coinciden(q)
        base = base.filter(Q(alumno__in=alumnos) | Q(folio__icontains=q))
        prestado = {"vale__alumno__in": alumnos}

    return render(request, "adeudos/lista.html", {
        "ver": ver,
        "q": q,
        "pestanas": [
            {
                "clave": clave, "titulo": titulo, "activa": clave == ver,
                "total": base.filter(estado=estado).count(),
            }
            for clave, (titulo, estado) in PESTANAS.items()
        ],
        "pagina": Paginator(
            base.filter(estado=PESTANAS[ver][1]), 50,
        ).get_page(request.GET.get("pagina")),
        "sin_devolver": servicios.sin_devolver(**prestado) if ver == "pendientes" else [],
    })


def _inicial(request):
    """Datos que ya se saben al llegar desde un vale."""
    datos = {
        campo: request.GET[campo]
        for campo in ("material", "cantidad", "motivo", "matricula")
        if request.GET.get(campo)
    }
    vale = Vale.objects.select_related("alumno").filter(
        folio=request.GET.get("vale", ""),
    ).first()
    if vale:
        datos.update(folio_vale=vale.folio, matricula=vale.alumno.matricula)
    return datos


@solo_adeudos
def nuevo(request):
    form = AdeudoForm(request.POST or None, initial=_inicial(request))
    if request.method == "POST" and form.is_valid():
        adeudo = servicios.registrar(form.save(), request.user)
        messages.success(
            request,
            f"{adeudo.folio} registrado a {adeudo.alumno.nombre} {adeudo.alumno.apellido_paterno}.",
        )
        return redirect("adeudos:detalle", pk=adeudo.pk)
    return render(request, "adeudos/nuevo.html", {
        "form": form,
        "alumnos": Alumno.objects.filter(activo=True),
    })


@solo_adeudos
def detalle(request, pk):
    adeudo = get_object_or_404(
        Adeudo.objects.select_related("alumno", "vale", "material", "creado_por", "cerrado_por"),
        pk=pk,
    )
    return render(request, "adeudos/detalle.html", {
        "adeudo": adeudo,
        "creado_por": nombre_usuario(adeudo.creado_por) if adeudo.creado_por else "—",
        "cerrado_por": nombre_usuario(adeudo.cerrado_por) if adeudo.cerrado_por else "—",
        "puede_cancelar": tiene_rol(request.user, ENCARGADO),
        "otros": adeudo.alumno.adeudos.filter(estado=Adeudo.Estado.PENDIENTE).exclude(pk=pk),
    })


def _cerrar(request, pk, accion, texto):
    adeudo = get_object_or_404(Adeudo, pk=pk)
    try:
        adeudo = accion(adeudo, request.user, request.POST.get("nota", ""))
        messages.success(request, f"{adeudo.folio} quedó {texto}.")
    except ErrorAdeudo as e:
        messages.error(request, str(e))
    return redirect("adeudos:detalle", pk=pk)


@require_POST
@solo_adeudos
def saldar(request, pk):
    return _cerrar(request, pk, servicios.saldar, "saldado")


@require_POST
@solo_con_rol(ENCARGADO)
def cancelar(request, pk):
    return _cerrar(request, pk, servicios.cancelar, "cancelado")
