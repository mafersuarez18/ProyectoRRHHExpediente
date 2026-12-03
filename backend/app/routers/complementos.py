"""Carpeta de complemento por empleado: documentos varios que no forman parte del checklist."""
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import STORAGE_DIR
from ..db import get_db
from ..models import Complemento, Empleado, Usuario
from ..security import puede_editar, registrar, usuario_actual
from ..services import mover, pdf

router = APIRouter(prefix="/api", tags=["complementos"])
MAX_MB = 50
# Formatos aceptados: PDF e imágenes (fotos de documentos sueltos)
FIRMAS = {b"%PDF": ("application/pdf", ".pdf"), b"\x89PNG": ("image/png", ".png"), b"\xff\xd8\xff": ("image/jpeg", ".jpg")}


def complemento_dict(c: Complemento) -> dict:
    return {"id": c.id, "empleado_id": c.empleado_id, "titulo": c.titulo, "descripcion": c.descripcion,
            "nombre_original": c.nombre_original, "tipo_mime": c.tipo_mime, "paginas": c.paginas, "bytes": c.bytes,
            "origen": c.origen, "subido_por": c.subido_por, "creado": c.creado.isoformat() if c.creado else None}


def _comp(db: Session, cid: int) -> Complemento:
    c = db.get(Complemento, cid)
    if not c:
        raise HTTPException(404, "Documento no encontrado")
    return c


@router.get("/empleados/{emp_id}/complementos")
def listar(emp_id: str, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    if not db.get(Empleado, emp_id):
        raise HTTPException(404, "Empleado no encontrado")
    q = db.query(Complemento).filter_by(empleado_id=emp_id).order_by(Complemento.creado.desc(), Complemento.id.desc())
    return [complemento_dict(c) for c in q]


@router.post("/empleados/{emp_id}/complementos", status_code=201)
async def subir(emp_id: str, archivos: list[UploadFile] = File(...), titulo: str = Form(""), descripcion: str = Form(""),
                db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    """Sube uno o varios archivos. Si no se indica título, se usa el nombre del archivo."""
    e = db.get(Empleado, emp_id)
    if not e:
        raise HTTPException(404, "Empleado no encontrado")
    creados = []
    for a in archivos:
        contenido = await a.read()
        tipo = next((v for k, v in FIRMAS.items() if contenido.startswith(k)), None)
        if not tipo:
            db.rollback()
            raise HTTPException(400, f"«{a.filename}» no es PDF, JPG ni PNG")
        if len(contenido) > MAX_MB * 1024 * 1024:
            db.rollback()
            raise HTTPException(400, f"«{a.filename}» supera {MAX_MB} MB")
        nombre = Path(a.filename or "documento").name
        t = (titulo.strip() if titulo.strip() and len(archivos) == 1 else Path(nombre).stem.replace("_", " "))[:160]
        c = Complemento(empleado_id=e.id, titulo=t, descripcion=descripcion.strip(), nombre_original=nombre, archivo="",
                        tipo_mime=tipo[0], bytes=len(contenido), origen="Subido a mano", subido_por=u.usuario)
        db.add(c)
        db.flush()
        ruta = Path("complementos") / e.id / f"{c.id:06d}{tipo[1]}"
        (STORAGE_DIR / ruta).parent.mkdir(parents=True, exist_ok=True)
        (STORAGE_DIR / ruta).write_bytes(contenido)
        c.archivo = ruta.as_posix()
        if tipo[1] == ".pdf":
            try:
                c.paginas = pdf.contar_paginas(STORAGE_DIR / ruta)
            except Exception:  # noqa: BLE001
                db.rollback()
                raise HTTPException(400, f"«{nombre}» está dañado o protegido con clave")
        else:
            c.paginas = 1
        creados.append(c)
    registrar(db, u.usuario, "carga", f"Agregó {len(creados)} documento(s) a la carpeta de complemento", e.id)
    db.commit()
    return [complemento_dict(c) for c in creados]


@router.get("/complementos/{cid}/archivo")
def archivo(cid: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    c = _comp(db, cid)
    if not (STORAGE_DIR / c.archivo).exists():
        raise HTTPException(404, "El archivo no está en el servidor")
    registrar(db, u.usuario, "consulta", f"Abrió «{c.titulo}» (complemento)", c.empleado_id)
    db.commit()
    return FileResponse(STORAGE_DIR / c.archivo, media_type=c.tipo_mime,
                        headers={"Content-Disposition": f'inline; filename="{c.empleado_id}_{Path(c.archivo).name}"'})


class ComplementoPatch(BaseModel):
    titulo: str | None = Field(None, min_length=1, max_length=160)
    descripcion: str | None = None


@router.patch("/complementos/{cid}")
def editar(cid: int, body: ComplementoPatch, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    c = _comp(db, cid)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(c, k, v.strip() if isinstance(v, str) else v)
    registrar(db, u.usuario, "empleado", f"Editó «{c.titulo}» (complemento)", c.empleado_id)
    db.commit()
    return complemento_dict(c)


class MoverIn(BaseModel):
    empleado_id: str


@router.post("/complementos/{cid}/mover")
def mover_a(cid: int, body: MoverIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    """Pasa el documento a la carpeta de complemento de otro empleado."""
    c = _comp(db, cid)
    e = db.get(Empleado, body.empleado_id)
    if not e:
        raise HTTPException(404, "Empleado no encontrado")
    if e.id == c.empleado_id:
        raise HTTPException(400, "Ya está en el expediente de ese empleado")
    origen = c.empleado_id
    viejos: list = []
    mover.mover_complemento(db, c, e, viejos)
    registrar(db, u.usuario, "empleado", f"Pasó «{c.titulo}» (complemento) al expediente de {e.nombre} ({e.id})", origen)
    registrar(db, u.usuario, "empleado", f"Recibió «{c.titulo}» (complemento) desde otro expediente", e.id)
    db.commit()
    mover.borrar_originales(viejos)
    return complemento_dict(c)


@router.delete("/complementos/{cid}")
def quitar(cid: int, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    c = _comp(db, cid)
    origen = STORAGE_DIR / c.archivo
    if origen.exists():  # nunca se borra un archivo sin dejar copia
        destino = STORAGE_DIR / "descartados" / f"complemento_{origen.name}"
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(origen), destino)
    registrar(db, u.usuario, "empleado", f"Quitó «{c.titulo}» de la carpeta de complemento", c.empleado_id)
    db.delete(c)
    db.commit()
    return {"ok": True}
