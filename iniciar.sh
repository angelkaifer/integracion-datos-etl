#!/bin/sh
# ETLMaster — arranque en Linux y macOS.
# Crea el entorno virtual si falta, instala el paquete, abre el navegador
# y arranca el servidor en http://127.0.0.1:8103/
set -eu

# Trabaja siempre en la carpeta de este script, se lance desde donde se lance.
cd "$(dirname "$0")"

PUERTO="${ETLMASTER_PUERTO:-8103}"
export ETLMASTER_PUERTO="$PUERTO"
URL="http://127.0.0.1:${PUERTO}/"

# Detecta Python: primero python3 y luego python. Solo vale si su --version
# empieza por «Python » y es 3.12 o posterior.
PY_CMD=""
for candidato in python3 python; do
    if command -v "$candidato" >/dev/null 2>&1; then
        version="$("$candidato" --version 2>/dev/null || true)"
        case "$version" in
            "Python "*)
                if "$candidato" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)'; then
                    PY_CMD="$candidato"
                    break
                fi
                ;;
        esac
    fi
done

if [ -z "$PY_CMD" ]; then
    echo "No se ha encontrado Python 3.12 o posterior en este equipo."
    echo "Instálalo desde https://www.python.org/downloads/ y vuelve a ejecutar este script."
    exit 1
fi

# Entorno virtual propio del proyecto, para no tocar el Python del sistema.
if [ ! -x ".venv/bin/python" ]; then
    echo "Creando el entorno virtual (.venv)..."
    "$PY_CMD" -m venv .venv
fi

echo "Instalando ETLMaster y sus dependencias..."

# Un .venv creado con uv no trae pip: se siembra con ensurepip y,
# si ni así, se instala con uv sobre ese mismo .venv.
if ! .venv/bin/python -m pip --version >/dev/null 2>&1; then
    echo "Este entorno no trae pip (suele pasar si se creó con uv). Sembrándolo..."
    .venv/bin/python -m ensurepip --upgrade >/dev/null 2>&1 || true
fi

if .venv/bin/python -m pip --version >/dev/null 2>&1; then
    .venv/bin/python -m pip install ".[todas-bd]"
elif command -v uv >/dev/null 2>&1; then
    echo "Instalando con uv sobre el mismo entorno..."
    uv pip install --python .venv/bin/python ".[todas-bd]"
else
    echo "La instalación ha fallado: este entorno no tiene pip ni uv."
    echo "Borra la carpeta .venv y vuelve a ejecutar este script:"
    echo "se creará de nuevo con pip."
    exit 1
fi

echo "Arrancando ETLMaster en $URL"
echo "Para detenerlo, pulsa Ctrl+C en esta ventana."

# Abre el navegador unos segundos después, cuando el servidor ya escucha.
if command -v xdg-open >/dev/null 2>&1; then
    (sleep 2 && xdg-open "$URL" >/dev/null 2>&1) &
elif command -v open >/dev/null 2>&1; then
    (sleep 2 && open "$URL" >/dev/null 2>&1) &
fi

exec .venv/bin/python -m etlmaster.cli
