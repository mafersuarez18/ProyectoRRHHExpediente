# Respaldo completo de Expedientes RRHH: base de datos + archivos (PDF), para guardarlo o llevarlo a otro equipo.
#
#   powershell -ExecutionPolicy Bypass -File backend\tools\respaldar.ps1                 (deja la carpeta en el Escritorio)
#   powershell -ExecutionPolicy Bypass -File backend\tools\respaldar.ps1 -Destino D:\Respaldos
#
# Crea la carpeta "RespaldoExpedientes_AAAA-MM-DD_HHMM" con:
#   expedientes.dump  -> toda la base (empleados, documentos, bonos, acciones, configuracion, usuarios, ajustes)
#   storage\          -> los PDF y archivos guardados (sin la cache, que se regenera sola)
# Contiene DATOS PERSONALES: guardelo en un lugar seguro y no lo suba a internet ni a git.
# Usa la clave de rrhh que ya esta en backend\.env; no pide ni guarda la clave de postgres.
param([string]$Destino = [Environment]::GetFolderPath('Desktop'))

$ErrorActionPreference = 'Stop'
$backend = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
function Falla($m) { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

$env_ = Join-Path $backend ".env"
if (-not (Test-Path $env_)) { Falla "No existe backend\.env: el sistema no esta instalado en este equipo." }
$vars = @{}
Get-Content $env_ | Where-Object { $_ -match '^\s*([A-Z_]+)\s*=\s*(.*)$' } | ForEach-Object { $vars[$Matches[1]] = $Matches[2].Trim() }
if ($vars['DATABASE_URL'] -notmatch '^postgresql(\+\w+)?://([^:]+):([^@]*)@([^:/]+):?(\d*)/(.+)$') { Falla "DATABASE_URL de backend\.env no es de PostgreSQL." }
$usuario, $clave, $servidor, $puerto, $base = $Matches[2], $Matches[3], $Matches[4], ($(if ($Matches[5]) { $Matches[5] } else { '5432' })), $Matches[6]
$storage = if ($vars['STORAGE_DIR']) { $vars['STORAGE_DIR'] } else { Join-Path $backend "storage" }

$pgDump = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\pg_dump.exe" -ErrorAction SilentlyContinue |
          Sort-Object { [int]($_.Directory.Parent.Name -replace '\D', '') } -Descending | Select-Object -First 1
if (-not $pgDump) { Falla "No se encontro pg_dump (PostgreSQL)." }

$carpeta = Join-Path $Destino ("RespaldoExpedientes_" + (Get-Date -Format 'yyyy-MM-dd_HHmm'))
New-Item -ItemType Directory -Path $carpeta -Force | Out-Null

Write-Host "Respaldando la base de datos '$base'..."
$env:PGPASSWORD = $clave
& $pgDump.FullName -h $servidor -p $puerto -U $usuario -d $base -Fc --no-owner -f (Join-Path $carpeta "expedientes.dump")
$codigo = $LASTEXITCODE
Remove-Item Env:PGPASSWORD
if ($codigo -ne 0) { Falla "pg_dump no pudo respaldar la base." }

Write-Host "Copiando los archivos (PDF)..."
& robocopy $storage (Join-Path $carpeta "storage") /E /XD cache /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Falla "No se pudieron copiar los archivos de $storage" }

$version = (Select-String -Path (Join-Path $backend "app\config.py") -Pattern '^VERSION = "(.+)"').Matches[0].Groups[1].Value
@"
Respaldo de Expedientes RRHH (version del sistema $version)
Fecha: $(Get-Date -Format 'yyyy-MM-dd HH:mm')
Equipo: $env:COMPUTERNAME

Para restaurarlo en otro equipo (con el sistema ya instalado, misma version o mas nueva):
  powershell -ExecutionPolicy Bypass -File backend\tools\restaurar.ps1 -Origen "<esta carpeta>"

Contiene datos personales: guardelo en un lugar seguro.
"@ | Set-Content -Path (Join-Path $carpeta "LEEME.txt") -Encoding UTF8

$mb = [math]::Round(((Get-ChildItem $carpeta -Recurse -File | Measure-Object Length -Sum).Sum / 1MB), 1)
Write-Host "Listo: $carpeta ($mb MB)" -ForegroundColor Green
