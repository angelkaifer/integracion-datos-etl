"""Matching difuso (0.10.9): «Buscar parecidos en otra tabla».

Hueco de la segunda ronda: los nombres llegan con acentos,
mayúsculas, abreviaturas y letras cambiadas, y cruzarlos a mano no
escala. El paso propone con parecido y estado; nunca fusiona ni
asigna en silencio: lo ambiguo queda «revisar» sin traer columnas.
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla


def _clientes():
    return hacer_tabla(
        [("cliente", "texto"), ("codigo", "texto")],
        [
            {"cliente": "Juan García López", "codigo": "C1"},
            {"cliente": "María Carmen Ruiz", "codigo": "C2"},
            {"cliente": "Talleres Pérez", "codigo": "C3"},
            {"cliente": "Ana López", "codigo": "C4"},
            {"cliente": "Ana Lopes", "codigo": "C5"},
        ],
    )


def _banco():
    return hacer_tabla(
        [("concepto", "texto"), ("importe", "numero")],
        [
            {"concepto": "J. GARCÍA LÓPEZ", "importe": "100"},
            {"concepto": "Mª Carmen Ruiz", "importe": "200"},
            {"concepto": "TALLERES PEREZ S.L.", "importe": "300"},
            {"concepto": "Ana López", "importe": "400"},
            {"concepto": "Persona Desconocida", "importe": "500"},
            {"concepto": None, "importe": "600"},
        ],
    )


def _buscar(principal=None, secundaria=None, **extra):
    parametros = {
        "columna_principal": "concepto",
        "columna_secundaria": "cliente",
        "columnas_a_traer": ["codigo"],
    }
    parametros.update(extra)
    return ejecutar_accion(
        "buscar_parecidos", parametros, [principal or _banco(), secundaria or _clientes()]
    )


def test_variantes_exactas_seguro_y_trae_codigo():
    """Inicial, Mª y forma jurídica: seguro con el código traído."""
    resultado = _buscar()
    filas = resultado.tabla.filas
    assert [f["estado del parecido"] for f in filas] == [
        "seguro",
        "seguro",
        "seguro",
        "revisar",
        "sin pareja",
        "sin pareja",
    ]
    assert filas[0]["candidato propuesto"] == "Juan García López"
    assert filas[0]["parecido"] == pytest.approx(96.7)
    assert filas[0]["codigo"] == "C1"
    assert filas[1]["parecido"] == 100.0
    assert filas[1]["codigo"] == "C2"
    assert filas[2]["parecido"] == 100.0
    assert filas[2]["codigo"] == "C3"
    assert "3 seguro, 1 a revisar y 2 sin pareja, de 6 filas" in resultado.avisos[0]
    assert any("vacío y no puede tener pareja" in aviso for aviso in resultado.avisos)


def test_ambiguo_no_asigna_y_ensena_el_otro():
    """«Ana López» con «Ana Lopes» cerca: revisar, sin código, con otro."""
    fila = _buscar().tabla.filas[3]
    assert fila["estado del parecido"] == "revisar"
    assert fila["candidato propuesto"] == "Ana López"
    assert fila["parecido"] == 100.0
    assert fila["otro candidato"] == "Ana Lopes"
    assert fila["parecido del otro"] == 90.0
    # Lo ambiguo nunca se asigna en silencio.
    assert fila["codigo"] is None


def test_sin_pareja_no_trae_nada():
    fila = _buscar().tabla.filas[4]
    assert fila["estado del parecido"] == "sin pareja"
    assert fila["parecido"] < 85.0
    assert fila["codigo"] is None


def test_orden_de_apellidos_y_letra_cambiada():
    principal = hacer_tabla(
        [("concepto", "texto")],
        [{"concepto": "García López, Juan"}, {"concepto": "Juan Garsia"}],
    )
    secundaria = hacer_tabla(
        [("cliente", "texto"), ("codigo", "texto")],
        [
            {"cliente": "Juan García López", "codigo": "C1"},
            {"cliente": "Juan García", "codigo": "C9"},
        ],
    )
    filas = _buscar(principal, secundaria).tabla.filas
    assert filas[0]["candidato propuesto"] == "Juan García López"
    assert filas[0]["parecido"] == 100.0
    assert filas[0]["estado del parecido"] == "seguro"
    assert filas[1]["candidato propuesto"] == "Juan García"
    assert filas[1]["parecido"] == pytest.approx(91.7)


def test_candidato_repetido_con_datos_distintos_es_revisar():
    """Mismo nombre dos veces con códigos distintos: no se elige uno."""
    principal = hacer_tabla([("concepto", "texto")], [{"concepto": "Ana López"}])
    secundaria = hacer_tabla(
        [("cliente", "texto"), ("codigo", "texto")],
        [
            {"cliente": "Ana López", "codigo": "C4"},
            {"cliente": "ANA LOPEZ", "codigo": "C44"},
        ],
    )
    fila = _buscar(principal, secundaria).tabla.filas[0]
    assert fila["estado del parecido"] == "revisar"
    assert fila["codigo"] is None


def test_umbral_en_llano_y_errores():
    principal = hacer_tabla([("concepto", "texto")], [{"concepto": "Juan Garsia"}])
    secundaria = hacer_tabla(
        [("cliente", "texto"), ("codigo", "texto")],
        [{"cliente": "Juan García", "codigo": "C9"}],
    )
    # Con umbral 95, un 91,7 ya no propone pareja.
    fila = _buscar(principal, secundaria, umbral=95).tabla.filas[0]
    assert fila["estado del parecido"] == "sin pareja"
    with pytest.raises(ValueError, match="entre 50 y 100"):
        _buscar(principal, secundaria, umbral=10)
    with pytest.raises(ValueError, match="entre 50 y 100"):
        _buscar(principal, secundaria, umbral="mucho")


def test_demasiadas_comparaciones_se_para_en_llano():
    """Bloqueo superado: error en llano, no cuelgue."""
    principal = hacer_tabla(
        [("concepto", "texto")], [{"concepto": f"Cliente Común {i}"} for i in range(1500)]
    )
    secundaria = hacer_tabla(
        [("cliente", "texto"), ("codigo", "texto")],
        [{"cliente": f"Cliente Común {i}", "codigo": f"C{i}"} for i in range(1500)],
    )
    with pytest.raises(ValueError, match="demasiados nombres que comparar"):
        _buscar(principal, secundaria)


def test_catalogo_descubrible_en_el_menu():
    unir = next(g for g in catalogo_menu() if g["grupo"] == "Unir tablas")
    nombres = [a["nombre"] for a in unir["acciones"]]
    assert "Buscar parecidos en otra tabla" in nombres
    accion = accion_por_id("buscar_parecidos")
    assert "Nunca fusiona ni asigna en silencio" in accion["descripcion"]
    assert "nombres parecidos" in accion["sinonimos"]
    assert accion["num_entradas"] == 2
