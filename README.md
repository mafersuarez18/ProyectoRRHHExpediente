# Expedientes RRHH · IBM Venezuela

Sistema local para digitalizar los expedientes del personal. Hace lo siguiente:

- Sube uno o varios PDF por empleado (hasta 20 a la vez); el sistema separa y clasifica cada documento y alguien lo confirma.
- Calcula los documentos faltantes.
- Asocia los bonos y el beneficio de acciones por año (el primer año se elige en la pantalla; por defecto 2018).
- Registra empleados nuevos a partir de sus PDF.
- Avisa si está la cédula del cónyuge pero falta el acta de matrimonio o concubinato.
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
│   │       ├── bonos.py         lotes por año (bonos y acciones)
│   │       ├── acciones.py      pasa un documento de acciones de un expediente a su año
│   │       ├── identidad.py     propone de quién son los PDF subidos sin empleado
│   │       ├── pdf.py           texto, OCR local, miniaturas, separar páginas
│   │       └── excel.py         importación/exportación
│   ├── tests/          pruebas automáticas (pytest)
│   ├── tools/          scripts de apoyo (OCR, escritura a mano, acceso directo, verificar, ejemplos)
│   ├── hooks/          revisión automática después de cada git pull
│   ├── instalar.ps1    instalar desde cero
│   ├── actualizar.bat  actualizar (git pull + tecnologías)
│   ├── detener.bat     apagar el servidor
│   ├── abrir.vbs       lo usa el acceso directo del escritorio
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

## Actualizar una computadora donde ya está instalado

Doble clic en `backend\actualizar.bat` (apaga, `git pull`, revisa dependencias y OCR, y vuelve a abrir). También sirve `backend\detener.bat`, `git pull` y el acceso directo: la base y el catálogo se actualizan solos al arrancar. Los datos no viajan por git.

## Uso diario

- **Abrir:** acceso directo **"Expedientes RRHH"** del escritorio ([backend/abrir.vbs](backend/abrir.vbs)). Si el servidor está apagado, lo enciende en segundo plano. Para volver a crear el acceso directo: `powershell -ExecutionPolicy Bypass -File backend\tools\crear_acceso_directo.ps1`.
- **Apagar:** `backend\detener.bat`.
- **Registro del servidor:** `backend\logs\servidor.log`.

## Arrancar manualmente (alternativa)

Con el sistema ya instalado (`instalar.ps1`), desde la carpeta `backend`:

```
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Se abre en http://127.0.0.1:8000. Entre con:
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
3. Reinicie el sistema (`backend\detener.bat` y luego el acceso directo). Las tablas, el catálogo de documentos y el usuario `admin` se crean solos.

No hay que cambiar código. Toda la aplicación usa SQLAlchemy, así que funciona igual con los dos motores.

> **Cambios de estructura:** hoy las tablas se crean con `create_all` (solo crea las tablas que faltan, no modifica las existentes). Cuando se agreguen columnas con datos reales ya cargados, conviene incorporar **Alembic** para migraciones.

## OCR (páginas escaneadas sin texto)

- Si el escáner genera **"PDF buscable"** (con OCR), no hace falta nada más.
- Si no, instale **Tesseract** (`winget install -e --id UB-Mannheim.TesseractOCR`). El idioma español ya viene en `backend/tessdata`; `instalar.ps1` y `actualizar.bat` instalan Tesseract si falta. Si ya había una carga sin leer, use **Volver a leer** en su revisión. Si no queda en el PATH, indique la ruta en `TESSERACT_CMD` dentro de `.env`.
- *Configuración → Almacenamiento* muestra si el OCR está activo.
- **Obligatorio:** Tesseract **5.4** y la lectura de escritura a mano (PyTorch CPU + modelo TrOCR, `tools/instalar_manuscrito.py`, versiones en `requirements-manuscrito.txt`). Lista completa y versiones en [INSTALAR_CON_CLAUDE.md](INSTALAR_CON_CLAUDE.md). Comprobar con `.venv\Scripts\python tools\verificar_requisitos.py`; después de cada `git pull` lo revisa solo `backend/hooks/post-merge`.

## Ajustar la clasificación con los escaneos reales

Las palabras clave de cada documento se editan en **Configuración → Tipos de documento**. Ahí mismo, **"Probar reconocimiento"** muestra qué páginas detecta un PDF de muestra.

Reglas del clasificador ([clasificador.py](backend/app/services/clasificador.py)):

- Las palabras clave se buscan completas («nació» no coincide con «nacional») y una mención suelta lejos del encabezado no abre un documento nuevo.
- Gana el tipo con más palabras clave encontradas. La confianza va de 50% a 95% según cuántas coincidan.
- Una página sin coincidencias continúa el documento anterior, hasta el máximo de páginas del tipo (columna "Págs.").
- Los datos (cédulas, fechas, "Campo: valor") se extraen con expresiones regulares.
- **Autollenado** (`services/autollenado.py`): los campos vacíos se completan cruzando los documentos de la carga (contrato, seguro de vida, carnet) y la ficha del empleado. La nota de cada documento dice qué se completó y de dónde. Las cédulas escaneadas pasan por una lectura reforzada (`services/cedula_ocr.py`, unos 30 s por cédula). La planilla del seguro de vida se lee casilla por casilla (`services/tabla_seguro.py`, unos 25 a 50 s por página): cada persona queda en su campo (Beneficiario 1, 2… y Familiar directo 1, 2…) y la nota avisa si los porcentajes no suman 100 % o si alguien se lee con dificultad. Lo que ya está en la ficha (empleado, cónyuge, hijos) no se vuelve a pedir.
- **Páginas giradas y cédulas sueltas:** las páginas escaneadas al revés o de lado se enderezan solas (en pantalla y en el PDF guardado) y las cédulas no se suman al documento anterior. En la revisión se puede **separar** una página o **moverla** a otro documento.
- **Documentos repetidos** (`services/repetidos.py`): si el documento ya existe se pregunta si se reemplaza o se deja el anterior; también avisa si el mismo PDF ya se había subido. Lo reemplazado no se borra del disco.
- **Contratos a tiempo determinado:** se lee o calcula la fecha de fin, se avisa 30 días antes y al vencer, y al subir la renovación el anterior pasa al historial. Es el único documento con historial.
- Nada se guarda sin que una persona lo confirme. Lo que no se confirma va a la **Bandeja de revisión**.

Si se cambia el catálogo por defecto en `app/seed.py` (tipos o palabras clave nuevas), suba `VERSION` en [catalogo.py](backend/app/catalogo.py): cada equipo lo aplica solo en el siguiente arranque, una única vez. Solo agrega cosas: no borra ni modifica lo que se haya editado en Configuración. Para forzarlo: `.venv\Scripts\python tools\actualizar_catalogo.py`.

## Registrar un empleado desde sus PDF

*Empleados → Registrar desde PDF* (o *Adjuntar documentos → Empleado nuevo o sin identificar*). El sistema lee cédula, nombre, N° de empleado, cargo, área y fecha de ingreso:

- Si la cédula ya existe, propone adjuntar los PDF al expediente de ese empleado.
- Si no, muestra los datos leídos para corregirlos y registrar al empleado. Solo son obligatorios el nombre y la cédula. Sin N° de empleado se usa uno provisional (`SN-` + cédula, se ve como "Sin N°"); el definitivo se escribe después en *Editar datos* o llega por Excel, sin perder nada. No permite repetir cédula ni N° de empleado.

Mientras nadie lo decida, la carga queda en la Bandeja como "Empleado por identificar".

## Beneficio de acciones

La pantalla **Acciones** funciona como la de Bonos: se suben los PDF de un año y cada página se asigna sola por cédula o, si no trae cédula, por N° de empleado. Lo que no se reconoce queda en "Sin asignar". Un documento de acciones encontrado en la carga de un expediente se guarda en el año de su fecha. Las acciones no cuentan para la completitud.

## Cédula del cónyuge sin acta

Si el cónyuge tiene cédula (registrada o en PDF) y no hay acta de matrimonio o concubinato, aparece una alerta en Inicio y en el expediente. "Copiar solicitud" copia el mensaje para el empleado y lo anota en el historial. La alerta desaparece al cargar el acta.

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
| Empleado de una carga | `POST /api/cargas/{id}/empleado` (existente o nuevo) |
| Acciones | `/api/acciones/...` (iguales a los de bonos), `GET /api/empleados/{id}/acciones` |
| Solicitudes | `POST /api/empleados/{id}/solicitudes` |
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
- [ ] Pasar a PostgreSQL y definir el respaldo diario de la base y de `STORAGE_DIR`.
- [ ] Alembic para migraciones cuando haya datos reales.
- [ ] En la pantalla de revisión: mover una página de un documento a otro (hoy solo se puede cambiar el tipo o descartar).
- [ ] Copiar Tailwind y las fuentes al servidor para que el frontend funcione sin internet (hoy se cargan de un CDN).
- [ ] Borrar la carpeta `prototipo/` cuando ya no se usen las presentaciones sin servidor (queda en el historial de git).
- [ ] Publicarlo en la red interna (hoy escucha solo en `127.0.0.1`). Para eso: `--host 0.0.0.0` detrás de HTTPS (IIS o nginx).
