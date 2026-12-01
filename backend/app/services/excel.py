"""Exportaciones e importación en Excel (openpyxl, todo local)."""
import io
from datetime import date, datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

AZUL = PatternFill("solid", fgColor="0F62FE")

COLUMNAS_EMPLEADOS = ["N° empleado", "Nombre completo", "Cédula", "Cargo", "Área", "Fecha de ingreso (dd/mm/aaaa)", "Estado civil", "Estado"]


def libro(titulo: str, encabezados: list[str], filas: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = titulo[:31]
    ws.append(encabezados)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = AZUL
        c.alignment = Alignment(vertical="center")
    for f in filas:
        ws.append(f)
    for i, enc in enumerate(encabezados, 1):
        ancho = max([len(str(enc))] + [len(str(f[i - 1] or "")) for f in filas[:300]])
        ws.column_dimensions[ws.cell(1, i).column_letter].width = min(60, ancho + 2)
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _fecha(v) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Fecha no válida: {s}")


def leer_empleados(contenido: bytes) -> tuple[list[dict], list[str]]:
    """Lee la plantilla de empleados. Devuelve (filas válidas, errores)."""
    ws = load_workbook(io.BytesIO(contenido), data_only=True).active
    filas, errores = [], []
    for n, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not row or not any(row):
            continue
        row = list(row) + [None] * (8 - len(row))
        try:
            celda = int(row[2]) if isinstance(row[2], float) and row[2].is_integer() else row[2]  # cédula escrita como número
            num, nombre, ci = (str(row[0] or "").strip(), str(row[1] or "").strip(), str(celda or "").strip().upper())
            if not (nombre and ci):
                raise ValueError("Nombre y cédula son obligatorios")
            filas.append({"id": num, "nombre": nombre, "cedula": ci, "cargo": str(row[3] or "").strip(),
                          "area": str(row[4] or "").strip(), "fecha_ingreso": _fecha(row[5]),
                          "estado_civil": str(row[6] or "Soltero(a)").strip(), "estado": str(row[7] or "Activo").strip()})
        except ValueError as exc:
            errores.append(f"Fila {n}: {exc}")
    return filas, errores
