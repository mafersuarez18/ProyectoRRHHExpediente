"""Carga inicial del frontend y actividad reciente."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, selectinload

from ..config import UMBRAL_CONFIANZA, VERSION
from ..db import get_db
from ..models import Accion, Actividad, Bono, Carga, Documento, Empleado, LoteAccion, LoteBono, TipoDocumento, Usuario
from ..security import usuario_actual
from ..services.acciones import TIPOS_ACCION, TIPOS_BONO
from ..services.completitud import empleado_dict, tipo_dict
from .auth import usuario_dict

router = APIRouter(prefix="/api", tags=["datos"])



def contar_bandeja(db: Session) -> int:
    return (db.query(Documento).filter(Documento.estado == "rev").count() + db.query(Carga).filter(Carga.estado == "por_revisar").count()
            + db.query(Empleado).filter((Empleado.cedula.is_(None)) | (Empleado.cedula == "")).count())


@router.get("/bootstrap")
def bootstrap(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    """Todo lo que las pantallas necesitan para dibujarse (para unos cientos de empleados es liviano)."""
    tipos = db.query(TipoDocumento).order_by(TipoDocumento.orden, TipoDocumento.nombre).all()
    empleados = (db.query(Empleado).options(selectinload(Empleado.familiares), selectinload(Empleado.documentos))
                 .order_by(Empleado.nombre).all())
    return {
        "usuario": usuario_dict(u),
        "version": VERSION,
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


@router.get("/tareas")
def tareas(db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    """Lecturas en segundo plano (cargas de expedientes y lotes de bonos/acciones): las que siguen y las recién terminadas."""
    desde = datetime.now() - timedelta(hours=12)
    salida = []
    for c in db.query(Carga).filter((Carga.estado == "procesando") | (Carga.creado >= desde)).order_by(Carga.id.desc()).limit(15):
        emp = db.get(Empleado, c.empleado_id) if c.empleado_id else None
        nombre = emp.nombre if emp else "empleado por identificar"
        salida.append({"clave": f"carga-{c.id}", "titulo": f"Expediente de {nombre}", "estado": c.estado,
                       "procesadas": c.procesadas, "total": c.total_paginas, "error": c.error,
                       "url": f"revision.html?carga={c.id}", "donde": "la revisión de la carga",
                       "resultado": f"{c.total_paginas} páginas leídas, listas para revisar" if c.estado == "por_revisar" else ""})
    for Lote, Registro, pagina, nombre in ((LoteBono, Bono, "bonos.html", "Bonos"), (LoteAccion, Accion, "acciones.html", "Acciones")):
        for l in db.query(Lote).filter((Lote.estado == "procesando") | (Lote.creado >= desde)).order_by(Lote.id.desc()).limit(15):
            total = db.query(Registro).filter(Registro.lote_id == l.id).count()
            sin = db.query(Registro).filter(Registro.lote_id == l.id, Registro.empleado_id.is_(None)).count()
            salida.append({"clave": f"{nombre.lower()}-{l.id}", "titulo": f"{nombre} {l.anio} · {l.nombre_archivo}", "estado": l.estado,
                           "procesadas": l.procesadas, "total": l.paginas, "error": l.error,
                           "url": pagina + ("?tab=sin" if sin else ""), "donde": f"{nombre} → " + ("Sin asignar" if sin else f"año {l.anio}"),
                           "resultado": f"{total} registro(s): {total - sin} asociados, {sin} sin asignar" if l.estado == "listo" else ""})
    activas = [t for t in salida if t["estado"] == "procesando"]
    return {"activas": len(activas), "tareas": activas + [t for t in salida if t["estado"] != "procesando"][:10]}
