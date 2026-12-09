"""Lectura de hojas escaneadas con datos escritos a mano (lotes de acciones y bonos).

Cada página se clasifica por su texto impreso (que Tesseract lee bien) y, según la clase, se recortan
los espacios donde la persona escribió a mano (al lado o debajo de las etiquetas impresas) y se leen con
el modelo de escritura a mano (services/manuscrito.py).

Clases de página:
  formulario  "Formulario para altas…" ESPP: Nombre Completo / Código de Empleado / Correo (a mano)
  carta       Carta ESPP "Señor: … C.I. V- …" / "Estimado Sr. …" (a mano); a veces con las firmas abajo
  firmas      Hoja de firmas "Por EL TRABAJADOR … Nombre y Apellido … C.I." (a mano)
  listado     Tabla impresa con TalentID y nombres (lista de inscritos): sirve de diccionario
  vacia       Sin contenido
  otra        Cualquier otra: se buscan cédulas impresas y, si hay etiqueta "C.I."/"Cédula", lo escrito al lado
"""
import re
import unicodedata
from difflib import SequenceMatcher

from . import manuscrito
from .clasificador import cedulas, formato_cedula

VERSION = "3"  # subir al cambiar cómo se lee una página: invalida lo guardado en storage/cache
PAIS = "871"  # sufijo de país de IBM Venezuela en el TalentID (006827871 → 006827)


def norm(s: str) -> str:
    t = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower()


# ---------------- OCR con posiciones ----------------

def ocr_palabras(imagen) -> tuple[list[dict], str]:
    """Palabras con su caja ({t,x,y,w,h,x2,y2,linea}) y el texto completo por líneas."""
    import pytesseract
    from ..config import OCR_LANG
    try:
        d = pytesseract.image_to_data(imagen, lang=OCR_LANG, output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractError:
        d = pytesseract.image_to_data(imagen, output_type=pytesseract.Output.DICT)
    ws = []
    for i, t in enumerate(d["text"]):
        if t.strip():
            x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
            ws.append({"t": t.strip(), "x": x, "y": y, "w": w, "h": h, "x2": x + w, "y2": y + h,
                       "linea": (d["block_num"][i], d["par_num"][i], d["line_num"][i])})
    lineas: dict = {}
    for w in ws:
        lineas.setdefault(w["linea"], []).append(w["t"])
    return ws, "\n".join(" ".join(v) for v in lineas.values())


def buscar(ws: list[dict], frase: str, desde: int = 0, cond=None) -> dict | None:
    """Caja de la primera aparición de `frase` (comparación flexible, sin acentos)."""
    f = norm(frase).split()
    for i in range(desde, len(ws) - len(f) + 1):
        grupo = ws[i:i + len(f)]
        if all(norm(grupo[k]["t"]).startswith(f[k][:max(2, len(f[k]) - 1)]) for k in range(len(f))):
            caja = {"x": grupo[0]["x"], "y": min(w["y"] for w in grupo), "x2": grupo[-1]["x2"], "y2": max(w["y2"] for w in grupo), "i": i}
            caja["h"] = caja["y2"] - caja["y"]
            if cond is None or cond(caja):
                return caja
    return None


def es_ci(t: str) -> bool:
    n = norm(t).replace(" ", "")
    return (n.startswith(("c.i", "c.l", "ci.", "c.1", "cl.", "c.l.v", "c1.")) or n in ("ci", "c.i.", "c.l.", "c.i.v-", "c.l.v-")
            or (len(n) <= 7 and re.fullmatch(r"c[.,]?[il1|][.,]?v?-?", n) is not None))


def _recorte(imagen, x1, y1, x2, y2):
    x1, y1 = max(0, int(x1)), max(0, int(y1))
    x2, y2 = min(imagen.width, int(x2)), min(imagen.height, int(y2))
    return imagen.crop((x1, y1, x2, y2)) if x2 - x1 > 20 and y2 - y1 > 10 else None


def _leer(imagen, caja) -> str:
    return manuscrito.leer(_recorte(imagen, *caja)) if caja else ""


def _cedula(texto: str) -> str:
    d = manuscrito.digitos(texto)
    return d if 6 <= len(d) <= 9 else ""


def _ajustada(ws, caja):
    """Caja ceñida a lo escrito: une las "palabras" que Tesseract detectó dentro de `caja` (la letra a mano sale como manchas)."""
    x1, y1, x2, y2 = caja
    dentro = [w for w in ws if w["x"] >= x1 - 5 and w["x2"] <= x2 + 40 and (w["y"] + w["y2"]) / 2 >= y1 and (w["y"] + w["y2"]) / 2 <= y2]
    if not dentro:
        return None
    return (min(w["x"] for w in dentro) - 12, min(w["y"] for w in dentro) - 10, max(w["x2"] for w in dentro) + 12, max(w["y2"] for w in dentro) + 10)


def _leer_cedula(imagen, ws, caja) -> str:
    """Lee la cédula en hasta tres recortes (ceñido, ceñido con aire y amplio): la letra a mano cambia mucho con el
    recorte. Para en cuanto dos lecturas coinciden o la primera ya es una cédula completa (7–8 cifras)."""
    aj = _ajustada(ws, caja)
    recortes = [c for c in (aj, (aj[0] - 15, aj[1] - 15, aj[2] + 25, aj[3] + 15) if aj else None, caja) if c]
    lecturas = []
    for c in recortes:
        ci = _cedula(_leer(imagen, c))
        lecturas.append(ci)
        buenas = [x for x in lecturas if 7 <= len(x) <= 8]
        if buenas and (len(lecturas) == 1 or len(buenas) >= 2 and _votar(buenas) in buenas[:-1]):
            return _votar(buenas)
    buenas = [x for x in lecturas if 7 <= len(x) <= 8]
    return _votar(buenas) if buenas else next((x for x in lecturas if x), "")


# ---------------- Clases de página ----------------

def clase_pagina(texto: str) -> str:
    n = norm(texto)
    if len(re.sub(r"\W", "", n)) < 15:
        return "vacia"
    if "talent" in n or "preferred" in n or "first nam" in n or len(re.findall(rf"\d{{5,6}}{PAIS}\b", n)) >= 2:
        return "listado"
    if "formulario para altas" in n or ("nombre completo" in n and "codigo de empleado" in n):
        return "formulario"
    if "estimado" in n and ("senor" in n or "sr." in n):
        return "carta"
    if "por el trabajador" in n and "nombre y apellido" in n:
        return "firmas"
    return "otra"


def _formulario(imagen, ws) -> dict:
    a, b, c = buscar(ws, "Nombre Completo"), buscar(ws, "Código de Empleado"), buscar(ws, "Correo Electrónico")
    out = {}
    if a:
        fin = b["x"] - 15 if b else a["x"] + 1300
        out["nombre"] = manuscrito.nombre(_leer(imagen, (a["x"] - 5, a["y2"] + 2, fin, a["y2"] + a["h"] * 3.2)))
    if b:
        fin = c["x"] - 15 if c else b["x"] + 800
        out["codigo"] = manuscrito.digitos(_leer(imagen, (b["x"] - 5, b["y2"] + 2, fin, b["y2"] + b["h"] * 3.2)))
    if c:
        out["correo"] = re.sub(r"\s+", "", _leer(imagen, (c["x"] - 5, c["y2"] + 2, c["x"] + 1150, c["y2"] + c["h"] * 3.2))).lower()
    return out


def _firmas_ci(imagen, ws) -> str:
    """C.I. escrita a mano en la columna del trabajador (abajo a la derecha)."""
    t = buscar(ws, "Por EL TRABAJADOR")
    base_y = t["y"] if t else imagen.height * 0.6
    cands = [w for w in ws if es_ci(w["t"]) and w["x"] > imagen.width * 0.45 and w["y"] > base_y]
    if not cands:
        return ""
    w = cands[-1]
    h = w["y2"] - w["y"]
    return _leer_cedula(imagen, ws, (w["x2"] + 5, w["y"] - h * 1.8, w["x2"] + 700, w["y2"] + h * 0.6))


def _linea_completa(imagen, x1, y1, x2, y2) -> tuple[str, str]:
    """Lee de corrido "Nombre Apellido C.I. V-12345678" y separa nombre y cédula."""
    t = _leer(imagen, (x1, y1, x2, y2))
    m = re.search(r"\b(c\.?\s?[il1]\.?|v\s?-)|\d{3}", t, re.I)
    nombre = t[:m.start()] if m else t
    return manuscrito.nombre(nombre), _cedula(t[m.start():] if m else "")


def _sin_senor(nombre: str) -> str:
    """Quita "Señor"/"Sr." si quedó dentro del recorte."""
    return re.sub(r"^(se[nñ]or|senior|sr|sra)\b\s*", "", nombre, flags=re.I).strip()


def _carta(imagen, ws) -> dict:
    out = {}
    s = buscar(ws, "Señor") or buscar(ws, "Sefior") or buscar(ws, "Senor")
    presente = buscar(ws, "Presente")
    margen = min([w["x"] for w in (presente, buscar(ws, "Estimado")) if w] or [int(imagen.width * 0.1)])
    tope_y = presente["y"] if presente else (s["y2"] + s["h"] * 6 if s else imagen.height * 0.35)
    # "C.I. V-" de arriba (la del destinatario, antes de "Presente")
    ci_top = next((w for w in ws if es_ci(w["t"]) and imagen.height * 0.05 < w["y"] < tope_y and w["x"] < imagen.width * 0.85), None)
    if ci_top:
        h = ci_top["y2"] - ci_top["y"]
        al_margen = ci_top["x"] < margen + imagen.width * 0.08  # "C.I." al inicio de la línea: el nombre está en la línea de arriba
        en_linea_de_senor = not al_margen and (s is None or (ci_top["x"] > s["x2"] and abs((ci_top["y"] + ci_top["y2"]) / 2 - (s["y"] + s["y2"]) / 2) < s["h"] * 1.2))
        if al_margen and s is None:
            out["nombre"] = _sin_senor(manuscrito.nombre(_leer(imagen, (margen - 20, ci_top["y"] - h * 4.8, margen + 1350, ci_top["y"] + h * 0.3))))
            out["cedula"] = _leer_cedula(imagen, ws, (ci_top["x2"] + 5, ci_top["y"] - h * 1.6, ci_top["x2"] + 750, ci_top["y2"] + h * 0.6))
        elif en_linea_de_senor:  # "Señor: ____ C.I. V-____" en una sola línea
            x0 = s["x2"] + 5 if s else margen + int(imagen.width * 0.06)
            out["nombre"] = manuscrito.nombre(_leer(imagen, (x0, ci_top["y"] - h * 2.2, ci_top["x"] - 10, ci_top["y2"] + h * 0.6)))
            out["cedula"] = _leer_cedula(imagen, ws, (ci_top["x2"] + 10, ci_top["y"] - h * 2.0, ci_top["x2"] + 900, ci_top["y2"] + h * 0.6))
        else:  # "Señor:" / nombre debajo / "C.I. V-____" en la línea siguiente
            out["nombre"] = _sin_senor(manuscrito.nombre(_leer(imagen, (s["x"] - 20, s["y2"] - s["h"] * 0.3, s["x"] + 1300, ci_top["y"] + h * 0.3))))
            out["cedula"] = _leer_cedula(imagen, ws, (ci_top["x2"] + 5, ci_top["y"] - h * 1.6, ci_top["x2"] + 750, ci_top["y2"] + h * 0.6))
    elif s:  # no se encontró la etiqueta "C.I.": se lee la línea entera y se separa
        out["nombre"], ced = _linea_completa(imagen, s["x2"] + 5, s["y"] - s["h"] * 2.0, imagen.width - margen // 2, s["y2"] + s["h"] * 0.6)
        if ced:
            out["cedula"] = ced
    e = buscar(ws, "Estimado")
    if e and not nombre_valido(out.get("nombre", "")):  # solo si el de arriba no sirvió
        sr = next((w for w in ws if w["linea"] == ws[e["i"]]["linea"] and w["x"] > e["x2"]), None)
        x0 = (sr["x2"] if sr and len(sr["t"]) <= 4 else e["x2"]) + 5
        estimado = manuscrito.nombre(_leer(imagen, (x0, e["y"] - e["h"] * 1.8, x0 + 1300, e["y2"] + e["h"] * 0.6)))
        if estimado and len(estimado) > len(out.get("nombre", "")):
            out["nombre_estimado"] = estimado
    if not 7 <= len(out.get("cedula", "")) <= 8:  # la C.I. de las firmas, solo si la de arriba no se leyó bien
        ci2 = _firmas_ci(imagen, ws)
        if ci2:
            out["cedula_firmas"] = ci2
    return out


def _sin_cuadricula(imagen):
    """Borra las líneas de una tabla (filas o columnas casi completas de tinta): Tesseract lee mucho mejor el contenido."""
    import numpy as np
    from PIL import Image
    a = np.array(imagen.convert("L"))
    tinta = a < 140
    lineas = np.zeros_like(tinta)
    filas = tinta.sum(axis=1) > tinta.shape[1] * 0.30
    cols = tinta.sum(axis=0) > tinta.shape[0] * 0.30
    for k in (-2, -1, 0, 1, 2):  # las líneas escaneadas tienen grosor y algo de inclinación
        lineas |= np.roll(filas, k)[:, None] & tinta
        lineas |= np.roll(cols, k)[None, :] & tinta
    a = a.copy()
    a[lineas] = 255
    return Image.fromarray(a)


# TalentID: letra (V…, que el OCR a veces lee Y/J/1/|) + 5 cifras + 871, o 6 cifras + 871
_TID = re.compile(rf"(?<!\w)([VvYyJjKk1lI|]?)[\s.,;:'`]?([0-9OoSsBb]{{5,6}})\s?{PAIS}(?!\d)")
_A_CIFRA = str.maketrans({"O": "0", "o": "0", "S": "5", "s": "5", "B": "8", "b": "8"})


def _listado(imagen) -> list[dict]:
    """Filas de la tabla impresa: [{talentid, codigo, nombre}]."""
    import pytesseract
    from ..config import OCR_LANG
    import numpy as np
    limpia = _sin_cuadricula(imagen)
    # Solo las columnas de código y nombres: las de porcentaje traen marcas a mano (✓) que ensucian la lectura
    ws, _ = ocr_palabras(limpia.crop((0, 0, limpia.width, limpia.height // 4)))
    corte = next((w["x"] - 15 for w in ws if "salario" in norm(w["t"]) or norm(w["t"]).startswith("cto")), int(limpia.width * 0.69))
    # Filas de la tabla: entre dos líneas horizontales de la imagen original
    tinta = np.array(imagen.convert("L")) < 140
    ys = np.where(tinta.sum(axis=1) > tinta.shape[1] * 0.30)[0]
    bordes = [int(g.mean()) for g in np.split(ys, np.where(np.diff(ys) > 8)[0] + 1) if len(g)] if len(ys) else []
    gris = imagen.convert("L")
    lineas = []
    for y1, y2 in zip(bordes, bordes[1:]):
        if not 25 <= y2 - y1 <= 260:
            continue
        franja = gris.crop((0, y1 + 8, corte, y2 - 9))  # sin los bordes de arriba y abajo (son gruesos)
        oscuro = np.array(franja) < 170
        xs = np.where(oscuro.sum(axis=0) > oscuro.shape[0] * 0.6)[0]  # bordes verticales de las celdas
        cortes = [0] + [int(g.mean()) for g in np.split(xs, np.where(np.diff(xs) > 6)[0] + 1) if len(g)] + [franja.width]
        celdas = [franja.crop((a + 11, 0, b - 12, franja.height)) for a, b in zip(cortes, cortes[1:]) if b - a > 50]
        textos = [pytesseract.image_to_string(c, lang=OCR_LANG, config="--psm 7").strip() for c in celdas]
        lineas.append("  ".join(t for t in textos if t))
    if len(lineas) < 3:  # sin líneas de tabla reconocibles: lectura de corrido
        lineas = pytesseract.image_to_string(limpia.crop((0, 0, corte, limpia.height)), lang=OCR_LANG, config="--psm 6").splitlines()
    salida = []
    for linea in lineas:
        m = _TID.search(linea)
        if not m:
            continue
        cifras = m.group(2).translate(_A_CIFRA)
        codigo = ("V" + cifras) if len(cifras) == 5 else cifras
        resto = re.split(r"\d+\s?%|\s\d{1,3}\b", linea[m.end():])[0]
        palabras = [p for p in re.sub(r"[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]", " ", resto).split() if len(p) > 1 or p.lower() == "y"]
        if len(palabras) >= 2:
            salida.append({"talentid": codigo + PAIS, "codigo": codigo,
                           "nombre": " ".join(p.capitalize() if p.isupper() or p.islower() else p for p in palabras)})
    return salida


def _otra(imagen, ws, texto) -> dict:
    out = {}
    impresas = cedulas(texto)
    if impresas:
        out["cedula"] = re.sub(r"\D", "", impresas[0])
    else:  # "C.I.: ____" / "Cédula: ____" escrito a mano
        for w in ws:
            if es_ci(w["t"]) or norm(w["t"]).startswith("cedula"):
                h = w["y2"] - w["y"]
                ci = _cedula(_leer(imagen, (w["x2"] + 5, w["y"] - h * 1.4, w["x2"] + 800, w["y2"] + h * 0.6)))
                if ci:
                    out["cedula"] = ci
                    break
    return out


def analizar(imagen, texto_pdf: str = "") -> dict:
    """{'clase', 'texto', y lo leído: nombre, cedula, codigo, correo, filas (listado)}."""
    ws, texto = ocr_palabras(imagen)
    if len(texto_pdf.strip()) > len(texto.strip()):
        texto = texto_pdf
    clase = clase_pagina(texto)
    info = {"clase": clase, "texto": texto[:6000]}
    if clase == "formulario":
        info.update(_formulario(imagen, ws))
    elif clase == "carta":
        info.update(_carta(imagen, ws))
    elif clase == "firmas":
        ci = _firmas_ci(imagen, ws)
        if ci:
            info["cedula_firmas"] = ci
    elif clase == "listado":
        info["filas"] = _listado(imagen)
    elif clase == "otra":
        info.update(_otra(imagen, ws, texto))
    return info


# ---------------- Agrupar páginas por persona y resolver identidad ----------------

def sim_nombres(a: str, b: str) -> float:
    """Parecido entre nombres por palabras (orden libre; "Samuel Carao" ≈ "Samuel Antonio Carao Mendez")."""
    ta, tb = [p for p in norm(a).split() if len(p) > 1], [p for p in norm(b).split() if len(p) > 1]
    if not ta or not tb:
        return 0.0
    corto, largo = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    puntos = [max(SequenceMatcher(None, p, q).ratio() for q in largo) for p in corto]
    buenos = [p for p in puntos if p >= 0.75]
    if len(corto) >= 2 and len(buenos) < 2:
        return min(0.5, sum(puntos) / len(puntos))
    return sum(puntos) / len(puntos)


def mismo_codigo(a: str, b: str) -> bool:
    da, db = re.sub(r"\D", "", a or ""), re.sub(r"\D", "", b or "")
    return bool(da and db) and len(da.lstrip("0")) >= 4 and da.lstrip("0") == db.lstrip("0")


def parecido_codigo(a: str, b: str) -> float:
    """0..1: ¿son el mismo N° de empleado? Tolera el sufijo de país (871), ceros de más y una cifra mal leída."""
    def limpio(x):
        d = re.sub(r"\D", "", x or "")
        if len(d) > 6 and d.endswith(PAIS):
            d = d[:-len(PAIS)]
        return d.lstrip("0")
    da, db = limpio(a), limpio(b)
    if len(da) < 4 or len(db) < 4:
        return 0.0
    if da == db:
        return 1.0
    corto, largo = sorted((da, db), key=len)
    if len(largo) - len(corto) <= 2 and (largo.endswith(corto) or largo.startswith(corto)):
        return 0.8
    r = SequenceMatcher(None, da, db).ratio()
    return 0.75 if r >= 0.8 and abs(len(da) - len(db)) <= 1 else 0.0


# Palabras que delatan que el modelo "inventó" una frase en inglés en lugar de leer un nombre
_NO_NOMBRE = set("the of to for and in is on at by be it as an was with from that this are or not ref ibm employees employee "
                 "stock purchase plan presented present presente parliament process board second round best ever south "
                 "african american new state states washington texas wisconsin ohio until went once time see may".split())


def nombre_valido(nombre: str) -> str:
    palabras = norm(nombre).split()
    if not 2 <= len(palabras) <= 6 or sum(p in _NO_NOMBRE for p in palabras) > 0 or max(len(p) for p in palabras) > 16:
        return ""
    return nombre


def nombres_de(info: dict) -> list[str]:
    return [info[k] for k in ("nombre", "nombre_estimado") if info.get(k) and nombre_valido(info[k])]


def cedula_posible(c: str) -> bool:
    """Las cédulas venezolanas (V) van más o menos de 500.000 a 35.000.000."""
    return c.isdigit() and 6 <= len(c) <= 8 and 500_000 <= int(c) <= 35_000_000


def cedulas_de(info: dict) -> list[str]:
    return [info[k] for k in ("cedula", "cedula_firmas") if info.get(k) and cedula_posible(info[k])]


def _palabras(nombre: str) -> list[str]:
    return [p for p in norm(nombre).split() if len(p) >= 4 and p not in _NO_NOMBRE]


def fila_por_palabra_rara(nombres: list[str], filas: list[dict]) -> dict | None:
    """Si un nombre o apellido leído (aunque el resto salga mal) coincide con UNA sola fila del listado, es esa persona."""
    leidas = {w for n in nombres for w in _palabras(n)}
    if not leidas:
        return None
    candidatas = []
    for f in filas:
        coinciden = sum(1 for w in leidas if any(SequenceMatcher(None, w, x).ratio() >= 0.85 for x in _palabras(f["nombre"])))
        if coinciden:
            candidatas.append((coinciden, f))
    if not candidatas:
        return None
    mejor = max(c for c, _ in candidatas)
    top = [f for c, f in candidatas if c == mejor]
    return top[0] if len(top) == 1 else None


def fila_de(info: dict, filas: list[dict]) -> dict | None:
    """Fila del listado impreso a la que corresponde una página (por N° de empleado y/o nombre)."""
    if not filas:
        return None
    nombres = nombres_de(info)
    def puntaje(f):
        cod = parecido_codigo(info.get("codigo", ""), f["codigo"]) if info.get("codigo") else 0.0
        nom = max((sim_nombres(n, f["nombre"]) for n in nombres), default=0.0)
        if cod >= 1.0:
            return 1.0 + nom
        if cod >= 0.75 and nom >= 0.5:
            return 0.9 + nom
        return nom if nom >= 0.72 else 0.0
    mejor = max(filas, key=puntaje)
    if puntaje(mejor) > 0:
        return mejor
    if info.get("codigo"):  # solo se leyó parte del código: vale si coincide con UNA sola fila
        por_codigo = [f for f in filas if parecido_codigo(info["codigo"], f["codigo"]) >= 0.75]
        if len(por_codigo) == 1:
            return por_codigo[0]
    return fila_por_palabra_rara(nombres, filas)


def es_misma_persona(p: dict, info: dict) -> bool:
    ced_p, ced_i = set(p["cedulas"]), set(cedulas_de(info))
    if ced_p and ced_i:
        if ced_p & ced_i:
            return True
        if any(SequenceMatcher(None, x, y).ratio() >= 0.85 for x in ced_p for y in ced_i):
            return True
    if p["codigo"] and info.get("codigo") and mismo_codigo(p["codigo"], info["codigo"]):
        return True
    return any(sim_nombres(x, y) >= 0.72 for x in p["nombres"] for y in nombres_de(info))


def agrupar(paginas: list[tuple[int, dict]]) -> tuple[list[dict], list[dict]]:
    """[(n, info)] → (personas, filas_listado). Persona = páginas seguidas del mismo empleado.

    Si el lote trae el listado impreso (en cualquier parte del PDF), cada página se asigna a su fila y se
    agrupan las páginas seguidas de la misma fila. Si no, se agrupan por cédula, N° o nombre parecidos."""
    filas = [f for _, info in paginas if info["clase"] == "listado" for f in info.get("filas", [])]
    personas, actual = [], None
    for n, info in paginas:
        c = info["clase"]
        if c in ("listado", "vacia"):
            continue
        fila = fila_de(info, filas)
        pegada = actual is not None and n - actual["paginas"][-1] <= 2
        if pegada and actual["fila"] and fila:
            junta = actual["fila"]["talentid"] == fila["talentid"]
        else:
            junta = pegada and ((c == "firmas" and actual["clases"][-1] == "carta") or es_misma_persona(actual, info))
        if junta:
            actual["paginas"].append(n)
            actual["fila"] = actual["fila"] or fila
        else:
            actual = {"paginas": [n], "clases": [], "nombres": [], "cedulas": [], "codigo": "", "correo": "", "fila": fila}
            personas.append(actual)
        actual["clases"].append(c)
        actual["nombres"] += nombres_de(info)
        actual["cedulas"] += cedulas_de(info)
        actual["codigo"] = actual["codigo"] or info.get("codigo", "")
        actual["correo"] = actual["correo"] or info.get("correo", "")
    return _unir_vecinos(personas), filas


def _unir_vecinos(personas: list[dict]) -> list[dict]:
    """Formulario y carta de la misma persona que quedaron separados (sin fila del listado que los una)."""
    salida = []
    for p in personas:
        q = salida[-1] if salida else None
        if (q and p["paginas"][0] - q["paginas"][-1] <= 2 and not (q["fila"] and p["fila"] and q["fila"]["talentid"] != p["fila"]["talentid"])
                and not set(q["clases"]) & set(p["clases"])
                and any(SequenceMatcher(None, a, b).ratio() >= 0.7 for a in _palabras(" ".join(q["nombres"] + ([q["fila"]["nombre"]] if q["fila"] else [])))
                        for b in _palabras(" ".join(p["nombres"] + ([p["fila"]["nombre"]] if p["fila"] else []))))):
            q["paginas"] += p["paginas"]
            q["clases"] += p["clases"]
            q["nombres"] += p["nombres"]
            q["cedulas"] += p["cedulas"]
            q["codigo"] = q["codigo"] or p["codigo"]
            q["correo"] = q["correo"] or p["correo"]
            q["fila"] = q["fila"] or p["fila"]
            continue
        salida.append(p)
    return salida


def _votar(valores: list[str]) -> str:
    """El valor que más se repite (los parecidos cuentan juntos); a igualdad, el primero."""
    if not valores:
        return ""
    puntaje = [sum(1 if v == w else 0.6 if SequenceMatcher(None, v, w).ratio() >= 0.85 else 0 for w in valores) for v in valores]
    return valores[max(range(len(valores)), key=lambda i: (puntaje[i], -i))]


def resolver(persona: dict, filas: list[dict]) -> dict:
    """Identidad final de una persona: el listado impreso (si la hay) manda en nombre y N° de empleado."""
    nombre = max(persona["nombres"], key=len) if persona["nombres"] else ""
    cedula = _votar([c for c in persona["cedulas"] if 7 <= len(c) <= 8] or persona["cedulas"])
    codigo, fuente = persona["codigo"], "manuscrito"
    fila = persona.get("fila")
    if fila is None and filas:
        fila = fila_de({"codigo": codigo, "nombre": nombre}, filas)
    if fila:
        nombre, codigo, fuente = fila["nombre"], fila["codigo"], "listado impreso"
    elif codigo and len(codigo) > 6 and codigo.endswith(PAIS):
        codigo = codigo[:-len(PAIS)]
    return {"nombre": nombre, "cedula": formato_cedula("V-" + cedula) if cedula else "", "codigo": codigo,
            "correo": persona["correo"], "fuente": fuente, "talentid": fila["talentid"] if fila else ""}
