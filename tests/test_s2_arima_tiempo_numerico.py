"""S2: ARIMA con columna de tiempo numérica (año, mes, índice).

Antes: el código R generado solo leía el tiempo como fecha, así que
un año 2015..2026 o un índice 1..24 daban NA en todas las filas y
la pieza explotaba con un error de R en inglés. El tiempo numérico
es el caso más común en series anuales/mensuales de una pyme.
"""

import shutil
from pathlib import Path

import pytest

from etlmaster.banco_fase2 import ejecutar_fase2
from etlmaster.r_externo import MotorRscript
from etlmaster.tipos import Columna, Tabla

sin_r = pytest.mark.skipif(shutil.which("Rscript") is None, reason="sin R en este equipo")


def _tabla(tipo_tiempo, tiempos, valores=None):
    valores = valores or [10 + i + (i % 3) for i in range(len(tiempos))]
    return Tabla(
        (Columna("cuando", tipo_tiempo), Columna("v", "numero")),
        [{"cuando": t, "v": v} for t, v in zip(tiempos, valores, strict=True)],
    )


@sin_r
@pytest.mark.parametrize(
    ("tipo_tiempo", "tiempos"),
    [
        ("entero", list(range(2015, 2027))),  # año
        ("numero", list(range(1, 25))),  # índice de mes
        ("texto", [str(anio) for anio in range(2015, 2027)]),  # año como texto
        ("texto", [f"{2015 + i / 12:.4f}".replace(".", ",") for i in range(24)]),
    ],
)
def test_arima_tiempo_numerico_calcula_y_ordena(tipo_tiempo, tiempos):
    parametros = {"columna_valor": "v", "columna_tiempo": "cuando"}
    en_orden = ejecutar_fase2(_tabla(tipo_tiempo, tiempos), "arima", parametros, MotorRscript())
    valores = [10 + i + (i % 3) for i in range(len(tiempos))]
    al_reves = ejecutar_fase2(
        _tabla(tipo_tiempo, list(reversed(tiempos)), list(reversed(valores))),
        "arima",
        parametros,
        MotorRscript(),
    )
    assert en_orden["estado"] == "al_dia"
    assert en_orden["cifra"]["filas_usadas"] == len(tiempos)
    assert not any("no se leen como fecha" in a for a in en_orden["avisos"])
    # Ordenar por el número, no por el orden de llegada de las filas.
    assert al_reves["cifra"]["prevision_1"] == pytest.approx(en_orden["cifra"]["prevision_1"])
    assert al_reves["cifra"]["aicc"] == pytest.approx(en_orden["cifra"]["aicc"])


@sin_r
def test_arima_tiempo_numerico_con_hueco_avisa_en_llano():
    tiempos = [2015, 2016, 2017, 2019, 2020, 2021, 2022, 2023, 2024, 2025]
    resultado = ejecutar_fase2(
        _tabla("entero", tiempos),
        "arima",
        {"columna_valor": "v", "columna_tiempo": "cuando"},
        MotorRscript(),
    )
    assert resultado["estado"] == "al_dia"
    texto = " ".join(resultado["avisos"]).lower()
    assert "hueco" in texto
    assert "2018" in texto or "2017" in texto


@sin_r
def test_pieza_fase2_por_ejecutar_pieza_con_r_real():
    # Simulación S2 B: el envoltorio del motor se cerraba sobre la
    # variable «motor» ya reasignada a sí mismo y toda pieza fase 2
    # con R real fallaba por esta ruta (la de la app).
    from etlmaster.banco import ejecutar_pieza
    from etlmaster.dominio import CableBanco, PiezaBanco

    tab = _tabla("entero", list(range(2015, 2027)))
    pieza = PiezaBanco(
        id="g",
        proyecto_id="p",
        tipo="variante_arima",
        nombre="ARIMA",
        parametros={"columna_valor": "v", "columna_tiempo": "cuando"},
    )
    entradas = [
        {
            "cable": CableBanco(id="c", proyecto_id="p", origen_id="o", destino_id="g"),
            "origen_id": "o",
            "resultado": {
                "tabla": {
                    "columnas": [
                        {"nombre": "cuando", "tipo": "entero"},
                        {"nombre": "v", "tipo": "numero"},
                    ],
                    "filas": tab.filas,
                }
            },
        }
    ]
    resultado = ejecutar_pieza(pieza, entradas, {"motor_r": MotorRscript()})
    assert resultado["estado"] == "al_dia"
    assert resultado["cifra"]["filas_usadas"] == 12


def test_comparar_grupos_cuentas_con_tercer_grupo():
    # Simulación S2 B009: 60 entran, 40 usadas (A+B), 0 ausentes:
    # el grupo C desaparecía de las cuentas.
    from etlmaster.banco import ejecutar_pieza
    from etlmaster.dominio import CableBanco, PiezaBanco

    filas = [{"grupo": g, "valor": 10 + i} for i, g in enumerate(["A", "B", "C"] * 20)]
    pieza = PiezaBanco(
        id="g",
        proyecto_id="p",
        tipo="comparar_grupos",
        nombre="comparar",
        parametros={
            "columna_valor": "valor",
            "columna_grupo": "grupo",
            "grupo_a": "A",
            "grupo_b": "B",
        },
    )
    entradas = [
        {
            "cable": CableBanco(id="c", proyecto_id="p", origen_id="o", destino_id="g"),
            "origen_id": "o",
            "resultado": {
                "tabla": {
                    "columnas": [
                        {"nombre": "grupo", "tipo": "texto"},
                        {"nombre": "valor", "tipo": "numero"},
                    ],
                    "filas": filas,
                }
            },
        }
    ]
    try:
        resultado = ejecutar_pieza(pieza, entradas, {})
    except Exception as error:  # sin R: parcial descriptivo en datos
        resultado = error.datos
    assert resultado["filas_entrada"] == 60
    assert resultado["filas_usadas"] == 40
    assert resultado["ausentes"] == 20
    assert resultado["filas_usadas"] + resultado["ausentes"] == 60


def test_grafico_investigacion_se_encuentra_por_sus_tipos():
    # Simulación S2 A28/A29: «histograma» y «caja grupo» daban 0
    # resultados en el buscador de la paleta (título+descripción+
    # familia) aunque la pieza los hace.
    from etlmaster.banco import pieza_catalogo

    texto = pieza_catalogo("grafico_investigacion")["descripcion"]
    for palabra in ("histograma", "densidad", "caja por grupo", "residuos"):
        assert palabra in texto


def test_texto_r_sin_instalacion_en_un_clic_en_el_banco():
    # R: solo enlace oficial de la última versión + «Comprobar R»,
    # sin instalación automática (decisión de Angel, 2026-12-15).
    raiz = Path(__file__).resolve().parents[1] / "src" / "etlmaster"
    for nombre in (
        "banco.py",
        "banco_fase2.py",
        "plantillas.py",
        "aplicacion.py",
        "interfaz.html",
    ):
        fuente = (raiz / nombre).read_text(encoding="utf-8")
        assert "instalación en un clic" not in fuente, nombre
        assert "instalar en un clic" not in fuente, nombre
