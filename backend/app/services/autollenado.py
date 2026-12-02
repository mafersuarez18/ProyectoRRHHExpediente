"""Llena los campos vacíos cruzando los documentos de la misma carga y los datos ya registrados del empleado.

Nunca reemplaza un dato leído en el propio documento (salvo los de una cédula cuando hay una fuente a máquina) y
siempre deja dicho en la nota qué se completó y de dónde salió, para que la persona lo verifique al confirmar.
"""
import re
from datetime import date, timedelta

from .clasificador import cedulas, fechas, no_se_pide, normalizar, similitud

PARENTESCOS = {"hijo": "hijo", "hija": "hijo", "hijo(a)": "hijo", "esposo": "conyuge", "esposa": "conyuge", "conyuge": "conyuge",
               "concubino": "conyuge", "concubina": "conyuge", "madre": "otro", "padre": "otro", "mama": "otro", "papa": "otro",
               "hermano": "otro", "hermana": "otro", "sobrino": "otro", "sobrina": "otro", "nieto": "otro", "nieta": "otro"}
RE_FILA = re.compile(r"^[ \t|_.\-]*([A-Za-zÁÉÍÓÚÜÑáéíóúüñ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ'(). ]{4,80}?)[ \t|_.\-]+(\d{1,2}\s?[/\-.]\s?\d{1,2}\s?[/\-.]\s?\d{4})(?:[ \t|_.\-]+((?:[VE][ \-.]*)?\d{1,2}\.?\d{3}\.?\d{3})(?!\d))?", re.M)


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


def es_planilla_seguro(texto: str) -> bool:
    n = normalizar(texto)
    return "solicitud de seguro" in n or ("seguro de vida" in n and "beneficiari" in n)


def personas_seguro(paginas: list[dict]) -> list[dict]:
    """Personas de la planilla. La tabla leída casilla por casilla manda; si no hay (PDF con texto), se usa el texto."""
    salida, vistos = [], set()
    for p in paginas:
        if p.get("tabla"):
            filas = [{"nombre": titulo(f["nombre"]), "parentesco": PARENTESCOS.get(normalizar(f["parentesco"]), "otro" if f["parentesco"] else ""),
                      "par": f["parentesco"], "nacimiento": f["nacimiento"], "cedula": ci_formato(f["cedula"]), "porcentaje": f.get("porcentaje", ""),
                      "segura": f.get("nacimiento_segura", True), "seccion": p["tabla"]["seccion"]} for f in p["tabla"]["filas"]]
        else:
            filas = [{**b, "porcentaje": "", "segura": True, "seccion": "beneficiarios"} for b in beneficiarios(p["texto"])]
        for f in filas:
            clave = (f["seccion"], digitos(f["cedula"]) or normalizar(f["nombre"]))
            if clave not in vistos:
                vistos.add(clave)
                salida.append(f)
    return salida


def describir(b: dict) -> str:
    return " · ".join(x for x in (b["nombre"] or "(nombre ilegible)", b["par"], b["cedula"], b["nacimiento"], f"{b['porcentaje']} %" if b["porcentaje"] else "") if x)


def datos_por_cedula(ci: str, textos: list[str], personas: list[dict] = ()) -> dict:
    """Nombre y nacimiento de quien tiene esa cédula en las planillas (vienen a máquina, se leen mejor que el carnet)."""
    sal = {"nombre": "", "nacimiento": "", "parentesco": ""}
    num = digitos(ci)
    if not num:
        return sal
    for b in personas:
        if digitos(b["cedula"]) == num:
            for k in sal:
                sal[k] = sal[k] or b[k]
    for t in textos:
        for b in beneficiarios(t):
            if digitos(b["cedula"]) == num:
                for k in sal:
                    sal[k] = sal[k] or b[k]
        for linea in t.splitlines():  # fila partida: solo quedó "dd/mm/aaaa | cédula"
            m = re.search(r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{4})[^\d\n]{1,12}([VE\-. ]{0,4}[\d.]{7,11})(?!\d)", linea)
            if m and digitos(m.group(2)) == num and fechas(m.group(1)):
                sal["nacimiento"] = sal["nacimiento"] or fechas(m.group(1))[0][1]
    return sal


NUMEROS = {n: i for i, n in enumerate("cero un dos tres cuatro cinco seis siete ocho nueve diez once doce".split())} | {
    "uno": 1, "una": 1, "quince": 15, "dieciocho": 18, "veinte": 20, "veinticuatro": 24, "treinta": 30, "noventa": 90}


def _fecha(dmy: str) -> date | None:
    try:
        return date(int(dmy[6:]), int(dmy[3:5]), int(dmy[:2]))
    except ValueError:
        return None


def fecha_fin(plano: str, inicio: str) -> str:
    """Vencimiento de un contrato a tiempo determinado: la fecha escrita o, si solo dice el lapso, inicio + lapso."""
    ini = _fecha(inicio) if inicio else None
    for m in re.finditer(r"\b(?:hasta|culmin\w+|finaliz\w+|termin\w+|venc\w+|conclu\w+)\b", plano, re.I):
        for pos, f in fechas(plano[m.end():m.end() + 70]):
            d = _fecha(f)
            if d and pos <= 35 and (ini is None or d > ini):
                return f
    m = re.search(r"\b(?:lapso|per[ií]odo|duraci[oó]n|plazo|vigencia|t[eé]rmino)\b[^.;]{0,40}?\b(?:(\d{1,3})|([a-z]+)\s*(?:\(\s*(\d{1,3})\s*\))?)\s+(d[ií]as|mes(?:es)?|a[ñn]os?)\b", plano, re.I)
    if not m or not ini:
        return ""
    n = int(m.group(1) or m.group(3) or NUMEROS.get((m.group(2) or "").lower(), 0))
    if not n:
        return ""
    unidad = m.group(4).lower()
    if unidad.startswith("d"):
        fin = ini + timedelta(days=n - 1)
    else:
        meses = ini.year * 12 + ini.month - 1 + n * (12 if unidad.startswith("a") else 1)
        dia = ini.day
        while True:
            try:
                fin = date(meses // 12, meses % 12 + 1, dia) - timedelta(days=1)
                break
            except ValueError:  # 31 de un mes que no lo tiene
                dia -= 1
    return fin.strftime("%d/%m/%Y")


def datos_contrato(texto: str) -> dict:
    plano = re.sub(r"\s+", " ", texto)
    norm = normalizar(texto)
    sal = {"Tipo de contrato": "", "Cargo": "", "Fecha de inicio": "", "Fecha de fin": "", "Dirección": ""}
    # el título o la primera mención manda: uno a tiempo determinado suele decir después "no se convertirá en tiempo indeterminado"
    ind, det = norm.find("tiempo indeterminado"), norm.find("tiempo determinado")
    if ind >= 0 or det >= 0:
        sal["Tipo de contrato"] = "Tiempo indeterminado" if det < 0 or 0 <= ind < det else "Tiempo determinado"
    m = re.search(r"\bcargo\s+de\s*:?\s*[\"“']?([A-Za-zÁÉÍÓÚÑáéíóúñ][^.;,:\"”\d]{3,70}?)\s*[\"”']?\s*[.;,]", plano, re.I)
    if m and not re.search(r"confianza|direccion|la compa", normalizar(m.group(1))):
        sal["Cargo"] = titulo(m.group(1))
    m = re.search(r"(?:comenz|empez|inici|ingres)\w*(?:\s+(?:a|su|sus|la))?(?:\s+\w+){0,4}?\s+(?:en\s+fecha|el\s+d[ií]a|el|desde\s+el)\s+", plano, re.I)
    f = fechas(plano[m.end():m.end() + 40]) if m else []
    if f and f[0][0] <= 5:
        sal["Fecha de inicio"] = f[0][1]
    if sal["Tipo de contrato"] == "Tiempo determinado":
        sal["Fecha de fin"] = fecha_fin(plano, sal["Fecha de inicio"])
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


def ocupacion_seguro(texto: str) -> str:
    """Casilla "Ocupación:". Si va en dos renglones, el segundo queda tras el estado civil ("… | CASADO de Cuentas")."""
    m = re.search(r"ocupaci[oó]n[ \t]*:?[ \t]+([A-Za-zÁÉÍÓÚÑáéíóúñ][A-Za-zÁÉÍÓÚÑáéíóúñ. \t]{3,60})[ \t]*(?:\n([^\n]*))?", texto.replace("\r", ""), re.I)
    if not m or re.search(r"sexo|direccion|telefono|apellido|nombre", normalizar(m.group(1))):
        return ""
    sigue = re.search(r"\b(?:solter|casad|concubin|divorciad|viud)\w+[ \t]+((?:de|del|en|y)\b[A-Za-zÁÉÍÓÚÑáéíóúñ \t]{3,40})", m.group(2) or "", re.I)
    return titulo(f"{m.group(1).strip()} {sigue.group(1).strip() if sigue else ''}")[:120]


def cargo_riesgos(texto: str) -> str:
    """"…con el desempeño de su actividad laboral como LÍDER DE PROYECTO de la empresa" """
    m = re.search(r"actividad laboral\s+como\s+([A-Za-zÁÉÍÓÚÑáéíóúñ &/().]{3,70}?)\s+(?:de|en)\s+la\s+empresa", re.sub(r"\s+", " ", texto), re.I)
    return titulo(m.group(1)) if m else ""


def reunir(paginas: list[dict], grupos: list[dict]) -> dict:
    """Todo lo que se sabe del empleado por los documentos de la carga."""
    texto = lambda tipo: "\n".join(paginas[n - 1]["texto"] for g in grupos if g["tipo"] == tipo for n in g["pages"])
    contrato, vida = texto("contrato"), texto("vida")
    dc = datos_contrato(contrato)
    cargo = cargo_riesgos(texto("riesgo"))
    return {"contrato": dc, "cargo_riesgos": cargo, "firma": fecha_firma(contrato), "ingreso": fecha_ingreso_seguro(vida) or dc["Fecha de inicio"],
            "ocupacion": ocupacion_seguro(vida), "beneficiarios": personas_seguro([paginas[n - 1] for g in grupos if g["tipo"] == "vida" for n in g["pages"]]), "planillas": [paginas[n - 1]["texto"] for g in grupos if g["tipo"] == "vida" for n in g["pages"]]}


def completar(grupos: list[dict], paginas: list[dict], emp=None) -> None:
    info = reunir(paginas, grupos)
    hijos = [f for f in emp.familiares if f.parentesco == "hijo"] if emp else []
    cony = next((f for f in emp.familiares if f.parentesco == "conyuge"), None) if emp else None
    conocidos = {digitos(b["cedula"]): b for b in info["beneficiarios"] if b["cedula"]}
    ingreso = info["ingreso"] or (emp.fecha_ingreso.strftime("%d/%m/%Y") if emp and emp.fecha_ingreso else "")

    for g in grupos:
        campos = {f[0]: f for f in g["fields"]}
        puestos: list[str] = []
        sin_fin = False  # los contratos a tiempo indeterminado no vencen
        dudas: list[str] = []

        def poner(campo, valor, fuente, reemplazar=False):
            f = campos.get(campo)
            if f is not None and valor and (not f[1] or (reemplazar and f[1] != valor)):
                f[1] = valor
                puestos.append(f"{campo} ({fuente})")

        def de_ficha():  # el cónyuge ya registrado no se vuelve a pedir
            if cony and not cony.nombre.startswith("Cónyuge ("):
                poner("Nombre del cónyuge", cony.nombre, "ficha del empleado")
            if cony:
                poner("Cédula del cónyuge", cony.cedula, "ficha del empleado")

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
            tipo_c = normalizar((campos.get("Tipo de contrato") or ["", ""])[1])
            if "determinado" in tipo_c and "indeterminado" not in tipo_c:
                fin = info["contrato"]["Fecha de fin"] or fecha_fin(re.sub(r"\s+", " ", texto), (campos.get("Fecha de inicio") or ["", ""])[1])
                poner("Fecha de fin", fin, "texto del contrato")
            else:
                sin_fin = True
            poner("Cargo", info["cargo_riesgos"], "notificación de riesgos")
            poner("Cargo", info["ocupacion"], "ocupación en el seguro de vida")
            puesto = (campos.get("Cargo") or ["", ""])[1]
            for otro, donde in ((info["cargo_riesgos"], "la notificación de riesgos"), (info["ocupacion"], "el seguro de vida")):
                if puesto and otro and similitud(puesto, otro) < 0.7:
                    dudas.append(f"{donde} dice cargo «{otro}»")
            inicio, seguro = (campos.get("Fecha de inicio") or ["", ""])[1], fecha_ingreso_seguro("\n".join(info["planillas"]))
            if inicio and seguro and inicio != seguro:
                dudas.append(f"el seguro de vida dice ingreso {seguro}")
            if emp:
                poner("Cargo", emp.cargo, "ficha del empleado")
        elif g["tipo"] == "cedula":
            leidas = set(cedulas(texto))
            if emp and (g.get("manual") or g.get("propia") or (emp.cedula and leidas <= {emp.cedula})):  # es la suya: sus datos ya están en la ficha
                for campo, valor in (("Nombre", emp.nombre), ("Cédula", emp.cedula)):
                    if campo in campos and valor:
                        campos[campo][1] = valor
                if not emp.cedula:
                    puestos.append("Nombre (ficha del empleado)")
                    dudas.append("el empleado no tiene cédula en su ficha: al confirmar se le guarda la de este carnet")
                if emp.cedula and leidas and emp.cedula not in leidas:
                    dudas.append(f"en la imagen se lee {', '.join(sorted(leidas))}, distinta a la de la ficha")
            else:
                poner("Nombre", nombre_carnet, "carnet")
        elif g["tipo"] == "ivss":
            if emp and not cedulas(texto):
                poner("Cédula", emp.cedula, "ficha del empleado")
            # La fecha del IVSS suele diferir de la del contrato (inscripción posterior): no se avisa
            poner("Fecha de ingreso", ingreso, "seguro de vida, contrato o ficha")
        elif g["tipo"] == "vida":
            personas = personas_seguro([paginas[n - 1] for n in g["pages"]])  # solo las de este documento
            if "Beneficiarios" in campos and personas:
                nuevos = []
                for seccion, etiqueta in (("beneficiarios", "Beneficiario"), ("familiares", "Familiar directo")):
                    for i, b in enumerate([x for x in personas if x["seccion"] == seccion], 1):
                        nuevos.append([f"{etiqueta} {i}", describir(b)])
                        if not b["nombre"] or not b["segura"]:
                            dudas.append(f"{etiqueta} {i} se lee con dificultad")
                if not any(n[0].startswith("Beneficiario") for n in nuevos):
                    nuevos.insert(0, ["Beneficiarios", campos["Beneficiarios"][1]])
                k = next(i for i, f in enumerate(g["fields"]) if f[0] == "Beneficiarios")
                g["fields"][k:k + 1] = nuevos
                campos = {f[0]: f for f in g["fields"]}
                pcts = [int(b["porcentaje"]) for b in personas if b["seccion"] == "beneficiarios" and b["porcentaje"]]
                if pcts and len(pcts) == sum(b["seccion"] == "beneficiarios" for b in personas) and sum(pcts) != 100:
                    dudas.append(f"los porcentajes suman {sum(pcts)} %, no 100 %")
                puestos.append(f"{len([n for n in nuevos if n[1]])} persona(s) (tabla de la planilla)")
        elif g["tipo"] == "rutagrama":
            poner("Dirección", info["contrato"]["Dirección"], "contrato")
        elif g["tipo"] == "matrimonio":
            de_ficha()
        elif g["tipo"] == "cedula_conyuge":
            ci = (campos.get("Cédula del cónyuge") or ["", ""])[1]
            d = datos_por_cedula(ci, info["planillas"], info["beneficiarios"])
            de_ficha()
            poner("Nombre del cónyuge", nombre_carnet, "carnet")
            poner("Nombre del cónyuge", d["nombre"], "seguro de vida")
        elif g.get("hijo"):
            ci = (campos.get("Cédula del hijo") or ["", ""])[1]
            fam = next((h for h in hijos if h.id == g.get("familiar_id")), None)
            d = datos_por_cedula(ci, info["planillas"], info["beneficiarios"])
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

        vacios = [c for c, f in campos.items() if not f[1] and not (c == "Fecha de fin" and sin_fin) and not no_se_pide(g["tipo"], c)]
        nota = g["nota"]
        if nota.startswith("No se pudo leer"):
            nota = f"No se pudo leer: {', '.join(vacios)}." if vacios else ""
        if puestos:
            nota = f"{nota} Completado solo, verifique: {', '.join(puestos)}.".strip()
        if dudas:
            nota = f"{nota} Ojo: {'; '.join(dudas)}.".strip()
        g["nota"] = nota
