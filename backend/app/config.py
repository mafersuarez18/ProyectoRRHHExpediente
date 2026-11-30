"""Configuración leída de variables de entorno o del archivo backend/.env."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _env(nombre: str, defecto: str = "") -> str:
    valor = os.getenv(nombre, "").strip()
    return valor or defecto


DATABASE_URL = _env("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'data' / 'rrhh.db').as_posix()}")
STORAGE_DIR = Path(_env("STORAGE_DIR", str(BASE_DIR / "storage"))).resolve()
FRONTEND_DIR = Path(_env("FRONTEND_DIR", str(BASE_DIR.parent / "frontend"))).resolve()
TESSERACT_CMD = _env("TESSERACT_CMD")
OCR_LANG = _env("OCR_LANG", "spa")
UMBRAL_CONFIANZA = int(_env("UMBRAL_CONFIANZA", "90"))
MAX_PDFS_POR_CARGA = int(_env("MAX_PDFS_POR_CARGA", "20"))
SESSION_HOURS = int(_env("SESSION_HOURS", "10"))
VERSION = "0.4.0"

STORAGE_DIR.mkdir(parents=True, exist_ok=True)
if DATABASE_URL.startswith("sqlite:///"):
    Path(DATABASE_URL.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
