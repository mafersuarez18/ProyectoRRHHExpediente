"""¿De quién son estos PDF? Propone los datos del empleado a partir del texto leído.

Se usa cuando se sube un expediente sin elegir empleado. Solo propone: una persona
revisa los datos y decide si registra un empleado nuevo o usa uno que ya existe.
"""
import re
from collections import defaultdict
from datetime import datetime

from ..models import Empleado
from . import autollenado
from .clasificador import RE_CEDULA, cedulas, formato_cedula, normalizar, similitud

# En estos documentos la cédula que aparece suele ser la del empleado (en actas y partidas hay varias personas)
PESO = {"cedula": 3, "ivss": 3, "contrato": 3, "vida": 2, "riesgo": 2, "rutagrama": 2, "acciones": 2}
ET_NOMBRE = {"nombre", "nombre completo", "nombre y apellido", "nombres y apellidos", "apellidos y nombres", "asegurado",
             "asegurada", "trabajador", "trabajadora", "empleado", "nombre del trabajador", "nombre del empleado"}
ET_NUMERO = {"n empleado", "no empleado", "nro empleado", "numero empleado", "n de empleado", "nro de empleado",
             "numero de empleado", "codigo de empleado", "ficha", "employee id", "employee number", "employee serial"}
RE_CIUDADANO = re.compile(r"\bciudadan[oa]\s+([^,;:\d]{5,80}?)\s*[,;]", re.I)
# "por la otra, Fulana de Tal, quien es venezolana, mayor de edad…" (los nombres van con mayúscula inicial)
_PAL = r"[A-ZÁÉÍÓÚÜÑ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ'’-]+"
RE_PRESENTADO = re.compile(rf"({_PAL}(?:\s+(?:(?:de|del|la|las|los|y)\s+)*{_PAL}){{1,6}})\s*[,;.]*\s*"
                           r"(?:quien\s+es\s+)?(?:de\s+nacionalidad\s+)?(?:venezolan|extranjer|mayor\s+de\s+edad)")
RE_REPRESENTANTE = re.compile(r"representad[oa]\b[^.;]{0,60}$", re.I)
MENORES = {"de", "del", "la", "las", "los", "y"}


def _etiqueta(texto: str, nombres: set[str]) -> str:
    for linea in texto.splitlines():
        if ":" in linea:
            et, valor = linea.split(":", 1)
            et = re.sub(r"[^a-z ]", "", normalizar(et).replace("n°", "n").replace("nº", "n")).strip()
            if et in nombres and valor.strip():
                return valor.strip()
    return ""


def _linea_cedula(texto: str, campo: str) -> str:
    """Cédula laminada: 'APELLIDOS PEREZ RODRIGUEZ' (con o sin dos puntos)."""
    m = re.search(rf"^[ \t]*{campo}s?[ \t]*:?[ \t]+([^\d\n:]+?)[ \t]*$", texto.replace("\r", ""), re.I | re.M)
    valor = m.group(1).strip() if m else ""
    return "" if normalizar(valor).startswith("y ") else valor  # "Apellidos y nombres"


def nombre_en_cedula(texto: str) -> str:
    nom, ape = _linea_cedula(texto, "nombre"), _linea_cedula(texto, "apellido")
    return _limpiar_nombre(f"{nom} {ape}") if nom and ape else ""


def _limpio(valor: str) -> str:
    """El valor si parece texto de verdad; vacío si es ruido (casillas escritas a mano)."""
    v = re.sub(r"\s+", " ", valor).strip(" .,;:-|")[:120]
    return v if v and not re.search(r"[^\w\s.,&()/\-]|\d|_", v) and all(len(p) > 2 or p.lower() in MENORES | {"en", "a", "e", "&", "ti"} for p in re.split(r"[\s./]+", v) if p) else ""


def _limpiar_nombre(n: str) -> str:
    n = re.sub(r"\s+", " ", n).strip(" .,;:-")
    if len(n.split()) < 2 or re.search(r"\d", n):
        return ""
    if n.isupper():
        n = " ".join(p.lower() if p.lower() in MENORES else p.capitalize() for p in n.split())
    return n[:160]


def _antes_de_cedula(texto: str, ci: str) -> str:
    """Texto en una línea, hasta la cédula del empleado (sin lo que venga después, que habla de otra cosa)."""
    plano = re.sub(r"\s+", " ", texto)
    return plano[:next((m.start() for m in RE_CEDULA.finditer(plano) if formato_cedula(m.group(0)) == ci), len(plano))]


def _presentado(texto: str, ci: str) -> str:
    """El último nombrado antes de su cédula. Nunca quien firma en representación de la empresa."""
    antes = _antes_de_cedula(texto, ci)
    hallados = sorted((m.start(1), m.group(1)) for r in (RE_PRESENTADO, RE_CIUDADANO) for m in r.finditer(antes))
    for pos, n in reversed(hallados):
        n = _limpiar_nombre(re.sub(r"^(?:ciudadan[oa]|señora?)\s+", "", n, flags=re.I))
        if n and not RE_REPRESENTANTE.search(antes[:pos]):
            return n
    return ""


def _nombre(textos: list[str], ci: str) -> str:
    for t in textos:
        if nombre_en_cedula(t):
            return nombre_en_cedula(t)
        n = _limpiar_nombre(_etiqueta(t, ET_NOMBRE))
        if n:
            return n
        n = _presentado(t, ci)
        if n:
            return n
    return ""


def _iso(valor: str) -> str | None:
    try:
        return datetime.strptime((valor or "").strip(), "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None


CIVILES = {"solter": "Soltero(a)", "casad": "Casado(a)", "concub": "Concubino(a)", "divorc": "Divorciado(a)", "viud": "Viudo(a)"}


def _estado_civil(propias: list[dict], paginas: list[dict], tipo_de: dict, ci: str) -> str:
    """1) En el contrato, el más cercano antes de su cédula (antes puede estar el del representante).
    2) En las planillas, la palabra que sigue a "Estado civil", aunque haya otras etiquetas en medio. 3) El del carnet."""
    patron = "(" + "|".join(CIVILES) + r")\w{1,4}\b"
    for p in propias:
        vistos = re.findall(r"estado civil\W{0,3}" + patron, normalizar(_antes_de_cedula(p["texto"], ci)))
        if vistos:
            return CIVILES[vistos[-1]]
    for p in paginas:
        # la ventana corta en "beneficiario" o "conyuge": lo que sigue ya habla de otra persona
        if tipo_de.get(p["n"]) in ("vida", "ivss", "cedula", "rutagrama", "riesgo"):
            m = re.search(r"(?:estado|edo)\.? civil(?:(?!beneficiario|conyuge).){0,140}?\b" + patron, normalizar(p["texto"]))
            if m and (tipo_de.get(p["n"]) != "cedula" or p in propias):
                return CIVILES[m.group(1)]
    for p in propias:
        m = re.search(r"\b" + patron, normalizar(p["texto"])) if tipo_de.get(p["n"]) == "cedula" else None
        if m:
            return CIVILES[m.group(1)]
    return ""


def proponer(paginas: list[dict], grupos: list[dict]) -> dict:
    tipo_de = {n: g["tipo"] for g in grupos for n in g["pages"]}
    puntos: dict[str, int] = defaultdict(int)
    for p in paginas:
        for c in cedulas(p.get("texto", "")):
            puntos[c] += PESO.get(tipo_de.get(p["n"]), 1)
    orden = sorted(puntos, key=lambda c: -puntos[c])  # a igual puntaje, la que apareció primero
    ci = orden[0] if orden else ""

    # Primero las páginas donde está su cédula; entre ellas, la cédula laminada y el IVSS
    propias = [p for p in paginas if ci and ci in cedulas(p["texto"]) and tipo_de.get(p["n"]) not in ("hijos", "matrimonio")]
    propias.sort(key=lambda p: -PESO.get(tipo_de.get(p["n"]), 1))
    todas = "\n".join(p["texto"] for p in paginas if tipo_de.get(p["n"]) not in ("hijos", "matrimonio"))
    datos = {(g["tipo"], campo): v for g in reversed(grupos) for campo, v in g["fields"] if v}
    estado = _estado_civil(propias, paginas, tipo_de, ci)
    if not estado:
        acta = normalizar("\n".join(p["texto"] for p in paginas if tipo_de.get(p["n"]) == "matrimonio"))
        estado = "" if not acta else "Concubino(a)" if ("concubin" in acta or "union estable" in acta) else "Casado(a)"
    info = autollenado.reunir(paginas, grupos)
    carnet = next((p["carnet"] for p in propias if p.get("carnet") and p["carnet"].get("nombres") and p["carnet"].get("apellidos")), None)
    nombre = _nombre([p["texto"] for p in propias], ci)
    if carnet and (not nombre or autollenado.mismo_nombre(nombre, f"{carnet['nombres']} {carnet['apellidos']}") < 0.6):
        nombre = autollenado.titulo(f"{carnet['nombres']} {carnet['apellidos']}")  # el carnet manda si el contrato dice otra cosa
    numero = _etiqueta(todas, ET_NUMERO).split()
    return {
        "id": numero[0].strip(".,;")[:20] if numero else "",
        "nombre": nombre,
        "cedula": ci,
        "cargo": info["contrato"]["Cargo"] or _limpio(_etiqueta(todas, {"cargo", "puesto", "puesto de trabajo"})) or info["cargo_riesgos"] or info["ocupacion"],
        "area": _etiqueta(todas, {"area", "departamento", "gerencia"})[:120],
        "fecha_ingreso": _iso(datos.get(("contrato", "Fecha de inicio"))) or _iso(datos.get(("ivss", "Fecha de ingreso"))) or _iso(info["ingreso"]) or _iso(info["firma"]),
        "estado_civil": estado or "Sin indicar",  # nunca suponer uno
        "otras_cedulas": orden[1:6],
    }


def identificar(paginas: list[dict], grupos: list[dict], empleados: list[Empleado]) -> dict:
    """{propuesta, existente: id | None, parecidos: [id]}"""
    p = proponer(paginas, grupos)
    existente = next((e.id for e in empleados if p["cedula"] and formato_cedula(e.cedula) == p["cedula"]), None)
    parecidos = [e.id for e in empleados if e.id != existente and (
        (p["id"] and normalizar(e.id) == normalizar(p["id"])) or (p["nombre"] and similitud(e.nombre, p["nombre"]) >= 0.8))]
    return {"propuesta": p, "existente": existente, "parecidos": parecidos}
