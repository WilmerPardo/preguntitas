@echo off
pushd "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo No se encontro el entorno de EvaDestroyer.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" emitir_codigo_local.py %*
popd
pause
