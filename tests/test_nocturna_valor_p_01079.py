"""Nocturna ciclo 6: valor p sin cero imposible (0.10.88).

Diagonal de entornos (autónomo, restaurante, fábrica, cooperativa,
servicios técnicos) y banco de construcción con R real: un contraste
muy claro devuelve p = 0 por redondeo de R y se enseñaba «valor
p = 0», que es falso. Ahora por debajo de 0,001 se enseña «< 0,001»
en supuestos, avisos, texto con huecos y cifras de la interfaz. Sin
R, la pieza queda en espera con sus descriptivos y sin p inventado.
"""

from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.banco import formatear_p
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_formatear_p_nunca_cero():
    """p diminuto se enseña como < 0,001; el resto, normal."""
    assert formatear_p(0) == "< 0,001"
    assert formatear_p(8e-10) == "< 0,001"
    assert formatear_p(0.0009) == "< 0,001"
    assert formatear_p(0.005) == "0,005"
    assert formatear_p(0.04) == "0,04"
    assert formatear_p(0.5) == "0,5"
    assert formatear_p(1) == "1"


class _MotorPMinimo:
    """R que devuelve p = 0 por redondeo, como el R real."""

    def estado(self):
        return {"disponible": True, "estado": "listo"}

    def comparar_grupos(self, tabla, columna_grupo, columna_valor, grupo_a, grupo_b):
        return {
            "intervalo_min": 11.4,
            "intervalo_max": 17.6,
            "p_valor": 0,
            "p_valor_mann_whitney": 8e-10,
            "shapiro_a": 0.5,
            "shapiro_b": 0.5,
        }


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal y motor p mínimo."""
    return Servicio(
        crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"),
        motor_r=_MotorPMinimo(),
    )


def test_supuestos_ensenan_p_menor_que(servicio):
    """Comparar grupos con p = 0 de R se lee «< 0,001»."""
    proyecto = servicio.crear_proyecto("Ventas canal", "")
    filas = ["canal,importe"]
    for i in range(15):
        filas.append(f"Tienda,{80 + i % 5}")
        filas.append(f"Online,{110 + i % 4}")
    servicio.subir_fuente(
        proyecto["id"], "ventas.csv", ("\n".join(filas) + "\n").encode()
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = list(flujo["nodos"]) + [
        {
            "id": "salida1",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "ventas limpias",
            "parametros": {},
            "x": 600,
            "y": 40,
        }
    ]
    servicio.guardar_flujo(
        proyecto["id"],
        nodos,
        [
            {
                "id": "c1",
                "origen_id": fuente["id"],
                "destino_id": "salida1",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida_id = servicio.listar_salidas(proyecto["id"])[0]["id"]
    piezas = [
        {
            "id": "e1",
            "tipo": "elegir_tabla",
            "nombre": "ventas limpias",
            "parametros": {"salida_id": salida_id},
            "x": 20,
            "y": 20,
        },
        {
            "id": "cmp1",
            "tipo": "comparar_grupos",
            "nombre": "Comparar grupos",
            "parametros": {
                "columna_grupo": "canal",
                "columna_valor": "importe",
                "grupo_a": "Tienda",
                "grupo_b": "Online",
            },
            "x": 300,
            "y": 20,
        },
    ]
    cables = [
        {
            "id": "k1",
            "origen_id": "e1",
            "destino_id": "cmp1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        }
    ]
    servicio.guardar_banco(proyecto["id"], piezas, cables)
    servicio.ejecutar_banco(proyecto["id"])
    comparar = servicio.inspeccionar_banco(proyecto["id"], pieza_id="cmp1")
    supuestos = " ".join(comparar["supuestos"])
    assert "El valor p (< 0,001)" in supuestos
    assert "valor p (0)" not in supuestos


def test_interfaz_cifras_p_sin_cero():
    """Las cifras p de la interfaz también enseñan < 0,001."""
    assert 'return "< 0,001"' in HTML
    assert "numeroBanco(valor, campo)" in HTML
    # En móvil la cifra no se estrangula a un carácter por línea.
    assert "grid-template-columns:minmax(0,1fr) auto" in HTML


def test_version_01079():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.88"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.88"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.88)" in (RAIZ / "README.md").read_text(encoding="utf-8")
