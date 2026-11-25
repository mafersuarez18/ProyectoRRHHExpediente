"""Clasificación por "huellas" (palabras clave) + extracción simple de datos.

Reglas:
1. Cada página se compara con las palabras clave de cada tipo de documento activo.
2. Gana el tipo con más coincidencias. La confianza depende de cuántas coincidieron.
3. Una página sin coincidencias se considera continuación del documento anterior
   (si ese documento aún no llegó a su número máximo de páginas). Si no, queda
   como "página no reconocida" para que una persona elija el tipo.
4. Si la página coincide con el mismo tipo que la anterior pero el documento ya
   tiene el máximo de páginas, empieza un documento nuevo (p. ej. dos partidas seguidas).

Todo corre en el servidor local; no se envía nada a servicios externos.
"""
import re
import unicodedata
from difflib import SequenceMatcher

MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
         "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
RE_CEDULA = re.compile(r"\b([VE])\s*[-.]?\s*(\d{1,2})\.?(\d{3})\.?(\d{3})\b", re.I)
RE_FECHA = re.compile(r"\b(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{4})\b")
RE_FECHA_TXT = re.compile(r"\b(\d{1,2})\s+de\s+(" + "|".join(MESES) + r")\s+(?:de|del)\s+(\d{4})\b", re.I)


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto or "")
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t.lower()).strip()


def max_paginas(paginas: str) -> int:
    numeros = [int(n) for n in re.findall(r"\d+", paginas or "")]
    return max(numeros) if numeros else 99


def puntuar(texto: str, tipos: list[dict]) -> list[tuple[dict, list[str]]]:
    """[(tipo, palabras_encontradas)] ordenado de mayor a menor coincidencia."""
    norm = normalizar(texto)
    res = []
    for t in tipos:
        hallados = [k for k in t["palabras_clave"] if k.strip() and normalizar(k) in norm]
        if hallados:
            res.append((t, hallados))
    res.sort(key=lambda x: (len(x[1]), len(x[1]) / max(1, len(x[0]["palabras_clave"]))), reverse=True)
    return res


def confianza(encontradas: int, total: int) -> int:
    if encontradas <= 0:
        return 0
    return round(50 + 45 * min(1.0, encontradas / max(1, min(3, total))))


# ---------------- Extracción de datos ----------------

def _fmt_cedula(m: re.Match) -> str:
    return f"{m.group(1).upper()}-{m.group(2)}.{m.group(3)}.{m.group(4)}"


def cedulas(texto: str) -> list[str]:
    vistas = []
    for m in RE_CEDULA.finditer(texto):
        c = _fmt_cedula(m)
        if c not in vistas:
            vistas.append(c)
    return vistas


def fechas(texto: str) -> list[tuple[int, str]]:
    """[(posición, 'dd/mm/aaaa')]"""
    out = []
    for m in RE_FECHA.finditer(texto):
        d, mes, a = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= d <= 31 and 1 <= mes <= 12 and 1900 <= a <= 2100:
            out.append((m.start(), f"{d:02d}/{mes:02d}/{a}"))
    for m in RE_FECHA_TXT.finditer(texto):
        out.append((m.start(), f"{int(m.group(1)):02d}/{MESES[m.group(2).lower()]:02d}/{m.group(3)}"))
    return sorted(out)


def _por_etiqueta(texto: str, campo: str) -> str:
    """Busca líneas tipo 'Campo: valor'."""
    objetivo = normalizar(campo)
    for linea in texto.splitlines():
        if ":" in linea and objetivo in normalizar(linea.split(":", 1)[0]):
            return linea.split(":", 1)[1].strip()
    return ""


def extraer_campo(texto: str, campo: str, cedula_empleado: str = "") -> str:
    nc = normalizar(campo)
    valor = _por_etiqueta(texto, campo)
    if "cedula" in nc:
        cs = cedulas(valor) or cedulas(texto)
        if "conyuge" in nc or "hijo" in nc:
            cs = [c for c in cs if c != cedula_empleado]
        elif cedula_empleado in cs:
            return cedula_empleado
        return cs[0] if cs else ""
    if "fecha" in nc:
        fs = fechas(valor) or fechas(texto)
        if not fs:
            return ""
        if "nacimiento" in nc:
            norm = normalizar(texto)
            ancla = norm.find("naci")
            if ancla >= 0:
                return min(fs, key=lambda f: abs(f[0] - ancla))[1]
        return fs[0][1]
    if "tipo de contrato" in nc and not valor:
        m = re.search(r"\btipo\s*([ab])\b", normalizar(texto))
        return f"Tipo {m.group(1).upper()}" if m else ""
    return valor[:160]


def extraer_datos(texto: str, campos: list[str], cedula_empleado: str = "") -> list[list[str]]:
    return [[c, extraer_campo(texto, c, cedula_empleado)] for c in campos]


def similitud(a: str, b: str) -> float:
    return SequenceMatcher(None, normalizar(a), normalizar(b)).ratio()


# ---------------- Agrupación de páginas ----------------

def clasificar(paginas: list[dict], tipos: list[dict], cedula_empleado: str = "") -> list[dict]:
    """paginas: [{n, texto, etiqueta}] → grupos propuestos (documentos)."""
    grupos: list[dict] = []
    actual = None
    for p in paginas:
        ranking = puntuar(p["texto"], tipos)
        if ranking:
            tipo, hallados = ranking[0]
            conf = confianza(len(hallados), len(tipo["palabras_clave"]))
            nota = ""
            if len(ranking) > 1 and len(ranking[1][1]) == len(hallados):
                conf = max(40, conf - 20)
                nota = f"También coincide con «{ranking[1][0]['nombre']}». Verificar tipo."
            continuar = (actual and actual["tipo"] == tipo["key"]
                         and len(actual["pages"]) < max_paginas(tipo["paginas"]))
            if continuar:
                actual["pages"].append(p["n"])
                actual["_texto"] += "\n" + p["texto"]
                continue
            actual = {"tipo": tipo["key"], "pages": [p["n"]], "conf": conf, "nota": nota,
                      "palabras": hallados, "_texto": p["texto"]}
            grupos.append(actual)
        else:
            if actual and actual["tipo"] and len(actual["pages"]) < max_paginas(
                    next(t["paginas"] for t in tipos if t["key"] == actual["tipo"])):
                actual["pages"].append(p["n"])  # continuación del documento anterior
                actual["_texto"] += "\n" + p["texto"]
                continue
            sin_texto = len(p["texto"].strip()) < 25
            actual = {"tipo": None, "pages": [p["n"]], "conf": 0 if sin_texto else 25, "palabras": [],
                      "nota": "La página no tiene texto legible (¿falta OCR?)." if sin_texto
                      else "No coincide con ningún tipo de documento. Elegir tipo o descartar.",
                      "_texto": p["texto"]}
            grupos.append(actual)
            actual = None  # una página desconocida no se encadena con la siguiente

    por_key = {t["key"]: t for t in tipos}
    salida = []
    for i, g in enumerate(grupos, 1):
        tipo = por_key.get(g["tipo"])
        campos = extraer_datos(g["_texto"], tipo["campos"], cedula_empleado) if tipo else []
        vacios = [c for c, v in campos if not v]
        if vacios and g["conf"] >= 90:
            g["conf"] = 85
        if vacios and not g["nota"]:
            g["nota"] = "No se pudo leer: " + ", ".join(vacios) + "."
        salida.append({
            "id": f"g{i}", "tipo": g["tipo"], "label": tipo["nombre"] if tipo else "Página no reconocida",
            "pages": g["pages"], "conf": g["conf"], "fields": campos, "nota": g["nota"],
            "palabras": g["palabras"], "hijo": bool(tipo and tipo["regla"] == "por_hijo"),
        })
    return salida
