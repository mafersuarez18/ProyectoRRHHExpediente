"""Lectura de texto escrito a mano con TrOCR (modelo abierto de Microsoft) que corre en este equipo.

Es opcional: si el modelo o las librerías no están instalados, `disponible()` devuelve False y el sistema
sigue funcionando solo con Tesseract (que lee bien lo impreso, pero mal lo manuscrito).
Nada sale del equipo: el modelo se descarga una vez a backend/modelos/ (ver tools/instalar_manuscrito.py).
"""
import logging
import re
import threading
from functools import lru_cache

from ..config import BASE_DIR

log = logging.getLogger("rrhh.manuscrito")
MODELO = BASE_DIR / "modelos" / "trocr-base-handwritten"
_LOCK = threading.Lock()  # el modelo no se usa desde varios hilos a la vez


@lru_cache(maxsize=1)
def disponible() -> bool:
    if not (MODELO / "model.safetensors").exists():
        return False
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


@lru_cache(maxsize=1)
def _modelo():
    import torch
    from transformers import TrOCRProcessor, VisionEncoderDecoderModel
    from transformers.utils import logging as hf_logging
    hf_logging.set_verbosity_error()
    torch.set_num_threads(max(1, (torch.get_num_threads() or 2)))
    proc = TrOCRProcessor.from_pretrained(str(MODELO))
    modelo = VisionEncoderDecoderModel.from_pretrained(str(MODELO))
    modelo.eval()
    log.info("Modelo de escritura a mano cargado")
    return proc, modelo


def leer(imagen) -> str:
    """Una línea de texto manuscrito (imagen PIL recortada) → texto. '' si no está disponible."""
    if not disponible() or imagen is None or imagen.width < 20 or imagen.height < 10:
        return ""
    import torch
    with _LOCK:
        proc, modelo = _modelo()
        pv = proc(images=imagen.convert("RGB"), return_tensors="pt").pixel_values
        with torch.no_grad():
            salida = modelo.generate(pv, max_new_tokens=28, num_beams=1)
        return proc.batch_decode(salida, skip_special_tokens=True)[0].strip()


# Correcciones típicas al leer números escritos a mano
_A_DIGITO = str.maketrans({"O": "0", "o": "0", "Q": "0", "D": "0", "Ø": "0", "ø": "0", "l": "1", "I": "1", "i": "1", "|": "1",
                           "!": "1", "Z": "2", "z": "2", "S": "5", "s": "5", "B": "8", "g": "9", "q": "9", "T": "7", "+": "7"})


def digitos(texto: str) -> str:
    """'24435 92+4.' → '24435927' (aprox.). Solo dígitos, tras corregir letras que parecen números."""
    return re.sub(r"\D", "", (texto or "").translate(_A_DIGITO))


def nombre(texto: str) -> str:
    """Limpia un nombre leído: quita signos sueltos y pone mayúscula inicial."""
    t = re.sub(r"[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ' -]", " ", texto or "")
    palabras = [p for p in t.split() if len(p) > 1 or p.lower() in ("y",)]
    while palabras and palabras[0].lower() == "y":  # "y" solo vale entre apellidos, no al principio ni al final
        palabras.pop(0)
    while palabras and palabras[-1].lower() == "y":
        palabras.pop()
    return " ".join("y" if p.lower() == "y" else p.capitalize() for p in palabras)[:160]
