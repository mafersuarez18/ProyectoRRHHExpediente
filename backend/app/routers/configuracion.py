"""Catálogo de tipos de documento, usuarios y estado del sistema."""
import re
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import DATABASE_URL, STORAGE_DIR, UMBRAL_CONFIANZA, VERSION
from ..db import get_db
from ..models import Documento, Empleado, TipoDocumento, Usuario
from ..security import hash_password, puede_editar, registrar, solo_admin, usuario_actual
from ..services import pdf, requisitos
from ..services.clasificador import confianza, normalizar, puntuar
from ..services.completitud import tipo_dict
from .auth import usuario_dict

router = APIRouter(prefix="/api", tags=["configuración"])
REGLAS = "^(obligatorio|casado|por_hijo|opcional)$"


class TipoIn(BaseModel):
    nombre: str = Field(min_length=3)
    corto: str = ""
    icon: str = "description"
    regla: str = Field("obligatorio", pattern=REGLAS)
    paginas: str = "1"
    keywords: list[str] = []
    extraer: list[str] = []
    grupo: str = ""
    activo: bool = True


class TipoPatch(BaseModel):
    nombre: str | None = None
    corto: str | None = None
    icon: str | None = None
    regla: str | None = Field(None, pattern=REGLAS)
    paginas: str | None = None
    keywords: list[str] | None = None
    extraer: list[str] | None = None
    grupo: str | None = None
    activo: bool | None = None


def _slug(nombre: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", normalizar(nombre)).strip("_")[:40] or "tipo"


@router.get("/tipos")
def listar_tipos(db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    return [tipo_dict(t) for t in db.query(TipoDocumento).order_by(TipoDocumento.orden, TipoDocumento.nombre)]


@router.post("/tipos", status_code=201)
def crear_tipo(body: TipoIn, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    base = key = _slug(body.nombre)
    i = 2
    while db.get(TipoDocumento, key):
        key, i = f"{base}_{i}", i + 1
    orden = (db.query(TipoDocumento).count() + 1) * 10
    t = TipoDocumento(key=key, nombre=body.nombre.strip(), corto=(body.corto or body.nombre)[:40], icon=body.icon, regla=body.regla,
                      paginas=body.paginas, palabras_clave=[k.strip() for k in body.keywords if k.strip()],
                      campos=[c.strip() for c in body.extraer if c.strip()], grupo=body.grupo, activo=body.activo, orden=orden)
    db.add(t)
    registrar(db, u.usuario, "config", f"Creó el tipo de documento «{t.nombre}»")
    db.commit()
    return tipo_dict(t)


@router.patch("/tipos/{key}")
def editar_tipo(key: str, body: TipoPatch, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    t = db.get(TipoDocumento, key)
    if not t:
        raise HTTPException(404, "Tipo no encontrado")
    mapa = {"keywords": "palabras_clave", "extraer": "campos"}
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(t, mapa.get(k, k), v)
    registrar(db, u.usuario, "config", f"Editó el tipo de documento «{t.nombre}»")
    db.commit()
    return tipo_dict(t)


@router.delete("/tipos/{key}")
def borrar_tipo(key: str, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    t = db.get(TipoDocumento, key)
    if not t:
        raise HTTPException(404, "Tipo no encontrado")
    if db.query(Documento).filter_by(tipo_key=key).count():
        raise HTTPException(409, "Hay documentos de este tipo. Desactívelo en lugar de borrarlo.")
    registrar(db, u.usuario, "config", f"Eliminó el tipo de documento «{t.nombre}»")
    db.delete(t)
    db.commit()
    return {"ok": True}


@router.post("/tipos/probar")
async def probar_tipo(archivo: UploadFile = File(...), keywords: str = Form(""), db: Session = Depends(get_db),
                      _: Usuario = Depends(usuario_actual)):
    """Prueba palabras clave contra un PDF de muestra. keywords = lista separada por '|'."""
    claves = [k.strip() for k in keywords.split("|") if k.strip()]
    if not claves:
        raise HTTPException(400, "Agregue al menos una palabra clave")
    prueba = {"key": "_prueba", "nombre": "Nuevo tipo", "palabras_clave": claves}
    otros = [{"key": t.key, "nombre": t.nombre, "palabras_clave": t.palabras_clave or []}
             for t in db.query(TipoDocumento).filter_by(activo=True)]
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "muestra.pdf"
        ruta.write_bytes(await archivo.read())
        try:
            paginas = pdf.texto_paginas(ruta)
        except Exception:  # noqa: BLE001
            raise HTTPException(400, "No se pudo leer el PDF")
    salida = []
    for p in paginas:
        r = puntuar(p["texto"], [prueba] + otros)
        propio = next((h for t, h in r if t["key"] == "_prueba"), [])
        mejor = r[0][0]["nombre"] if r else None
        salida.append({"pagina": p["indice"] + 1, "encontradas": propio, "confianza": confianza(len(propio), len(claves)),
                       "gana": mejor, "sin_texto": len(p["texto"].strip()) < 25, "ocr": p["ocr"]})
    return {"paginas": salida, "ocr_disponible": pdf.ocr_disponible()}


# ---------------- Usuarios ----------------

class UsuarioIn(BaseModel):
    usuario: str = Field(min_length=3, max_length=60)
    nombre: str = Field(min_length=3)
    rol: str = Field("rrhh", pattern="^(admin|rrhh|consulta)$")
    password: str = Field(min_length=8)


class UsuarioPatch(BaseModel):
    nombre: str | None = None
    rol: str | None = Field(None, pattern="^(admin|rrhh|consulta)$")
    activo: bool | None = None
    password: str | None = Field(None, min_length=8)


@router.get("/usuarios")
def listar_usuarios(db: Session = Depends(get_db), _: Usuario = Depends(solo_admin)):
    return [usuario_dict(u) for u in db.query(Usuario).order_by(Usuario.nombre)]


@router.post("/usuarios", status_code=201)
def crear_usuario(body: UsuarioIn, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    nombre_usuario = body.usuario.strip().lower()
    if db.query(Usuario).filter_by(usuario=nombre_usuario).first():
        raise HTTPException(409, "Ese usuario ya existe")
    n = Usuario(usuario=nombre_usuario, nombre=body.nombre, rol=body.rol, password_hash=hash_password(body.password))
    db.add(n)
    registrar(db, u.usuario, "config", f"Creó el usuario {nombre_usuario} ({body.rol})")
    db.commit()
    return usuario_dict(n)


@router.patch("/usuarios/{uid}")
def editar_usuario(uid: int, body: UsuarioPatch, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    n = db.get(Usuario, uid)
    if not n:
        raise HTTPException(404, "Usuario no encontrado")
    datos = body.model_dump(exclude_unset=True)
    if n.id == u.id and (datos.get("activo") is False or datos.get("rol", "admin") != "admin"):
        raise HTTPException(400, "No puede quitarse a sí mismo el acceso de administrador")
    if "password" in datos:
        n.password_hash = hash_password(datos.pop("password"))
    for k, v in datos.items():
        setattr(n, k, v)
    registrar(db, u.usuario, "config", f"Editó el usuario {n.usuario}")
    db.commit()
    return usuario_dict(n)


class CambioClave(BaseModel):
    actual: str
    nueva: str = Field(min_length=8)


@router.post("/usuarios/yo/clave")
def cambiar_clave(body: CambioClave, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    from ..security import verificar_password
    if not verificar_password(body.actual, u.password_hash):
        raise HTTPException(400, "La contraseña actual no es correcta")
    u.password_hash = hash_password(body.nueva)
    db.merge(u)
    db.commit()
    return {"ok": True}


# ---------------- Sistema ----------------

@router.get("/sistema")
def sistema(db: Session = Depends(get_db), _: Usuario = Depends(puede_editar)):
    motor = DATABASE_URL.split(":", 1)[0].split("+")[0]
    total, usado, libre = shutil.disk_usage(STORAGE_DIR)
    peso = sum(f.stat().st_size for f in STORAGE_DIR.rglob("*") if f.is_file())
    return {"version": VERSION, "motor": {"sqlite": "SQLite (archivo local)", "postgresql": "PostgreSQL"}.get(motor, motor),
            "base": re.sub(r"//([^:/]+):[^@]+@", r"//\1:****@", DATABASE_URL), "almacenamiento": str(STORAGE_DIR),
            "archivos_mb": round(peso / 1048576, 1), "disco_libre_gb": round(libre / 1073741824, 1),
            "ocr": pdf.ocr_disponible(), "requisitos": requisitos.revisar(), "umbral": UMBRAL_CONFIANZA,
            "empleados": db.query(Empleado).count(), "documentos": db.query(Documento).count()}
