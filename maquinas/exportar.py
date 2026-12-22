"""Una revisión de máquina en Excel, acomodada como el formato en papel."""

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from personal.tablas import BORDE, encabezados, libro_vacio, poner, preparar_impresion

from .models import RespuestaChecklist

CENTRADO = Alignment(horizontal="center", vertical="top")
AJUSTADO = Alignment(wrap_text=True, vertical="top")


def libro_de_checklist(revision, respuestas):
    libro = libro_vacio()
    hoja = libro.create_sheet("Checklist")
    for columna, ancho in zip("ABCDE", (10, 52, 9, 9, 44)):
        hoja.column_dimensions[columna].width = ancho

    poner(hoja, 1, 1, f"Checklist de {revision.maquina}", font=Font(bold=True, size=15))
    datos = [
        ("Fecha de revisión", revision.fecha),
        ("Próxima revisión", revision.proxima_fecha),
        ("Quién revisó", revision.reviso),
        ("Grado y grupo o cargo", revision.cargo),
        ("Supervisor a cargo", revision.supervisor),
        ("Observaciones", revision.observaciones),
    ]
    fila = 3
    for etiqueta, valor in datos:
        poner(hoja, fila, 1, etiqueta, font=Font(bold=True))
        hoja.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=2)
        poner(
            hoja, fila, 3, "—" if valor in (None, "") else valor, "fecha",
            alignment=Alignment(horizontal="left", vertical="top", wrap_text=True),
        )
        hoja.merge_cells(start_row=fila, start_column=3, end_row=fila, end_column=5)
        fila += 1

    fila += 1
    encabezados(hoja, fila, ["No. ref.", "Partes a revisar", "BIEN", "MAL", "Observaciones"])
    hoja.print_title_rows = f"{fila}:{fila}"
    parte = None
    for r in respuestas:
        if r.seccion != parte:
            parte = r.seccion
            fila += 1
            for columna in range(1, 6):
                poner(
                    hoja, fila, columna, parte if columna == 1 else None,
                    font=Font(bold=True), fill=PatternFill("solid", fgColor="F1F5F9"), border=BORDE,
                )
            hoja.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=5)
        fila += 1
        mal = r.resultado == RespuestaChecklist.Resultado.MAL
        observacion = " ".join(filter(None, ["GRAVE." if r.grave else "", r.observacion]))
        poner(hoja, fila, 1, r.referencia, border=BORDE, alignment=AJUSTADO)
        poner(hoja, fila, 2, r.texto, border=BORDE, alignment=AJUSTADO)
        poner(hoja, fila, 3, "" if mal else "X", border=BORDE, alignment=CENTRADO)
        poner(hoja, fila, 4, "X" if mal else "", border=BORDE, alignment=CENTRADO)
        poner(hoja, fila, 5, observacion, border=BORDE, alignment=AJUSTADO)

    fila += 4
    linea = Border(top=Side(style="thin"))
    for columna, texto in ((2, "Firma de quien revisó"), (5, "Firma del supervisor")):
        poner(hoja, fila, columna, texto, border=linea, alignment=Alignment(horizontal="center"))
    preparar_impresion(hoja, horizontal=False)
    return libro
