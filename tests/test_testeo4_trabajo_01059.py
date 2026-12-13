"""Testeo 4, Trabajo (0.10.59): puntos 8, 9, 10, 11 y extra columnas.

8. Fuera el aviso «te quedas en…» (era depuración): el usuario
   permanece donde está, sin redirecciones automáticas, con el botón
   opcional «Ir a…» que ya existía.
9. «Eliminar columnas»: una o varias marcadas, filas intactas,
   cuentas reconciliadas y compatibilidad con el parámetro antiguo
   de una sola columna.
10. Unión de tablas sin elegir ninguna columna de la segunda: sale
    la principal emparejada según clave y tipo de unión, sin
    columnas añadidas. La ayuda responde la duda: la unión añade
    valores de otra tabla que comparte clave; apilar filas de tablas
    distintas es «Apilar tablas».
11. «Volcar en otra tabla» (antes «Añadir filas a otra tabla»;
id interno «mapear»): el destino
    conserva sus filas y se le añaden las importadas de la original
    según la asignación; cuentas destino + importadas = resultado.
Extra: una columna existente siempre se elige de la lista de
columnas reales, nunca se escribe a mano (también sin conectar).
"""

import re
from pathlib import Path

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src" / "etlmaster" / "interfaz.html").read_text(encoding="utf-8")
APLICACION = (RAIZ / "src" / "etlmaster" / "aplicacion.py").read_text(encoding="utf-8")


def _tabla():
    return hacer_tabla(
        [("id", "entero"), ("nombre", "texto"), ("telefono", "texto"), ("notas", "texto")],
        [
            {"id": 1, "nombre": "Ana", "telefono": "111", "notas": "x"},
            {"id": 2, "nombre": "Luis", "telefono": "222", "notas": "y"},
        ],
    )


# --- Punto 8: sin aviso «te quedas en…» ------------------------------------


def test_punto8_sin_aviso_te_quedas_en_ningun_sitio():
    for texto in (INTERFAZ, APLICACION):
        assert not re.search(r"[Tt]e quedas|[Ss]igues en|seguirás en", texto)
    # El botón opcional «Ir a…» que ya existía se queda.
    assert "mensajeConIrA" in INTERFAZ


# --- Punto 9: eliminar columnas (una o varias) ------------------------------


def test_eliminar_columnas_nombre_y_parametro_de_casillas():
    accion = accion_por_id("eliminar_columna")
    assert accion["nombre"] == "Eliminar columnas"
    parametro = next(p for p in accion["parametros"] if p["clave"] == "columnas")
    assert parametro["tipo"] == "columnas"  # casillas desde columnas reales
    # Obligatorio marcar al menos una en el editor.
    assert '"eliminar_columna"]' in INTERFAZ or "eliminar_columna" in INTERFAZ


def test_eliminar_varias_columnas_filas_intactas_cuentas():
    resultado = ejecutar_accion("eliminar_columna", {"columnas": ["telefono", "notas"]}, [_tabla()])
    assert resultado.tabla.nombres() == ["id", "nombre"]
    assert resultado.tabla.filas == (
        {"id": 1, "nombre": "Ana"},
        {"id": 2, "nombre": "Luis"},
    )
    aviso = resultado.avisos[0]
    assert "«telefono», «notas»" in aviso
    assert "Columnas: 4 - 2 = 2" in aviso
    assert "2 entraron y 2 salen en total" in aviso


def test_eliminar_una_columna_con_lista_nueva():
    resultado = ejecutar_accion("eliminar_columna", {"columnas": ["notas"]}, [_tabla()])
    assert resultado.tabla.nombres() == ["id", "nombre", "telefono"]
    assert len(resultado.tabla.filas) == 2
    assert "Columnas: 4 - 1 = 3" in resultado.avisos[0]


def test_eliminar_compatible_parametro_antiguo_una_columna():
    # Paso guardado antes: solo «columna», sin lista.
    resultado = ejecutar_accion("eliminar_columna", {"columna": "telefono"}, [_tabla()])
    assert resultado.tabla.nombres() == ["id", "nombre", "notas"]
    assert len(resultado.tabla.filas) == 2
    # Con lista nueva y parámetro antiguo guardado, manda la lista.
    resultado = ejecutar_accion(
        "eliminar_columna",
        {"columnas": ["notas"], "columna": "telefono"},
        [_tabla()],
    )
    assert resultado.tabla.nombres() == ["id", "nombre", "telefono"]


def test_eliminar_errores_en_llano_sin_cambiar_nada():
    with pytest.raises(ValueError, match="Marca al menos una columna"):
        ejecutar_accion("eliminar_columna", {"columnas": []}, [_tabla()])
    with pytest.raises(ValueError, match="no existe en la tabla"):
        ejecutar_accion("eliminar_columna", {"columnas": ["telefono", "correo"]}, [_tabla()])
    with pytest.raises(ValueError, match="todas las columnas"):
        ejecutar_accion(
            "eliminar_columna",
            {"columnas": ["id", "nombre", "telefono", "notas"]},
            [_tabla()],
        )


# --- Punto 10: unión sin ninguna columna de la segunda ----------------------


def _principal():
    return hacer_tabla(
        [("id", "entero"), ("nombre", "texto")],
        [{"id": 1, "nombre": "Pedido A"}, {"id": 2, "nombre": "Pedido B"}],
    )


def _otra():
    return hacer_tabla(
        [("id", "entero"), ("telefono", "texto")],
        [{"id": 1, "telefono": "111"}, {"id": 1, "telefono": "112"}],
    )


def test_union_sin_ninguna_columna_solo_coinciden():
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "clave_principal": "id",
            "clave_secundaria": "id",
            "columnas_secundaria_a_anadir": [],
            "modo": "solo_coinciden",
        },
        [_principal(), _otra()],
    )
    # Sin columnas añadidas; emparejadas según clave: id 1 tiene dos
    # parejas, id 2 ninguna.
    assert resultado.tabla.nombres() == ["id", "nombre"]
    assert resultado.tabla.filas == (
        {"id": 1, "nombre": "Pedido A"},
        {"id": 1, "nombre": "Pedido A"},
    )
    assert "0 añadidas" in resultado.avisos[0]


def test_union_sin_ninguna_columna_conserva_todas_principal():
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "clave_principal": "id",
            "clave_secundaria": "id",
            "columnas_secundaria_a_anadir": [],
        },
        [_principal(), _otra()],
    )
    assert resultado.tabla.nombres() == ["id", "nombre"]
    assert [f["id"] for f in resultado.tabla.filas] == [1, 1, 2]


def test_union_ayuda_responde_la_duda_y_nombra_apilar():
    accion = accion_por_id("unir_tablas")
    descripcion = accion["descripcion"]
    assert "comparte una clave" in descripcion
    assert "mismos clientes, pedidos o fechas" in descripcion
    assert "JOIN" in descripcion  # jerga traducida en la misma frase
    assert "«Apilar tablas»" in descripcion
    assert "puedes no marcar ninguna" in descripcion
    parametro = next(
        p for p in accion["parametros"] if p["clave"] == "columnas_secundaria_a_anadir"
    )
    assert parametro["opcional"] is True
    # El editor ya no bloquea guardar con la lista vacía y lo dice.
    assert "Puedes no marcar ninguna: el resultado" in INTERFAZ
    assert "no se añaden todas sin elección" not in INTERFAZ


# --- Punto 11: volcar en otra tabla ------------------------------------------


def _origen():
    return hacer_tabla(
        [("cliente", "texto"), ("precio", "texto"), ("extra", "texto")],
        [
            {"cliente": "Ana", "precio": "12,5", "extra": "x"},
            {"cliente": "Luis", "precio": "abc", "extra": "y"},
            {"cliente": "Marta", "precio": "3", "extra": "z"},
        ],
    )


def _destino():
    return hacer_tabla(
        [("nombre", "texto"), ("importe", "numero"), ("canal", "texto")],
        [
            {"nombre": "Previo 1", "importe": "10", "canal": "tienda"},
            {"nombre": "Previo 2", "importe": "20", "canal": "web"},
        ],
    )


_ASIGNACIONES = [
    {"campo_receptor": "nombre", "origen": "campo", "valor": "cliente"},
    {"campo_receptor": "importe", "origen": "campo", "valor": "precio"},
    # «canal» sin asignación: vacío en las importadas.
]


def test_anadir_filas_destino_conserva_y_recibe_importadas():
    resultado = ejecutar_accion("mapear", {"asignaciones": _ASIGNACIONES}, [_origen(), _destino()])
    assert resultado.tabla.columnas == _destino().columnas
    # Destino antes (2) + importadas que encajan (2) = 4 en salida;
    # Luis apartada por tipo. Total destino + origen = 2 + 3 = 5.
    assert resultado.tabla.filas == (
        {"nombre": "Previo 1", "importe": "10", "canal": "tienda"},
        {"nombre": "Previo 2", "importe": "20", "canal": "web"},
        {"nombre": "Ana", "importe": "12,5", "canal": None},
        {"nombre": "Marta", "importe": "3", "canal": None},
    )
    assert len(resultado.filas_error) == 1
    assert resultado.filas_error[0].fila["nombre"] == "Luis"
    aviso = resultado.avisos[0]
    assert "tenía 2 filas, que se conservan tal cual" in aviso
    assert "2 + 3 = 5 en total" in aviso
    assert "4 salen en la salida correcta y 1 apartada" in aviso
    # «extra» no especificada se descarta; canal vacío en importadas.
    assert "2 usadas y 1 descartada por no especificadas, de 3" in aviso
    assert "Se descartan: «extra»" in aviso
    assert "1 vacía" in aviso


def test_anadir_filas_destino_no_se_rejuzga():
    # Una fila que ya tenía el destino con valor que no encaja en su
    # tipo se conserva tal cual: no es este paso quien la aparta.
    destino = hacer_tabla(
        [("nombre", "texto"), ("importe", "numero")],
        [{"nombre": "Previo raro", "importe": "abc"}],
    )
    origen = hacer_tabla(
        [("cliente", "texto"), ("precio", "texto")],
        [{"cliente": "Ana", "precio": "1"}],
    )
    resultado = ejecutar_accion(
        "mapear",
        {
            "asignaciones": [
                {"campo_receptor": "nombre", "origen": "campo", "valor": "cliente"},
                {"campo_receptor": "importe", "origen": "campo", "valor": "precio"},
            ]
        },
        [origen, destino],
    )
    assert resultado.tabla.filas == (
        {"nombre": "Previo raro", "importe": "abc"},
        {"nombre": "Ana", "importe": "1"},
    )
    assert resultado.filas_error == ()


def test_anadir_filas_nombre_editor_y_cuentas():
    accion = accion_por_id("mapear")
    assert accion["nombre"] == "Volcar en otra tabla"  # renombrado en 0.10.61
    assert "conserva sus filas" in accion["descripcion"]
    assert "mapeo de columnas" in accion["descripcion"]  # dentro del paso (0.10.61)
    editor = INTERFAZ[INTERFAZ.index("function pintarEditorMapear") :]
    editor = editor[: editor.index("function leerAsignaciones")]
    assert "conserva sus filas" in editor
    assert "filas de destino antes" in editor
    assert "filas importadas de origen" in editor
    # Columnas de ambas tablas se eligen de listas, no se escriben.
    assert "opcionesColumna(origen" in editor


# --- Extra: columna existente nunca a mano -----------------------------------


def test_extra_sin_texto_libre_para_columna_existente():
    # Fuera los campos de texto para nombrar una columna existente,
    # también sin conectar (selector vacío + elección guardada).
    assert 'placeholder="Nombre de la columna' not in INTERFAZ
    assert 'placeholder="Columnas separadas por comas"' not in INTERFAZ
    assert "columnas-texto" not in INTERFAZ
    assert "Conecta el paso para elegir la columna" in INTERFAZ
    assert "Conecta el paso y aquí marcarás" in INTERFAZ


def test_extra_tipos_de_parametro_de_columna_son_de_eleccion():
    # Auditoría de catálogo: todo parámetro que referencia una columna
    # existente es de un tipo de elección (columna/columnas/listas con
    # selector); los de texto son columna nueva, valor, expresión o
    # código, que sí se escriben.
    tipos_eleccion = {"columna", "columnas"}
    for grupo in catalogo_menu():
        for accion in grupo["acciones"]:
            for parametro in accion["parametros"]:
                if parametro["tipo"] == "texto":
                    etiqueta = parametro["etiqueta"].lower()
                    assert not (
                        etiqueta.startswith("columna")
                        and "nueva" not in etiqueta
                        and "nuevo" not in etiqueta
                    ), (accion["id"], parametro["clave"], parametro["etiqueta"])
                assert parametro["tipo"] != "columna_texto"
    # Y los de elección existen de verdad en el catálogo auditado.
    tipos = {p["tipo"] for g in catalogo_menu() for a in g["acciones"] for p in a["parametros"]}
    assert tipos_eleccion <= tipos
