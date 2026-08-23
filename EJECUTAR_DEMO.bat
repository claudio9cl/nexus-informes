@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================================
echo   NEXUS - Motor de Informes Automatizados
echo   Demostracion: 2 informes reales desde datos desordenados
echo ==========================================================
echo.

rem --- 1. Entorno virtual -------------------------------------------------
if not exist "venv\Scripts\python.exe" (
    echo [1/3] No hay entorno virtual. Creandolo...
    py -3.11 -m venv venv 2>nul
    if not exist "venv\Scripts\python.exe" python -m venv venv
    if not exist "venv\Scripts\python.exe" (
        echo.
        echo ERROR: no se pudo crear el entorno virtual.
        echo Instale Python 3.11 o superior desde https://www.python.org/downloads/
        echo y marque la casilla "Add Python to PATH".
        echo.
        pause
        exit /b 1
    )
    echo [2/3] Instalando dependencias ^(solo la primera vez, 1-3 minutos^)...
    "venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
    "venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
    if errorlevel 1 (
        echo.
        echo ERROR: fallo la instalacion de dependencias. Revise su conexion.
        pause
        exit /b 1
    )
) else (
    echo [1/3] Entorno virtual detectado.
    echo [2/3] Dependencias ya instaladas.
)

rem --- 2. Generacion de los dos informes ----------------------------------
echo [3/3] Generando informes...
echo.

"venv\Scripts\python.exe" generar.py configs\ventas_mensual.yml
if errorlevel 1 goto :error

"venv\Scripts\python.exe" generar.py configs\horas_obra.yml
if errorlevel 1 goto :error

echo.
echo ==========================================================
echo   LISTO. Archivos generados en la carpeta "salida":
echo ==========================================================
dir /b "salida"
echo.
echo Abriendo la carpeta de resultados...
start "" "%~dp0salida"
echo.
pause
exit /b 0

:error
echo.
echo ==========================================================
echo   OCURRIO UN ERROR al generar los informes.
echo   Revise el mensaje de arriba.
echo ==========================================================
echo.
pause
exit /b 1
