"""Datos de la práctica del vale: materia y profesor responsable.

Si hay materias vigentes en el catálogo, el alumno elige una de la lista.
Si todavía no se ha dado de alta ninguna (por ejemplo, al inicio de un
periodo), el alumno escribe la materia a mano para no bloquear los vales.
"""

from dataclasses import dataclass

from catalogos.models import Materia, Profesor


@dataclass
class DatosPractica:
    materia: Materia | None = None
    materia_texto: str = ""
    profesor: Profesor | None = None
    error: str = ""

    @property
    def nombre_materia(self):
        return self.materia.nombre if self.materia else self.materia_texto


def materias_vigentes():
    return (
        Materia.objects.vigentes()
        .select_related("periodo__nivel", "carrera")
        .prefetch_related("profesores")
        .order_by("periodo__nivel__orden", "nombre")
    )


def profesores_activos():
    return Profesor.objects.filter(activo=True).order_by("nombre")


def _a_entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def guardar_en_sesion(request):
    """Guarda temporalmente lo que el alumno eligió, aunque esté incompleto."""
    for campo, clave in (
        ("materia_id", "materia_id_vale"),
        ("materia", "materia_vale"),
        ("profesor_id", "profesor_vale"),
    ):
        valor = request.POST.get(campo, "").strip()
        if valor:
            request.session[clave] = valor


def leer_y_validar(request):
    """Lee la materia y el profesor (del POST o de la sesión) y los valida."""
    guardar_en_sesion(request)
    sesion = request.session

    datos = DatosPractica()
    vigentes = materias_vigentes()

    if vigentes.exists():
        materia_id = _a_entero(sesion.get("materia_id_vale"))
        datos.materia = vigentes.filter(pk=materia_id).first() if materia_id else None
        if not datos.materia:
            datos.error = "Selecciona la materia de la lista."
            return datos
    else:
        datos.materia_texto = sesion.get("materia_vale", "").strip()[:150]
        if not datos.materia_texto:
            datos.error = "Debes indicar la materia."
            return datos

    profesor_id = _a_entero(sesion.get("profesor_vale"))
    datos.profesor = (
        profesores_activos().filter(pk=profesor_id).first() if profesor_id else None
    )
    if not datos.profesor:
        datos.error = "Selecciona un profesor responsable válido."
        return datos

    if datos.materia:
        asignados = list(datos.materia.profesores.all())
        if asignados and datos.profesor not in asignados:
            datos.error = "Ese profesor no está asignado a la materia elegida."
            return datos

    return datos


def limpiar_sesion(request):
    for clave in ("materia_id_vale", "materia_vale", "profesor_vale"):
        request.session.pop(clave, None)
