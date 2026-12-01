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
# Varias páginas se leen a la vez (cada una en su propio Tesseract): cada Tesseract usa un solo núcleo
os.environ.setdefault("OMP_THREAD_LIMIT", "1")
HILOS_OCR = max(2, min(6, (os.cpu_count() or 2) // 2))


# Idiomas del OCR dentro del proyecto (el instalador de Tesseract para Windows no siempre trae español)
if (BASE_DIR / "tessdata" / f"{OCR_LANG}.traineddata").exists():
    os.environ.setdefault("TESSDATA_PREFIX", str(BASE_DIR / "tessdata"))
    # Al usar esta carpeta, Tesseract deja de ver los archivos que trae su instalador: se copian los que
    # hacen falta (osd = detectar páginas giradas; eng = respaldo) si están instalados y faltan aquí.
    for _nombre in ("osd.traineddata", "eng.traineddata"):
        _destino = BASE_DIR / "tessdata" / _nombre
        _origen = Path(r"C:\Program Files\Tesseract-OCR\tessdata") / _nombre
        if not _destino.exists() and _origen.exists():
            try:
                shutil.copyfile(_origen, _destino)
            except OSError:
                pass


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


GIRO_SEGURO = 5  # confianza mínima de Tesseract para enderezar una página sola


def giro_pagina(imagen) -> int:
    """Grados (en el sentido del reloj) que hay que girar una página escaneada para que quede derecha. 0 si no es seguro."""
    import pytesseract
    try:
        chica = imagen.convert("L").resize((imagen.width * 2 // 3, imagen.height * 2 // 3))
        o = pytesseract.image_to_osd(chica, output_type=pytesseract.Output.DICT)
        return o["rotate"] % 360 if o["orientation_conf"] >= GIRO_SEGURO else 0
    except Exception:  # noqa: BLE001 (muy poco texto para saberlo)
        return 0


def leer_pagina(ruta: Path, i: int) -> dict:
    """Texto de UNA página {indice, texto, ocr, giro}: OCR solo si no trae texto; si está girada, la endereza antes.
    Se puede llamar desde varios hilos a la vez (pdfium va con candado; el OCR, que es lo lento, no)."""
    with _PDFIUM:
        doc = pdfium.PdfDocument(str(ruta))
        try:
            pagina = doc[i]
            texto = pagina.get_textpage().get_text_range() or ""
            imagen = None
            if len(texto.strip()) < MIN_CHARS_TEXTO and ocr_disponible():
                imagen = pagina.render(scale=300 / 72).to_pil()
        finally:
            doc.close()
    usado_ocr, giro = False, 0
    if imagen is not None:
        import pytesseract
        if _en_blanco(imagen):  # reverso sin nada escrito: no hace falta leerlo
            return {"indice": i, "texto": "", "ocr": True, "giro": 0, "en_blanco": True}
        giro = giro_pagina(imagen)
        if giro:
            imagen = imagen.rotate(-giro, expand=True, fillcolor="white")
        try:
            texto = pytesseract.image_to_string(imagen, lang=OCR_LANG)
        except pytesseract.TesseractError:
            texto = pytesseract.image_to_string(imagen)  # sin paquete de idioma español
        usado_ocr = True
    return {"indice": i, "texto": texto, "ocr": usado_ocr, "giro": giro}


def _en_blanco(imagen) -> bool:
    """Hoja sin nada (menos de 0,05 % de tinta): típico reverso escaneado."""
    chica = imagen.convert("L").resize((max(1, imagen.width // 6), max(1, imagen.height // 6)))
    oscuros = sum(chica.histogram()[:110])
    return oscuros < chica.width * chica.height * 0.0005


def texto_paginas(ruta: Path, al_avanzar=None) -> list[dict]:
    """Devuelve [{indice, texto, ocr, giro}] por página, en orden (una tras otra)."""
    salida = []
    for i in range(contar_paginas_pdfium(ruta)):
        salida.append(leer_pagina(ruta, i))
        if al_avanzar:
            al_avanzar(i + 1)
    return salida


def contar_paginas_pdfium(ruta: Path) -> int:
    with _PDFIUM:
        doc = pdfium.PdfDocument(str(ruta))
        try:
            return len(doc)
        finally:
            doc.close()


def imagenes_paginas(ruta: Path, dpi: int = 300):
    """Genera (indice, imagen PIL derecha, texto propio del PDF) página por página, sin cargarlas todas en memoria."""
    with _PDFIUM:
        doc = pdfium.PdfDocument(str(ruta))
        total = len(doc)
        doc.close()
    for i in range(total):
        with _PDFIUM:
            doc = pdfium.PdfDocument(str(ruta))
            try:
                pagina = doc[i]
                texto = pagina.get_textpage().get_text_range() or ""
                imagen = pagina.render(scale=dpi / 72).to_pil()
            finally:
                doc.close()
        giro = giro_pagina(imagen) if ocr_disponible() else 0
        if giro:
            imagen = imagen.rotate(-giro, expand=True, fillcolor="white")
        yield i, imagen, texto


def buscar_carnet(ruta: Path, indice: int) -> dict | None:
    """Página con poco texto: ¿es una cédula, quizá girada? {"giro", "texto", "numero"} o None."""
    if not ocr_disponible():
        return None
    from .cedula_ocr import mejor_giro
    try:
        with _PDFIUM:
            doc = pdfium.PdfDocument(str(ruta))
            try:
                imagen = doc[indice].render(scale=400 / 72).to_pil()
            finally:
                doc.close()
        return mejor_giro(imagen)
    except Exception:  # noqa: BLE001
        log.exception("No se pudo buscar un carnet en la página")
        return None


def leer_carnet(ruta: Path, indice: int, giro: int = 0) -> dict:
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
        return leer(imagen.rotate(-giro, expand=True, fillcolor="white") if giro else imagen)
    except Exception:  # noqa: BLE001
        log.exception("No se pudo reforzar la lectura de la cédula")
        return {}


def leer_tabla_seguro(ruta: Path, indice: int, giro: int = 0) -> dict | None:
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
        return leer(imagen.rotate(-giro, expand=True, fillcolor="white") if giro else imagen)
    except Exception:  # noqa: BLE001
        log.exception("No se pudo leer la tabla del seguro")
        return None


def render_png(ruta: Path, indice: int, ancho: int = 900, giro: int = 0) -> bytes:
    with _PDFIUM:
        pdf = pdfium.PdfDocument(str(ruta))
        try:
            pagina = pdf[indice]
            lado = pagina.get_height() if giro in (90, 270) else pagina.get_width()
            imagen = pagina.render(scale=ancho / lado, rotation=giro).to_pil()
        finally:
            pdf.close()
    buf = io.BytesIO()
    imagen.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def extraer_paginas(origen: list[tuple], destino: Path) -> None:
    """Crea un PDF nuevo con las páginas indicadas [(archivo, indice), ...] en ese orden. Un tercer dato es el giro para enderezarla."""
    escritor = PdfWriter()
    lectores: dict[Path, PdfReader] = {}
    for ruta, indice, *giro in origen:
        if ruta not in lectores:
            lectores[ruta] = PdfReader(str(ruta))
        hoja = escritor.add_page(lectores[ruta].pages[indice])
        if giro and giro[0]:
            hoja.rotate(giro[0])
    destino.parent.mkdir(parents=True, exist_ok=True)
    with open(destino, "wb") as f:
        escritor.write(f)


def una_pagina(ruta: Path, indice: int) -> bytes:
    escritor = PdfWriter()
    escritor.add_page(PdfReader(str(ruta)).pages[indice])
    buf = io.BytesIO()
    escritor.write(buf)
    return buf.getvalue()
