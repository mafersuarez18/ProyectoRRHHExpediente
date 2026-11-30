@echo off
REM Actualiza el sistema en un equipo donde YA esta instalado: apaga, trae los cambios, instala las tecnologias
REM necesarias (dependencias, Tesseract 5.4, escritura a mano) y vuelve a abrir.
REM La base de datos y el catalogo se actualizan solos al arrancar.
REM Todo va en un solo bloque para que git pull pueda cambiar este archivo sin cortar la ejecucion.
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
(
  if not exist ".venv\Scripts\python.exe" (
    echo El sistema no esta instalado en este equipo. Ejecute primero instalar.ps1
    pause
    exit /b 1
  )
  call detener.bat
  git config core.hooksPath backend/hooks
  set RRHH_SIN_HOOK=1
  git pull --ff-only || (
    echo No se pudieron traer los cambios. Revise el mensaje de arriba.
    pause
    exit /b 1
  )
  .venv\Scripts\python -m pip install --quiet -r requirements.txt || (
    echo No se pudieron instalar las dependencias.
    pause
    exit /b 1
  )
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\instalar_ocr.ps1 || (
    pause
    exit /b 1
  )
  .venv\Scripts\python tools\instalar_manuscrito.py || (
    pause
    exit /b 1
  )
  .venv\Scripts\python tools\verificar_requisitos.py || (
    pause
    exit /b 1
  )
  start "" wscript.exe "%~dp0abrir.vbs"
  echo Listo.
  exit /b 0
)
