"""Lee la tabla de personas de la planilla del seguro de vida, casilla por casilla (todo local, con Tesseract).

El OCR de la página completa se salta renglones o mezcla columnas. Aquí se ubica la columna "Fecha de Nacimiento", se
detectan las líneas impresas de la tabla, se recorta cada casilla y se lee por separado. Sirve para cualquier cantidad de filas.
"""
import re
from collections import Counter

from PIL import Image, ImageChops, ImageFilter, ImageOps

from ..config import OCR_LANG
from .cedula_ocr import _leer, _parecido, _votar_fecha, _votar_nombre
from .clasificador import normalizar

PPP = 300
PARENTESCOS = ["Cónyuge", "Esposo", "Esposa", "Concubino", "Concubina", "Hijo", "Hija", "Madre", "Padre", "Hermano", "Hermana",
               "Sobrino", "Sobrina", "Nieto", "Nieta", "Abuelo", "Abuela", "Tío", "Tía", "Suegro", "Suegra", "Amigo", "Amiga", "Otro"]
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZÑÁÉÍÓÚÜabcdefghijklmnopqrstuvwxyzñáéíóúü"


def _sin_lineas(im: Image.Image) -> Image.Image:
    """Borra las líneas largas de la tabla: con ellas el OCR a veces se salta los encabezados."""
    w, h = im.size
    mascara = Image.new("L", im.size, 0)
    for chica in ((max(1, w // 120), h), (w, max(1, h // 100))):  # tramos de 120 px de ancho o 100 px de alto
        tramos = im.resize(chica, Image.BOX).point(lambda v: 255 if v < 40 else 0)
        mascara = ImageChops.lighter(mascara, tramos.resize(im.size, Image.NEAREST))
    mascara = mascara.filter(ImageFilter.MaxFilter(5))
    return Image.composite(Image.new("L", im.size, 255), im, mascara)


def _palabras(im: Image.Image) -> list[tuple]:
    """[(texto normalizado, x0, y0, x1, y1)] uniendo varias pasadas del OCR."""
    import pytesseract
    salida = []
    limpia = _sin_lineas(im)
    for imagen, psm in ((im, 6), (limpia, 6), (limpia, 11)):
        d = pytesseract.image_to_data(imagen, lang=OCR_LANG, config=f"--psm {psm}", output_type=pytesseract.Output.DICT)
        salida += [(normalizar(t), x, y, x + w, y + h) for t, x, y, w, h in zip(d["text"], d["left"], d["top"], d["width"], d["height"])
                   if t.strip() and h < 120]
    return salida


def _oscuros(perfil: list[int], umbral: int) -> list[int]:
    """Centros de los tramos oscuros (líneas) de un perfil de grises."""
    lineas, ini = [], None
    for i, v in enumerate(perfil + [255]):
        if v < umbral and ini is None:
            ini = i
        elif v >= umbral and ini is not None:
            if i - ini <= 24:
                lineas.append((ini + i - 1) // 2)
            ini = None
    return lineas


def _horizontales(im, x0, x1, y0, y1) -> list[int]:
    """Líneas horizontales en una franja angosta (así la inclinación del escaneo no las borra)."""
    caja = im.crop((x0, y0, x1, y1))
    perfil = list(caja.resize((1, caja.height), Image.BOX).tobytes())
    # dos líneas no pueden estar tan juntas: si pasa, una es un trazo de letra y se queda la más oscura
    lineas: list[int] = []
    for y in _oscuros(perfil, 120):
        if lineas and y - lineas[-1] < 36:
            if min(perfil[max(0, y - 2):y + 3]) < min(perfil[max(0, lineas[-1] - 2):lineas[-1] + 3]):
                lineas[-1] = y
        else:
            lineas.append(y)
    return [y0 + y for y in lineas]


def _verticales(im, x0, x1, y0, y1, umbral=100) -> list[int]:
    caja = im.crop((x0, y0, x1, y1))
    perfil = list(caja.resize((caja.width, 1), Image.BOX).tobytes())
    return [x0 + x for x in _oscuros(perfil, umbral)]


def _con_tinta(im) -> bool:
    im = im.crop((8, 8, max(9, im.width - 8), max(9, im.height - 8))).filter(ImageFilter.MedianFilter(3))
    h = im.histogram()
    return sum(h[:130]) / max(1, im.width * im.height) > 0.004


def _votar_digitos(lecturas, largos) -> str:
    ds = [d for d in (re.sub(r"\D", "", t) for t, _ in lecturas) if len(d) in largos]
    if not ds:
        return ""
    n = Counter(len(d) for d in ds).most_common(1)[0][0]
    ds = [d for d in ds if len(d) == n]
    return "".join(Counter(d[k] for d in ds).most_common(1)[0][0] for k in range(n))


def _parentesco(lecturas) -> str:
    votos: Counter = Counter()
    for t, c in lecturas:
        t = re.sub(r"[^a-z]", "", normalizar(t))
        if len(t) >= 2:
            mejor = max(PARENTESCOS, key=lambda p: _parecido(t, normalizar(p)))
            if _parecido(t, normalizar(mejor)) >= 0.7:
                votos[mejor] += max(c, 5)
    return votos.most_common(1)[0][0] if votos else ""


def _casilla(im, x0, y0, x1, y1):
    m = 7  # sin las líneas del borde
    return im.crop((x0 + m, y0 + m, x1 - m, y1 - m))


def _nombre(im) -> str:
    """El nombre puede ocupar dos renglones dentro de la casilla."""
    filas = list(im.filter(ImageFilter.MedianFilter(3)).resize((1, im.height), Image.BOX).tobytes())
    tramos, ini = [], None
    for i, v in enumerate(filas + [255]):
        if v < 246 and ini is None:
            ini = i
        elif v >= 246 and ini is not None:
            if i - ini >= 16:
                tramos.append((ini, i))
            ini = None
    if not tramos or len(tramos) > 3:
        tramos = [(0, im.height)]
    partes = [_votar_nombre(_leer(im.crop((0, max(0, a - 6), im.width, min(im.height, b + 6))), LETRAS + " ")) for a, b in tramos]
    return " ".join(p for p in partes if p)


def leer(im: Image.Image) -> dict | None:
    """im: página a 300 ppp. → {"seccion": "beneficiarios"|"familiares", "filas": [...]} o None si no hay tabla."""
    im = ImageOps.grayscale(im)
    ps = _palabras(im)
    nac = [p for p in ps if _parecido(re.sub(r"[^a-z]", "", p[0]), "nacimiento") >= 0.85]
    par = [p for p in ps if _parecido(re.sub(r"[^a-z]", "", p[0]), "parentesco") >= 0.8 or p[0].startswith("apellidos")]
    if not nac:
        return None
    _, nx0, ny0, nx1, ny1 = max(nac, key=lambda p: p[2])  # la de más abajo: arriba está la del titular
    # tiene que ser encabezado de tabla: "Parentesco", "Apellidos…" o "Beneficiario(s)" a su altura
    cerca = [p for p in ps if ny0 - 210 <= p[2] <= ny1 + 60]
    es_benef = any(p[0].startswith("beneficiari") for p in cerca)
    if not es_benef and not any(p in cerca for p in par):
        return None

    cx0, cx1 = nx0 + 10, nx1 - 10
    ys = _horizontales(im, cx0, cx1, ny0 - 30, min(im.height, ny1 + 1300))
    ys = [y for y in ys if y > ny1 - 5]
    filas_y = []
    for a, b in zip(ys, ys[1:]):
        if not 36 <= b - a <= 190:
            if filas_y:
                break
            continue
        filas_y.append((a, b))
    if not filas_y:
        # sin líneas legibles: una banda por cada fecha encontrada en la columna
        fechas = sorted({round(p[2] / 30): p for p in ps if p[2] > ny1 and p[1] >= nx0 - 60 and re.match(r"\d{1,2}[/\-.:]\d{1,2}[/\-.:]\d{4}", p[0])}.values(), key=lambda p: p[2])
        filas_y = [(p[2] - 18, p[4] + 18) for p in fechas]

    if not filas_y:
        return None
    # Columnas: con varias filas a la vez (incluidas las vacías) las letras no se confunden con líneas
    izq, der = max(0, nx0 - 1180), min(im.width, nx1 + 720)
    xs = _verticales(im, izq, der, filas_y[0][0] + 5, filas_y[min(3, len(filas_y) - 1)][1] - 5)
    if len(xs) < 4:
        xs = _verticales(im, izq, der, filas_y[0][0] + 5, filas_y[0][1] - 5, 75)

    def linea(desde, hasta, defecto, ultima=False):
        hay = [x for x in xs if desde <= x <= hasta]
        return (hay[-1] if ultima else hay[0]) if hay else defecto

    x_fecha0 = linea(nx0 - 140, nx0 + 4, nx0 - 32, True)
    x_fecha1 = linea(nx1 - 4, nx1 + 140, nx1 + 29)
    x_par0 = linea(x_fecha0 - 460, x_fecha0 - 200, x_fecha0 - 327, True)
    x_nom0 = linea(x_par0 - 1000, x_par0 - 450, max(0, x_par0 - 710), True)
    x_ci1 = linea(x_fecha1 + 200, x_fecha1 + 460, x_fecha1 + 325)
    x_fin = linea(x_ci1 + 140, x_ci1 + 440, min(im.width, x_ci1 + 280))
    con_lineas = any(nx0 - 140 <= x <= nx0 + 4 for x in xs)

    salida = []
    for a, b in filas_y:
        if con_lineas:  # fuera de la tabla ya no está la línea de la columna
            franja = im.crop((x_fecha0 - 14, a + 6, x_fecha0 + 15, b - 6))
            if min(franja.resize((franja.width, 1), Image.BOX).tobytes()) > 140:
                break
        c_nom, c_par, c_fec, c_ci, c_pct = (_casilla(im, x0, a, x1, b) for x0, x1 in
                                           ((x_nom0, x_par0), (x_par0, x_fecha0), (x_fecha0, x_fecha1), (x_fecha1, x_ci1), (x_ci1, x_fin)))
        if not (_con_tinta(c_nom) or _con_tinta(c_fec)):
            continue
        nombre = _nombre(c_nom)
        fecha, segura = _votar_fecha([(re.sub(r"\s*[-.:_/]\s*", "/", t), c) for t, c in _leer(c_fec, "0123456789/-.")])
        ci = _votar_digitos(_leer(c_ci, "0123456789."), (6, 7, 8)) if _con_tinta(c_ci) else ""
        pct = ""
        if es_benef and _con_tinta(c_pct):
            m = re.search(r"\b(100|[1-9]?\d)(?:[.,]\d+)?\s*%?", next((t for t, c in sorted(_leer(c_pct, "0123456789%., "), key=lambda x: -x[1])), ""))
            pct = m.group(1) if m else ""
        if not nombre and not fecha and not ci:
            continue
        salida.append({"nombre": nombre, "parentesco": _parentesco(_leer(c_par, LETRAS)) if _con_tinta(c_par) else "",
                       "nacimiento": fecha, "nacimiento_segura": segura, "cedula": ci, "porcentaje": pct})
    return {"seccion": "beneficiarios" if es_benef else "familiares", "filas": salida} if salida else None
