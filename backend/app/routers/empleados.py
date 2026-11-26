from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Bono, Empleado, Familiar, TipoDocumento, Usuario
from ..security import puede_editar, registrar, usuario_actual
from ..services import excel
from ..services.completitud import documento_dict, empleado_dict

router = APIRouter(prefix="/api/empleados", tags=["empleados"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class EmpleadoIn(BaseModel):
    id: str = Field(min_length=1, max_length=20)
    nombre: str = Field(min_length=3)
    cedula: str = Field(min_length=5)
    cargo: str = ""
    area: str = ""
    fecha_ingreso: date | None = None
    estado_civil: str = "Soltero(a)"
    estado: str = "Activo"


class EmpleadoPatch(BaseModel):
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


@router.post("", status_code=201)
def crear(body: EmpleadoIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    if db.get(Empleado, body.id.strip()):
        raise HTTPException(409, "Ya existe un empleado con ese número")
    if db.query(Empleado).filter_by(cedula=body.cedula.strip().upper()).first():
        raise HTTPException(409, "Ya existe un empleado con esa cédula")
    e = Empleado(**{**body.model_dump(), "id": body.id.strip(), "cedula": body.cedula.strip().upper()})
    db.add(e)
    registrar(db, u.usuario, "empleado", f"Registró a {e.nombre}", e.id)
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
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(e, k, v.strip().upper() if k == "cedula" and v else v)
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
            if d.archivo and d.estado == "ok" and (STORAGE_DIR / d.archivo).exists():
                extra = f"_{d.familiar.nombre.split()[0]}" if d.familiar else ""
                z.write(STORAGE_DIR / d.archivo, f"{e.id}/{d.tipo.nombre if d.tipo else 'Otros'}{extra}_{d.id}.pdf")
                n += 1
        for c in e.complementos:
            if (STORAGE_DIR / c.archivo).exists():
                ext = Path(c.archivo).suffix
                z.write(STORAGE_DIR / c.archivo, f"{e.id}/Complemento/{c.id:04d}_{c.titulo[:60]}{ext}".replace(":", "-"))
                n += 1
        if not n:
            z.writestr(f"{e.id}/LEEME.txt", "Este expediente aún no tiene documentos digitales validados.")
    registrar(db, u.usuario, "consulta", f"Descargó el expediente completo ({n} documentos)", e.id)
    db.commit()
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{e.id}_expediente.zip"'})


@router.get("/{emp_id}/bonos")
def bonos(emp_id: str, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    _emp(db, emp_id)
    q = db.query(Bono).filter(Bono.empleado_id == emp_id).order_by(Bono.anio, Bono.fecha, Bono.id)
    return [{"id": b.id, "anio": b.anio, "tipo": b.tipo, "fecha": b.fecha.isoformat() if b.fecha else None,
             "pag": f"{b.lote.nombre_archivo} · pág. {b.pagina}" if b.lote else f"pág. {b.pagina}",
             "lote_id": b.lote_id, "pagina": b.pagina, "tiene_archivo": bool(b.lote and b.lote.archivo)} for b in q]


@router.post("/{emp_id}/familiares", status_code=201)
def agregar_familiar(emp_id: str, body: FamiliarIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    e = _emp(db, emp_id)
    if body.parentesco == "conyuge" and any(f.parentesco == "conyuge" for f in e.familiares):
        raise HTTPException(409, "El empleado ya tiene un cónyuge registrado")
    f = Familiar(empleado_id=e.id, **body.model_dump())
    db.add(f)
    registrar(db, u.usuario, "empleado", f"Agregó {body.parentesco}: {body.nombre}", e.id)
    db.commit()
    return {"id": f.id}


@router.patch("/{emp_id}/familiares/{fam_id}")
def editar_familiar(emp_id: str, fam_id: int, body: FamiliarIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
    f = db.get(Familiar, fam_id)
    if not f or f.empleado_id != emp_id:
        raise HTTPException(404, "Familiar no encontrado")
    for k, v in body.model_dump().items():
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
