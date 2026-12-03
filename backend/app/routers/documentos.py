"""Documentos ya separados, carga de PDF de expediente y bandeja de revisión."""
import shutil
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import MAX_PDFS_POR_CARGA, STORAGE_DIR
from ..db import get_db
from ..models import Carga, Documento, Empleado, Familiar, TipoDocumento, Usuario
from ..security import puede_editar, registrar, usuario_actual
from ..services import cargas as svc
from ..services import mover, pdf, repetidos
from ..services.acciones import fecha_documento, registrar_anual, tipo_anual
from ..services.completitud import ANUALES, BONOS, CEDULA_CONYUGE, documento_dict
from ..services.identidad import identificar
from .empleados import EmpleadoIn, crear_empleado

router = APIRouter(prefix="/api", tags=["documentos"])
MAX_MB = 150


# ---------------- Documentos ----------------

def _doc(db: Session, doc_id: int) -> Documento:
    d = db.get(Documento, doc_id)
    if not d:
        raise HTTPException(404, "Documento no encontrado")
    return d


@router.get("/documentos/{doc_id}")
def obtener_documento(doc_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    return documento_dict(_doc(db, doc_id))


@router.get("/documentos/{doc_id}/pdf")
def pdf_documento(doc_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    d = _doc(db, doc_id)
    if not d.archivo or not (STORAGE_DIR / d.archivo).exists():
        raise HTTPException(404, "Este documento no tiene archivo digital")
    registrar(db, u.usuario, "consulta", f"Abrió {d.tipo.nombre if d.tipo else 'documento'} #{d.id}", d.empleado_id)
    db.commit()
    return FileResponse(STORAGE_DIR / d.archivo, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{d.empleado_id}_{d.tipo_key or "doc"}_{d.id}.pdf"'})


@router.get("/documentos/{doc_id}/pagina/{n}.png")
def png_documento(doc_id: int, n: int, ancho: int = 900, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    d = _doc(db, doc_id)
    if not d.archivo:
        raise HTTPException(404, "Este documento no tiene archivo digital")
    return Response(pdf.render_png(STORAGE_DIR / d.archivo, n - 1, min(ancho, 1600)), media_type="image/png")


class Validacion(BaseModel):
    tipo: str | None = None
    datos: dict | None = None
    familiar_id: int | None = None
    fecha_nacimiento: str | None = None  # dd/mm/aaaa, para partidas de nacimiento
    repetido: Literal["", "reemplazar", "conservar", "historial"] = ""


def _decidir_repetido(db: Session, d: Documento, body: Validacion) -> list:
    """Documentos que ya cubren lo mismo. Si los hay y no se dijo qué hacer, se pregunta (409)."""
    tipo, datos = body.tipo or d.tipo_key, body.datos if body.datos is not None else (d.datos or {})
    if d.estado == "ok" or not tipo:
        return []
    if tipo in ANUALES:
        viejos, historial = repetidos.anuales_iguales(db, tipo, d.empleado_id, datos), False
        cuales = [{"id": None, "detalle": f"{a.tipo} {a.anio}"} for a in viejos]
    else:
        t = db.get(TipoDocumento, tipo)
        fam = (body.familiar_id or d.familiar_id) if t and t.regla == "por_hijo" else d.familiar_id
        viejos = repetidos.vigentes(db, d.empleado_id, tipo, fam, d.carga_id, d.id)
        historial = repetidos.admite_historial(tipo, viejos, datos)
        cuales = [{"id": v.id, "detalle": f"{v.tipo.nombre}{' · ' + v.familiar.nombre if v.familiar else ''}, guardado el {v.creado:%d/%m/%Y}",
                   "tiene_archivo": bool(v.archivo), "tipo": v.tipo_key} for v in viejos]
    if viejos and (not body.repetido or (body.repetido == repetidos.HISTORIAL and not historial)):
        raise HTTPException(409, {"mensaje": "Este documento ya existe en el expediente", "existentes": cuales, "historial": historial})
    return viejos


class DatosIn(BaseModel):
    datos: dict[str, str]


@router.patch("/documentos/{doc_id}/datos")
def corregir_datos(doc_id: int, body: DatosIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    """Corrige los datos leídos de un documento ya guardado (p. ej. la fecha de fin de un contrato)."""
    d = _doc(db, doc_id)
    for k, v in body.datos.items():
        if v.strip() and "fecha" in k.lower() and not svc._fecha_iso(v.strip()):
            raise HTTPException(400, f"{k}: fecha no válida (use dd/mm/aaaa)")
    d.datos = {**(d.datos or {}), **{k: v.strip() for k, v in body.datos.items()}}
    registrar(db, u.usuario, "validacion", f"Corrigió datos de {d.tipo.nombre if d.tipo else 'documento'} #{d.id}", d.empleado_id)
    db.commit()
    return documento_dict(d)


@router.post("/documentos/{doc_id}/validar")
def validar(doc_id: int, body: Validacion, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    d = _doc(db, doc_id)
    viejos = _decidir_repetido(db, d, body)
    if viejos and body.repetido == repetidos.CONSERVAR:
        descartar(doc_id, db, u)
        return {"id": doc_id, "estado": "descartado"}
    if body.tipo:
        if not db.get(TipoDocumento, body.tipo):
            raise HTTPException(400, "Tipo de documento no válido")
        d.tipo_key = body.tipo
    if not d.tipo_key:
        raise HTTPException(400, "Elija el tipo de documento antes de confirmar")
    if body.datos is not None:
        d.datos = body.datos
    if body.familiar_id is not None:
        d.familiar_id = body.familiar_id
    if body.fecha_nacimiento:
        nac = svc._fecha_iso(body.fecha_nacimiento)
        if not nac:
            raise HTTPException(400, "Fecha de nacimiento no válida (use dd/mm/aaaa)")
        if d.familiar_id:
            db.get(Familiar, d.familiar_id).fecha_nacimiento = nac
        d.datos = {**(d.datos or {}), "Fecha de nacimiento": body.fecha_nacimiento}
    if d.tipo_key in ANUALES:  # no va al checklist: pasa al registro anual (acciones o bonos)
        clave = d.tipo_key
        tipo_reg = tipo_anual(d.datos, clave)
        if not tipo_reg:
            raise HTTPException(400, "Indique el tipo de bono del recibo (Bono no salarial)")
        ruta = STORAGE_DIR / d.archivo if d.archivo else None
        paginas = [(ruta, i) for i in range(pdf.contar_paginas(ruta))] if ruta and ruta.exists() else []
        for vieja in viejos:
            db.delete(vieja)
        a = registrar_anual(db, clave, d.empleado, fecha_documento(d.datos, clave), tipo_reg, paginas, d.origen or f"documento_{d.id}.pdf")
        registrar(db, u.usuario, "bono" if clave == BONOS else "accion", f"Registró {a.tipo} {a.anio}", d.empleado_id)
        db.delete(d)
        db.commit()
        return {"id": doc_id, "estado": "ok", "bono" if clave == BONOS else "accion": a.id, "anio": a.anio}
    d.estado, d.motivo, d.validado_por, d.validado_en = "ok", None, u.usuario, datetime.now()
    if viejos and d.tipo_key not in ANUALES:
        repetidos.aplicar(viejos, d, body.repetido)
    db.flush()
    db.refresh(d)
    if d.tipo.regla == "casado" or d.tipo_key == CEDULA_CONYUGE:
        svc.aplicar_conyuge(db, d.empleado, d.datos or {}, completar=d.tipo_key == CEDULA_CONYUGE)
    registrar(db, u.usuario, "validacion", f"Validó {db.get(TipoDocumento, d.tipo_key).nombre}", d.empleado_id)
    db.commit()
    return documento_dict(d)


class MoverIn(BaseModel):
    empleado_id: str


def destino_de(db: Session, body: MoverIn, actual: str | None) -> Empleado:
    e = db.get(Empleado, body.empleado_id)
    if not e:
        raise HTTPException(404, "Empleado no encontrado")
    if e.id == actual:
        raise HTTPException(400, "Ya está en el expediente de ese empleado")
    return e


@router.post("/documentos/{doc_id}/mover")
def mover_documento(doc_id: int, body: MoverIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    """Pasa un documento al expediente de otro empleado (se clasificó en el equivocado)."""
    d = _doc(db, doc_id)
    origen = db.get(Empleado, d.empleado_id)
    e = destino_de(db, body, d.empleado_id)
    viejos: list = []
    mover.mover_documentos(db, [d], e, viejos)
    nombre = d.tipo.nombre if d.tipo else "Documento"
    registrar(db, u.usuario, "empleado", f"Pasó {nombre} #{d.id} al expediente de {e.nombre} ({e.id})", origen.id if origen else None)
    registrar(db, u.usuario, "empleado", f"Recibió {nombre} #{d.id} desde el expediente de {origen.nombre if origen else '?'}", e.id)
    db.commit()
    mover.borrar_originales(viejos)
    return {"ok": True, "empleado_id": e.id}


@router.delete("/documentos/{doc_id}")
def descartar(doc_id: int, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    d = _doc(db, doc_id)
    if d.archivo:
        destino = STORAGE_DIR / "descartados" / Path(d.archivo).name
        destino.parent.mkdir(parents=True, exist_ok=True)
        if (STORAGE_DIR / d.archivo).exists():
            shutil.move(str(STORAGE_DIR / d.archivo), destino)  # nunca se borra un escaneo sin dejar copia
    registrar(db, u.usuario, "validacion", f"Descartó documento #{d.id} ({d.origen})", d.empleado_id)
    db.delete(d)
    db.commit()
    return {"ok": True}


@router.get("/bandeja")
def bandeja(db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    items = []
    for c in db.query(Carga).filter(Carga.estado == "por_revisar").order_by(Carga.creado):
        items.append({"id": f"c{c.id}", "carga": c.id, "emp": c.empleado_id, "doc": f"Carga sin revisar · {c.total_paginas} páginas",
                      "motivo": "carga", "conf": 0, "detalle": "Se procesó pero nadie ha revisado la clasificación." if c.empleado_id
                      else "No está asociada a ningún empleado: identifíquelo o regístrelo.", "tipo": None})
    for e in db.query(Empleado).filter((Empleado.cedula.is_(None)) | (Empleado.cedula == "")).order_by(Empleado.nombre):
        items.append({"id": f"e{e.id}", "emp": e.id, "doc": "Falta la cédula del empleado", "motivo": "sin_cedula", "conf": 0,
                      "detalle": "Se registró sin cédula porque no era legible o no aparecía en el documento. Agréguela en su expediente.",
                      "tipo": None})
    for d in db.query(Documento).filter(Documento.estado == "rev").order_by(Documento.creado):
        items.append({"id": f"d{d.id}", "documento": d.id, "emp": d.empleado_id,
                      "doc": d.tipo.nombre if d.tipo else f"Página no reconocida · {d.origen}",
                      "motivo": d.motivo or "media", "conf": d.confianza, "detalle": d.detalle, "tipo": d.tipo_key,
                      "familiar_id": d.familiar_id, "familiar": d.familiar.nombre if d.familiar else None,
                      "tiene_archivo": bool(d.archivo), "datos": d.datos or {}})
    return items


# ---------------- Cargas (PDF escaneados de un expediente) ----------------

def carga_dict(c: Carga, con_texto: bool = False) -> dict:
    paginas = c.paginas if con_texto else [{k: v for k, v in p.items() if k not in ("texto", "carnet", "tabla", "numero")} for p in c.paginas]
    return {"id": c.id, "empleado_id": c.empleado_id, "estado": c.estado, "archivos": [{k: a[k] for k in ("nombre", "paginas", "bytes")} for a in c.archivos],
            "paginas": paginas, "grupos": c.grupos, "total_paginas": c.total_paginas, "procesadas": c.procesadas,
            "error": c.error, "ocr": pdf.ocr_disponible(), "creado": c.creado.isoformat() if c.creado else None}


@router.post("/cargas", status_code=201)
async def crear_carga(background: BackgroundTasks, empleado_id: str = Form(""), archivos: list[UploadFile] = File(...),
                      db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    """empleado_id vacío: el sistema propone de quién son los PDF y se decide al revisar."""
    if empleado_id and not db.get(Empleado, empleado_id):
        raise HTTPException(404, "Empleado no encontrado")
    if not 1 <= len(archivos) <= MAX_PDFS_POR_CARGA:
        raise HTTPException(400, f"Suba entre 1 y {MAX_PDFS_POR_CARGA} PDF por expediente")
    carga = Carga(empleado_id=empleado_id or None, usuario=u.usuario)
    db.add(carga)
    db.flush()
    carpeta = Path("cargas") / f"{carga.id:06d}"
    (STORAGE_DIR / carpeta).mkdir(parents=True, exist_ok=True)
    info = []
    for i, a in enumerate(archivos, 1):
        contenido = await a.read()
        if not contenido.startswith(b"%PDF"):
            db.rollback()
            raise HTTPException(400, f"«{a.filename}» no es un PDF")
        if len(contenido) > MAX_MB * 1024 * 1024:
            db.rollback()
            raise HTTPException(400, f"«{a.filename}» supera {MAX_MB} MB")
        ruta = carpeta / f"PDF{i}.pdf"
        (STORAGE_DIR / ruta).write_bytes(contenido)
        try:
            n = pdf.contar_paginas(STORAGE_DIR / ruta)
        except Exception:  # noqa: BLE001
            db.rollback()
            raise HTTPException(400, f"«{a.filename}» está dañado o protegido con clave")
        info.append({"nombre": a.filename, "ruta": ruta.as_posix(), "paginas": n, "bytes": len(contenido)})
    carga.archivos, carga.total_paginas = info, sum(x["paginas"] for x in info)
    registrar(db, u.usuario, "carga", f"Subió {len(info)} PDF ({carga.total_paginas} páginas)", empleado_id or None)
    db.commit()
    background.add_task(svc.procesar_carga, carga.id)
    return carga_dict(carga)


@router.get("/cargas")
def listar_cargas(empleado_id: str | None = None, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    q = db.query(Carga)
    if empleado_id:
        q = q.filter(Carga.empleado_id == empleado_id)
    return [carga_dict(c) for c in q.order_by(Carga.creado.desc()).limit(50)]


def _carga(db: Session, carga_id: int) -> Carga:
    c = db.get(Carga, carga_id)
    if not c:
        raise HTTPException(404, "Carga no encontrada")
    return c


@router.get("/cargas/{carga_id}")
def obtener_carga(carga_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    c = _carga(db, carga_id)
    salida = carga_dict(c)
    if c.estado == "por_revisar":
        salida["repetida"] = repetidos.misma_carga(db, c)
    if c.empleado_id is None and c.estado == "por_revisar":
        salida["identidad"] = identificar(c.paginas, c.grupos, db.query(Empleado).all())
    return salida


@router.post("/cargas/{carga_id}/releer")
def releer_carga(carga_id: int, background: BackgroundTasks, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    """Vuelve a leer los PDF ya subidos (p. ej. después de instalar el OCR o de cambiar las palabras clave)."""
    c = _carga(db, carga_id)
    if c.estado not in ("por_revisar", "error"):
        raise HTTPException(409, f"La carga está en estado «{c.estado}»")
    c.estado, c.procesadas, c.error = "procesando", 0, ""
    registrar(db, u.usuario, "carga", f"Volvió a leer la carga #{c.id}", c.empleado_id)
    db.commit()
    background.add_task(svc.procesar_carga, c.id)
    return carga_dict(c)


class AsignarEmpleado(BaseModel):
    empleado_id: str | None = None  # uno que ya existe…
    nuevo: EmpleadoIn | None = None  # …o los datos del que se registra


@router.post("/cargas/{carga_id}/empleado")
def asignar_empleado(carga_id: int, body: AsignarEmpleado, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    """Dice de quién es una carga que se subió sin empleado y vuelve a clasificarla con sus datos."""
    c = _carga(db, carga_id)
    if c.empleado_id is not None or c.estado != "por_revisar":
        raise HTTPException(409, "Esta carga ya tiene empleado o todavía no se puede revisar")
    if bool(body.empleado_id) == bool(body.nuevo):
        raise HTTPException(400, "Elija un empleado existente o complete los datos del nuevo")
    e = crear_empleado(db, body.nuevo, u.usuario) if body.nuevo else db.get(Empleado, body.empleado_id)
    if not e:
        raise HTTPException(404, "Empleado no encontrado")
    c.empleado_id = e.id
    svc.armar_grupos(db, c, c.paginas)
    registrar(db, u.usuario, "carga", f"Asoció la carga #{c.id} ({c.total_paginas} páginas)", e.id)
    db.commit()
    return carga_dict(c)


@router.post("/cargas/{carga_id}/mover")
def mover_carga(carga_id: int, body: MoverIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    """Pasa una carga ya guardada, con todo lo que salió de ella, al expediente de otro empleado."""
    c = _carga(db, carga_id)
    if c.estado != "confirmada" or not c.empleado_id:
        raise HTTPException(409, "Solo se puede pasar una carga ya revisada; si está por revisar, cambie el empleado en la revisión")
    origen = db.get(Empleado, c.empleado_id)
    e = destino_de(db, body, c.empleado_id)
    viejos: list = []
    r = mover.mover_carga(db, c, e, viejos)
    registrar(db, u.usuario, "carga", f"Pasó la carga #{c.id} ({r['documentos']} documento(s)) al expediente de {e.nombre} ({e.id})", origen.id)
    registrar(db, u.usuario, "carga", f"Recibió la carga #{c.id} ({r['documentos']} documento(s)) desde el expediente de {origen.nombre}", e.id)
    db.commit()
    mover.borrar_originales(viejos)
    return {**r, "empleado_id": e.id}


@router.get("/cargas/{carga_id}/pagina/{n}.png")
def png_carga(carga_id: int, n: int, ancho: int = 900, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    c = _carga(db, carga_id)
    ref, giro = None, 0
    if c.paginas and 1 <= n <= len(c.paginas):
        ref = (c.archivos[c.paginas[n - 1]["archivo"]]["ruta"], c.paginas[n - 1]["indice"])
        giro = c.paginas[n - 1].get("giro", 0)
    else:  # aún procesando: calcular a partir de los archivos
        base = 0
        for a in c.archivos:
            if n <= base + a["paginas"]:
                ref = (a["ruta"], n - base - 1)
                break
            base += a["paginas"]
    if not ref:
        raise HTTPException(404, "Página inexistente")
    cache = STORAGE_DIR / "cache" / f"carga{c.id}_{n}_{ancho}{f'_g{giro}' if giro else ''}.png"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(pdf.render_png(STORAGE_DIR / ref[0], ref[1], min(ancho, 1600), giro))
    return FileResponse(cache, media_type="image/png")


class GiroIn(BaseModel):
    grados: int  # 90 = a la derecha, -90 = a la izquierda, 180 = de cabeza


@router.post("/cargas/{carga_id}/pagina/{n}/girar")
def girar_pagina(carga_id: int, n: int, body: GiroIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    """Gira una página de la carga y lo recuerda: se ve así en la revisión y se guarda así en el expediente."""
    c = _carga(db, carga_id)
    if body.grados % 90:
        raise HTTPException(400, "Solo se puede girar de 90 en 90 grados")
    if not c.paginas or not 1 <= n <= len(c.paginas):
        raise HTTPException(404, "Página inexistente")
    paginas = [dict(p) for p in c.paginas]
    paginas[n - 1]["giro"] = (paginas[n - 1].get("giro", 0) + body.grados) % 360
    c.paginas = paginas
    db.commit()
    return {"pagina": n, "giro": paginas[n - 1]["giro"]}


class PropuestaIn(BaseModel):
    tipo: str
    pages: list[int]


@router.post("/cargas/{carga_id}/proponer")
def proponer_documento(carga_id: int, body: PropuestaIn, db: Session = Depends(get_db), _: Usuario = Depends(puede_editar)):
    """Llena los datos de un documento cuyas páginas se separaron o movieron en la revisión. No guarda nada."""
    c = _carga(db, carga_id)
    t = db.query(TipoDocumento).filter_by(key=body.tipo).first()
    if not t or not body.pages or not all(1 <= n <= len(c.paginas or []) for n in body.pages):
        raise HTTPException(400, "Tipo o páginas no válidos")
    return svc.proponer(db, c, t, body.pages)


class GrupoIn(BaseModel):
    tipo: str | None = None
    pages: list[int]
    fields: list[list[str]] = []
    conf: int = 0
    nota: str = ""
    familiar_id: int | None = None
    confirmado: bool = False
    descartar: bool = False
    repetido: Literal["", "reemplazar", "conservar", "historial"] = ""  # qué hacer si ya existe


class Confirmacion(BaseModel):
    grupos: list[GrupoIn]


@router.post("/cargas/{carga_id}/confirmar")
def confirmar_carga(carga_id: int, body: Confirmacion, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    c = _carga(db, carga_id)
    if c.estado != "por_revisar":
        raise HTTPException(409, f"La carga está en estado «{c.estado}»")
    if c.empleado_id is None:
        raise HTTPException(409, "Primero indique de qué empleado es la carga")
    usadas = [p for g in body.grupos for p in g.pages]
    if sorted(usadas) != list(range(1, c.total_paginas + 1)):
        raise HTTPException(400, "Cada página debe pertenecer exactamente a un documento")
    grupos = [g.model_dump() for g in body.grupos]
    faltan = repetidos.sin_decidir(db, c, grupos)
    if faltan:
        raise HTTPException(409, f"Ya existe en el expediente: {', '.join(faltan)}. Elija si reemplazarlo o dejar el anterior.")
    res = svc.confirmar(db, c, grupos, u.usuario)
    registrar(db, u.usuario, "validacion", f"Revisó carga #{c.id}: {res['creados']} documentos guardados, {res['pendientes']} a bandeja", c.empleado_id)
    db.commit()
    return res


@router.delete("/cargas/{carga_id}")
def cancelar_carga(carga_id: int, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    c = _carga(db, carga_id)
    if c.estado == "confirmada":
        raise HTTPException(409, "No se puede cancelar una carga ya confirmada")
    shutil.rmtree(STORAGE_DIR / "cargas" / f"{c.id:06d}", ignore_errors=True)
    registrar(db, u.usuario, "carga", f"Canceló la carga #{c.id}", c.empleado_id)
    db.delete(c)
    db.commit()
    return {"ok": True}
