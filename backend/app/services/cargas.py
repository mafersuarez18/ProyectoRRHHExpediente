"""Procesamiento de una carga de expediente (1–2 PDF de un empleado) y su confirmación."""
import logging
import re
from datetime import datetime
from pathlib import Path

from ..config import STORAGE_DIR, UMBRAL_CONFIANZA
from ..db import SessionLocal
from ..models import Carga, Complemento, Documento, Empleado, Familiar, TipoDocumento
from . import pdf
from .clasificador import _por_etiqueta, cedulas, clasificar, extraer_datos, similitud
from .completitud import tipo_dict

log = logging.getLogger("rrhh.cargas")
COMPLEMENTO = "__complemento"  # valor especial de "tipo" en la revisión


def origen_paginas(paginas_carga: list[dict], numeros: list[int]) -> str:
    """'PDF 1 · pág. 1–3' a partir de los números globales de página."""
    por_archivo: dict[int, list[int]] = {}
    for n in numeros:
        p = paginas_carga[n - 1]
        por_archivo.setdefault(p["archivo"], []).append(p["indice"] + 1)
    partes = []
    for a, ps in por_archivo.items():
        rango = f"{ps[0]}" if len(ps) == 1 else f"{ps[0]}–{ps[-1]}"
        partes.append(f"PDF {a + 1} · pág. {rango}")
    return " + ".join(partes)


def revisar_cedulas_ajenas(grupos: list[dict], paginas: list[dict], cedula_emp: str, familiares: list[dict],
                           tipo_hijo: dict | None) -> None:
    """Una "cédula" cuyo número no es el del empleado casi siempre es de un familiar.

    - Si coincide con la del cónyuge: se deja como cédula pero se marca para revisión.
    - Si no: se propone como "Partida / CI de hijo" (con el hijo ya registrado si la cédula coincide),
      con confianza baja para que una persona confirme a qué hijo corresponde.
    familiares: [{id, parentesco, nombre, cedula}]
    """
    texto_de = {p["n"]: p["texto"] for p in paginas}
    for g in grupos:
        if g["tipo"] != "cedula":
            continue
        texto = "\n".join(texto_de.get(n, "") for n in g["pages"])
        encontradas = cedulas(texto)
        if not encontradas or cedula_emp in encontradas:
            continue
        ci = encontradas[0]
        fam = next((f for f in familiares if f["cedula"] and f["cedula"] == ci), None)
        if fam and fam["parentesco"] == "conyuge":
            g["conf"] = min(g["conf"], 60)
            g["nota"] = (f"La cédula {ci} es del cónyuge ({fam['nombre']}), no del empleado. "
                         "Puede enviarla a la carpeta de complemento o descartarla.")
            continue
        if not tipo_hijo:
            g["conf"] = min(g["conf"], 60)
            g["nota"] = f"La cédula {ci} no es la del empleado ({cedula_emp}). Verifique de quién es."
            continue
        campos = extraer_datos(texto, tipo_hijo["campos"], cedula_emp)
        for c in campos:  # en una cédula el nombre suele venir como "Nombres:" / "Nombre:"
            if "nombre" in c[0].lower() and not c[1]:
                c[1] = (_por_etiqueta(texto, "Nombres") or _por_etiqueta(texto, "Nombre"))[:160]
        g.update(tipo=tipo_hijo["key"], label=tipo_hijo["nombre"], hijo=True, conf=60,
                 fields=campos + [["Cédula del hijo", ci]],
                 familiar_id=fam["id"] if fam else None,
                 nota=f"Cédula {ci}: no es la del empleado ({cedula_emp}). Parece de un hijo(a); confirme a cuál corresponde.")


def procesar_carga(carga_id: int) -> None:
    db = SessionLocal()
    try:
        carga = db.get(Carga, carga_id)
        emp = db.get(Empleado, carga.empleado_id)
        tipos = [tipo_dict(t) for t in db.query(TipoDocumento).filter_by(activo=True).order_by(TipoDocumento.orden)]
        for t in tipos:
            t["palabras_clave"], t["campos"] = t["keywords"], t["extraer"]

        paginas, offset = [], 0
        for a, arch in enumerate(carga.archivos):
            def avance(n, base=offset):
                carga.procesadas = base + n
                db.commit()
            for p in pdf.texto_paginas(STORAGE_DIR / arch["ruta"], avance):
                paginas.append({"n": len(paginas) + 1, "archivo": a, "indice": p["indice"],
                                "chars": len(p["texto"].strip()), "ocr": p["ocr"], "texto": p["texto"][:6000]})
            offset += arch["paginas"]

        grupos = clasificar(paginas, tipos, emp.cedula)
        familiares = [{"id": f.id, "parentesco": f.parentesco, "nombre": f.nombre, "cedula": f.cedula} for f in emp.familiares]
        revisar_cedulas_ajenas(grupos, paginas, emp.cedula, familiares, next((t for t in tipos if t["regla"] == "por_hijo"), None))
        hijos = [f for f in emp.familiares if f.parentesco == "hijo"]
        for g in grupos:
            g["origen"] = origen_paginas(paginas, g["pages"])
            g.setdefault("familiar_id", None)
            if g["hijo"] and not g["familiar_id"]:
                nombre = next((v for c, v in g["fields"] if "nombre" in c.lower()), "")
                if nombre and hijos:
                    mejor = max(hijos, key=lambda h: similitud(h.nombre, nombre))
                    if similitud(mejor.nombre, nombre) >= 0.75:
                        g["familiar_id"] = mejor.id
            for p in g["pages"]:
                paginas[p - 1]["tipo"], paginas[p - 1]["conf"] = g["tipo"], g["conf"]

        carga.paginas, carga.grupos = paginas, grupos
        carga.procesadas, carga.estado = len(paginas), "por_revisar"
        db.commit()
    except Exception as exc:  # noqa: BLE001
        log.exception("Error procesando carga %s", carga_id)
        db.rollback()
        carga = db.get(Carga, carga_id)
        carga.estado, carga.error = "error", str(exc)
        db.commit()
    finally:
        db.close()


def _fecha_iso(texto: str):
    m = re.match(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*$", texto or "")
    if not m:
        return None
    try:
        return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date()
    except ValueError:
        return None


def confirmar(db, carga: Carga, grupos: list[dict], usuario: str) -> dict:
    """Crea un Documento (PDF separado) por grupo. Los no confirmados quedan en la bandeja."""
    emp = db.get(Empleado, carga.empleado_id)
    tipos = {t.key: t for t in db.query(TipoDocumento)}
    rutas = [STORAGE_DIR / a["ruta"] for a in carga.archivos]
    carpeta = Path("expedientes") / emp.id
    creados = pendientes = descartados = complementos = 0

    for g in grupos:
        if g.get("descartar"):
            descartados += 1
            continue
        if g.get("tipo") == COMPLEMENTO:  # va a la carpeta de complemento, sin clasificar
            datos = {k: v for k, v in (g.get("fields") or [])}
            titulo = (datos.get("Título") or "").strip() or "Documento varios"
            c = Complemento(empleado_id=emp.id, titulo=titulo[:160], descripcion=datos.get("Descripción", ""),
                            nombre_original=f"carga_{carga.id}.pdf", archivo="", paginas=len(g["pages"]),
                            origen=origen_paginas(carga.paginas, g["pages"]), subido_por=usuario)
            db.add(c)
            db.flush()
            ruta = Path("complementos") / emp.id / f"{c.id:06d}.pdf"
            pdf.extraer_paginas([(rutas[carga.paginas[n - 1]["archivo"]], carga.paginas[n - 1]["indice"]) for n in g["pages"]], STORAGE_DIR / ruta)
            c.archivo, c.bytes = ruta.as_posix(), (STORAGE_DIR / ruta).stat().st_size
            complementos += 1
            continue
        tipo = tipos.get(g.get("tipo") or "")
        datos = {k: v for k, v in (g.get("fields") or [])}
        confirmado = bool(g.get("confirmado")) and tipo is not None

        familiar_id = g.get("familiar_id")
        if tipo and tipo.regla == "por_hijo" and confirmado:
            nombre = next((v for k, v in datos.items() if "nombre" in k.lower()), "").strip()
            nac = _fecha_iso(next((v for k, v in datos.items() if "nacimiento" in k.lower()), ""))
            ci_hijo = next((v for k, v in datos.items() if "cédula" in k.lower() or "cedula" in k.lower()), "").strip()
            fam = db.get(Familiar, familiar_id) if familiar_id else None
            if fam is None and nombre:
                fam = Familiar(empleado_id=emp.id, parentesco="hijo", nombre=nombre)
                db.add(fam)
                db.flush()
            if fam is not None:
                if nac:
                    fam.fecha_nacimiento = nac
                if nombre:
                    fam.nombre = nombre
                if ci_hijo:
                    fam.cedula = ci_hijo
                familiar_id = fam.id
        if tipo and tipo.regla == "casado" and confirmado:
            nombre = next((v for k, v in datos.items() if "nombre" in k.lower()), "").strip()
            ci = next((v for k, v in datos.items() if "cédula" in k.lower() or "cedula" in k.lower()), "").strip()
            cony = next((f for f in emp.familiares if f.parentesco == "conyuge"), None)
            if nombre:
                if cony is None:
                    cony = Familiar(empleado_id=emp.id, parentesco="conyuge", nombre=nombre)
                    db.add(cony)
                cony.nombre = nombre
                if ci:
                    cony.cedula = ci

        paginas = [(rutas[carga.paginas[n - 1]["archivo"]], carga.paginas[n - 1]["indice"]) for n in g["pages"]]
        doc = Documento(empleado_id=emp.id, tipo_key=tipo.key if tipo else None, familiar_id=familiar_id,
                        carga_id=carga.id, confianza=int(g.get("conf") or 0), datos=datos, paginas=len(paginas),
                        origen=origen_paginas(carga.paginas, g["pages"]))
        if confirmado:
            doc.estado, doc.validado_por, doc.validado_en = "ok", usuario, datetime.now()
            creados += 1
            # Las versiones anteriores "por revisar" del mismo documento quedan reemplazadas
            for viejo in db.query(Documento).filter(Documento.empleado_id == emp.id, Documento.tipo_key == tipo.key,
                                                    Documento.estado == "rev", Documento.familiar_id.is_(familiar_id) if familiar_id is None
                                                    else Documento.familiar_id == familiar_id):
                viejo.estado, viejo.motivo = "reemplazado", None
        else:
            doc.estado = "rev"
            doc.motivo = "desconocido" if tipo is None else ("fecha" if tipo.regla == "por_hijo" else "media")
            doc.detalle = g.get("nota") or "Pendiente de validación."
            pendientes += 1
        db.add(doc)
        db.flush()
        nombre_archivo = f"{doc.id:06d}_{tipo.key if tipo else 'sin_tipo'}.pdf"
        pdf.extraer_paginas(paginas, STORAGE_DIR / carpeta / nombre_archivo)
        doc.archivo = (carpeta / nombre_archivo).as_posix()

    carga.estado = "confirmada"
    db.commit()
    return {"creados": creados, "pendientes": pendientes, "descartados": descartados, "complementos": complementos}


def es_alta(conf: int) -> bool:
    return conf >= UMBRAL_CONFIANZA
