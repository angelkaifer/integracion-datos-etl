@echo off
rem ETLMaster - arranque en Windows con doble clic.
rem Crea el entorno virtual si falta, instala el paquete, abre el navegador
rem y arranca el servidor en http://127.0.0.1:8103/
rem Sin etiquetas: solo bloques if/else.
rem Texto sin tildes a proposito, para que se lea bien en cualquier consola.

setlocal
cd /d "%~dp0"

if not defined ETLMASTER_PUERTO set "ETLMASTER_PUERTO=8103"
set "URL=http://127.0.0.1:%ETLMASTER_PUERTO%/"

rem Detecta Python: primero el lanzador "py -3" y luego "python".
rem Solo vale si su --version empieza por "Python ". El alias de la
rem Microsoft Store no cumple eso y queda rechazado.
set "PY_CMD="
set "PY_VER="
for /f "delims=" %%V in ('py -3 --version 2^>nul') do set "PY_VER=%%V"
if defined PY_VER if "%PY_VER:~0,7%"=="Python " set "PY_CMD=py -3"

if not defined PY_CMD (
    set "PY_VER="
    for /f "delims=" %%V in ('python --version 2^>nul') do set "PY_VER=%%V"
)
if not defined PY_CMD if defined PY_VER if "%PY_VER:~0,7%"=="Python " set "PY_CMD=python"

if not defined PY_CMD (
    echo No se ha encontrado un Python valido en este equipo.
    echo.
    echo Si al escribir "python" se abre la Microsoft Store, eso es solo un
    echo alias de Windows, no un Python de verdad.
    echo Instala Python 3.12 o posterior desde https://www.python.org/downloads/
    echo marcando la opcion "Add python.exe to PATH" durante la instalacion.
    echo Despues desactiva el alias en Configuracion ^> Aplicaciones ^>
    echo Configuracion avanzada de aplicaciones ^> Alias de ejecucion de
    echo aplicaciones, apagando "python.exe" y "python3.exe".
    echo Luego vuelve a hacer doble clic en este archivo.
    echo.
    pause
    exit /b 1
)

rem La version tiene que ser 3.12 o posterior.
%PY_CMD% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
if errorlevel 1 (
    echo Tu Python es anterior a la version 3.12 y ETLMaster necesita 3.12 o posterior.
    echo Instala la version actual desde https://www.python.org/downloads/
    echo y vuelve a hacer doble clic en este archivo.
    echo.
    pause
    exit /b 1
)

rem Entorno virtual propio del proyecto, para no tocar el Python del sistema.
if not exist ".venv\Scripts\python.exe" (
    echo Creando el entorno virtual ^(.venv^)...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo No se ha podido crear el entorno virtual.
        echo Revisa que Python esta bien instalado y vuelve a intentarlo.
        echo.
        pause
        exit /b 1
    )
)

echo Instalando ETLMaster y sus dependencias...

rem Un .venv creado con uv no trae pip: sin esta comprobacion el
rem arranque muere con "No module named pip". Se siembra pip con
rem ensurepip y, si ni asi, se instala con uv sobre ese mismo .venv.
".venv\Scripts\python.exe" -m pip --version >nul 2>&1
if errorlevel 1 (
    echo Este entorno no trae pip ^(suele pasar si se creo con uv^).
    echo Sembrando pip en el entorno...
    ".venv\Scripts\python.exe" -m ensurepip --upgrade >nul 2>&1
)

set "INSTALADO="
".venv\Scripts\python.exe" -m pip --version >nul 2>&1
if not errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install ".[todas-bd]"
    if not errorlevel 1 set "INSTALADO=si"
)

if not defined INSTALADO (
    where uv >nul 2>&1
    if not errorlevel 1 (
        echo Instalando con uv sobre el mismo entorno...
        uv pip install --python ".venv\Scripts\python.exe" ".[todas-bd]"
        if not errorlevel 1 set "INSTALADO=si"
    )
)

if not defined INSTALADO (
    echo La instalacion ha fallado. Revisa el mensaje de arriba:
    echo lo habitual es que falte conexion a internet para descargar paquetes.
    echo Si el error es "No module named pip", borra la carpeta .venv
    echo y vuelve a hacer doble clic: se creara de nuevo con pip.
    echo.
    pause
    exit /b 1
)

echo.
echo Arrancando ETLMaster en %URL%
echo El navegador se abrira solo en unos segundos.
echo Para detener el servidor, cierra esta ventana o pulsa Ctrl+C.
echo.

rem Abre el navegador con un pequeno retraso, cuando el servidor ya escucha.
start /b "" cmd /c "timeout /t 3 /nobreak >nul & start %URL%"

".venv\Scripts\python.exe" -m etlmaster.cli
if errorlevel 1 (
    echo.
    echo El servidor se ha detenido con un error. Revisa el mensaje de arriba.
    echo Si dice que el puerto %ETLMASTER_PUERTO% ya esta en uso, es que
    echo ETLMaster ya esta arrancado en otra ventana o con Docker: usa esa
    echo copia o cierra la otra antes de arrancar esta.
    echo.
    pause
    exit /b 1
)

endlocal
