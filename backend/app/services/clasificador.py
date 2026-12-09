"""Clasificación por "huellas" (palabras clave) + extracción simple de datos.

Reglas:
1. Cada página se compara con las palabras clave de cada tipo de documento activo.
2. Gana el tipo con más coincidencias. La confianza depende de cuántas coincidieron.
3. Una página sin coincidencias se considera continuación del documento anterior
   (si ese documento aún no llegó a su número máximo de páginas). Si no, queda
   como "página no reconocida" para que una persona elija el tipo.
   También es continuación si solo menciona de pasada otro documento (una sola palabra clave,
   lejos del encabezado): en un contrato es normal que se nombre la cédula o el seguro.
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
RE_FECHA_TXT = re.compile(r"\b(\d{1,2})\s+(?:de\s+)?(" + "|".join(MESES) + r")\s+(?:de|del)\s+(\d{4})\b", re.I)

RE_FECHA_DIAS = re.compile(r"\b(\d{1,2})\s+d[ií]as?\s+del\s+mes\s+de\s+(" + "|".join(MESES) + r")\s+(?:de|del)\s+(\d{4})\b", re.I)
MAX_CHARS_CEDULA = 600
TITULO = 160  # el título propiamente dicho, después del membrete
HOJA_LLENA, HOJA_SUELTA = 500, 150  # letras por página
ENCABEZADO = 300  # caracteres del comienzo de la página donde suele estar el título


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto or "")
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t.lower()).strip()


def max_paginas(paginas: str) -> int:
    numeros = [int(n) for n in re.findall(r"\d+", paginas or "")]
    return max(numeros) if numeros else 99


def _posicion(norm: str, clave: str) -> int:
    """Dónde está la palabra clave COMPLETA ("nació" no está en "nacional"). -1 si no está."""
    k = normalizar(clave)
    m = re.search(rf"(?<!\w){re.escape(k)}(?!\w)", norm)
    if m:
        return m.start()
    # En el título se acepta alguna letra mal leída por el OCR ("NOTIFICACIÓN DE RIESG0S")
    n = len(k.split())
    if n >= 3 and len(k) >= 20:  # las cortas se confunden ("centro de trabajo" / "contrato de trabajo")
        palabras = norm[:ENCABEZADO].split(" ")
        for i in range(len(palabras) - n + 1):
            parte = palabras[i:i + n]
            sm = SequenceMatcher(None, " ".join(parte), k, autojunk=False)
            if sm.real_quick_ratio() < 0.88 or sm.quick_ratio() < 0.88:  # cotas rápidas: descarta casi todo sin el cálculo lento
                continue
            if sm.ratio() >= 0.88 and all(SequenceMatcher(None, a, b).ratio() >= 0.6 for a, b in zip(parte, k.split())):
                return len(" ".join(palabras[:i])) + (1 if i else 0)
    return -1


def parece_cedula(texto: str) -> bool:
    """Cédula laminada escaneada: muy poco texto, un número de cédula y las etiquetas propias del carnet."""
    norm = normalizar(texto)
    return (len(norm) <= 400 and len(cedulas(texto)) == 1
            and sum(p in norm for p in ("venezolan", "apellidos", "nombres", "vencimiento", "expedicion", "nacimiento")) >= 2)


def en_titulo(texto: str, hallados: list[str]) -> bool:
    norm = normalizar(texto)
    return any(len(k.split()) >= 3 and 0 <= _posicion(norm, k) < TITULO for k in hallados)


def puntuar(texto: str, tipos: list[dict]) -> list[tuple[dict, list[str]]]:
    """[(tipo, palabras_encontradas)]: primero el que está en el título de la página; después, el de más coincidencias."""
    norm = normalizar(texto)
    res = []
    for t in tipos:
        if t["key"] == "cedula" and len(norm) > MAX_CHARS_CEDULA:
            continue  # "cédula de identidad" aparece como casilla o mención en casi cualquier planilla
        hallados = [k for k in t["palabras_clave"] if k.strip() and _posicion(norm, k) >= 0]
        if hallados:
            res.append((t, hallados))
    res.sort(key=lambda x: (en_titulo(texto, x[1]), len(x[1]), len(x[1]) / max(1, len(x[0]["palabras_clave"]))), reverse=True)
    return res


def confianza(encontradas: int, total: int) -> int:
    if encontradas <= 0:
        return 0
    return round(50 + 45 * min(1.0, encontradas / max(1, min(3, total))))


# ---------------- Extracción de datos ----------------

def _fmt_cedula(m: re.Match) -> str:
    return f"{m.group(1).upper()}-{m.group(2)}.{m.group(3)}.{m.group(4)}"


def formato_cedula(valor: str) -> str:
    """'v12345678' → 'V-12.345.678'. Si no parece una cédula, la devuelve igual (en mayúsculas)."""
    v = (valor or "").strip().upper()
    m = RE_CEDULA.fullmatch(v)
    if m:
        return _fmt_cedula(m)
    # Escrita de cualquier forma: "10156639", "10.156.639", "v 10 156 639", "C.I. V-10156639", "e-81234567"…
    suelta = re.sub(r"^(C\.?\s*I\.?|CI|C[EÉ]DULA)\s*(DE\s+IDENTIDAD)?\s*(N[º°O.]*)?\s*[:#]?\s*", "", v)
    suelta = re.sub(r"[\s.,\-_/]", "", suelta)
    m = re.fullmatch(r"([VE]?)0*(\d{6,9})", suelta)
    if not m:
        return v
    return f"{m.group(1) or 'V'}-{int(m.group(2)):,}".replace(",", ".")  # sin letra = venezolano (V)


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
    for m in RE_FECHA_DIAS.finditer(texto):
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
    if nc in ("ano", "año"):  # bonos: solo el año (de "Año: 2019" o de la fecha del recibo)
        fs = fechas(valor) or ([] if re.search(r"\b(19[5-9]\d|20\d\d)\b", valor) else fechas(texto))
        if fs:
            return fs[0][1][-4:]
        m = re.search(r"\b(19[5-9]\d|20\d\d)\b", valor)
        return m.group(1) if m else ""
    if "fecha" in nc and nc.endswith(" fin"):  # solo si viene con su etiqueta; lo demás lo calcula el autollenado
        return fechas(valor)[0][1] if fechas(valor) else ""
    if "fecha" in nc and ("inicio" in nc or "ingreso" in nc):
        # Nada de tomar la primera fecha que aparezca: en un contrato suele ser la del registro mercantil
        if fechas(valor):
            return fechas(valor)[0][1]
        m = re.search(r"(?:a partir del?|desde el|inici\w+ (?:el|en fecha)|ingres\w+ (?:el|en fecha))\b", texto, re.I)
        fs = fechas(texto[m.end():m.end() + 80]) if m else []
        return fs[0][1] if fs else ""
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


# Datos que se leen por dentro (para reconocer al hijo o al cónyuge) pero no se piden en pantalla:
# de los hijos solo interesan nombre y fecha de nacimiento; del cónyuge, solo el nombre; del contrato, el tipo y las fechas.
NO_SE_PIDEN = {"Cédula del hijo", "Cédula del cónyuge"}


def no_se_pide(tipo: str | None, campo: str) -> bool:
    return campo in NO_SE_PIDEN or (tipo == "matrimonio" and campo == "Fecha") or (tipo == "contrato" and campo == "Cargo")


def extraer_datos(texto: str, campos: list[str], cedula_empleado: str = "") -> list[list[str]]:
    return [[c, extraer_campo(texto, c, cedula_empleado)] for c in campos]


def similitud(a: str, b: str) -> float:
    return SequenceMatcher(None, normalizar(a), normalizar(b)).ratio()


# ---------------- Agrupación de páginas ----------------

def clasificar(paginas: list[dict], tipos: list[dict], cedula_empleado: str = "") -> list[dict]:
    """paginas: [{n, texto, etiqueta}] → grupos propuestos (documentos)."""
    grupos: list[dict] = []
    actual = None
    tras_blanco = False
    for p in paginas:
        if p.get("en_blanco"):
            # reverso vacío de un escaneo por las dos caras: se aparta (luego se descarta solo) sin cortar el
            # documento que venía, así la hoja siguiente sigue siendo parte de él (contrato en págs. 1, 3 y 4)
            grupos.append({"tipo": None, "pages": [p["n"]], "conf": 0, "palabras": [], "nota": "", "_texto": ""})
            tras_blanco = True
            continue
        despues_de_blanco, tras_blanco = tras_blanco, False
        ranking = puntuar(p["texto"], tipos)
        carnet = next((t for t in tipos if t["key"] == "cedula"), None)
        if carnet and p.get("es_cedula"):
            numero = p.get("numero", "")
            g = {"tipo": "cedula" if numero else None, "pages": [p["n"]], "conf": 60 if numero else 25, "palabras": ["formato de cédula"], "_texto": p["texto"],
                 "nota": "" if numero else "Es una cédula, pero no se lee bien el número. Elija de quién es: empleado, cónyuge o hijo(a)."}
            grupos.append(g)
            actual = None
            continue
        if carnet and parece_cedula(p["texto"]) and (not ranking or len(ranking[0][1]) == 1):
            hallados = next((h for t, h in ranking if t["key"] == "cedula"), ["formato de cédula"])
            actual = {"tipo": "cedula", "pages": [p["n"]], "conf": 75, "nota": "", "palabras": hallados, "_texto": p["texto"]}
            grupos.append(actual)
            continue
        if ranking and actual and actual["tipo"] and ranking[0][0]["key"] != actual["tipo"]:
            abierto = len(actual["pages"]) < max_paginas(next(t["paginas"] for t in tipos if t["key"] == actual["tipo"]))
            norm = normalizar(p["texto"])
            if abierto and len(ranking[0][1]) == 1 and _posicion(norm, ranking[0][1][0]) > ENCABEZADO:
                ranking = []  # mención de pasada
        if ranking:
            tipo, hallados = ranking[0]
            conf = confianza(len(hallados), len(tipo["palabras_clave"]))
            nota = ""
            if len(ranking) > 1 and len(ranking[1][1]) == len(hallados) and not en_titulo(p["texto"], hallados):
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
            # una hoja casi vacía después de hojas llenas (un carnet, una foto) no es continuación: mejor que alguien diga qué es
            llenas = actual and len(actual["_texto"]) / len(actual["pages"]) >= HOJA_LLENA
            suelta = llenas and len(p["texto"].strip()) < HOJA_SUELTA
            # tras un reverso en blanco solo sigue el documento anterior si la hoja arranca a mitad de frase
            # ("que en la ejecución del presente contrato…"); si no, es otro papel (un correo, una nota)
            if despues_de_blanco and not re.match(r"[^A-Za-zÁÉÍÓÚÑáéíóúñ]*[a-záéíóúñ]", p["texto"]):
                suelta = True
            if not suelta and actual and actual["tipo"] and len(actual["pages"]) < max_paginas(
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
        vacios = [c for c, v in campos if not v and c not in ("Cargo", "Fecha de fin") and not no_se_pide(g["tipo"], c)]
        if vacios and g["conf"] >= 90:
            g["conf"] = 85
        if vacios and not g["nota"]:
            g["nota"] = "No se pudo leer: " + ", ".join(vacios) + "."
        salida.append({
            "id": f"g{i}", "tipo": g["tipo"], "label": tipo["nombre"] if tipo else "Cédula por identificar" if g["palabras"] == ["formato de cédula"] else "Página no reconocida",
            "pages": g["pages"], "conf": g["conf"], "fields": campos, "nota": g["nota"],
            "palabras": g["palabras"], "hijo": bool(tipo and tipo["regla"] == "por_hijo"),
        })
    return salida
