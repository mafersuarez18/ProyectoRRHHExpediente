"""Conexión a la base de datos. Pasar de SQLite a PostgreSQL = cambiar DATABASE_URL en .env."""
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DATABASE_URL

ES_SQLITE = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if ES_SQLITE else {},
    pool_pre_ping=True,
)

if ES_SQLITE:
    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def crear_tablas():
    from . import models  # noqa: F401  (registra los modelos)
    Base.metadata.create_all(engine)
    _permitir_carga_sin_empleado()
    _columnas_nuevas()


# Columnas agregadas después de creadas las tablas (create_all no las añade a tablas existentes)
COLUMNAS_NUEVAS = {
    "bonos": {"pagina_fin": "INTEGER", "codigo_leido": "VARCHAR(30)", "datos": "JSON"},
    "acciones": {"pagina_fin": "INTEGER", "codigo_leido": "VARCHAR(30)", "datos": "JSON"},
    "lotes_bono": {"anio_leido": "INTEGER"},
    "lotes_accion": {"anio_leido": "INTEGER"},
}


def _columnas_nuevas():
    insp = inspect(engine)
    # La cédula del empleado puede faltar (registrado desde un documento donde no se leía): se avisa hasta completarla
    if engine.dialect.name == "postgresql":
        if not next(c for c in insp.get_columns("empleados") if c["name"] == "cedula")["nullable"]:
            with engine.begin() as con:
                con.execute(text("ALTER TABLE empleados ALTER COLUMN cedula DROP NOT NULL"))
    for tabla, columnas in COLUMNAS_NUEVAS.items():
        existentes = {c["name"] for c in insp.get_columns(tabla)}
        faltan = {k: v for k, v in columnas.items() if k not in existentes}
        if faltan:
            with engine.begin() as con:
                for nombre, tipo in faltan.items():
                    con.execute(text(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {tipo}"))


def _permitir_carga_sin_empleado():
    """Bases creadas antes de "registrar empleado desde PDF": cargas.empleado_id era obligatorio."""
    col = next(c for c in inspect(engine).get_columns("cargas") if c["name"] == "empleado_id")
    if col["nullable"]:
        return
    if not ES_SQLITE:
        with engine.begin() as con:
            con.execute(text("ALTER TABLE cargas ALTER COLUMN empleado_id DROP NOT NULL"))
        return
    # SQLite no permite cambiar la columna: se copia la tabla
    tabla = Base.metadata.tables["cargas"]
    cols = ", ".join(c.name for c in tabla.columns)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as con:
        con.execute(text("PRAGMA foreign_keys=OFF"))
        con.execute(text("PRAGMA legacy_alter_table=ON"))  # las demás tablas siguen apuntando a "cargas"
        con.execute(text("BEGIN"))
        try:
            con.execute(text("DROP INDEX IF EXISTS ix_cargas_empleado_id"))
            con.execute(text("ALTER TABLE cargas RENAME TO cargas_vieja"))
            tabla.create(con)
            con.execute(text(f"INSERT INTO cargas ({cols}) SELECT {cols} FROM cargas_vieja"))
            con.execute(text("DROP TABLE cargas_vieja"))
            con.execute(text("COMMIT"))
        except Exception:
            con.execute(text("ROLLBACK"))
            raise
        finally:
            con.execute(text("PRAGMA legacy_alter_table=OFF"))
            con.execute(text("PRAGMA foreign_keys=ON"))
