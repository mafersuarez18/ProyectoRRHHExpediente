# Instala Tesseract OCR 5.4 (obligatorio) si falta o si la version instalada es anterior.
# El idioma espanol viene en backend\tessdata; osd/eng se copian solos al iniciar el sistema.
# Termina con codigo 1 si no queda instalado.
$exe = "C:\Program Files\Tesseract-OCR\tesseract.exe"
$version = '5.4.0.20240606'   # version probada (winget: UB-Mannheim.TesseractOCR)

function VersionActual {
    $cmd = if (Test-Path $exe) { $exe } else { (Get-Command tesseract -ErrorAction SilentlyContinue).Source }
    if (-not $cmd) { return $null }
    $linea = (& $cmd --version 2>&1 | Select-Object -First 1) -as [string]
    if ($linea -match '(\d+)\.(\d+)') { return [version]"$($Matches[1]).$($Matches[2])" }
    return $null
}

$actual = VersionActual
if ($actual -and $actual -ge [version]'5.4') { Write-Host "Tesseract $actual ya esta instalado."; exit 0 }

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host "No hay winget. Instale Tesseract 5.4 a mano desde https://github.com/UB-Mannheim/tesseract/wiki (carpeta C:\Program Files\Tesseract-OCR)." -ForegroundColor Red
    exit 1
}
$accion = if ($actual) { 'upgrade' } else { 'install' }
Write-Host "Instalando Tesseract $version... (si Windows pide permiso, acepte con Si)"
try { & winget $accion -e --id UB-Mannheim.TesseractOCR --version $version --silent --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Host } catch { Write-Host $_ }
if (-not ((VersionActual) -ge [version]'5.4')) {
    # si esa version exacta ya no esta en winget, la mas reciente tambien sirve (5.4 o superior)
    try { & winget $accion -e --id UB-Mannheim.TesseractOCR --silent --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Host } catch { Write-Host $_ }
}
$actual = VersionActual
if ($actual -and $actual -ge [version]'5.4') { Write-Host "Tesseract $actual instalado."; exit 0 }
Write-Host "Tesseract 5.4 no se instalo. Sin el, los PDF escaneados no se pueden leer. Instalelo con: winget install -e --id UB-Mannheim.TesseractOCR" -ForegroundColor Red
exit 1
