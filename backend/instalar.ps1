# Instala y configura Expedientes RRHH en un equipo nuevo, a partir de "git clone".
#
#   powershell -ExecutionPolicy Bypass -File backend\instalar.ps1            (con los 12 empleados ficticios de demo)
#   powershell -ExecutionPolicy Bypass -File backend\instalar.ps1 -SinDemo   (base vacia, para datos reales)
#
# Requisitos previos: Python 3.11+ y PostgreSQL 16+ instalados (servicio encendido en el puerto 5432).
# Instala ademas (obligatorio): Tesseract OCR 5.4 y la lectura de escritura a mano (PyTorch CPU + modelo TrOCR, ~1,5 GB).
# Pide la clave del superusuario "postgres" (o la toma de la variable de entorno PGPASSWORD).
# La clave de postgres NO se guarda en ningun archivo: solo se usa para crear el usuario "rrhh" y la base "expedientes".
# Se puede ejecutar varias veces: lo que ya esta hecho se salta.
param([switch]$SinDemo, [switch]$SinAcceso, [switch]$SinPruebas, [string]$BdUsuario = 'rrhh', [string]$BdNombre = 'expedientes')

$ErrorActionPreference = 'Stop'
$backend = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $backend
$env:PYTHONIOENCODING = 'utf-8'
function Paso($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Falla($m) { Write-Host "`nERROR: $m" -ForegroundColor Red; exit 1 }
function Correr($exe, [string[]]$argumentos) { & $exe @argumentos; if ($LASTEXITCODE -ne 0) { Falla "fallo: $exe $($argumentos -join ' ')" } }

# 1. Python ------------------------------------------------------------------
Paso "Verificando Python"
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { Falla "No se encontro Python. Instale Python 3.11 o superior (marcar 'Add to PATH') y vuelva a ejecutar." }
$ver = & python -c "import sys; print('%d.%d' % sys.version_info[:2])"
if ([version]$ver -lt [version]'3.11') { Falla "Se necesita Python 3.11 o superior (encontrado $ver)." }
Write-Host "Python $ver"

# 2. Entorno virtual y dependencias ------------------------------------------
Paso "Entorno de Python y dependencias"
if (-not (Test-Path ".venv\Scripts\python.exe")) { Correr python @('-m', 'venv', '.venv') }
$py = Join-Path $backend ".venv\Scripts\python.exe"
Correr $py @('-m', 'pip', 'install', '--quiet', '--upgrade', 'pip')
Correr $py @('-m', 'pip', 'install', '--quiet', '-r', 'requirements.txt')
Write-Host "Dependencias instaladas."

# 2b. OCR y escritura a mano (obligatorios: sin ellos los PDF escaneados y manuscritos no se asignan solos)
Paso "Tesseract OCR 5.4 (lectura de PDF escaneados)"
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $backend "tools\instalar_ocr.ps1")
if ($LASTEXITCODE -ne 0) { Falla "Tesseract 5.4 no quedo instalado. Revise el mensaje de arriba y vuelva a ejecutar este instalador." }

Paso "Lectura de escritura a mano (descarga ~1,5 GB la primera vez)"
Correr $py @('tools\instalar_manuscrito.py')

Paso "Verificando que no falte ninguna tecnologia"
Correr $py @('tools\verificar_requisitos.py')

# Despues de cada "git pull" se revisan e instalan solas las tecnologias nuevas (backend\hooks\post-merge)
& git -C (Split-Path $backend) config core.hooksPath backend/hooks

# 3. PostgreSQL: usuario rrhh + base expedientes + .env ----------------------
Paso "Base de datos PostgreSQL"
$psql = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe" -ErrorAction SilentlyContinue |
        Sort-Object { [int]($_.Directory.Parent.Name -replace '\D', '') } -Descending | Select-Object -First 1
if (-not $psql) { Falla "No se encontro PostgreSQL en C:\Program Files\PostgreSQL. Instalelo (version 16 o superior) y vuelva a ejecutar." }
$psql = $psql.FullName
$pgIsReady = Join-Path (Split-Path $psql) "pg_isready.exe"
& $pgIsReady -h localhost -p 5432 | Out-Null
if ($LASTEXITCODE -ne 0) { Falla "PostgreSQL no responde en localhost:5432. Encienda el servicio postgresql-x64-NN." }

$envFile = Join-Path $backend ".env"
if (-not (Test-Path $envFile)) { Copy-Item ".env.example" $envFile }
$yaConfigurado = Select-String -Path $envFile -Pattern '^DATABASE_URL=postgresql' -Quiet
if ($yaConfigurado) {
    Write-Host ".env ya tiene DATABASE_URL de PostgreSQL; se conserva."
} else {
    $clavePg = $env:PGPASSWORD
    if (-not $clavePg) {
        $seg = Read-Host "Clave del usuario 'postgres' de PostgreSQL" -AsSecureString
        $clavePg = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($seg))
    }
    $env:PGPASSWORD = $clavePg
    $chars = (48..57) + (65..90) + (97..122)
    $claveRrhh = -join (1..24 | ForEach-Object { [char]($chars | Get-Random) })
    function Sql($q, $db = 'postgres') { $r = & $psql -U postgres -h localhost -p 5432 -d $db -v ON_ERROR_STOP=1 -tAc $q; if ($LASTEXITCODE -ne 0) { Falla "PostgreSQL rechazo la operacion (clave de postgres incorrecta?)" }; return $r }
    if ((Sql "SELECT 1 FROM pg_roles WHERE rolname='$BdUsuario'") -eq '1') {
        Sql "ALTER USER $BdUsuario WITH PASSWORD '$claveRrhh'" | Out-Null
        Write-Host "Usuario $BdUsuario ya existia: se le asigno una clave nueva."
    } else {
        Sql "CREATE USER $BdUsuario WITH PASSWORD '$claveRrhh'" | Out-Null
        Write-Host "Usuario $BdUsuario creado."
    }
    if ((Sql "SELECT 1 FROM pg_database WHERE datname='$BdNombre'") -eq '1') {
        Write-Host "La base '$BdNombre' ya existia; se conserva."
    } else {
        Sql "CREATE DATABASE $BdNombre OWNER $BdUsuario ENCODING 'UTF8' TEMPLATE template0" | Out-Null
        Sql "REVOKE ALL ON DATABASE $BdNombre FROM PUBLIC" | Out-Null
        Write-Host "Base '$BdNombre' creada."
    }
    Remove-Item Env:PGPASSWORD
    $url = "DATABASE_URL=postgresql+psycopg://${BdUsuario}:$claveRrhh@localhost:5432/$BdNombre"
    $lineas = Get-Content $envFile | ForEach-Object { if ($_ -match '^DATABASE_URL=') { $url } else { $_ } }
    Set-Content -Path $envFile -Value $lineas -Encoding ASCII
    Write-Host ".env configurado (la clave de rrhh queda solo en backend\.env)."
}

# 4. Tablas, catalogo, usuario admin y demo ----------------------------------
Paso "Tablas, catalogo de documentos y usuario admin"
if ($SinDemo) { Correr $py @('-m', 'app.seed') } else { Correr $py @('-m', 'app.seed', '--demo') }
Correr $py @('tools\actualizar_catalogo.py')

# 5. Pruebas -----------------------------------------------------------------
if (-not $SinPruebas) {
    Paso "Pruebas automaticas (usan una base temporal, no tocan PostgreSQL)"
    Correr $py @('-m', 'pytest', '-q')
}

# 6. Acceso directo y apertura -----------------------------------------------
if (-not $SinAcceso) {
    Paso "Acceso directo en el escritorio"
    & (Join-Path $backend "tools\crear_acceso_directo.ps1")
}
Paso "Listo"
Write-Host "Abra 'Expedientes RRHH' en el escritorio (o http://127.0.0.1:8000)."
Write-Host "Usuario: admin   Clave inicial: Cambiar.2026  (cambiela en Configuracion > Usuarios)"
