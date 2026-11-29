# Instrucciones para Claude: instalar o actualizar Expedientes RRHH en esta computadora

> Para la persona: abre Claude Code en la carpeta donde quieras el proyecto y escríbele:
> **"Lee INSTALAR_CON_CLAUDE.md del repositorio https://github.com/mafersuarez18/ProyectoRRHHExpediente y sigue las instrucciones."**
> Si el repositorio ya está clonado, basta con: **"Sigue INSTALAR_CON_CLAUDE.md"**.

Claude: tu objetivo es dejar el sistema funcionando en este equipo **igual que en el equipo original**:

- PostgreSQL local con la base `expedientes` y el usuario `rrhh`.
- Los 12 empleados ficticios de demostración.
- OCR local (Tesseract en español) para leer PDF escaneados.
- Las pruebas automáticas pasando.
- Un acceso directo **"Expedientes RRHH"** en el escritorio que abre el sistema y, si el servidor está apagado, lo enciende en segundo plano.

Habla con la persona en español y sin tecnicismos.

## Contexto que debes respetar

- Es un sistema de expedientes de RR. HH. de IBM Venezuela.
- **Todo es local, por privacidad:** no subas datos a servicios externos y no uses IA externa en el sistema.
- **Nunca escribas en archivos la clave del usuario `postgres`** ni la pongas en un commit. La clave de `rrhh` vive solo en `backend/.env`, que está en `.gitignore`.
- **No hagas commit ni push** salvo que la persona lo pida.
- **No borres la carpeta `prototipo/`.** Está pendiente de borrar, pero solo cuando la dueña del proyecto lo confirme.

- **En la base puede haber datos reales de empleados.** No abras ni muestres su contenido (documentos, nombres, cédulas); verifica con conteos. Nunca los uses en pruebas ni en commits.

## Si el sistema YA está instalado en este equipo: solo actualizar

Haz doble clic en `backend\actualizar.bat`, o a mano:

1. `backend\detener.bat`
2. `git pull`
3. Abrir con el acceso directo del escritorio.

No hay más pasos: las tablas y el catálogo de documentos se actualizan solos al arrancar, sin borrar datos, y el idioma español del OCR viene en el repositorio. Solo la **primera vez** hace falta además Tesseract: `actualizar.bat` lo instala si falta (o ejecuta `powershell -ExecutionPolicy Bypass -File backend\instalar_ocr.ps1`; Windows pide permiso).

Comprueba que `http://127.0.0.1:8000/api/salud` devuelve `"version":"0.3.0"` y que *Configuración → Almacenamiento* muestra el OCR activo. Si hay cargas que se subieron sin OCR, usa **Volver a leer** en su revisión.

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

El script [backend/instalar.ps1](backend/instalar.ps1) hace todo:

- crea `backend/.venv` e instala las dependencias;
- instala Tesseract (OCR) con winget si falta; Windows puede pedir permiso;
- crea el usuario `rrhh` con una clave aleatoria y la base `expedientes`;
- escribe `backend/.env`;
- crea las tablas, el catálogo de documentos, el usuario admin y la demo;
- corre las pruebas y crea el acceso directo.

Puedes ejecutarlo varias veces sin riesgo: lo que ya está hecho lo salta.

Necesita la clave de `postgres`. Tienes dos opciones; elige según lo que la persona prefiera:

- **A (recomendada):** la persona lo ejecuta en su propia terminal de PowerShell y escribe la clave cuando se la pida:
  ```
  powershell -ExecutionPolicy Bypass -File backend\instalar.ps1
  ```
- **B:** la persona te da la clave y tú la pasas **solo como variable de entorno de ese comando**, sin guardarla en ningún archivo. Desde Git Bash:
  ```
  PGPASSWORD='LA_CLAVE' powershell -NoProfile -ExecutionPolicy Bypass -File backend/instalar.ps1
  ```

Opciones del instalador:
- `-SinDemo`: base vacía, sin empleados ficticios. Úsala solo si la persona lo pide expresamente.
- `-SinPruebas`: no corre las pruebas.
- `-SinAcceso`: no crea el acceso directo.

La salida debe terminar en `==> Listo` y mostrar `40 passed` (o más) en las pruebas.

### 4. Verificar

1. Haz doble clic en el acceso directo, o ejecuta `start "" "%USERPROFILE%\Desktop\Expedientes RRHH.lnk"`. Si el escritorio está en OneDrive, el instalador ya usó la ruta correcta.
2. Comprueba que el servidor responde:
   ```
   curl http://127.0.0.1:8000/api/salud
   ```
   Debe devolver `{"ok":true,...}`. Si `curl` falla (en algunos equipos da "Empty reply"), usa `Invoke-RestMethod` de PowerShell. La primera vez tarda unos 10–15 segundos.
3. Pide a la persona que entre con:
   - Usuario: `admin`
   - Clave: `Cambiar.2026`

   Recomiéndale cambiar la clave en *Configuración → Usuarios*.
4. En *Configuración → Almacenamiento* debe decir **PostgreSQL** y mostrar el OCR activo.

### 5. Informar

Dile a la persona, en pocas líneas:
- que está instalado;
- cómo abrirlo: el acceso directo del escritorio;
- cómo apagarlo: `backend\detener.bat`. Si no lo apaga, el servidor queda encendido hasta reiniciar el equipo;
- que los datos son de demostración.

## Qué NO se copia desde el otro equipo

`git clone` y `git pull` traen el código, no los datos (a propósito: son expedientes personales y no deben estar en GitHub). La demo se regenera idéntica. En cambio, **no** se transfieren:
- los cambios hechos a mano en *Configuración* en el otro equipo;
- los expedientes o PDF cargados allá;
- los usuarios creados allá.

Para llevar datos reales habría que hacer un respaldo con `pg_dump` y copiar `backend/storage/`. Pregúntale a la persona antes de hacerlo.

## Si algo falla

| Síntoma | Causa probable / solución |
|---|---|
| "running scripts is disabled" | Ejecutar con `powershell -ExecutionPolicy Bypass -File ...` |
| "PostgreSQL rechazo la operacion" | Clave de `postgres` incorrecta. Pedirla de nuevo |
| "PostgreSQL no responde" | Servicio apagado: `services.msc` → `postgresql-x64-NN` → Iniciar |
| El acceso directo dice "No se pudo encender el servidor" | Ver `backend\logs\servidor.log`. Si el puerto 8000 está ocupado, ejecutar `backend\detener.bat` |
| Páginas "Sin clasificar 0%" y aviso de OCR | Falta Tesseract: `backend\instalar_ocr.ps1`, reiniciar el sistema y **Volver a leer** |
| Falla `pip install` | Proxy o red corporativa: reintentar o pedir acceso a pypi.org |
| Las pantallas se ven sin estilos | El frontend carga Tailwind y las fuentes desde internet (pendiente de copiarlos al servidor) |

Más detalles en el [README.md](README.md).
