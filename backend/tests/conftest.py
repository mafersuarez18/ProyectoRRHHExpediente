"""Las pruebas usan una base y una carpeta temporales: nunca tocan los datos reales."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="rrhh_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(_TMP / "storage")
os.environ["ADMIN_PASSWORD"] = "Prueba.1234"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def ejemplos() -> Path:
    import subprocess
    destino = _TMP / "ejemplos"
    subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "tools" / "generar_ejemplos.py"), str(destino)], check=True,
                   cwd=Path(__file__).resolve().parents[1])
    return destino


@pytest.fixture(scope="session")
def client():
    from app.db import SessionLocal, crear_tablas
    from app.main import app
    from app.seed import sembrar_base, sembrar_demo
    crear_tablas()
    with SessionLocal() as s:
        sembrar_base(s)
        sembrar_demo(s)
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"usuario": "admin", "password": "Prueba.1234"})
        c.headers["Authorization"] = "Bearer " + r.json()["token"]
        yield c
