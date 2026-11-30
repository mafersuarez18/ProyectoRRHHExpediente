# Crea en el escritorio el acceso directo "Expedientes RRHH".
# Uso:  powershell -ExecutionPolicy Bypass -File backend\tools\crear_acceso_directo.ps1  (lo ejecuta instalar.ps1)
$backend = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$icono = Join-Path (Split-Path -Parent $backend) "frontend\assets\icono.ico"
$escritorio = [Environment]::GetFolderPath('Desktop')   # funciona tambien con el escritorio en OneDrive
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut((Join-Path $escritorio "Expedientes RRHH.lnk"))
$lnk.TargetPath = Join-Path $env:WINDIR "System32\wscript.exe"
$lnk.Arguments = '"' + (Join-Path $backend "abrir.vbs") + '"'
$lnk.WorkingDirectory = $backend
$lnk.IconLocation = "$icono,0"
$lnk.Description = "Abrir el sistema de Expedientes RRHH (lo enciende si hace falta)"
$lnk.Save()
Write-Host "Acceso directo creado en: $escritorio\Expedientes RRHH.lnk"
