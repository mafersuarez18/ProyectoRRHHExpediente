@echo off
REM Apaga el servidor de Expedientes RRHH (el que quedo encendido en segundo plano).
for /f "tokens=5" %%p in ('netstat -ano ^| findstr "127.0.0.1:8000" ^| findstr LISTENING') do (
  taskkill /PID %%p /T /F >nul 2>&1 && echo Servidor detenido.
)
"%SystemRoot%\System32\timeout.exe" /t 2 >nul
