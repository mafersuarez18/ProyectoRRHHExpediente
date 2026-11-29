"""Reglas de completitud del expediente y forma en que se envían los datos al frontend.

Las reglas salen del catálogo de tipos (columna `regla`), así que un tipo nuevo
creado en Configuración aparece solo en faltantes, expediente y reportes.
"""
from datetime import date

from ..models import Documento, Empleado, TipoDocumento

ORDEN_ESTADO = {"ok": 2, "rev": 1, "falta": 0}


CEDULA_CONYUGE = "cedula_conyuge"
ACCIONES = "acciones"  # se reconoce en las cargas, pero se guarda por año (tabla acciones), no en el checklist


def tiene_cedula_conyuge(e: Empleado) -> bool:
    """Hay cédula del cónyuge: el número está registrado o el documento está validado."""
    return (any(f.parentesco == "conyuge" and (f.cedula or "").strip() for f in e.familiares)
            or any(d.tipo_key == CEDULA_CONYUGE and d.estado == "ok" for d in e.documentos))


def es_casado(e: Empleado) -> bool:
    """Exige el acta de matrimonio o concubinato si el estado civil es casado(a)/concubino(a),
    si tiene un cónyuge registrado o si está su cédula."""
    return ((e.estado_civil or "").lower().startswith(("casad", "concub"))
            or any(f.parentesco == "conyuge" for f in e.familiares) or tiene_cedula_conyuge(e))


def alertas(e: Empleado, cells: dict, tipos: list[TipoDocumento]) -> list[dict]:
    """Soportes que hay que solicitar al empleado."""
    acta = next((t for t in tipos if t.regla == "casado" and cells.get(t.key) == "falta"), None)
    if not acta or not tiene_cedula_conyuge(e):
        return []
    cony = next((f for f in e.familiares if f.parentesco == "conyuge"), None)
    quien = f" ({cony.nombre}{', ' + cony.cedula if cony.cedula else ''})" if cony else ""
    return [{"clave": "acta_conyuge", "tipo": acta.key, "titulo": f"Solicitar: {acta.nombre}",
             "detalle": f"Está la cédula del cónyuge{quien}, pero falta el acta de matrimonio o concubinato como soporte."}]


def _mejor(docs: list[Documento]) -> str:
    if not docs:
        return "falta"
    return max((d.estado for d in docs), key=lambda s: ORDEN_ESTADO.get(s, 0))


def iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def tipo_dict(t: TipoDocumento) -> dict:
    return {"key": t.key, "nombre": t.nombre, "corto": t.corto, "icon": t.icon, "regla": t.regla,
            "paginas": t.paginas, "keywords": t.palabras_clave or [], "extraer": t.campos or [],
            "grupo": t.grupo, "activo": t.activo, "orden": t.orden}


def empleado_dict(e: Empleado, tipos: list[TipoDocumento]) -> dict:
    activos = [t for t in tipos if t.activo]
    conyuge = next((f for f in e.familiares if f.parentesco == "conyuge"), None)
    hijos = [f for f in e.familiares if f.parentesco == "hijo"]
    por_tipo: dict[str, list[Documento]] = {}
    for d in e.documentos:
        if d.tipo_key and d.estado in ORDEN_ESTADO:  # ignora "reemplazado"
            por_tipo.setdefault(d.tipo_key, []).append(d)

    tipo_hijo = next((t for t in activos if t.regla == "por_hijo"), None)
    items, docs, cells = [], {}, {}
    hijos_out = []
    for h in hijos:
        st = _mejor([d for d in por_tipo.get(tipo_hijo.key, []) if d.familiar_id == h.id]) if tipo_hijo else "na"
        hijos_out.append({"id": h.id, "nombre": h.nombre, "ci": h.cedula, "nac": iso(h.fecha_nacimiento), "doc": st})

    for t in activos:
        if t.regla == "por_hijo":
            if not hijos:
                cells[t.key] = "na"
                continue
            estados = []
            for h in hijos:
                st = _mejor([d for d in por_tipo.get(t.key, []) if d.familiar_id == h.id])
                estados.append(st)
                corto = " ".join(h.nombre.split()[:2])
                items.append({"key": t.key, "hijo_id": h.id, "label": f"{t.corto} · {corto}", "icon": t.icon, "st": st})
            cells[t.key] = "falta" if "falta" in estados else "rev" if "rev" in estados else "ok"
            continue
        st = _mejor(por_tipo.get(t.key, []))
        aplica = t.regla == "obligatorio" or (t.regla == "casado" and es_casado(e)) or (t.regla == "opcional" and st != "falta")
        if not aplica:
            cells[t.key] = "na"
            continue
        docs[t.key] = st
        cells[t.key] = st
        items.append({"key": t.key, "label": t.nombre, "icon": t.icon, "st": st})

    ok = sum(1 for i in items if i["st"] == "ok")
    return {
        "id": e.id, "nombre": e.nombre, "ci": e.cedula, "cargo": e.cargo, "area": e.area,
        "ingreso": iso(e.fecha_ingreso), "civil": e.estado_civil, "estado": e.estado,
        "conyuge": {"id": conyuge.id, "nombre": conyuge.nombre, "ci": conyuge.cedula} if conyuge else None,
        "hijos": hijos_out, "docs": docs, "cells": cells, "items": items,
        "alertas": alertas(e, cells, activos),
        "pct": round(ok / len(items) * 100) if items else 100,
    }


def documento_dict(d: Documento) -> dict:
    return {
        "id": d.id, "empleado_id": d.empleado_id, "tipo": d.tipo_key,
        "tipo_nombre": d.tipo.nombre if d.tipo else "Página no reconocida",
        "familiar_id": d.familiar_id, "familiar": d.familiar.nombre if d.familiar else None,
        "estado": d.estado, "motivo": d.motivo, "detalle": d.detalle, "confianza": d.confianza,
        "datos": d.datos or {}, "tiene_archivo": bool(d.archivo), "paginas": d.paginas, "origen": d.origen,
        "validado_por": d.validado_por, "validado_en": d.validado_en.isoformat() if d.validado_en else None,
        "creado": d.creado.isoformat() if d.creado else None, "carga_id": d.carga_id,
    }
