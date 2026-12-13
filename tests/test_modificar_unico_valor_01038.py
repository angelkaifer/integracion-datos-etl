"""Modificar un único valor (0.10.38): una sola celda, o nada.

Punto 5 del testeo de Angel: faltaba un nodo para modificar un único
valor sin recurrir a buscar y reemplazar asegurándose a mano de que
solo había uno. La garantía central es atómica: con 0 filas o con más
de 1 encontradas, error en llano con la cifra real y ni una celda
cambiada; con exactamente 1, cambia solo esa celda.
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla


def _productos():
    return hacer_tabla(
        [("codigo", "texto"), ("nombre", "texto"), ("precio", "numero")],
        [
            {"codigo": "A-123", "nombre": "Tornillo", "precio": "10,00"},
            {"codigo": "B-200", "nombre": "Tuerca", "precio": "20,50"},
            {"codigo": "C-300", "nombre": "Arandela", "precio": "20,50"},
        ],
    )


def _params(**cambios):
    base = {
        "columna": "precio",
        "columna_referencia": "codigo",
        "valor_referencia": "A-123",
        "valor_nuevo": "45,99",
    }
    return {**base, **cambios}


def test_exactamente_una_fila_cambia_solo_esa_celda():
    tabla = _productos()
    r = ejecutar_accion("modificar_unico_valor", _params(), [tabla])
    assert r.tabla.filas == (
        {"codigo": "A-123", "nombre": "Tornillo", "precio": 45.99},
        {"codigo": "B-200", "nombre": "Tuerca", "precio": "20,50"},
        {"codigo": "C-300", "nombre": "Arandela", "precio": "20,50"},
    )
    assert r.filas_error == ()
    assert r.descartadas == 0
    assert "una sola celda" in r.avisos[0]
    assert "«codigo» es «A-123»" in r.avisos[0]
    # La tabla de entrada no se toca: el cambio vive en el resultado.
    assert tabla.filas[0]["precio"] == "10,00"


def test_cero_filas_error_con_la_cifra_y_sin_cambiar_nada():
    tabla = _productos()
    with pytest.raises(ValueError, match="encontrado 0 filas") as error:
        ejecutar_accion("modificar_unico_valor", _params(valor_referencia="Z-999"), [tabla])
    assert "No se ha cambiado nada" in str(error.value)
    assert "exactamente una fila" in str(error.value)
    assert tabla.filas == _productos().filas


def test_mas_de_una_fila_error_con_la_cifra_y_sin_cambiar_nada():
    # Localizar por el valor actual de «precio»: 20,50 está en dos filas.
    tabla = _productos()
    with pytest.raises(ValueError, match="encontrado 2 filas") as error:
        ejecutar_accion(
            "modificar_unico_valor",
            _params(columna_referencia="", valor_referencia="20,50", valor_nuevo="99"),
            [tabla],
        )
    assert "No se ha cambiado nada" in str(error.value)
    assert tabla.filas == _productos().filas


def test_localizar_por_el_valor_actual_de_la_misma_columna():
    tabla = _productos()
    r = ejecutar_accion(
        "modificar_unico_valor",
        _params(columna_referencia="", valor_referencia="10.00", valor_nuevo="11,25"),
        [tabla],
    )
    assert [f["precio"] for f in r.tabla.filas] == [11.25, "20,50", "20,50"]


def test_texto_exacto_distingue_mayusculas():
    # «a-123» no es «A-123»: son códigos distintos, 0 encontradas.
    with pytest.raises(ValueError, match="encontrado 0 filas"):
        ejecutar_accion("modificar_unico_valor", _params(valor_referencia="a-123"), [_productos()])


def test_numero_con_coma_y_con_punto_en_referencia_y_en_valor_nuevo():
    tabla = _productos()
    r = ejecutar_accion(
        "modificar_unico_valor",
        _params(valor_referencia="B-200", valor_nuevo="21.75"),
        [tabla],
    )
    assert r.tabla.filas[1]["precio"] == 21.75
    # La referencia numérica también vale con punto contra coma guardada.
    r = ejecutar_accion(
        "modificar_unico_valor",
        _params(
            columna="nombre",
            columna_referencia="precio",
            valor_referencia="10.00",
            valor_nuevo="Tornillo grande",
        ),
        [tabla],
    )
    assert r.tabla.filas[0]["nombre"] == "Tornillo grande"
    assert r.tabla.filas[0]["precio"] == "10,00"


def test_fecha_si_no_y_vacio():
    tabla = hacer_tabla(
        [("codigo", "texto"), ("vencimiento", "fecha"), ("activo", "si_no")],
        [
            {"codigo": "A-123", "vencimiento": "2026-02-05", "activo": "sí"},
            {"codigo": "B-200", "vencimiento": "2026-03-01", "activo": "no"},
        ],
    )
    r = ejecutar_accion(
        "modificar_unico_valor",
        _params(columna="vencimiento", valor_nuevo="31/12/2026"),
        [tabla],
    )
    assert r.tabla.filas[0]["vencimiento"] == "2026-12-31"
    assert r.tabla.filas[1]["vencimiento"] == "2026-03-01"
    r = ejecutar_accion(
        "modificar_unico_valor",
        _params(columna="activo", valor_nuevo="no"),
        [tabla],
    )
    assert r.tabla.filas[0]["activo"] is False
    # Vacío deja la celda vacía, y localizar la celda vacía también vale.
    r = ejecutar_accion(
        "modificar_unico_valor",
        _params(columna="vencimiento", valor_nuevo=""),
        [tabla],
    )
    assert r.tabla.filas[0]["vencimiento"] is None
    r = ejecutar_accion(
        "modificar_unico_valor",
        _params(
            columna="activo",
            columna_referencia="vencimiento",
            valor_referencia="",
            valor_nuevo="sí",
        ),
        [r.tabla],
    )
    assert r.tabla.filas[0]["activo"] is True


def test_vacio_que_no_es_unico_no_cambia_nada():
    tabla = hacer_tabla(
        [("codigo", "texto"), ("telefono", "texto")],
        [
            {"codigo": "A-123", "telefono": None},
            {"codigo": "B-200", "telefono": ""},
            {"codigo": "C-300", "telefono": "654123456"},
        ],
    )
    with pytest.raises(ValueError, match="encontrado 2 filas"):
        ejecutar_accion(
            "modificar_unico_valor",
            _params(
                columna="telefono",
                columna_referencia="telefono",
                valor_referencia="",
                valor_nuevo="600111222",
            ),
            [tabla],
        )
    assert tabla.filas[0]["telefono"] is None
    assert tabla.filas[2]["telefono"] == "654123456"


def test_columna_inexistente_en_llano():
    with pytest.raises(ValueError, match="no existe en la tabla"):
        ejecutar_accion("modificar_unico_valor", _params(columna="peso"), [_productos()])
    with pytest.raises(ValueError, match="no existe en la tabla"):
        ejecutar_accion(
            "modificar_unico_valor",
            _params(columna_referencia="referencia"),
            [_productos()],
        )


def test_valor_nuevo_invalido_para_el_tipo_no_cambia_nada():
    tabla = _productos()
    with pytest.raises(ValueError, match="El valor nuevo") as error:
        ejecutar_accion("modificar_unico_valor", _params(valor_nuevo="caro"), [tabla])
    assert "«precio»" in str(error.value)
    assert tabla.filas == _productos().filas


def test_valor_que_identifica_invalido_no_es_cero_filas():
    # Un valor de referencia que no encaja con su columna es error de
    # parámetro, no un «0 filas encontradas» que despiste.
    with pytest.raises(ValueError, match="El valor que identifica la fila"):
        ejecutar_accion(
            "modificar_unico_valor",
            _params(columna_referencia="precio", valor_referencia="caro"),
            [_productos()],
        )


def test_entero_no_admite_decimales_y_porcentaje_se_convierte():
    tabla = hacer_tabla(
        [("codigo", "texto"), ("unidades", "entero"), ("descuento", "porcentaje")],
        [
            {"codigo": "A-123", "unidades": "3", "descuento": "10"},
            {"codigo": "B-200", "unidades": "5", "descuento": "0"},
        ],
    )
    with pytest.raises(ValueError, match="El valor nuevo"):
        ejecutar_accion(
            "modificar_unico_valor",
            _params(columna="unidades", valor_nuevo="3,5"),
            [tabla],
        )
    r = ejecutar_accion(
        "modificar_unico_valor",
        _params(columna="descuento", valor_nuevo="28,5 %"),
        [tabla],
    )
    assert r.tabla.filas[0]["descuento"] == 28.5


def test_catalogo_menu_junto_a_buscar_y_reemplazar_y_buscador():
    accion = accion_por_id("modificar_unico_valor")
    assert accion["nombre"] == "Cambiar valores"  # renombrado en 0.10.60
    assert accion["grupo"] == "Limpiar"
    assert accion["subgrupo"] == "Valores"
    assert "modificar" in accion["sinonimos"]
    assert "varios cambios" in accion["descripcion"]
    menu = catalogo_menu()
    assert [len(g["acciones"]) for g in menu] == [15, 9, 33]
    limpiar = [a["id"] for a in menu[0]["acciones"]]
    assert limpiar.index("modificar_unico_valor") == limpiar.index("buscar_reemplazar") + 1
    claves = [p["clave"] for p in accion["parametros"]]
    assert claves == ["cambios", "columna", "columna_referencia", "valor_referencia", "valor_nuevo"]
