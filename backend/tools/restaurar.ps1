# Restaura un respaldo hecho con respaldar.ps1: REEMPLAZA la base y los archivos de este equipo por los del respaldo.
#
#   powershell -ExecutionPolicy Bypass -File backend\tools\restaurar.ps1 -Origen "C:\...\RespaldoExpedientes_2026-12-01_1200"
#
# Requisitos: el sistema ya instalado aqui (instalar.ps1), con la misma version de codigo o mas nueva que la del respaldo.
# Todo o nada: la base se restaura en una sola transaccion; si algo falla, queda como estaba.
# Pide confirmacion escribiendo SI (o -Confirmar para no preguntar).
param([Parameter(Mandatory = $true)][string]$Origen, [switch]$Confirmar)

$ErrorActionPreference = 'Stop'
$backend = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
function Falla($m) { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

$dump = Join-Path $Origen "expedientes.dump"
if (-not (Test-Path $dump)) { Falla "No se encontro expedientes.dump en $Origen" }
$env_ = Join-Path $backend ".env"
if (-not (Test-Path $env_)) { Falla "No existe backend\.env: primero instale el sistema con instalar.ps1" }
$vars = @{}
Get-Content $env_ | Where-Object { $_ -match '^\s*([A-Z_]+)\s*=\s*(.*)$' } | ForEach-Object { $vars[$Matches[1]] = $Matches[2].Trim() }
if ($vars['DATABASE_URL'] -notmatch '^postgresql(\+\w+)?://([^:]+):([^@]*)@([^:/]+):?(\d*)/(.+)$') { Falla "DATABASE_URL de backend\.env no es de PostgreSQL." }
$usuario, $clave, $servidor, $puerto, $base = $Matches[2], $Matches[3], $Matches[4], ($(if ($Matches[5]) { $Matches[5] } else { '5432' })), $Matches[6]
$storage = if ($vars['STORAGE_DIR']) { $vars['STORAGE_DIR'] } else { Join-Path $backend "storage" }

$bin = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\pg_restore.exe" -ErrorAction SilentlyContinue |
       Sort-Object { [int]($_.Directory.Parent.Name -replace '\D', '') } -Descending | Select-Object -First 1
if (-not $bin) { Falla "No se encontro pg_restore (PostgreSQL)." }

if (-not $Confirmar) {
    Write-Host "Se REEMPLAZARAN la base '$base' y los archivos de $storage por los del respaldo." -ForegroundColor Yellow
    if ((Read-Host "Escriba SI para continuar") -ne 'SI') { Write-Host "Cancelado."; exit 1 }
}

Write-Host "Apagando el sistema..."
& cmd /c (Join-Path $backend "detener.bat") | Out-Null

Write-Host "Restaurando la base de datos..."
$env:PGPASSWORD = $clave
& $bin.FullName -h $servidor -p $puerto -U $usuario -d $base --clean --if-exists --no-owner --single-transaction --exit-on-error $dump
$codigo = $LASTEXITCODE
Remove-Item Env:PGPASSWORD
if ($codigo -ne 0) { Falla "pg_restore fallo; la base quedo como estaba." }

Write-Host "Copiando los archivos (PDF)..."
& robocopy (Join-Path $Origen "storage") $storage /MIR /XD cache /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Falla "No se pudieron copiar los archivos a $storage" }
$cache = Join-Path $storage "cache"
if (Test-Path $cache) { Remove-Item $cache -Recurse -Force }  # miniaturas viejas: se regeneran solas

Write-Host "Listo. Abra el sistema con el acceso directo del escritorio: al arrancar ajusta solo la base a esta version." -ForegroundColor Green
