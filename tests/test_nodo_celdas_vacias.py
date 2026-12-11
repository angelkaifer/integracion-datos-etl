"""Tests del nodo «Quitar filas con celdas vacías» (Limpieza)."""

import pytest

from etlmaster.nodos import accion_por_id, ejecutar_accion
from fabricas import hacer_tabla


def tabla_con_vacios():
    """Clientes nombre|telefono|correo con una fila completa y vacíos varios.

    Returns:
        Tabla con Lucía completa, Marcos sin teléfono (``None``), Ana con
        el teléfono solo con espacios y Pedro sin correo.
    """
    return hacer_tabla(
        [("nombre", "texto"), ("telefono", "texto"), ("correo", "texto")],
        [
            {"nombre": "Lucía", "telefono": "654123456", "correo": "lucia@example.com"},
            {"nombre": "Marcos", "telefono": None, "correo": "marcos@example.com"},
            {"nombre": "Ana", "telefono": "   ", "correo": "ana@example.com"},
            {"nombre": "Pedro", "telefono": "654111222", "correo": None},
        ],
    )


def test_en_el_catalogo_en_limpieza_junto_a_filas_vacias():
    """La acción existe, es de Limpieza y declara el parámetro de columnas."""
    accion = accion_por_id("quitar_filas_con_celdas_vacias")
    assert accion["grupo"] == "Limpieza"
    assert accion["nombre"] == "Quitar filas con celdas vacías"
    assert accion["parametros"][0]["clave"] == "columnas"
    assert accion["parametros"][0]["tipo"] == "columnas"


def test_fila_con_celda_vacia_eliminada():
    """Una celda sin valor basta para quitar la fila, contada y avisada."""
    resultado = ejecutar_accion(
        "quitar_filas_con_celdas_vacias", {"columnas": ["telefono"]}, [tabla_con_vacios()]
    )
    nombres = [fila["nombre"] for fila in resultado.tabla.filas]
    assert "Marcos" not in nombres  # teléfono None
    assert resultado.descartadas == 2  # Marcos y Ana (solo espacios)
    assert resultado.filas_error == ()
    assert any("celdas vacías" in aviso for aviso in resultado.avisos)
    assert len(resultado.tabla.filas) + len(resultado.filas_error) + resultado.descartadas == 4


def test_fila_completa_conservada():
    """La fila sin ninguna celda vacía se queda tal cual."""
    resultado = ejecutar_accion(
        "quitar_filas_con_celdas_vacias", {"columnas": ["telefono"]}, [tabla_con_vacios()]
    )
    lucia = next(fila for fila in resultado.tabla.filas if fila["nombre"] == "Lucía")
    assert lucia == {"nombre": "Lucía", "telefono": "654123456", "correo": "lucia@example.com"}


def test_celda_solo_con_espacios_cuenta_como_vacia():
    """«   » es una celda vacía: la fila de Ana desaparece."""
    resultado = ejecutar_accion(
        "quitar_filas_con_celdas_vacias", {"columnas": ["telefono"]}, [tabla_con_vacios()]
    )
    assert "Ana" not in [fila["nombre"] for fila in resultado.tabla.filas]


def test_vacio_en_columna_no_elegida_no_elimina():
    """Pedro no tiene correo, pero solo se comprueba el teléfono: se queda."""
    resultado = ejecutar_accion(
        "quitar_filas_con_celdas_vacias", {"columnas": ["telefono"]}, [tabla_con_vacios()]
    )
    assert "Pedro" in [fila["nombre"] for fila in resultado.tabla.filas]


def test_por_defecto_comprueba_todas_las_columnas():
    """Sin columnas elegidas (ausente o lista vacía) se comprueban todas."""
    for parametros in ({}, {"columnas": []}):
        resultado = ejecutar_accion(
            "quitar_filas_con_celdas_vacias", parametros, [tabla_con_vacios()]
        )
        # Solo Lucía está completa: Marcos, Ana y Pedro tienen algún vacío.
        assert [fila["nombre"] for fila in resultado.tabla.filas] == ["Lucía"]
        assert resultado.descartadas == 3


def test_columna_inexistente_avisa_en_llano():
    """Pedir una columna que no existe es un error claro, no un descarte."""
    with pytest.raises(ValueError, match="no existe"):
        ejecutar_accion(
            "quitar_filas_con_celdas_vacias", {"columnas": ["direccion"]}, [tabla_con_vacios()]
        )


def test_quitar_filas_vacias_sigue_igual():
    """«Quitar filas vacías» conserva la fila con una sola celda vacía."""
    resultado = ejecutar_accion("quitar_filas_vacias", {}, [tabla_con_vacios()])
    # Ninguna fila está entera vacía: no se quita ninguna.
    assert resultado.descartadas == 0
    assert len(resultado.tabla.filas) == 4
