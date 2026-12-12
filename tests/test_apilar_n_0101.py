"""Apilar N tablas de una vez (0.10.1), hueco de los entornos.

Correduría apilaba tres compañías en cadena e inmobiliaria los
portales de dos en dos porque el lienzo solo dejaba conectar dos
entradas, aunque el motor admitía más. Ahora el catálogo dice el
máximo (12), el editor pone un nombre de origen por tabla conectada
y quitar una entrada renumera sin perder el resto.
"""

import pytest

from etlmaster.flujo import ejecutar_flujo, validar_flujo
from etlmaster.nodos import accion_por_id, ejecutar_accion
from fabricas import conexion, hacer_tabla, nodo_accion, nodo_fuente, nodo_salida


def tabla_compania(nombre, filas):
    """Pólizas de una compañía, con columnas que varían por compañía."""
    return hacer_tabla(
        [("poliza", "texto"), ("prima", "numero"), (nombre, "texto")],
        filas,
    )


def tres_companias():
    """Tres compañías con columnas distintas, como correduría."""
    return [
        tabla_compania(
            "ramo",
            [
                {"poliza": "P1", "prima": "100", "ramo": "hogar"},
                {"poliza": "P2", "prima": "200", "ramo": "auto"},
            ],
        ),
        tabla_compania("agente", [{"poliza": "P3", "prima": "300", "agente": "Luis"}]),
        tabla_compania(
            "sucursal",
            [
                {"poliza": "P4", "prima": "400", "sucursal": "Sevilla"},
                {"poliza": "P5", "prima": "500", "sucursal": "Cádiz"},
            ],
        ),
    ]


def test_catalogo_dice_maximo_doce_y_minimo_dos():
    accion = accion_por_id("apilar")
    assert accion["num_entradas"] == 2
    assert accion["max_entradas"] == 12


def test_tres_tablas_columnas_distintas_y_origen_editable():
    resultado = ejecutar_accion(
        "apilar",
        {
            "columna_origen": True,
            "origenes": ["Compañía A", "Compañía B", "Compañía C"],
            "nombre_columna_origen": "compania",
        },
        tres_companias(),
    )
    assert resultado.tabla.nombres() == [
        "poliza",
        "prima",
        "ramo",
        "agente",
        "sucursal",
        "compania",
    ]
    # Orden estable por tabla, vacíos donde la tabla no tenía la columna.
    assert [f["poliza"] for f in resultado.tabla.filas] == ["P1", "P2", "P3", "P4", "P5"]
    assert [f["compania"] for f in resultado.tabla.filas] == [
        "Compañía A",
        "Compañía A",
        "Compañía B",
        "Compañía C",
        "Compañía C",
    ]
    assert resultado.tabla.filas[0]["agente"] is None
    assert resultado.tabla.filas[2]["ramo"] is None
    assert resultado.filas_error == ()


def test_doce_tablas_de_una_vez():
    tablas = [
        hacer_tabla([("mes", "texto"), ("importe", "numero")], [{"mes": str(i), "importe": str(i)}])
        for i in range(1, 13)
    ]
    resultado = ejecutar_accion("apilar", {}, tablas)
    assert len(resultado.tabla.filas) == 12


def test_compatibilidad_dos_tablas_sin_origen():
    """Los flujos guardados de dos tablas dan lo mismo que antes."""
    primera, segunda, _ = tres_companias()
    resultado = ejecutar_accion("apilar", {}, [primera, segunda])
    assert [f["poliza"] for f in resultado.tabla.filas] == ["P1", "P2", "P3"]
    assert "origen" not in resultado.tabla.nombres()


def test_anadir_o_quitar_tabla_no_rompe_los_origenes():
    """Origenes cortos se completan y largos se recortan, sin error."""
    tablas = tres_companias()
    anadida = ejecutar_accion(
        "apilar",
        {"columna_origen": True, "origenes": ["A", "B"]},
        tablas,
    )
    assert [f["origen"] for f in anadida.tabla.filas][-1] == "tabla 3"
    quitada = ejecutar_accion(
        "apilar",
        {"columna_origen": True, "origenes": ["A", "B", "C"]},
        tablas[:2],
    )
    assert [f["origen"] for f in quitada.tabla.filas] == ["A", "A", "B"]


def test_origen_vacio_sigue_siendo_error_en_llano():
    with pytest.raises(ValueError, match="nombre de origen"):
        ejecutar_accion(
            "apilar",
            {"columna_origen": True, "origenes": ["A", "  ", "C"]},
            tres_companias(),
        )


def test_tipos_en_conflicto_avisan_en_llano_y_no_pierden():
    """Precio número en un portal y texto en otro: aviso y rescate."""
    portal_a = hacer_tabla(
        [("correo", "email"), ("presupuesto", "numero")],
        [{"correo": "ana@ejemplo.es", "presupuesto": "200000"}],
    )
    portal_b = hacer_tabla(
        [("correo", "email"), ("presupuesto", "texto")],
        [{"correo": "luis@ejemplo.es", "presupuesto": "hasta 200 mil"}],
    )
    resultado = ejecutar_accion("apilar", {}, [portal_a, portal_b])
    assert any(
        "«presupuesto» viene como" in aviso and "Cambiar el tipo" in aviso
        for aviso in resultado.avisos
    )
    # La fila que no encaja no se pierde: va a la salida de error.
    assert len(resultado.tabla.filas) == 1
    assert len(resultado.filas_error) == 1


def test_tipos_sin_salida_comun_quedan_texto_con_aviso():
    fecha = hacer_tabla([("cuando", "fecha")], [{"cuando": "2026-01-09"}])
    numero = hacer_tabla([("cuando", "numero")], [{"cuando": "42"}])
    resultado = ejecutar_accion("apilar", {}, [fecha, numero])
    assert resultado.tabla.columnas[0].tipo == "texto"
    assert len(resultado.tabla.filas) == 2
    assert any("queda como texto" in aviso for aviso in resultado.avisos)


def flujo_portales():
    """Tres portales → Apilar con origen → Cambiar tipo → Salida."""
    nodos = [
        nodo_fuente("n-a", "fuente-a", "portal-a.csv"),
        nodo_fuente("n-b", "fuente-b", "portal-b.csv"),
        nodo_fuente("n-c", "fuente-c", "portal-c.csv"),
        nodo_accion(
            "n-apilar",
            "apilar",
            {"columna_origen": True, "origenes": ["portal A", "portal B", "portal C"]},
        ),
        nodo_accion(
            "n-tipo",
            "cambiar_tipo",
            {"columna": "presupuesto", "tipo_nuevo": "texto"},
        ),
        nodo_salida("n-salida", "Leads"),
    ]
    conexiones = [
        conexion("c1", "n-a", "n-apilar", puerto=0),
        conexion("c2", "n-b", "n-apilar", puerto=1),
        conexion("c3", "n-c", "n-apilar", puerto=2),
        conexion("c4", "n-apilar", "n-tipo"),
        conexion("c5", "n-tipo", "n-salida"),
    ]
    tablas = {
        "fuente-a": hacer_tabla(
            [("correo", "email"), ("presupuesto", "numero")],
            [{"correo": "ana@ejemplo.es", "presupuesto": "200000"}],
        ),
        "fuente-b": hacer_tabla(
            [("correo", "email"), ("presupuesto", "numero"), ("zona", "texto")],
            [
                {"correo": "luis@ejemplo.es", "presupuesto": "hasta 200 mil", "zona": "norte"},
                {"correo": "eva@ejemplo.es", "presupuesto": "150000", "zona": "sur"},
            ],
        ),
        "fuente-c": hacer_tabla(
            [("correo", "email"), ("presupuesto", "numero")],
            [{"correo": "leo@ejemplo.es", "presupuesto": "180000"}],
        ),
    }
    return nodos, conexiones, tablas


def test_rescate_tras_apilar_tres_portales():
    """Cambiar el tipo tras apilar rescata las apartadas de la junta."""
    nodos, conexiones, tablas = flujo_portales()
    resultados = ejecutar_flujo(nodos, conexiones, tablas)
    apilado = resultados["n-apilar"]
    assert len(apilado.tabla.filas) == 3
    assert len(apilado.filas_error) == 1
    salida = resultados["n-salida"]
    assert len(salida.tabla.filas) == 4
    assert [f["origen"] for f in salida.tabla.filas].count("portal B") == 2
    presupuestos = [f["presupuesto"] for f in salida.tabla.filas]
    assert "hasta 200 mil" in presupuestos


def test_quitar_una_entrada_conserva_el_resto():
    """Sin el portal del medio, los otros dos siguen apilando."""
    nodos, conexiones, tablas = flujo_portales()
    conexiones = [c for c in conexiones if c.id != "c2"]
    for conexion_ in conexiones:
        if conexion_.id == "c3":
            conexion_.puerto = 1
    for nodo in nodos:
        if nodo.id == "n-apilar":
            nodo.parametros = {
                "columna_origen": True,
                "origenes": ["portal A", "portal C"],
            }
    resultados = ejecutar_flujo(nodos, conexiones, tablas)
    salida = resultados["n-salida"]
    assert [f["correo"] for f in salida.tabla.filas] == [
        "ana@ejemplo.es",
        "leo@ejemplo.es",
    ]
    assert [f["origen"] for f in salida.tabla.filas] == ["portal A", "portal C"]


def test_mas_de_doce_entradas_se_para_en_llano():
    nodos = [nodo_accion("n-apilar", "apilar", {})]
    conexiones = []
    for i in range(12):
        nodos.append(nodo_fuente(f"n-{i}", f"fuente-{i}", f"t{i}.csv"))
        conexiones.append(conexion(f"c{i}", f"n-{i}", "n-apilar", puerto=i))
    validar_flujo(nodos, conexiones)  # 12 sí
    # La conexión 13 ni siquiera se puede crear: puerto máximo 11.
    with pytest.raises(ValueError, match="puerto"):
        conexion("c12", "n-0", "n-apilar", puerto=12)
