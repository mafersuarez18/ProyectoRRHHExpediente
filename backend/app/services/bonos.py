"""Procesamiento de lotes anuales (bonos y beneficio de acciones): un PDF por año/tipo con todos los empleados.

Por cada página se buscan cédulas. Si la cédula coincide con un empleado, el registro
se asigna solo. En acciones también vale el N° de empleado (esos documentos pueden no traer cédula). Si no (cédula ilegible o ausente), queda en "Sin asignar" con el
empleado más parecido como sugerencia, para que una persona lo confirme.
"""
import logging
import re

from ..config import STORAGE_DIR
from ..db import SessionLocal
from ..models import Accion, Bono, Empleado, LoteAccion, LoteBono
from . import pdf
from .clasificador import cedulas, normalizar, similitud

log = logging.getLogger("rrhh.bonos")
RE_CI_DUDOSA = re.compile(r"\b[VE]\s*[-.]?\s*[\dOo?]{1,2}\.?[\dOo?]{3}\.?[\dOo?]{2,3}\??", re.I)


def _digitos(s: str) -> str:
    return re.sub(r"[^\d]", "", s.replace("O", "0").replace("o", "0"))


def _nombre_probable(texto: str, empleados: list[Empleado]) -> tuple[str, Empleado | None, float]:
    mejor = ("", None, 0.0)
    for linea in texto.splitlines():
        l = linea.strip()
        if len(l) < 6 or sum(c.isalpha() for c in l) < 5:
            continue
        if ":" in l and "nombre" in normalizar(l.split(":", 1)[0]):
            l = l.split(":", 1)[1].strip()
        for e in empleados:
            s = similitud(l, e.nombre)
            # permite "APELLIDO NOMBRE" invirtiendo el orden
            s = max(s, similitud(" ".join(reversed(l.split())), e.nombre))
            if s > mejor[2]:
                mejor = (l[:160], e, s)
    return mejor


def sugerir(texto: str, empleados: list[Empleado]) -> dict:
    ci_leida = ""
    m = RE_CI_DUDOSA.search(texto)
    if m:
        ci_leida = m.group(0).upper().replace(" ", "")
    nombre, emp_nombre, s_nombre = _nombre_probable(texto, empleados)
    candidato, puntaje = emp_nombre, s_nombre
    if ci_leida:
        dig = _digitos(ci_leida)
        for e in empleados:
            s = similitud(dig, _digitos(e.cedula))
            if s > puntaje:
                candidato, puntaje = e, s
    return {"nombre_leido": nombre or "Ilegible", "cedula_leida": ci_leida or "Ilegible",
            "sugerido_id": candidato.id if candidato and puntaje >= 0.5 else None,
            "coincidencia": round(puntaje * 100)}


def por_numero(texto: str, empleados: list[Empleado]) -> list[Empleado]:
    """Empleados cuyo N° aparece en el texto. Un número sin letras solo vale junto a su etiqueta."""
    norm = normalizar(texto)
    salida = []
    for e in empleados:
        n = re.escape(normalizar(e.id))
        if e.id.isdigit():
            n = r"(?:empleado|employee|serial|ficha)[a-z ]{0,12}[:#n°º.\s]*" + n
        if re.search(rf"(?<![\w-]){n}(?![\w-])", norm):
            salida.append(e)
    return salida


def procesar_lote(lote_id: int, clase: str = "bono") -> None:
    Lote, Registro = (LoteAccion, Accion) if clase == "accion" else (LoteBono, Bono)
    db = SessionLocal()
    try:
        lote = db.get(Lote, lote_id)
        ruta = STORAGE_DIR / lote.archivo
        empleados = db.query(Empleado).all()
        por_ci = {e.cedula: e for e in empleados}

        def avance(n):
            lote.procesadas = n
            db.commit()

        for p in pdf.texto_paginas(ruta, avance):
            n = p["indice"] + 1
            encontrados = [por_ci[c] for c in cedulas(p["texto"]) if c in por_ci]
            # Si la página trae una cédula desconocida, es de otra persona: no se usa el N° de empleado
            if not encontrados and clase == "accion" and not cedulas(p["texto"]):
                candidatos = por_numero(p["texto"], empleados)
                encontrados = candidatos if len(candidatos) == 1 else []
            if encontrados:
                for e in encontrados:
                    db.add(Registro(lote_id=lote.id, anio=lote.anio, tipo=lote.tipo_bono, pagina=n, empleado_id=e.id,
                                nombre_leido=e.nombre, cedula_leida=e.cedula, coincidencia=100))
            else:
                db.add(Registro(lote_id=lote.id, anio=lote.anio, tipo=lote.tipo_bono, pagina=n, **sugerir(p["texto"], empleados)))
        lote.estado = "listo"
        db.commit()
    except Exception as exc:  # noqa: BLE001
        log.exception("Error procesando lote de %s %s", clase, lote_id)
        db.rollback()
        lote = db.get(Lote, lote_id)
        lote.estado, lote.error = "error", str(exc)
        db.commit()
    finally:
        db.close()
