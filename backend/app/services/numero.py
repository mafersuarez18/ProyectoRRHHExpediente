"""N° de empleado: provisional mientras no se conoce, y cambio de número sin perder el expediente."""
import re

from sqlalchemy import update
from sqlalchemy.orm import Session

from ..db import Base
from ..models import Empleado

PREFIJO = "SN-"  # "sin número"


def es_provisional(emp_id: str) -> bool:
    return emp_id.startswith(PREFIJO)


def provisional(cedula: str) -> str:
    """La cédula no se repite, así que el número provisional tampoco."""
    return (PREFIJO + re.sub(r"[^A-Za-z0-9]", "", cedula))[:20]


def provisional_sin_cedula(db: Session) -> str:
    """N° provisional para quien se registra sin cédula ni N° (SN-SC1, SN-SC2…)."""
    n = 1
    while db.get(Empleado, f"{PREFIJO}SC{n}"):
        n += 1
    return f"{PREFIJO}SC{n}"


def renumerar(db: Session, e: Empleado, nuevo: str) -> Empleado:
    """Cambia el N° (es la clave de la tabla) y pasa al nuevo todo lo que apunta al anterior. No confirma la transacción."""
    viejo, cedula = e.id, e.cedula
    datos = {c.key: getattr(e, c.key) for c in Empleado.__table__.columns}
    e.cedula = f"~{viejo}"[:20] if cedula else None  # la cédula es única: se libera mientras conviven las dos filas
    db.flush()
    db.execute(Empleado.__table__.insert().values(**{**datos, "id": nuevo, "cedula": cedula}))
    for tabla in Base.metadata.sorted_tables:
        for col in ("empleado_id", "sugerido_id"):
            if col in tabla.c:
                db.execute(update(tabla).where(tabla.c[col] == viejo).values({col: nuevo}))
    db.execute(Empleado.__table__.delete().where(Empleado.__table__.c.id == viejo))
    db.expunge(e)
    db.expire_all()
    return db.get(Empleado, nuevo)
