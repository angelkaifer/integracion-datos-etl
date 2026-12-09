#!/usr/bin/env bash
# Lanzador de la interfaz web de Integración y ETL de datos para pyme.
# Uso: ./iniciar.sh
# Prepara el entorno, sincroniza los ejemplos (solo si la base de demo
# aún no existe) y abre la interfaz en el navegador. No toca nada fuera
# de esta carpeta. Para parar el servidor, pulsa Ctrl+C en esta terminal.
set -u
cd "$(dirname "$0")"

# --- Buscar Python ---
if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "No se encontró python3 ni python. Instala Python 3.12 o superior."
  exit 1
fi

# --- Entorno virtual ---
if [ ! -x ".venv/bin/python" ]; then
  echo "Creando entorno virtual .venv ..."
  "$PY" -m venv .venv || { echo "No se pudo crear el entorno virtual."; exit 1; }
fi

# --- Dependencias ---
echo "Instalando dependencias (solo si falta algo) ..."
.venv/bin/python -m pip install -e ".[dev]" || {
  echo "La instalación de dependencias falló. Revisa el mensaje de arriba."
  exit 1
}

# --- Configuración ---
if [ ! -f ".env" ]; then
  echo "Copiando .env.example a .env ..."
  cp .env.example .env
fi

# --- Datos de demo (solo la primera vez; sincronizar es idempotente,
# así que no duplica nada si ya existe la base) ---
if [ ! -f "datos.db" ]; then
  echo "Sincronizando los ejemplos en la base de demo datos.db ..."
  .venv/bin/etl sincronizar || {
    echo "La sincronización de los ejemplos falló. Revisa el mensaje de arriba."
    exit 1
  }
fi

# --- Servidor + navegador ---
echo "Arrancando la interfaz en http://127.0.0.1:8103/ ..."
( sleep 2; xdg-open "http://127.0.0.1:8103/" >/dev/null 2>&1 \
  || open "http://127.0.0.1:8103/" >/dev/null 2>&1 ) &
exec .venv/bin/python -m uvicorn integracion_etl.api:app --host 127.0.0.1 --port 8103
