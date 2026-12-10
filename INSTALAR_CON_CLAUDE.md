# Instrucciones para Claude: instalar o actualizar Expedientes RRHH en esta computadora

> Para la persona: abre Claude Code en la carpeta donde quieras el proyecto y escríbele:
> **"Lee INSTALAR_CON_CLAUDE.md del repositorio https://github.com/mafersuarez18/ProyectoRRHHExpediente y sigue las instrucciones."**
> Si el repositorio ya está clonado, basta con: **"Sigue INSTALAR_CON_CLAUDE.md"**.

Claude: tu objetivo es dejar el sistema funcionando en este equipo **exactamente igual que en el equipo original** (versión **0.5.0**):

- PostgreSQL local con la base `expedientes` y el usuario `rrhh`.
- **Tesseract OCR 5.4** con español, para leer PDF escaneados.
- **Lectura de escritura a mano** (PyTorch CPU + transformers + el modelo local TrOCR), para los documentos llenados a mano (p. ej. lotes de acciones ESPP).
- Verificación de tecnologías en verde: `backend\.venv\Scripts\python backend\tools\verificar_requisitos.py` termina en *"Todo lo necesario está instalado"*.
- La revisión automática después de cada `git pull` activada (`git config core.hooksPath` = `backend/hooks`).
- Las pruebas automáticas pasando (`73 passed` o más).
- Un acceso directo **"Expedientes RRHH"** en el escritorio que abre el sistema y, si el servidor está apagado, lo enciende en segundo plano.
- **Los datos**: lo que la persona elija en el paso 4 (normalmente, **los mismos datos del equipo original**, traídos con un respaldo).

Habla con la persona en español y sin tecnicismos.

## Contexto que debes respetar

- Es un sistema de expedientes de RR. HH. de IBM Venezuela.
- **Todo es local, por privacidad:** no subas datos a servicios externos y no uses IA externa en el sistema. El modelo de escritura a mano se **descarga una vez** y luego corre en el equipo; ninguna imagen ni dato sale de él.
- **Nunca escribas en archivos la clave del usuario `postgres`** ni la pongas en un commit. La clave de `rrhh` vive solo en `backend/.env`, que está en `.gitignore`.
- **Los respaldos (`RespaldoExpedientes_*`, `*.dump`) tienen datos personales:** nunca los subas a git ni a internet; están en `.gitignore`.
- **No hagas commit ni push** salvo que la persona lo pida.
- **No borres la carpeta `prototipo/`.** Está pendiente de borrar, pero solo cuando la dueña del proyecto lo confirme.
- **En la base puede haber datos reales de empleados.** No abras ni muestres su contenido (documentos, nombres, cédulas); verifica con conteos. Nunca los uses en pruebas ni en commits.

## Qué viaja por git y qué no

| Viaja con `git clone` / `git pull` | NO viaja por git (hay que traerlo con un respaldo) |
|---|---|
| Todo el código y las pantallas | Empleados, familiares, documentos confirmados, cargas en revisión |
| El catálogo de tipos de documento **por defecto** | Los cambios hechos a mano en *Configuración* (palabras clave, tipos nuevos) |
| El idioma español del OCR (`backend/tessdata/spa.traineddata`) | Bonos, acciones y sus lotes; el año de inicio elegido en esas pantallas |
| Las versiones exactas de las librerías | Los usuarios del sistema y sus claves; el historial de actividad |
| | Los PDF guardados (`backend/storage/`) |
| | El modelo de escritura a mano (~1,3 GB: lo descarga el instalador) |

Para que el servidor quede **igual**, hay que instalar el código (pasos 1–3) y luego **restaurar un respaldo** del equipo original (paso 4).

## Tecnologías obligatorias (todas locales)

El sistema **no funciona completo** sin todas estas. El instalador y `actualizar.bat` las instalan solos y se detienen con error si alguna falla.

| Tecnología | Versión | Para qué | Cómo se instala |
|---|---|---|---|
| Windows | 10/11 o Server, 64 bits; ideal 4+ núcleos y 8 GB de RAM | Equipo donde corre | — |
| Python | 3.11 o superior (el original usa 3.11.9) | Ejecuta el sistema | `winget install -e --id Python.Python.3.11` (marcar "Add to PATH") |
| PostgreSQL | 16 o superior (el original usa 18) | Base de datos local | `winget install -e --id PostgreSQL.PostgreSQL.18` |
| Git | cualquiera reciente | Traer el código | `winget install -e --id Git.Git` |
| **Tesseract OCR** | **5.4** (probado 5.4.0.20240606), en `C:\Program Files\Tesseract-OCR` | Leer texto impreso de PDF escaneados y detectar páginas giradas | [backend/tools/instalar_ocr.ps1](backend/tools/instalar_ocr.ps1) → `winget install -e --id UB-Mannheim.TesseractOCR --version 5.4.0.20240606`. Windows pide permiso |
| Idioma español (`spa.traineddata`) | 4.1.0 | OCR en español | Viene en el repositorio (`backend/tessdata`). `osd` y `eng` se copian solos desde Tesseract al iniciar |
| Librerías de Python | fijas en [backend/requirements.txt](backend/requirements.txt) (incluye `numpy`, `pytesseract`, `pypdfium2`) | Lectura de PDF, tablas, servidor | `pip install -r requirements.txt` |
| **PyTorch (solo CPU)** | 2.15.0 | Motor de la lectura de escritura a mano | [backend/tools/instalar_manuscrito.py](backend/tools/instalar_manuscrito.py), desde `https://download.pytorch.org/whl/cpu`. No necesita tarjeta gráfica |
| **transformers, sentencepiece, huggingface_hub** | 4.57.6 / 0.2.3 / 0.36.2 | Lectura de escritura a mano | Mismo script; versiones fijas en [backend/requirements-manuscrito.txt](backend/requirements-manuscrito.txt) |
| **Modelo TrOCR** `microsoft/trocr-base-handwritten` | — (~1,3 GB) | Entender nombres, códigos y cédulas escritos a mano | Mismo script; queda en `backend/modelos/` (no se sube a git) |

Descarga total la primera vez: unos **1,5 GB** (PyTorch + modelo). Hace falta internet hacia `pypi.org`, `download.pytorch.org` y `huggingface.co`; si la red corporativa los bloquea, pide acceso o instala desde otra red. Las pantallas cargan estilos y fuentes desde internet (Tailwind y Google Fonts): el equipo necesita salida a internet para verse bien.

Rendimiento: el sistema lee hasta 6 páginas a la vez (la mitad de los núcleos del equipo). Un expediente de ~30 páginas tarda 2–3 minutos; un lote escrito a mano, 15–20 s por página.

Para comprobar todo de una vez (debe decir `[OK]` en cada línea):

```
backend\.venv\Scripts\python backend\tools\verificar_requisitos.py
```

También se ve en *Configuración → Almacenamiento → Tecnologías de lectura instaladas en este equipo*.

## Si el sistema YA está instalado en este equipo: solo actualizar

Haz doble clic en `backend\actualizar.bat`, o a mano:

1. `backend\detener.bat`
2. `git pull`
3. Abrir con el acceso directo del escritorio.

`actualizar.bat` además instala lo que falte o haya cambiado (dependencias, Tesseract 5.4, escritura a mano) y verifica todo; si algo falla se detiene y muestra qué. Al arrancar, el sistema ajusta solo la base (columnas nuevas, catálogo de documentos) **sin borrar datos**.

**Con un `git pull` normal también:** el instalador y `actualizar.bat` activan `git config core.hooksPath backend/hooks`. Desde entonces, cada `git pull` ejecuta [backend/hooks/post-merge](backend/hooks/post-merge), que instala las tecnologías nuevas o faltantes y avisa si algo quedó sin instalar. En un equipo que se actualizó antes de este cambio, ejecuta **una vez** `backend\actualizar.bat` (o `git config core.hooksPath backend/hooks`) para activarlo.

Claude: después de cualquier `git pull` corre siempre `backend\.venv\Scripts\python backend\tools\verificar_requisitos.py`. Si algo dice `FALTA`, instálalo con el comando que indica antes de dar por terminada la actualización. **Antes de reiniciar el servidor**, comprueba que no haya lecturas en curso (indicador "Leyendo…" arriba en la pantalla, o `GET /api/tareas` → `"activas": 0`); si las hay, espera. (Si se corta una, el sistema la retoma sola al encender, pero empieza de nuevo.)

Comprueba que `http://127.0.0.1:8000/api/salud` devuelve `"version":"0.5.0"` y que *Configuración → Almacenamiento* muestra "Todo instalado" en *Tecnologías de lectura*.

## Pasos (instalación desde cero)

### 1. Verificar requisitos

Ejecuta estos comandos:

```
git --version
python --version          # debe ser 3.11 o superior
dir "C:\Program Files\PostgreSQL"
```

Si falta algo, pide a la persona que lo instale, porque normalmente hace falta permiso de administrador. También puedes ofrecer winget:

- **Python:** `winget install -e --id Python.Python.3.11`. Hay que marcar "Add python.exe to PATH" y abrir una terminal nueva después.
- **PostgreSQL (versión 16 o superior):** `winget install -e --id PostgreSQL.PostgreSQL.18`, o el instalador de postgresql.org. Durante la instalación se define la **clave del usuario `postgres`**; la persona debe anotarla. El puerto debe ser 5432.

Confirma que PostgreSQL responde:

```
"C:\Program Files\PostgreSQL\18\bin\pg_isready.exe" -h localhost
```

Ajusta la versión de la ruta si es otra. Debe responder "accepting connections".

### 2. Clonar (si aún no está)

```
git clone https://github.com/mafersuarez18/ProyectoRRHHExpediente.git
cd ProyectoRRHHExpediente
```

Es un repositorio privado. Si git pide iniciar sesión, la persona debe hacerlo en la ventana de GitHub que se abre.

### 3. Ejecutar el instalador

Pregunta antes **qué datos quiere en este equipo** (ver paso 4). Para el **servidor donde se usará de verdad**, instala con `-SinDemo` (sin empleados ficticios); la demo es solo para equipos de prueba.

El script [backend/instalar.ps1](backend/instalar.ps1) hace todo:

- crea `backend/.venv` e instala las dependencias;
- instala **Tesseract 5.4** con winget si falta o es más viejo; Windows puede pedir permiso;
- instala la **lectura de escritura a mano** (PyTorch CPU, transformers y el modelo TrOCR, ~1,5 GB);
- verifica que no falte ninguna tecnología (si falta una, se detiene con error: arréglalo y vuelve a ejecutarlo);
- activa la revisión automática después de cada `git pull`;
- crea el usuario `rrhh` con una clave aleatoria y la base `expedientes`;
- escribe `backend/.env`;
- crea las tablas, el catálogo de documentos y el usuario admin (y la demo, salvo `-SinDemo`);
- corre las pruebas (usan una base temporal: no tocan PostgreSQL) y crea el acceso directo.

Puedes ejecutarlo varias veces sin riesgo: lo que ya está hecho lo salta.

Necesita la clave de `postgres`. Tienes dos opciones; elige según lo que la persona prefiera:

- **A (recomendada):** la persona lo ejecuta en su propia terminal de PowerShell y escribe la clave cuando se la pida:
  ```
  powershell -ExecutionPolicy Bypass -File backend\instalar.ps1 -SinDemo
  ```
- **B:** la persona te da la clave y tú la pasas **solo como variable de entorno de ese comando**, sin guardarla en ningún archivo. Desde Git Bash:
  ```
  PGPASSWORD='LA_CLAVE' powershell -NoProfile -ExecutionPolicy Bypass -File backend/instalar.ps1 -SinDemo
  ```

Opciones del instalador:
- `-SinDemo`: base vacía, sin los 12 empleados ficticios. **Úsala en el servidor real.**
- `-SinPruebas`: no corre las pruebas.
- `-SinAcceso`: no crea el acceso directo.

La salida debe terminar en `==> Listo` y mostrar `73 passed` (o más) en las pruebas.

### 4. Datos: traer los del equipo original (para que quede igual)

Opciones (pregúntale a la persona):

1. **Igual que el equipo original (lo normal para el servidor):** restaurar un respaldo. Trae empleados, familiares, documentos y PDF, bonos, acciones, cargas en revisión, la configuración de tipos de documento, el año de inicio de bonos/acciones, los usuarios (con sus claves) y el historial.
2. **Empezar vacío:** no hagas nada más (ya instalaste con `-SinDemo`).
3. **Solo para probar:** instalar sin `-SinDemo` (12 empleados ficticios).

**Para la opción 1:**

a) **En el equipo original**, la persona (o Claude allá) ejecuta:
   ```
   powershell -ExecutionPolicy Bypass -File backend\tools\respaldar.ps1
   ```
   Crea en el Escritorio la carpeta `RespaldoExpedientes_AAAA-MM-DD_HHMM` con `expedientes.dump` (toda la base) y `storage\` (los PDF). Si hay lecturas en curso, espera a que terminen antes. Ese equipo debe tener el código **en la misma versión** que el nuevo (que haga `actualizar.bat` antes).

b) **Llevar la carpeta** al servidor por un medio interno (disco USB cifrado, carpeta de red interna). **Nunca** por correo, nube pública ni git: son datos personales.

c) **En el servidor**, ya instalado (pasos 1–3):
   ```
   powershell -ExecutionPolicy Bypass -File backend\tools\restaurar.ps1 -Origen "C:\ruta\RespaldoExpedientes_AAAA-MM-DD_HHMM"
   ```
   Pide escribir `SI`. Apaga el sistema, **reemplaza** la base y los archivos por los del respaldo (la base en una sola transacción: si falla, queda como estaba) y borra las miniaturas viejas. Después abre el sistema con el acceso directo.

d) **Verifica** que quedó igual: en ambos equipos, *Configuración → Almacenamiento* debe mostrar el mismo número de empleados y documentos. Puedes comparar conteos sin mostrar datos:
   ```
   backend\.venv\Scripts\python -c "from app.db import engine; from sqlalchemy import text; c=engine.connect(); [print(t, c.execute(text('select count(*) from '+t)).scalar()) for t in ('empleados','familiares','documentos','cargas','bonos','acciones','usuarios','tipos_documento')]"
   ```
   (ejecútalo dentro de `backend`). Luego borra la carpeta del respaldo del servidor o guárdala en un lugar seguro.

Tras restaurar, **las claves de los usuarios son las del equipo original** (también la de `admin`).

### 5. Verificar

1. Haz doble clic en el acceso directo, o ejecuta `start "" "%USERPROFILE%\Desktop\Expedientes RRHH.lnk"`. Si el escritorio está en OneDrive, el instalador ya usó la ruta correcta.
2. Comprueba que el servidor responde:
   ```
   curl http://127.0.0.1:8000/api/salud
   ```
   Debe devolver `{"ok":true,"version":"0.5.0"}`. Si `curl` falla (en algunos equipos da "Empty reply"), usa `Invoke-RestMethod` de PowerShell. La primera vez tarda unos 10–15 segundos.
3. Entrar: si se restauró un respaldo, con los mismos usuarios del equipo original. Si no:
   - Usuario: `admin`
   - Clave: `Cambiar.2026`

   Recomiéndale cambiar la clave en *Configuración → Usuarios*.
4. En *Configuración → Almacenamiento* debe decir **PostgreSQL**, mostrar el OCR activo y **"Todo instalado"** en *Tecnologías de lectura*. En la barra lateral, abajo, debe verse `v0.5.0`.
5. Confirma `git config core.hooksPath` → `backend/hooks`.

### 6. Informar

Dile a la persona, en pocas líneas:
- que está instalado, y qué datos tiene (los del equipo original, vacío o demo);
- cómo abrirlo: el acceso directo del escritorio;
- cómo apagarlo: `backend\detener.bat`. Si no lo apaga, el servidor queda encendido hasta reiniciar el equipo;
- cómo actualizarlo: `backend\actualizar.bat`;
- que conviene hacer respaldos periódicos con `backend\tools\respaldar.ps1` y guardarlos fuera del equipo (en un lugar seguro e interno).

## Acceso desde otras computadoras

Hoy el sistema escucha solo en `127.0.0.1`: **se usa en el mismo equipo donde está instalado**. Para abrirlo desde otras computadoras de la red habría que publicarlo detrás de HTTPS (IIS o nginx) con `--host 0.0.0.0`; está pendiente y conviene hacerlo con el área de TI. No lo cambies sin que la persona lo pida.

## Si algo falla

| Síntoma | Causa probable / solución |
|---|---|
| "running scripts is disabled" | Ejecutar con `powershell -ExecutionPolicy Bypass -File ...` |
| "PostgreSQL rechazo la operacion" | Clave de `postgres` incorrecta. Pedirla de nuevo |
| "PostgreSQL no responde" | Servicio apagado: `services.msc` → `postgresql-x64-NN` → Iniciar |
| El acceso directo dice "No se pudo encender el servidor" | Ver `backend\logs\servidor.log`. Si el puerto 8000 está ocupado, ejecutar `backend\detener.bat` |
| Páginas "Sin clasificar 0%" y aviso de OCR | Falta Tesseract 5.4: `powershell -ExecutionPolicy Bypass -File backend\tools\instalar_ocr.ps1`, reiniciar el sistema y **Volver a leer** |
| Un lote escrito a mano (acciones/bonos) queda todo "Sin asignar" | Falta la lectura de escritura a mano: `backend\.venv\Scripts\python backend\tools\instalar_manuscrito.py`, reiniciar y **Volver a leer** en el detalle del año |
| `verificar_requisitos.py` dice FALTA | Ejecutar el comando que muestra debajo, o `backend\actualizar.bat` |
| Falla la descarga de PyTorch o del modelo | La red bloquea `download.pytorch.org` o `huggingface.co`: pedir acceso o instalar desde otra red y reintentar (es seguro repetir) |
| Detección de páginas giradas no funciona | Falta `backend\tessdata\osd.traineddata`: se copia sola al iniciar si Tesseract está en `C:\Program Files\Tesseract-OCR` |
| `restaurar.ps1`: "pg_restore fallo" | La base quedó como estaba. Revisar que el código del servidor no sea más viejo que el del respaldo (`actualizar.bat`) y que PostgreSQL esté encendido |
| Tras restaurar, faltan PDF o miniaturas | Revisar que se copió la carpeta `storage\` completa del respaldo; las miniaturas se regeneran solas |
| Una lectura quedó "procesando" tras un apagado | Se retoma sola al encender el sistema (empieza de nuevo) |
| La lectura es muy lenta | Equipo con pocos núcleos: el sistema usa la mitad (máx. 6). Ver uso de CPU; no hay otro ajuste necesario |
| Falla `pip install` | Proxy o red corporativa: reintentar o pedir acceso a pypi.org |
| Las pantallas se ven sin estilos | Sin internet: el frontend carga Tailwind y las fuentes desde un CDN (pendiente de copiarlos al servidor) |

Más detalles en el [README.md](README.md).
