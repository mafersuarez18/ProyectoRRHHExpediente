"""Pasar documentos de un expediente a otro (cuando se clasificaron en el empleado equivocado).

Los archivos se copian a la carpeta del destino y los originales se borran solo después de confirmar
la transacción (`borrar_originales`), para no perder nada si algo falla a mitad de camino.
"""
import re
import shutil
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import STORAGE_DIR
from ..models import Accion, Bono, Carga, Complemento, Documento, Empleado, Familiar, LoteAccion, LoteBono
from .identidad import normalizar


def _copiar(ruta: str | None, carpeta: str, destino: Empleado, viejos: list[Path]) -> str | None:
    """Copia el archivo a <carpeta>/<destino>/ y anota el original para borrarlo después."""
    if not ruta:
        return ruta
    origen = STORAGE_DIR / ruta
    nueva = Path(carpeta) / destino.id / Path(ruta).name
    if nueva.as_posix() == Path(ruta).as_posix() or not origen.exists():
        return ruta
    (STORAGE_DIR / nueva).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(origen, STORAGE_DIR / nueva)
    viejos.append(origen)
    return nueva.as_posix()


def borrar_originales(viejos: list[Path]) -> None:
    for p in viejos:
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass


def _mismo(f: Familiar, g: Familiar) -> bool:
    num = re.sub(r"\D", "", f.cedula or "")
    return f.parentesco == g.parentesco and (normalizar(f.nombre) == normalizar(g.nombre) or (num and re.sub(r"\D", "", g.cedula or "") == num))


def _familiar(db: Session, fam: Familiar, destino: Empleado, que_se_mueven: set[int]) -> Familiar:
    """El familiar va con su documento: se usa el que ya tenga el destino, se pasa entero si ya no queda
    nada suyo en el origen, o se copia si el origen conserva otros documentos de esa persona."""
    igual = next((f for f in destino.familiares if _mismo(fam, f)), None)
    if igual:
        return igual
    otros = db.query(Documento).filter(Documento.familiar_id == fam.id, Documento.id.notin_(que_se_mueven)).count()
    if not otros:
        fam.empleado_id = destino.id
        db.flush()
        db.refresh(destino)
        return fam
    copia = Familiar(empleado_id=destino.id, parentesco=fam.parentesco, nombre=fam.nombre, cedula=fam.cedula,
                     fecha_nacimiento=fam.fecha_nacimiento)
    db.add(copia)
    db.flush()
    db.refresh(destino)
    return copia


def _ficha_del_contrato(db: Session, d: Documento, origen: Empleado, destino: Empleado, que_se_mueven: set[int]) -> None:
    """Al confirmar un contrato se completa la ficha (cargo e ingreso). Si eso venía de este contrato, se va con él."""
    from .cargas import _fecha_iso
    datos = d.datos or {}
    ingreso = _fecha_iso(datos.get("Fecha de inicio", "") or "")
    cargo = (datos.get("Cargo") or "").strip()[:120]
    queda_otro = db.query(Documento).filter(Documento.empleado_id == origen.id, Documento.tipo_key == "contrato",
                                            Documento.id.notin_(que_se_mueven)).count()
    if ingreso and not destino.fecha_ingreso:
        destino.fecha_ingreso = ingreso
    if cargo and not destino.cargo:
        destino.cargo = cargo
    if not queda_otro:
        if ingreso and origen.fecha_ingreso == ingreso:
            origen.fecha_ingreso = None
        if cargo and normalizar(origen.cargo or "") == normalizar(cargo):
            origen.cargo = ""


def mover_documentos(db: Session, docs: list[Documento], destino: Empleado, viejos: list[Path]) -> int:
    ids = {d.id for d in docs}
    for d in docs:
        origen = db.get(Empleado, d.empleado_id)
        if d.familiar_id:
            fam = db.get(Familiar, d.familiar_id)
            if fam and fam.empleado_id != destino.id:
                d.familiar_id = _familiar(db, fam, destino, ids).id
        if d.tipo_key == "contrato" and origen:
            _ficha_del_contrato(db, d, origen, destino, ids)
        d.archivo = _copiar(d.archivo, "expedientes", destino, viejos)
        d.empleado_id = destino.id
    db.flush()
    return len(docs)


def mover_complemento(db: Session, c: Complemento, destino: Empleado, viejos: list[Path]) -> None:
    c.archivo = _copiar(c.archivo, "complementos", destino, viejos)
    c.empleado_id = destino.id
    db.flush()


def mover_carga(db: Session, carga: Carga, destino: Empleado, viejos: list[Path]) -> dict:
    """Toda la carga: sus documentos, los complementos y las acciones o bonos que se guardaron desde ella."""
    anterior = carga.empleado_id
    docs = db.query(Documento).filter(Documento.carga_id == carga.id, Documento.empleado_id == anterior).order_by(Documento.id).all()
    n_docs = mover_documentos(db, docs, destino, viejos)
    comps = db.query(Complemento).filter_by(empleado_id=anterior, nombre_original=f"carga_{carga.id}.pdf").all()
    for c in comps:
        mover_complemento(db, c, destino, viejos)
    anuales = 0
    for Registro, Lote in ((Accion, LoteAccion), (Bono, LoteBono)):
        for r in (db.query(Registro).join(Lote, Registro.lote_id == Lote.id)
                  .filter(Registro.empleado_id == anterior, Lote.nombre_archivo.like(f"%(carga {carga.id})"))):
            r.empleado_id, r.nombre_leido, r.cedula_leida = destino.id, destino.nombre, destino.cedula or ""
            anuales += 1
    carga.empleado_id = destino.id
    db.flush()
    return {"documentos": n_docs, "complementos": len(comps), "anuales": anuales}
