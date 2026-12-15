"""Bucle punto 8 → volver al 1 (0.11.7): contraste y mejoras.

8 Formatos: la fila final vacía de XLSX/ODS/HTML no se pierde en
  silencio, se avisa en llano.
1 Catálogo: buscar encuentra las 62 (heredadas incluidas) y el
  nombre propio manda en el ranking.
Contraste QA 0.11.5: porcentaje+número ambiguo rechazado y plural
  de apartadas/incumple.
"""

import pytest

from etlmaster import formatos as fmt
from etlmaster.catalogo_fase2 import buscar_catalogo
from etlmaster.nodos import ejecutar_accion
from etlmaster.tipos import Columna, Tabla
from fabricas import hacer_tabla


@pytest.mark.parametrize(
    ("escribir", "extension"),
    [(fmt.escribir_xlsx, "xlsx"), (fmt.escribir_ods, "ods"), (fmt.escribir_html, "html")],
)
def test_fila_final_vacia_avisa_no_se_pierde_en_silencio(escribir, extension):
    tabla = Tabla(
        (Columna("id", "entero"), Columna("nombre", "texto")),
        [{"id": "1", "nombre": "Ana"}, {"id": "", "nombre": ""}],
    )
    _columnas, filas, avisos = fmt.leer_archivo_con_avisos(
        f"x.{extension}", escribir(tabla)
    )
    assert len(filas) == 1
    assert any("última fila venía vacía" in aviso for aviso in avisos)


def test_buscar_encuentra_las_62_y_nombre_propio_manda():
    assert len(buscar_catalogo("", "")) == 64
    assert buscar_catalogo("juntar", "")[0]["nombre"].startswith("Juntar dos archivos")
    assert buscar_catalogo("facturas vencidas", "")[0]["nombre"] == (
        "Preparar facturas vencidas"
    )
    assert buscar_catalogo("clientes sin repetidos", "")[0]["nombre"] == (
        "Preparar la lista de clientes sin repetidos"
    )
    assert buscar_catalogo("inventario", "")[0]["nombre"] == (
        "Preparar el inventario para revisar"
    )


def _modificar(operacion, columnas, filas):
    return ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "id",
            "operandos": [
                {"valor_clave": "1", "columna": "pct"},
                {"valor_clave": "2", "columna": "num"},
            ],
            "operacion": operacion,
            "columna_destino": "r",
        },
        [hacer_tabla(columnas, filas)],
    )


def test_porcentaje_mas_numero_ambiguo_rechazado_multiplicar_vale():
    columnas = [("id", "texto"), ("pct", "porcentaje"), ("num", "numero")]
    filas = [
        {"id": "1", "pct": "25", "num": "0"},
        {"id": "2", "pct": "0", "num": "80"},
        {"id": "3", "pct": "0", "num": "0"},
    ]
    with pytest.raises(ValueError, match="ambiguo"):
        _modificar("sumar", columnas, filas)
    resultado = _modificar("multiplicar", columnas, filas)
    assert resultado.tabla.filas[0]["r"] in (20, "20", 20.0)
