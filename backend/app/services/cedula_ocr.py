"""Lectura reforzada de cédulas laminadas (todo local, con Tesseract).

El fondo de seguridad del carnet ensucia el texto y el OCR de la página completa pierde nombres y fechas.
Como el diseño es fijo, se ubican los puntos de referencia (N° de cédula, APELLIDOS, NOMBRES, VENEZOLANO), se recorta
cada renglón, se limpia de varias maneras y se queda con la lectura en la que más versiones coinciden.
"""
import logging
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from difflib import SequenceMatcher

from PIL import Image, ImageFilter, ImageOps

from ..config import OCR_LANG

log = logging.getLogger("rrhh.cedula")
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZÑÁÉÍÓÚÜ"
RE_NUM = re.compile(r"^\D{0,2}\d{1,2}[.,]\d{3}[.,]\d{3}\D{0,2}$")


def recortar_carnet(im: Image.Image, ancho: int = 3000) -> Image.Image:
    """Si la cédula ocupa solo una parte de la hoja (mucho blanco alrededor), la recorta y la agranda.

    El OCR de la página completa no encuentra texto en una tarjeta pequeña con fondo de seguridad; recortada sí.
    """
    import numpy as np
    g = ImageOps.grayscale(im)
    tinta = np.asarray(g) < 235

    def tramo(v, hueco, u=0.25):
        """El tramo más largo con tinta, sin cortarlo por renglones claros de menos de `hueco` píxeles."""
        mejor, ini, fin = (0, 0, 0), None, None
        for i, x in enumerate(list(v) + [0] * (hueco + 1)):
            if x > u:
                ini = i if ini is None else ini
                fin = i
            elif ini is not None and i - fin > hueco:
                mejor, ini = max(mejor, (fin + 1 - ini, ini, fin + 1)), None
        return mejor

    alto, y0, y1 = tramo(tinta.mean(1), g.height // 25)
    if not alto:
        return g
    ancho_t, x0, x1 = tramo(tinta[y0:y1].mean(0), g.width // 25)
    if ancho_t < g.width * 0.2 or alto < g.height * 0.08 or ancho_t * alto > g.width * g.height * 0.7:
        return g  # no hay una tarjeta clara o ya ocupa casi toda la hoja
    m = max(20, alto // 25)
    c = g.crop((max(0, x0 - m), max(0, y0 - m), min(g.width, x1 + m), min(g.height, y1 + m)))
    f = max(1.0, ancho / max(c.width, c.height))
    return c.resize((int(c.width * f), int(c.height * f)), Image.LANCZOS) if f > 1 else c


def _parecido(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def _umbral(im, u):
    return im.point(lambda v: 255 if v > u else 0)


def _versiones(im: Image.Image) -> list[Image.Image]:
    g1, g2, g3 = (im.filter(ImageFilter.GaussianBlur(r)) for r in (1.2, 2, 3))
    return [im, g1, g2, _umbral(g1, 120), _umbral(g2, 110), _umbral(g2, 140), _umbral(g3, 125), ImageOps.autocontrast(g2, cutoff=5),
            im.filter(ImageFilter.MedianFilter(5))]


def _anclas(im: Image.Image) -> dict:
    """Posición (x0, y0, x1, y1) de los textos de referencia."""
    import pytesseract
    anclas: dict[str, tuple] = {}
    for v in (im.filter(ImageFilter.GaussianBlur(1.5)), im, _umbral(im, 120)):
        d = pytesseract.image_to_data(v, lang=OCR_LANG, config="--psm 11", output_type=pytesseract.Output.DICT)
        for t, x, y, w, h in zip(d["text"], d["left"], d["top"], d["width"], d["height"]):
            t = t.strip()
            caja, mayus = (x, y, x + w, y + h), re.sub(r"[^A-Z]", "", t.upper())
            if RE_NUM.match(t):
                anclas.setdefault("numero", caja)
            for nombre in ("APELLIDOS", "NOMBRES", "VENEZOLANO"):
                if len(mayus) >= 6 and _parecido(mayus, nombre) >= 0.8:
                    anclas.setdefault(nombre, caja)
        if len(anclas) == 4:
            break
    return anclas


def _leer(im: Image.Image, lista: str) -> list[tuple[str, float]]:
    """[(texto, confianza)] de un renglón, una por cada versión limpia."""
    import pytesseract
    im = im.resize((im.width * 2, im.height * 2), Image.LANCZOS)
    im = ImageOps.expand(im, 20, 255)
    def una(v):
        d = pytesseract.image_to_data(v, lang=OCR_LANG, config=f'--psm 7 -c "tessedit_char_whitelist={lista}"', output_type=pytesseract.Output.DICT)
        palabras = [(t.strip(), float(c)) for t, c in zip(d["text"], d["conf"]) if t.strip() and float(c) >= 0]
        return (" ".join(t for t, _ in palabras), sum(c for _, c in palabras) / len(palabras)) if palabras else None

    with ThreadPoolExecutor(4) as ex:
        return [r for r in ex.map(una, _versiones(im)) if r]


def _votar_nombre(lecturas: list[tuple[str, float]]) -> str:
    """La lectura que más se parece a las demás, pesando la confianza del OCR."""
    limpias = []
    for t, c in lecturas:
        t = " ".join(p for p in re.sub(rf"[^{LETRAS} ]", " ", t.upper()).split() if len(p) >= 3 or p in ("DE", "LA"))
        if len(t) >= 3:
            limpias.append((t, max(c, 5)))
    if not limpias:
        return ""
    mejor = max(limpias, key=lambda x: x[1] / 100 + sum(_parecido(x[0], o) * c for o, c in limpias) / sum(c for _, c in limpias) * 2)
    # si casi ninguna versión se parece, es ruido: mejor dejarlo vacío
    apoyo = sum(1 for o, _ in limpias if _parecido(o, mejor[0]) >= 0.75)
    return mejor[0] if apoyo >= 2 else ""


def _votar_fecha(lecturas: list[tuple[str, float]]) -> tuple[str, bool]:
    """(fecha, segura). Se vota dígito por dígito: el OCR suele confundir solo uno (2 por 9, 1 por 4)."""
    ds = []
    for t, _ in lecturas:
        m = re.search(r"(?<!\d)(\d{2})[-/ .]{1,2}(\d{2})[-/ .]{1,2}((?:19|20)\d{2}|\d{2})(?!\d)", t)
        if m and 1 <= int(m.group(1)) <= 31 and 1 <= int(m.group(2)) <= 12:
            a = m.group(3)
            if len(a) == 2:  # cédulas viejas: 23-10-64
                a = ("20" if int(a) <= date.today().year % 100 - 16 else "19") + a
            ds.append(m.group(1) + m.group(2) + a)
    if not ds:
        return "", False
    conteo = [Counter(d[k] for d in ds).most_common(1)[0] for k in range(8)]
    f = "".join(x for x, _ in conteo)
    try:
        valor = date(int(f[4:]), int(f[2:4]), int(f[:2]))
    except ValueError:
        return "", False
    if not date(1920, 1, 1) <= valor <= date.today():
        return "", False
    return valor.strftime("%d/%m/%Y"), len(ds) >= 3 and min(n for _, n in conteo) / len(ds) >= 0.75


def leer(im: Image.Image) -> dict:
    """im: página a 400 ppp. → {"nombres", "apellidos", "nacimiento", "nacimiento_segura"} (vacío lo que no se pudo leer)."""
    recorte = recortar_carnet(im)
    r = _leer_carnet(recorte)
    if not (r["nombres"] or r["apellidos"]) and recorte.size != im.size:
        r = _leer_carnet(ImageOps.grayscale(im))  # el recorte no sirvió: con la hoja entera
    return r


def _leer_carnet(im: Image.Image) -> dict:
    a = _anclas(im)
    vacio = {"nombres": "", "apellidos": "", "nacimiento": "", "nacimiento_segura": False}
    if "numero" not in a or not ("VENEZOLANO" in a or "APELLIDOS" in a):
        return vacio
    cx = lambda c: (c[0] + c[2]) / 2
    cy = lambda c: (c[1] + c[3]) / 2
    xn, yn = cx(a["numero"]), cy(a["numero"])
    # alto = distancia del N° a "VENEZOLANO": la unidad de medida del carnet
    alto = cy(a["VENEZOLANO"]) - yn if "VENEZOLANO" in a else (cy(a["APELLIDOS"]) - yn) / 0.095
    if not 60 <= alto <= im.height:
        return vacio

    def renglon(yc, x0, x1, medio=0.055):
        return im.crop((max(0, int(x0)), max(0, int(yc - medio * alto)), min(im.width, int(x1)), min(im.height, int(yc + medio * alto))))

    fin_etiqueta = max([a[k][2] for k in ("APELLIDOS", "NOMBRES") if k in a] or [xn - 0.75 * alto])
    ya = cy(a["APELLIDOS"]) if "APELLIDOS" in a else yn + 0.095 * alto
    yo = cy(a["NOMBRES"]) if "NOMBRES" in a else yn + 0.195 * alto
    x0, x1 = fin_etiqueta + 0.01 * alto, xn + 0.5 * alto
    yf, xa, xb = yn + 0.525 * alto, xn - 0.55 * alto, xn - 0.04 * alto
    nac, segura = _votar_fecha([r for m in (0.035, 0.045, 0.055, 0.065) for r in _leer(renglon(yf, xa, xb, m), "0123456789/")])
    return {"apellidos": _votar_nombre(_leer(renglon(ya, x0, x1), LETRAS + " ")), "nombres": _votar_nombre(_leer(renglon(yo, x0, x1), LETRAS + " ")),
            "nacimiento": nac, "nacimiento_segura": segura}


def mejor_giro(im: Image.Image) -> dict | None:
    """Busca un carnet en las cuatro posiciones de la página (im a 400 ppp). La palabra VENEZOLANO es su señal más firme."""
    recorte = recortar_carnet(im)
    r = _mejor_giro(recorte)
    if (not r or not r["numero"]) and recorte.size != im.size:
        r2 = _mejor_giro(ImageOps.grayscale(im))  # el recorte no sirvió: con la hoja entera
        if r2 and (not r or r2["numero"]):
            r = r2
    return r


def _mejor_giro(im: Image.Image) -> dict | None:
    import pytesseract
    chica = im.resize((im.width * 3 // 4, im.height * 3 // 4), Image.LANCZOS)

    def senal(caso):
        g, v = caso
        texto = pytesseract.image_to_string(v.rotate(-g, expand=True, fillcolor=255) if g else v, lang=OCR_LANG, config="--psm 11")
        palabras = re.findall(r"[A-Z]{7,}", texto.upper())
        nota = max([_parecido(p, "VENEZOLANO") for p in palabras] + [0])
        if nota < 0.77 and re.search(r"CEDULA|IDENTIDAD", texto.upper()) and re.search(r"\d{1,2}[.,]\d{3}[.,]\d{3}", texto):
            nota = 0.77  # sin "VENEZOLANO" legible, pero dice CÉDULA DE IDENTIDAD y trae un número
        return nota, g, texto

    with ThreadPoolExecutor(4) as hilos:
        for v in (chica.filter(ImageFilter.GaussianBlur(1.1)), chica):
            nota, g, texto = max(hilos.map(senal, [(g, v) for g in (0, 90, 270, 180)]), key=lambda x: x[0])
            if nota >= 0.77:
                break
    if nota < 0.77:
        return None
    v = im.rotate(-g, expand=True, fillcolor=255) if g else im
    a, numero = _anclas(v), ""
    if "numero" in a:
        x0, y0, x1, y1 = a["numero"]
        alto = y1 - y0
        crudos = [re.sub(r"\D", "", r) for r, _ in _leer(v.crop((x0 - alto // 2, y0 - alto // 3, x1 + alto // 2, y1 + alto // 3)), "0123456789.V-")]
        crudos = [r for r in crudos if 7 <= len(r) <= 8]
        if crudos:
            r, n = Counter(crudos).most_common(1)[0]
            numero = "V-" + f"{int(r):,}".replace(",", ".") if n >= max(2, len(crudos) / 2) else ""
    return {"giro": g, "texto": texto, "numero": numero}
