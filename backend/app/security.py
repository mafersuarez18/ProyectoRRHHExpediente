"""Autenticación local: usuarios en la base, contraseñas con PBKDF2 y sesiones con token."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import SESSION_HOURS
from .db import get_db
from .models import Actividad, Sesion, Usuario

_ITER = 240_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITER)
    return f"pbkdf2${_ITER}${salt}${dk.hex()}"


def verificar_password(password: str, guardado: str) -> bool:
    try:
        _, it, salt, h = guardado.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(dk.hex(), h)
    except ValueError:
        return False


def crear_sesion(db: Session, usuario: Usuario) -> str:
    db.query(Sesion).filter(Sesion.expira < datetime.now()).delete()
    token = secrets.token_urlsafe(32)
    db.add(Sesion(token=token, usuario_id=usuario.id, expira=datetime.now() + timedelta(hours=SESSION_HOURS)))
    db.commit()
    return token


def _token(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    # Para <img>/<iframe> (no pueden enviar encabezados) se acepta ?t=
    return request.query_params.get("t")


def usuario_actual(request: Request, db: Session = Depends(get_db)) -> Usuario:
    token = _token(request)
    s = db.get(Sesion, token) if token else None
    if not s or s.expira < datetime.now() or not s.usuario.activo:
        raise HTTPException(401, "Sesión no válida o vencida")
    return s.usuario


def requiere(*roles: str):
    """Dependencia que exige uno de los roles indicados."""
    def _dep(u: Usuario = Depends(usuario_actual)) -> Usuario:
        if u.rol not in roles:
            raise HTTPException(403, "No tiene permisos para esta acción")
        return u
    return _dep


puede_editar = requiere("admin", "rrhh")
solo_admin = requiere("admin")


def registrar(db: Session, usuario: str, accion: str, detalle: str, empleado_id: str | None = None):
    db.add(Actividad(usuario=usuario, accion=accion, detalle=detalle, empleado_id=empleado_id))
