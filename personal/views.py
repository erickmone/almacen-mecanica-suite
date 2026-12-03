from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import reverse

from catalogos.models import Materia, Periodo
from vales.models import Vale

from .roles import (
    ACCESO_ESPECIAL,
    ALMACENISTA,
    ENCARGADO,
    PROFESOR,
    ROLES,
    tiene_rol,
)


def _modulo(titulo, descripcion, url=None, fase=None):
    return {
        "titulo": titulo,
        "descripcion": descripcion,
        "url": url,
        "fase": fase,
    }


@login_required
def inicio(request):
    usuario = request.user

    if not tiene_rol(usuario, *ROLES):
        raise PermissionDenied(
            "Tu cuenta no tiene un rol asignado. Pide al encargado de talleres que te dé acceso."
        )

    roles = (
        ["Administrador"]
        if usuario.is_superuser
        else list(usuario.groups.filter(name__in=ROLES).values_list("name", flat=True))
    )

    modulos = []

    if tiene_rol(usuario, ALMACENISTA, ENCARGADO):
        modulos.append(_modulo(
            "Vales",
            "Por ahora se atienden desde la administración. En la fase 2 tendrán su propia pantalla para preparar, entregar y recibir.",
            reverse("admin:vales_vale_changelist"),
        ))

    if tiene_rol(usuario, ENCARGADO):
        modulos.append(_modulo(
            "Periodos y materias",
            "Da de alta el semestre, cuatrimestre o curso y sus materias. Al cerrar un periodo, sus materias ya no salen en el vale.",
            reverse("admin:catalogos_periodo_changelist"),
        ))
        modulos.append(_modulo(
            "Profesores",
            "Lista de profesores que los alumnos pueden elegir como responsables.",
            reverse("admin:catalogos_profesor_changelist"),
        ))
        modulos.append(_modulo(
            "Usuarios del personal",
            "Crea cuentas y asigna roles: Almacenista, Acceso especial, Profesor o Encargado de talleres.",
            reverse("admin:auth_user_changelist"),
        ))
    elif tiene_rol(usuario, ALMACENISTA, ACCESO_ESPECIAL, PROFESOR):
        modulos.append(_modulo(
            "Materias vigentes",
            "Consulta las materias del periodo actual.",
            reverse("admin:catalogos_materia_changelist"),
        ))

    if tiene_rol(usuario, ALMACENISTA, ENCARGADO):
        modulos.append(_modulo("Inventario", "Existencias de materiales y kits.", fase=2))
        modulos.append(_modulo("Avisos por Telegram", "Mensajes al almacenista cuando llega un vale.", fase=3))
    if tiene_rol(usuario, ALMACENISTA, ACCESO_ESPECIAL, ENCARGADO):
        modulos.append(_modulo("Incidencias", "Reportes de incidencias y su seguimiento.", fase=4))
    if tiene_rol(usuario, ENCARGADO):
        modulos.append(_modulo("Horarios del taller", "Clases que usan el taller por nivel.", fase=5))
        modulos.append(_modulo("Máquinas y mantenimiento", "Checklists y relojes de mantenimiento.", fase=6))
        modulos.append(_modulo("Cortes de administrador", "Estadísticas y reportes.", fase=7))

    resumen = {
        "vales_pendientes": Vale.objects.filter(estado=Vale.Estado.PENDIENTE).count(),
        "periodos_vigentes": Periodo.objects.vigentes().count(),
        "materias_vigentes": Materia.objects.vigentes().count(),
    }

    return render(
        request,
        "personal/inicio.html",
        {
            "roles": roles,
            "modulos": modulos,
            "resumen": resumen,
        },
    )
