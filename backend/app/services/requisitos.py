"""Revisa que estén instaladas todas las tecnologías locales que el sistema necesita para leer documentos.

Lo usan: tools/verificar_requisitos.py (instalador, actualizar.bat, git pull) y Configuración → Almacenamiento.
"""
import re

from ..config import BASE_DIR, OCR_LANG

TESSERACT_MINIMO = (5, 4)


def _tesseract() -> tuple[bool, str]:
    from . import pdf
    if not pdf.ocr_disponible():
        return False, "No instalado"
    import pytesseract
    ver = str(pytesseract.get_tesseract_version())
    m = re.match(r"v?(\d+)\.(\d+)", ver)
    ok = bool(m) and (int(m.group(1)), int(m.group(2))) >= TESSERACT_MINIMO
    return ok, ver if ok else f"{ver} (se necesita 5.4 o superior)"


def _importa(modulo: str) -> tuple[bool, str]:
    try:
        m = __import__(modulo)
        return True, getattr(m, "__version__", "instalado")
    except Exception:  # noqa: BLE001
        return False, "No instalado"


def _archivo(ruta) -> tuple[bool, str]:
    return (True, "presente") if ruta.exists() else (False, "Falta")


def revisar() -> list[dict]:
    """[{nombre, ok, detalle, arreglo}] de cada requisito."""
    from . import manuscrito
    tess = BASE_DIR / "tessdata"
    filas = [
        ("Tesseract OCR 5.4 (texto impreso escaneado)", _tesseract(), "powershell -ExecutionPolicy Bypass -File backend\\tools\\instalar_ocr.ps1"),
        (f"Idioma español de Tesseract ({OCR_LANG})", _archivo(tess / f"{OCR_LANG}.traineddata"), "viene en el repositorio: git pull"),
        ("Detección de páginas giradas (osd)", _archivo(tess / "osd.traineddata"), "se copia sola al iniciar si Tesseract está instalado"),
        ("NumPy (limpieza de tablas escaneadas)", _importa("numpy"), "backend\\.venv\\Scripts\\python -m pip install -r backend\\requirements.txt"),
        ("PyTorch CPU (escritura a mano)", _importa("torch"), "backend\\.venv\\Scripts\\python backend\\tools\\instalar_manuscrito.py"),
        ("Transformers (escritura a mano)", _importa("transformers"), "backend\\.venv\\Scripts\\python backend\\tools\\instalar_manuscrito.py"),
        ("Modelo TrOCR de letra manuscrita (~1,3 GB)", _archivo(manuscrito.MODELO / "model.safetensors"), "backend\\.venv\\Scripts\\python backend\\tools\\instalar_manuscrito.py"),
    ]
    return [{"nombre": n, "ok": ok, "detalle": det, "arreglo": arr} for n, (ok, det), arr in filas]
