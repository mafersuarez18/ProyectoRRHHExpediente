"""Genera PDF de ejemplo FICTICIOS (con texto) para probar la clasificación sin escanear.

    python tools/generar_ejemplos.py  [carpeta_destino]

Crea:
  Perez_Maria_PDF1.pdf  (11 páginas: contrato 3, IVSS 2, riesgo 1, cédula 1, seguro de vida 4)
  Perez_Maria_PDF2.pdf  (4 páginas: acta de matrimonio, 2 partidas, y un croquis sin palabras clave)
  Nuevo_Empleado.pdf (5 páginas: contrato, IVSS, su cédula, la cédula de su cónyuge y acciones; no está en la demo y no trae acta)
  Acciones_2026.pdf (una página por empleado: unas con cédula, otras solo con N° de empleado, una sin identificar)
  Bonos_2026_vacacional.pdf (una página por empleado demo; una con cédula ilegible)
"""
import sys
from pathlib import Path

from fpdf import FPDF

DESTINO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "frontend" / "ejemplos"


class Doc(FPDF):
    def pagina(self, titulo: str, lineas: list[str], encabezado: str = ""):
        self.add_page()
        self.set_font("Helvetica", "", 9)
        if encabezado:
            self.cell(0, 6, encabezado, align="C", new_x="LMARGIN", new_y="NEXT")
        if titulo:
            self.set_font("Helvetica", "B", 14)
            self.cell(0, 10, titulo, align="C", new_x="LMARGIN", new_y="NEXT")
            self.ln(4)
        self.set_font("Helvetica", "", 11)
        for l in lineas:
            self.multi_cell(0, 7, l, new_x="LMARGIN", new_y="NEXT")
            self.ln(1)


RELLENO = ("Las partes declaran haber leído el presente documento y estar conformes con su contenido, "
           "firmando en señal de aceptación en la ciudad de Caracas.")


def expediente():
    a = Doc()
    a.pagina("CONTRATO DE TRABAJO", ["IBM de Venezuela, S.A., en lo sucesivo LA EMPRESA, y la ciudadana María Alejandra Pérez Rodríguez,",
                                      "Cédula: V-12.345.678, en lo sucesivo EL TRABAJADOR, celebran el presente contrato por tiempo indeterminado.",
                                      "Tipo de contrato: Tipo A", "Fecha de inicio: 12/05/2014", RELLENO], "IBM de Venezuela")
    a.pagina("", ["CLÁUSULA QUINTA. Jornada y horario de 8:00 a 17:00.", RELLENO, RELLENO])
    a.pagina("", ["CLÁUSULA DÉCIMA. Confidencialidad.", RELLENO, "Firma: __________________"])
    a.pagina("REGISTRO DE ASEGURADO - FORMA 14-02", ["Instituto Venezolano de los Seguros Sociales (IVSS)", "Cédula: V-12.345.678",
                                                     "Fecha de ingreso: 12/05/2014", RELLENO])
    a.pagina("", ["Datos del empleador: IBM de Venezuela, S.A.", RELLENO])
    a.pagina("NOTIFICACIÓN DE RIESGOS", ["En cumplimiento de la LOPCYMAT se notifica al trabajador los riesgos de su puesto.",
                                         "Fecha: 12/05/2014", RELLENO], "Seguridad y Salud Laboral")
    a.pagina("CÉDULA DE IDENTIDAD", ["República Bolivariana de Venezuela", "V-12.345.678", "Nombre: María Alejandra Pérez Rodríguez"])
    a.pagina("SEGURO DE VIDA", ["Póliza colectiva N° 99-123456", "Asegurado: María Alejandra Pérez Rodríguez",
                                "Beneficiarios: 3 registrados", RELLENO])
    for _ in range(3):
        a.pagina("", ["Condiciones generales de la cobertura. " + RELLENO, RELLENO])
    b = Doc()
    b.pagina("ACTA DE MATRIMONIO", ["Registro Civil del Municipio Chacao", "Comparecen los contrayentes María Alejandra Pérez Rodríguez,",
                                    "V-12.345.678, y Carlos Silva Méndez, V-11.890.342.", "Nombre del cónyuge: Carlos Silva Méndez",
                                    "Fecha: 18/07/2004"])
    b.pagina("ACTA DE NACIMIENTO", ["Registro Civil. Fue presentado un niño que nació el 14/01/2006.",
                                    "Nombre del hijo: Luis Fernando Pérez Silva", "Madre: María Alejandra Pérez Rodríguez, V-12.345.678"])
    b.pagina("ACTA DE NACIMIENTO", ["Registro Civil. Fue presentada una niña que nació el 02/06/2011.",
                                    "Nombre del hijo: Sofía Pérez Silva", "Madre: María Alejandra Pérez Rodríguez, V-12.345.678"])
    b.pagina("Croquis", ["Desde la casa: tomar la avenida principal, cruzar en el semáforo y seguir hasta la estación de metro.",
                         "Luego caminar dos cuadras hasta la oficina."])
    return a, b


def bonos():
    from app.seed import EMPLEADOS  # noqa: E402  (se ejecuta desde backend/)
    d = Doc()
    for i, (eid, nombre, ci, *_r) in enumerate(EMPLEADOS):
        if i == 3:
            ci = "V-1O.89?.4O1"  # cédula ilegible a propósito
        d.pagina("RECIBO DE BONO VACACIONAL 2026", [f"Nombre: {nombre.upper()}", f"C.I.: {ci}", f"N° empleado: {eid}",
                                                   "Monto: según tabulador", "Recibí conforme: ____________"], "IBM de Venezuela")
    return d


def nuevo_empleado():
    d = Doc()
    d.pagina("CONTRATO DE TRABAJO", ["IBM de Venezuela, S.A., en lo sucesivo LA EMPRESA, y el ciudadano Pedro Luis Gómez Arias,",
                                     "Cédula: V-17.222.333, en lo sucesivo EL TRABAJADOR, celebran el presente contrato por tiempo indeterminado.",
                                     "N° empleado: IBM-0815", "Cargo: Analista de Datos", "Departamento: Cloud & AI",
                                     "Tipo de contrato: Tipo A", "Fecha de inicio: 03/02/2025", RELLENO], "IBM de Venezuela")
    d.pagina("REGISTRO DE ASEGURADO - FORMA 14-02", ["Instituto Venezolano de los Seguros Sociales (IVSS)", "Cédula: V-17.222.333",
                                                     "Fecha de ingreso: 03/02/2025", RELLENO])
    d.pagina("CÉDULA DE IDENTIDAD", ["República Bolivariana de Venezuela", "V-17.222.333", "APELLIDOS GOMEZ ARIAS", "NOMBRES PEDRO LUIS"])
    d.pagina("CÉDULA DE IDENTIDAD", ["República Bolivariana de Venezuela", "V-18.444.555", "Nombres: Laura Díaz Romero"])
    d.pagina("EMPLOYEES STOCK PURCHASE PLAN", ["Employee: Pedro Luis Gómez Arias", "Fecha: 15/03/2025", RELLENO])
    return d


def acciones():
    from app.seed import EMPLEADOS  # noqa: E402
    d = Doc()
    for i, (eid, nombre, ci, *_r) in enumerate(EMPLEADOS[:6]):
        ident = [f"C.I.: {ci}"] if i < 3 else [f"Employee ID: {eid}"] if i < 5 else []
        d.pagina("EMPLOYEES STOCK PURCHASE PLAN 2026", [f"Employee: {nombre}"] + ident + ["Shares purchased: according to plan"], "IBM")
    return d


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    DESTINO.mkdir(parents=True, exist_ok=True)
    a, b = expediente()
    a.output(str(DESTINO / "Perez_Maria_PDF1.pdf"))
    b.output(str(DESTINO / "Perez_Maria_PDF2.pdf"))
    nuevo_empleado().output(str(DESTINO / "Nuevo_Empleado.pdf"))
    acciones().output(str(DESTINO / "Acciones_2026.pdf"))
    bonos().output(str(DESTINO / "Bonos_2026_vacacional.pdf"))
    print("PDF de ejemplo creados en", DESTINO)
