from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import F, IntegerField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from adeudos.models import Adeudo
from adeudos.servicios import alumnos_que_deben, sin_devolver
from horarios.servicios import agregar_clases
from maquinas.models import Maquina
from maquinas.servicios import uso_de
from materiales.models import Material, SeccionMaterial
from personal.roles import ALMACENISTA, ENCARGADO, tiene_rol
from vales.models import DetalleVale, Vale

from . import servicios
from .models import MovimientoInventario
from .servicios import ErrorAlmacen


def solo_almacen(vista):
    """Solo almacenistas y encargado de talleres (o superusuario)."""

    @login_required
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        if not tiene_rol(request.user, ALMACENISTA, ENCARGADO):
            raise PermissionDenied("Esta pantalla es solo para el personal del almacén.")
        return vista(request, *args, **kwargs)

    return envoltura


def _entero(valor, defecto=0):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return defecto


# =================================================================
# COLA DE VALES
# =================================================================

PESTANAS = {
    "pendientes": ("Por preparar", [Vale.Estado.PENDIENTE]),
    "preparados": ("Listos para entregar", [Vale.Estado.PREPARADO]),
    "prestados": ("Prestados", list(Vale.ESTADOS_PRESTADOS)),
    "cerrados": ("Cerrados", [Vale.Estado.DEVUELTO, Vale.Estado.CANCELADO]),
}


@solo_almacen
def cola(request):
    ver = request.GET.get("ver", "pendientes")
    if ver not in PESTANAS:
        ver = "pendientes"
    q = request.GET.get("q", "").strip()

    base = Vale.objects.select_related("alumno", "maquina")
    if q:
        base = base.filter(
            Q(folio__icontains=q)
            | Q(alumno__matricula__icontains=q)
            | Q(alumno__nombre__icontains=q)
            | Q(alumno__apellido_paterno__icontains=q)
        )

    pestanas = [
        {
            "clave": clave,
            "titulo": titulo,
            "total": base.filter(estado__in=estados).count(),
            "activa": clave == ver,
        }
        for clave, (titulo, estados) in PESTANAS.items()
    ]

    vales = base.filter(estado__in=PESTANAS[ver][1]).prefetch_related("detalles")
    if ver == "cerrados":
        vales = vales.order_by("-fecha_cierre", "-fecha_solicitud")
    elif ver == "prestados":
        vales = vales.order_by("fecha_entrega")
    else:
        vales = vales.order_by(F("fecha_entrega_programada").asc(nulls_first=True), "fecha_solicitud")

    pagina = Paginator(vales, 50).get_page(request.GET.get("pagina"))
    pagina.object_list = agregar_clases(pagina.object_list)
    deben = alumnos_que_deben({v.alumno_id for v in pagina.object_list})
    for vale in pagina.object_list:
        vale.alumno_debe = vale.alumno_id in deben

    return render(request, "almacen/cola.html", {
        "pestanas": pestanas,
        "ver": ver,
        "q": q,
        "pagina": pagina,
        "hoy": timezone.localdate(),
    })


# =================================================================
# UN VALE
# =================================================================

def _maquinas_para(vale):
    """Máquinas operativas; primero las de las secciones del vale."""
    secciones = set(
        vale.detalles.values_list("material__seccion_id", flat=True)
    )
    maquinas = list(Maquina.objects.disponibles().select_related("seccion"))
    sugeridas = [m for m in maquinas if m.seccion_id in secciones]
    otras = [m for m in maquinas if m.seccion_id not in secciones]
    return sugeridas, otras


@solo_almacen
def detalle_vale(request, pk):
    vale = get_object_or_404(
        Vale.objects.select_related(
            "alumno", "maquina", "preparado_por", "entregado_por", "recibido_por",
            "materia_catalogo__periodo__nivel",
        ),
        pk=pk,
    )
    agregar_clases([vale])
    detalles = list(vale.detalles.select_related("material").order_by("id"))
    sugeridas, otras = _maquinas_para(vale) if vale.puede_entregarse else ([], [])
    uso = uso_de(vale) if vale.maquina else None
    adeudos = list(vale.adeudos.all())
    con_adeudo = {a.material_id for a in adeudos if a.motivo == Adeudo.Motivo.DANADO}

    return render(request, "almacen/vale.html", {
        "vale": vale,
        "detalles": detalles,
        "maquinas_sugeridas": sugeridas,
        "maquinas_otras": otras,
        "movimientos": vale.movimientos.select_related("material", "usuario"),
        "incidencias": vale.incidencias.all(),
        "adeudos": adeudos,
        # Lo dañado que aún no tiene adeudo: lo decide el almacenista.
        "danados_sin_adeudo": [
            d for d in detalles if d.cantidad_danada and d.material_id not in con_adeudo
        ],
        "adeudos_alumno": vale.alumno.adeudos.filter(estado=Adeudo.Estado.PENDIENTE),
        "prestado_antes": [
            d for d in sin_devolver(vale__alumno=vale.alumno) if d.dias and d.vale_id != vale.pk
        ],
        "uso": uso,
        "comparten_uso": uso.vales.count() if uso else 0,
    })


def _falta_anotar_horas(request, vale):
    messages.warning(
        request,
        f"Falta anotar cuántas horas trabajó {vale.maquina}: no se pudieron calcular. "
        "Escríbelas aquí abajo, en «Horas de uso de la máquina».",
    )


def _volver(vale):
    return redirect("almacen:vale", pk=vale.pk)


@require_POST
@solo_almacen
def preparar(request, pk):
    vale = get_object_or_404(Vale, pk=pk)
    try:
        servicios.preparar(vale, request.user)
        messages.success(request, f"{vale.folio} quedó listo para entregar.")
    except ErrorAlmacen as e:
        messages.error(request, str(e))
    return _volver(vale)


@require_POST
@solo_almacen
def entregar(request, pk):
    vale = get_object_or_404(Vale, pk=pk)
    cantidades = {
        d.pk: request.POST.get(f"entregar_{d.pk}", d.cantidad_solicitada)
        for d in vale.detalles.all()
    }
    maquina = None
    maquina_id = _entero(request.POST.get("maquina"), None)
    if maquina_id:
        maquina = Maquina.objects.filter(pk=maquina_id).first()
    try:
        vale = servicios.entregar(
            vale, request.user, cantidades,
            maquina=maquina,
            observaciones=request.POST.get("observaciones", ""),
        )
        messages.success(request, f"{vale.folio} entregado.")
        # Si solo eran consumibles el vale ya cerró: nadie va a devolver nada.
        if vale.maquina and not vale.uso_maquina and not vale.puede_recibirse:
            _falta_anotar_horas(request, vale)
    except ErrorAlmacen as e:
        messages.error(request, str(e))
    return _volver(vale)


@require_POST
@solo_almacen
def recibir(request, pk):
    vale = get_object_or_404(Vale, pk=pk)
    devoluciones = {
        d.pk: (
            request.POST.get(f"buenas_{d.pk}", 0),
            request.POST.get(f"danadas_{d.pk}", 0),
            request.POST.get(f"perdidas_{d.pk}", 0),
        )
        for d in vale.detalles.all()
    }
    try:
        vale = servicios.recibir(
            vale, request.user, devoluciones,
            observaciones=request.POST.get("observaciones", ""),
            horas_maquina=request.POST.get("horas_maquina"),
        )
        if vale.maquina and not vale.uso_maquina:
            _falta_anotar_horas(request, vale)
        if vale.estado == Vale.Estado.DEVUELTO:
            messages.success(request, f"{vale.folio} cerrado: ya no queda material pendiente.")
        else:
            messages.success(request, f"Devolución registrada. {vale.folio} aún tiene material pendiente.")
        if vale.incidencias_abiertas:
            folios = ", ".join(i.folio for i in vale.incidencias_abiertas)
            messages.warning(request, f"Se abrió incidencia por lo dañado o perdido: {folios}.")
        if vale.adeudos_creados:
            folios = ", ".join(a.folio for a in vale.adeudos_creados)
            messages.warning(request, f"Se registró el adeudo del alumno por lo perdido: {folios}.")
        if any(danadas not in ("", "0", 0) for _, danadas, _ in devoluciones.values()):
            messages.warning(request, "Si el alumno debe reponer lo dañado, agrégalo abajo, en «Adeudos».")
    except ErrorAlmacen as e:
        messages.error(request, str(e))
    return _volver(vale)


@require_POST
@solo_almacen
def cancelar(request, pk):
    vale = get_object_or_404(Vale, pk=pk)
    try:
        servicios.cancelar(vale, request.user, motivo=request.POST.get("motivo", ""))
        messages.success(request, f"{vale.folio} cancelado.")
    except ErrorAlmacen as e:
        messages.error(request, str(e))
    return _volver(vale)


# =================================================================
# INVENTARIO
# =================================================================

def _con_prestadas(materiales):
    """Agrega a cada material las unidades que están prestadas ahora."""
    pendiente = (
        F("detalles_vale__cantidad_entregada")
        - F("detalles_vale__cantidad_devuelta")
        - F("detalles_vale__cantidad_danada")
        - F("detalles_vale__cantidad_perdida")
    )
    return materiales.annotate(
        prestadas=Coalesce(
            Sum(
                pendiente,
                filter=Q(
                    detalles_vale__vale__estado__in=Vale.ESTADOS_PRESTADOS,
                    detalles_vale__consumible=False,
                ),
                output_field=IntegerField(),
            ),
            Value(0),
        )
    )


@solo_almacen
def inventario(request):
    q = request.GET.get("q", "").strip()
    filtro = request.GET.get("filtro", "")

    materiales = Material.objects.filter(activo=True).select_related("seccion")
    if q:
        materiales = materiales.filter(Q(nombre__icontains=q) | Q(ubicacion__icontains=q))
    if filtro == "bajo":
        materiales = materiales.filter(stock_minimo__gt=0, existencia__lt=F("stock_minimo"))
    elif filtro == "sin_conteo":
        materiales = materiales.filter(existencia__isnull=True)
    elif filtro == "consumibles":
        materiales = materiales.filter(consumible=True)

    materiales = _con_prestadas(materiales).order_by("seccion__orden", "orden", "nombre")

    secciones = []
    for material in materiales:
        if not secciones or secciones[-1]["seccion"].pk != material.seccion_id:
            secciones.append({"seccion": material.seccion, "materiales": []})
        secciones[-1]["materiales"].append(material)

    activos = Material.objects.filter(activo=True)
    resumen = {
        "con_conteo": activos.filter(existencia__isnull=False).count(),
        "sin_conteo": activos.filter(existencia__isnull=True).count(),
        "stock_bajo": activos.filter(stock_minimo__gt=0, existencia__lt=F("stock_minimo")).count(),
    }

    return render(request, "almacen/inventario.html", {
        "secciones": secciones,
        "q": q,
        "filtro": filtro,
        "resumen": resumen,
    })


TIPOS_MANUALES = [
    (MovimientoInventario.Tipo.ENTRADA, "Entrada (llegó material nuevo)"),
    (MovimientoInventario.Tipo.BAJA, "Baja (se descarta o se retira)"),
    (MovimientoInventario.Tipo.AJUSTE, "Ajuste por conteo físico"),
]


@solo_almacen
def material(request, pk):
    material = get_object_or_404(
        _con_prestadas(Material.objects.select_related("seccion")), pk=pk
    )

    if request.method == "POST":
        accion = request.POST.get("accion")
        if accion == "movimiento":
            tipo = request.POST.get("tipo")
            if tipo not in dict(TIPOS_MANUALES):
                messages.error(request, "Elige el tipo de movimiento.")
            else:
                try:
                    servicios.registrar_movimiento(
                        material, tipo, request.POST.get("cantidad"),
                        usuario=request.user,
                        nota=request.POST.get("nota", "").strip(),
                    )
                    messages.success(request, "Movimiento registrado.")
                except ErrorAlmacen as e:
                    messages.error(request, str(e))
        elif accion == "ajustes":
            material.stock_minimo = max(_entero(request.POST.get("stock_minimo")), 0)
            material.consumible = request.POST.get("consumible") == "on"
            material.ubicacion = request.POST.get("ubicacion", "").strip()[:100]
            material.save(update_fields=["stock_minimo", "consumible", "ubicacion"])
            messages.success(request, "Datos del material guardados.")
        return redirect("almacen:material", pk=material.pk)

    movimientos = material.movimientos.select_related("vale", "usuario")[:100]
    prestamos = (
        DetalleVale.objects.filter(
            material=material,
            consumible=False,
            vale__estado__in=Vale.ESTADOS_PRESTADOS,
        )
        .select_related("vale__alumno")
        .order_by("vale__fecha_entrega")
    )
    prestamos = [d for d in prestamos if d.cantidad_pendiente]

    return render(request, "almacen/material.html", {
        "material": material,
        "movimientos": movimientos,
        "prestamos": prestamos,
        "tipos": TIPOS_MANUALES,
    })


@solo_almacen
def movimientos(request):
    tipo = request.GET.get("tipo", "")
    desde = parse_date(request.GET.get("desde", "") or "")
    hasta = parse_date(request.GET.get("hasta", "") or "")
    seccion = _entero(request.GET.get("seccion"), None)

    lista = MovimientoInventario.objects.select_related("material__seccion", "vale", "usuario")
    if tipo in MovimientoInventario.Tipo.values:
        lista = lista.filter(tipo=tipo)
    if desde:
        lista = lista.filter(fecha__date__gte=desde)
    if hasta:
        lista = lista.filter(fecha__date__lte=hasta)
    if seccion:
        lista = lista.filter(material__seccion_id=seccion)

    return render(request, "almacen/movimientos.html", {
        "pagina": Paginator(lista, 100).get_page(request.GET.get("pagina")),
        "tipos": MovimientoInventario.Tipo.choices,
        "secciones": SeccionMaterial.objects.all(),
        "filtros": {
            "tipo": tipo,
            "desde": request.GET.get("desde", ""),
            "hasta": request.GET.get("hasta", ""),
            "seccion": seccion,
        },
    })
