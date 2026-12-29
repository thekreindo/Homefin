@echo off
setlocal
cd /d "%~dp0"
title Hogar Local
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>&1
    if errorlevel 1 (
        where python >nul 2>&1
        if errorlevel 1 (
            echo Python 3.10 o superior no encontrado. Instala Python desde python.org y vuelve a intentar.
            pause
            exit /b 1
        )
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -c "import sys;assert sys.version_info >= (3,10);import fastapi,uvicorn,pypdf,fitz" >nul 2>&1
if errorlevel 1 (
    echo Instalando dependencias por primera vez. Se necesita Internet.
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto error
)
echo.
echo Hogar Local: abre http://127.0.0.1:8765 en tu navegador cuando se inicie el servidor.
echo No cierres esta ventana mientras uses la aplicacion. Ctrl+C para detener.
echo.
".venv\Scripts\python.exe" -m uvicorn app:APP --host 127.0.0.1 --port 8765 --no-access-log
if errorlevel 1 goto error
exit /b 0
:error
echo No se pudo iniciar. Revisa el mensaje de error anterior.
pause
exit /b 1
