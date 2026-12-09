"""Documentos que ya existen en el expediente, y renovación de contratos a tiempo determinado.

Cuando llega un documento que ya está, una persona decide: reemplazar el anterior o conservarlo. Solo los contratos a
tiempo determinado tienen historial: al renovarse, el anterior pasa a "historico" y se sigue viendo en el expediente.
Nada se borra del disco: un documento reemplazado deja de mostrarse, pero su PDF queda guardado.
"""
import hashlib
from datetime import date, datetime
from pathlib import Path

from ..config import STORAGE_DIR
from ..models import Accion, Bono, Carga, Documento, Empleado, TipoDocumento
from .acciones import fecha_documento, tipo_anual
from .clasificador import normalizar
from .completitud import ACCIONES, ANUALES, BONOS

REEMPLAZAR, CONSERVAR, HISTORIAL = "reemplazar", "conservar", "historial"
DECISIONES = ("", REEMPLAZAR, CONSERVAR, HISTORIAL)


def es_determinado(datos: dict | None) -> bool:
    t = normalizar((datos or {}).get("Tipo de contrato") or "")
    return "determinado" in t and "indeterminado" not in t


def fecha(datos: dict | None, campo: str) -> date | None:
    try:
        return datetime.strptime(((datos or {}).get(campo) or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def vigentes(db, emp_id: str, tipo: str | None, familiar_id: int | None, carga_id: int | None = None, doc_id: int | None = None) -> list[Documento]:
    """Documentos validados del mismo tipo (y del mismo hijo). Los de la misma carga no cuentan: se subieron juntos."""
    if not tipo:
        return []
    return [d for d in db.query(Documento).filter_by(empleado_id=emp_id, tipo_key=tipo, estado="ok")
            if d.id != doc_id and (d.familiar_id == familiar_id) and (carga_id is None or d.carga_id != carga_id)]


def _misma_fecha(q, Registro, fecha):
    """Con fecha: el de esa fecha. Solo con año: el de ese año que tampoco tiene fecha."""
    return q.filter_by(anio=fecha, fecha=None) if isinstance(fecha, int) else q.filter(Registro.fecha == fecha)


def acciones_iguales(db, emp_id: str, datos: dict) -> list[Accion]:
    return _misma_fecha(db.query(Accion).filter_by(empleado_id=emp_id), Accion, fecha_documento(datos)).all()


def anuales_iguales(db, clave: str, emp_id: str, datos: dict, texto: str = "") -> list:
    """Registros anuales ya guardados que cubren lo mismo: acciones con la misma fecha; bonos con la misma fecha y tipo."""
    if clave == ACCIONES:
        return acciones_iguales(db, emp_id, datos)
    q = db.query(Bono).filter_by(empleado_id=emp_id, anio=fecha_documento(datos, BONOS))  # de los bonos solo cuenta el año
    tipo = tipo_anual(datos, BONOS, texto)
    return [b for b in q if not tipo or normalizar(b.tipo) == normalizar(tipo)]


def admite_historial(tipo: str | None, viejos: list[Documento], datos: dict) -> bool:
    return tipo == "contrato" and any(es_determinado(x) for x in (datos, *(v.datos for v in viejos)))


def sin_decidir(db, carga: Carga, grupos: list[dict]) -> list[str]:
    """Nombres de los documentos confirmados que ya existen y sobre los que no se ha decidido qué hacer."""
    tipos = {t.key: t for t in db.query(TipoDocumento)}
    faltan = []
    for g in grupos:
        tipo = tipos.get(g.get("tipo") or "")
        if not tipo or not g.get("confirmado") or g.get("descartar"):
            continue
        datos, decision = dict(g.get("fields") or []), g.get("repetido") or ""
        if tipo.key in ANUALES:
            hay = anuales_iguales(db, tipo.key, carga.empleado_id, datos)
        else:
            if tipo.regla == "por_hijo" and not g.get("familiar_id"):
                continue  # hijo nuevo
            hay = vigentes(db, carga.empleado_id, tipo.key, g.get("familiar_id"), carga.id)
        if hay and (decision not in (REEMPLAZAR, CONSERVAR, HISTORIAL)
                    or decision == HISTORIAL and not (tipo.key == "contrato" and admite_historial(tipo.key, hay, datos))):
            faltan.append(tipo.nombre)
    return faltan


def aplicar(viejos: list[Documento], nuevo: Documento, decision: str) -> None:
    """Deja un solo vigente. Historial: el contrato más reciente queda vigente y los demás (a tiempo determinado) se conservan."""
    if decision == HISTORIAL:
        ordenar_contratos([*viejos, nuevo])
        return
    for v in viejos:
        v.estado, v.motivo = "reemplazado", None


def ordenar_contratos(docs: list[Documento]) -> None:
    """docs: del más viejo al más nuevo. Manda la fecha de inicio; si empatan o no se sabe, el último que llegó."""
    orden = {id(d): i for i, d in enumerate(docs)}
    ultimo = max(docs, key=lambda d: (fecha(d.datos, "Fecha de inicio") or (date.max if d is docs[-1] else date.min), orden[id(d)]))
    for d in docs:
        if d is ultimo:
            d.estado = "ok"
        else:
            d.estado = "historico" if es_determinado(d.datos) else "reemplazado"


def contrato_vigente(e: Empleado) -> Documento | None:
    cs = [d for d in e.documentos if d.tipo_key == "contrato" and d.estado == "ok"]
    return max(cs, key=lambda d: (fecha(d.datos, "Fecha de inicio") or date.min, d.id), default=None)


def huella(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest() if ruta.exists() else ""


def misma_carga(db, carga: Carga) -> list[dict]:
    """Otras cargas donde ya se subió exactamente alguno de estos PDF."""
    salida = []
    for otra in db.query(Carga).filter(Carga.id != carga.id).order_by(Carga.id):
        for a in carga.archivos:
            if any(b["bytes"] == a["bytes"] and huella(STORAGE_DIR / b["ruta"]) == huella(STORAGE_DIR / a["ruta"]) != "" for b in otra.archivos):
                salida.append({"carga": otra.id, "archivo": a["nombre"], "empleado_id": otra.empleado_id, "estado": otra.estado,
                               "creado": otra.creado.isoformat() if otra.creado else None})
    return salida
