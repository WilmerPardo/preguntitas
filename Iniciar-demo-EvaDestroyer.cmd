@echo off
setlocal
set "python=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%python%" (
    echo No se encontro el entorno de EvaDestroyer.
    pause
    exit /b 1
)
start "" "%python%" "%~dp0iniciar_demo_evadestroyer.pyw" %*
