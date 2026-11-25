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
    assert r.json() == {"creados": 9, "pendientes": 0, "descartados": 0}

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
