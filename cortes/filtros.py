"""Fechas, nivel y área de un corte, leídos de la dirección de la página."""

from calendar import monthrange
from datetime import date, timedelta
from urllib.parse import urlencode

from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from django.utils.dateparse import parse_date

from catalogos.models import Nivel, Periodo
from materiales.models import SeccionMaterial

RANGOS = [
    ("hoy", "Hoy"),
    ("semana", "Esta semana"),
    ("mes", "Este mes"),
    ("fechas", "Otras fechas"),
]


def _fecha(texto):
    try:
        fecha = parse_date(texto or "")
    except ValueError:
        return None
    # Lejos de los límites del calendario para poder sumar y restar días.
    return fecha if fecha and 2000 <= fecha.year <= 2100 else None


def _elegido(consulta, pk):
    return consulta.filter(pk=int(pk)).first() if (pk or "").isdecimal() else None


class Filtro:
    """Lo que no se entienda se ignora: sin nada válido, es el mes en curso.

    Un periodo escolar trae sus fechas y deja solo los vales y clases de sus
    materias, así que manda sobre el nivel.
    """

    def __init__(self, datos):
        self.hoy = timezone.localdate()
        self.area = _elegido(SeccionMaterial.objects.all(), datos.get("area"))
        self.nivel = _elegido(Nivel.objects.all(), datos.get("nivel"))
        self.periodo = None
        self.rango = datos.get("rango", "")

        if self.rango.startswith("periodo-"):
            self.periodo = _elegido(
                Periodo.objects.select_related("nivel"), self.rango.removeprefix("periodo-"),
            )
        if self.periodo:
            self.nivel = self.periodo.nivel
            self.desde, self.hasta = self.periodo.fecha_inicio, self.periodo.fecha_fin
            return

        desde, hasta = _fecha(datos.get("desde")), _fecha(datos.get("hasta"))
        if self.rango == "fechas" and (desde or hasta):
            desde, hasta = desde or hasta, hasta or desde
            self.desde, self.hasta = min(desde, hasta), max(desde, hasta)
        elif self.rango == "hoy":
            self.desde = self.hasta = self.hoy
        elif self.rango == "semana":
            self.desde = self.hoy - timedelta(days=self.hoy.weekday())
            self.hasta = self.desde + timedelta(days=6)
        else:
            self.rango = "mes"
            self.desde = self.hoy.replace(day=1)
            self.hasta = date(
                self.hoy.year, self.hoy.month, monthrange(self.hoy.year, self.hoy.month)[1],
            )

    @property
    def fechas(self):
        return self.desde, self.hasta

    @property
    def consulta(self):
        """Los mismos filtros, para agregarlos a un enlace."""
        datos = {"rango": self.rango}
        if self.rango == "fechas":
            datos.update(desde=self.desde.isoformat(), hasta=self.hasta.isoformat())
        if self.nivel and not self.periodo:
            datos["nivel"] = self.nivel.pk
        if self.area:
            datos["area"] = self.area.pk
        return urlencode(datos)

    def texto(self, usa=("fechas", "nivel", "area")):
        """Los filtros en palabras; solo los que usa el reporte."""
        partes = []
        if "fechas" in usa:
            partes.append(
                f"Del {self.desde:%d/%m/%Y} al {self.hasta:%d/%m/%Y}"
                if self.desde != self.hasta else f"{self.desde:%d/%m/%Y}"
            )
        else:
            partes.append(f"Al día de hoy, {self.hoy:%d/%m/%Y}")
        if "nivel" in usa:
            partes.append(str(self.periodo or self.nivel or "Todos los niveles"))
        if "area" in usa:
            partes.append(str(self.area or "Todas las áreas"))
        return " · ".join(partes)

    # Cada función recibe la ruta hasta el vale, la materia o el material.

    def por_nivel(self, consulta, vale=""):
        ruta = f"{vale}materia_catalogo__periodo"
        if self.periodo:
            return consulta.filter(**{ruta: self.periodo})
        if self.nivel:
            return consulta.filter(**{f"{ruta}__nivel": self.nivel})
        return consulta

    def por_area(self, consulta, campo):
        return consulta.filter(**{campo: self.area}) if self.area else consulta

    def por_dia_de_vale(self, detalles):
        """Vales para esas fechas: el día de entrega o, si no tiene, el de solicitud."""
        return con_dia(detalles).filter(dia__range=self.fechas)


def con_dia(detalles):
    return detalles.annotate(
        dia=Coalesce("vale__fecha_entrega_programada", TruncDate("vale__fecha_solicitud"))
    )
