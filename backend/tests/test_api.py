"""Flujo completo contra la API: carga → clasificación → revisión → expediente, bonos y reportes."""


def _emp(client, eid):
    return client.get(f"/api/empleados/{eid}").json()


def test_requiere_sesion(client):
    from fastapi.testclient import TestClient
    from app.main import app
    anon = TestClient(app)
    assert anon.get("/api/bootstrap").status_code == 401
    assert anon.post("/api/auth/login", json={"usuario": "admin", "password": "mala"}).status_code == 401


def test_bootstrap(client):
    b = client.get("/api/bootstrap").json()
    assert len(b["empleados"]) == 12 and b["bandejaCount"] == 12
    maria = next(e for e in b["empleados"] if e["id"] == "IBM-0482")
    assert maria["pct"] == 67 and maria["cells"]["rutagrama"] == "falta"


def test_carga_y_confirmacion_completa_el_expediente(client, ejemplos):
    files = [("archivos", (n, open(ejemplos / n, "rb"), "application/pdf")) for n in ("Perez_Maria_PDF1.pdf", "Perez_Maria_PDF2.pdf")]
    r = client.post("/api/cargas", data={"empleado_id": "IBM-0482"}, files=files)
    assert r.status_code == 201, r.text
    carga = client.get(f"/api/cargas/{r.json()['id']}").json()
    assert carga["estado"] == "por_revisar" and carga["total_paginas"] == 15
    tipos = [g["tipo"] for g in carga["grupos"]]
    assert tipos == ["contrato", "ivss", "riesgo", "cedula", "vida", "matrimonio", "hijos", "hijos", None]
    assert carga["grupos"][6]["familiar_id"] is not None  # Luis vinculado al hijo existente
    assert client.get(f"/api/cargas/{carga['id']}/pagina/1.png").headers["content-type"] == "image/png"

    grupos = [dict(g, confirmado=True) for g in carga["grupos"]]
    grupos[-1].update(tipo="rutagrama", fields=[["Dirección", "Caracas"]])
    r = client.post(f"/api/cargas/{carga['id']}/confirmar", json={"grupos": grupos})
    assert r.json() == {"creados": 9, "pendientes": 0, "descartados": 0, "complementos": 0}

    maria = _emp(client, "IBM-0482")
    assert maria["pct"] == 100
    assert client.get("/api/bootstrap").json()["bandejaCount"] == 10  # acta y partida viejas reemplazadas
    docs = client.get("/api/empleados/IBM-0482/documentos").json()
    con_pdf = [d for d in docs if d["tiene_archivo"] and d["estado"] == "ok"]
    assert len(con_pdf) == 9
    assert client.get(f"/api/documentos/{con_pdf[0]['id']}/pdf").content.startswith(b"%PDF")
    assert client.get("/api/empleados/IBM-0482/expediente.zip").status_code == 200


def test_paginas_mal_asignadas_se_rechazan(client, ejemplos):
    r = client.post("/api/cargas", data={"empleado_id": "IBM-0511"},
                    files=[("archivos", ("a.pdf", open(ejemplos / "Perez_Maria_PDF2.pdf", "rb"), "application/pdf"))])
    cid = r.json()["id"]
    r = client.post(f"/api/cargas/{cid}/confirmar", json={"grupos": [{"tipo": "cedula", "pages": [1, 2], "confirmado": True}]})
    assert r.status_code == 400


def test_no_pdf_rechazado(client):
    r = client.post("/api/cargas", data={"empleado_id": "IBM-0482"}, files=[("archivos", ("x.pdf", b"hola", "application/pdf"))])
    assert r.status_code == 400


def test_validar_desde_bandeja(client):
    item = next(b for b in client.get("/api/bandeja").json() if b["motivo"] == "media")
    r = client.post(f"/api/documentos/{item['documento']}/validar", json={})
    assert r.status_code == 200 and r.json()["estado"] == "ok"


def test_bonos_por_cedula_y_sin_asignar(client, ejemplos):
    r = client.post("/api/bonos/lotes", data={"anio": 2026, "tipo_bono": "Bono especial", "origen": "Digital"},
                    files=[("archivos", ("b.pdf", open(ejemplos / "Bonos_2026_vacacional.pdf", "rb"), "application/pdf"))])
    lote = client.get(f"/api/bonos/lotes/{r.json()[0]['id']}").json()
    assert lote["estado"] == "listo"
    sin = [s for s in client.get("/api/bonos/sin-asignar").json() if s["lote_id"] == lote["id"]]
    assert len(sin) == 1 and sin[0]["sugerido"] == "IBM-0319"
    assert client.post(f"/api/bonos/{sin[0]['id']}/asignar", json={"empleado_id": "IBM-0319"}).status_code == 200


def test_nuevo_tipo_aparece_como_faltante(client):
    r = client.post("/api/tipos", json={"nombre": "Constancia de RIF", "regla": "obligatorio", "keywords": ["RIF", "SENIAT"]})
    assert r.status_code == 201
    assert _emp(client, "IBM-0511")["cells"][r.json()["key"]] == "falta"
    client.patch(f"/api/tipos/{r.json()['key']}", json={"activo": False})
    assert r.json()["key"] not in _emp(client, "IBM-0511")["cells"]


def test_reportes_excel(client):
    for url in ("/api/reportes/faltantes.xlsx", "/api/reportes/indicadores.xlsx", "/api/empleados/exportar.xlsx", "/api/empleados/plantilla.xlsx"):
        r = client.get(url)
        assert r.status_code == 200 and r.content[:2] == b"PK", url


def test_rol_consulta_no_puede_editar(client):
    client.post("/api/usuarios", json={"usuario": "lector", "nombre": "Lector", "rol": "consulta", "password": "Lector.1234"})
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    c.headers["Authorization"] = "Bearer " + c.post("/api/auth/login", json={"usuario": "lector", "password": "Lector.1234"}).json()["token"]
    assert c.get("/api/bootstrap").status_code == 200
    assert c.post("/api/empleados", json={"id": "X1", "nombre": "Xxx Yyy", "cedula": "V-1.111.111"}).status_code == 403
    assert c.get("/api/usuarios").status_code == 403


def test_bono_individual_con_y_sin_pdf(client, ejemplos):
    antes = len(client.get("/api/empleados/IBM-0640/bonos").json())
    r = client.post("/api/bonos/individual", data={"empleado_id": "IBM-0640", "anio": 2026, "tipo_bono": "Bono especial", "fecha": "2026-11-20"},
                    files={"archivo": ("recibo.pdf", open(ejemplos / "Perez_Maria_PDF2.pdf", "rb"), "application/pdf")})
    assert r.status_code == 201, r.text
    r2 = client.post("/api/bonos/individual", data={"empleado_id": "IBM-0640", "anio": 2025, "tipo_bono": "Bono vacacional"})
    assert r2.status_code == 201
    bonos = client.get("/api/empleados/IBM-0640/bonos").json()
    assert len(bonos) == antes + 2
    nuevo = next(b for b in bonos if b["id"] == r.json()["id"])
    assert nuevo["tiene_archivo"] and nuevo["fecha"] == "2026-11-20"
    assert client.post("/api/bonos/individual", data={"empleado_id": "IBM-0640", "anio": 2024, "tipo_bono": "X", "fecha": "2026-01-01"}).status_code == 400
    assert client.delete(f"/api/bonos/{r2.json()['id']}").status_code == 200
    assert len(client.get("/api/empleados/IBM-0640/bonos").json()) == antes + 1


def test_catalogo_acciones_y_rutagrama(client):
    tipos = {t["key"]: t for t in client.get("/api/tipos").json()}
    assert "Employees Stock Purchase Plan" in tipos["acciones"]["keywords"]
    assert "recorrido habitual del trabajador" in tipos["rutagrama"]["keywords"]


def test_carpeta_complemento(client, ejemplos):
    files = [("archivos", ("Constancia_estudios.pdf", open(ejemplos / "Perez_Maria_PDF2.pdf", "rb"), "application/pdf")),
             ("archivos", ("foto.png", b"\x89PNG\r\n\x1a\nxxxx", "image/png"))]
    r = client.post("/api/empleados/IBM-0702/complementos", files=files)
    assert r.status_code == 201, r.text
    assert [c["titulo"] for c in r.json()] == ["Constancia estudios", "foto"]
    pdf_id = r.json()[0]["id"]
    assert client.get(f"/api/complementos/{pdf_id}/archivo").content.startswith(b"%PDF")
    assert client.patch(f"/api/complementos/{pdf_id}", json={"titulo": "Constancia de estudios 2026"}).json()["titulo"] == "Constancia de estudios 2026"
    assert client.post("/api/empleados/IBM-0702/complementos", files=[("archivos", ("x.txt", b"hola", "text/plain"))]).status_code == 400
    antes = client.get("/api/empleados/IBM-0702").json()["pct"]
    assert client.delete(f"/api/complementos/{r.json()[1]['id']}").status_code == 200
    assert len(client.get("/api/empleados/IBM-0702/complementos").json()) == 1
    assert client.get("/api/empleados/IBM-0702").json()["pct"] == antes  # no afecta la completitud


def test_revision_envia_pagina_a_complemento(client, ejemplos):
    r = client.post("/api/cargas", data={"empleado_id": "IBM-0355"},
                    files=[("archivos", ("p2.pdf", open(ejemplos / "Perez_Maria_PDF2.pdf", "rb"), "application/pdf"))])
    carga = client.get(f"/api/cargas/{r.json()['id']}").json()
    grupos = [dict(g, descartar=True) for g in carga["grupos"]]
    grupos[-1] = dict(carga["grupos"][-1], tipo="__complemento", fields=[["Título", "Croquis a mano"], ["Descripción", ""]], confirmado=True)
    res = client.post(f"/api/cargas/{carga['id']}/confirmar", json={"grupos": grupos}).json()
    assert res["complementos"] == 1
    comps = client.get("/api/empleados/IBM-0355/complementos").json()
    assert comps[0]["titulo"] == "Croquis a mano" and comps[0]["origen"] == "PDF 1 · pág. 4"


def test_conyuge_registrado_exige_acta(client):
    e = client.get("/api/empleados/IBM-0640").json()  # soltera, sin cónyuge
    assert e["cells"]["matrimonio"] == "na"
    r = client.post("/api/empleados/IBM-0640/familiares", json={"parentesco": "conyuge", "nombre": "Pedro Gómez", "cedula": "V-15.000.111"})
    assert r.status_code == 201
    e = client.get("/api/empleados/IBM-0640").json()
    assert e["cells"]["matrimonio"] == "falta" and any(i["key"] == "matrimonio" for i in e["items"])
    client.delete(f"/api/empleados/IBM-0640/familiares/{r.json()['id']}")
    assert client.get("/api/empleados/IBM-0640").json()["cells"]["matrimonio"] == "na"


def test_cedula_de_familiar_no_se_toma_como_del_empleado(client, tmp_path):
    from fpdf import FPDF
    d = FPDF()
    for lineas in (["CEDULA DE IDENTIDAD", "Republica Bolivariana de Venezuela", "V-12.345.678", "Nombres: Maria Alejandra"],
                   ["CEDULA DE IDENTIDAD", "Republica Bolivariana de Venezuela", "V-31.222.333", "Nombres: Sofia Perez Silva",
                    "Fecha de nacimiento: 02/06/2011"],
                   ["CEDULA DE IDENTIDAD", "Republica Bolivariana de Venezuela", "V-11.890.342", "Nombres: Carlos Silva"]):
        d.add_page(); d.set_font("Helvetica", size=12)
        for l in lineas:
            d.cell(0, 10, l, new_x="LMARGIN", new_y="NEXT")
    ruta = tmp_path / "cedulas.pdf"
    d.output(str(ruta))
    r = client.post("/api/cargas", data={"empleado_id": "IBM-0482"}, files=[("archivos", ("cedulas.pdf", open(ruta, "rb"), "application/pdf"))])
    g = client.get(f"/api/cargas/{r.json()['id']}").json()["grupos"]
    assert [x["tipo"] for x in g] == ["cedula", "hijos", "cedula"]
    assert g[0]["conf"] >= 80 and "nota" in g[1]
    hijo = g[1]
    assert dict(hijo["fields"])["Cédula del hijo"] == "V-31.222.333"
    assert dict(hijo["fields"])["Fecha de nacimiento"] == "02/06/2011"
    assert hijo["familiar_id"] is not None  # vinculada a Sofía por el nombre
    assert g[2]["conf"] <= 60 and "cónyuge" in g[2]["nota"]
    # al confirmar, la cédula queda guardada en el hijo
    grupos = [dict(x, confirmado=True) for x in g]
    client.post(f"/api/cargas/{r.json()['id']}/confirmar", json={"grupos": grupos})
    sofia = next(h for h in client.get("/api/empleados/IBM-0482").json()["hijos"] if h["id"] == hijo["familiar_id"])
    assert sofia["ci"] == "V-31.222.333"
