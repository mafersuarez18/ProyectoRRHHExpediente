"""Carga inicial del frontend y actividad reciente."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, selectinload

from ..config import UMBRAL_CONFIANZA
from ..db import get_db
from ..models import Actividad, Carga, Documento, Empleado, TipoDocumento, Usuario
from ..security import usuario_actual
from ..services.acciones import TIPOS_ACCION
from ..services.completitud import empleado_dict, tipo_dict
from .auth import usuario_dict

router = APIRouter(prefix="/api", tags=["datos"])

TIPOS_BONO = ["Bono vacacional", "Bono de fin de año", "Bono de productividad", "Bono especial"]


def contar_bandeja(db: Session) -> int:
    return db.query(Documento).filter(Documento.estado == "rev").count() + db.query(Carga).filter(Carga.estado == "por_revisar").count()


@router.get("/bootstrap")
def bootstrap(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    """Todo lo que las pantallas necesitan para dibujarse (para unos cientos de empleados es liviano)."""
    tipos = db.query(TipoDocumento).order_by(TipoDocumento.orden, TipoDocumento.nombre).all()
    empleados = (db.query(Empleado).options(selectinload(Empleado.familiares), selectinload(Empleado.documentos))
                 .order_by(Empleado.nombre).all())
    return {
        "usuario": usuario_dict(u),
        "tiposDocumento": [tipo_dict(t) for t in tipos],
        "empleados": [empleado_dict(e, tipos) for e in empleados],
        "totalEmpleados": sum(1 for e in empleados if e.estado == "Activo"),
        "bandejaCount": contar_bandeja(db),
        "tiposBono": TIPOS_BONO,
        "tiposAccion": TIPOS_ACCION,
        "umbral": UMBRAL_CONFIANZA,
    }


@router.get("/actividad")
def actividad(limite: int = 20, empleado_id: str | None = None, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    q = db.query(Actividad)
    if empleado_id:
        q = q.filter(Actividad.empleado_id == empleado_id)
    return [{"fecha": a.fecha.isoformat(), "usuario": a.usuario, "accion": a.accion, "detalle": a.detalle, "empleado_id": a.empleado_id}
            for a in q.order_by(Actividad.fecha.desc(), Actividad.id.desc()).limit(min(limite, 200))]
