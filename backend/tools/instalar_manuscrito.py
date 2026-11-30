"""Instala la lectura de escritura a mano (obligatoria): PyTorch (CPU), transformers y el modelo TrOCR.

    .venv\\Scripts\\python tools\\instalar_manuscrito.py

- Versiones fijas en requirements-manuscrito.txt (si cambian tras un git pull, se actualizan solas).
- Descarga ~1,5 GB la primera vez (librerías + modelo). Después todo corre en este equipo: ninguna
  imagen ni dato se envía fuera.
- El modelo queda en backend/modelos/trocr-base-handwritten (no se sube a git).
- Termina con código 1 si no se pudo instalar (sin internet, proxy): reintentar.
"""
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DESTINO = BACKEND / "modelos" / "trocr-base-handwritten"
REPO = "microsoft/trocr-base-handwritten"
REQUISITOS = BACKEND / "requirements-manuscrito.txt"
INDICE_CPU = "https://download.pytorch.org/whl/cpu"


def pip(*args: str) -> None:
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *args], check=True)


def main() -> int:
    lineas = [x.strip() for x in REQUISITOS.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]
    torch = [x for x in lineas if x.startswith("torch")]
    resto = [x for x in lineas if not x.startswith("torch")]
    print("Revisando librerías de escritura a mano (PyTorch CPU, transformers)…")
    pip(*torch, "--index-url", INDICE_CPU)  # solo CPU: no hace falta tarjeta gráfica
    pip(*resto)
    if (DESTINO / "model.safetensors").exists():
        print("El modelo de escritura a mano ya está instalado.")
        return 0
    print(f"Descargando el modelo {REPO} (≈1,3 GB, solo la primera vez)…")
    from huggingface_hub import snapshot_download
    snapshot_download(REPO, local_dir=str(DESTINO),
                      allow_patterns=["*.json", "*.txt", "*.safetensors", "merges.txt", "vocab.json"])
    if not (DESTINO / "model.safetensors").exists():
        raise RuntimeError("la descarga terminó sin el archivo model.safetensors")
    print("Modelo instalado en", DESTINO)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print("ERROR: no se pudo instalar la lectura de escritura a mano:", exc)
        print("Sin esto, los documentos escritos a mano (p. ej. lotes de acciones) no se asignan solos.")
        print("Revise la conexión a internet (pypi.org, download.pytorch.org, huggingface.co) y vuelva a ejecutar.")
        sys.exit(1)
