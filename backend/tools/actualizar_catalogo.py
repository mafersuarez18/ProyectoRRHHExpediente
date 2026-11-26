"""Aplica a una base EXISTENTE los cambios del catálogo por defecto (app/seed.py → TIPOS).

    .venv\\Scripts\\python tools\\actualizar_catalogo.py

- Crea las tablas nuevas que falten (p. ej. "complementos").
- Agrega los tipos de documento nuevos que no existan.
- Agrega a cada tipo las palabras clave nuevas que no tenga.
No borra ni cambia nada que se haya editado desde Configuración.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal, crear_tablas  # noqa: E402
from app.models import TipoDocumento  # noqa: E402
from app.services.clasificador import normalizar  # noqa: E402
from app.seed import TIPOS  # noqa: E402

crear_tablas()
with SessionLocal() as db:
    orden_max = max([t.orden for t in db.query(TipoDocumento)] or [0])
    for key, nombre, corto, icon, regla, pags, kws, campos, grupo in TIPOS:
        t = db.get(TipoDocumento, key)
        if t is None:
            orden_max += 10
            db.add(TipoDocumento(key=key, nombre=nombre, corto=corto, icon=icon, regla=regla, paginas=pags,
                                 palabras_clave=kws, campos=campos, grupo=grupo, orden=orden_max))
            print(f"+ tipo nuevo: {nombre} ({regla})")
            continue
        actuales = {normalizar(k) for k in t.palabras_clave or []}
        nuevas = [k for k in kws if normalizar(k) not in actuales]
        if nuevas:
            t.palabras_clave = list(t.palabras_clave or []) + nuevas
            print(f"~ {t.nombre}: palabras clave agregadas {nuevas}")
    db.commit()
print("Catálogo actualizado.")
