"""Tests del flujo: validación del lienzo y ejecución completa."""

import pytest

from etlmaster.flujo import ejecutar_flujo, validar_flujo
from fabricas import (
    conexion,
    nodo_accion,
    nodo_fuente,
    nodo_salida,
    tabla_clientes,
    tabla_ejemplo,
    tabla_pedidos,
)


def flujo_valido():
    """Fuente pedidos → mayúsculas → unir con clientes → salida."""
    nodos = [
        nodo_fuente("n-pedidos", "fuente-pedidos", "pedidos.csv"),
        nodo_fuente("n-clientes", "fuente-clientes", "clientes.csv"),
        nodo_accion("n-mayus", "mayusculas", {"columna": "id_pedido"}),
        nodo_accion(
            "n-unir",
            "unir_tablas",
            {
                "clave_principal": "correo_cliente",
                "clave_secundaria": "email",
                "modo": "izquierda",
            },
        ),
        nodo_salida("n-salida", "Pedidos con cliente"),
    ]
    conexiones = [
        conexion("c1", "n-pedidos", "n-mayus"),
        conexion("c2", "n-mayus", "n-unir", puerto=0),
        conexion("c3", "n-clientes", "n-unir", puerto=1),
        conexion("c4", "n-unir", "n-salida"),
    ]
    tablas = {"fuente-pedidos": tabla_pedidos(), "fuente-clientes": tabla_clientes()}
    return nodos, conexiones, tablas


def test_ejecutar_flujo_completo():
    nodos, conexiones, tablas = flujo_valido()
    resultados = ejecutar_flujo(nodos, conexiones, tablas)
    salida = resultados["n-salida"]
    assert salida.columnas == resultados["n-unir"].columnas
    assert salida.tabla.nombres() == [
        "id_pedido",
        "correo_cliente",
        "importe",
        "nombre",
        "telefono",
    ]
    assert len(salida.tabla.filas) == 3
    assert salida.tabla.filas[0]["nombre"] == "Lucía Fernández"
    assert salida.tabla.filas[2]["nombre"] is None


def test_ejecutar_hasta_un_nodo_solo_ancestros():
    nodos, conexiones, tablas = flujo_valido()
    resultados = ejecutar_flujo(nodos, conexiones, tablas, hasta_nodo_id="n-mayus")
    assert set(resultados) == {"n-pedidos", "n-mayus"}


def test_salida_de_error_alimenta_otro_nodo():
    """Las filas malas de la fuente se pueden trabajar por la salida de error."""
    nodos = [
        nodo_fuente("n-fuente", "fuente-ventas", "ventas_sucias.csv"),
        nodo_accion(
            "n-corregir",
            "seleccionar_renombrar",
            {
                "columnas": [
                    {"origen": "cliente", "destino": "cliente"},
                    {"origen": "email", "destino": "email"},
                    {"origen": "importe", "destino": "importe"},
                ]
            },
        ),
        nodo_salida("n-salida", "Filas a revisar"),
    ]
    conexiones = [
        conexion("c1", "n-fuente", "n-corregir", salida="error"),
        conexion("c2", "n-corregir", "n-salida"),
    ]
    resultados = ejecutar_flujo(
        nodos, conexiones, {"fuente-ventas": tabla_ejemplo("ventas_sucias.csv")}
    )
    fuente = resultados["n-fuente"]
    assert len(fuente.filas_error) == 3
    malas = {error.columnas_malas for error in fuente.filas_error}
    assert malas == {("email",), ("fecha_compra",), ("importe",)}
    # El nodo siguiente recibe solo las 3 filas malas; al seleccionar, las
    # que siguen sin encajar (email e importe) vuelven a la salida de error.
    salida = resultados["n-salida"]
    assert len(salida.tabla.filas) == 1  # la de la fecha imposible ya encaja
    assert salida.tabla.filas[0]["cliente"] == "Elena Sanz"
    assert len(salida.filas_error) == 2


def test_nodo_sin_conectar_avisa_sin_excepcion():
    nodos = [nodo_accion("n1", "mayusculas", {"columna": "canal"})]
    resultados = ejecutar_flujo(nodos, [], {})
    assert resultados["n1"].tabla.filas == ()
    assert resultados["n1"].avisos[0].startswith("Conecta este nodo")


def test_fuente_sin_datos_avisa():
    nodos = [nodo_fuente("n1", "fuente-x", "x.csv")]
    resultados = ejecutar_flujo(nodos, [], {})
    assert resultados["n1"].tabla.filas == ()
    assert "todavía no tiene datos" in resultados["n1"].avisos[0]


def test_validar_flujo_valido():
    nodos, conexiones, _ = flujo_valido()
    validar_flujo(nodos, conexiones)  # no lanza


def test_validar_ciclo():
    nodos = [
        nodo_accion("a", "duplicar_tabla"),
        nodo_accion("b", "duplicar_tabla"),
    ]
    conexiones = [conexion("c1", "a", "b"), conexion("c2", "b", "a")]
    with pytest.raises(ValueError, match="ciclo"):
        validar_flujo(nodos, conexiones)


def test_validar_autoconexion():
    nodos = [nodo_accion("a", "duplicar_tabla")]
    with pytest.raises(ValueError, match="consigo mismo"):
        validar_flujo(nodos, [conexion("c1", "a", "a")])


def test_validar_salida_nombre_duplicado():
    nodos = [nodo_salida("s1", "Ventas"), nodo_salida("s2", "ventas")]
    with pytest.raises(ValueError, match="Ya hay una salida llamada"):
        validar_flujo(nodos, [])


def test_validar_accion_desconocida_y_fuente_sin_fuente():
    with pytest.raises(ValueError, match="acción que no existe"):
        validar_flujo([nodo_accion("a", "magia")], [])
    sin_fuente = nodo_fuente("f", "fuente-1")
    sin_fuente.fuente_id = None
    with pytest.raises(ValueError, match="no tiene fuente asignada"):
        validar_flujo([sin_fuente], [])


def test_validar_conexion_a_nodo_inexistente():
    nodos = [nodo_accion("a", "duplicar_tabla")]
    with pytest.raises(ValueError, match="ya no existe"):
        validar_flujo(nodos, [conexion("c1", "fantasma", "a")])


def test_validar_dos_conexiones_al_mismo_puerto():
    nodos = [
        nodo_fuente("f1", "fuente-1"),
        nodo_fuente("f2", "fuente-2"),
        nodo_accion("a", "duplicar_tabla"),
    ]
    conexiones = [conexion("c1", "f1", "a"), conexion("c2", "f2", "a")]
    with pytest.raises(ValueError, match="ya tiene una conexión"):
        validar_flujo(nodos, conexiones)


def test_validar_salida_con_dos_entradas():
    nodos = [
        nodo_fuente("f1", "fuente-1"),
        nodo_fuente("f2", "fuente-2"),
        nodo_salida("s", "Salida"),
    ]
    conexiones = [
        conexion("c1", "f1", "s", puerto=0),
        conexion("c2", "f2", "s", puerto=1),
    ]
    with pytest.raises(ValueError, match="solo puede recibir una tabla"):
        validar_flujo(nodos, conexiones)


def test_validar_ids_duplicados():
    nodos = [nodo_accion("a", "duplicar_tabla"), nodo_accion("a", "duplicar_tabla")]
    with pytest.raises(ValueError, match="mismo identificador"):
        validar_flujo(nodos, [])
