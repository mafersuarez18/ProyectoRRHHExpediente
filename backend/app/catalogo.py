"""Aplica a una base EXISTENTE los cambios del catálogo por defecto (seed.TIPOS).

El servidor lo hace solo al arrancar, una única vez por VERSION: así, lo que después se quite o edite
en Configuración no vuelve a aparecer. Al cambiar seed.TIPOS hay que subir VERSION.
No borra nada ni cambia lo que se haya editado.
"""
from sqlalchemy.orm import Session

from .models import Ajuste, TipoDocumento
from .seed import TIPOS
from .services.clasificador import normalizar

VERSION = "7"
CLAVE = "catalogo"
# Valores por defecto anteriores: solo se reemplazan si siguen iguales (nadie los editó)
RENOMBRADOS = {"matrimonio": "Acta de matrimonio"}
CAMPOS = {"contrato": [["Tipo de contrato", "Fecha de inicio"], ["Tipo de contrato", "Cargo", "Fecha de inicio"]]}
PAGINAS = {"contrato": "2–4", "riesgo": "1–2", "rutagrama": "1"}


def actualizar(db: Session, forzar: bool = False) -> list[str]:
    """Devuelve lo que cambió. forzar=True lo aplica aunque esta versión ya se haya aplicado."""
    ajuste = db.get(Ajuste, CLAVE) or Ajuste(clave=CLAVE, valor="")
    if ajuste.valor == VERSION and not forzar:
        return []
    cambios: list[str] = []
    orden_max = max([t.orden for t in db.query(TipoDocumento)] or [0])
    for key, nombre, corto, icon, regla, pags, kws, campos, grupo in TIPOS:
        t = db.get(TipoDocumento, key)
        if t is None:
            orden_max += 10
            db.add(TipoDocumento(key=key, nombre=nombre, corto=corto, icon=icon, regla=regla, paginas=pags,
                                 palabras_clave=kws, campos=campos, grupo=grupo, orden=orden_max))
            cambios.append(f"+ tipo nuevo: {nombre} ({regla})")
            continue
        if RENOMBRADOS.get(key) == t.nombre:
            cambios.append(f"~ {t.nombre} → {nombre}")
            t.nombre = nombre
        if t.campos in CAMPOS.get(key, []):
            cambios.append(f"~ {t.nombre}: datos a extraer {campos}")
            t.campos = campos
        if PAGINAS.get(key) == t.paginas:
            cambios.append(f"~ {t.nombre}: páginas {t.paginas} → {pags}")
            t.paginas = pags
        actuales = {normalizar(k) for k in t.palabras_clave or []}
        nuevas = [k for k in kws if normalizar(k) not in actuales]
        if nuevas:
            t.palabras_clave = list(t.palabras_clave or []) + nuevas
            cambios.append(f"~ {t.nombre}: palabras clave agregadas {nuevas}")
    ajuste.valor = VERSION
    db.add(ajuste)
    db.commit()
    return cambios
