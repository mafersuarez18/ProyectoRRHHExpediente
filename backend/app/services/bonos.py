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
from . import hojas, pdf
from .clasificador import cedulas, formato_cedula, normalizar, similitud

log = logging.getLogger("rrhh.bonos")
RE_ANIO = re.compile(r"(?<!\d)(19[5-9]\d|20\d\d)(?!\d)")


def repartir_por_anio(ruta, anios: list[int] | None = None, desde: int | None = None) -> dict[int, list[int]] | None:
    """PDF de UN empleado con recibos de varios años mezclados: a qué año va cada página (índices desde 0).

    Cada hoja va al año (de los indicados) que más se nombra en ella (si empatan, el más reciente); la que no nombra ninguno (segunda hoja,
    reverso en blanco) sigue al año de la anterior, y las primeras sin año, al de la primera que sí lo tenga.
    Sin años indicados, el sistema los identifica: vale cualquier año desde `desde` (p. ej. el de ingreso) hasta el próximo, y el
    resultado trae solo los años encontrados.
    None si no se reconoce ningún año en todo el PDF (entonces no se reparte)."""
    from concurrent.futures import ThreadPoolExecutor
    from datetime import date
    detectar = not anios
    if detectar:
        anios = list(range(max(1990, desde or 1990), date.today().year + 2))
    n = pdf.contar_paginas_pdfium(ruta)
    with ThreadPoolExecutor(pdf.HILOS_OCR) as hilos:
        textos = [p.get("texto", "") for p in hilos.map(lambda i: pdf.leer_pagina(ruta, i), range(n))]
    de_pagina: list[int | None] = []
    for t in textos:
        cuenta = {a: 0 for a in anios}
        for m in RE_ANIO.finditer(t):
            if int(m.group(1)) in cuenta:
                cuenta[int(m.group(1))] += 1
        mejor = max(anios, key=lambda a: (cuenta[a], a))  # empate: el más reciente (el viejo suele ser una fecha de referencia)
        de_pagina.append(mejor if cuenta[mejor] else None)
    primero = next((a for a in de_pagina if a is not None), None)
    if primero is None:
        return None
    reparto: dict[int, list[int]] = {a: [] for a in anios}
    actual = primero
    for i, a in enumerate(de_pagina):
        actual = a if a is not None else actual
        reparto[actual].append(i)
    return {a: p for a, p in reparto.items() if p} if detectar else reparto


def anio_de_hojas(textos: list[str]) -> int | None:
    """El año al que pertenecen la mayoría de las hojas (por hoja gana el año que más se nombra; si empatan, el más reciente)."""
    from collections import Counter
    from datetime import date
    hoy, votos = date.today().year, Counter()
    for t in textos:
        cuenta = Counter(int(m.group(1)) for m in RE_ANIO.finditer(t or "") if 1990 <= int(m.group(1)) <= hoy + 1)
        if cuenta:
            votos[max(cuenta, key=lambda a: (cuenta[a], a))] += 1
    return max(votos, key=lambda a: (votos[a], a)) if votos else None


def revisar_anio(lote, textos: list[str]) -> None:
    """Si las hojas parecen de otro año que el elegido al subir el PDF, lo anota para avisar."""
    leido = anio_de_hojas(textos)
    lote.anio_leido = leido if leido and leido != lote.anio else None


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


def _escaneado(ruta) -> bool:
    """¿La mayoría de las páginas son imagen (sin texto propio)? Entonces se leen como hojas escaneadas."""
    import pypdfium2 as pdfium
    with pdf._PDFIUM:
        doc = pdfium.PdfDocument(str(ruta))
        try:
            sin_texto = sum(1 for i in range(len(doc)) if len((doc[i].get_textpage().get_text_range() or "").strip()) < pdf.MIN_CHARS_TEXTO)
            return sin_texto > len(doc) / 2
        finally:
            doc.close()


def buscar_empleado(empleados: list[Empleado], ident: dict) -> tuple[Empleado | None, Empleado | None, int]:
    """(empleado seguro, sugerido, coincidencia%). Seguro = misma cédula o mismo N° de empleado."""
    ci = ident.get("cedula", "")
    if ci:
        e = next((x for x in empleados if formato_cedula(x.cedula) == ci), None)
        if e:
            return e, e, 100
    if ident.get("codigo"):
        e = next((x for x in empleados if hojas.mismo_codigo(x.id, ident["codigo"])), None)
        if e:
            return e, e, 100
    mejor = max(((hojas.sim_nombres(ident.get("nombre", ""), x.nombre), x) for x in empleados), key=lambda t: t[0], default=(0, None))
    if mejor[1] is not None and mejor[0] >= 0.85:
        return None, mejor[1], round(mejor[0] * 100)
    return None, None, 0


def _por_personas(db, lote, Registro, ruta, empleados, avance, ocupadas: set[int], textos: list[str]) -> None:
    """Hojas escaneadas (muchas veces escritas a mano): se agrupan las páginas por persona y se resuelve quién es."""
    # Lo leído de cada página se guarda: al volver a leer el lote (p. ej. tras ajustar la lógica) no se repite el OCR
    import json
    cache = STORAGE_DIR / "cache" / f"hojas_{Registro.__tablename__}_{lote.id}_v{hojas.VERSION}.json"
    leidas = {int(k): v for k, v in json.loads(cache.read_text(encoding="utf-8")).items()} if cache.exists() else {}
    paginas = []
    for i, imagen, texto in (pdf.imagenes_paginas(ruta) if len(leidas) < lote.paginas else ((i, None, "") for i in range(lote.paginas))):
        if i + 1 not in leidas:
            info = hojas.analizar(imagen, texto)
            info["anios"] = " ".join(RE_ANIO.findall(info.pop("texto", None) or texto or ""))
            leidas[i + 1] = info
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(leidas, ensure_ascii=False), encoding="utf-8")
        textos.append(leidas[i + 1].get("anios", ""))
        if i + 1 not in ocupadas:
            paginas.append((i + 1, leidas[i + 1]))
        avance(i + 1)
    personas, filas = hojas.agrupar(paginas)
    for per in personas:
        ident = hojas.resolver(per, filas)
        seguro, sugerido, coincide = buscar_empleado(empleados, ident)
        db.add(Registro(lote_id=lote.id, anio=lote.anio, tipo=lote.tipo_bono, pagina=per["paginas"][0],
                        pagina_fin=per["paginas"][-1] if len(per["paginas"]) > 1 else None,
                        empleado_id=seguro.id if seguro else None,
                        nombre_leido=(seguro.nombre if seguro else ident["nombre"]) or "Ilegible",
                        cedula_leida=(seguro.cedula if seguro else ident["cedula"]) or "Ilegible",
                        codigo_leido=ident["codigo"], sugerido_id=sugerido.id if sugerido else None, coincidencia=coincide,
                        datos={"propuesta": ident, "clases": per["clases"], "nuevo": not seguro and not sugerido}))


def unir_contiguos(db, empleado_id: str | None = None) -> int:
    """Une los registros (bonos y acciones) de una misma persona que son del mismo lote, tipo y fecha y cuyas
    páginas van seguidas (p. ej. carta en 3–5 y formulario en 6 → un solo registro 3–6). Devuelve cuántos se unieron."""
    from ..models import Accion, Bono
    unidos = 0
    for Registro in (Bono, Accion):
        q = db.query(Registro).filter(Registro.empleado_id.isnot(None), Registro.lote_id.isnot(None))
        if empleado_id:
            q = q.filter(Registro.empleado_id == empleado_id)
        previo = None
        for r in q.order_by(Registro.empleado_id, Registro.lote_id, Registro.tipo, Registro.anio, Registro.pagina).all():
            clave = lambda x: (x.empleado_id, x.lote_id, x.tipo, x.anio, x.fecha)  # un mismo PDF puede cubrir varios años
            mismo = previo is not None and clave(previo) == clave(r)
            if mismo and r.pagina <= (previo.pagina_fin or previo.pagina) + 1:
                previo.pagina_fin = max(previo.pagina_fin or previo.pagina, r.pagina_fin or r.pagina)
                datos = dict(previo.datos or {})
                datos["clases"] = (datos.get("clases") or []) + ((r.datos or {}).get("clases") or [])
                previo.datos = datos
                db.delete(r)
                unidos += 1
            else:
                previo = r
    if unidos:
        db.flush()
    return unidos


def procesar_lote(lote_id: int, clase: str = "bono") -> None:
    Lote, Registro = (LoteAccion, Accion) if clase == "accion" else (LoteBono, Bono)
    db = SessionLocal()
    try:
        lote = db.get(Lote, lote_id)
        ruta = STORAGE_DIR / lote.archivo
        empleados = db.query(Empleado).all()
        por_ci = {e.cedula: e for e in empleados}
        # Páginas ya asignadas (al volver a leer un lote no se tocan)
        ocupadas = set()
        for r in db.query(Registro).filter(Registro.lote_id == lote.id):
            ocupadas.update(range(r.pagina, (r.pagina_fin or r.pagina) + 1))

        def avance(n):
            lote.procesadas = n
            db.commit()

        textos: list[str] = []
        if pdf.ocr_disponible() and _escaneado(ruta):
            _por_personas(db, lote, Registro, ruta, empleados, avance, ocupadas, textos)
            revisar_anio(lote, textos)
            unir_contiguos(db)
            lote.estado = "listo"
            db.commit()
            return

        for p in pdf.texto_paginas(ruta, avance):
            textos.append(p["texto"])
            if p["indice"] + 1 in ocupadas:
                continue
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
        db.flush()
        revisar_anio(lote, textos)
        unir_contiguos(db)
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
