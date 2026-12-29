@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Primero ejecuta Iniciar_Hogar.bat.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" respaldo.py
pause
