"""Procesamiento de una carga de expediente (1–2 PDF de un empleado) y su confirmación."""
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from ..config import STORAGE_DIR, UMBRAL_CONFIANZA
from ..db import SessionLocal
from ..models import Carga, Complemento, Documento, Empleado, Familiar, TipoDocumento
from . import pdf, repetidos
from .clasificador import _por_etiqueta, cedulas, clasificar, en_titulo, extraer_datos, formato_cedula, normalizar, parece_cedula, puntuar, similitud
from .acciones import fecha_documento, registrar_anual, tipo_anual
from .autollenado import completar, es_planilla_seguro
from .identidad import nombre_en_cedula
from .completitud import ANUALES, BONOS, CEDULA_CONYUGE, tipo_dict

log = logging.getLogger("rrhh.cargas")
DIF_CEDULA_PAREJA = 8_000_000  # diferencia de número de cédula típica entre personas de edad parecida
SIN_NOMBRE = "Cónyuge (nombre por completar)"
COMPLEMENTO = "__complemento"  # valor especial de "tipo" en la revisión


def origen_paginas(paginas_carga: list[dict], numeros: list[int]) -> str:
    """'PDF 1 · pág. 1–3' a partir de los números globales de página."""
    por_archivo: dict[int, list[int]] = {}
    for n in numeros:
        p = paginas_carga[n - 1]
        por_archivo.setdefault(p["archivo"], []).append(p["indice"] + 1)
    partes = []
    for a, ps in por_archivo.items():
        seguidas = ps == list(range(ps[0], ps[0] + len(ps)))
        rango = f"{ps[0]}" if len(ps) == 1 else f"{ps[0]}–{ps[-1]}" if seguidas else ", ".join(map(str, ps))
        partes.append(f"PDF {a + 1} · pág. {rango}")
    return " + ".join(partes)


def _numero(ci: str) -> int:
    return int(re.sub(r"\D", "", ci) or 0)


def revisar_cedulas_ajenas(grupos: list[dict], paginas: list[dict], cedula_emp: str, familiares: list[dict],
                           tipo_hijo: dict | None, tipo_cony: dict | None = None) -> None:
    """Una "cédula" cuyo número no es el del empleado casi siempre es de un familiar.

    - Del cónyuge, si coincide con el cónyuge registrado, si aparece en el acta de la misma carga o, cuando no hay
      cónyuge registrado, si el número es cercano al del empleado (en Venezuela el número va con la edad).
    - Si no: se propone como "Partida / CI de hijo" (con el hijo ya registrado si la cédula coincide).
    Siempre con confianza baja, para que una persona confirme de quién es.
    familiares: [{id, parentesco, nombre, cedula}]
    """
    texto_de = {p["n"]: p["texto"] for p in paginas}
    cony = next((f for f in familiares if f["parentesco"] == "conyuge"), None)
    en_actas = {ci for g in grupos if g["tipo"] == "matrimonio" for n in g["pages"] for ci in cedulas(texto_de.get(n, ""))}
    for g in grupos:
        if g["tipo"] != "cedula" or not cedula_emp:
            continue
        texto = "\n".join(texto_de.get(n, "") for n in g["pages"])
        encontradas = cedulas(texto)
        if not encontradas or cedula_emp in encontradas:
            continue
        ci = encontradas[0]
        nombre = nombre_en_cedula(texto) or " ".join(x for x in ((_por_etiqueta(texto, "Nombres") or _por_etiqueta(texto, "Nombre")), _por_etiqueta(texto, "Apellidos")) if x)[:160]
        fam = next((f for f in familiares if f["cedula"] and f["cedula"] == ci), None)
        cercana = ci[0] == cedula_emp[:1] == "V" and abs(_numero(ci) - _numero(cedula_emp)) <= DIF_CEDULA_PAREJA
        sin_otro_cony = cony is None or not cony["cedula"]
        if (fam and fam["parentesco"] == "conyuge") or (fam is None and (ci in en_actas or (cercana and sin_otro_cony))):
            g["conf"] = min(g["conf"], 60)
            de = f"del cónyuge ({fam['nombre']})" if fam else "del cónyuge o concubino(a), según parece"
            g["nota"] = f"La cédula {ci} es {de}, no del empleado. Confirme de quién es."
            if tipo_cony:
                g.update(tipo=tipo_cony["key"], label=tipo_cony["nombre"], hijo=False, familiar_id=None,
                         fields=[["Nombre del cónyuge", nombre or (fam["nombre"] if fam else "")], ["Cédula del cónyuge", ci]])
            continue
        if not tipo_hijo:
            g["conf"] = min(g["conf"], 60)
            g["nota"] = f"La cédula {ci} no es la del empleado ({cedula_emp}). Verifique de quién es."
            continue
        campos = extraer_datos(texto, tipo_hijo["campos"], cedula_emp)
        for c in campos:  # en una cédula el nombre suele venir como "Nombres:" / "Nombre:"
            if "nombre" in c[0].lower() and not c[1]:
                c[1] = nombre
        g.update(tipo=tipo_hijo["key"], label=tipo_hijo["nombre"], hijo=True, conf=60,
                 fields=campos + [["Cédula del hijo", ci]],
                 familiar_id=fam["id"] if fam else None,
                 nota=f"Cédula {ci}: no es la del empleado ({cedula_emp}). Parece de un hijo(a); confirme a cuál corresponde.")


def cedula_propia(grupos: list[dict], paginas: list[dict], emp, familiares) -> str:
    """Empleado registrado sin cédula: el carnet que es suyo (lo marca con g["propia"]) y su número, o "".
    Es suyo el que trae su mismo nombre; si en ninguno se leyó el nombre, el único que no es claramente de otra
    persona (nombre leído distinto) ni de un familiar ya registrado."""
    from .autollenado import mismo_nombre
    de_familia = {f.cedula for f in familiares if f.cedula}
    candidatos = []
    for g in grupos:
        if g["tipo"] != "cedula":
            continue
        texto = "\n".join(paginas[n - 1].get("texto", "") for n in g["pages"])
        carnet = next((paginas[n - 1]["carnet"] for n in g["pages"] if paginas[n - 1].get("carnet")), {})
        ci = next((c for c in cedulas(texto) if c not in de_familia), "")
        if not ci:
            continue
        nombre = f"{carnet.get('nombres', '')} {carnet.get('apellidos', '')}".strip() or nombre_en_cedula(texto)
        candidatos.append((g, ci, mismo_nombre(nombre, emp.nombre) if nombre else None))
    elegido = next((c for c in candidatos if c[2] is not None and c[2] >= 0.6), None)
    if elegido is None:
        sin_nombre = [c for c in candidatos if c[2] is None]
        if len(sin_nombre) == 1:
            elegido = sin_nombre[0]
    if elegido is None:
        return ""
    elegido[0]["propia"] = True
    return elegido[1]


def armar_grupos(db, carga: Carga, paginas: list[dict]) -> None:
    """Clasifica las páginas ya leídas. Si la carga todavía no tiene empleado, no puede vincular familiares."""
    emp = db.get(Empleado, carga.empleado_id) if carga.empleado_id else None
    tipos = [tipo_dict(t) for t in db.query(TipoDocumento).filter_by(activo=True).order_by(TipoDocumento.orden)]
    for t in tipos:
        t["palabras_clave"], t["campos"] = t["keywords"], t["extraer"]
    cedula = emp.cedula if emp else ""
    fams = list(emp.familiares) if emp else []
    grupos = clasificar(paginas, tipos, cedula)
    if emp and not cedula:  # registrado sin cédula: se deduce cuál de los carnets es el suyo
        cedula = cedula_propia(grupos, paginas, emp, fams)
    revisar_cedulas_ajenas(grupos, paginas, cedula, [{"id": f.id, "parentesco": f.parentesco, "nombre": f.nombre, "cedula": f.cedula} for f in fams],
                           next((t for t in tipos if t["regla"] == "por_hijo"), None), next((t for t in tipos if t["key"] == CEDULA_CONYUGE), None))
    completar(grupos, paginas, emp)
    hijos = [f for f in fams if f.parentesco == "hijo"]
    paginas = [dict(p) for p in paginas]  # copia: así SQLAlchemy detecta el cambio del JSON
    for g in grupos:
        g["origen"] = origen_paginas(paginas, g["pages"])
        g.setdefault("familiar_id", None)
        if not g["tipo"] and all(paginas[n - 1].get("en_blanco") for n in g["pages"]):  # reverso vacío: ya viene descartado
            g["en_blanco"] = True
            g["nota"] = "Hoja en blanco: se descartó sola. Puede restaurarla si hiciera falta."
        if g["tipo"] == BONOS:  # sin tipo escrito: Bono no salarial (el único que existe)
            texto = "\n".join(paginas[n - 1].get("texto", "") for n in g["pages"])
            for c in g["fields"]:
                if c[0].lower().startswith("tipo") and not c[1]:
                    c[1] = tipo_anual({}, BONOS, texto)
                    if c[1] and g.get("nota"):  # ya no falta: se quita de "No se pudo leer: …"
                        g["nota"] = re.sub(rf"(, )?{re.escape(c[0])}(, )?", lambda m: ", " if m.group(1) and m.group(2) else "", g["nota"])
                        g["nota"] = re.sub(r"No se pudo leer: ?\.\s*", "", g["nota"]).strip()
        if g["hijo"] and not g["familiar_id"]:
            nombre = next((v for c, v in g["fields"] if "nombre" in c.lower()), "")
            if nombre and hijos:
                mejor = max(hijos, key=lambda h: similitud(h.nombre, nombre))
                if similitud(mejor.nombre, nombre) >= 0.75:
                    g["familiar_id"] = mejor.id
        for p in g["pages"]:
            paginas[p - 1]["tipo"], paginas[p - 1]["conf"] = g["tipo"], g["conf"]
    carga.paginas, carga.grupos = paginas, grupos


POCO_TEXTO = 400  # menos que esto, la página puede ser un carnet


def marcar_carnet(pagina: dict, ruta: Path, tipos: list[dict]) -> None:
    """Páginas escaneadas casi sin texto que no se reconocen a la primera: ¿son una cédula, quizá girada?"""
    texto = pagina["texto"]
    if not pagina["ocr"] or len(texto) >= POCO_TEXTO or parece_cedula(texto):
        return
    ranking = puntuar(texto, tipos)
    if ranking and (len(ranking[0][1]) > 1 or en_titulo(texto, ranking[0][1])):
        return
    r = pdf.buscar_carnet(ruta, pagina["indice"])
    if r:
        texto = f"{r['numero']}\n{r['texto']}" if r["numero"] else r["texto"]
        pagina.update(texto=texto[:6000], chars=len(texto.strip()), giro=r["giro"], es_cedula=True, numero=r["numero"])


def origen_pdf(paginas: list[dict], rutas: list[Path], numeros: list[int]) -> list[tuple]:
    """[(pdf, índice, giro)] para separar esas páginas, ya derechas."""
    return [(rutas[p["archivo"]], p["indice"], p.get("giro", 0)) for p in (paginas[n - 1] for n in numeros)]


def proponer(db, carga: Carga, tipo: TipoDocumento, numeros: list[int]) -> dict:
    """Datos de un documento armado a mano en la revisión (páginas separadas o movidas)."""
    emp = db.get(Empleado, carga.empleado_id) if carga.empleado_id else None
    cedula = emp.cedula if emp else ""
    paginas = carga.paginas
    texto = "\n".join(paginas[n - 1]["texto"] for n in numeros)
    hijo = tipo.regla == "por_hijo"
    campos = extraer_datos(texto, tipo_dict(tipo)["extraer"], cedula)
    ci = next((x for x in cedulas(texto) if x != cedula), "")
    if hijo:
        campos.append(["Cédula del hijo", ci])
    elif tipo.key == CEDULA_CONYUGE:
        for f in campos:
            if f[0] == "Cédula del cónyuge" and not f[1]:
                f[1] = ci
    nuevo = {"tipo": tipo.key, "pages": numeros, "fields": campos, "nota": "No se pudo leer", "hijo": hijo, "familiar_id": None, "manual": True}
    otros = [{**g, "fields": [list(f) for f in g["fields"]], "pages": [n for n in g["pages"] if n not in numeros]} for g in carga.grupos]
    completar([nuevo, *[g for g in otros if g["pages"]]], paginas, emp)
    return {"fields": nuevo["fields"], "nota": nuevo["nota"]}


def procesar_carga(carga_id: int) -> None:
    db = SessionLocal()
    try:
        carga = db.get(Carga, carga_id)
        palabras = [{"key": t.key, "palabras_clave": tipo_dict(t)["keywords"]} for t in db.query(TipoDocumento).filter_by(activo=True)]
        trabajos = [(a, i) for a, arch in enumerate(carga.archivos) for i in range(arch["paginas"])]

        def una(trabajo):
            """Todo lo de una página (lectura, tabla del seguro, cédula). Corre en paralelo con otras páginas."""
            a, i = trabajo
            ruta = STORAGE_DIR / carga.archivos[a]["ruta"]
            p = pdf.leer_pagina(ruta, i)
            pagina = {"archivo": a, "indice": i, "chars": len(p["texto"].strip()), "ocr": p["ocr"], "giro": p.get("giro", 0), "texto": p["texto"][:6000]}
            if p.get("en_blanco"):
                pagina["en_blanco"] = True
                return pagina
            if p["ocr"] and es_planilla_seguro(p["texto"]):
                tabla = pdf.leer_tabla_seguro(ruta, i, p.get("giro", 0))
                if tabla:
                    pagina["tabla"] = tabla
            marcar_carnet(pagina, ruta, palabras)
            if p["ocr"] and (parece_cedula(p["texto"]) or pagina.get("es_cedula")):
                pagina["carnet"] = pdf.leer_carnet(ruta, i, pagina.get("giro", 0))
            return pagina

        hechas: dict[tuple, dict] = {}
        with ThreadPoolExecutor(pdf.HILOS_OCR) as hilos:
            futuros = {hilos.submit(una, t): t for t in trabajos}
            for f in as_completed(futuros):
                hechas[futuros[f]] = f.result()
                carga.procesadas = len(hechas)
                db.commit()
        paginas = [{"n": n, **hechas[t]} for n, t in enumerate(trabajos, 1)]

        armar_grupos(db, carga, paginas)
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


def aplicar_conyuge(db, emp: Empleado, datos: dict, completar: bool = False) -> None:
    """Registra al cónyuge con los datos de su acta o de su cédula. completar=True: no pisa lo ya registrado."""
    nombre = next((v for k, v in datos.items() if "nombre" in k.lower()), "").strip()
    ci = formato_cedula(next((v for k, v in datos.items() if "cédula" in k.lower() or "cedula" in k.lower()), ""))
    if ci == emp.cedula:
        ci = ""
    if not nombre and not (completar and ci):
        return
    cony = next((f for f in emp.familiares if f.parentesco == "conyuge"), None)
    if cony is None:
        cony = Familiar(parentesco="conyuge", nombre=nombre or SIN_NOMBRE, cedula=ci)
        emp.familiares.append(cony)
    else:
        if nombre and (not completar or cony.nombre == SIN_NOMBRE):
            cony.nombre = nombre
        if ci and not (completar and cony.cedula):
            cony.cedula = ci
    db.flush()


def confirmar(db, carga: Carga, grupos: list[dict], usuario: str) -> dict:
    """Crea un Documento (PDF separado) por grupo. Los no confirmados quedan en la bandeja."""
    emp = db.get(Empleado, carga.empleado_id)
    tipos = {t.key: t for t in db.query(TipoDocumento)}
    rutas = [STORAGE_DIR / a["ruta"] for a in carga.archivos]
    carpeta = Path("expedientes") / emp.id
    creados = pendientes = descartados = complementos = acciones = bonos = conservados = 0
    contratos: list[Documento] = []
    texto_de = {p["n"]: p.get("texto", "") for p in carga.paginas}
    for g in grupos:  # antes de guardar nada: acciones y bonos necesitan su fecha (y el bono, su tipo)
        if g.get("tipo") in ANUALES and g.get("confirmado") and not g.get("descartar"):
            datos = {k: v for k, v in (g.get("fields") or [])}
            fecha_documento(datos, g["tipo"])
            if g["tipo"] == BONOS and not tipo_anual(datos, BONOS, "\n".join(texto_de.get(n, "") for n in g["pages"])):
                raise ValueError("Indique el tipo de bono del recibo (Bono no salarial)")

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
            pdf.extraer_paginas(origen_pdf(carga.paginas, rutas, g["pages"]), STORAGE_DIR / ruta)
            c.archivo, c.bytes = ruta.as_posix(), (STORAGE_DIR / ruta).stat().st_size
            complementos += 1
            continue
        tipo = tipos.get(g.get("tipo") or "")
        datos = {k: v for k, v in (g.get("fields") or [])}
        confirmado = bool(g.get("confirmado")) and tipo is not None

        decision = g.get("repetido") or ""
        if confirmado and decision == repetidos.CONSERVAR:  # ya existía y se dejó el viejo
            conservados += 1
            continue
        if confirmado and tipo.key in ANUALES:  # no va al checklist: se guarda en su año (acciones o bonos)
            texto = "\n".join(texto_de.get(n, "") for n in g["pages"])
            for vieja in repetidos.anuales_iguales(db, tipo.key, emp.id, datos, texto) if decision == repetidos.REEMPLAZAR else []:
                db.delete(vieja)
            registrar_anual(db, tipo.key, emp, fecha_documento(datos, tipo.key), tipo_anual(datos, tipo.key, texto),
                            origen_pdf(carga.paginas, rutas, g["pages"]), f"{origen_paginas(carga.paginas, g['pages'])} (carga {carga.id})")
            if tipo.key == BONOS:
                bonos += 1
            else:
                acciones += 1
            continue

        familiar_id = g.get("familiar_id")
        if tipo and tipo.regla == "por_hijo" and confirmado:
            nombre = next((v for k, v in datos.items() if "nombre" in k.lower()), "").strip()
            nac = _fecha_iso(next((v for k, v in datos.items() if "nacimiento" in k.lower()), ""))
            ci_hijo = next((v for k, v in datos.items() if "cédula" in k.lower() or "cedula" in k.lower()), "").strip()
            fam = db.get(Familiar, familiar_id) if familiar_id else None
            if fam is None and nombre:  # el mismo hijo en otro documento de esta carga (partida + cédula): no se duplica
                num = re.sub(r"\D", "", ci_hijo)
                db.flush()
                fam = next((f for f in db.query(Familiar).filter_by(empleado_id=emp.id, parentesco="hijo")
                            if (num and re.sub(r"\D", "", f.cedula or "") == num) or normalizar(f.nombre) == normalizar(nombre)), None)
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
        if confirmado and tipo.key == "contrato":  # completa la ficha, sin pisar lo que ya tenga
            if not emp.fecha_ingreso:
                emp.fecha_ingreso = _fecha_iso(datos.get("Fecha de inicio", ""))
            if not emp.cargo:
                emp.cargo = (datos.get("Cargo") or "").strip()[:120]
        if confirmado and tipo.key == "cedula" and not emp.cedula:  # registrado sin cédula: se completa con la de su carnet
            ci = formato_cedula(next((v for k, v in datos.items() if k.lower().startswith(("cédula", "cedula"))), ""))
            if ci and not db.query(Empleado).filter(Empleado.cedula == ci, Empleado.id != emp.id).first():
                emp.cedula = ci
                db.flush()
                from ..routers.bonos import asignar_relacionados
                from ..security import registrar
                from .bonos import unir_contiguos
                asignar_relacionados(db, emp)
                unir_contiguos(db, emp.id)
                registrar(db, usuario, "empleado", f"Se completó la cédula {ci} desde su carnet (carga {carga.id})", emp.id)
        if confirmado and (tipo.regla == "casado" or tipo.key == CEDULA_CONYUGE):
            aplicar_conyuge(db, emp, datos, completar=tipo.key == CEDULA_CONYUGE)

        paginas = origen_pdf(carga.paginas, rutas, g["pages"])
        doc = Documento(empleado_id=emp.id, tipo_key=tipo.key if tipo else None, familiar_id=familiar_id,
                        carga_id=carga.id, confianza=int(g.get("conf") or 0), datos=datos, paginas=len(paginas),
                        origen=origen_paginas(carga.paginas, g["pages"]))
        if confirmado:
            doc.estado, doc.validado_por, doc.validado_en = "ok", usuario, datetime.now()
            creados += 1
            # Las versiones anteriores "por revisar" del mismo documento quedan reemplazadas
            for viejo in db.query(Documento).filter(Documento.empleado_id == emp.id, Documento.tipo_key == tipo.key,
                                                    Documento.estado == "rev", Documento.carga_id.is_distinct_from(carga.id), Documento.familiar_id.is_(familiar_id) if familiar_id is None
                                                    else Documento.familiar_id == familiar_id):
                viejo.estado, viejo.motivo = "reemplazado", None
            viejos = repetidos.vigentes(db, emp.id, tipo.key, familiar_id, carga.id)
            if viejos and decision:
                repetidos.aplicar(viejos, doc, decision)
            if tipo.key == "contrato":
                contratos.append(doc)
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

    if len(contratos) > 1 and any(repetidos.es_determinado(d.datos) for d in contratos):
        vivos = [d for d in contratos if d.estado == "ok"]  # vinieron juntos el contrato y su renovación
        if len(vivos) > 1:
            repetidos.ordenar_contratos(sorted(vivos, key=lambda d: d.id))
    carga.estado = "confirmada"
    db.commit()
    return {"creados": creados, "pendientes": pendientes, "descartados": descartados, "complementos": complementos, "acciones": acciones, "bonos": bonos, "conservados": conservados}


def es_alta(conf: int) -> bool:
    return conf >= UMBRAL_CONFIANZA
