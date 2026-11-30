from app.services.clasificador import cedulas, clasificar, confianza, extraer_campo, fechas, normalizar

TIPOS = [
    {"key": "contrato", "nombre": "Contrato", "regla": "obligatorio", "paginas": "2–4",
     "palabras_clave": ["Contrato de trabajo", "tiempo indeterminado"], "campos": ["Tipo de contrato"]},
    {"key": "hijos", "nombre": "Partida", "regla": "por_hijo", "paginas": "1",
     "palabras_clave": ["Acta de nacimiento", "nació"], "campos": ["Nombre del hijo", "Fecha de nacimiento"]},
]


def test_normalizar_quita_acentos_y_mayusculas():
    assert normalizar("  CÉDULA   de Identidad ") == "cedula de identidad"


def test_cedulas_y_fechas():
    assert cedulas("CI: V 12345678 y E-1.234.567") == ["V-12.345.678", "E-1.234.567"]
    assert [f for _, f in fechas("nació el 14 de enero de 2006 y firmó 02/06/2011")] == ["14/01/2006", "02/06/2011"]


def test_confianza_sube_con_coincidencias():
    assert confianza(0, 3) == 0
    assert confianza(1, 3) < confianza(2, 3) < confianza(3, 3) == 95


def test_pagina_sin_palabras_continua_documento_anterior():
    paginas = [{"n": 1, "texto": "CONTRATO DE TRABAJO por tiempo indeterminado. Tipo de contrato: Tipo B"},
               {"n": 2, "texto": "Cláusula segunda, horario y otras condiciones generales del acuerdo"},
               {"n": 3, "texto": "Acta de nacimiento. El niño nació el 14/01/2006. Nombre del hijo: Luis"},
               {"n": 4, "texto": "Acta de nacimiento. La niña nació el 02/06/2011. Nombre del hijo: Sofía"},
               {"n": 5, "texto": "Croquis a mano del camino a la oficina sin ninguna palabra conocida"}]
    g = clasificar(paginas, TIPOS)
    assert [(x["tipo"], x["pages"]) for x in g] == [("contrato", [1, 2]), ("hijos", [3]), ("hijos", [4]), (None, [5])]
    assert g[0]["fields"] == [["Tipo de contrato", "Tipo B"]]
    assert g[1]["fields"] == [["Nombre del hijo", "Luis"], ["Fecha de nacimiento", "14/01/2006"]]
    assert g[3]["conf"] < 60


def test_cedula_del_conyuge_excluye_la_del_empleado():
    texto = "Contrayentes: María V-12.345.678 y Carlos V-11.890.342"
    assert extraer_campo(texto, "Cédula del cónyuge", "V-12.345.678") == "V-11.890.342"


def test_escaneo_real_contrato_largo_cedulas_e_ivss():
    tipos = [{"key": "contrato", "nombre": "Contrato", "regla": "obligatorio", "paginas": "2–12", "palabras_clave": ["Contrato de trabajo"], "campos": ["Fecha de inicio"]},
             {"key": "cedula", "nombre": "Cédula", "regla": "obligatorio", "paginas": "1", "palabras_clave": ["Cédula de identidad", "República Bolivariana de Venezuela"], "campos": []},
             {"key": "ivss", "nombre": "IVSS", "regla": "obligatorio", "paginas": "2", "palabras_clave": ["Registro de asegurado", "Seguros Sociales"], "campos": []},
             {"key": "hijos", "nombre": "Partida", "regla": "por_hijo", "paginas": "1", "palabras_clave": ["nació"], "campos": []},
             {"key": "vida", "nombre": "Vida", "regla": "obligatorio", "paginas": "1", "palabras_clave": ["Seguro de vida"], "campos": []}]
    relleno = "cláusula con condiciones generales del servicio " * 20
    textos = ["CONTRATO DE TRABAJO inscrita en el registro el 01/02/1990. " + relleno + " cédula de identidad V-12.345.678, a partir del 5 de mayo de 2014",
              relleno + " leyes de la República Bolivariana de Venezuela", relleno + " de la Comisión Nacional", relleno + " incluye seguro de vida",
              relleno, relleno,
              "VENEZOLANO V 12.345.678 APELLIDOS PEREZ NOMBRES MARIA F. NACIMIENTO 01/01/1975", "V 11.890.342 APELLIDOS SILVA NOMBRES CARLOS VENCIMIENTO 01/2030",
              "Instituto de los Seguros Sociales REGISTRO DE ASEGURADO. cédula de identidad del trabajador " + relleno]
    g = clasificar([{"n": i, "texto": t} for i, t in enumerate(textos, 1)], tipos)
    assert [(x["tipo"], x["pages"]) for x in g] == [("contrato", [1, 2, 3, 4, 5, 6]), ("cedula", [7]), ("cedula", [8]), ("ivss", [9])]
    assert g[0]["fields"] == [["Fecha de inicio", "05/05/2014"]]


def test_nombre_del_trabajador_y_no_del_representante():
    from app.services.identidad import proponer
    texto = ("CONTRATO DE TRABAJO entre la empresa, representada por el ciudadano JUAN ROJAS DIAZ, cédula V-9.111.222, y la ciudadana\n"
             "ANA MARIA DE LA CRUZ PEÑA, venezolana, de estado civil casada, titular de la cédula de identidad V-12.345.678")
    paginas = [{"n": 1, "texto": texto}, {"n": 2, "texto": "V 12.345.678 VENEZOLANO"}]
    p = proponer(paginas, [{"tipo": "contrato", "pages": [1], "fields": []}, {"tipo": "cedula", "pages": [2], "fields": []}])
    assert (p["cedula"], p["nombre"], p["estado_civil"]) == ("V-12.345.678", "Ana Maria de la Cruz Peña", "Casado(a)")


def test_contrato_con_representante_y_por_la_otra():
    """Formato real: la representante es "ciudadana" y su cédula no lleva V-; el empleado va tras "por la otra"."""
    from app.services.identidad import proponer
    base = ("Entre, IBM DE VENEZUELA, S.C.A., representada en este acto por la ciudadana MARTA RUIZ, venezolana,\nmayor de edad, de estado civil "
            "casada, y titular de la Cédula de Identidad No. 9.111.222 quien procede, denominada LA COMPAÑIA por una parte,\ny por la otra{sep}    "
            "Rosa Elena Díaz Peña{fin} quien es\nvenezolana, mayor de edad, de estado civil Soltera, titular de la Cédula de Identidad No. V-\n{ci}"
            " en lo sucesivo EL CONTRATADO.")
    for sep, fin, ci in ((",", ",", "12345678"), ("", ".", "12.345.678")):  # el OCR a veces pierde o cambia la coma
        paginas = [{"n": 1, "texto": base.format(sep=sep, fin=fin, ci=ci)}, {"n": 2, "texto": "V 12.345.678 APELLIDOS D1AZ VENEZOLANO"}]
        p = proponer(paginas, [{"tipo": "contrato", "pages": [1], "fields": []}, {"tipo": "cedula", "pages": [2], "fields": []}])
        assert (p["cedula"], p["nombre"], p["estado_civil"]) == ("V-12.345.678", "Rosa Elena Díaz Peña", "Soltero(a)")
    # si no se lee el nombre del empleado, es mejor dejarlo vacío que poner el de la representante
    paginas = [{"n": 1, "texto": base.format(sep=",", fin="", ci="12345678").replace("Rosa Elena Díaz Peña", "~~")}]
    assert proponer(paginas, [{"tipo": "contrato", "pages": [1], "fields": []}])["nombre"] == ""


def test_autollenado_cruza_documentos():
    from types import SimpleNamespace
    from app.services.autollenado import completar
    contrato = ("CONTRATO DE TRABAJO A TIEMPO INDETERMINADO inscrita en fecha 18 de enero de 1938. EL CONTRATADO comenzó a laborar en fecha 25 de abril de "
                "2005 y posteriormente en fecha 1 de junio de 2010. con dirección de habitación en Calle 1, Edificio Sol, Apto. 2 y titular de la cédula. "
                "ejercer las funciones inherentes al cargo de: TECNICO DE\nSOPORTE. Asimismo, EL CONTRATADO prestará. En Caracas, a los 26 días del mes de julio de 2010.")
    vida = ("SOLICITUD DE SEGUROS DE VIDA\nFecha de Ingreso Sueldo:\na la empresa:\n\n0414-1234567 25/04/2005 99\nFecha de Nacimiento: | Estado Civil:\n01/02/1977 Soltera\n"
            "Apellidos y Nombres Parentesco Fecha de C.I. Nro. Firma\nLUNA DIAZ LEO ANDRES Hijo 19/02/2003 29111222\n")
    paginas = [{"n": 1, "texto": contrato}, {"n": 2, "texto": "V 29.111.222 VENEZOLANO", "carnet": {"nombres": "LEO ANDRES", "apellidos": "LUNA DIAZ", "nacimiento": "19/02/2009", "nacimiento_segura": False}},
               {"n": 3, "texto": "REGISTRO DE ASEGURADO"}, {"n": 4, "texto": vida}, {"n": 5, "texto": "RUTAGRAMA"}]
    g = lambda tipo, n, campos, **k: {"tipo": tipo, "pages": [n], "nota": "No se pudo leer: X.", "fields": [[c, v] for c, v in campos.items()], **k}
    grupos = [g("contrato", 1, {"Tipo de contrato": "", "Cargo": "TECNICO DE", "Fecha de inicio": ""}),
              g("hijos", 2, {"Nombre del hijo": "", "Fecha de nacimiento": "", "Cédula del hijo": "V-29.111.222"}, hijo=True, familiar_id=None),
              g("ivss", 3, {"Cédula": "", "Fecha de ingreso": ""}), g("vida", 4, {"Beneficiarios": ""}), g("rutagrama", 5, {"Dirección": ""})]
    completar(grupos, paginas, SimpleNamespace(cedula="V-13.111.222", nombre="Eva Díaz", cargo="", fecha_ingreso=None, familiares=[]))
    d = {x["tipo"]: dict(x["fields"]) for x in grupos}
    assert d["contrato"] == {"Tipo de contrato": "Tiempo indeterminado", "Cargo": "Tecnico de Soporte", "Fecha de inicio": "25/04/2005"}
    assert d["hijos"]["Nombre del hijo"] == "Leo Andres Luna Diaz" and d["hijos"]["Fecha de nacimiento"] == "19/02/2003"  # la del seguro, no la mal leída
    assert d["ivss"] == {"Cédula": "V-13.111.222", "Fecha de ingreso": "25/04/2005"}
    assert d["vida"] == {"Beneficiario 1": "Luna Diaz Leo Andres · Hijo · V-29.111.222 · 19/02/2003"} and d["rutagrama"]["Dirección"] == "Calle 1, Edificio Sol, Apto. 2"
    assert all("verifique" in x["nota"] for x in grupos)
    # si el contrato y el seguro no coinciden en la fecha, se avisa
    paginas[3]["texto"] = vida.replace("25/04/2005 99", "03/05/2004 99")
    otra = [g("contrato", 1, {"Fecha de inicio": ""}), g("vida", 4, {"Beneficiarios": ""})]
    completar(otra, paginas)
    assert "el seguro de vida dice ingreso 03/05/2004" in otra[0]["nota"]


def test_autollenado_no_pisa_lo_leido_y_avisa_si_hay_duda():
    from app.services.autollenado import completar
    grupos = [{"tipo": "hijos", "pages": [1], "nota": "", "hijo": True, "familiar_id": None, "fields": [["Nombre del hijo", "Ana Sol"], ["Fecha de nacimiento", ""], ["Cédula del hijo", "V-29.111.222"]]}]
    completar(grupos, [{"n": 1, "texto": "", "carnet": {"nombres": "ANNA", "apellidos": "SOL", "nacimiento": "19/02/2009", "nacimiento_segura": False}}])
    assert dict(grupos[0]["fields"])["Nombre del hijo"] == "Ana Sol" and "dificultad" in grupos[0]["nota"]


def test_fecha_del_carnet_se_vota_por_digito():
    from app.services.cedula_ocr import _votar_fecha
    assert _votar_fecha([("19/02/2003", 50), ("19/05/2003", 90), ("19/02/2009", 60), ("19/02/2003S", 10)])[0] == "19/02/2003"
    assert _votar_fecha([("19/02/2003", 50)] * 4) == ("19/02/2003", True)
    assert _votar_fecha([("1950520085", 50)]) == ("", False)


def test_estado_civil_sale_del_contrato_aunque_la_planilla_venga_pegada():
    from app.services.identidad import proponer
    contrato = ("representada por la ciudadana MARTA RUIZ, venezolana, mayor de edad, de estado civil soltera, titular de la Cédula No. 9.111.222 y por la otra, "
                "Hugo Luis Rey Sanz, quien es venezolano, mayor de edad, de estado civil casado, titular de la Cédula de Identidad No. V- 12.345.678")
    vida = "SEGURO DE VIDA\nEstado Civil: Ocupación: Ejecutivo\nNacimiento:01-02-1970 | {} de Cuentas.\nV-12.345.678\nBeneficiarios\nLuz Rey Soltera"
    g = [{"tipo": "contrato", "pages": [1], "fields": []}, {"tipo": "vida", "pages": [2], "fields": []}]
    p = proponer([{"n": 1, "texto": contrato}, {"n": 2, "texto": vida.format("CASADO")}], g)
    assert (p["nombre"], p["estado_civil"], p["cargo"]) == ("Hugo Luis Rey Sanz", "Casado(a)", "Ejecutivo de Cuentas")
    # sin contrato, vale la planilla; sin ninguno, no se supone
    solo = [{"tipo": "vida", "pages": [1], "fields": []}]
    assert proponer([{"n": 1, "texto": vida.format("DIVORCIADO")}], solo)["estado_civil"] == "Divorciado(a)"
    assert proponer([{"n": 1, "texto": "Póliza V-12.345.678"}], solo)["estado_civil"] == "Sin indicar"


def test_documentos_largos_con_titulo_mal_leido():
    from app.seed import TIPOS as T
    tipos = [{"key": k, "nombre": n, "regla": r, "paginas": pg, "palabras_clave": kw, "campos": []} for k, n, _, _, r, pg, kw, _, _ in T]
    relleno = " texto general de la empresa y sus condiciones" * 15
    textos = ["SOLICITUD DE SEGURO DE VIDA beneficiarios" + relleno, "RECORRIDO HABITUAL DEL TRABAJADOR trayecto" + relleno, "RECORRIDO HABITUAL DEL TRABAJADOR" + relleno,
              "en su dirección de habitación o en su recorrido" + relleno, "NOTIFICACION DE RIESG0$ LABORALES" + relleno, "NOTIFICACIÓN DE RIESGOS LABORALES" + relleno,
              relleno + " NOTIFICACIÓN DE RIESGOS LOPCYMAT", "NOTIFICACIÓN DE RIESGOS LABORALES" + relleno]
    g = clasificar([{"n": i, "texto": t} for i, t in enumerate(textos, 1)], tipos)
    assert [(x["tipo"], x["pages"]) for x in g] == [("vida", [1]), ("rutagrama", [2, 3, 4]), ("riesgo", [5, 6, 7, 8])]


def test_titulo_parecido_no_confunde_y_ruido_no_es_cargo():
    from app.services.clasificador import _posicion
    from app.services.identidad import _limpio
    assert _posicion("el recorrido hasta su centro de trabajo", "Contrato de trabajo") == -1
    assert _posicion("notificacion de riesg0$ laborales", "Notificación de riesgos") == 0
    assert _limpio("Analista de Datos") == "Analista de Datos" and _limpio("Téc. de Soporte & TI")
    assert _limpio("Ejx: DE x /t.o '") == "" and _limpio("Eje DE x /t.o") == ""


def test_beneficiarios_con_guiones():
    from app.services.autollenado import beneficiarios
    assert beneficiarios("ROJAS PINO LIA 03-04-2006 | 31.222.333\n")[0] == {"nombre": "Rojas Pino Lia", "parentesco": "", "par": "", "nacimiento": "03/04/2006", "cedula": "V-31.222.333"}


def test_varios_beneficiarios_y_familiares_en_campos_separados():
    from app.services.autollenado import completar
    fila = lambda n, p, ci, pct="", seg=True: {"nombre": n, "parentesco": p, "nacimiento": "01/02/1990", "nacimiento_segura": seg, "cedula": ci, "porcentaje": pct}
    paginas = [{"n": 1, "texto": "", "tabla": {"seccion": "beneficiarios", "filas": [fila("SOL ANA", "Cónyuge", "10111222", "60"), fila("SOL LEO", "Hijo", "30111222", "30")]}},
               {"n": 2, "texto": "", "tabla": {"seccion": "familiares", "filas": [fila("REY LUZ", "Madre", "3111222"), fila("", "Padre", "3222111", seg=False)]}},
               {"n": 3, "texto": "póliza"}]
    g = lambda *n: {"tipo": "vida", "pages": list(n), "nota": "No se pudo leer: Beneficiarios.", "fields": [["Beneficiarios", ""]]}
    grupos = [g(1, 2), g(3)]
    completar(grupos, paginas)
    assert grupos[0]["fields"] == [["Beneficiario 1", "Sol Ana · Cónyuge · V-10.111.222 · 01/02/1990 · 60 %"], ["Beneficiario 2", "Sol Leo · Hijo · V-30.111.222 · 01/02/1990 · 30 %"],
                                   ["Familiar directo 1", "Rey Luz · Madre · V-3.111.222 · 01/02/1990"], ["Familiar directo 2", "(nombre ilegible) · Padre · V-3.222.111 · 01/02/1990"]]
    assert "suman 90 %" in grupos[0]["nota"] and "Familiar directo 2 se lee con dificultad" in grupos[0]["nota"]
    assert grupos[1]["fields"] == [["Beneficiarios", ""]]  # otro documento de seguro no hereda los beneficiarios


def test_lee_tabla_de_seguro_escaneada(tmp_path):
    import pytest
    import pypdfium2 as pdfium
    from fpdf import FPDF
    from app.services import pdf, tabla_seguro
    if not pdf.ocr_disponible():
        pytest.skip("sin Tesseract")
    d = FPDF(); d.add_page(); d.set_font("Helvetica", size=11); d.set_line_width(0.4)
    d.set_xy(25, 60); d.cell(0, 6, "Beneficiarios", new_x="LMARGIN", new_y="NEXT")
    anchos = (60, 28, 27, 27, 25)
    personas = [("Rojas Pino Elena", "Cónyuge", "15-06-1970", "10.222.333", "50 %"), ("Luna Rojas Mateo", "Hijo", "04-11-2003", "30.222.333", "25 %"),
                ("Luna Rojas Carla", "Hija", "21-08-2006", "32.555.444", "25 %"), ("",) * 5, ("",) * 5]
    for k, fila in enumerate([("Apellidos y Nombres", "Parentesco", "Nacimiento", "C.I. Nro.", "Beneficiario"), *personas]):
        d.set_xy(25, 68 + 8 * k)
        for a, x in zip(anchos, fila):
            d.cell(a, 8, x, border=1)
    ruta = tmp_path / "t.pdf"; d.output(str(ruta))
    doc = pdfium.PdfDocument(str(ruta)); im = doc[0].render(scale=300 / 72).to_pil(); doc.close()
    r = tabla_seguro.leer(im)
    assert r["seccion"] == "beneficiarios"
    assert [(normalizar(f["nombre"]), f["parentesco"], f["nacimiento"], f["cedula"], f["porcentaje"]) for f in r["filas"]] == [
        ("rojas pino elena", "Cónyuge", "15/06/1970", "10222333", "50"), ("luna rojas mateo", "Hijo", "04/11/2003", "30222333", "25"),
        ("luna rojas carla", "Hija", "21/08/2006", "32555444", "25")]


def test_el_titulo_manda_y_cierre_del_rutagrama():
    from app.seed import TIPOS as T
    from app.services.autollenado import cargo_riesgos
    tipos = [{"key": k, "nombre": n, "regla": r, "paginas": pg, "palabras_clave": kw, "campos": []} for k, n, _, _, r, pg, kw, _, _ in T]
    relleno = " texto general de la empresa y sus condiciones" * 15
    cierre = "* Metro de Caracas (Estaciones)\nMe comprometo a notificar cualquier cambio; se entenderá como “mi recorrido habitual”, el indicado. Cargo: X"
    textos = ["Autorización. El Cuadro de la Póliza" + relleno,  # menciona una póliza
              "J-000-0\nNOTIFICACIÓN DE RIESGOS LABORALES\n" + relleno + " póliza y beneficiarios del seguro de vida",  # el título manda
              cierre]
    g = clasificar([{"n": i, "texto": t} for i, t in enumerate(textos, 1)], tipos)
    assert [(x["tipo"], x["pages"]) for x in g] == [("vida", [1]), ("riesgo", [2]), ("rutagrama", [3])]
    g = clasificar([{"n": 1, "texto": "RECORRIDO HABITUAL DEL TRABAJADOR" + relleno}, {"n": 2, "texto": cierre}], tipos)
    assert [(x["tipo"], x["pages"]) for x in g] == [("rutagrama", [1, 2])]
    assert cargo_riesgos("el desempeño de su actividad laboral\ncomo LÍDER DE ÁREA de la empresa, así") == "Líder de Área"


def test_cedulas_sueltas_no_se_suman_al_contrato():
    from app.seed import TIPOS as T
    tipos = [{"key": k, "nombre": n, "regla": r, "paginas": pg, "palabras_clave": kw, "campos": []} for k, n, _, _, r, pg, kw, _, _ in T]
    lleno = "CONTRATO DE TRABAJO por tiempo indeterminado" + " texto general de la empresa y sus condiciones" * 20
    paginas = [{"n": 1, "texto": lleno}, {"n": 2, "texto": "texto general de la empresa" * 30}, {"n": 3, "texto": "ruido"},
               {"n": 4, "texto": "ruido " * 40, "es_cedula": True, "numero": ""}, {"n": 5, "texto": "V-12.345.678 ruido", "es_cedula": True, "numero": "V-12.345.678"}]
    g = clasificar(paginas, tipos)
    assert [(x["tipo"], x["pages"]) for x in g] == [("contrato", [1, 2]), (None, [3]), (None, [4]), ("cedula", [5])]
    assert g[2]["label"] == "Cédula por identificar"


def test_pagina_girada_se_endereza(tmp_path):
    import pytest
    import pypdfium2 as pdfium
    from fpdf import FPDF
    from PIL import Image
    from app.services import pdf
    if not pdf.ocr_disponible():
        pytest.skip("sin Tesseract")
    d = FPDF(); d.add_page(); d.set_font("Helvetica", size=14)
    for _ in range(20):
        d.cell(0, 9, "El trabajador se compromete a cumplir las condiciones de la empresa", new_x="LMARGIN", new_y="NEXT")
    d.output(str(tmp_path / "derecha.pdf"))
    doc = pdfium.PdfDocument(str(tmp_path / "derecha.pdf")); im = doc[0].render(scale=200 / 72).to_pil().convert("RGB"); doc.close()
    for vuelta, giro in ((180, 180), (90, 90), (270, 270), (0, 0)):  # escaneada con esa vuelta hacia la izquierda
        ruta = tmp_path / f"g{vuelta}.pdf"
        im.rotate(vuelta, expand=True).save(str(ruta), resolution=200)
        p = pdf.texto_paginas(ruta)[0]
        assert p["giro"] == giro and "trabajador se compromete" in p["texto"]
        pdf.extraer_paginas([(ruta, 0, p["giro"])], tmp_path / "s.pdf")  # lo guardado queda derecho
        doc = pdfium.PdfDocument(str(tmp_path / "s.pdf")); alto, ancho = doc[0].get_height(), doc[0].get_width(); doc.close()
        assert alto > ancho and pdf.texto_paginas(tmp_path / "s.pdf")[0]["giro"] == 0
        import io
        v = Image.open(io.BytesIO(pdf.render_png(ruta, 0, 300, p["giro"])))
        assert v.height > v.width and abs(v.width - 300) <= 2


def test_hojas_agrupa_por_persona_y_usa_el_listado_impreso():
    from app.services import hojas
    paginas = [
        (1, {"clase": "formulario", "nombre": "Samuel Antonio Carao Mendez", "codigo": "0006827", "correo": "scaraome@ve.ibm.com"}),
        (2, {"clase": "carta", "nombre": "Samuel Carao", "cedula": "24435927", "cedula_firmas": "24435927"}),
        (3, {"clase": "carta", "nombre": "Yonalin Yasmin Ostos Rueda", "cedula": "10156639"}),
        (4, {"clase": "vacia"}),
        (5, {"clase": "firmas", "cedula_firmas": "10156631"}),
        (6, {"clase": "listado", "filas": [{"talentid": "006827871", "codigo": "006827", "nombre": "Samuel Antonio Carao Mendez"},
                                           {"talentid": "V73911871", "codigo": "V73911", "nombre": "Yorqlin Yasmin Ostos Rueda"}]}),
        (7, {"clase": "formulario", "nombre": "Eduard Vaamonde", "codigo": ""}),
    ]
    personas, filas = hojas.agrupar(paginas)
    assert [p["paginas"] for p in personas] == [[1, 2], [3, 5], [7]]
    a, b, c = (hojas.resolver(p, filas) for p in personas)
    assert (a["nombre"], a["codigo"], a["cedula"], a["fuente"]) == ("Samuel Antonio Carao Mendez", "006827", "V-24.435.927", "listado impreso")
    assert (b["nombre"], b["codigo"], b["cedula"]) == ("Yorqlin Yasmin Ostos Rueda", "V73911", "V-10.156.639")  # nombre mal escrito → el del listado
    assert c["nombre"] == "Eduard Vaamonde" and c["cedula"] == "" and c["fuente"] == "manuscrito"


def test_hojas_lectura_de_digitos_y_nombres():
    from app.services import manuscrito, hojas
    assert manuscrito.digitos("24435 92+.") == "24435927"
    assert manuscrito.digitos("ØØ6827") == "006827"
    assert manuscrito.nombre("samuel  antonio , carao") == "Samuel Antonio Carao"
    assert hojas.mismo_codigo("0006827", "006827") and not hojas.mismo_codigo("006827", "006828")
    assert hojas.sim_nombres("Samuel Carao", "Samuel Antonio Carao Mendez") > 0.9
    assert hojas.sim_nombres("Samuel Carao", "Samuel Rodriguez") < 0.6
    assert hojas.clase_pagina("IBM Employees Stock Purchase Plan (ESPP) Formulario para altas, cambios o bajas") == "formulario"
    assert hojas.clase_pagina("Row Num TalentID Preferred First Name Preferred Last Name") == "listado"


def test_requisitos_lista_cada_tecnologia_con_su_arreglo():
    from app.services import requisitos
    filas = requisitos.revisar()
    nombres = " ".join(f["nombre"] for f in filas)
    for clave in ("Tesseract", "TrOCR", "PyTorch", "NumPy"):
        assert clave in nombres
    assert all(set(f) == {"nombre", "ok", "detalle", "arreglo"} and f["arreglo"] for f in filas)
