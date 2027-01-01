@echo off
cd /d "%~dp0"
set "PY=C:\Users\socra\anaconda3\envs\Socrates_IA\python.exe"
if not exist "%PY%" (
    echo No se encontro: %PY%
    pause
    exit /b 1
)
"%PY%" -m ui.web
if errorlevel 1 (
    echo.
    echo La aplicacion termino con error.
    pause
)
