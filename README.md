# Expedientes RRHH · IBM Venezuela

Sistema local para digitalizar los expedientes del personal. Hace lo siguiente:

- Sube 1–2 PDF por empleado; el sistema separa y clasifica cada documento y alguien lo confirma.
- Calcula los documentos faltantes.
- Asocia los bonos desde 2018.
- Avisa de los hijos que cumplen 21 años (seguro).

**Todo corre en un servidor interno: no usa servicios en la nube ni IA externa.**

```
ProyectoRRHHexpedientes/
├── backend/            API en Python (FastAPI + SQLAlchemy)
│   ├── app/
│   │   ├── main.py             arranque del servidor (sirve también el frontend)
│   │   ├── config.py           lee backend/.env
│   │   ├── db.py               conexión a la base de datos
│   │   ├── models.py           tablas
│   │   ├── security.py         login, sesiones, roles
│   │   ├── seed.py             datos iniciales y demo ficticia
│   │   ├── routers/            endpoints /api/...
│   │   └── services/
│   │       ├── clasificador.py  ← reglas de "huellas" (palabras clave) y extracción
│   │       ├── cargas.py        procesar y confirmar los PDF de un expediente
│   │       ├── completitud.py   reglas de faltantes
│   │       ├── bonos.py         lotes de bonos por año
│   │       ├── pdf.py           texto, OCR local, miniaturas, separar páginas
│   │       └── excel.py         importación/exportación
│   ├── tests/          pruebas automáticas (pytest)
│   ├── tools/generar_ejemplos.py   PDF ficticios para probar
│   ├── iniciar.bat     doble clic para arrancar en Windows
│   └── .env.example    configuración (copiar como .env)
├── frontend/           pantallas (HTML + JS, sin compilación) conectadas a la API
└── prototipo/          maqueta estática original (solo para presentaciones)
```

## Instalar en una computadora nueva

Requisitos: Python 3.11 o superior y PostgreSQL 16 o superior. Luego:

```
git clone https://github.com/mafersuarez18/ProyectoRRHHExpediente.git
cd ProyectoRRHHExpediente
powershell -ExecutionPolicy Bypass -File backend\instalar.ps1
```

El instalador pide la clave de `postgres` y deja todo listo: base de datos, demo, pruebas y acceso directo. Para hacerlo con Claude Code, ver [INSTALAR_CON_CLAUDE.md](INSTALAR_CON_CLAUDE.md).

## Uso diario

- **Abrir:** acceso directo **"Expedientes RRHH"** del escritorio ([backend/abrir.vbs](backend/abrir.vbs)). Si el servidor está apagado, lo enciende en segundo plano. Para volver a crear el acceso directo: `powershell -ExecutionPolicy Bypass -File backend\crear_acceso_directo.ps1`.
- **Apagar:** `backend\detener.bat`.
- **Registro del servidor:** `backend\logs\servidor.log`.

## Arrancar manualmente (alternativa)

1. Instale Python 3.11 o superior.
2. Haga doble clic en `backend/iniciar.bat`. La primera vez instala las dependencias.
3. Se abre http://127.0.0.1:8000. Entre con:
   - Usuario: `admin`
   - Contraseña: `Cambiar.2026`

   Cambie esa contraseña en *Configuración → Usuarios*.

Para cargar los **12 empleados ficticios de demostración** en una base vacía:

```
cd backend
.venv\Scripts\python -m app.seed --demo
```

Para empezar de cero, ejecute `--reset --demo` (este comando **borra la base**).

## Conectar la base de datos (PostgreSQL)

Por defecto el sistema usa SQLite (`backend/data/rrhh.db`) para funcionar sin instalar nada. Para producción, use PostgreSQL:

1. Instale PostgreSQL en el servidor interno y cree la base y el usuario:
   ```sql
   CREATE USER rrhh WITH PASSWORD 'una-clave-segura';
   CREATE DATABASE expedientes OWNER rrhh;
   ```
2. En `backend/.env` escriba:
   ```
   DATABASE_URL=postgresql+psycopg://rrhh:una-clave-segura@localhost:5432/expedientes
   STORAGE_DIR=D:\ExpedientesRRHH\archivos
   ```
3. Reinicie `iniciar.bat`. Las tablas, el catálogo de documentos y el usuario `admin` se crean solos.

No hay que cambiar código. Toda la aplicación usa SQLAlchemy, así que funciona igual con los dos motores.

> **Cambios de estructura:** hoy las tablas se crean con `create_all` (solo crea las tablas que faltan, no modifica las existentes). Cuando se agreguen columnas con datos reales ya cargados, conviene incorporar **Alembic** para migraciones.

## OCR (páginas escaneadas sin texto)

- Si el escáner genera **"PDF buscable"** (con OCR), no hace falta nada más.
- Si no, instale **Tesseract** con el idioma español en el servidor (por ejemplo, `C:\Program Files\Tesseract-OCR`). Si no queda en el PATH, indique la ruta en `TESSERACT_CMD` dentro de `.env`.
- *Configuración → Almacenamiento* muestra si el OCR está activo.

## Ajustar la clasificación con los escaneos reales

Las palabras clave de cada documento se editan en **Configuración → Tipos de documento**. Ahí mismo, **"Probar reconocimiento"** muestra qué páginas detecta un PDF de muestra.

Reglas del clasificador ([clasificador.py](backend/app/services/clasificador.py)):

- Gana el tipo con más palabras clave encontradas. La confianza va de 50% a 95% según cuántas coincidan.
- Una página sin coincidencias continúa el documento anterior, hasta el máximo de páginas del tipo (columna "Págs.").
- Los datos (cédulas, fechas, "Campo: valor") se extraen con expresiones regulares.
- Nada se guarda sin que una persona lo confirme. Lo que no se confirma va a la **Bandeja de revisión**.

Si se cambia el catálogo por defecto en `app/seed.py` (tipos o palabras clave nuevas), aplíquelo a una base que ya existe con:

```
cd backend
.venv\Scripts\python tools\actualizar_catalogo.py
```

Este comando también crea las tablas nuevas. Solo agrega cosas: no borra ni modifica lo que se haya editado en Configuración.

## Carpeta de complemento

Cada empleado tiene una pestaña **Complemento** para documentos varios (constancias, cartas, certificados…), en PDF, JPG o PNG. Estos documentos no se clasifican ni cuentan para la completitud. En la revisión de una carga también se puede mandar una página a esta carpeta.

## Pruebas

```
cd backend
.venv\Scripts\python -m pytest -q
```

Las pruebas usan una base temporal y no tocan los datos reales.

## API

La documentación interactiva de todos los endpoints está en http://127.0.0.1:8000/api/docs.

| Área | Endpoints principales |
|---|---|
| Sesión | `POST /api/auth/login`, `POST /api/auth/logout` |
| Datos de pantallas | `GET /api/bootstrap`, `GET /api/actividad` |
| Empleados | `GET/POST /api/empleados`, `PATCH /api/empleados/{id}`, `POST /api/empleados/importar`, `GET /api/empleados/{id}/expediente.zip` |
| Familia | `POST/PATCH/DELETE /api/empleados/{id}/familiares` |
| Carga de PDF | `POST /api/cargas`, `GET /api/cargas/{id}`, `POST /api/cargas/{id}/confirmar` |
| Documentos | `GET /api/documentos/{id}/pdf`, `POST /api/documentos/{id}/validar`, `GET /api/bandeja` |
| Bonos | `GET /api/bonos/anios`, `POST /api/bonos/lotes`, `GET /api/bonos/sin-asignar`, `POST /api/bonos/{id}/asignar` |
| Configuración | `GET/POST/PATCH /api/tipos`, `POST /api/tipos/probar`, `/api/usuarios`, `GET /api/sistema` |
| Reportes | `GET /api/reportes/faltantes.xlsx`, `GET /api/reportes/indicadores.xlsx` |

## Roles

| Rol | Puede |
|---|---|
| Administrador | Todo, incluida la configuración y los usuarios |
| Recursos Humanos | Cargar, revisar, corregir y consultar |
| Solo consulta | Ver y descargar |

## Pendiente / siguientes pasos

- [ ] Ajustar las palabras clave con los escaneos reales (contrato tipo A/B, etc.).
- [ ] Instalar Tesseract o confirmar que el escáner genera PDF buscable.
- [ ] Pasar a PostgreSQL y definir el respaldo diario de la base y de `STORAGE_DIR`.
- [ ] Alembic para migraciones cuando haya datos reales.
- [ ] En la pantalla de revisión: mover una página de un documento a otro (hoy solo se puede cambiar el tipo o descartar).
- [ ] Copiar Tailwind y las fuentes al servidor para que el frontend funcione sin internet (hoy se cargan de un CDN).
- [ ] Borrar la carpeta `prototipo/` cuando ya no se usen las presentaciones sin servidor (queda en el historial de git).
- [ ] Publicarlo en la red interna (hoy escucha solo en `127.0.0.1`). Para eso: `--host 0.0.0.0` detrás de HTTPS (IIS o nginx).
