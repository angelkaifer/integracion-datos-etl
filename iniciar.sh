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
.venv/bin/python -m pip install ".[todas-bd]"

echo "Arrancando ETLMaster en $URL"
echo "Para detenerlo, pulsa Ctrl+C en esta ventana."

# Abre el navegador unos segundos después, cuando el servidor ya escucha.
if command -v xdg-open >/dev/null 2>&1; then
    (sleep 2 && xdg-open "$URL" >/dev/null 2>&1) &
elif command -v open >/dev/null 2>&1; then
    (sleep 2 && open "$URL" >/dev/null 2>&1) &
fi

exec .venv/bin/python -m etlmaster.cli
