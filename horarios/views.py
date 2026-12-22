from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from catalogos.models import Nivel, Periodo, Profesor
from personal.roles import (
    ENCARGADO,
    PROFESOR,
    ROLES_HORARIO,
    ROLES_MARCAR_CLASE,
    tiene_rol,
)

from . import servicios
from .forms import ClaseForm
from .models import Area, Clase


def solo_con_rol(*roles):
    def decorador(vista):
        @login_required
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not tiene_rol(request.user, *roles):
                raise PermissionDenied("Tu cuenta no tiene acceso a esta pantalla del horario.")
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador


solo_encargado = solo_con_rol(ENCARGADO)
ve_todo = solo_con_rol(*ROLES_HORARIO)


def _entero(valor):
    return int(valor) if (valor or "").isdecimal() else None


def _fecha(texto):
    """La fecha escrita en la dirección o, si no sirve, la de hoy."""
    try:
        fecha = parse_date(texto or "")
    except ValueError:
        fecha = None
    # Lejos de los límites del calendario para poder sumar y restar días.
    return fecha if fecha and 2000 <= fecha.year <= 2100 else timezone.localdate()


def _permisos(request):
    """Lo que las plantillas necesitan para mostrar pestañas y botones."""
    return {
        "puede_editar": tiene_rol(request.user, ENCARGADO),
        "ve_todo": tiene_rol(request.user, *ROLES_HORARIO),
    }


def _periodo_elegido(request):
    pk = _entero(request.GET.get("periodo"))
    return Periodo.objects.select_related("nivel").filter(pk=pk).first() if pk else None


def _clases_de(periodo):
    """Las del periodo elegido o, si no hay, las de todos los vigentes hoy."""
    clases = Clase.objects.con_datos()
    if periodo:
        return clases.filter(materia__periodo=periodo, materia__activa=True)
    return clases.vigentes()


# =================================================================
# HORARIO SEMANAL
# =================================================================

def _minutos(hora):
    return hora.hour * 60 + hora.minute


def _acomodar(clases):
    """Reparte en carriles las clases de un día que coinciden en hora.

    Regresa tuplas (clase, carril, número de carriles).
    """
    acomodadas, bloque, carriles, fin_bloque = [], [], [], None

    def cerrar_bloque():
        acomodadas.extend((c, carril, len(carriles)) for c, carril in bloque)

    for clase in sorted(clases, key=lambda c: (c.hora_inicio, c.hora_fin)):
        if fin_bloque is not None and clase.hora_inicio >= fin_bloque:
            cerrar_bloque()
            bloque, carriles, fin_bloque = [], [], None
        for i, libre_desde in enumerate(carriles):
            if libre_desde <= clase.hora_inicio:
                carril = i
                carriles[i] = clase.hora_fin
                break
        else:
            carril = len(carriles)
            carriles.append(clase.hora_fin)
        bloque.append((clase, carril))
        fin_bloque = max(fin_bloque or clase.hora_fin, clase.hora_fin)
    cerrar_bloque()
    return acomodadas


def _cuadricula(clases):
    """Horas y días con la posición de cada clase en porcentajes."""
    if not clases:
        return None
    primera = min(c.hora_inicio.hour for c in clases)
    ultima = max(-(-_minutos(c.hora_fin) // 60) for c in clases)
    alto = (ultima - primera) * 60

    # En el celular se ve un día a la vez y abre en hoy; el domingo, en lunes.
    hoy = timezone.localdate().weekday()
    dia_abierto = hoy if hoy in Clase.Dia.values else Clase.Dia.values[0]

    dias = []
    for numero, nombre in Clase.Dia.choices:
        bloques = []
        for clase, carril, total in _acomodar([c for c in clases if c.dia == numero]):
            bloques.append({
                "clase": clase,
                # Texto con punto decimal: el CSS no entiende números localizados.
                "estilo": (
                    f"top:{100 * (_minutos(clase.hora_inicio) - primera * 60) / alto:.3f}%;"
                    f"height:{100 * clase.horas * 60 / alto:.3f}%;"
                    f"left:{100 * carril / total:.3f}%;"
                    f"width:{100 / total:.3f}%"
                ),
            })
        dias.append({
            "numero": numero,
            "nombre": nombre,
            "bloques": bloques,
            "abierto": numero == dia_abierto,
        })
    return {
        "dias": dias,
        "horas": [f"{h:02d}:00" for h in range(primera, ultima)],
        "total_horas": ultima - primera,
    }


@solo_con_rol(*ROLES_HORARIO, PROFESOR)
def semana(request):
    permisos = _permisos(request)
    periodo = _periodo_elegido(request)
    nivel = _entero(request.GET.get("nivel"))
    profesor = _entero(request.GET.get("profesor"))
    area = _entero(request.GET.get("area"))

    clases = _clases_de(periodo)
    sin_ligar = False
    if not permisos["ve_todo"]:
        # El profesor solo ve sus clases, aunque cambie los filtros.
        propio = Profesor.objects.filter(usuario=request.user).first()
        sin_ligar = propio is None
        clases = clases.filter(profesor=propio) if propio else clases.none()
        profesor = None
    if nivel:
        clases = clases.filter(materia__periodo__nivel=nivel)
    if profesor:
        clases = clases.filter(profesor=profesor)
    if area:
        clases = clases.filter(areas=area)
    clases = list(clases)

    choques = servicios.empalmes(clases) if permisos["ve_todo"] else {}
    for clase in clases:
        clase.choques = choques.get(clase.pk, [])

    return render(request, "horarios/semana.html", {
        **permisos,
        "sin_ligar": sin_ligar,
        "clases": clases,
        "con_empalme": len(choques),
        "cuadricula": _cuadricula(clases),
        "periodo": periodo,
        "editable": permisos["puede_editar"] and not (periodo and periodo.cerrado),
        "periodos": Periodo.objects.select_related("nivel"),
        "niveles": Nivel.objects.filter(activo=True),
        "profesores": Profesor.objects.filter(clases__isnull=False).distinct(),
        "areas": Area.objects.filter(clases__isnull=False).distinct(),
        "filtros": {"nivel": nivel, "profesor": profesor, "area": area},
        "hay_filtros": any((periodo, nivel, profesor, area)),
    })


# =================================================================
# ALTA, CAMBIO Y BAJA DE CLASES
# =================================================================

def _guardar(request, form, texto):
    clase = form.save(commit=False)
    agregado = servicios.guardar(clase, form.cleaned_data["areas"])
    messages.success(request, f"{texto}: {clase}.")
    if agregado:
        messages.success(
            request,
            f"{clase.profesor} se agregó a los profesores de {clase.materia.nombre}, "
            "para que los alumnos puedan elegirlo en su vale.",
        )
    choques = servicios.empalmes([clase]).get(clase.pk)
    if choques:
        messages.warning(
            request, f"La clase se guardó, pero {clase.profesor} también tiene: {'; '.join(choques)}."
        )
    return clase


def _a_su_horario(clase):
    """Al horario donde se ve la clase, aunque su periodo no haya empezado."""
    url = reverse("horarios:semana")
    if not clase.materia.periodo.vigente:
        url += f"?periodo={clase.materia.periodo_id}"
    return redirect(url)


@solo_encargado
def nueva(request):
    inicial = {}
    modelo = Clase.objects.filter(pk=_entero(request.GET.get("como"))).first()
    if modelo:
        inicial = {
            "materia": modelo.materia_id, "profesor": modelo.profesor_id,
            "grupo": modelo.grupo, "areas": list(modelo.areas.all()),
            "hora_inicio": modelo.hora_inicio, "hora_fin": modelo.hora_fin,
        }
    form = ClaseForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        clase = _guardar(request, form, "Clase agregada")
        if "otra" in request.POST:
            return redirect(f"{reverse('horarios:nueva')}?como={clase.pk}")
        return _a_su_horario(clase)
    return render(request, "horarios/clase.html", {
        **_permisos(request),
        "form": form,
        "sin_materias": not form.fields["materia"].queryset.exists(),
    })


def _clase_abierta(pk):
    """La clase y si todavía se puede cambiar (su periodo no está cerrado)."""
    clase = get_object_or_404(Clase.objects.con_datos(), pk=pk)
    return clase, not clase.materia.periodo.cerrado


@solo_encargado
def editar(request, pk):
    clase, abierta = _clase_abierta(pk)
    if not abierta:
        messages.error(request, "El periodo de esa clase está cerrado. Reábrelo para cambiarla.")
        return redirect("horarios:periodos")
    form = ClaseForm(request.POST or None, instance=clase)
    if request.method == "POST" and form.is_valid():
        return _a_su_horario(_guardar(request, form, "Cambios guardados"))
    return render(request, "horarios/clase.html", {
        **_permisos(request), "form": form, "clase": clase,
    })


@require_POST
@solo_encargado
def quitar(request, pk):
    clase, abierta = _clase_abierta(pk)
    if not abierta:
        messages.error(request, "El periodo de esa clase está cerrado. Reábrelo para cambiarla.")
        return redirect("horarios:periodos")
    texto = str(clase)
    clase.delete()
    messages.success(request, f"Se quitó del horario: {texto}.")
    return _a_su_horario(clase)


# =================================================================
# CLASES DEL DÍA: IMPARTIDAS O NO
# =================================================================

@ve_todo
def dia(request):
    fecha = _fecha(request.GET.get("fecha"))
    return render(request, "horarios/dia.html", {
        **_permisos(request),
        "puede_marcar": tiene_rol(request.user, *ROLES_MARCAR_CLASE),
        "fecha": fecha,
        "hoy": timezone.localdate(),
        "anterior": fecha - timedelta(days=1),
        "siguiente": fecha + timedelta(days=1),
        "clases": servicios.clases_de_la_fecha(fecha),
    })


@require_POST
@solo_con_rol(*ROLES_MARCAR_CLASE)
def marcar_impartida(request, pk):
    fecha = _fecha(request.POST.get("fecha"))
    impartida = request.POST.get("impartida") == "si"
    clase = next((c for c in servicios.clases_de_la_fecha(fecha) if c.pk == pk), None)
    if clase is None:
        messages.error(request, "Esa clase no está en el horario de ese día.")
    else:
        servicios.marcar_sesion(
            clase, fecha, impartida, request.user, request.POST.get("motivo", ""),
        )
        messages.success(
            request,
            f"{clase.materia.nombre} {clase.grupo}".strip()
            + (" quedó como impartida." if impartida else " quedó como no impartida: sus horas no suman."),
        )
    return redirect(f"{reverse('horarios:dia')}?fecha={fecha.isoformat()}")


# =================================================================
# USO POR NIVEL
# =================================================================

@ve_todo
def uso(request):
    periodo = _periodo_elegido(request)
    fecha = _fecha(request.GET.get("semana"))
    lunes = fecha - timedelta(days=fecha.weekday())
    return render(request, "horarios/uso.html", {
        **_permisos(request),
        "uso": servicios.uso_por_nivel(_clases_de(periodo)),
        "dias": Clase.Dia.labels,
        "impartidas": servicios.impartidas_en_semana(lunes, periodo),
        "lunes": lunes,
        "sabado": lunes + timedelta(days=5),
        "periodo": periodo,
        "periodos": Periodo.objects.select_related("nivel"),
    })


# =================================================================
# PERIODOS: CIERRE Y REAPERTURA
# =================================================================

@solo_encargado
def periodos(request):
    return render(request, "horarios/periodos.html", {
        **_permisos(request),
        "periodos": Periodo.objects.select_related("nivel").annotate(
            total_materias=Count("materias", distinct=True),
            total_clases=Count("materias__clases", distinct=True),
        ).order_by("cerrado", "-fecha_inicio", "nivel__orden"),
    })


@solo_encargado
def cerrar_periodo(request, pk):
    periodo = get_object_or_404(Periodo.objects.select_related("nivel"), pk=pk)
    if periodo.cerrado:
        messages.warning(request, f"«{periodo}» ya estaba cerrado.")
        return redirect("horarios:periodos")
    if request.method == "POST":
        servicios.cambiar_cierre(periodo, True)
        messages.success(
            request,
            f"«{periodo}» quedó cerrado. Sus materias ya no salen en el vale ni sus clases en el horario.",
        )
        return redirect("horarios:periodos")
    return render(request, "horarios/cerrar_periodo.html", {
        **_permisos(request),
        "periodo": periodo,
        **servicios.resumen_cierre(periodo),
    })


@require_POST
@solo_encargado
def reabrir_periodo(request, pk):
    periodo = get_object_or_404(Periodo.objects.select_related("nivel"), pk=pk)
    servicios.cambiar_cierre(periodo, False)
    if periodo.vigente:
        messages.success(request, f"«{periodo}» está abierto otra vez.")
    else:
        messages.warning(
            request,
            f"«{periodo}» está abierto, pero hoy queda fuera de sus fechas. "
            "Sus materias no saldrán en el vale mientras no cambies las fechas.",
        )
    return redirect("horarios:periodos")
