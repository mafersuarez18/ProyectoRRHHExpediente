"""Modelo de datos. Todas las tablas viven en la base local (SQLite o PostgreSQL)."""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Usuario(Base):
    __tablename__ = "usuarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario: Mapped[str] = mapped_column(String(60), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    rol: Mapped[str] = mapped_column(String(20), default="rrhh")  # admin | rrhh | consulta
    password_hash: Mapped[str] = mapped_column(String(200))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Sesion(Base):
    __tablename__ = "sesiones"
    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"))
    expira: Mapped[datetime] = mapped_column(DateTime)
    usuario: Mapped[Usuario] = relationship()


class TipoDocumento(Base):
    """Catálogo configurable. Un tipo nuevo = una fila nueva (desde Configuración)."""
    __tablename__ = "tipos_documento"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    corto: Mapped[str] = mapped_column(String(40))
    icon: Mapped[str] = mapped_column(String(40), default="description")
    # obligatorio | casado (solo si estado civil = casado) | por_hijo (uno por hijo) | opcional
    regla: Mapped[str] = mapped_column(String(20), default="obligatorio")
    paginas: Mapped[str] = mapped_column(String(10), default="1")  # "2" o "1–5"
    palabras_clave: Mapped[list] = mapped_column(JSON, default=list)
    campos: Mapped[list] = mapped_column(JSON, default=list)  # nombres de los datos a extraer
    grupo: Mapped[str] = mapped_column(String(80), default="")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    orden: Mapped[int] = mapped_column(Integer, default=100)


class Empleado(Base):
    __tablename__ = "empleados"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)  # N° de empleado
    nombre: Mapped[str] = mapped_column(String(160))
    cedula: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)  # vacía = falta (no se leyó en el documento)
    cargo: Mapped[str] = mapped_column(String(120), default="")
    area: Mapped[str] = mapped_column(String(120), default="")
    fecha_ingreso: Mapped[date | None] = mapped_column(Date, nullable=True)
    estado_civil: Mapped[str] = mapped_column(String(20), default="Soltero(a)")
    estado: Mapped[str] = mapped_column(String(20), default="Activo")  # Activo | Egresado
    creado: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    familiares: Mapped[list["Familiar"]] = relationship(back_populates="empleado", cascade="all, delete-orphan", order_by="Familiar.id")
    documentos: Mapped[list["Documento"]] = relationship(back_populates="empleado", cascade="all, delete-orphan")
    complementos: Mapped[list["Complemento"]] = relationship(cascade="all, delete-orphan", order_by="Complemento.id")


class Familiar(Base):
    __tablename__ = "familiares"
    id: Mapped[int] = mapped_column(primary_key=True)
    empleado_id: Mapped[str] = mapped_column(ForeignKey("empleados.id", ondelete="CASCADE"), index=True)
    parentesco: Mapped[str] = mapped_column(String(20))  # conyuge | hijo
    nombre: Mapped[str] = mapped_column(String(160))
    cedula: Mapped[str] = mapped_column(String(20), default="")
    fecha_nacimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    empleado: Mapped[Empleado] = relationship(back_populates="familiares")


class Carga(Base):
    """Una carga = los 1–2 PDF escaneados del expediente de un empleado.

    empleado_id vacío = se subió sin elegir empleado: falta identificarlo (o registrarlo como nuevo).
    """
    __tablename__ = "cargas"
    id: Mapped[int] = mapped_column(primary_key=True)
    empleado_id: Mapped[str | None] = mapped_column(ForeignKey("empleados.id", ondelete="CASCADE"), nullable=True, index=True)
    estado: Mapped[str] = mapped_column(String(20), default="procesando")  # procesando | por_revisar | confirmada | error
    archivos: Mapped[list] = mapped_column(JSON, default=list)  # [{nombre, ruta, paginas, bytes}]
    paginas: Mapped[list] = mapped_column(JSON, default=list)  # [{n, archivo, indice, chars, ocr, tipo, conf}]
    grupos: Mapped[list] = mapped_column(JSON, default=list)  # propuesta del clasificador
    total_paginas: Mapped[int] = mapped_column(Integer, default=0)
    procesadas: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    usuario: Mapped[str] = mapped_column(String(60), default="")
    creado: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Documento(Base):
    __tablename__ = "documentos"
    id: Mapped[int] = mapped_column(primary_key=True)
    empleado_id: Mapped[str] = mapped_column(ForeignKey("empleados.id", ondelete="CASCADE"), index=True)
    tipo_key: Mapped[str | None] = mapped_column(ForeignKey("tipos_documento.key"), nullable=True)
    familiar_id: Mapped[int | None] = mapped_column(ForeignKey("familiares.id", ondelete="SET NULL"), nullable=True)
    carga_id: Mapped[int | None] = mapped_column(ForeignKey("cargas.id", ondelete="SET NULL"), nullable=True)
    estado: Mapped[str] = mapped_column(String(15), default="rev")  # ok | rev | reemplazado | historico (contrato a tiempo determinado ya renovado)
    motivo: Mapped[str | None] = mapped_column(String(20), nullable=True)  # media | fecha | desconocido
    detalle: Mapped[str] = mapped_column(Text, default="")
    confianza: Mapped[int] = mapped_column(Integer, default=0)
    datos: Mapped[dict] = mapped_column(JSON, default=dict)
    archivo: Mapped[str | None] = mapped_column(String(400), nullable=True)  # ruta relativa a STORAGE_DIR
    paginas: Mapped[int] = mapped_column(Integer, default=0)
    origen: Mapped[str] = mapped_column(String(160), default="")  # p. ej. "PDF 1 · pág. 1–3"
    validado_por: Mapped[str] = mapped_column(String(60), default="")
    validado_en: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    creado: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    empleado: Mapped[Empleado] = relationship(back_populates="documentos")
    tipo: Mapped[TipoDocumento | None] = relationship()
    familiar: Mapped[Familiar | None] = relationship()


class AnioBono(Base):
    __tablename__ = "anios_bono"
    anio: Mapped[int] = mapped_column(Integer, primary_key=True)
    origen: Mapped[str] = mapped_column(String(40), default="Digital")  # Digital | Físico digitalizado | Físico pendiente | En curso
    nota: Mapped[str] = mapped_column(Text, default="")


class LoteBono(Base):
    """Un PDF de bonos de un año (contiene a muchos empleados)."""
    __tablename__ = "lotes_bono"
    id: Mapped[int] = mapped_column(primary_key=True)
    anio: Mapped[int] = mapped_column(Integer, index=True)
    tipo_bono: Mapped[str] = mapped_column(String(60))
    nombre_archivo: Mapped[str] = mapped_column(String(200))
    archivo: Mapped[str | None] = mapped_column(String(400), nullable=True)
    paginas: Mapped[int] = mapped_column(Integer, default=0)
    procesadas: Mapped[int] = mapped_column(Integer, default=0)
    estado: Mapped[str] = mapped_column(String(20), default="procesando")  # procesando | listo | error
    error: Mapped[str] = mapped_column(Text, default="")
    anio_leido: Mapped[int | None] = mapped_column(Integer, nullable=True)  # año que más aparece en las hojas, si no es el elegido
    creado: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Bono(Base):
    """Un registro de bono (una página de un lote) asignado o no a un empleado."""
    __tablename__ = "bonos"
    id: Mapped[int] = mapped_column(primary_key=True)
    lote_id: Mapped[int | None] = mapped_column(ForeignKey("lotes_bono.id", ondelete="CASCADE"), nullable=True)
    anio: Mapped[int] = mapped_column(Integer, index=True)
    tipo: Mapped[str] = mapped_column(String(60))
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    pagina: Mapped[int] = mapped_column(Integer, default=0)
    empleado_id: Mapped[str | None] = mapped_column(ForeignKey("empleados.id", ondelete="SET NULL"), nullable=True, index=True)
    nombre_leido: Mapped[str] = mapped_column(String(160), default="")
    cedula_leida: Mapped[str] = mapped_column(String(30), default="")
    sugerido_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
    coincidencia: Mapped[int] = mapped_column(Integer, default=0)
    pagina_fin: Mapped[int | None] = mapped_column(Integer, nullable=True)  # si ocupa varias páginas seguidas
    codigo_leido: Mapped[str | None] = mapped_column(String(30), nullable=True, default="")  # N° de empleado leído
    datos: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)  # propuesta para registrar al empleado, etc.
    lote: Mapped[LoteBono | None] = relationship()


class AnioAccion(Base):
    """Igual que AnioBono, para el beneficio de acciones."""
    __tablename__ = "anios_accion"
    anio: Mapped[int] = mapped_column(Integer, primary_key=True)
    origen: Mapped[str] = mapped_column(String(40), default="Digital")
    nota: Mapped[str] = mapped_column(Text, default="")


class LoteAccion(Base):
    """Un PDF del beneficio de acciones de un año (puede contener a muchos empleados)."""
    __tablename__ = "lotes_accion"
    id: Mapped[int] = mapped_column(primary_key=True)
    anio: Mapped[int] = mapped_column(Integer, index=True)
    tipo_bono: Mapped[str] = mapped_column(String(60))  # mismo nombre que en LoteBono: comparten servicio y pantalla
    nombre_archivo: Mapped[str] = mapped_column(String(200))
    archivo: Mapped[str | None] = mapped_column(String(400), nullable=True)
    paginas: Mapped[int] = mapped_column(Integer, default=0)
    procesadas: Mapped[int] = mapped_column(Integer, default=0)
    estado: Mapped[str] = mapped_column(String(20), default="procesando")
    error: Mapped[str] = mapped_column(Text, default="")
    anio_leido: Mapped[int | None] = mapped_column(Integer, nullable=True)
    creado: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Accion(Base):
    """Un registro del beneficio de acciones, asignado o no a un empleado."""
    __tablename__ = "acciones"
    id: Mapped[int] = mapped_column(primary_key=True)
    lote_id: Mapped[int | None] = mapped_column(ForeignKey("lotes_accion.id", ondelete="CASCADE"), nullable=True)
    anio: Mapped[int] = mapped_column(Integer, index=True)
    tipo: Mapped[str] = mapped_column(String(60))
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    pagina: Mapped[int] = mapped_column(Integer, default=0)
    empleado_id: Mapped[str | None] = mapped_column(ForeignKey("empleados.id", ondelete="SET NULL"), nullable=True, index=True)
    nombre_leido: Mapped[str] = mapped_column(String(160), default="")
    cedula_leida: Mapped[str] = mapped_column(String(30), default="")
    sugerido_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
    coincidencia: Mapped[int] = mapped_column(Integer, default=0)
    pagina_fin: Mapped[int | None] = mapped_column(Integer, nullable=True)  # si ocupa varias páginas seguidas
    codigo_leido: Mapped[str | None] = mapped_column(String(30), nullable=True, default="")  # N° de empleado leído
    datos: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)  # propuesta para registrar al empleado, etc.
    lote: Mapped[LoteAccion | None] = relationship()


class Ajuste(Base):
    """Valores internos del sistema (p. ej. qué versión del catálogo ya se aplicó)."""
    __tablename__ = "ajustes"
    clave: Mapped[str] = mapped_column(String(40), primary_key=True)
    valor: Mapped[str] = mapped_column(String(200), default="")


class Complemento(Base):
    """Carpeta de complemento: documentos varios del empleado que no forman parte del checklist
    (no se clasifican ni cuentan para la completitud)."""
    __tablename__ = "complementos"
    id: Mapped[int] = mapped_column(primary_key=True)
    empleado_id: Mapped[str] = mapped_column(ForeignKey("empleados.id", ondelete="CASCADE"), index=True)
    titulo: Mapped[str] = mapped_column(String(160))
    descripcion: Mapped[str] = mapped_column(Text, default="")
    nombre_original: Mapped[str] = mapped_column(String(200), default="")
    archivo: Mapped[str] = mapped_column(String(400))  # ruta relativa a STORAGE_DIR
    tipo_mime: Mapped[str] = mapped_column(String(60), default="application/pdf")
    paginas: Mapped[int] = mapped_column(Integer, default=0)
    bytes: Mapped[int] = mapped_column(Integer, default=0)
    origen: Mapped[str] = mapped_column(String(160), default="")  # "Subido a mano" o "PDF 2 · pág. 4"
    subido_por: Mapped[str] = mapped_column(String(60), default="")
    creado: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Actividad(Base):
    __tablename__ = "actividad"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)
    usuario: Mapped[str] = mapped_column(String(60), default="")
    accion: Mapped[str] = mapped_column(String(40))  # carga | validacion | bono | empleado | config
    detalle: Mapped[str] = mapped_column(Text, default="")
    empleado_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
