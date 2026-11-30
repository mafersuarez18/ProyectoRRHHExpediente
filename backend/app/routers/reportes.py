"""Reportes descargables en Excel."""
from datetime import date

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..models import Empleado, TipoDocumento, Usuario
from ..security import usuario_actual
from ..services import excel
from ..services.completitud import ANUALES, empleado_dict

router = APIRouter(prefix="/api/reportes", tags=["reportes"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ESTADO = {"ok": "Tiene", "rev": "Por revisar", "falta": "FALTA", "na": "No aplica"}


def _descarga(data: bytes, nombre: str) -> Response:
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


def _datos(db: Session):
    tipos = db.query(TipoDocumento).filter_by(activo=True).filter(TipoDocumento.key.notin_(ANUALES)).order_by(TipoDocumento.orden).all()
    emps = (db.query(Empleado).options(selectinload(Empleado.familiares), selectinload(Empleado.documentos))
            .filter(Empleado.estado == "Activo").order_by(Empleado.nombre).all())
    return tipos, [(e, empleado_dict(e, tipos)) for e in emps]


@router.get("/faltantes.xlsx")
def faltantes(tipo: str | None = None, incluir_revision: bool = False, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    tipos, emps = _datos(db)
    malos = {"falta", "rev"} if incluir_revision else {"falta"}
    filas = []
    for e, d in emps:
        if tipo and d["cells"].get(tipo) not in malos:
            continue
        pend = [i["label"] for i in d["items"] if i["st"] in malos]
        if not tipo and not pend:
            continue
        filas.append([e.id, e.nombre, e.cedula, e.area, f"{d['pct']}%"] + [ESTADO[d["cells"].get(t.key, "na")] for t in tipos] + ["; ".join(pend)])
    data = excel.libro("Faltantes", ["N° empleado", "Nombre", "Cédula", "Área", "Completitud"] + [t.corto for t in tipos] + ["Pendientes"], filas)
    return _descarga(data, f"faltantes_{date.today():%Y%m%d}.xlsx")


def _edad(nac: date, hoy: date) -> int:
    return hoy.year - nac.year - ((hoy.month, hoy.day) < (nac.month, nac.day))


def _cumple21(nac: date) -> date:
    try:
        return nac.replace(year=nac.year + 21)
    except ValueError:  # 29 de febrero
        return nac.replace(year=nac.year + 21, day=28)


@router.get("/indicadores.xlsx")
def indicadores(db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    hoy = date.today()
    _, emps = _datos(db)
    filas = []
    for e, d in emps:
        for h in d["hijos"]:
            if not h["nac"]:
                filas.append([e.id, e.nombre, h["nombre"], "", "", "", "Sin fecha de nacimiento", ESTADO[h["doc"]]])
                continue
            nac = date.fromisoformat(h["nac"])
            c21, edad = _cumple21(nac), _edad(nac, hoy)
            dias = (c21 - hoy).days
            estado = "21 años o más" if edad >= 21 else f"Cumple 21 en {dias} días" if dias <= 90 else "Menor de 21"
            filas.append([e.id, e.nombre, h["nombre"], nac.strftime("%d/%m/%Y"), edad, c21.strftime("%d/%m/%Y"), estado, ESTADO[h["doc"]]])
    data = excel.libro("Hijos y seguro", ["N° empleado", "Empleado", "Hijo(a)", "Nacimiento", "Edad", "Cumple 21", "Estado seguro", "Partida/CI"], filas)
    return _descarga(data, f"indicadores_seguro_{hoy:%Y%m%d}.xlsx")
