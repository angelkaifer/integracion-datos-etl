@echo off
REM Lanzador de la interfaz web de Integración y ETL de datos para pyme.
REM Doble clic: prepara el entorno, sincroniza los ejemplos (solo si la
REM base de demo aun no existe) y abre la interfaz en el navegador.
REM No toca nada fuera de esta carpeta. Para parar el servidor, cierra
REM la ventana "ETL API" que se abre aparte.
setlocal
cd /d "%~dp0"

REM --- Buscar Python (python, o py en su defecto) ---
where python >nul 2>nul
if %errorlevel%==0 (
  set "PY=python"
) else (
  where py >nul 2>nul
  if %errorlevel%==0 (
    set "PY=py"
  ) else (
    echo No se encontro python ni py. Instala Python 3.12 o superior desde https://www.python.org/
    echo y marca la casilla "Add python.exe to PATH" durante la instalacion.
    pause
    exit /b 1
  )
)

REM --- Entorno virtual ---
if not exist ".venv\Scripts\python.exe" (
  echo Creando entorno virtual .venv ...
  %PY% -m venv .venv
  if %errorlevel% neq 0 (
    echo No se pudo crear el entorno virtual.
    pause
    exit /b 1
  )
)

REM --- Dependencias ---
echo Instalando dependencias (solo si falta algo) ...
.venv\Scripts\python.exe -m pip install -e ".[dev]"
if %errorlevel% neq 0 (
  echo La instalacion de dependencias fallo. Revisa el mensaje de arriba.
  pause
  exit /b 1
)

REM --- Configuracion ---
if not exist ".env" (
  echo Copiando .env.example a .env ...
  copy /y ".env.example" ".env" >nul
)

REM --- Datos de demo (solo la primera vez; sincronizar es idempotente,
REM asi que no duplica nada si ya existe la base) ---
if not exist "datos.db" (
  echo Sincronizando los ejemplos en la base de demo datos.db ...
  .venv\Scripts\etl.exe sincronizar
  if %errorlevel% neq 0 (
    echo La sincronizacion de los ejemplos fallo. Revisa el mensaje de arriba.
    pause
    exit /b 1
  )
)

REM --- Servidor + navegador ---
echo Arrancando la interfaz en http://127.0.0.1:8103/ ...
start "ETL API" /min .venv\Scripts\python.exe -m uvicorn integracion_etl.api:app --host 127.0.0.1 --port 8103
timeout /t 3 /nobreak >nul
start "" "http://127.0.0.1:8103/"
echo.
echo Interfaz abierta en http://127.0.0.1:8103/
echo Para parar el servidor, cierra la ventana "ETL API".
echo Pulsa cualquier tecla para cerrar esta ventana (el servidor sigue en marcha).
pause >nul
