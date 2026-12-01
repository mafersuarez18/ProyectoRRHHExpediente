import re
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Accion, Bono, Empleado, Familiar, TipoDocumento, Usuario
from ..security import puede_editar, registrar, usuario_actual
from ..services import excel, pdf
from ..services.clasificador import formato_cedula
from ..services.numero import es_provisional, provisional, provisional_sin_cedula, renumerar
from ..services.completitud import documento_dict, empleado_dict

router = APIRouter(prefix="/api/empleados", tags=["empleados"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class EmpleadoIn(BaseModel):
    id: str = Field("", max_length=20, pattern=r"^\s*([A-Za-z0-9][A-Za-z0-9._ -]*)?$")  # vacío = provisional; también es nombre de carpeta
    nombre: str = Field(min_length=3)
    cedula: str = Field("", max_length=20)  # puede faltar: el sistema avisa hasta que se complete
    cargo: str = ""
    area: str = ""
    fecha_ingreso: date | None = None
    estado_civil: str = "Soltero(a)"
    estado: str = "Activo"


class EmpleadoPatch(BaseModel):
    id: str | None = Field(None, max_length=20, pattern=r"^\s*([A-Za-z0-9][A-Za-z0-9._ -]*)?$")
    nombre: str | None = None
    cedula: str | None = None
    cargo: str | None = None
    area: str | None = None
    fecha_ingreso: date | None = None
    estado_civil: str | None = None
    estado: str | None = None


class FamiliarIn(BaseModel):
    parentesco: str = Field(pattern="^(conyuge|hijo)$")
    nombre: str = Field(min_length=2)
    cedula: str = ""
    fecha_nacimiento: date | None = None


def _emp(db: Session, emp_id: str) -> Empleado:
    e = db.get(Empleado, emp_id)
    if not e:
        raise HTTPException(404, "Empleado no encontrado")
    return e


def _tipos(db: Session):
    return db.query(TipoDocumento).order_by(TipoDocumento.orden).all()


@router.get("")
def listar(db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    tipos = _tipos(db)
    return [empleado_dict(e, tipos) for e in db.query(Empleado).order_by(Empleado.nombre)]


CEDULA_VALIDA = re.compile(r"^[VE]-\d{1,3}(\.\d{3}){1,2}$")


def _cedula(valor: str | None) -> str | None:
    """Se escribe de cualquier forma (10156639, 10.156.639, v-10156639…) y se guarda como V-10.156.639. None si está vacía."""
    v = formato_cedula(valor or "")
    if v and not CEDULA_VALIDA.match(v):
        raise HTTPException(400, f"«{valor}» no parece una cédula: escriba solo los números (6 a 9 dígitos), con o sin V- / E-")
    return v or None


def crear_empleado(db: Session, body: EmpleadoIn, usuario: str) -> Empleado:
    """Agrega el empleado (sin confirmar la transacción)."""
    ci = _cedula(body.cedula)
    num = body.id.strip() or (provisional(ci) if ci else provisional_sin_cedula(db))
    if body.id.strip() and db.get(Empleado, num):
        raise HTTPException(409, "Ya existe un empleado con ese número")
    otro = ci and next((x for x in db.query(Empleado) if x.cedula and formato_cedula(x.cedula) == ci), None)
    if otro:
        raise HTTPException(409, f"Ya existe un empleado con esa cédula: {otro.nombre} ({otro.id})")
    if db.get(Empleado, num):
        raise HTTPException(409, "Ya existe un empleado con ese número provisional; escriba el N° de empleado")
    e = Empleado(**{**body.model_dump(), "id": num, "nombre": body.nombre.strip(), "cedula": ci})
    db.add(e)
    registrar(db, usuario, "empleado", f"Registró a {e.nombre}", e.id)
    db.flush()
    return e


@router.post("", status_code=201)
def crear(body: EmpleadoIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    e = crear_empleado(db, body, u.usuario)
    db.commit()
    return empleado_dict(e, _tipos(db))


@router.get("/plantilla.xlsx")
def plantilla(_: Usuario = Depends(usuario_actual)):
    data = excel.libro("Empleados", excel.COLUMNAS_EMPLEADOS,
                       [["IBM-0001", "Nombre Apellido Apellido", "V-12.345.678", "Cargo", "Área", "01/02/2020", "Casado(a)", "Activo"]])
    return Response(data, media_type=XLSX, headers={"Content-Disposition": 'attachment; filename="plantilla_empleados.xlsx"'})


@router.post("/importar")
async def importar(archivo: UploadFile = File(...), db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    filas, errores = excel.leer_empleados(await archivo.read())
    nuevos = actualizados = 0
    for f in filas:
        f["cedula"] = formato_cedula(f["cedula"])
        mismo = db.query(Empleado).filter(Empleado.cedula == f["cedula"]).first()
        if not f["id"]:  # sin número: es el de esa cédula, o uno nuevo con número provisional
            f["id"] = mismo.id if mismo else provisional(f["cedula"])
        elif mismo and es_provisional(mismo.id) and not db.get(Empleado, f["id"]):  # ya llegó su número definitivo
            renumerar(db, mismo, f["id"])
        e = db.get(Empleado, f["id"])
        otro = db.query(Empleado).filter(Empleado.cedula == f["cedula"], Empleado.id != f["id"]).first()
        if otro:
            errores.append(f"{f['id']}: la cédula {f['cedula']} ya pertenece a {otro.id}")
            continue
        if e:
            for k, v in f.items():
                setattr(e, k, v)
            actualizados += 1
        else:
            db.add(Empleado(**f))
            nuevos += 1
    registrar(db, u.usuario, "empleado", f"Importó Excel: {nuevos} nuevos, {actualizados} actualizados")
    db.commit()
    return {"nuevos": nuevos, "actualizados": actualizados, "errores": errores}


@router.get("/exportar.xlsx")
def exportar(db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    tipos = _tipos(db)
    filas = []
    for e in db.query(Empleado).order_by(Empleado.nombre):
        d = empleado_dict(e, tipos)
        filas.append([e.id, e.nombre, e.cedula, e.cargo, e.area, e.fecha_ingreso.strftime("%d/%m/%Y") if e.fecha_ingreso else "",
                      e.estado_civil, e.estado, len(d["hijos"]), f"{d['pct']}%",
                      ", ".join(i["label"] for i in d["items"] if i["st"] == "falta")])
    data = excel.libro("Empleados", excel.COLUMNAS_EMPLEADOS + ["Hijos", "Completitud", "Documentos faltantes"], filas)
    return Response(data, media_type=XLSX, headers={"Content-Disposition": 'attachment; filename="empleados.xlsx"'})


@router.get("/{emp_id}")
def obtener(emp_id: str, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    return empleado_dict(_emp(db, emp_id), _tipos(db))


@router.patch("/{emp_id}")
def actualizar(emp_id: str, body: EmpleadoPatch, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    e = _emp(db, emp_id)
    cambios = body.model_dump(exclude_unset=True)
    nuevo = (cambios.pop("id", None) or "").strip()
    if nuevo and nuevo != e.id:
        if db.get(Empleado, nuevo):
            raise HTTPException(409, "Ya existe un empleado con ese número")
        viejo, e = e.id, renumerar(db, e, nuevo)
        registrar(db, u.usuario, "empleado", f"Cambió el N° de empleado: {viejo} → {nuevo}", nuevo)
    if "cedula" in cambios:
        ci = _cedula(cambios["cedula"])
        otro = ci and db.query(Empleado).filter(Empleado.cedula == ci, Empleado.id != e.id).first()
        if otro:
            raise HTTPException(409, f"Ya existe un empleado con esa cédula: {otro.nombre} ({otro.id})")
        cambios["cedula"] = ci
    for k, v in cambios.items():
        setattr(e, k, v)
    if cambios.get("cedula"):  # ya tiene cédula: se le asocian los bonos/acciones sin asignar que la traían
        from .bonos import asignar_relacionados
        db.flush()
        n = asignar_relacionados(db, e)
        from ..services.bonos import unir_contiguos
        db.flush()
        unir_contiguos(db, e.id)
        if n:
            registrar(db, u.usuario, "empleado", f"Se asociaron {n} bono(s)/acción(es) por su cédula", e.id)
    registrar(db, u.usuario, "empleado", f"Actualizó datos de {e.nombre}", e.id)
    db.commit()
    return empleado_dict(e, _tipos(db))


@router.get("/{emp_id}/documentos")
def documentos(emp_id: str, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    e = _emp(db, emp_id)
    return [documento_dict(d) for d in sorted(e.documentos, key=lambda d: d.id, reverse=True)]


@router.get("/{emp_id}/expediente.zip")
def expediente_zip(emp_id: str, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    """Todos los PDF validados del empleado en un ZIP, organizados por tipo."""
    import io
    import zipfile
    from pathlib import Path

    from ..config import STORAGE_DIR
    e = _emp(db, emp_id)
    buf = io.BytesIO()
    n = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for d in e.documentos:
            if d.archivo and d.estado in ("ok", "historico") and (STORAGE_DIR / d.archivo).exists():
                extra = f"_{d.familiar.nombre.split()[0]}" if d.familiar else ""
                z.write(STORAGE_DIR / d.archivo, f"{e.id}/{'Historial de contratos/' if d.estado == 'historico' else ''}{d.tipo.nombre if d.tipo else 'Otros'}{extra}_{d.id}.pdf")
                n += 1
        for c in e.complementos:
            if (STORAGE_DIR / c.archivo).exists():
                ext = Path(c.archivo).suffix
                z.write(STORAGE_DIR / c.archivo, f"{e.id}/Complemento/{c.id:04d}_{c.titulo[:60]}{ext}".replace(":", "-"))
                n += 1
        for a in db.query(Accion).filter(Accion.empleado_id == e.id).order_by(Accion.anio, Accion.id):
            if not a.lote or not a.lote.archivo or not (STORAGE_DIR / a.lote.archivo).exists():
                continue
            # Si el PDF es solo de este empleado va completo; si es de varios, únicamente su página
            propio = not db.query(Accion).filter(Accion.lote_id == a.lote_id, Accion.empleado_id.is_distinct_from(e.id)).count()
            datos = (STORAGE_DIR / a.lote.archivo).read_bytes() if propio else pdf.una_pagina(STORAGE_DIR / a.lote.archivo, a.pagina - 1)
            z.writestr(f"{e.id}/Acciones/{a.anio}_{a.id}.pdf", datos)
            n += 1
        if not n:
            z.writestr(f"{e.id}/LEEME.txt", "Este expediente aún no tiene documentos digitales validados.")
    registrar(db, u.usuario, "consulta", f"Descargó el expediente completo ({n} documentos)", e.id)
    db.commit()
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{e.id}_expediente.zip"'})


def paginas_txt(b) -> str:
    fin = b.pagina_fin or b.pagina
    return f"págs. {b.pagina}–{fin}" if fin > b.pagina else f"pág. {b.pagina}"


@router.get("/{emp_id}/bonos")
def bonos(emp_id: str, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    _emp(db, emp_id)
    q = db.query(Bono).filter(Bono.empleado_id == emp_id).order_by(Bono.anio, Bono.fecha, Bono.id)
    return [{"id": b.id, "anio": b.anio, "tipo": b.tipo, "fecha": b.fecha.isoformat() if b.fecha else None,
             "pag": paginas_txt(b) + (f" de {b.lote.nombre_archivo}" if b.lote else ""),
             "lote_id": b.lote_id, "pagina": b.pagina, "pagina_fin": b.pagina_fin, "tiene_archivo": bool(b.lote and b.lote.archivo)} for b in q]


@router.get("/{emp_id}/acciones")
def acciones(emp_id: str, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    _emp(db, emp_id)
    q = db.query(Accion).filter(Accion.empleado_id == emp_id).order_by(Accion.anio, Accion.fecha, Accion.id)
    return [{"id": b.id, "anio": b.anio, "tipo": b.tipo, "fecha": b.fecha.isoformat() if b.fecha else None,
             "pag": paginas_txt(b) + (f" de {b.lote.nombre_archivo}" if b.lote else ""),
             "lote_id": b.lote_id, "pagina": b.pagina, "pagina_fin": b.pagina_fin, "tiene_archivo": bool(b.lote and b.lote.archivo)} for b in q]


class Solicitud(BaseModel):
    documento: str = Field(min_length=3, max_length=160)


@router.post("/{emp_id}/solicitudes", status_code=201)
def registrar_solicitud(emp_id: str, body: Solicitud, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    """Deja constancia en el historial de que se le pidió un documento al empleado."""
    e = _emp(db, emp_id)
    registrar(db, u.usuario, "solicitud", f"Solicitó al empleado: {body.documento}", e.id)
    db.commit()
    return {"ok": True}


@router.post("/{emp_id}/familiares", status_code=201)
def agregar_familiar(emp_id: str, body: FamiliarIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    e = _emp(db, emp_id)
    if body.parentesco == "conyuge" and any(f.parentesco == "conyuge" for f in e.familiares):
        raise HTTPException(409, "El empleado ya tiene un cónyuge registrado")
    f = Familiar(empleado_id=e.id, **{**body.model_dump(), "cedula": formato_cedula(body.cedula)})
    db.add(f)
    registrar(db, u.usuario, "empleado", f"Agregó {body.parentesco}: {body.nombre}", e.id)
    db.commit()
    return {"id": f.id}


@router.patch("/{emp_id}/familiares/{fam_id}")
def editar_familiar(emp_id: str, fam_id: int, body: FamiliarIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    f = db.get(Familiar, fam_id)
    if not f or f.empleado_id != emp_id:
        raise HTTPException(404, "Familiar no encontrado")
    for k, v in {**body.model_dump(), "cedula": formato_cedula(body.cedula)}.items():
        setattr(f, k, v)
    registrar(db, u.usuario, "empleado", f"Editó datos de {f.nombre}", emp_id)
    db.commit()
    return {"id": f.id}


@router.delete("/{emp_id}/familiares/{fam_id}")
def borrar_familiar(emp_id: str, fam_id: int, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    f = db.get(Familiar, fam_id)
    if not f or f.empleado_id != emp_id:
        raise HTTPException(404, "Familiar no encontrado")
    registrar(db, u.usuario, "empleado", f"Eliminó familiar {f.nombre}", emp_id)
    db.delete(f)
    db.commit()
    return {"ok": True}
