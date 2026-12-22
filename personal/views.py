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
    ROLES_ADEUDOS,
    ROLES_CORTES,
    ROLES_HORARIO,
    ROLES_INCIDENCIAS,
    ROLES_MAQUINAS,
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
            "Prepara, entrega (asignando la máquina) y recibe la devolución de los vales.",
            reverse("almacen:cola"),
        ))
        modulos.append(_modulo(
            "Inventario",
            "Existencias de materiales y kits, entradas, bajas y conteos.",
            reverse("almacen:inventario"),
        ))

    if tiene_rol(usuario, *ROLES_ADEUDOS):
        modulos.append(_modulo(
            "Adeudos de alumnos",
            "Agrega lo que un alumno debe reponer, márcalo como saldado y consulta el material sin devolver.",
            reverse("adeudos:lista"),
        ))

    if tiene_rol(usuario, *ROLES_MAQUINAS):
        modulos.append(_modulo(
            "Máquinas y mantenimiento",
            "Ficha de cada máquina, checklists de revisión, horas de uso y relojes de mantenimiento.",
            reverse("maquinas:lista"),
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
        modulos.append(_modulo(
            "Avisos por Telegram",
            "Quién recibe en su teléfono los avisos de vales, incidencias y mantenimiento y el resumen de las 20:00, y el historial de mensajes.",
            reverse("admin:avisos_destinatario_changelist"),
        ))
    if tiene_rol(usuario, *ROLES_INCIDENCIAS):
        modulos.append(_modulo(
            "Incidencias",
            "Reporta problemas del taller, asígnalos y dales seguimiento hasta cerrarlos.",
            reverse("incidencias:tablero"),
        ))
    modulos.append(_modulo(
        "Horarios del taller",
        (
            "Clases de la semana, empalmes, horas de uso por nivel y cierre de periodos."
            if tiene_rol(usuario, ENCARGADO)
            else "Clases de la semana y horas de uso por nivel."
            if tiene_rol(usuario, *ROLES_HORARIO)
            else "Tus clases de la semana en el taller."
        ),
        reverse("horarios:semana"),
    ))
    if tiene_rol(usuario, *ROLES_CORTES):
        modulos.append(_modulo(
            "Cortes",
            (
                "Estadísticas del taller por fechas, nivel y área, con exportación a Excel y PDF."
                if tiene_rol(usuario, ENCARGADO)
                else "Material que no alcanzó, gasto de consumibles y adeudos, con exportación a Excel y PDF."
            ),
            reverse("cortes:tablero"),
        ))

    resumen = {
        "vales_pendientes": Vale.objects.filter(estado=Vale.Estado.PENDIENTE).count(),
        "vales_prestados": Vale.objects.filter(estado__in=Vale.ESTADOS_PRESTADOS).count(),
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
