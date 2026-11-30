"""Verifica que este equipo tenga todas las tecnologías que el sistema necesita (OCR, escritura a mano...).

    .venv\\Scripts\\python tools\\verificar_requisitos.py

Termina con código 1 si falta algo, e indica cómo instalarlo.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.requisitos import revisar  # noqa: E402


def main() -> int:
    filas = revisar()
    for f in filas:
        print(f"  [{'OK' if f['ok'] else 'FALTA'}] {f['nombre']}: {f['detalle']}")
    faltan = [f for f in filas if not f["ok"]]
    if faltan:
        print("\nFaltan tecnologías necesarias. Para instalarlas:")
        for arreglo in dict.fromkeys(f["arreglo"] for f in faltan):
            print("   ", arreglo)
        print("O simplemente: doble clic en backend\\actualizar.bat")
        return 1
    print("\nTodo lo necesario está instalado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
