"""Llena los campos vacíos cruzando los documentos de la misma carga y los datos ya registrados del empleado.

Nunca reemplaza un dato leído en el propio documento (salvo los de una cédula cuando hay una fuente a máquina) y
siempre deja dicho en la nota qué se completó y de dónde salió, para que la persona lo verifique al confirmar.
"""
import re

from .clasificador import cedulas, fechas, normalizar, similitud

PARENTESCOS = {"hijo": "hijo", "hija": "hijo", "hijo(a)": "hijo", "esposo": "conyuge", "esposa": "conyuge", "conyuge": "conyuge",
               "concubino": "conyuge", "concubina": "conyuge", "madre": "otro", "padre": "otro", "mama": "otro", "papa": "otro",
               "hermano": "otro", "hermana": "otro", "sobrino": "otro", "sobrina": "otro", "nieto": "otro", "nieta": "otro"}
RE_FILA = re.compile(r"^[ \t|_.\-]*([A-Za-zÁÉÍÓÚÜÑáéíóúüñ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ'(). ]{4,80}?)[ \t|_.\-]+(\d{1,2}\s?/\s?\d{1,2}\s?/\s?\d{4})(?:[ \t|_.\-]+((?:[VE][ \-.]*)?\d{1,2}\.?\d{3}\.?\d{3})(?!\d))?", re.M)


def digitos(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def ci_formato(s: str) -> str:
    d = digitos(s)
    return f"V-{int(d[:-6])}.{d[-6:-3]}.{d[-3:]}" if 7 <= len(d) <= 8 else ""


def titulo(nombre: str) -> str:
    menores = {"de", "del", "la", "las", "los", "y"}
    n = re.sub(r"\s+", " ", nombre or "").strip(" .,;:-|_")
    return " ".join(p.lower() if p.lower() in menores else p.capitalize() for p in n.split()) if n.isupper() else n


def mismo_nombre(a: str, b: str) -> float:
    """Parecido sin importar el orden ("Pérez Ana" = "Ana Pérez")."""
    orden = lambda n: " ".join(sorted(normalizar(n).split()))
    return similitud(orden(a), orden(b))


def beneficiarios(texto: str) -> list[dict]:
    """Filas 'Nombre  Parentesco  dd/mm/aaaa  cédula' de la planilla del seguro."""
    salida = []
    for m in RE_FILA.finditer(texto.replace("\r", "")):
        palabras = m.group(1).split()
        par = next((p for p in palabras[1:] if normalizar(p).strip(".,") in PARENTESCOS), "")
        nombre = titulo(" ".join(p for p in palabras if p != par))
        if len(nombre.split()) < 2 or not (par or m.group(3)) or re.search(r"nacimiento|fecha|ingreso|telefono", normalizar(nombre)):
            continue
        f = fechas(m.group(2))
        salida.append({"nombre": nombre, "parentesco": PARENTESCOS.get(normalizar(par).strip(".,"), ""), "par": par.capitalize(),
                       "nacimiento": f[0][1] if f else "", "cedula": ci_formato(m.group(3) or "")})
    return salida


def datos_por_cedula(ci: str, textos: list[str]) -> dict:
    """Nombre y nacimiento de quien tiene esa cédula en las planillas (vienen a máquina, se leen mejor que el carnet)."""
    sal = {"nombre": "", "nacimiento": "", "parentesco": ""}
    num = digitos(ci)
    if not num:
        return sal
    for t in textos:
        for b in beneficiarios(t):
            if digitos(b["cedula"]) == num:
                for k in sal:
                    sal[k] = sal[k] or b[k]
        for linea in t.splitlines():  # fila partida: solo quedó "dd/mm/aaaa | cédula"
            m = re.search(r"(\d{1,2}/\d{1,2}/\d{4})[^\d\n]{1,12}([VE\-. ]{0,4}[\d.]{7,11})(?!\d)", linea)
            if m and digitos(m.group(2)) == num and fechas(m.group(1)):
                sal["nacimiento"] = sal["nacimiento"] or fechas(m.group(1))[0][1]
    return sal


def datos_contrato(texto: str) -> dict:
    plano = re.sub(r"\s+", " ", texto)
    norm = normalizar(texto)
    sal = {"Tipo de contrato": "", "Cargo": "", "Fecha de inicio": "", "Dirección": ""}
    if "tiempo indeterminado" in norm:
        sal["Tipo de contrato"] = "Tiempo indeterminado"
    elif "tiempo determinado" in norm:
        sal["Tipo de contrato"] = "Tiempo determinado"
    m = re.search(r"\bcargo\s+de\s*:?\s*[\"“']?([A-Za-zÁÉÍÓÚÑáéíóúñ][^.;,:\"”\d]{3,70}?)\s*[\"”']?\s*[.;,]", plano, re.I)
    if m and not re.search(r"confianza|direccion|la compa", normalizar(m.group(1))):
        sal["Cargo"] = titulo(m.group(1))
    m = re.search(r"(?:comenz|empez|inici|ingres)\w*(?:\s+(?:a|su|sus|la))?(?:\s+\w+){0,4}?\s+(?:en\s+fecha|el\s+d[ií]a|el|desde\s+el)\s+", plano, re.I)
    f = fechas(plano[m.end():m.end() + 40]) if m else []
    if f and f[0][0] <= 5:
        sal["Fecha de inicio"] = f[0][1]
    m = re.search(r"direcci[oó]n\s+de\s+habitaci[oó]n\s+en\s*:?\s*(.{8,200}?)\s*,?\s+y\s+titular", plano, re.I)
    if m:
        sal["Dirección"] = m.group(1).strip(" ,.")[:160]
    return sal


def fecha_firma(texto: str) -> str:
    m = list(re.finditer(r"\ba los\b.{0,90}", re.sub(r"\s+", " ", texto), re.I))
    f = [x for k in m for x in fechas(k.group(0))]
    return f[-1][1] if f else ""


def fecha_ingreso_seguro(texto: str) -> str:
    plano = re.sub(r"\s+", " ", texto)
    m = re.search(r"fecha de ingreso\b", plano, re.I)
    f = fechas(plano[m.end():m.end() + 110]) if m else []
    return f[0][1] if f else ""


def reunir(paginas: list[dict], grupos: list[dict]) -> dict:
    """Todo lo que se sabe del empleado por los documentos de la carga."""
    texto = lambda tipo: "\n".join(paginas[n - 1]["texto"] for g in grupos if g["tipo"] == tipo for n in g["pages"])
    contrato, vida = texto("contrato"), texto("vida")
    dc = datos_contrato(contrato)
    return {"contrato": dc, "firma": fecha_firma(contrato), "ingreso": fecha_ingreso_seguro(vida) or dc["Fecha de inicio"],
            "beneficiarios": beneficiarios(vida), "planillas": [paginas[n - 1]["texto"] for g in grupos if g["tipo"] == "vida" for n in g["pages"]]}


def completar(grupos: list[dict], paginas: list[dict], emp=None) -> None:
    info = reunir(paginas, grupos)
    hijos = [f for f in emp.familiares if f.parentesco == "hijo"] if emp else []
    conocidos = {digitos(b["cedula"]): b for b in info["beneficiarios"] if b["cedula"]}
    ingreso = info["ingreso"] or (emp.fecha_ingreso.strftime("%d/%m/%Y") if emp and emp.fecha_ingreso else "")

    for g in grupos:
        campos = {f[0]: f for f in g["fields"]}
        puestos: list[str] = []
        dudas: list[str] = []

        def poner(campo, valor, fuente, reemplazar=False):
            f = campos.get(campo)
            if f is not None and valor and (not f[1] or (reemplazar and f[1] != valor)):
                f[1] = valor
                puestos.append(f"{campo} ({fuente})")

        texto = "\n".join(paginas[n - 1]["texto"] for n in g["pages"])
        carnet = next((paginas[n - 1]["carnet"] for n in g["pages"] if paginas[n - 1].get("carnet")), {})
        nombre_carnet = titulo(f"{carnet.get('nombres', '')} {carnet.get('apellidos', '')}".strip()) if carnet.get("nombres") and carnet.get("apellidos") else ""

        if g["tipo"] == "contrato":
            # "…al cargo de: TÉCNICO DE / SOPORTE.": la lectura por línea lo corta, la del texto corrido no
            leido = (campos.get("Cargo") or ["", ""])[1]
            entero = info["contrato"]["Cargo"]
            poner("Cargo", entero, "texto del contrato", reemplazar=normalizar(entero).startswith(normalizar(leido)))
            for campo in ("Tipo de contrato", "Fecha de inicio"):
                poner(campo, info["contrato"][campo], "texto del contrato")
            poner("Fecha de inicio", info["firma"], "fecha de firma del contrato")
            inicio, seguro = (campos.get("Fecha de inicio") or ["", ""])[1], fecha_ingreso_seguro("\n".join(info["planillas"]))
            if inicio and seguro and inicio != seguro:
                dudas.append(f"el seguro de vida dice ingreso {seguro}")
            if emp:
                poner("Cargo", emp.cargo, "ficha del empleado")
        elif g["tipo"] == "cedula":
            if emp and set(cedulas(texto)) == {emp.cedula}:  # es la suya: su nombre ya se conoce
                if "Nombre" in campos:
                    campos["Nombre"][1] = emp.nombre
            else:
                poner("Nombre", nombre_carnet, "carnet")
        elif g["tipo"] == "ivss":
            if emp and not cedulas(texto):
                poner("Cédula", emp.cedula, "ficha del empleado")
            poner("Fecha de ingreso", ingreso, "seguro de vida, contrato o ficha")
            inicio = info["contrato"]["Fecha de inicio"]
            if inicio and ingreso and inicio != ingreso:
                dudas.append(f"el contrato dice {inicio}")
        elif g["tipo"] == "vida":
            vistos, filas = set(), []
            for b in info["beneficiarios"]:
                clave = digitos(b["cedula"]) or normalizar(b["nombre"])
                if clave not in vistos:
                    vistos.add(clave)
                    filas.append(b["nombre"] + (f" ({b['par']})" if b["par"] else ""))
            poner("Beneficiarios", "; ".join(filas), "tabla de la planilla")
        elif g["tipo"] == "rutagrama":
            poner("Dirección", info["contrato"]["Dirección"], "contrato")
        elif g["tipo"] == "cedula_conyuge":
            ci = (campos.get("Cédula del cónyuge") or ["", ""])[1]
            d = datos_por_cedula(ci, info["planillas"])
            poner("Nombre del cónyuge", nombre_carnet, "carnet")
            poner("Nombre del cónyuge", d["nombre"], "seguro de vida")
        elif g.get("hijo"):
            ci = (campos.get("Cédula del hijo") or ["", ""])[1]
            fam = next((h for h in hijos if h.id == g.get("familiar_id")), None)
            d = datos_por_cedula(ci, info["planillas"])
            nombre_campo = next((c for c in campos if "nombre" in c.lower()), "")
            if nombre_carnet and d["nombre"] and mismo_nombre(nombre_carnet, d["nombre"]) < 0.6:
                dudas.append(f"el seguro dice «{d['nombre']}»")
            poner(nombre_campo, nombre_carnet, "carnet")
            poner(nombre_campo, d["nombre"], "seguro de vida")
            # la fecha escrita a máquina en el seguro vale más que la del carnet, que tiene fondo de seguridad
            poner("Fecha de nacimiento", d["nacimiento"], "seguro de vida", reemplazar=bool(ci))
            if fam and fam.fecha_nacimiento:
                poner("Fecha de nacimiento", fam.fecha_nacimiento.strftime("%d/%m/%Y"), "familiar registrado")
            f = campos.get("Fecha de nacimiento")
            if f is not None and not f[1] and carnet.get("nacimiento"):
                poner("Fecha de nacimiento", carnet["nacimiento"], "carnet")
                if not carnet.get("nacimiento_segura"):
                    dudas.append("la fecha del carnet se lee con dificultad, compárela con la imagen")
            # beneficiario hijo único sin cédula leída en la fila
            candidatos = [b for b in info["beneficiarios"] if b["parentesco"] == "hijo" and digitos(b["cedula"]) not in (conocidos.keys() - {digitos(ci)})
                          and nombre_campo and campos[nombre_campo][1] and mismo_nombre(b["nombre"], campos[nombre_campo][1]) >= 0.75]
            if len(candidatos) == 1:
                poner("Fecha de nacimiento", candidatos[0]["nacimiento"], "seguro de vida")

        vacios = [c for c, f in campos.items() if not f[1]]
        nota = g["nota"]
        if nota.startswith("No se pudo leer"):
            nota = f"No se pudo leer: {', '.join(vacios)}." if vacios else ""
        if puestos:
            nota = f"{nota} Completado solo, verifique: {', '.join(puestos)}.".strip()
        if dudas:
            nota = f"{nota} Ojo: {'; '.join(dudas)}.".strip()
        g["nota"] = nota
