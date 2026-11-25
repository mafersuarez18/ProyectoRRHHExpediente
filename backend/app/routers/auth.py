from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Sesion, Usuario
from ..security import crear_sesion, usuario_actual, verificar_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Login(BaseModel):
    usuario: str
    password: str


def usuario_dict(u: Usuario) -> dict:
    return {"id": u.id, "usuario": u.usuario, "nombre": u.nombre, "rol": u.rol, "activo": u.activo}


@router.post("/login")
def login(body: Login, db: Session = Depends(get_db)):
    u = db.query(Usuario).filter(Usuario.usuario == body.usuario.strip().lower()).first()
    if not u or not u.activo or not verificar_password(body.password, u.password_hash):
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    return {"token": crear_sesion(db, u), "usuario": usuario_dict(u)}


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    token = request.headers.get("Authorization", "")[7:].strip()
    db.query(Sesion).filter(Sesion.token == token).delete()
    db.commit()
    return {"ok": True}


@router.get("/yo")
def yo(u: Usuario = Depends(usuario_actual)):
    return usuario_dict(u)
