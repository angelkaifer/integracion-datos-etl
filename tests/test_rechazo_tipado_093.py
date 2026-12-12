"""Pruebas de integración 0.9.3: aviso de 10 s y ningún parcial.

Sustituye a las de la 0.9.1: ya no hay diálogo de decisión ni opción
«incluir tal cual». Al conectar a Salida y al ejecutar, las filas que
no encajan no pasan, sin preguntar, y un aviso pequeño no modal de
10 segundos ofrece «Deshacer» (deshace la conexión) y «Omitir».
"""

from pathlib import Path

import pytest

from etlmaster.nodos import ejecutar_accion
from etlmaster.tipos import Columna, Tabla, ValorQueNoEncajaError

HTML = (Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html").read_text(
    encoding="utf-8"
)


def test_interfaz_aviso_10_segundos_sin_dialogo_ni_incluir():
    """Aviso no modal Deshacer/Omitir; fuera diálogo y opción incluir."""
    assert 'id="aviso-no-encajan"' in HTML
    assert 'role="status"' in HTML
    assert "const AVISO_NO_ENCAJAN_MS = 10000;" in HTML
    assert "Este aviso se cierra en 10 s." in HTML
    assert 'id="aviso-no-encajan-deshacer">Deshacer</button>' in HTML
    assert 'id="aviso-no-encajan-omitir">Omitir</button>' in HTML
    assert "revisarNoEncajanAlConectar" in HTML
    assert "revisarNoEncajanTrasEjecutar" in HTML
    assert "no han pasado a la salida" in HTML
    assert "Descargar las filas que no han pasado" not in HTML
    assert "descargar-apartadas" not in HTML
    assert "registradas en la tarjeta" not in HTML
    # Nada de la 0.9.1 queda en la interfaz.
    assert "dialogo-no-encajan" not in HTML
    assert "showModal" not in HTML.split("aviso-no-encajan")[1].split("</script>")[0]
    assert "Incluirlas tal cual" not in HTML
    assert "Incluir las filas apartadas tal cual" not in HTML
    assert "Decidir luego" not in HTML
    assert "decision-apartadas" not in HTML
    assert "incluir_apartadas" not in HTML
    assert "decision_apartadas" not in HTML


def test_pivotar_sumar_bloquea_sin_cifra():
    """«Filas a columnas» sumando no obvia un valor que no es número."""
    tabla = Tabla(
        (Columna("mes", "texto"), Columna("canal", "texto"), Columna("importe", "numero")),
        [
            {"mes": "ene", "canal": "web", "importe": "10"},
            {"mes": "ene", "canal": "web", "importe": "pendiente"},
        ],
    )
    parametros = {
        "agrupar": ["mes"],
        "columna_clave": "canal",
        "columna_valor": "importe",
        "medida": "sumar",
    }
    with pytest.raises(ValorQueNoEncajaError, match="No se ha calculado"):
        ejecutar_accion("filas_a_columnas", parametros, [tabla])
    # Contar no calcula sobre el valor: sigue funcionando.
    contado = ejecutar_accion("filas_a_columnas", {**parametros, "medida": "contar"}, [tabla])
    assert contado.tabla.filas[0]["web"] == 2
