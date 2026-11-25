@echo off
REM Crea en PostgreSQL el usuario "rrhh" y la base "expedientes".
REM Pedira la contrasena del superusuario "postgres" (la que se definio al instalar PostgreSQL).
cd /d "%~dp0"
"C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -h localhost -p 5432 -f tools\crear_bd.sql
pause
