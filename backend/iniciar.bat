@echo off
REM Inicia el sistema de Expedientes RRHH en este equipo.
REM La primera vez crea el entorno de Python e instala las dependencias.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Creando entorno de Python...
  python -m venv .venv || goto :error
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\pip install -r requirements.txt || goto :error
)

if not exist ".env" copy ".env.example" ".env" >nul

echo.
echo  Expedientes RRHH - servidor local
echo  Abra en el navegador:  http://127.0.0.1:8000
echo  (Ctrl+C para detener)
echo.
start "" http://127.0.0.1:8000
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
goto :eof

:error
echo.
echo  Hubo un error. Verifique que Python 3.11 o superior este instalado.
pause
