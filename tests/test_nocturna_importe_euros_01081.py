"""Nocturna ciclo 8: importes en euros como número (0.10.83).

Diagonal analista/inmobiliaria/agencia/RRHH/integrador y formatos de
llegada: el extracto del banco trae «1.234,56 €» y el pago contable
«(250,00 €)», y la columna se detectaba como texto. Ahora la moneda
en un extremo (€ o EUR) es adorno y el importe es número, con la
llegada en bruto intacta. «12 €/mes» sigue sin ser un número.
"""

from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.tipos import convertir, interpretar_numero

RAIZ = Path(__file__).resolve().parents[1]


def test_importes_en_euros_son_numero():
    """€/EUR en un extremo, contable incluido; el resto no."""
    assert interpretar_numero("1.234,56 €") == 1234.56
    assert interpretar_numero("(250,00 €)") == -250.0
    assert interpretar_numero("€ 1.234,56") == 1234.56
    assert interpretar_numero("-1.234,56 €") == -1234.56
    assert interpretar_numero("1.234,56 EUR") == 1234.56
    assert interpretar_numero("(250,00 EUR)") == -250.0
    assert interpretar_numero("12 €/mes") is None
    assert interpretar_numero("12 EUR/mes") is None
    assert interpretar_numero("€") is None
    assert convertir("1.234,56 €", "numero") == 1234.56


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal."""
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


def test_llegada_banco_detecta_numero_y_conserva_bruto(servicio):
    """Extracto con €: tipo número y filas tal cual llegaron."""
    proyecto = servicio.crear_proyecto("Banco", "")
    fuente = servicio.subir_fuente(
        proyecto["id"],
        "banco.csv",
        "fecha;concepto;importe\n"
        "2026-01-03;Cobro;1.234,56 €\n"
        "2026-01-04;Pago;(250,00 €)\n".encode(),
    )
    tipos = {c["nombre"]: c["tipo"] for c in fuente["columnas"]}
    assert tipos["importe"] == "numero"
    panel = servicio.filas_fuente(proyecto["id"], fuente["id"])
    assert [f["importe"] for f in panel["filas"]] == ["1.234,56 €", "(250,00 €)"]


def test_version_01081():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.83"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.83"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.83)" in (RAIZ / "README.md").read_text(encoding="utf-8")
