from datetime import date
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import STORAGE_DIR
from ..db import get_db
from ..models import Accion, AnioAccion, AnioBono, Bono, Empleado, LoteAccion, LoteBono, Usuario
from ..security import puede_editar, registrar, usuario_actual
from ..services import pdf
from ..services.bonos import procesar_lote

PRIMER_ANIO = 2018


class AnioPatch(BaseModel):
    origen: str
    nota: str = ""


def lote_dict(l: LoteBono) -> dict:
    return {"id": l.id, "anio": l.anio, "tipo_bono": l.tipo_bono, "nombre_archivo": l.nombre_archivo, "paginas": l.paginas,
            "procesadas": l.procesadas, "estado": l.estado, "error": l.error, "tiene_archivo": bool(l.archivo),
            "creado": l.creado.isoformat() if l.creado else None}


class Asignacion(BaseModel):
    empleado_id: str


def crear_router(carpeta: str, clase: str, titulo: str, Anio, Lote, Registro) -> APIRouter:
    """Los bonos y el beneficio de acciones funcionan igual: PDF por año que se reparten entre los empleados."""
    router = APIRouter(prefix=f"/api/{carpeta}", tags=[carpeta])

    @router.get("/anios")
    def anios(db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        hoy = date.today().year
        meta = {a.anio: a for a in db.query(Anio)}
        lotes = dict(db.query(Lote.anio, func.count(Lote.id)).group_by(Lote.anio).all())
        reg = dict(db.query(Registro.anio, func.count(Registro.id)).group_by(Registro.anio).all())
        asig = dict(db.query(Registro.anio, func.count(Registro.id)).filter(Registro.empleado_id.isnot(None)).group_by(Registro.anio).all())
        salida = []
        for y in range(PRIMER_ANIO, hoy + 1):
            origen = meta[y].origen if y in meta else ("En curso" if y == hoy else "Digital" if lotes.get(y) else "Físico pendiente")
            salida.append({"anio": y, "origen": origen, "docs": lotes.get(y, 0), "registros": reg.get(y, 0), "asignados": asig.get(y, 0),
                           "nota": meta[y].nota if y in meta else ""})
        return salida

    @router.put("/anios/{anio}")
    def marcar_anio(anio: int, body: AnioPatch, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        a = db.get(Anio, anio) or Anio(anio=anio)
        a.origen, a.nota = body.origen, body.nota
        db.add(a)
        registrar(db, u.usuario, clase, f"{titulo} {anio}: marcado como «{body.origen}»")
        db.commit()
        return {"ok": True}

    @router.get("/anios/{anio}")
    def detalle_anio(anio: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        lotes = db.query(Lote).filter_by(anio=anio).order_by(Lote.creado).all()
        por_tipo = dict(db.query(Registro.tipo, func.count(Registro.id)).filter(Registro.anio == anio).group_by(Registro.tipo).all())
        return {"lotes": [lote_dict(l) for l in lotes], "por_tipo": por_tipo}

    @router.get("/sin-asignar")
    def sin_asignar(db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        q = db.query(Registro).filter(Registro.empleado_id.is_(None)).order_by(Registro.anio, Registro.id)
        return [{"id": b.id, "anio": b.anio, "nombre": b.nombre_leido, "ci": b.cedula_leida, "tipo": b.tipo,
                 "pag": f"{b.lote.nombre_archivo} · pág. {b.pagina}" if b.lote else f"pág. {b.pagina}",
                 "lote_id": b.lote_id, "pagina": b.pagina, "tiene_archivo": bool(b.lote and b.lote.archivo),
                 "sugerido": b.sugerido_id, "coincide": b.coincidencia} for b in q]

    @router.post("/{bono_id}/asignar")
    def asignar(bono_id: int, body: Asignacion, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        b = db.get(Registro, bono_id)
        e = db.get(Empleado, body.empleado_id)
        if not b or not e:
            raise HTTPException(404, "Registro o empleado no encontrado")
        b.empleado_id = e.id
        registrar(db, u.usuario, clase, f"Asignó {b.tipo} {b.anio} a {e.nombre}", e.id)
        db.commit()
        return {"ok": True}

    @router.post("/individual", status_code=201)
    async def bono_individual(empleado_id: str = Form(...), anio: int = Form(...), tipo_bono: str = Form(...), fecha: str = Form(""),
                              archivo: UploadFile | None = File(None), db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        """Registra un bono (o acción) de UN empleado (ya se sabe a quién pertenece). El PDF de soporte es opcional."""
        e = db.get(Empleado, empleado_id)
        if not e:
            raise HTTPException(404, "Empleado no encontrado")
        f = None
        if fecha:
            try:
                f = date.fromisoformat(fecha)
            except ValueError:
                raise HTTPException(400, "Fecha no válida")
            if f.year != anio:
                raise HTTPException(400, "La fecha no corresponde al año indicado")
        lote = None
        if archivo is not None and archivo.filename:
            contenido = await archivo.read()
            if not contenido.startswith(b"%PDF"):
                raise HTTPException(400, f"«{archivo.filename}» no es un PDF")
            lote = Lote(anio=anio, tipo_bono=tipo_bono, nombre_archivo=Path(archivo.filename).name, estado="listo")
            db.add(lote)
            db.flush()
            ruta = Path(carpeta) / str(anio) / f"{lote.id:05d}_{e.id}_{Path(archivo.filename).name}"
            (STORAGE_DIR / ruta).parent.mkdir(parents=True, exist_ok=True)
            (STORAGE_DIR / ruta).write_bytes(contenido)
            lote.archivo = ruta.as_posix()
            lote.paginas = lote.procesadas = pdf.contar_paginas(STORAGE_DIR / ruta)
        b = Registro(lote_id=lote.id if lote else None, anio=anio, tipo=tipo_bono, fecha=f, pagina=1, empleado_id=e.id,
                 nombre_leido=e.nombre, cedula_leida=e.cedula, coincidencia=100)
        db.add(b)
        registrar(db, u.usuario, clase, f"Registró {tipo_bono} {anio}{' con soporte PDF' if lote else ' (sin PDF)'}", e.id)
        db.commit()
        return {"id": b.id}

    @router.delete("/{bono_id}")
    def borrar_bono(bono_id: int, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        """Quita un registro de bono (p. ej. cargado por error). El PDF del lote se conserva."""
        b = db.get(Registro, bono_id)
        if not b:
            raise HTTPException(404, "Registro no encontrado")
        registrar(db, u.usuario, clase, f"Eliminó el registro {b.tipo} {b.anio}", b.empleado_id)
        db.delete(b)
        db.commit()
        return {"ok": True}

    @router.post("/lotes", status_code=201)
    async def subir_lote(background: BackgroundTasks, anio: int = Form(...), tipo_bono: str = Form(...), origen: str = Form("Digital"),
                         archivos: list[UploadFile] = File(...), db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        creados = []
        for a in archivos:
            contenido = await a.read()
            if not contenido.startswith(b"%PDF"):
                raise HTTPException(400, f"«{a.filename}» no es un PDF")
            lote = Lote(anio=anio, tipo_bono=tipo_bono, nombre_archivo=Path(a.filename).name)
            db.add(lote)
            db.flush()
            ruta = Path(carpeta) / str(anio) / f"{lote.id:05d}_{Path(a.filename).name}"
            (STORAGE_DIR / ruta).parent.mkdir(parents=True, exist_ok=True)
            (STORAGE_DIR / ruta).write_bytes(contenido)
            lote.archivo, lote.paginas = ruta.as_posix(), pdf.contar_paginas(STORAGE_DIR / ruta)
            creados.append(lote)
        meta = db.get(Anio, anio) or Anio(anio=anio)
        meta.origen = origen
        db.add(meta)
        registrar(db, u.usuario, clase, f"Subió {len(creados)} PDF de {tipo_bono} {anio}")
        db.commit()
        for l in creados:
            background.add_task(procesar_lote, l.id, clase)
        return [lote_dict(l) for l in creados]

    @router.get("/lotes/{lote_id}")
    def obtener_lote(lote_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        l = db.get(Lote, lote_id)
        if not l:
            raise HTTPException(404, "Lote no encontrado")
        return lote_dict(l)

    @router.get("/lotes/{lote_id}/pdf")
    def pdf_lote(lote_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        l = db.get(Lote, lote_id)
        if not l or not l.archivo:
            raise HTTPException(404, "Este lote no tiene archivo digital")
        return FileResponse(STORAGE_DIR / l.archivo, media_type="application/pdf")

    @router.get("/lotes/{lote_id}/pagina/{n}.png")
    def png_lote(lote_id: int, n: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        l = db.get(Lote, lote_id)
        if not l or not l.archivo:
            raise HTTPException(404, "Este lote no tiene archivo digital")
        return Response(pdf.render_png(STORAGE_DIR / l.archivo, n - 1), media_type="image/png")

    return router


router = crear_router("bonos", "bono", "Bonos", AnioBono, LoteBono, Bono)
router_acciones = crear_router("acciones", "accion", "Acciones", AnioAccion, LoteAccion, Accion)
