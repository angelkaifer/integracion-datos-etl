"""La muestra del editor juzga con la misma vara que la ejecución.

Descuadre de la captura 02 (0.11.41): la muestra decía «incumplen 2»
(«654 987 321» y «abc») y la vista previa del impacto, que ejecuta el
paso, «se quedan 10 de 11 · 1 a error». El teléfono con espacios es
válido al ejecutar; la vara del navegador no lo aceptaba.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from etlmaster.nodos import _FORMATOS_CALIDAD

HTML = (Path(__file__).parents[1] / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8"
)

CASOS = {
    "telefono": ["654 987 321", "654.987.321", "(+34) 654 987 321", "abc", "12345"],
    "matricula": ["1234 BCD", "1234-BCD", "1234 AEI"],
    "cif": ["B12345674", "B1234567A", "P1234567D", "P12345674"],
    "nif": ["12345678Z", "12345678A", "B12345674"],
    "nie": ["X1234567L", "X1234567A", "12345678Z"],
    "iban": ["ES91 2100 0418 4502 0005 1332", "ES912100041845020005133"],
    "isbn13": ["978-84-376-0494-7", "9778437604947"],
    "ean13": ["9788437604947", "9788437604948"],
    "ip": ["192.168.1.1", "999.1.1.1", "::1"],
    "url": ["https://ejemplo.es", "https://localhost:8103", "ejemplo.es"],
    "correo": ["ana@ejemplo.es", "ana@ejemplo", "ana perez@ejemplo.es"],
    "codigo_postal": ["28001", "53001", "2801"],
    "uuid": ["123e4567-e89b-12d3-a456-426614174000", "no-es-uuid"],
}


def _valido_en_navegador():
    inicio = HTML.index("function documentoValido")
    fin = HTML.index("function incumpleEnMuestra")
    guion = (
        HTML[inicio:fin]
        + "\nconst casos = JSON.parse(process.argv[1]);"
        + "\nconst salida = {};"
        + "\nfor (const [regla, valores] of Object.entries(casos))"
        + " salida[regla] = valores.map((v) => documentoValido(regla, v));"
        + "\nconsole.log(JSON.stringify(salida));"
    )
    r = subprocess.run(
        ["node", "-e", guion, json.dumps(CASOS)],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(r.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="sin node")
def test_muestra_y_ejecucion_misma_vara():
    navegador = _valido_en_navegador()
    for regla, valores in CASOS.items():
        es_valido = _FORMATOS_CALIDAD[regla][1]
        esperado = [es_valido(v) for v in valores]
        assert navegador[regla] == esperado, regla
