"""Beneficio de acciones: pasar un documento de un expediente al registro anual del empleado."""
import re
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import STORAGE_DIR
from ..models import Accion, Empleado, LoteAccion
from . import pdf

TIPOS_ACCION = ["Plan de compra de acciones (ESPP)", "Estado de cuenta de acciones", "Otro beneficio de acciones"]


def fecha_documento(datos: dict) -> date:
    valor = next((v for k, v in (datos or {}).items() if "fecha" in k.lower()), "")
    m = re.match(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*$", valor or "")
    try:
        f = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except (AttributeError, ValueError):
        f = None
    if f is None or not 1990 <= f.year <= date.today().year + 1:
        raise ValueError("Falta la fecha (dd/mm/aaaa) del documento de acciones: con ella se sabe a qué año pertenece")
    return f


def registrar_desde_pdf(db: Session, emp: Empleado, fecha: date, origen: list[tuple[Path, int]], nombre_archivo: str) -> Accion:
    """origen: páginas [(pdf, índice)]. Vacío = registro sin PDF."""
    lote = None
    if origen:
        lote = LoteAccion(anio=fecha.year, tipo_bono=TIPOS_ACCION[0], nombre_archivo=nombre_archivo, estado="listo",
                          paginas=len(origen), procesadas=len(origen))
        db.add(lote)
        db.flush()
        ruta = Path("acciones") / str(fecha.year) / f"{lote.id:05d}_{emp.id}.pdf"
        pdf.extraer_paginas(origen, STORAGE_DIR / ruta)
        lote.archivo = ruta.as_posix()
    a = Accion(lote_id=lote.id if lote else None, anio=fecha.year, tipo=TIPOS_ACCION[0], fecha=fecha, pagina=1, empleado_id=emp.id,
               nombre_leido=emp.nombre, cedula_leida=emp.cedula, coincidencia=100)
    db.add(a)
    db.flush()
    return a
