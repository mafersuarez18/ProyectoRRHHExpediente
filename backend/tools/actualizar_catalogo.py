"""Aplica a mano los cambios del catálogo por defecto (el servidor ya lo hace solo al arrancar; ver app/catalogo.py).

    .venv\\Scripts\\python tools\\actualizar_catalogo.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.catalogo import actualizar  # noqa: E402
from app.db import SessionLocal, crear_tablas  # noqa: E402

crear_tablas()
with SessionLocal() as db:
    for cambio in actualizar(db, forzar=True):
        print(cambio)
print("Catálogo actualizado.")
