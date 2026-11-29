# Instala Tesseract (OCR local) si falta. El idioma espanol viene en backend\tessdata. No detiene la instalacion si falla.
$exe = "C:\Program Files\Tesseract-OCR\tesseract.exe"
if ((Test-Path $exe) -or (Get-Command tesseract -ErrorAction SilentlyContinue)) { Write-Host "Tesseract ya esta instalado."; return }
if (Get-Command winget -ErrorAction SilentlyContinue) {
    Write-Host "Instalando Tesseract... (si Windows pide permiso, acepte con Si)"
    try { & winget install -e --id UB-Mannheim.TesseractOCR --silent --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Host } catch { Write-Host $_ }
}
if (Test-Path $exe) { Write-Host "Tesseract instalado." }
else { Write-Host "Tesseract no se instalo: los PDF que son solo imagen no se podran leer. Instalelo con: winget install -e --id UB-Mannheim.TesseractOCR" -ForegroundColor Yellow }
