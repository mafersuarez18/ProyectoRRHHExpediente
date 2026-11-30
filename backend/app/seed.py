"""Datos iniciales.

- sembrar_base(): catálogo de tipos de documento + usuario administrador (se ejecuta solo al iniciar
  si la base está vacía).
- python -m app.seed --demo : agrega 12 empleados FICTICIOS para probar/demostrar.
- python -m app.seed --reset --demo : borra la base y la vuelve a crear con la demo.
"""
import argparse
import os
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from .models import Actividad, AnioBono, Bono, Documento, Empleado, Familiar, LoteBono, TipoDocumento, Usuario
from .security import hash_password

TIPOS = [
    # key, nombre, corto, icon, regla, paginas, palabras clave, datos a extraer, grupo
    ("contrato", "Contrato de trabajo", "Contrato", "description", "obligatorio", "2–12",
     ["Contrato de trabajo", "tiempo indeterminado", "tiempo determinado", "el trabajador"], ["Tipo de contrato", "Cargo", "Fecha de inicio", "Fecha de fin"], ""),
    ("cedula", "Cédula de identidad", "Cédula", "badge", "obligatorio", "1",
     ["Cédula de identidad", "República Bolivariana de Venezuela", "SAIME"], ["Cédula", "Nombre"], ""),
    ("ivss", "Seguro Social (IVSS)", "Seguro Social", "verified_user", "obligatorio", "2",
     ["Instituto Venezolano de los Seguros Sociales", "IVSS", "14-02", "Registro de asegurado", "Seguros Sociales"], ["Cédula", "Fecha de ingreso"], ""),
    ("riesgo", "Notificación de Riesgo Laboral", "Riesgo laboral", "health_and_safety", "obligatorio", "1–10",
     ["Notificación de riesgos", "LOPCYMAT", "INPSASEL", "Notificación de riesgos laborales"], ["Fecha"], ""),
    ("rutagrama", "Rutagrama", "Rutagrama", "route", "obligatorio", "1–4",
     ["Rutagrama", "recorrido habitual del trabajador", "trayecto", "domicilio", "mi recorrido habitual", "Metro de Caracas"], ["Dirección"], ""),
    ("vida", "Seguro de Vida", "Seguro de Vida", "shield", "obligatorio", "1–5",
     ["Póliza", "Seguro de vida", "beneficiarios"], ["Beneficiarios"], "Paquete Seguro de Vida"),
    # Opcional: solo cuenta si el empleado está inscrito en el plan (cambiar a "obligatorio" en Configuración si aplica a todos)
    ("acciones", "Acciones de IBM", "Acciones IBM", "trending_up", "opcional", "1–3",
     ["Employees Stock Purchase Plan"], ["Fecha"], ""),
    # Recibos de bono que vengan dentro del expediente: al confirmarlos pasan a Bonos (por año), no al checklist.
    # Palabras clave específicas a propósito: "bono vacacional" suelto también aparece en las cláusulas del contrato.
    ("bonos", "Recibo de bono", "Recibo bono", "payments", "opcional", "1–2",
     ["Recibo de bono", "Recibo de pago de bono"], ["Tipo de bono", "Fecha"], ""),
    ("matrimonio", "Acta de matrimonio o concubinato", "Acta matrimonio", "favorite", "casado", "1–2",
     ["Acta de matrimonio", "Registro Civil", "contrayentes", "Acta de concubinato", "unión estable de hecho"], ["Nombre del cónyuge", "Cédula del cónyuge", "Fecha"], "Paquete Seguro de Vida"),
    # Sin palabras clave: se reconoce porque es una cédula que no es la del empleado (ver services/cargas.py)
    ("cedula_conyuge", "Cédula del cónyuge o concubino(a)", "Cédula cónyuge", "badge", "opcional", "1",
     [], ["Nombre del cónyuge", "Cédula del cónyuge"], "Paquete Seguro de Vida"),
    ("hijos", "Partida de nacimiento / CI de hijo", "Partidas hijos", "family_restroom", "por_hijo", "1",
     ["Acta de nacimiento", "presentado", "nació"], ["Nombre del hijo", "Fecha de nacimiento"], "Paquete Seguro de Vida"),
]


def sembrar_base(db: Session) -> None:
    if db.query(TipoDocumento).count() == 0:
        for i, (key, nombre, corto, icon, regla, pags, kws, campos, grupo) in enumerate(TIPOS, 1):
            db.add(TipoDocumento(key=key, nombre=nombre, corto=corto, icon=icon, regla=regla, paginas=pags,
                                 palabras_clave=kws, campos=campos, grupo=grupo, orden=i * 10))
    if db.query(Usuario).count() == 0:
        clave = os.getenv("ADMIN_PASSWORD", "Cambiar.2026")
        db.add(Usuario(usuario="admin", nombre="Administrador", rol="admin", password_hash=hash_password(clave)))
        print(f"\n  Usuario inicial creado: usuario: admin   contraseña: {clave}\n  Cámbiela desde Configuración > Usuarios.\n")
    db.commit()


# ---------------- Demo (datos ficticios) ----------------

EMPLEADOS = [
    ("IBM-0482", "María Alejandra Pérez Rodríguez", "V-12.345.678", "Sr. Systems Engineer", "Sistemas e Infraestructura", "2014-05-12", "Casada", "Activo",
     ("Carlos Silva Méndez", "V-11.890.342"), dict(contrato="ok", cedula="ok", ivss="ok", riesgo="ok", rutagrama="falta", vida="ok", matrimonio="rev"),
     [("Luis Fernando Pérez Silva", "2006-01-14", "rev"), ("Sofía Pérez Silva", "2011-06-02", "ok")]),
    ("IBM-0511", "José Gregorio Silva Blanco", "V-15.981.204", "Tech Lead Cloud", "Cloud & AI", "2017-02-03", "Casado", "Activo",
     ("Andreína Torres", "V-16.204.118"), dict(contrato="ok", cedula="ok", ivss="ok", riesgo="ok", rutagrama="ok", vida="ok", matrimonio="ok"),
     [("Samuel Silva Torres", "2014-03-20", "ok")]),
    ("IBM-0640", "Valentina Mendoza Duarte", "V-18.420.912", "HR Business Partner", "Recursos Humanos", "2019-09-18", "Soltera", "Activo",
     None, dict(contrato="ok", cedula="ok", ivss="rev", riesgo="falta", rutagrama="ok", vida="ok"), []),
    ("IBM-0319", "Carlos Eduardo Rivas", "V-10.892.401", "Infrastructure Architect", "Sistemas e Infraestructura", "2009-11-01", "Casado", "Activo",
     ("Mariela Ruiz", "V-11.402.876"), dict(contrato="ok", cedula="ok", ivss="ok", riesgo="ok", rutagrama="ok", vida="falta", matrimonio="ok"),
     [("Diego Rivas Ruiz", "2001-04-10", "ok"), ("Camila Rivas Ruiz", "2006-02-20", "ok"), ("Tomás Rivas Ruiz", "2012-09-01", "ok")]),
    ("IBM-0588", "Elena Coromoto Zambrano", "V-16.711.025", "Data Consultant", "IBM Consulting", "2018-07-14", "Divorciada", "Activo",
     None, dict(contrato="ok", cedula="ok", ivss="falta", riesgo="ok", rutagrama="falta", vida="ok"),
     [("Paola Zambrano", "2008-10-05", "rev"), ("Iván Zambrano", "2013-01-22", "ok")]),
    ("IBM-0402", "Rafael González Mora", "V-14.301.882", "Arquitecto de Soluciones", "Cloud & AI", "2012-03-05", "Casado", "Activo",
     ("Lucía Paredes", "V-14.998.120"), dict(contrato="ok", cedula="ok", ivss="ok", riesgo="ok", rutagrama="ok", vida="ok", matrimonio="ok"),
     [("Ana Victoria González", "2005-12-10", "ok"), ("Andrés González", "2003-07-11", "ok")]),
    ("IBM-0287", "Carmen Yánez Ortega", "V-11.115.340", "Líder Técnico", "IBM Consulting", "2008-06-16", "Casada", "Activo",
     ("Héctor Blanco", "V-10.554.203"), dict(contrato="ok", cedula="rev", ivss="ok", riesgo="ok", rutagrama="ok", vida="ok", matrimonio="falta"),
     [("José Manuel Yánez", "2006-02-08", "ok")]),
    ("IBM-0702", "Andrés Felipe Castillo", "V-19.230.554", "Consultor SAP", "IBM Consulting", "2021-01-11", "Soltero", "Activo",
     None, dict(contrato="ok", cedula="ok", ivss="ok", riesgo="rev", rutagrama="ok", vida="ok"), []),
    ("IBM-0655", "Gabriela Fernández León", "V-17.654.210", "Project Manager", "Operaciones", "2020-02-17", "Casada", "Activo",
     ("Ricardo León", "V-16.887.019"), dict(contrato="rev", cedula="ok", ivss="ok", riesgo="ok", rutagrama="ok", vida="ok", matrimonio="ok"),
     [("Valeria Fernández", "2005-12-30", "ok")]),
    ("IBM-0355", "Luis Alberto Márquez", "V-13.908.776", "Gerente de Ventas", "Ventas", "2011-08-22", "Casado", "Activo",
     ("Patricia Rondón", "V-13.110.452"), dict(contrato="ok", cedula="ok", ivss="ok", riesgo="falta", rutagrama="ok", vida="rev", matrimonio="ok"),
     [("Sebastián Márquez", "1999-05-05", "ok"), ("Isabella Márquez", "2002-11-02", "ok")]),
    ("IBM-0731", "Daniela Rojas Paredes", "V-20.112.983", "Analista de Nómina", "Recursos Humanos", "2022-04-04", "Soltera", "Activo",
     None, dict(contrato="ok", cedula="ok", ivss="ok", riesgo="ok", rutagrama="falta", vida="ok"), [("Martina Rojas", "2019-08-15", "rev")]),
    ("IBM-0298", "Miguel Ángel Herrera", "V-12.876.540", "Especialista de Seguridad", "Sistemas e Infraestructura", "2010-01-18", "Casado", "Egresado",
     ("Rosa Medina", "V-12.004.771"), dict(contrato="ok", cedula="ok", ivss="ok", riesgo="ok", rutagrama="ok", vida="ok", matrimonio="ok"),
     [("Gabriel Herrera", "2000-01-01", "ok")]),
]

# (empleado, tipo, motivo, confianza, detalle) para los documentos "por revisar"
REVISION = {
    ("IBM-0482", "matrimonio"): ("media", 74, "Sello del registro poco legible. Confirmar nombre y cédula del cónyuge."),
    ("IBM-0482", "hijos"): ("fecha", 78, "Confirmar fecha de nacimiento extraída: 14/01/2006 (Luis Fernando Pérez Silva)."),
    ("IBM-0640", "ivss"): ("media", 68, "Escaneo inclinado. Solo se detectó 1 de las 2 páginas esperadas."),
    ("IBM-0655", "contrato"): ("media", 72, "No se pudo determinar si es Tipo A o Tipo B."),
    ("IBM-0588", "hijos"): ("fecha", 76, "Confirmar fecha de nacimiento extraída: 05/10/2008 (Paola Zambrano)."),
    ("IBM-0287", "cedula"): ("media", 71, "Número de cédula parcialmente legible: V-11.11?.340."),
    ("IBM-0731", "hijos"): ("fecha", 80, "Confirmar fecha de nacimiento extraída: 15/08/2019 (Martina Rojas)."),
    ("IBM-0355", "vida"): ("media", 70, "Se esperaban beneficiarios; la página 3 está cortada."),
    ("IBM-0702", "riesgo"): ("media", 66, "Coinciden 1 de 3 palabras clave. Verificar tipo."),
}
DESCONOCIDOS = [("IBM-0482", "PDF 2 · pág. 4", 31), ("IBM-0319", "PDF 1 · pág. 9", 28), ("IBM-0511", "PDF 2 · pág. 3", 35)]
SIN_ASIGNAR = [
    (2019, "GONZALES M. RAFAEL", "V-14.301.88?", "Bono vacacional", 41, "IBM-0402", 88),
    (2020, "YANES CARMEN", "Ilegible", "Bono de fin de año", 12, "IBM-0287", 81),
    (2023, "M. PEREZ R.", "V-12.345.678", "Bono de productividad", 7, "IBM-0482", 96),
    (2024, "CASTILLO ANDRES F", "V-19.23O.554", "Bono vacacional", 63, "IBM-0702", 90),
    (2025, "ROJAS P. DANIELA", "V-20.112.98?", "Bono de fin de año", 19, "IBM-0731", 86),
    (2025, "ZAMBRANO E.", "Ilegible", "Bono especial", 2, "IBM-0588", 74),
]


def sembrar_demo(db: Session) -> None:
    if db.query(Empleado).count():
        print("Ya hay empleados en la base; no se cargó la demo.")
        return
    hoy = date.today()
    for (eid, nombre, ci, cargo, area, ingreso, civil, estado, cony, docs, hijos) in EMPLEADOS:
        e = Empleado(id=eid, nombre=nombre, cedula=ci, cargo=cargo, area=area, fecha_ingreso=date.fromisoformat(ingreso),
                     estado_civil=civil, estado=estado)
        db.add(e)
        if cony:
            db.add(Familiar(empleado=e, parentesco="conyuge", nombre=cony[0], cedula=cony[1]))
        for tipo, st in docs.items():
            if st == "falta":
                continue
            motivo, conf, det = REVISION.get((eid, tipo), (None, 96, ""))
            db.add(Documento(empleado=e, tipo_key=tipo, estado=st, motivo=motivo if st == "rev" else None, confianza=conf,
                             detalle=det if st == "rev" else "", origen="Carga inicial (demo, sin archivo)", validado_por="demo" if st == "ok" else ""))
        for hn, nac, st in hijos:
            f = Familiar(empleado=e, parentesco="hijo", nombre=hn, fecha_nacimiento=date.fromisoformat(nac))
            db.add(f)
            if st != "falta":
                motivo, conf, det = REVISION.get((eid, "hijos"), (None, 95, "")) if st == "rev" else (None, 95, "")
                db.add(Documento(empleado=e, tipo_key="hijos", familiar=f, estado=st, motivo=motivo, confianza=conf, detalle=det,
                                 datos={"Nombre del hijo": hn, "Fecha de nacimiento": date.fromisoformat(nac).strftime("%d/%m/%Y")},
                                 origen="Carga inicial (demo, sin archivo)"))
    db.flush()
    for eid, origen, conf in DESCONOCIDOS:
        db.add(Documento(empleado_id=eid, tipo_key=None, estado="rev", motivo="desconocido", confianza=conf, origen=origen,
                         detalle="No coincide con ningún tipo de documento. Elegir tipo o descartar."))

    # Bonos
    db.add_all([AnioBono(anio=2020, origen="Físico digitalizado"), AnioBono(anio=2021, origen="Físico pendiente", nota="Carpeta física en archivo central")])
    lotes = {}
    for y in range(2018, hoy.year + 1):
        if y == 2021:
            continue
        for tipo, suf in (("Bono vacacional", ""), ("Bono de fin de año", "_B"), ("Bono de productividad", "_C"), ("Bono especial", "_D")):
            if tipo == "Bono de fin de año" and y == hoy.year:
                continue
            if tipo == "Bono de productividad" and y not in (2019, 2023, 2024, 2025):
                continue
            if tipo == "Bono especial" and y != 2025:
                continue
            l = LoteBono(anio=y, tipo_bono=tipo, nombre_archivo=f"Bonos_{y}{suf}.pdf", paginas=0, procesadas=0, estado="listo")
            db.add(l)
            lotes[(y, tipo)] = l
    db.flush()
    for (eid, *_r) in EMPLEADOS:
        e = db.get(Empleado, eid)
        for (y, tipo), l in lotes.items():
            if y < max(2018, e.fecha_ingreso.year) or (e.estado == "Egresado" and y > 2024) or tipo == "Bono especial":
                continue
            if tipo == "Bono de productividad" and y not in (2023, 2025):
                continue
            mes = {"Bono vacacional": 7, "Bono de fin de año": 12, "Bono de productividad": 3}[tipo]
            pag = (sum(map(ord, eid + str(y))) % 50) + 2
            db.add(Bono(lote_id=l.id, anio=y, tipo=tipo, fecha=date(y, mes, 15), pagina=pag, empleado_id=eid, nombre_leido=e.nombre,
                        cedula_leida=e.cedula, coincidencia=100))
    for y, nom, ci, tipo, pag, sug, coin in SIN_ASIGNAR:
        l = lotes.get((y, tipo))
        db.add(Bono(lote_id=l.id if l else None, anio=y, tipo=tipo, pagina=pag, nombre_leido=nom, cedula_leida=ci, sugerido_id=sug, coincidencia=coin))

    for dias, accion, det, eid in [(0, "carga", "Subió 2 PDF (15 páginas)", "IBM-0511"), (0, "validacion", "Validó Cédula de identidad", "IBM-0402"),
                                   (1, "bono", "Subió 1 PDF de Bono vacacional 2026", None), (2, "empleado", "Importó Excel: 3 nuevos, 0 actualizados", None)]:
        db.add(Actividad(usuario="demo", accion=accion, detalle=det, empleado_id=eid, fecha=datetime.now() - timedelta(days=dias, hours=dias * 3 + 1)))
    db.commit()
    print("Demo cargada: 12 empleados ficticios, documentos, bandeja y bonos.")


if __name__ == "__main__":
    from .db import Base, SessionLocal, crear_tablas, engine

    ap = argparse.ArgumentParser(description="Datos iniciales del sistema")
    ap.add_argument("--demo", action="store_true", help="carga empleados ficticios de demostración")
    ap.add_argument("--reset", action="store_true", help="BORRA todas las tablas antes de sembrar")
    args = ap.parse_args()
    if args.reset:
        from . import models  # noqa: F401
        Base.metadata.drop_all(engine)
    crear_tablas()
    with SessionLocal() as s:
        sembrar_base(s)
        if args.demo:
            sembrar_demo(s)
