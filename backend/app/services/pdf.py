"""Lectura de PDF: texto por página (con OCR local opcional), miniaturas y separación."""
import io
import logging
import os
import shutil
import threading
from functools import lru_cache
from pathlib import Path

import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter

from ..config import BASE_DIR, OCR_LANG, TESSERACT_CMD

log = logging.getLogger("rrhh.pdf")
# pdfium no es seguro con varios hilos a la vez: todo acceso pasa por este candado
_PDFIUM = threading.RLock()
MIN_CHARS_TEXTO = 25  # menos que esto = página escaneada sin capa de texto


# Idiomas del OCR dentro del proyecto (el instalador de Tesseract para Windows no siempre trae español)
if (BASE_DIR / "tessdata" / f"{OCR_LANG}.traineddata").exists():
    os.environ.setdefault("TESSDATA_PREFIX", str(BASE_DIR / "tessdata"))


@lru_cache(maxsize=1)
def ocr_disponible() -> bool:
    try:
        import pytesseract
        if TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
        elif not shutil.which("tesseract"):
            defecto = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
            if defecto.exists():
                pytesseract.pytesseract.tesseract_cmd = str(defecto)
        pytesseract.get_tesseract_version()
        return True
    except Exception:  # noqa: BLE001
        return False


def contar_paginas(ruta: Path) -> int:
    return len(PdfReader(str(ruta)).pages)


def texto_paginas(ruta: Path, al_avanzar=None) -> list[dict]:
    """Devuelve [{indice, texto, ocr}] por página. Usa OCR solo si la página no trae texto."""
    salida = []
    with _PDFIUM:
        doc = pdfium.PdfDocument(str(ruta))
        total = len(doc)
        doc.close()
    for i in range(total):
        with _PDFIUM:  # se libera entre páginas para no bloquear las miniaturas
            pdf = pdfium.PdfDocument(str(ruta))
            try:
                pagina = pdf[i]
                texto = pagina.get_textpage().get_text_range() or ""
                imagen = None
                if len(texto.strip()) < MIN_CHARS_TEXTO and ocr_disponible():
                    imagen = pagina.render(scale=300 / 72).to_pil()
            finally:
                pdf.close()
        usado_ocr = False
        if imagen is not None:  # el OCR corre fuera del candado (es lo más lento)
            import pytesseract
            try:
                texto = pytesseract.image_to_string(imagen, lang=OCR_LANG)
            except pytesseract.TesseractError:
                texto = pytesseract.image_to_string(imagen)  # sin paquete de idioma español
            usado_ocr = True
        salida.append({"indice": i, "texto": texto, "ocr": usado_ocr})
        if al_avanzar:
            al_avanzar(i + 1)
    return salida


def leer_carnet(ruta: Path, indice: int) -> dict:
    """Lectura reforzada de una cédula escaneada. {} si no hay OCR o falla (nunca detiene la carga)."""
    if not ocr_disponible():
        return {}
    from .cedula_ocr import leer
    try:
        with _PDFIUM:
            doc = pdfium.PdfDocument(str(ruta))
            try:
                imagen = doc[indice].render(scale=400 / 72).to_pil()
            finally:
                doc.close()
        return leer(imagen)
    except Exception:  # noqa: BLE001
        log.exception("No se pudo reforzar la lectura de la cédula")
        return {}


def leer_tabla_seguro(ruta: Path, indice: int) -> dict | None:
    """Tabla de beneficiarios/familiares de una planilla de seguro escaneada (nunca detiene la carga)."""
    if not ocr_disponible():
        return None
    from .tabla_seguro import PPP, leer
    try:
        with _PDFIUM:
            doc = pdfium.PdfDocument(str(ruta))
            try:
                imagen = doc[indice].render(scale=PPP / 72).to_pil()
            finally:
                doc.close()
        return leer(imagen)
    except Exception:  # noqa: BLE001
        log.exception("No se pudo leer la tabla del seguro")
        return None


def render_png(ruta: Path, indice: int, ancho: int = 900) -> bytes:
    with _PDFIUM:
        pdf = pdfium.PdfDocument(str(ruta))
        try:
            pagina = pdf[indice]
            imagen = pagina.render(scale=ancho / pagina.get_width()).to_pil()
        finally:
            pdf.close()
    buf = io.BytesIO()
    imagen.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def extraer_paginas(origen: list[tuple[Path, int]], destino: Path) -> None:
    """Crea un PDF nuevo con las páginas indicadas [(archivo, indice), ...] en ese orden."""
    escritor = PdfWriter()
    lectores: dict[Path, PdfReader] = {}
    for ruta, indice in origen:
        if ruta not in lectores:
            lectores[ruta] = PdfReader(str(ruta))
        escritor.add_page(lectores[ruta].pages[indice])
    destino.parent.mkdir(parents=True, exist_ok=True)
    with open(destino, "wb") as f:
        escritor.write(f)


def una_pagina(ruta: Path, indice: int) -> bytes:
    escritor = PdfWriter()
    escritor.add_page(PdfReader(str(ruta)).pages[indice])
    buf = io.BytesIO()
    escritor.write(buf)
    return buf.getvalue()
