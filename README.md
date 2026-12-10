# Expedientes RRHH · IBM Venezuela

Sistema local para digitalizar los expedientes del personal (versión **0.5.0**). Hace lo siguiente:

- Sube uno o varios PDF por empleado (hasta 20 a la vez); el sistema separa y clasifica cada documento y alguien lo confirma.
- Lee PDF escaneados (Tesseract) y también **lo escrito a mano** (TrOCR local).
- Calcula los documentos faltantes.
- Asocia los bonos y el beneficio de acciones por año (el primer año se elige en la pantalla; por defecto 2018).
- Registra empleados nuevos a partir de sus PDF o de los lotes de bonos/acciones, y avisa si ya existe alguien parecido.
- Lee en segundo plano: se puede seguir usando el sistema y avisa al terminar.
- Avisa si está la cédula del cónyuge pero falta el acta de matrimonio o concubinato, y de los empleados sin cédula.
- Avisa de los hijos que cumplen 23 años (seguro) y de los contratos a tiempo determinado por vencer.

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
│   │       ├── clasificador.py  ← reglas de "huellas" (palabras clave), formato de cédula y extracción
│   │       ├── cargas.py        procesar (en paralelo) y confirmar los PDF de un expediente
│   │       ├── autollenado.py   completa campos cruzando documentos y la ficha
│   │       ├── cedula_ocr.py    lectura reforzada de cédulas (recorta la tarjeta)
│   │       ├── tabla_seguro.py  tabla de beneficiarios del seguro de vida
│   │       ├── completitud.py   reglas de faltantes
│   │       ├── repetidos.py     documentos o PDF ya subidos
│   │       ├── bonos.py         lotes por año (bonos y acciones); une hojas seguidas de una persona
│   │       ├── hojas.py         lotes escaneados por persona: formulario, carta, firmas y listado impreso
│   │       ├── manuscrito.py    lectura de escritura a mano (TrOCR local)
│   │       ├── acciones.py      pasa un documento de acciones/bonos de un expediente a su año
│   │       ├── identidad.py     propone de quién son los PDF subidos sin empleado
│   │       ├── mover.py         Pasar cargas, documentos o complementos a otro expediente
│   │       ├── numero.py        N° de empleado provisional (SN-…) y cambio de N°
│   │       ├── requisitos.py    revisa que estén instaladas las tecnologías de lectura
│   │       ├── pdf.py           texto, OCR local, miniaturas, separar páginas
│   │       └── excel.py         importación/exportación
│   ├── tests/          pruebas automáticas (pytest)
│   ├── tools/          scripts de apoyo: instalar_ocr.ps1, instalar_manuscrito.py, verificar_requisitos.py,
│   │                   respaldar.ps1 / restaurar.ps1, crear_acceso_directo.ps1, actualizar_catalogo.py, generar_ejemplos.py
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

El instalador pide la clave de `postgres` y deja todo listo: Tesseract 5.4, lectura de escritura a mano (~1,5 GB), base de datos, demo, pruebas y acceso directo. En el servidor real use `-SinDemo` y luego restaure un respaldo del equipo original (ver *Respaldos*). Paso a paso con Claude Code: [INSTALAR_CON_CLAUDE.md](INSTALAR_CON_CLAUDE.md).

## Actualizar una computadora donde ya está instalado

Doble clic en `backend\actualizar.bat` (apaga, `git pull`, instala lo que falte o haya cambiado, verifica y vuelve a abrir). Con un `git pull` normal también se instalan solas las tecnologías nuevas (`backend/hooks/post-merge`). La base y el catálogo se ajustan solos al arrancar, sin borrar datos. Los datos no viajan por git.

## Uso diario

- **Abrir:** acceso directo **"Expedientes RRHH"** del escritorio ([backend/abrir.vbs](backend/abrir.vbs)). Si el servidor está apagado, lo enciende en segundo plano. Para volver a crear el acceso directo: `powershell -ExecutionPolicy Bypass -File backend\tools\crear_acceso_directo.ps1`.
- **Apagar:** `backend\detener.bat`.
- **Registro del servidor:** `backend\logs\servidor.log`.
- **Lecturas en segundo plano:** al subir PDF se puede cerrar la ventana y seguir trabajando. El avance se ve arriba, junto a la campana ("Leyendo… 40%"), y al terminar aparece un aviso con enlace a dónde consultarlo. Si el servidor se apaga a mitad, la lectura se retoma sola al encender.
- **Respaldo:** `powershell -ExecutionPolicy Bypass -File backend\tools\respaldar.ps1` (ver *Respaldos*).

## Respaldos y llevar los datos a otro equipo

`backend\tools\respaldar.ps1` crea en el Escritorio la carpeta `RespaldoExpedientes_AAAA-MM-DD_HHMM` con toda la base (`expedientes.dump`: empleados, documentos, bonos, acciones, configuración, usuarios, ajustes) y los PDF (`storage\`). `backend\tools\restaurar.ps1 -Origen "<carpeta>"` la restaura en otro equipo ya instalado: reemplaza la base (en una sola transacción) y los archivos. Los respaldos tienen datos personales: guárdelos en un lugar seguro e interno; están excluidos de git.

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

> **Cambios de estructura:** las tablas se crean con `create_all` y las columnas nuevas se agregan solas al arrancar (`_columnas_nuevas` en `db.py`), sin borrar datos. Para cambios más complejos conviene incorporar **Alembic**.

## OCR (páginas escaneadas sin texto)

- Si el escáner genera **"PDF buscable"** (con OCR), no hace falta nada más.
- Si no, instale **Tesseract** (`winget install -e --id UB-Mannheim.TesseractOCR`). El idioma español ya viene en `backend/tessdata`; `instalar.ps1` y `actualizar.bat` instalan Tesseract si falta. Si ya había una carga sin leer, use **Volver a leer** en su revisión. Si no queda en el PATH, indique la ruta en `TESSERACT_CMD` dentro de `.env`.
- *Configuración → Almacenamiento* muestra si el OCR está activo.
- Las páginas se leen en paralelo (hasta 6 a la vez) y los reversos en blanco se saltan y llegan ya descartados a la revisión.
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
- Si no, muestra los datos leídos para corregirlos y registrar al empleado. Sin N° de empleado se usa uno provisional (`SN-` + cédula, o `SN-SC1`… si no hay cédula; se ve como "Sin N°"); el definitivo se escribe después en *Editar datos* o llega por Excel, sin perder nada. No permite repetir cédula ni N° de empleado.
- **¿Ya está registrado?** Al escribir el nombre (desde la 3.ª letra), la cédula o el N° en cualquier formulario de registro, aparecen los empleados parecidos (tolera acentos y errores de lectura) para usarlos en vez de registrarlos otra vez.
- **Cédula en cualquier formato:** `10156639`, `10.156.639`, `v-10156639`, `C.I. …` se guardan como `V-10.156.639` (o `E-` si se indica). También para cónyuge, hijos y Excel.
- **Sin cédula:** desde los lotes de bonos/acciones se puede registrar a alguien cuya cédula no se lee; queda el aviso "Falta la cédula" (bandeja, expediente y lista) hasta completarla, y al completarla se le asocian los bonos/acciones que la traían.

Mientras nadie lo decida, la carga queda en la Bandeja como "Empleado por identificar".

## Beneficio de acciones

La pantalla **Acciones** funciona como la de Bonos: se suben los PDF de un año y cada página se asigna sola por cédula o, si no trae cédula, por N° de empleado. Lo que no se reconoce queda en "Sin asignar". Un documento de acciones (o un recibo de bono) encontrado en la carga de un expediente se guarda en el año de su fecha; si el documento no trae fecha, basta con escribir el año. El único tipo de bono es **Bono no salarial** (viene por defecto). Al registrar un bono o acción individual se pueden indicar varios años con el mismo soporte (`2016, 2018` o `2015-2019`): queda un registro por año y, si el PDF trae recibos de varios años mezclados, se lee cada hoja y cada año se queda solo con las suyas (la hoja sin año sigue a la anterior; si no se reconoce ningún año, el PDF completo queda en todos y se avisa). De los bonos solo se registra el **año**, no la fecha; si se sube el PDF, el año es opcional: el sistema lo identifica leyendo cada hoja (y, si encuentra varios años, reparte las hojas). Si no encuentra ninguno, pide que se escriba. **Si se equivocan de año:** al leer un PDF de un año completo, el sistema revisa qué año aparece en sus hojas y, si no es el elegido, avisa con «Pasar a …» o «Es de …». En el detalle de cada año, cada PDF tiene «Cambiar año» (pasa el PDF y todos sus registros) y, solo para administradores, «Eliminar» (quita sus registros; el PDF va a `storagedescartados`). En el expediente, cada bono o acción tiene también «Cambiar año». Todo queda en el historial. Las acciones y los bonos no cuentan para la completitud.

- **Lotes escaneados y escritos a mano (ESPP):** el sistema agrupa las hojas de cada persona (formulario, carta, firmas), lee lo escrito a mano y confirma nombre y N° con el listado impreso del lote. Las cédulas escritas a mano son lo menos fiable: el formulario de registro las marca para verificar.
- **Sin asignar → Registrar empleado:** muestra los datos leídos (editables, con su origen) al lado de las páginas de la persona; se confirma con *Confirmar y registrar*. *Registrar los N nuevos* lo hace en bloque.
- **Solo sus páginas:** desde el expediente o desde "Sin asignar", cada registro abre solo las páginas de esa persona, no el PDF completo del lote.
- **Hojas seguidas** de una misma persona (mismo lote, tipo y fecha) se unen en un solo registro.
- **Volver a leer** un lote (detalle del año): vuelve a leer lo no asignado; lo ya asignado no se toca.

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
| Bonos | `GET /api/bonos/anios`, `PUT /api/bonos/primer-anio`, `POST /api/bonos/lotes`, `POST /api/bonos/lotes/{id}/reprocesar`, `GET /api/bonos/sin-asignar`, `POST /api/bonos/{id}/asignar`, `POST /api/bonos/{id}/registrar-empleado`, `POST /api/bonos/registrar-nuevos`, `GET /api/bonos/{id}/pdf` (solo sus páginas), `PUT /api/bonos/{id}/anio`, `PUT /api/bonos/lotes/{id}/anio`, `DELETE /api/bonos/lotes/{id}` (solo admin) |
| Lecturas en curso | `GET /api/tareas` |
| Revisión de una carga | `POST /api/cargas/{id}/pagina/{n}/girar`, `POST /api/cargas/{id}/releer`, `POST /api/cargas/{id}/proponer` |
| Configuración | `GET/POST/PATCH /api/tipos`, `POST /api/tipos/probar`, `/api/usuarios`, `GET /api/sistema` (incluye las tecnologías instaladas) |
| Reportes | `GET /api/reportes/faltantes.xlsx`, `GET /api/reportes/indicadores.xlsx` |

## Roles

| Rol | Puede |
|---|---|
| Administrador | Todo, incluida la configuración y los usuarios |
| Recursos Humanos | Cargar, revisar, corregir y consultar |
| Solo consulta | Ver y descargar |

## Pendiente / siguientes pasos

- [ ] Ajustar las palabras clave con los escaneos reales (contrato tipo A/B, etc.).
- [x] Pasar a PostgreSQL. **Pendiente:** programar el respaldo periódico (`tools\respaldar.ps1`) y guardarlo fuera del equipo.
- [ ] Alembic para migraciones (hoy: `create_all` + columnas nuevas automáticas en `db.py`).
- [x] En la revisión: separar, mover y girar páginas; vista previa grande.
- [x] Pasar a otro empleado una carga ya guardada (con sus documentos, hijos, complementos y cargo/ingreso del contrato), un documento suelto o un complemento, si se guardó en el expediente equivocado.
- [ ] Acelerar la lectura de lotes escritos a mano (leer varias páginas a la vez, como ya hacen los expedientes).
- [ ] Copiar Tailwind y las fuentes al servidor para que el frontend funcione sin internet (hoy se cargan de un CDN).
- [ ] Borrar la carpeta `prototipo/` cuando ya no se usen las presentaciones sin servidor (queda en el historial de git).
- [ ] Publicarlo en la red interna (hoy escucha solo en `127.0.0.1`). Para eso: `--host 0.0.0.0` detrás de HTTPS (IIS o nginx).
