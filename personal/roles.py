"""Roles del personal y sus permisos.

Los roles son grupos de Django. Se crean o actualizan solos cada vez que
se ejecuta ``python manage.py migrate`` (ver ``personal.apps``), así que
para dar acceso a alguien basta con asignarle el grupo en el admin.
"""

ENCARGADO = "Encargado de talleres"
ALMACENISTA = "Almacenista"
ACCESO_ESPECIAL = "Acceso especial"
PROFESOR = "Profesor"

ROLES = [ENCARGADO, ALMACENISTA, ACCESO_ESPECIAL, PROFESOR]

# Quiénes ven, crean y dan seguimiento a las incidencias.
ROLES_INCIDENCIAS = [ENCARGADO, ALMACENISTA, ACCESO_ESPECIAL]

# Quiénes consultan el horario completo. El profesor solo ve sus clases y
# solo el encargado lo cambia.
ROLES_HORARIO = [ENCARGADO, ALMACENISTA, ACCESO_ESPECIAL]

# Quiénes marcan si una clase se dio o no.
ROLES_MARCAR_CLASE = [ENCARGADO, ALMACENISTA]

# Quiénes ven las fichas de máquinas y llenan checklists; quiénes además
# corrigen horas, cambian el estado y registran mantenimientos. Los relojes y
# los puntos de los checklists solo los cambia el encargado.
ROLES_MAQUINAS = [ENCARGADO, ALMACENISTA, ACCESO_ESPECIAL]
ROLES_MANTENIMIENTO = [ENCARGADO, ALMACENISTA]

# Quiénes entran a los cortes. El encargado ve todos los reportes; el
# almacenista, solo los de su operación (ver ``cortes.reportes``).
ROLES_CORTES = [ENCARGADO, ALMACENISTA]

# Quiénes agregan y saldan adeudos de alumnos. Solo el encargado los cancela.
ROLES_ADEUDOS = [ENCARGADO, ALMACENISTA]


def _todos(app, *modelos):
    return [
        f"{app}.{accion}_{modelo}"
        for modelo in modelos
        for accion in ("add", "change", "delete", "view")
    ]


def _ver(app, *modelos):
    return [f"{app}.view_{modelo}" for modelo in modelos]


CATALOGOS = ("nivel", "carrera", "periodo", "profesor", "materia")

PERMISOS_POR_ROL = {
    ENCARGADO: (
        _todos("catalogos", *CATALOGOS)
        + _todos("materiales", "seccionmaterial", "material", "componentekit")
        + _todos("vales", "vale", "detallevale")
        + ["alumnos.view_alumno", "alumnos.change_alumno"]
        + ["auth.add_user", "auth.change_user", "auth.view_user", "auth.view_group"]
        + _todos("maquinas", "maquina")
        # Los puntos de checklist no se borran, se desactivan.
        + ["maquinas.add_puntochecklist", "maquinas.change_puntochecklist"]
        + _ver("maquinas", "puntochecklist")
        + ["almacen.view_movimientoinventario"]
        + _todos("avisos", "destinatario")
        + ["avisos.view_aviso"]
        + _ver("incidencias", "incidencia")
        # Las áreas no se borran, se desactivan.
        + ["horarios.add_area", "horarios.change_area", "horarios.view_area"]
    ),
    ALMACENISTA: (
        _ver("catalogos", *CATALOGOS)
        + _ver("materiales", "seccionmaterial", "material", "componentekit")
        + ["vales.view_vale", "vales.change_vale"]
        + ["vales.view_detallevale", "vales.change_detallevale"]
        + ["alumnos.view_alumno"]
        + ["maquinas.view_maquina", "maquinas.change_maquina"]
        + ["almacen.view_movimientoinventario"]
        + ["avisos.view_destinatario", "avisos.view_aviso"]
        + _ver("incidencias", "incidencia")
    ),
    ACCESO_ESPECIAL: _ver("catalogos", *CATALOGOS) + _ver("incidencias", "incidencia"),
    PROFESOR: _ver("catalogos", "periodo", "materia", "profesor"),
}


def tiene_rol(usuario, *roles):
    """True si el usuario es superusuario o pertenece a alguno de los roles."""
    if not usuario.is_authenticated:
        return False
    if usuario.is_superuser:
        return True
    return usuario.groups.filter(name__in=roles).exists()


def configurar_roles(**kwargs):
    """Crea los grupos y les asigna exactamente sus permisos."""
    from django.contrib.auth.models import Group, Permission

    for rol, permisos in PERMISOS_POR_ROL.items():
        grupo, _ = Group.objects.get_or_create(name=rol)
        objetos = []
        for permiso in permisos:
            app_label, codename = permiso.split(".")
            try:
                objetos.append(
                    Permission.objects.get(
                        content_type__app_label=app_label,
                        codename=codename,
                    )
                )
            except Permission.DoesNotExist:
                # Puede pasar en la primera migración, antes de que
                # existan todas las tablas; el siguiente migrate lo corrige.
                continue
        grupo.permissions.set(objetos)
