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
