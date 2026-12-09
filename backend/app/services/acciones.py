"""Registros anuales (acciones y bonos): pasar un documento de un expediente al registro por año del empleado.

Las hojas de acciones y los recibos de bonos pueden venir escaneados dentro del expediente.
El clasificador las reconoce como tipos de documento ("acciones" / "bonos"), pero al confirmarlas
no van al checklist: se guardan en el año que corresponde según su fecha.
"""
import re
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import STORAGE_DIR
from ..models import Accion, Bono, Empleado, LoteAccion, LoteBono
from . import pdf
from .clasificador import normalizar

TIPOS_ACCION = ["Plan de compra de acciones (ESPP)", "Estado de cuenta de acciones", "Otro beneficio de acciones"]
TIPOS_BONO = ["Bono no salarial"]  # el único tipo de bono que existe

ACCIONES = "acciones"  # claves de los tipos de documento que van a un registro anual
BONOS = "bonos"
# clave → (Lote, Registro, carpeta en STORAGE_DIR, tipos, nombre para mensajes)
ANUALES = {
    ACCIONES: (LoteAccion, Accion, "acciones", TIPOS_ACCION, "documento de acciones"),
    BONOS: (LoteBono, Bono, "bonos", TIPOS_BONO, "recibo de bono"),
}


def fecha_documento(datos: dict, clave: str = ACCIONES) -> date | int:
    """La fecha (dd/mm/aaaa) del documento o, si solo se sabe el año, el año (aaaa) como entero.
    De los bonos solo se guarda el año: si viene la fecha completa, se toma su año."""
    valor = (next((v for k, v in (datos or {}).items() if k.lower().startswith(("año", "ano")) and v and v.strip()), "")
             or next((v for k, v in (datos or {}).items() if "fecha" in k.lower() and v and v.strip()), "")).strip()
    hoy = date.today().year
    if re.fullmatch(r"\d{4}", valor) and 1950 <= int(valor) <= hoy + 1:
        return int(valor)
    if clave == BONOS:
        m = re.search(r"\b(19[5-9]\d|20\d\d)\b", valor)
        if m and int(m.group(1)) <= hoy + 1:
            return int(m.group(1))
        raise ValueError("Falta el año (aaaa) del bono: con él se sabe a qué año pertenece")
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", valor)
    try:
        f = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except (AttributeError, ValueError):
        f = None
    if f is None or not 1950 <= f.year <= hoy + 1:
        raise ValueError(f"Falta el año (aaaa) o la fecha (dd/mm/aaaa) del {ANUALES[clave][4]}: con ella se sabe a qué año pertenece")
    return f


def anio_de(fecha: date | int) -> int:
    return fecha if isinstance(fecha, int) else fecha.year


def tipo_anual(datos: dict, clave: str, texto: str = "") -> str:
    """Tipo de bono/acción: el escrito en los datos ("Tipo de bono") o, si no, el que se nombre en el texto leído."""
    tipos = ANUALES[clave][3]
    escrito = next((v.strip() for k, v in (datos or {}).items() if k.lower().startswith("tipo") and v and v.strip()), "")
    if escrito:
        return next((t for t in tipos if normalizar(t) == normalizar(escrito)), escrito[:60])
    norm = normalizar(texto)
    return next((t for t in tipos if normalizar(t) in norm), tipos[0])


def registrar_anual(db: Session, clave: str, emp: Empleado, fecha: date | int, tipo: str, origen: list[tuple], nombre_archivo: str):
    """origen: páginas [(pdf, índice)]. Vacío = registro sin PDF. Devuelve el registro (Accion o Bono)."""
    Lote, Registro, carpeta, _, _ = ANUALES[clave]
    anio, fecha = anio_de(fecha), (None if isinstance(fecha, int) else fecha)
    lote = None
    if origen:
        lote = Lote(anio=anio, tipo_bono=tipo, nombre_archivo=nombre_archivo, estado="listo",
                    paginas=len(origen), procesadas=len(origen))
        db.add(lote)
        db.flush()
        ruta = Path(carpeta) / str(anio) / f"{lote.id:05d}_{emp.id}.pdf"
        pdf.extraer_paginas(origen, STORAGE_DIR / ruta)
        lote.archivo = ruta.as_posix()
    r = Registro(lote_id=lote.id if lote else None, anio=anio, tipo=tipo, fecha=fecha, pagina=1, pagina_fin=len(origen) or None, empleado_id=emp.id,
                 nombre_leido=emp.nombre, cedula_leida=emp.cedula, coincidencia=100)
    db.add(r)
    db.flush()
    return r


def registrar_desde_pdf(db: Session, emp: Empleado, fecha: date, origen: list[tuple], nombre_archivo: str) -> Accion:
    """Compatibilidad: registra un documento de acciones."""
    return registrar_anual(db, ACCIONES, emp, fecha, TIPOS_ACCION[0], origen, nombre_archivo)
