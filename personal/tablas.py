"""Tablas que se muestran igual en pantalla, en la hoja para imprimir y en Excel.

Cada reporte arma sus ``Tabla`` una sola vez; aquí se les da formato para cada
salida, así las cifras siempre coinciden.
"""

from dataclasses import dataclass, field
from datetime import datetime
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone
from django.utils.formats import number_format
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

TIPO_EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Formato de Excel de cada tipo de dato. Los porcentajes van de 0 a 1.
FORMATOS = {
    "entero": "#,##0",
    "horas": '#,##0.0" h"',
    "dias": "#,##0.0",
    "porcentaje": "0%",
    "calor": "0%",
    "dinero": '"$"#,##0.00',
    "fecha": "dd/mm/yyyy",
}


class Enlace(str):
    """Un texto que en pantalla lleva a otra página; en Excel es solo texto."""

    def __new__(cls, texto, url):
        enlace = super().__new__(cls, texto)
        enlace.url = url
        return enlace


@dataclass
class Columna:
    titulo: str
    # texto, entero, horas, dias, porcentaje, dinero, fecha o calor (porcentaje con
    # el fondo más oscuro mientras mayor sea).
    tipo: str = "texto"
    # Dibuja junto al número una barra proporcional al mayor de la columna.
    barra: bool = False

    @property
    def numerica(self):
        return self.tipo not in ("texto", "fecha")


@dataclass
class Celda:
    texto: str
    columna: Columna
    url: str = ""
    # Texto con punto decimal: el CSS no entiende números localizados.
    ancho: str = ""
    calor: str = ""


@dataclass
class Tabla:
    titulo: str
    columnas: list
    filas: list = field(default_factory=list)
    vacio: str = "No hay datos con estos filtros."
    nota: str = ""

    @property
    def renglones(self):
        """Las filas como texto, listas para la plantilla."""
        mayores = [
            max((f[i] for f in self.filas if f[i]), default=0) if c.barra else 0
            for i, c in enumerate(self.columnas)
        ]
        return [
            [self._celda(v, c, m) for v, c, m in zip(fila, self.columnas, mayores)]
            for fila in self.filas
        ]

    @staticmethod
    def _celda(valor, columna, mayor):
        celda = Celda(formatear(valor, columna.tipo), columna, getattr(valor, "url", ""))
        if mayor and valor is not None:
            celda.ancho = f"{100 * float(valor) / float(mayor):.1f}"
        if columna.tipo == "calor" and valor:
            celda.calor = f"{60 * min(float(valor), 1):.0f}"
        return celda


def formatear(valor, tipo="texto"):
    if valor is None or valor == "":
        return "—"
    if tipo == "fecha":
        return f"{valor:%d/%m/%Y}"
    if tipo in ("porcentaje", "calor"):
        return f"{number_format(100 * float(valor), decimal_pos=0)}%"
    if tipo == "horas":
        return f"{number_format(valor, decimal_pos=1)} h"
    if tipo == "dinero":
        return f"${number_format(valor, decimal_pos=2, use_l10n=True, force_grouping=True)}"
    if tipo == "dias":
        return number_format(valor, decimal_pos=1)
    return str(valor)


# =================================================================
# EXCEL
# =================================================================

_VERDE = "0F766E"
_LINEA = Side(style="thin", color="D1D5DB")
BORDE = Border(left=_LINEA, right=_LINEA, top=_LINEA, bottom=_LINEA)


def poner(hoja, fila, columna, valor, tipo="texto", **estilo):
    """Escribe una celda. El texto nunca se toma como fórmula."""
    celda = hoja.cell(fila, columna)
    if isinstance(valor, str):
        celda.value = ILLEGAL_CHARACTERS_RE.sub("", str(valor))
        # Sin esto, un texto que empiece con «=» se ejecutaría al abrirlo.
        celda.data_type = "s"
    else:
        if isinstance(valor, datetime):
            valor = timezone.localtime(valor).date() if timezone.is_aware(valor) else valor.date()
        celda.value = valor
        if tipo in FORMATOS and valor is not None:
            celda.number_format = FORMATOS[tipo]
    for atributo, dato in estilo.items():
        setattr(celda, atributo, dato)
    return celda


def encabezados(hoja, fila, titulos):
    for i, titulo in enumerate(titulos, start=1):
        poner(
            hoja, fila, i, titulo,
            font=Font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=_VERDE),
            alignment=Alignment(wrap_text=True, vertical="center"), border=BORDE,
        )


def _ajustar_anchos(hoja, tablas, cifras):
    for i in range(max((len(t.columnas) for t in tablas), default=0)):
        largos = [12]
        if i == 0:
            largos += [len(etiqueta) + 3 for etiqueta, _, _ in cifras]
        for tabla in tablas:
            if i < len(tabla.columnas):
                columna = tabla.columnas[i]
                largos.append(min(len(columna.titulo) + 2, 20))
                largos += [len(formatear(f[i], columna.tipo)) + 2 for f in tabla.filas]
        hoja.column_dimensions[get_column_letter(i + 1)].width = min(max(largos), 48)


def preparar_impresion(hoja, horizontal=True):
    hoja.page_setup.orientation = "landscape" if horizontal else "portrait"
    hoja.page_setup.paperSize = hoja.PAPERSIZE_LETTER
    hoja.page_setup.fitToWidth = 1
    hoja.page_setup.fitToHeight = 0
    hoja.sheet_properties.pageSetUpPr.fitToPage = True


def escribir_hoja(hoja, titulo, detalles, tablas, cifras=()):
    """Título, renglones de contexto, cifras y tablas, una debajo de otra."""
    poner(hoja, 1, 1, titulo, font=Font(bold=True, size=15))
    fila = 2
    for texto in detalles:
        poner(hoja, fila, 1, texto, font=Font(color="6B7280"))
        fila += 1
    fila += 1
    for etiqueta, valor, tipo in cifras:
        poner(hoja, fila, 1, etiqueta, font=Font(bold=True))
        poner(hoja, fila, 2, valor, tipo, alignment=Alignment(horizontal="left"))
        fila += 1
    if cifras:
        fila += 1

    for tabla in tablas:
        if tabla.titulo:
            poner(hoja, fila, 1, tabla.titulo, font=Font(bold=True, size=12))
            fila += 1
        if tabla.nota:
            poner(hoja, fila, 1, tabla.nota, font=Font(italic=True, color="6B7280"))
            fila += 1
        if not tabla.filas:
            poner(hoja, fila, 1, tabla.vacio)
            fila += 2
            continue
        inicio = fila
        encabezados(hoja, fila, [c.titulo for c in tabla.columnas])
        for valores in tabla.filas:
            fila += 1
            for i, (valor, columna) in enumerate(zip(valores, tabla.columnas), start=1):
                poner(
                    hoja, fila, i, valor, columna.tipo, border=BORDE,
                    alignment=Alignment(
                        wrap_text=True, vertical="top",
                        horizontal="right" if columna.numerica else "left",
                    ),
                )
        if len(tablas) == 1:
            hoja.auto_filter.ref = (
                f"A{inicio}:{get_column_letter(len(tabla.columnas))}{fila}"
            )
            if inicio <= 10:  # Más abajo, lo fijo taparía la pantalla.
                hoja.freeze_panes = f"A{inicio + 1}"
        fila += 2
    _ajustar_anchos(hoja, tablas, cifras)
    preparar_impresion(hoja)


def libro_vacio():
    libro = Workbook()
    libro.remove(libro.active)
    return libro


def respuesta_excel(libro, nombre):
    memoria = BytesIO()
    libro.save(memoria)
    respuesta = HttpResponse(memoria.getvalue(), content_type=TIPO_EXCEL)
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}.xlsx"'
    return respuesta
