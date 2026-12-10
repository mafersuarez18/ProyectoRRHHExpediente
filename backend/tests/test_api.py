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
    assert r.status_code == 409 and "Contrato de trabajo" in r.json()["detail"]  # ya existen: hay que decidir
    grupos = [dict(g, repetido="reemplazar") for g in grupos]
    r = client.post(f"/api/cargas/{carga['id']}/confirmar", json={"grupos": grupos})
    assert r.json() == {"creados": 9, "pendientes": 0, "descartados": 0, "complementos": 0, "acciones": 0, "bonos": 0, "conservados": 0}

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
    assert nuevo["tiene_archivo"] and nuevo["anio"] == 2026 and nuevo["fecha"] is None  # de los bonos solo se guarda el año
    assert client.delete(f"/api/bonos/{r2.json()['id']}").status_code == 200
    assert len(client.get("/api/empleados/IBM-0640/bonos").json()) == antes + 1


def test_bono_individual_varios_anios(client):
    """Un mismo soporte puede cubrir varios años: se registra uno por año, sin fecha."""
    antes = {b["id"] for b in client.get("/api/empleados/IBM-0640/bonos").json()}
    r = client.post("/api/bonos/individual", data={"empleado_id": "IBM-0640", "anio": "2010, 2012-2013", "tipo_bono": "Bono no salarial"})
    assert r.status_code == 201, r.text
    assert r.json()["anios"] == [2010, 2012, 2013]
    nuevos = [b for b in client.get("/api/empleados/IBM-0640/bonos").json() if b["id"] not in antes]
    assert sorted(b["anio"] for b in nuevos) == [2010, 2012, 2013] and all(not b["fecha"] for b in nuevos)
    assert client.post("/api/bonos/individual", data={"empleado_id": "IBM-0640", "anio": "dos mil", "tipo_bono": "X"}).status_code == 400
    assert client.get("/api/bootstrap").json()["tiposBono"] == ["Bono no salarial"]
    for b in nuevos:  # no dejar años viejos que cambien lo que ven las otras pruebas
        assert client.delete(f"/api/bonos/{b['id']}").status_code == 200


def test_acciones_en_carga_con_solo_el_anio(client, tmp_path):
    """Una hoja de acciones dentro de un PDF con otros documentos: siempre trae el campo Fecha y basta con el año."""
    from fpdf import FPDF
    from app.db import SessionLocal
    from app.models import TipoDocumento
    with SessionLocal() as db:  # aunque en Configuración le hayan quitado los campos
        db.get(TipoDocumento, "acciones").campos = []
        db.commit()
    d = FPDF()
    d.add_page(); d.set_font("Helvetica", size=12)
    for l in ("IBM Employees Stock Purchase Plan", "Enrollment form", "Nombre: VALENTINA MENDOZA DUARTE"):
        d.cell(0, 10, l, new_x="LMARGIN", new_y="NEXT")
    ruta = tmp_path / "acc.pdf"
    d.output(str(ruta))
    r = client.post("/api/cargas", data={"empleado_id": "IBM-0731"}, files=[("archivos", ("acc.pdf", open(ruta, "rb"), "application/pdf"))])
    g = client.get(f"/api/cargas/{r.json()['id']}").json()["grupos"]
    assert [x["tipo"] for x in g] == ["acciones"] and "Fecha" in dict(g[0]["fields"])
    url = f"/api/cargas/{r.json()['id']}/confirmar"
    assert client.post(url, json={"grupos": [dict(g[0], confirmado=True)]}).status_code == 400  # sin año no se puede guardar
    campos = [[k, "2019" if k == "Fecha" else v] for k, v in g[0]["fields"]]
    res = client.post(url, json={"grupos": [dict(g[0], fields=campos, confirmado=True)]})
    assert res.status_code == 200, res.text
    nueva = next(a for a in client.get("/api/empleados/IBM-0731/acciones").json() if a["anio"] == 2019)
    assert not nueva["fecha"] and nueva["tiene_archivo"]
    assert client.delete(f"/api/acciones/{nueva['id']}").status_code == 200  # no dejar años viejos para las otras pruebas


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
    assert [x["tipo"] for x in g] == ["cedula", "hijos", "cedula_conyuge"]
    assert g[0]["conf"] >= 80 and "nota" in g[1]
    # la del empleado lleva su nombre registrado (no está en la página); las ajenas no
    assert dict(g[0]["fields"])["Nombre"] == "María Alejandra Pérez Rodríguez" and g[0]["nota"] == ""
    assert dict(g[2]["fields"])["Nombre del cónyuge"] == "Carlos Silva"
    hijo = g[1]
    assert dict(hijo["fields"])["Cédula del hijo"] == "V-31.222.333"
    assert dict(hijo["fields"])["Fecha de nacimiento"] == "02/06/2011"
    assert hijo["familiar_id"] is not None  # vinculada a Sofía por el nombre
    assert g[2]["conf"] <= 60 and "cónyuge" in g[2]["nota"]
    # al confirmar, la cédula queda guardada en el hijo
    grupos = [dict(x, confirmado=True) for x in g]
    client.post(f"/api/cargas/{r.json()['id']}/confirmar", json={"grupos": [dict(g, repetido="reemplazar") for g in grupos]})
    sofia = next(h for h in client.get("/api/empleados/IBM-0482").json()["hijos"] if h["id"] == hijo["familiar_id"])
    assert sofia["ci"] == "V-31.222.333"


# ---------------- Empleado nuevo desde PDF ----------------

def _subir(client, ruta, **data):
    r = client.post("/api/cargas", data=data, files=[("archivos", (ruta.name, open(ruta, "rb"), "application/pdf"))])
    assert r.status_code == 201, r.text
    return client.get(f"/api/cargas/{r.json()['id']}").json()


def test_pdf_de_empleado_existente_se_reconoce(client, ejemplos):
    carga = _subir(client, ejemplos / "Perez_Maria_PDF1.pdf")
    assert carga["empleado_id"] is None and carga["identidad"]["existente"] == "IBM-0482"
    item = next(b for b in client.get("/api/bandeja").json() if b.get("carga") == carga["id"])
    assert item["emp"] is None
    # sin empleado no se puede guardar
    grupos = [dict(g, confirmado=True) for g in carga["grupos"]]
    assert client.post(f"/api/cargas/{carga['id']}/confirmar", json={"grupos": grupos}).status_code == 409
    # no se puede duplicar a la persona, aunque la cédula venga escrita distinto
    nuevo = {"id": "IBM-9999", "nombre": "María Pérez", "cedula": "v12345678"}
    assert client.post(f"/api/cargas/{carga['id']}/empleado", json={"nuevo": nuevo}).status_code == 409
    assert client.get("/api/empleados/IBM-9999").status_code == 404
    r = client.post(f"/api/cargas/{carga['id']}/empleado", json={"empleado_id": "IBM-0482"})
    assert r.status_code == 200 and r.json()["empleado_id"] == "IBM-0482"
    assert client.post(f"/api/cargas/{carga['id']}/empleado", json={"empleado_id": "IBM-0511"}).status_code == 409
    client.delete(f"/api/cargas/{carga['id']}")


def test_registrar_empleado_nuevo_desde_pdf(client, ejemplos):
    carga = _subir(client, ejemplos / "Nuevo_Empleado.pdf")
    ident = carga["identidad"]
    p = ident["propuesta"]
    assert ident["existente"] is None and ident["parecidos"] == []
    assert (p["nombre"], p["cedula"], p["id"]) == ("Pedro Luis Gómez Arias", "V-17.222.333", "IBM-0815")
    assert (p["cargo"], p["area"], p["fecha_ingreso"]) == ("Analista de Datos", "Cloud & AI", "2025-02-03")
    nuevo = {k: p[k] for k in ("id", "nombre", "cedula", "cargo", "area", "fecha_ingreso", "estado_civil")}
    c2 = client.post(f"/api/cargas/{carga['id']}/empleado", json={"nuevo": nuevo}).json()
    # ya con su cédula, la otra se propone como del cónyuge
    assert [g["tipo"] for g in c2["grupos"]] == ["contrato", "ivss", "cedula", "cedula_conyuge", "acciones"]
    grupos = [dict(g, confirmado=True) for g in c2["grupos"]]
    sin_fecha = [dict(g, fields=[["Fecha", ""]]) if g["tipo"] == "acciones" else g for g in grupos]
    assert client.post(f"/api/cargas/{carga['id']}/confirmar", json={"grupos": sin_fecha}).status_code == 400
    r = client.post(f"/api/cargas/{carga['id']}/confirmar", json={"grupos": grupos})
    assert r.json()["creados"] == 4 and r.json()["acciones"] == 1, r.text
    e = _emp(client, "IBM-0815")
    assert e["conyuge"]["nombre"] == "Laura Díaz Romero" and e["conyuge"]["ci"] == "V-18.444.555"
    # cédula del cónyuge sin acta → alerta y faltante
    assert e["cells"]["matrimonio"] == "falta" and [a["clave"] for a in e["alertas"]] == ["acta_conyuge"]
    acc = client.get("/api/empleados/IBM-0815/acciones").json()
    assert len(acc) == 1 and acc[0]["anio"] == 2025 and acc[0]["tiene_archivo"]
    import io
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(client.get("/api/empleados/IBM-0815/expediente.zip").content))
    assert any("/Acciones/2025_" in n for n in z.namelist())
    assert client.post("/api/empleados/IBM-0815/solicitudes", json={"documento": "Acta"}).status_code == 201
    assert client.get("/api/actividad?empleado_id=IBM-0815").json()[0]["accion"] == "solicitud"


# ---------------- Beneficio de acciones por año ----------------

def test_acciones_por_anio_se_clasifican_solas(client, ejemplos):
    antes = len(client.get("/api/bonos/sin-asignar").json())
    r = client.post("/api/acciones/lotes", data={"anio": 2026, "tipo_bono": "Plan de compra de acciones (ESPP)", "origen": "Digital"},
                    files=[("archivos", ("a.pdf", open(ejemplos / "Acciones_2026.pdf", "rb"), "application/pdf"))])
    assert r.status_code == 201 and client.get(f"/api/acciones/lotes/{r.json()[0]['id']}").json()["estado"] == "listo"
    for eid in ("IBM-0482", "IBM-0511", "IBM-0640", "IBM-0319", "IBM-0588"):  # 3 por cédula, 2 por N° de empleado
        assert [a["anio"] for a in client.get(f"/api/empleados/{eid}/acciones").json()] == [2026], eid
    sin = client.get("/api/acciones/sin-asignar").json()
    assert len(sin) == 1 and sin[0]["sugerido"] == "IBM-0402"
    assert client.post(f"/api/acciones/{sin[0]['id']}/asignar", json={"empleado_id": "IBM-0402"}).status_code == 200
    anio = next(a for a in client.get("/api/acciones/anios").json() if a["anio"] == 2026)
    assert anio["registros"] == anio["asignados"] == 6
    assert len(client.get("/api/bonos/sin-asignar").json()) == antes  # no se mezclan con los bonos
    # el ZIP de un empleado solo lleva su página, no el PDF con las de los demás
    import io
    import zipfile
    from pypdf import PdfReader
    z = zipfile.ZipFile(io.BytesIO(client.get("/api/empleados/IBM-0511/expediente.zip").content))
    pdf = PdfReader(io.BytesIO(z.read(next(n for n in z.namelist() if "/Acciones/" in n))))
    assert len(pdf.pages) == 1 and "José Gregorio" in pdf.pages[0].extract_text()


def test_numero_de_empleado_solo_digitos_necesita_etiqueta():
    from types import SimpleNamespace
    from app.services.bonos import por_numero
    e = [SimpleNamespace(id="0482")]
    assert por_numero("Employee ID: 0482", e) and por_numero("N° empleado: 0482", e)
    assert not por_numero("Monto 0482 USD", e) and not por_numero("Employee ID: 04821", e)


# ---------------- Cédula del cónyuge sin acta ----------------

def test_alerta_si_hay_cedula_de_conyuge_sin_acta(client):
    assert _emp(client, "IBM-0702")["alertas"] == []
    r = client.post("/api/empleados/IBM-0702/familiares", json={"parentesco": "conyuge", "nombre": "Ana Ríos", "cedula": ""})
    assert _emp(client, "IBM-0702")["alertas"] == []  # sin cédula: falta el acta, pero no hay alerta
    client.patch(f"/api/empleados/IBM-0702/familiares/{r.json()['id']}", json={"parentesco": "conyuge", "nombre": "Ana Ríos", "cedula": "V-19.000.111"})
    a = _emp(client, "IBM-0702")["alertas"]
    assert len(a) == 1 and "Ana Ríos" in a[0]["detalle"]
    assert _emp(client, "IBM-0402")["alertas"] == []  # tiene cédula de cónyuge y acta
    client.delete(f"/api/empleados/IBM-0702/familiares/{r.json()['id']}")


def test_acta_de_concubinato_se_reconoce_y_quita_la_alerta(client, tmp_path):
    from fpdf import FPDF
    d = FPDF(); d.add_page(); d.set_font("Helvetica", size=12)
    for l in ("ACTA DE CONCUBINATO", "Registro Civil. Declaran su union estable de hecho.", "Nombre del conyuge: Laura Diaz Romero", "V-18.444.555", "Fecha: 01/02/2024"):
        d.cell(0, 10, l, new_x="LMARGIN", new_y="NEXT")
    ruta = tmp_path / "acta.pdf"; d.output(str(ruta))
    carga = _subir(client, ruta, empleado_id="IBM-0815")
    assert [g["tipo"] for g in carga["grupos"]] == ["matrimonio"]
    client.post(f"/api/cargas/{carga['id']}/confirmar", json={"grupos": [dict(carga["grupos"][0], confirmado=True)]})
    e = _emp(client, "IBM-0815")
    assert e["cells"]["matrimonio"] == "ok" and e["alertas"] == []


def test_base_anterior_se_migra(tmp_path):
    """cargas.empleado_id era obligatorio: la base existente se adapta sin perder datos."""
    import subprocess
    import sys
    from pathlib import Path
    codigo = """
from sqlalchemy import text
from app.db import Base, engine, crear_tablas
from app import models
models.Carga.__table__.c.empleado_id.nullable = False
Base.metadata.create_all(engine)
models.Carga.__table__.c.empleado_id.nullable = True
from sqlalchemy.orm import Session
with Session(engine) as s:
    s.add(models.Empleado(id='A', nombre='Aaa', cedula='V-1')); s.flush()
    s.add(models.Carga(id=7, empleado_id='A')); s.flush()
    s.add(models.Documento(empleado_id='A', carga_id=7)); s.commit()
crear_tablas(); crear_tablas()
with Session(engine) as s:
    s.add(models.Carga(empleado_id=None)); s.commit()
    assert s.query(models.Carga).count() == 2
    assert s.query(models.Documento).one().carga_id == 7
    assert not s.execute(text('PRAGMA foreign_key_check')).all()
    assert 'cargas_vieja' not in s.execute(text("select group_concat(sql) from sqlite_master")).scalar()
    s.delete(s.get(models.Carga, 7)); s.commit()
"""
    import os
    r = subprocess.run([sys.executable, "-c", codigo], cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True,
                       env={**os.environ, "DATABASE_URL": f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"})
    assert r.returncode == 0, r.stderr


def test_volver_a_leer_una_carga(client, ejemplos):
    carga = _subir(client, ejemplos / "Perez_Maria_PDF2.pdf")
    assert client.post(f"/api/cargas/{carga['id']}/releer").status_code == 200
    c2 = client.get(f"/api/cargas/{carga['id']}").json()
    assert c2["estado"] == "por_revisar" and [g["tipo"] for g in c2["grupos"]] == [g["tipo"] for g in carga["grupos"]]
    client.delete(f"/api/cargas/{carga['id']}")


def test_registrar_sin_cargo_area_ni_fecha(client, ejemplos):
    carga = _subir(client, ejemplos / "Perez_Maria_PDF2.pdf")
    nuevo = {"id": "IBM-0901", "nombre": "Nora Paz Gil", "cedula": "V-21.333.444", "cargo": "", "area": "", "estado_civil": "Soltero(a)"}
    r = client.post(f"/api/cargas/{carga['id']}/empleado", json={"nuevo": nuevo})
    assert r.status_code == 200, r.text
    e = _emp(client, "IBM-0901")
    assert (e["cargo"], e["area"], e["ingreso"]) == ("", "", None)
    assert client.get("/api/empleados/exportar.xlsx").status_code == 200
    client.delete(f"/api/cargas/{carga['id']}")


def test_numero_de_empleado_opcional_y_definitivo_despues(client, ejemplos):
    carga = _subir(client, ejemplos / "Perez_Maria_PDF2.pdf")
    nuevo = {"id": "", "nombre": "Iris Luna Mar", "cedula": "v22333444"}
    r = client.post(f"/api/cargas/{carga['id']}/empleado", json={"nuevo": nuevo})
    assert r.status_code == 200 and r.json()["empleado_id"] == "SN-V22333444", r.text
    grupos = [dict(g, confirmado=bool(g["tipo"]), descartar=not g["tipo"]) for g in r.json()["grupos"]]
    assert client.post(f"/api/cargas/{carga['id']}/confirmar", json={"grupos": grupos}).status_code == 200
    client.post("/api/bonos/individual", data={"empleado_id": "SN-V22333444", "anio": 2026, "tipo_bono": "Bono especial"})
    client.post("/api/acciones/individual", data={"empleado_id": "SN-V22333444", "anio": 2026, "tipo_bono": "X"})
    antes = _emp(client, "SN-V22333444")
    assert client.patch("/api/empleados/SN-V22333444", json={"id": "IBM-0482"}).status_code == 409  # ocupado
    assert client.patch("/api/empleados/SN-V22333444", json={"id": "", "cargo": "Analista"}).json()["id"] == "SN-V22333444"
    r = client.patch("/api/empleados/SN-V22333444", json={"id": "IBM-0955", "area": "Ventas"})
    assert r.status_code == 200 and r.json()["id"] == "IBM-0955", r.text
    assert client.get("/api/empleados/SN-V22333444").status_code == 404
    e = _emp(client, "IBM-0955")
    assert (e["ci"], e["cargo"], e["area"]) == ("V-22.333.444", "Analista", "Ventas")
    assert e["items"] == antes["items"] and e["conyuge"] == antes["conyuge"] and e["hijos"] == antes["hijos"]
    assert len(client.get("/api/empleados/IBM-0955/bonos").json()) == len(client.get("/api/empleados/IBM-0955/acciones").json()) == 1
    doc = next(d for d in client.get("/api/empleados/IBM-0955/documentos").json() if d["tiene_archivo"])
    assert client.get(f"/api/documentos/{doc['id']}/pdf").status_code == 200
    assert client.get("/api/actividad?empleado_id=IBM-0955&limite=50").json()[-1]["detalle"].startswith(("Registró", "Asoció", "Subió"))
    assert client.get("/api/bootstrap").status_code == 200


def test_excel_sin_numero_y_numero_definitivo(client):
    from app.services import excel
    def importar(*filas):
        return client.post("/api/empleados/importar", files={"archivo": ("e.xlsx", excel.libro("E", excel.COLUMNAS_EMPLEADOS, list(filas)))}).json()
    assert importar(["", "Omar Sol Rey", "V23444555", "", "", "", "", ""])["nuevos"] == 1
    assert _emp(client, "SN-V23444555")["ci"] == "V-23.444.555"
    assert importar(["", "Omar Sol Rey", "V-23.444.555", "Chofer", "", "", "", ""]) == {"nuevos": 0, "actualizados": 1, "errores": []}
    assert importar(["IBM-0966", "Omar Sol Rey", "V-23.444.555", "Chofer", "", "", "", ""]) == {"nuevos": 0, "actualizados": 1, "errores": []}
    assert _emp(client, "IBM-0966")["cargo"] == "Chofer" and client.get("/api/empleados/SN-V23444555").status_code == 404


def test_pantallas_no_quedan_viejas_en_el_navegador(client):
    for url in ("/expediente.html", "/assets/shell.js"):
        assert client.get(url).headers["cache-control"] == "no-cache"
    assert client.get("/api/bootstrap").headers["cache-control"] == "no-store"


def test_catalogo_viejo_se_actualiza_solo_una_vez(client):
    from app import catalogo
    from app.db import SessionLocal
    from app.models import Ajuste, TipoDocumento
    with SessionLocal() as db:
        assert db.get(Ajuste, "catalogo").valor == catalogo.VERSION  # lo aplicó el arranque
        antes = {t.key: (t.nombre, t.paginas, list(t.campos), list(t.palabras_clave)) for t in db.query(TipoDocumento)}
        t = db.get(TipoDocumento, "contrato")
        t.paginas, t.campos = "2–4", ["Tipo de contrato", "Fecha de inicio"]
        m = db.get(TipoDocumento, "matrimonio")
        m.nombre, m.palabras_clave = "Acta de matrimonio", ["Acta de matrimonio", "Registro Civil", "contrayentes"]
        db.delete(db.get(Ajuste, "catalogo"))
        db.commit()
        assert len(catalogo.actualizar(db)) == 4
        assert {t.key: (t.nombre, t.paginas, list(t.campos), list(t.palabras_clave)) for t in db.query(TipoDocumento)} == antes
        # lo que luego se quite en Configuración no vuelve en el siguiente arranque
        db.get(TipoDocumento, "matrimonio").palabras_clave = ["Acta de matrimonio"]
        db.commit()
        assert catalogo.actualizar(db) == [] and db.get(TipoDocumento, "matrimonio").palabras_clave == ["Acta de matrimonio"]
        db.get(TipoDocumento, "matrimonio").palabras_clave = antes["matrimonio"][3]
        db.commit()


def test_paginas_separadas_a_mano_se_llenan_con_la_ficha(client, ejemplos):
    r = client.post("/api/cargas", data={"empleado_id": "IBM-0482"}, files=[("archivos", ("a.pdf", open(next(ejemplos.glob("*.pdf")), "rb"), "application/pdf"))])
    cid = r.json()["id"]
    emp = _emp(client, "IBM-0482")
    p = client.post(f"/api/cargas/{cid}/proponer", json={"tipo": "cedula", "pages": [1]})
    assert p.status_code == 200
    assert dict(p.json()["fields"]) == {"Cédula": emp["ci"], "Nombre": emp["nombre"]}  # nada que volver a escribir
    assert any(f[0] == "Cédula del hijo" for f in client.post(f"/api/cargas/{cid}/proponer", json={"tipo": "hijos", "pages": [1]}).json()["fields"])
    assert client.post(f"/api/cargas/{cid}/proponer", json={"tipo": "cedula", "pages": [99]}).status_code == 400
    client.delete(f"/api/cargas/{cid}")


def _contrato(tmp_path, client, emp, texto, nombre="c.pdf"):
    from fpdf import FPDF
    d = FPDF(); d.add_page(); d.set_font("Helvetica", size=12); d.multi_cell(0, 8, "CONTRATO DE TRABAJO\n" + texto); d.output(str(tmp_path / nombre))
    return _subir(client, tmp_path / nombre, empleado_id=emp)


def test_contrato_determinado_se_renueva_con_historial(client, tmp_path):
    e = client.post("/api/empleados", json={"id": "IBM-7001", "nombre": "Lia Sol Rey", "cedula": "V-12.321.321"}).json()
    ver = lambda: _emp(client, e["id"])
    c1 = _contrato(tmp_path, client, e["id"], "por tiempo determinado, que no se convertira en tiempo indeterminado. El trabajador comenzara a prestar servicios el dia 01/02/2023 por un lapso de doce (12) meses.")
    g = c1["grupos"][0]
    assert dict(g["fields"])["Tipo de contrato"] == "Tiempo determinado" and dict(g["fields"])["Fecha de fin"] == "31/01/2024"
    client.post(f"/api/cargas/{c1['id']}/confirmar", json={"grupos": [dict(g, confirmado=True)]})
    v = ver()
    assert v["contrato"]["vencido"] and v["cells"]["contrato"] == "falta" and [a["titulo"] for a in v["alertas"]] == ["Contrato vencido"]
    viejo = v["contrato"]["documento"]

    c2 = _contrato(tmp_path, client, e["id"], "por tiempo determinado. El trabajador comenzara a prestar servicios el dia 01/02/2024, hasta el dia 31/01/2099.", "c2.pdf")
    g = dict(c2["grupos"][0], confirmado=True)
    assert dict(g["fields"])["Fecha de fin"] == "31/01/2099" and not c2["repetida"]
    assert client.post(f"/api/cargas/{c2['id']}/confirmar", json={"grupos": [g]}).status_code == 409
    assert client.post(f"/api/cargas/{c2['id']}/confirmar", json={"grupos": [dict(g, repetido="historial")]}).json()["creados"] == 1
    v = ver()
    assert v["cells"]["contrato"] == "ok" and not v["contrato"]["vencido"] and v["alertas"] == [] and v["contrato"]["documento"] != viejo
    estados = {d["id"]: d["estado"] for d in client.get(f"/api/empleados/{e['id']}/documentos").json()}
    assert estados == {viejo: "historico", v["contrato"]["documento"]: "ok"}
    import io
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/empleados/{e['id']}/expediente.zip").content)).namelist()
    assert len([n for n in z if "Historial de contratos/" in n]) == 1

    # un indeterminado reemplaza sin historial; pero el determinado vigente sí pasa al historial si se dice que es renovación
    c3 = _contrato(tmp_path, client, e["id"], "por tiempo indeterminado. El trabajador comenzara a prestar servicios el dia 01/02/2025.", "c3.pdf")
    g = dict(c3["grupos"][0], confirmado=True)
    assert "Fecha de fin" not in g["nota"].split("Completado")[0]
    client.post(f"/api/cargas/{c3['id']}/confirmar", json={"grupos": [dict(g, repetido="historial")]})
    assert sorted(d["estado"] for d in client.get(f"/api/empleados/{e['id']}/documentos").json()) == ["historico", "historico", "ok"]
    assert ver()["contrato"] is None  # los indeterminados no vencen

    c4 = _subir(client, tmp_path / "c3.pdf", empleado_id=e["id"])
    g = dict(c4["grupos"][0], confirmado=True)
    assert [x["carga"] for x in c4["repetida"]] == [c3["id"]]  # el mismo archivo
    assert client.post(f"/api/cargas/{c4['id']}/confirmar", json={"grupos": [dict(g, repetido="historial")]}).status_code == 409  # solo a tiempo determinado
    r = client.post(f"/api/cargas/{c4['id']}/confirmar", json={"grupos": [dict(g, repetido="conservar")]}).json()
    assert r["creados"] == 0 and r["conservados"] == 1
    assert sorted(d["estado"] for d in client.get(f"/api/empleados/{e['id']}/documentos").json()) == ["historico", "historico", "ok"]


def test_documento_repetido_en_la_bandeja_pregunta(client, tmp_path):
    e = client.post("/api/empleados", json={"id": "IBM-7002", "nombre": "Leo Luz Paz", "cedula": "V-13.321.321"}).json()
    for i, confirmado in enumerate((True, False, False)):
        c = _contrato(tmp_path, client, e["id"], f"por tiempo indeterminado. Ejemplar {i}", f"b{i}.pdf")
        assert client.post(f"/api/cargas/{c['id']}/confirmar", json={"grupos": [dict(c["grupos"][0], confirmado=confirmado)]}).status_code == 200
    lista = lambda: client.get(f"/api/empleados/{e['id']}/documentos").json()
    p1, p2 = [d["id"] for d in lista() if d["estado"] == "rev"]
    r = client.post(f"/api/documentos/{p1}/validar", json={})
    assert r.status_code == 409 and len(r.json()["detail"]["existentes"]) == 1 and r.json()["detail"]["historial"] is False
    assert client.post(f"/api/documentos/{p1}/validar", json={"repetido": "conservar"}).json()["estado"] == "descartado"
    assert client.post(f"/api/documentos/{p2}/validar", json={"repetido": "reemplazar"}).json()["estado"] == "ok"
    assert sorted((d["id"] == p2, d["estado"]) for d in lista()) == [(False, "reemplazado"), (True, "ok")]
    assert client.patch(f"/api/documentos/{p2}/datos", json={"datos": {"Fecha de fin": "40/01/2020"}}).status_code == 400
    client.patch(f"/api/documentos/{p2}/datos", json={"datos": {"Tipo de contrato": "Tiempo determinado", "Fecha de fin": "01/01/2020"}})
    assert _emp(client, e["id"])["contrato"]["vencido"]


def test_recibo_de_bono_en_el_expediente_va_a_bonos(client, tmp_path):
    """Un recibo de bono escaneado dentro del expediente se reconoce y, al confirmarlo, pasa al registro anual de bonos."""
    from fpdf import FPDF
    d = FPDF()
    d.add_page(); d.set_font("Helvetica", size=12)
    for l in ("RECIBO DE BONO VACACIONAL", "Nombre: VALENTINA MENDOZA DUARTE", "C.I.: V-18.420.912", "Fecha: 15/07/2024", "Recibi conforme"):
        d.cell(0, 10, l, new_x="LMARGIN", new_y="NEXT")
    ruta = tmp_path / "recibo.pdf"
    d.output(str(ruta))
    antes = client.get("/api/empleados/IBM-0640/bonos").json()
    r = client.post("/api/cargas", data={"empleado_id": "IBM-0640"}, files=[("archivos", ("recibo.pdf", open(ruta, "rb"), "application/pdf"))])
    g = client.get(f"/api/cargas/{r.json()['id']}").json()["grupos"]
    assert [x["tipo"] for x in g] == ["bonos"]
    assert dict(g[0]["fields"]) == {"Tipo de bono": "Bono no salarial", "Año": "2024"}  # del bono solo se toma el año
    # el demo ya tiene un bono no salarial de 2024 sin PDF: se detecta como repetido y se pregunta
    url = f"/api/cargas/{r.json()['id']}/confirmar"
    r2 = client.post(url, json={"grupos": [dict(g[0], confirmado=True)]})
    assert r2.status_code == 409 and "Recibo de bono" in r2.json()["detail"]
    res = client.post(url, json={"grupos": [dict(g[0], confirmado=True, repetido="reemplazar")]}).json()
    assert res["bonos"] == 1 and res["creados"] == 0
    despues = client.get("/api/empleados/IBM-0640/bonos").json()
    assert len(despues) == len(antes)  # reemplazó el registro viejo, no lo duplicó
    nuevo = [b for b in despues if b["id"] not in {x["id"] for x in antes}]
    assert len(nuevo) == 1 and nuevo[0]["tipo"] == "Bono no salarial" and nuevo[0]["anio"] == 2024 and nuevo[0]["fecha"] is None and nuevo[0]["tiene_archivo"]
    # no cuenta para el checklist ni aparece en documentos faltantes
    assert "bonos" not in client.get("/api/empleados/IBM-0640").json()["cells"] or client.get("/api/empleados/IBM-0640").json()["cells"]["bonos"] == "na"


def test_registrar_empleado_desde_documento_sin_asignar(client):
    """Un documento de acciones de alguien no registrado: se registra con un clic y se le asocia (y a los demás suyos)."""
    from app.db import SessionLocal
    from app.models import Accion, Bono
    with SessionLocal() as db:
        prop = {"nombre": "Samuel Antonio Carao Mendez", "cedula": "V-24.435.927", "codigo": "006827", "fuente": "listado impreso"}
        a = Accion(anio=2024, tipo="Plan de compra de acciones (ESPP)", pagina=1, pagina_fin=2, nombre_leido=prop["nombre"],
                   cedula_leida=prop["cedula"], codigo_leido="006827", datos={"propuesta": prop, "nuevo": True})
        otro = Bono(anio=2024, tipo="Bono vacacional", pagina=3, nombre_leido="Ilegible", cedula_leida="V-24.435.927")
        db.add_all([a, otro]); db.commit()
        aid, bid = a.id, otro.id
    fila = next(x for x in client.get("/api/acciones/sin-asignar").json() if x["id"] == aid)
    assert fila["nuevo"] and fila["propuesta"]["codigo"] == "006827" and fila["pag"].endswith("pág. 1–2")
    r = client.post(f"/api/acciones/{aid}/registrar-empleado", json={"id": "006827", "nombre": "Samuel Antonio Carao Mendez", "cedula": "V-24.435.927"})
    assert r.status_code == 201, r.text
    assert r.json()["asignados"] == 2  # el de acciones y el bono con su misma cédula
    e = client.get("/api/empleados/006827").json()
    assert e["nombre"] == "Samuel Antonio Carao Mendez" and e["ci"] == "V-24.435.927"
    assert any(b["id"] == bid for b in client.get("/api/empleados/006827/bonos").json())
    assert client.post(f"/api/acciones/{aid}/registrar-empleado", json={"nombre": "Otro", "cedula": "V-24.435.927"}).status_code == 409


def test_girar_pagina_de_la_carga_queda_guardado(client, ejemplos):
    r = client.post("/api/cargas", data={"empleado_id": "IBM-0511"},
                    files=[("archivos", ("a.pdf", open(ejemplos / "Perez_Maria_PDF2.pdf", "rb"), "application/pdf"))])
    cid = r.json()["id"]
    assert client.post(f"/api/cargas/{cid}/pagina/1/girar", json={"grados": -90}).json()["giro"] == 270
    assert client.post(f"/api/cargas/{cid}/pagina/1/girar", json={"grados": 180}).json()["giro"] == 90
    assert client.get(f"/api/cargas/{cid}").json()["paginas"][0]["giro"] == 90
    assert client.get(f"/api/cargas/{cid}/pagina/1.png?ancho=200").status_code == 200
    assert client.post(f"/api/cargas/{cid}/pagina/1/girar", json={"grados": 45}).status_code == 400
    assert client.post(f"/api/cargas/{cid}/pagina/99/girar", json={"grados": 90}).status_code == 404


def test_bonos_desde_anios_anteriores_a_2018(client):
    hoy = __import__("datetime").date.today().year
    assert client.get("/api/bonos/anios").json()[0]["anio"] == 2018
    assert client.put("/api/bonos/primer-anio", json={"anio": 1995}).json()["primer_anio"] == 1995
    anios = [a["anio"] for a in client.get("/api/bonos/anios").json()]
    assert anios[0] == 1995 and anios[-1] == hoy
    assert client.get("/api/acciones/anios").json()[0]["anio"] == 2018  # cada pantalla tiene su propio inicio
    assert client.put("/api/bonos/primer-anio", json={"anio": 1800}).status_code == 400
    # un documento de un año anterior hace aparecer ese año aunque se elija uno posterior
    client.put("/api/bonos/anios/1990", json={"origen": "Físico pendiente", "nota": ""})
    assert client.put("/api/bonos/primer-anio", json={"anio": 2010}).json()["primer_anio"] == 1990


def test_tareas_en_segundo_plano(client, ejemplos):
    r = client.post("/api/cargas", data={"empleado_id": "IBM-0511"},
                    files=[("archivos", ("a.pdf", open(ejemplos / "Perez_Maria_PDF2.pdf", "rb"), "application/pdf"))])
    cid = r.json()["id"]
    t = client.get("/api/tareas").json()
    tarea = next(x for x in t["tareas"] if x["clave"] == f"carga-{cid}")
    assert tarea["url"] == f"revision.html?carga={cid}" and tarea["estado"] in ("procesando", "por_revisar")
    assert {"activas", "tareas"} <= set(t)


def test_registrar_empleado_sin_cedula_y_completarla_despues(client):
    """La cédula no se lee o no aparece: se registra igual, queda el aviso y al completarla se asocia lo que la traía."""
    from app.db import SessionLocal
    from app.models import Accion, Bono
    with SessionLocal() as db:
        a = Accion(anio=2023, tipo="Plan de compra de acciones (ESPP)", pagina=5, nombre_leido="Ana Sin Cedula", cedula_leida="Ilegible",
                   datos={"propuesta": {"nombre": "Ana Sin Cedula", "cedula": ""}, "nuevo": True})
        a2 = Accion(anio=2023, tipo="Plan de compra de acciones (ESPP)", pagina=9, nombre_leido="Luis Tampoco", cedula_leida="Ilegible",
                    datos={"propuesta": {"nombre": "Luis Tampoco", "cedula": ""}, "nuevo": True})
        b = Bono(anio=2022, tipo="Bono vacacional", pagina=1, nombre_leido="Ilegible", cedula_leida="V-19.999.111")
        db.add_all([a, a2, b]); db.commit()
        aid, a2id, bid = a.id, a2.id, b.id
    r = client.post(f"/api/acciones/{aid}/registrar-empleado", json={"nombre": "Ana Sin Cedula", "cedula": ""})
    assert r.status_code == 201, r.text
    eid = r.json()["empleado_id"]
    e = client.get(f"/api/empleados/{eid}").json()
    assert e["sin_cedula"] and e["ci"] == ""
    # dos personas sin cédula no chocan entre sí
    assert client.post("/api/acciones/registrar-nuevos", json={"ids": [a2id]}).json()["creados"] == 1
    avisos = [x for x in client.get("/api/bandeja").json() if x["motivo"] == "sin_cedula"]
    assert {x["emp"] for x in avisos} >= {eid}
    # se completa: desaparece el aviso y se le asocia el bono que traía esa cédula
    r = client.patch(f"/api/empleados/{eid}", json={"cedula": "19999111"})
    assert r.status_code == 200 and r.json()["ci"] == "V-19.999.111" and not r.json()["sin_cedula"]
    assert any(x["id"] == bid for x in client.get(f"/api/empleados/{eid}/bonos").json())
    assert eid not in {x["emp"] for x in client.get("/api/bandeja").json() if x["motivo"] == "sin_cedula"}
    assert client.patch(f"/api/empleados/{eid}", json={"cedula": "V-24.435.927"}).status_code in (200, 409)


def test_cedula_se_escribe_de_cualquier_forma_y_se_guarda_con_v(client):
    for i, (escrita, guardada) in enumerate([("10156639", "V-10.156.639"), ("v 11.222.333", "V-11.222.333"),
                                             ("C.I. 12,345,679", "V-12.345.679"), ("e-81234567", "E-81.234.567")]):
        r = client.post("/api/empleados", json={"nombre": f"Persona Formato {i}", "cedula": escrita})
        assert r.status_code == 201, r.text
        assert r.json()["ci"] == guardada
    eid = r.json()["id"]
    assert client.patch(f"/api/empleados/{eid}", json={"cedula": "9.876.543"}).json()["ci"] == "V-9.876.543"
    assert client.post("/api/empleados", json={"nombre": "Mal Escrita", "cedula": "abc"}).status_code == 400
    assert client.post(f"/api/empleados/{eid}/familiares", json={"parentesco": "hijo", "nombre": "Hijo Formato", "cedula": "30111222",
                                                                 "fecha_nacimiento": "2010-01-01"}).status_code == 201
    hijo = next(h for h in client.get(f"/api/empleados/{eid}").json()["hijos"] if h["nombre"] == "Hijo Formato")
    assert hijo["ci"] == "V-30.111.222"


def test_pdf_de_una_accion_trae_solo_sus_paginas(client, ejemplos):
    """En el expediente se ve solo la parte del empleado, no el PDF completo del lote."""
    import io, shutil
    from pypdf import PdfReader
    from app.config import STORAGE_DIR
    from app.db import SessionLocal
    from app.models import Accion, LoteAccion
    destino = STORAGE_DIR / "acciones" / "prueba_lote.pdf"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(ejemplos / "Perez_Maria_PDF1.pdf", destino)  # varias páginas
    total = len(PdfReader(str(destino)).pages)
    assert total >= 3
    with SessionLocal() as db:
        l = LoteAccion(anio=2021, tipo_bono="ESPP", nombre_archivo="lote.pdf", archivo="acciones/prueba_lote.pdf", paginas=total, estado="listo")
        db.add(l); db.flush()
        a = Accion(anio=2021, tipo="ESPP", lote_id=l.id, pagina=2, pagina_fin=3, empleado_id="IBM-0482")
        db.add(a); db.commit()
        aid = a.id
    r = client.get(f"/api/acciones/{aid}/pdf")
    assert r.status_code == 200 and len(PdfReader(io.BytesIO(r.content)).pages) == 2
    fila = next(x for x in client.get("/api/empleados/IBM-0482/acciones").json() if x["id"] == aid)
    assert fila["pag"].startswith("págs. 2–3")


def test_hojas_seguidas_de_la_misma_persona_se_unen(client):
    from app.db import SessionLocal
    from app.models import Accion, LoteAccion
    with SessionLocal() as db:
        l = LoteAccion(anio=2020, tipo_bono="ESPP", nombre_archivo="u.pdf", paginas=10, estado="listo")
        db.add(l); db.flush()
        a = Accion(anio=2020, tipo="ESPP", lote_id=l.id, pagina=3, pagina_fin=5, empleado_id="IBM-0355", datos={"clases": ["carta", "firmas"]})
        b = Accion(anio=2020, tipo="ESPP", lote_id=l.id, pagina=6, datos={"clases": ["formulario"]})      # sin asignar, seguida
        c = Accion(anio=2020, tipo="ESPP", lote_id=l.id, pagina=9, empleado_id="IBM-0355")               # no seguida: queda aparte
        db.add_all([a, b, c]); db.commit()
        aid, bid, cid = a.id, b.id, c.id
    assert client.post(f"/api/acciones/{bid}/asignar", json={"empleado_id": "IBM-0355"}).status_code == 200
    filas = {x["id"]: x for x in client.get("/api/empleados/IBM-0355/acciones").json() if x["anio"] == 2020}
    assert set(filas) == {aid, cid}
    assert filas[aid]["pagina"] == 3 and filas[aid]["pagina_fin"] == 6 and filas[aid]["pag"].startswith("págs. 3–6")


def test_reverso_en_blanco_no_corta_el_documento(client):
    """Escaneo por las dos caras: la hoja en blanco entre dos partes de un contrato no lo parte en dos,
    pero un papel distinto después de un reverso en blanco no se pega al documento anterior."""
    from app.db import SessionLocal
    from app.models import TipoDocumento
    from app.services.clasificador import clasificar
    from app.services.completitud import tipo_dict
    with SessionLocal() as db:
        tipos = [tipo_dict(t) for t in db.query(TipoDocumento).filter_by(activo=True)]
    for t in tipos:
        t["palabras_clave"], t["campos"] = t["keywords"], t["extraer"]
    relleno = " Clausula del acuerdo entre las partes." * 20
    paginas = [
        {"n": 1, "texto": "CONTRATO DE TRABAJO A TIEMPO INDETERMINADO Entre IBM DE VENEZUELA, S.A. y el contratado" + relleno},
        {"n": 2, "texto": "", "en_blanco": True},
        {"n": 3, "texto": "que en la ejecucion del presente contrato las partes acuerdan" + relleno},
        {"n": 4, "texto": "", "en_blanco": True},
        {"n": 5, "texto": "Manuel Gonzalez / Venezuela / IBM cc 24/07/2006 Asunto: reunion" + relleno},
    ]
    grupos = [(g["tipo"], g["pages"]) for g in clasificar(paginas, tipos)]
    assert ("contrato", [1, 3]) in grupos
    assert (None, [5]) in grupos


def test_cedula_propia_de_empleado_registrado_sin_cedula():
    """Empleado sin cédula en la ficha: su carnet es el que trae su nombre o, si no se leyó ninguno, el único sin nombre."""
    from types import SimpleNamespace as N
    from app.services.cargas import cedula_propia
    emp = N(nombre="Wilmer Antonio Rojas Pérez")
    paginas = [{"n": 1, "texto": "V-5.876.755 REPUBLICA BOLIVARIANA", "carnet": {}},
               {"n": 2, "texto": "V-5.310.152 REPUBLICA BOLIVARIANA", "carnet": {"nombres": "JOSE MANUEL", "apellidos": "MENDOZA MURILLO"}}]
    grupos = [{"tipo": "cedula", "pages": [1]}, {"tipo": "cedula", "pages": [2]}]
    assert cedula_propia(grupos, paginas, emp, []) == "V-5.876.755" and grupos[0].get("propia") and not grupos[1].get("propia")
    # el que trae su nombre manda
    grupos = [{"tipo": "cedula", "pages": [1]}, {"tipo": "cedula", "pages": [2]}]
    assert cedula_propia(grupos, paginas, N(nombre="José Manuel Mendoza Murillo"), []) == "V-5.310.152"
    # dos carnets sin nombre: no se adivina
    paginas[1]["carnet"] = {}
    paginas[1]["texto"] = "V-5.310.152"
    assert cedula_propia([{"tipo": "cedula", "pages": [1]}, {"tipo": "cedula", "pages": [2]}], paginas, emp, []) == ""


def test_pasar_carga_y_documentos_a_otro_empleado(client, ejemplos):
    """Carga clasificada en el empleado equivocado: todo lo que salió de ella pasa al correcto, con sus archivos."""
    from app.config import STORAGE_DIR
    for eid, nombre in (("MOV-1", "Empleado Equivocado"), ("MOV-2", "Empleado Correcto")):
        assert client.post("/api/empleados", json={"id": eid, "nombre": nombre}).status_code == 201
    files = [("archivos", ("a.pdf", open(ejemplos / "Perez_Maria_PDF1.pdf", "rb"), "application/pdf")),
             ("archivos", ("b.pdf", open(ejemplos / "Perez_Maria_PDF2.pdf", "rb"), "application/pdf"))]
    cid = client.post("/api/cargas", data={"empleado_id": "MOV-1"}, files=files).json()["id"]
    carga = client.get(f"/api/cargas/{cid}").json()
    grupos = [dict(g, confirmado=True) for g in carga["grupos"]]
    grupos[0]["fields"] = [["Tipo de contrato", "Tiempo indeterminado"], ["Fecha de inicio", "03/01/2022"], ["Cargo", "Analista"]]
    grupos[-1].update(tipo="__complemento", fields=[["Título", "Varios"]])
    assert client.post(f"/api/cargas/{cid}/confirmar", json={"grupos": grupos}).status_code == 200
    antes = _emp(client, "MOV-1")
    assert antes["ingreso"] == "2022-01-03" and antes["cargo"] == "Analista" and antes["hijos"]
    n = len(client.get("/api/empleados/MOV-1/documentos").json())

    assert client.post(f"/api/cargas/{cid}/mover", json={"empleado_id": "MOV-1"}).status_code == 400
    r = client.post(f"/api/cargas/{cid}/mover", json={"empleado_id": "MOV-2"})
    assert r.status_code == 200 and r.json()["documentos"] == n and r.json()["complementos"] == 1, r.text
    uno, dos = _emp(client, "MOV-1"), _emp(client, "MOV-2")
    assert not uno["ingreso"] and not uno["cargo"] and not uno["hijos"] and uno["pct"] == 0
    assert dos["ingreso"] == "2022-01-03" and dos["cargo"] == "Analista" and len(dos["hijos"]) == len(antes["hijos"])
    assert client.get("/api/empleados/MOV-1/documentos").json() == []
    docs = client.get("/api/empleados/MOV-2/documentos").json()
    assert len(docs) == n and all(d["tiene_archivo"] for d in docs)
    assert client.get(f"/api/documentos/{docs[0]['id']}/pdf").content.startswith(b"%PDF")
    assert not (STORAGE_DIR / "expedientes" / "MOV-1").exists() or not any((STORAGE_DIR / "expedientes" / "MOV-1").iterdir())
    comp = client.get("/api/empleados/MOV-2/complementos").json()
    assert len(comp) == 1 and client.get(f"/api/complementos/{comp[0]['id']}/archivo").status_code == 200

    # un documento suelto y un complemento, de vuelta
    r = client.post(f"/api/documentos/{docs[0]['id']}/mover", json={"empleado_id": "MOV-1"})
    assert r.status_code == 200 and len(client.get("/api/empleados/MOV-1/documentos").json()) == 1
    assert client.post(f"/api/complementos/{comp[0]['id']}/mover", json={"empleado_id": "MOV-1"}).status_code == 200
    assert len(client.get("/api/empleados/MOV-1/complementos").json()) == 1
    assert client.post(f"/api/documentos/{docs[0]['id']}/mover", json={"empleado_id": "NO-EXISTE"}).status_code == 404


def test_bono_solo_guarda_el_anio():
    """De los bonos solo interesa el año: si se escribe la fecha completa se toma su año; sin año no se guarda."""
    import pytest
    from app.services.acciones import ACCIONES, BONOS, fecha_documento
    assert fecha_documento({"Año": "2019"}, BONOS) == 2019
    assert fecha_documento({"Fecha": "15/07/2019"}, BONOS) == 2019
    with pytest.raises(ValueError):
        fecha_documento({"Año": ""}, BONOS)
    assert fecha_documento({"Fecha": "15/07/2019"}, ACCIONES).year == 2019  # las acciones conservan la fecha


def test_pdf_de_bonos_de_varios_anios_se_reparte_por_anio(client, tmp_path):
    """Un PDF de UN empleado con recibos de varios años: cada año se queda solo con sus hojas (no con el PDF completo)."""
    from fpdf import FPDF
    from pypdf import PdfReader
    d = FPDF()
    for lineas in (["RECIBO DE BONO NO SALARIAL", "Periodo 2019", "Fecha: 15/07/2019"], ["continuacion del recibo", "firma del trabajador"],
                   ["RECIBO DE BONO NO SALARIAL", "Periodo 2021"], ["RECIBO DE BONO NO SALARIAL", "Fecha: 10/08/2023"]):
        d.add_page(); d.set_font("Helvetica", size=12)
        for l in lineas:
            d.cell(0, 10, l, new_x="LMARGIN", new_y="NEXT")
    ruta = tmp_path / "bonos_mezclados.pdf"
    d.output(str(ruta))
    antes = {b["id"] for b in client.get("/api/empleados/IBM-0511/bonos").json()}
    r = client.post("/api/bonos/individual", data={"empleado_id": "IBM-0511", "anio": "2019, 2021, 2023, 2025", "tipo_bono": "Bono no salarial"},
                    files={"archivo": ("bonos_mezclados.pdf", open(ruta, "rb"), "application/pdf")})
    assert r.status_code == 201, r.text
    assert r.json()["reparto"] == {"2019": [1, 2], "2021": [3], "2023": [4], "2025": []} and not r.json()["sin_repartir"]
    nuevos = {b["anio"]: b for b in client.get("/api/empleados/IBM-0511/bonos").json() if b["id"] not in antes}
    assert sorted(nuevos) == [2019, 2021, 2023, 2025]
    assert not nuevos[2025]["tiene_archivo"]
    for anio, hojas in ((2019, 2), (2021, 1), (2023, 1)):
        pdf_ = client.get(f"/api/bonos/{nuevos[anio]['id']}/pdf")
        assert pdf_.status_code == 200 and len(PdfReader(__import__("io").BytesIO(pdf_.content)).pages) == hojas
    for b in nuevos.values():
        client.delete(f"/api/bonos/{b['id']}")


def test_bono_sin_anio_se_identifica_en_el_pdf(client, tmp_path):
    """Si no se escribe el año del bono, el sistema lo identifica leyendo el PDF (y reparte las hojas si hay varios)."""
    from fpdf import FPDF

    def hacer(nombre, paginas):
        d = FPDF()
        for lineas in paginas:
            d.add_page(); d.set_font("Helvetica", size=12)
            for l in lineas:
                d.cell(0, 10, l, new_x="LMARGIN", new_y="NEXT")
        ruta = tmp_path / nombre
        d.output(str(ruta))
        return ruta

    def subir(ruta, anio=""):
        archivos = {"archivo": (ruta.name, open(ruta, "rb"), "application/pdf")} if ruta else None
        return client.post("/api/bonos/individual", data={"empleado_id": "IBM-0511", "anio": anio, "tipo_bono": "Bono no salarial"}, files=archivos)

    antes = {b["id"] for b in client.get("/api/empleados/IBM-0511/bonos").json()}
    assert subir(None).status_code == 400  # sin año ni PDF no hay de dónde sacarlo
    assert subir(hacer("vacio.pdf", [["RECIBO DE BONO NO SALARIAL", "sin fecha"]])).status_code == 400
    r = subir(hacer("uno.pdf", [["RECIBO DE BONO NO SALARIAL", "Periodo 2022", "Fecha: 15/07/2022"], ["firma del trabajador"]]))
    assert r.status_code == 201, r.text
    assert r.json()["anios"] == [2022] and r.json()["identificados"] and r.json()["reparto"] is None
    r = subir(hacer("varios.pdf", [["RECIBO DE BONO NO SALARIAL", "Periodo 2019"], ["continuacion"], ["RECIBO DE BONO NO SALARIAL", "Fecha: 10/08/2021"]]))
    assert r.status_code == 201, r.text
    assert r.json()["anios"] == [2019, 2021] and r.json()["reparto"] == {"2019": [1, 2], "2021": [3]}
    nuevos = [b for b in client.get("/api/empleados/IBM-0511/bonos").json() if b["id"] not in antes]
    assert sorted(b["anio"] for b in nuevos) == [2019, 2021, 2022] and all(b["tiene_archivo"] for b in nuevos)
    assert subir(None, "").status_code == 400
    for b in nuevos:
        client.delete(f"/api/bonos/{b['id']}")


def test_pdf_de_bonos_en_otro_anio_se_avisa_y_se_corrige(client, tmp_path):
    """Un PDF subido en el año equivocado: se avisa, se pasa entero al año correcto y se puede eliminar (solo administrador)."""
    from fpdf import FPDF
    from app.config import STORAGE_DIR
    ci = _emp(client, "IBM-0511")["ci"]
    d = FPDF()
    for n in range(3):
        d.add_page(); d.set_font("Helvetica", size=12)
        for l in ("RECIBO DE BONO NO SALARIAL", "Periodo 2021", f"Cedula: {ci}" if n == 0 else "Pagado el 15/12/2021"):
            d.cell(0, 10, l, new_x="LMARGIN", new_y="NEXT")
    ruta = tmp_path / "bonos_2021.pdf"
    d.output(str(ruta))
    antes = {b["id"] for b in client.get("/api/empleados/IBM-0511/bonos").json()}
    r = client.post("/api/bonos/lotes", data={"anio": 2024, "tipo_bono": "Bono no salarial", "origen": "Digital"},
                    files=[("archivos", ("bonos_2021.pdf", open(ruta, "rb"), "application/pdf"))])
    lote = client.get(f"/api/bonos/lotes/{r.json()[0]['id']}").json()
    assert lote["estado"] == "listo" and lote["anio"] == 2024 and lote["anio_leido"] == 2021
    # «Es de 2024»: solo se descarta el aviso
    assert client.put(f"/api/bonos/lotes/{lote['id']}/anio", json={"anio": 2024}).json()["anio_leido"] is None
    # Pasar el PDF entero a 2021: sus registros y su archivo van a ese año
    r = client.put(f"/api/bonos/lotes/{lote['id']}/anio", json={"anio": 2021})
    assert r.status_code == 200 and r.json()["anio"] == 2021
    del_lote = [b for b in client.get("/api/empleados/IBM-0511/bonos").json() if b["id"] not in antes]
    assert del_lote and all(b["anio"] == 2021 and client.get(f"/api/bonos/{b['id']}/pdf").status_code == 200 for b in del_lote)
    from app.db import SessionLocal
    from app.models import LoteBono
    with SessionLocal() as db:
        archivo = db.get(LoteBono, lote["id"]).archivo
    assert archivo.startswith("bonos/2021/") and (STORAGE_DIR / archivo).exists()
    # Un registro suelto también cambia de año
    b = del_lote[0]
    assert client.put(f"/api/bonos/{b['id']}/anio", json={"anio": 2022}).status_code == 200
    assert next(x for x in client.get("/api/empleados/IBM-0511/bonos").json() if x["id"] == b["id"])["anio"] == 2022
    assert client.put(f"/api/bonos/{b['id']}/anio", json={"anio": 1800}).status_code == 400
    # Eliminar el PDF completo: solo el administrador; el PDF va a descartados
    client.post("/api/usuarios", json={"usuario": "rrhh_lotes", "nombre": "RRHH", "rol": "rrhh", "password": "Rrhh.12345"})
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    c.headers["Authorization"] = "Bearer " + c.post("/api/auth/login", json={"usuario": "rrhh_lotes", "password": "Rrhh.12345"}).json()["token"]
    assert c.delete(f"/api/bonos/lotes/{lote['id']}").status_code == 403
    r = client.delete(f"/api/bonos/lotes/{lote['id']}")
    assert r.status_code == 200 and r.json()["registros"] >= 1
    assert client.get(f"/api/bonos/lotes/{lote['id']}").status_code == 404
    assert not (STORAGE_DIR / archivo).exists() and any((STORAGE_DIR / "descartados").glob(f"bonos_lote{lote['id']}_*"))
    assert all(x["id"] != b["id"] for x in client.get("/api/empleados/IBM-0511/bonos").json())
