"""Nodos columna/unión/mapear (0.10.53): puntos 3, 5 y 8 del testeo 3.

La imagen citada (``unión_tablas_mismas_columnas``) no está en
``user/files``: el punto 5 se reproduce por la descripción (unión que
añadía todas las columnas, también las de mismo nombre) y se declara
en el documento de entrega.

3. «Eliminar una columna» descubrible en Operaciones › Dar forma y
   con el buscador, aviso en llano y cuentas reconciliadas; si la
   columna no existe, error en llano sin cambiar nada.
5. «Unir dos tablas» elige qué columnas de la otra tabla se añaden;
   coincidentes de mismo nombre con sufijo, clave de igualdad sin
   duplicar, cuentas reconciliadas y uniones guardadas antiguas
   compatibles (sin el parámetro nuevo se añaden todas como antes).
8. «Volcar en otra tabla» (antes «Mapear tabla») no cambia el
formato de ninguna tabla: vuelca las
   filas de origen en el formato de destino, descartando lo no
   especificado; el tipo de destino manda y lo que no encaja va
   apartado (aviso pequeño Deshacer/Omitir al conectar a Salida o
   ejecutar, sin rastro tras Omitir/expirar, como regla cerrada).
"""

from pathlib import Path

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src" / "etlmaster" / "interfaz.html").read_text(encoding="utf-8")


def _principal():
    return hacer_tabla(
        [("id", "entero"), ("nombre", "texto"), ("importe", "numero")],
        [
            {"id": 1, "nombre": "Pedido A", "importe": "10"},
            {"id": 2, "nombre": "Pedido B", "importe": "20"},
        ],
    )


def _otra():
    return hacer_tabla(
        [("id", "entero"), ("nombre", "texto"), ("telefono", "texto")],
        [{"id": 1, "nombre": "Cliente A", "telefono": "111"}],
    )


# --- Punto 3: eliminar una columna -------------------------------------------


def test_eliminar_una_columna_en_su_grupo_y_buscable():
    grupos = {g["grupo"]: g["acciones"] for g in catalogo_menu()}
    operaciones = grupos["Operaciones"]
    eliminar = next(a for a in operaciones if a["id"] == "eliminar_columna")
    assert eliminar["nombre"] == "Eliminar columnas"  # renombrado en 0.10.59 (punto 9 testeo 4)
    assert eliminar["subgrupo"] == "Dar forma"
    # Junto a «Seleccionar y renombrar columnas», donde se busca.
    nombres = [a["nombre"] for a in operaciones]
    assert nombres.index("Eliminar columnas") == (
        nombres.index("Seleccionar y renombrar columnas") + 1
    )
    for palabra in ("eliminar una columna", "borrar columna", "quitar una columna"):
        assert palabra in eliminar["sinonimos"]


def test_eliminar_columna_cuentas_reconciliadas_filas_intactas():
    tabla = _principal()
    resultado = ejecutar_accion("eliminar_columna", {"columna": "nombre"}, [tabla])
    assert resultado.tabla.nombres() == ["id", "importe"]
    assert resultado.tabla.filas == (
        {"id": 1, "importe": "10"},
        {"id": 2, "importe": "20"},
    )
    assert resultado.filas_error == ()
    aviso = resultado.avisos[0]
    assert "Se ha eliminado la columna «nombre»" in aviso
    assert "Columnas: 3 - 1 = 2" in aviso
    assert "2 entraron y 2 salen en total" in aviso
    assert "no quita ninguna fila" in aviso
    # La entrada no se toca.
    assert tabla.nombres() == ["id", "nombre", "importe"]


def test_eliminar_columna_inexistente_error_llano_sin_cambiar_nada():
    tabla = _principal()
    with pytest.raises(ValueError, match="no existe en la tabla"):
        ejecutar_accion("eliminar_columna", {"columna": "telefono"}, [tabla])
    assert tabla.nombres() == ["id", "nombre", "importe"]
    assert len(tabla.filas) == 2
    with pytest.raises(ValueError, match="Marca al menos una columna"):
        ejecutar_accion("eliminar_columna", {}, [tabla])


def test_eliminar_la_unica_columna_no_deja_tabla_sin_columnas():
    tabla = hacer_tabla([("nombre", "texto")], [{"nombre": "Ana"}])
    with pytest.raises(ValueError, match="todas las columnas"):
        ejecutar_accion("eliminar_columna", {"columna": "nombre"}, [tabla])


def test_eliminar_columna_con_error_de_tipo_reconcilia():
    tabla = hacer_tabla(
        [("nombre", "texto"), ("importe", "numero")],
        [{"nombre": "Ana", "importe": "10"}, {"nombre": "Luis", "importe": "abc"}],
    )
    resultado = ejecutar_accion("eliminar_columna", {"columna": "nombre"}, [tabla])
    assert len(resultado.tabla.filas) == 1
    assert len(resultado.filas_error) == 1
    assert (
        "2 entraron y 2 salen en total (1 en la salida correcta y 1 apartadas"
        in (resultado.avisos[0])
    )


# --- Punto 5: unión eligiendo columnas ----------------------------------------


def test_unir_solo_anade_las_columnas_elegidas():
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "clave_principal": "id",
            "clave_secundaria": "id",
            "columnas_secundaria_a_anadir": ["telefono"],
        },
        [_principal(), _otra()],
    )
    assert resultado.tabla.nombres() == ["id", "nombre", "importe", "telefono"]
    assert resultado.tabla.filas[0]["telefono"] == "111"
    assert resultado.tabla.filas[1]["telefono"] is None
    aviso = resultado.avisos[0]
    assert "3 de la principal + 1 añadida de la otra tabla = 4" in aviso
    assert "1 añadida, 1 no elegida y 1 comparada por igualdad" in aviso
    assert "No se añaden por no estar elegidas: «nombre»" in aviso
    assert "2 en la principal y 1 en la otra tabla; 1 pareja; salen 2 filas" in aviso


def test_unir_mismo_nombre_con_sufijo_y_clave_sin_duplicar():
    """Reproducción por descripción de «unión_tablas_mismas_columnas»."""
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "clave_principal": "id",
            "clave_secundaria": "id",
            # «id» marcada pero es la clave de igualdad: no se duplica.
            "columnas_secundaria_a_anadir": ["id", "nombre"],
        },
        [_principal(), _otra()],
    )
    assert resultado.tabla.nombres() == ["id", "nombre", "importe", "nombre (2)"]
    assert resultado.tabla.filas[0]["nombre"] == "Pedido A"
    assert resultado.tabla.filas[0]["nombre (2)"] == "Cliente A"
    aviso = resultado.avisos[0]
    assert "«nombre» sale como «nombre (2)»" in aviso
    assert "no se duplica porque ya está representada" in aviso


def test_unir_sin_elegir_ninguna_no_anade_nada():
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "clave_principal": "id",
            "clave_secundaria": "id",
            "columnas_secundaria_a_anadir": [],
        },
        [_principal(), _otra()],
    )
    assert resultado.tabla.nombres() == ["id", "nombre", "importe"]
    assert "0 añadidas, 2 no elegidas y 1 comparada por igualdad" in resultado.avisos[0]


def test_unir_columna_elegida_inexistente_error_llano():
    with pytest.raises(ValueError, match="no existe en la tabla"):
        ejecutar_accion(
            "unir_tablas",
            {
                "clave_principal": "id",
                "clave_secundaria": "id",
                "columnas_secundaria_a_anadir": ["correo"],
            },
            [_principal(), _otra()],
        )


def test_unir_guardada_antigua_compatible_anade_todas_como_antes():
    """Sin el parámetro nuevo (proyecto existente): mismo resultado que antes."""
    resultado = ejecutar_accion(
        "unir_tablas",
        {"clave_principal": "id", "clave_secundaria": "id", "modo": "izquierda"},
        [_principal(), _otra()],
    )
    assert resultado.tabla.nombres() == [
        "id",
        "nombre",
        "importe",
        "nombre (2)",
        "telefono",
    ]
    assert resultado.tabla.filas[0]["nombre (2)"] == "Cliente A"
    assert "se guardó antes de poder elegir columnas" in resultado.avisos[0]
    assert "se añaden todas como hasta ahora" in resultado.avisos[0]


def test_unir_editor_eleccion_legado_y_validacion():
    assert "columnas_secundaria_a_anadir" in INTERFAZ
    assert 'columnas_secundaria_a_anadir: ["conciliar", false]' in INTERFAZ
    # Legado: marcadas todas como se añadían, con aviso para desmarcar.
    assert "unionGuardadaAntigua" in INTERFAZ
    assert "vienen marcadas todas, como se añadían" in INTERFAZ
    # Mismo nombre: el sufijo se anuncia en la propia casilla.
    assert "ya existe en la principal: se " in INTERFAZ
    assert "añadirá como «" in INTERFAZ
    assert "clave de igualdad: no se " in INTERFAZ
    # Paso nuevo sin elección: Guardar bloqueado en llano.
    # 0.10.59 (punto 10 testeo 4): no marcar ninguna es válido.
    assert "Puedes no marcar ninguna" in INTERFAZ
    accion = accion_por_id("unir_tablas")
    parametro = next(
        p for p in accion["parametros"] if p["clave"] == "columnas_secundaria_a_anadir"
    )
    assert parametro["tipo"] == "columnas"
    assert "nombre (2)" in parametro["ayuda"]


# --- Punto 8: volcar en otra tabla --------------------------------------------


def _origen():
    return hacer_tabla(
        [("cliente", "texto"), ("precio", "texto"), ("extra", "texto")],
        [
            {"cliente": "Ana", "precio": "12,5", "extra": "x"},
            {"cliente": "Luis", "precio": "abc", "extra": "y"},
        ],
    )


def _destino():
    return hacer_tabla(
        [("nombre", "texto"), ("importe", "numero"), ("canal", "texto")],
        [],
    )


def test_mapear_vuelca_en_formato_destino_descartando_no_especificadas():
    resultado = ejecutar_accion(
        "mapear",
        {
            "asignaciones": [
                {"campo_receptor": "nombre", "origen": "campo", "valor": "cliente"},
                {"campo_receptor": "importe", "origen": "campo", "valor": "precio"},
                {"campo_receptor": "canal", "origen": "fijo", "valor": "web"},
            ]
        },
        [_origen(), _destino()],
    )
    # Formato y tipos de destino mandan; «extra» no especificada no sale.
    assert resultado.tabla.columnas == _destino().columnas
    assert resultado.tabla.filas == ({"nombre": "Ana", "importe": "12,5", "canal": "web"},)
    aviso = resultado.avisos[0]
    assert "se le importan 2 filas de origen" in aviso
    assert "0 + 2 = 2 en total" in aviso
    assert "1 salen en la salida correcta y 1 apartada por no encajar" in aviso
    assert "2 usadas y 1 descartada por no especificadas, de 3" in aviso
    assert "2 desde origen, 1 con valor fijo y 0 vacías, de 3" in aviso
    assert "Se descartan: «extra»" in aviso


def test_mapear_tipo_destino_manda_y_aparta_sin_pasar():
    resultado = ejecutar_accion(
        "mapear",
        {
            "asignaciones": [
                {"campo_receptor": "nombre", "origen": "campo", "valor": "cliente"},
                {"campo_receptor": "importe", "origen": "campo", "valor": "precio"},
            ]
        },
        [_origen(), _destino()],
    )
    # «abc» no encaja en «importe» (número de destino): apartada, no pasa.
    assert [f["nombre"] for f in resultado.tabla.filas] == ["Ana"]
    assert len(resultado.filas_error) == 1
    assert resultado.filas_error[0].columnas_malas == ("importe",)
    assert resultado.filas_error[0].fila["nombre"] == "Luis"
    # Cuentas: entran = correctas + apartadas; destino sin especificar vacío.
    assert resultado.tabla.filas[0]["canal"] is None
    assert "1 vacía" in resultado.avisos[0] or "1 vacías" in resultado.avisos[0]


def test_mapear_sin_especificar_descarta_todo_el_origen():
    resultado = ejecutar_accion("mapear", {"asignaciones": []}, [_origen(), _destino()])
    assert resultado.tabla.nombres() == ["nombre", "importe", "canal"]
    assert all(all(v is None for v in f.values()) for f in resultado.tabla.filas)
    assert "0 usadas y 3 descartadas por no especificadas, de 3" in resultado.avisos[0]


def test_mapear_errores_en_llano_sin_volcar_nada():
    with pytest.raises(ValueError, match="tabla de origen"):
        ejecutar_accion(
            "mapear",
            {"asignaciones": [{"campo_receptor": "nombre", "origen": "campo", "valor": "no"}]},
            [_origen(), _destino()],
        )
    with pytest.raises(ValueError, match="tabla de destino"):
        ejecutar_accion(
            "mapear",
            {"asignaciones": [{"campo_receptor": "no", "origen": "vacio", "valor": ""}]},
            [_origen(), _destino()],
        )


def test_mapear_editor_sin_autoasignacion_y_con_cuentas():
    accion = accion_por_id("mapear")
    # Renombrado y semántica nueva en 0.10.59 (punto 11 testeo 4).
    assert accion["nombre"] == "Volcar en otra tabla"  # renombrado en 0.10.61
    assert "conserva sus filas" in accion["descripcion"]
    editor = INTERFAZ[INTERFAZ.index("function pintarEditorMapear") :]
    editor = editor[: editor.index("function leerAsignaciones")]
    assert "conserva sus filas" in editor
    assert "Nada se asigna solo por llamarse igual" in editor
    assert "Deshacer u Omitir" in editor
    assert "no queda rastro" in editor
    assert "descartadas por no especificadas" in editor
    # Fuera la autoasignación por mismo nombre y el lenguaje viajera/receptora.
    assert "viajeras.some" not in editor
    assert "campo viajero" not in editor.lower()
    # Validación: especificar al menos una columna o un valor fijo.
    assert "lo que no especifiques se descarta" in INTERFAZ
