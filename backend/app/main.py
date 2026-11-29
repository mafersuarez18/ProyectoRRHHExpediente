"""Expedientes RRHH · IBM Venezuela — servidor local.

Ejecutar:  python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
Documentación interactiva de la API: http://127.0.0.1:8000/api/docs
"""
import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIR, VERSION
from .catalogo import actualizar as actualizar_catalogo
from .db import SessionLocal, crear_tablas
from .routers import auth, bonos, complementos, configuracion, datos, documentos, empleados, reportes
from .seed import sembrar_base

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class _OcultarToken(logging.Filter):
    """Evita que el token de sesión (?t=...) quede escrito en el registro del servidor."""
    def filter(self, record):
        if record.args:
            record.args = tuple(re.sub(r"([?&]t=)[^&\s\"]+", r"\1****", a) if isinstance(a, str) else a for a in record.args)
        return True


logging.getLogger("uvicorn.access").addFilter(_OcultarToken())



@asynccontextmanager
async def _vida(_: FastAPI):
    crear_tablas()
    with SessionLocal() as db:
        sembrar_base(db)
        for cambio in actualizar_catalogo(db):
            logging.getLogger("rrhh.catalogo").info(cambio)
    yield


app = FastAPI(title="Expedientes RRHH · IBM Venezuela", version=VERSION, docs_url="/api/docs",
              openapi_url="/api/openapi.json", lifespan=_vida)


@app.middleware("http")
async def _cabeceras(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    else:  # pantallas: el navegador pregunta siempre si hay versión nueva (si no, mezcla archivos viejos y nuevos)
        resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.exception_handler(ValueError)
async def _valor(_: Request, exc: ValueError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


app.include_router(bonos.router_acciones)
for r in (auth, datos, empleados, documentos, complementos, bonos, configuracion, reportes):
    app.include_router(r.router)


@app.get("/api/salud")
def salud():
    return {"ok": True, "version": VERSION}


if FRONTEND_DIR.exists():
    @app.get("/", include_in_schema=False)
    def _raiz():
        return RedirectResponse("/index.html")

    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
