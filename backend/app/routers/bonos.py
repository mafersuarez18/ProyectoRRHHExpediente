import re
from datetime import date
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import STORAGE_DIR
from ..db import get_db
from ..models import Accion, Ajuste, AnioAccion, AnioBono, Bono, Empleado, LoteAccion, LoteBono, Usuario
from ..security import puede_editar, registrar, solo_admin, usuario_actual
from ..services import pdf
from ..services import hojas
from ..services.bonos import procesar_lote, repartir_por_anio, unir_contiguos
from ..services.clasificador import formato_cedula
from .empleados import EmpleadoIn, crear_empleado

PRIMER_ANIO = 2018  # desde dónde se muestran los años si no se indica otro (se cambia en la pantalla)
ANIO_MINIMO = 1950


def _anios(texto: str) -> list[int]:
    """"2019" · "2019, 2021" · "2015-2018" · "2015 a 2018" → años ordenados y sin repetir (cada uno válido)."""
    anios: set[int] = set()
    plano = re.sub(r"(\d{4})\s*(?:-|–|\ba\b|\bal\b|\bhasta\b)\s*(\d{4})", r"\1-\2", (texto or "").strip(), flags=re.I)
    for parte in [x for x in re.split(r"[,;/\s]+|\by\b", plano) if x]:
        m = re.fullmatch(r"(\d{4})-(\d{4})", parte)
        if m:
            ini, fin = sorted((int(m.group(1)), int(m.group(2))))
            if fin - ini > 60:
                raise HTTPException(400, f"Rango de años demasiado amplio: {parte}")
            anios.update(range(ini, fin + 1))
        elif re.fullmatch(r"\d{4}", parte):
            anios.add(int(parte))
        else:
            raise HTTPException(400, f"Año no válido: «{parte}». Escriba los años así: 2019, 2021 o 2015-2018")
    if not anios:
        raise HTTPException(400, "Indique al menos un año")
    for a in anios:
        _anio_valido(a)
    return sorted(anios)


def _anio_valido(anio: int) -> None:
    if not ANIO_MINIMO <= anio <= date.today().year:
        raise HTTPException(400, f"El año debe estar entre {ANIO_MINIMO} y {date.today().year}")


class PrimerAnio(BaseModel):
    anio: int


class AnioPatch(BaseModel):
    origen: str
    nota: str = ""


def lote_dict(l: LoteBono) -> dict:
    return {"id": l.id, "anio": l.anio, "tipo_bono": l.tipo_bono, "nombre_archivo": l.nombre_archivo, "paginas": l.paginas,
            "procesadas": l.procesadas, "estado": l.estado, "error": l.error, "tiene_archivo": bool(l.archivo),
            "anio_leido": l.anio_leido, "creado": l.creado.isoformat() if l.creado else None}


class CambioAnio(BaseModel):
    anio: int


def _mover_archivo_lote(carpeta: str, lote, anio: int) -> None:
    """Pasa el PDF del lote a la carpeta del año nuevo."""
    if not lote.archivo:
        return
    origen = STORAGE_DIR / lote.archivo
    ruta = Path(carpeta) / str(anio) / Path(lote.archivo).name
    if origen.exists() and ruta != Path(lote.archivo):
        (STORAGE_DIR / ruta).parent.mkdir(parents=True, exist_ok=True)
        origen.replace(STORAGE_DIR / ruta)
    lote.archivo = ruta.as_posix()


def _poner_anio(r, anio: int) -> None:
    r.anio = anio
    if r.fecha and r.fecha.year != anio:  # una fecha de otro año ya no sirve
        r.fecha = None


class Asignacion(BaseModel):
    empleado_id: str


class Seleccion(BaseModel):
    ids: list[int] = []  # vacío = todos los nuevos


def propuesta(b) -> dict | None:
    """Datos leídos para registrar al empleado, con el nombre limpio (p. ej. sin una "Y" suelta al principio)."""
    from ..services import manuscrito
    p = (b.datos or {}).get("propuesta")
    if p and p.get("nombre"):
        p = {**p, "nombre": manuscrito.nombre(p["nombre"])}
    return p


def paginas_txt(b) -> str:
    return f"pág. {b.pagina}–{b.pagina_fin}" if getattr(b, "pagina_fin", None) else f"pág. {b.pagina}"


def asignar_relacionados(db: Session, e: Empleado) -> int:
    """Asigna a `e` los otros registros sin asignar (bonos y acciones) que tienen su cédula o su N° de empleado."""
    n = 0
    ci = formato_cedula(e.cedula)
    for R in (Bono, Accion):
        for r in db.query(R).filter(R.empleado_id.is_(None)):
            leida = formato_cedula(r.cedula_leida) if r.cedula_leida and r.cedula_leida != "Ilegible" else ""
            if (leida and leida == ci) or (r.codigo_leido and hojas.mismo_codigo(r.codigo_leido, e.id)):
                r.empleado_id = e.id
                n += 1
    return n


def crear_router(carpeta: str, clase: str, titulo: str, Anio, Lote, Registro) -> APIRouter:
    """Los bonos y el beneficio de acciones funcionan igual: PDF por año que se reparten entre los empleados."""
    router = APIRouter(prefix=f"/api/{carpeta}", tags=[carpeta])

    clave_primer = f"primer_anio_{carpeta}"

    def primer_anio(db: Session) -> int:
        """El año elegido en la pantalla, o uno anterior si ya hay documentos de antes."""
        a = db.get(Ajuste, clave_primer)
        elegido = int(a.valor) if a and a.valor.isdigit() else PRIMER_ANIO
        con_datos = [x for x in (db.query(func.min(Anio.anio)).scalar(), db.query(func.min(Lote.anio)).scalar(),
                                 db.query(func.min(Registro.anio)).scalar()) if x]
        return min([elegido, *con_datos])

    @router.put("/primer-anio")
    def cambiar_primer_anio(body: PrimerAnio, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        _anio_valido(body.anio)
        a = db.get(Ajuste, clave_primer) or Ajuste(clave=clave_primer)
        a.valor = str(body.anio)
        db.add(a)
        registrar(db, u.usuario, clase, f"{titulo}: se muestran los años desde {body.anio}")
        db.commit()
        return {"primer_anio": primer_anio(db)}

    @router.get("/anios")
    def anios(db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        hoy = date.today().year
        meta = {a.anio: a for a in db.query(Anio)}
        lotes = dict(db.query(Lote.anio, func.count(Lote.id)).group_by(Lote.anio).all())
        reg = dict(db.query(Registro.anio, func.count(Registro.id)).group_by(Registro.anio).all())
        asig = dict(db.query(Registro.anio, func.count(Registro.id)).filter(Registro.empleado_id.isnot(None)).group_by(Registro.anio).all())
        salida = []
        for y in range(primer_anio(db), hoy + 1):
            origen = meta[y].origen if y in meta else ("En curso" if y == hoy else "Digital" if lotes.get(y) else "Físico pendiente")
            salida.append({"anio": y, "origen": origen, "docs": lotes.get(y, 0), "registros": reg.get(y, 0), "asignados": asig.get(y, 0),
                           "nota": meta[y].nota if y in meta else ""})
        return salida

    @router.put("/anios/{anio}")
    def marcar_anio(anio: int, body: AnioPatch, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        _anio_valido(anio)
        a = db.get(Anio, anio) or Anio(anio=anio)
        a.origen, a.nota = body.origen, body.nota
        db.add(a)
        registrar(db, u.usuario, clase, f"{titulo} {anio}: marcado como «{body.origen}»")
        db.commit()
        return {"ok": True}

    @router.get("/anios/{anio}")
    def detalle_anio(anio: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        lotes = db.query(Lote).filter_by(anio=anio).order_by(Lote.creado).all()
        por_tipo = dict(db.query(Registro.tipo, func.count(Registro.id)).filter(Registro.anio == anio).group_by(Registro.tipo).all())
        return {"lotes": [lote_dict(l) for l in lotes], "por_tipo": por_tipo}

    @router.get("/sin-asignar")
    def sin_asignar(db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        q = db.query(Registro).filter(Registro.empleado_id.is_(None)).order_by(Registro.anio, Registro.id)
        return [{"id": b.id, "anio": b.anio, "nombre": (propuesta(b) or {}).get("nombre") or b.nombre_leido, "ci": b.cedula_leida, "tipo": b.tipo,
                 "pag": f"{b.lote.nombre_archivo} · {paginas_txt(b)}" if b.lote else paginas_txt(b),
                 "paginas": paginas_txt(b), "archivo": b.lote.nombre_archivo if b.lote else "",
                 "lote_id": b.lote_id, "pagina": b.pagina, "pagina_fin": b.pagina_fin, "tiene_archivo": bool(b.lote and b.lote.archivo),
                 "sugerido": b.sugerido_id, "coincide": b.coincidencia, "codigo": b.codigo_leido or "",
                 "propuesta": propuesta(b), "nuevo": bool((b.datos or {}).get("nuevo"))} for b in q]

    @router.post("/{bono_id}/registrar-empleado", status_code=201)
    def registrar_empleado(bono_id: int, body: EmpleadoIn, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        """El documento es de alguien que no está registrado: lo registra y le asigna este documento
        (y cualquier otro sin asignar con su misma cédula o N° de empleado)."""
        b = db.get(Registro, bono_id)
        if not b:
            raise HTTPException(404, "Registro no encontrado")
        e = crear_empleado(db, body, u.usuario)
        b.empleado_id = e.id
        otros = asignar_relacionados(db, e)
        registrar(db, u.usuario, clase, f"Registró a {e.nombre} desde {b.tipo} {b.anio} y le asignó {1 + otros} documento(s)", e.id)
        db.flush()
        unir_contiguos(db, e.id)  # sus hojas seguidas del mismo lote quedan como un solo documento
        db.commit()
        return {"empleado_id": e.id, "nombre": e.nombre, "asignados": 1 + otros}

    @router.post("/registrar-nuevos")
    def registrar_nuevos(body: Seleccion, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        """Registra de una vez a todas las personas nuevas cuya propuesta tiene nombre y cédula."""
        q = db.query(Registro).filter(Registro.empleado_id.is_(None))
        if body.ids:
            q = q.filter(Registro.id.in_(body.ids))
        creados, asignados, errores = [], 0, []
        for b in q.order_by(Registro.id).all():
            if b.empleado_id:  # ya lo asignó un registro anterior de este mismo recorrido
                continue
            prop = propuesta(b) or {}
            if not prop.get("nombre"):  # sin cédula sí se registra: el sistema avisa hasta que se complete
                errores.append(f"{paginas_txt(b)}: falta el nombre")
                continue
            try:
                with db.begin_nested():
                    e = crear_empleado(db, EmpleadoIn(id=(prop.get("codigo") or "")[:20], nombre=prop["nombre"], cedula=prop.get("cedula") or ""), u.usuario)
                    b.empleado_id = e.id
                    asignados += 1 + asignar_relacionados(db, e)
                creados.append(e.nombre)
            except HTTPException as exc:
                errores.append(f"{prop['nombre']}: {exc.detail}")
        if creados:
            registrar(db, u.usuario, clase, f"Registró {len(creados)} empleado(s) nuevos desde {titulo.lower()}")
        db.flush()
        unir_contiguos(db)
        db.commit()
        return {"creados": len(creados), "asignados": asignados, "errores": errores}

    @router.post("/{bono_id}/asignar")
    def asignar(bono_id: int, body: Asignacion, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        b = db.get(Registro, bono_id)
        e = db.get(Empleado, body.empleado_id)
        if not b or not e:
            raise HTTPException(404, "Registro o empleado no encontrado")
        b.empleado_id = e.id
        registrar(db, u.usuario, clase, f"Asignó {b.tipo} {b.anio} a {e.nombre}", e.id)
        db.flush()
        unir_contiguos(db, e.id)
        db.commit()
        return {"ok": True}

    @router.post("/individual", status_code=201)
    async def bono_individual(empleado_id: str = Form(...), anio: str = Form(""), tipo_bono: str = Form(...), fecha: str = Form(""),
                              archivo: UploadFile | None = File(None), db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        """Registra un bono (o acción) de UN empleado (ya se sabe a quién pertenece), en uno o varios años
        ("2019", "2019, 2021", "2015-2018"): un mismo soporte puede cubrir varios años. El PDF es opcional.
        En los bonos con PDF el año también es opcional: si no se escribe, se identifica leyendo el PDF."""
        e = db.get(Empleado, empleado_id)
        if not e:
            raise HTTPException(404, "Empleado no encontrado")
        tiene_pdf = archivo is not None and bool(archivo.filename)
        identificar = not (anio or "").strip()
        if identificar and (clase != "bono" or not tiene_pdf):
            raise HTTPException(400, "Escriba el año" if clase != "bono" else "Sin PDF hay que escribir el año: sin él no hay de dónde identificarlo")
        anios = [] if identificar else _anios(anio)
        f = None
        if fecha and clase != "bono":  # de los bonos solo se guarda el año
            if len(anios) > 1:
                raise HTTPException(400, "Con varios años no se indica una fecha: deje la fecha vacía")
            try:
                f = date.fromisoformat(fecha)
            except ValueError:
                raise HTTPException(400, "Fecha no válida")
            if f.year != anios[0]:
                raise HTTPException(400, "La fecha no corresponde al año indicado")
        lote = None
        if tiene_pdf:
            contenido = await archivo.read()
            if not contenido.startswith(b"%PDF"):
                raise HTTPException(400, f"«{archivo.filename}» no es un PDF")
            lote = Lote(anio=anios[0] if anios else date.today().year, tipo_bono=tipo_bono, nombre_archivo=Path(archivo.filename).name, estado="listo")
            db.add(lote)
            db.flush()
            ruta = Path(carpeta) / (str(anios[0]) if anios else "por_identificar") / f"{lote.id:05d}_{e.id}_{Path(archivo.filename).name}"
            (STORAGE_DIR / ruta).parent.mkdir(parents=True, exist_ok=True)
            (STORAGE_DIR / ruta).write_bytes(contenido)
            lote.archivo = ruta.as_posix()
            lote.paginas = lote.procesadas = pdf.contar_paginas(STORAGE_DIR / ruta)

        reparto = None
        if identificar:  # el sistema identifica los años leyendo el PDF
            desde = e.fecha_ingreso.year - 1 if e.fecha_ingreso else None
            reparto = repartir_por_anio(STORAGE_DIR / lote.archivo, None, desde)
            if not reparto:
                (STORAGE_DIR / lote.archivo).unlink(missing_ok=True)
                db.rollback()
                raise HTTPException(400, "No se pudo identificar el año en el PDF: escríbalo en «Año(s)»")
            anios = sorted(reparto)
            if len(anios) == 1:  # un solo año: el PDF completo va a ese año
                reparto = None
                lote.anio = anios[0]
                ruta = Path(carpeta) / str(anios[0]) / Path(lote.archivo).name
                (STORAGE_DIR / ruta).parent.mkdir(parents=True, exist_ok=True)
                (STORAGE_DIR / lote.archivo).replace(STORAGE_DIR / ruta)
                lote.archivo = ruta.as_posix()
        # Recibos de varios años en un mismo PDF: cada año se queda solo con sus hojas
        elif lote and len(anios) > 1 and lote.paginas > 1:
            reparto = repartir_por_anio(STORAGE_DIR / lote.archivo, anios)

        def nuevo(a: int, lt, n: int):
            return Registro(lote_id=lt.id if lt else None, anio=a, tipo=tipo_bono, fecha=f, pagina=1,
                            pagina_fin=n if lt and n > 1 else None, empleado_id=e.id,
                            nombre_leido=e.nombre, cedula_leida=e.cedula, coincidencia=100)

        if reparto:
            original, regs = STORAGE_DIR / lote.archivo, []
            for a in anios:
                hojas_ = reparto[a]
                if not hojas_:
                    regs.append(nuevo(a, None, 0))
                    continue
                lt = Lote(anio=a, tipo_bono=tipo_bono, nombre_archivo=lote.nombre_archivo, estado="listo",
                          paginas=len(hojas_), procesadas=len(hojas_))
                db.add(lt)
                db.flush()
                ruta_a = Path(carpeta) / str(a) / f"{lt.id:05d}_{e.id}_{a}.pdf"
                pdf.extraer_paginas([(original, i) for i in hojas_], STORAGE_DIR / ruta_a)
                lt.archivo = ruta_a.as_posix()
                regs.append(nuevo(a, lt, len(hojas_)))
            db.delete(lote)  # el PDF completo ya quedó repartido por año
        else:
            regs = [nuevo(a, lote, lote.paginas if lote else 0) for a in anios]
        db.add_all(regs)
        lista = ", ".join(map(str, anios))
        detalle = "; ".join(f"{a}: " + (f"págs. {', '.join(str(i + 1) for i in reparto[a])}" if reparto[a] else "sin hojas en el PDF")
                            for a in anios) if reparto else ""
        registrar(db, u.usuario, clase, f"Registró {tipo_bono} {lista}{' con soporte PDF' if lote else ' (sin PDF)'}{' (años identificados en el PDF)' if identificar else ''}{f' repartido por año ({detalle})' if detalle else ''}", e.id)
        db.commit()
        if reparto:
            original.unlink(missing_ok=True)
        return {"id": regs[0].id, "ids": [r.id for r in regs], "anios": anios, "identificados": identificar,
                "reparto": {str(a): [i + 1 for i in reparto[a]] for a in anios} if reparto else None,
                "sin_repartir": bool(lote and not identificar and len(anios) > 1 and lote.paginas > 1 and not reparto)}

    @router.delete("/{bono_id}")
    def borrar_bono(bono_id: int, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        """Quita un registro de bono (p. ej. cargado por error). El PDF del lote se conserva."""
        b = db.get(Registro, bono_id)
        if not b:
            raise HTTPException(404, "Registro no encontrado")
        registrar(db, u.usuario, clase, f"Eliminó el registro {b.tipo} {b.anio}", b.empleado_id)
        db.delete(b)
        db.commit()
        return {"ok": True}

    @router.put("/{bono_id}/anio")
    def cambiar_anio_registro(bono_id: int, body: CambioAnio, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        """Corrige el año de un registro. Si su PDF es solo suyo (subido individual), el PDF pasa también a ese año."""
        _anio_valido(body.anio)
        b = db.get(Registro, bono_id)
        if not b:
            raise HTTPException(404, "Registro no encontrado")
        viejo = b.anio
        if viejo == body.anio:
            return {"ok": True}
        _poner_anio(b, body.anio)
        if b.lote and db.query(Registro).filter(Registro.lote_id == b.lote_id).count() == 1:
            b.lote.anio, b.lote.anio_leido = body.anio, None
            _mover_archivo_lote(carpeta, b.lote, body.anio)
        registrar(db, u.usuario, clase, f"Cambió el año de {b.tipo}: {viejo} → {body.anio}", b.empleado_id)
        db.commit()
        return {"ok": True}

    @router.put("/lotes/{lote_id}/anio")
    def cambiar_anio_lote(lote_id: int, body: CambioAnio, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        """Corrige el año de un PDF completo (p. ej. subido en el año equivocado): todos sus registros pasan al año nuevo.
        Con el mismo año, solo se descarta el aviso de que las hojas parecían de otro año."""
        _anio_valido(body.anio)
        l = db.get(Lote, lote_id)
        if not l:
            raise HTTPException(404, "PDF no encontrado")
        if l.estado == "procesando":
            raise HTTPException(409, "El PDF todavía se está leyendo: espere a que termine")
        viejo, l.anio_leido = l.anio, None
        if viejo != body.anio:
            regs = db.query(Registro).filter(Registro.lote_id == l.id).all()
            for r in regs:
                _poner_anio(r, body.anio)
            l.anio = body.anio
            _mover_archivo_lote(carpeta, l, body.anio)
            if not db.get(Anio, body.anio):
                db.add(Anio(anio=body.anio, origen=(db.get(Anio, viejo).origen if db.get(Anio, viejo) else "Digital")))
            registrar(db, u.usuario, clase, f"Cambió el año de {l.nombre_archivo}: {viejo} → {body.anio} ({len(regs)} registros)")
        db.commit()
        return lote_dict(l)

    @router.delete("/lotes/{lote_id}")
    def borrar_lote(lote_id: int, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
        """Elimina un PDF completo y todos sus registros (p. ej. subido por error). El PDF va a la carpeta de descartados."""
        l = db.get(Lote, lote_id)
        if not l:
            raise HTTPException(404, "PDF no encontrado")
        if l.estado == "procesando":
            raise HTTPException(409, "El PDF todavía se está leyendo: espere a que termine")
        n = db.query(Registro).filter(Registro.lote_id == l.id).delete(synchronize_session=False)
        origen = STORAGE_DIR / l.archivo if l.archivo else None
        nombre, anio = l.nombre_archivo, l.anio
        db.delete(l)
        registrar(db, u.usuario, clase, f"Eliminó el PDF {nombre} de {anio} y sus {n} registros")
        db.commit()
        if origen and origen.exists():
            destino = STORAGE_DIR / "descartados" / f"{carpeta}_lote{lote_id}_{origen.name}"
            destino.parent.mkdir(parents=True, exist_ok=True)
            origen.replace(destino)
        return {"ok": True, "registros": n}

    @router.post("/lotes", status_code=201)
    async def subir_lote(background: BackgroundTasks, anio: int = Form(...), tipo_bono: str = Form(...), origen: str = Form("Digital"),
                         archivos: list[UploadFile] = File(...), db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        _anio_valido(anio)
        creados = []
        for a in archivos:
            contenido = await a.read()
            if not contenido.startswith(b"%PDF"):
                raise HTTPException(400, f"«{a.filename}» no es un PDF")
            lote = Lote(anio=anio, tipo_bono=tipo_bono, nombre_archivo=Path(a.filename).name)
            db.add(lote)
            db.flush()
            ruta = Path(carpeta) / str(anio) / f"{lote.id:05d}_{Path(a.filename).name}"
            (STORAGE_DIR / ruta).parent.mkdir(parents=True, exist_ok=True)
            (STORAGE_DIR / ruta).write_bytes(contenido)
            lote.archivo, lote.paginas = ruta.as_posix(), pdf.contar_paginas(STORAGE_DIR / ruta)
            creados.append(lote)
        meta = db.get(Anio, anio) or Anio(anio=anio)
        meta.origen = origen
        db.add(meta)
        registrar(db, u.usuario, clase, f"Subió {len(creados)} PDF de {tipo_bono} {anio}")
        db.commit()
        for l in creados:
            background.add_task(procesar_lote, l.id, clase)
        return [lote_dict(l) for l in creados]

    @router.post("/lotes/{lote_id}/reprocesar")
    def reprocesar(lote_id: int, background: BackgroundTasks, db: Session = Depends(get_db), u: Usuario = Depends(puede_editar)):
        """Vuelve a leer el lote (p. ej. después de instalar el OCR). Lo ya asignado no se toca."""
        l = db.get(Lote, lote_id)
        if not l or not l.archivo:
            raise HTTPException(404, "Lote no encontrado")
        if l.estado == "procesando":
            raise HTTPException(409, "El lote ya se está leyendo")
        borrados = db.query(Registro).filter(Registro.lote_id == l.id, Registro.empleado_id.is_(None)).delete(synchronize_session=False)
        l.estado, l.procesadas, l.error = "procesando", 0, ""
        registrar(db, u.usuario, clase, f"Volvió a leer {l.nombre_archivo} ({borrados} registros sin asignar)")
        db.commit()
        background.add_task(procesar_lote, l.id, clase)
        return lote_dict(l)

    @router.get("/lotes/{lote_id}")
    def obtener_lote(lote_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        l = db.get(Lote, lote_id)
        if not l:
            raise HTTPException(404, "Lote no encontrado")
        return lote_dict(l)

    @router.get("/lotes/{lote_id}/pdf")
    def pdf_lote(lote_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        l = db.get(Lote, lote_id)
        if not l or not l.archivo:
            raise HTTPException(404, "Este lote no tiene archivo digital")
        return FileResponse(STORAGE_DIR / l.archivo, media_type="application/pdf")

    @router.get("/{registro_id}/pdf")
    def pdf_registro(registro_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        """Solo las páginas de ese empleado, no el PDF completo del lote con todos los demás."""
        b = db.get(Registro, registro_id)
        if not b or not b.lote or not b.lote.archivo:
            raise HTTPException(404, "Este registro no tiene archivo digital")
        ini, fin = b.pagina, max(b.pagina, b.pagina_fin or b.pagina)
        destino = STORAGE_DIR / "cache" / f"{carpeta}_reg{b.id}_{b.lote_id}_{ini}-{fin}.pdf"
        if not destino.exists():
            origen = STORAGE_DIR / b.lote.archivo
            total = pdf.contar_paginas(origen)
            if not 1 <= ini <= total:
                raise HTTPException(404, "La página ya no existe en el PDF")
            pdf.extraer_paginas([(origen, n - 1) for n in range(ini, min(fin, total) + 1)], destino)
        nombre = f"{carpeta}_{b.anio}_{b.empleado_id or 'sin_asignar'}.pdf"
        return FileResponse(destino, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{nombre}"'})

    @router.get("/lotes/{lote_id}/pagina/{n}.png")
    def png_lote(lote_id: int, n: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
        l = db.get(Lote, lote_id)
        if not l or not l.archivo:
            raise HTTPException(404, "Este lote no tiene archivo digital")
        return Response(pdf.render_png(STORAGE_DIR / l.archivo, n - 1), media_type="image/png")

    return router


router = crear_router("bonos", "bono", "Bonos", AnioBono, LoteBono, Bono)
router_acciones = crear_router("acciones", "accion", "Acciones", AnioAccion, LoteAccion, Accion)
