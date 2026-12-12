"""Caja «Repetir por cada…» (0.10.28): opción A, caja en el lienzo.

Carmen concilia facturas y banco por cliente con los pasos una sola
vez dentro de la caja; la inmobiliaria limpia los leads igual por cada
portal. Salida juntada en orden estable, apartadas con procedencia,
estado parcial si un valor no puede completarse y sin anidamiento.
"""

import json

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Conexion, Nodo
from etlmaster.flujo import ejecutar_flujo, validar_flujo
from etlmaster.nodos import catalogo_menu
from etlmaster.persistencia import crear_repositorio
from fabricas import hacer_tabla


def _fuente(id_, fuente_id, nombre):
    return Nodo(id_, "p", "fuente", None, fuente_id, nombre, {}, 0, 0)


def _caja(columna="cliente", entradas=None):
    return Nodo(
        "caja",
        "p",
        "repetir",
        "repetir_por_cada",
        None,
        f"Repetir por cada {columna}",
        {
            "columna": columna,
            "entradas": entradas or [{"modo": "repartida"}],
            "recogida": False,
        },
        300,
        40,
    )


def _paso(id_, accion, nombre, parametros):
    return Nodo(id_, "p", "accion", accion, None, nombre, parametros, 340, 120, padre_id="caja")


def _salida():
    return Nodo("salida", "p", "salida", None, None, "Resultado", {}, 900, 40)


def _conexion(id_, origen, destino, salida="correcta", puerto=0):
    return Conexion(id_, "p", origen, destino, salida, puerto)


def _carmen():
    """Facturas y banco de 3 clientes; 500,00 se repite entre clientes."""
    facturas, banco = [], []
    for cliente in ("Ana", "Bruno", "Carmen"):
        facturas.append({"cliente": cliente, "factura": f"F-{cliente}-1", "total": "500.00"})
        facturas.append({"cliente": cliente, "factura": f"F-{cliente}-2", "total": "120.00"})
        banco.append({"cliente": cliente, "concepto": f"cobro {cliente}", "importe": "-500.00"})
    banco.append({"cliente": "Ana", "concepto": "comisión", "importe": "-3.50"})
    return (
        hacer_tabla([("cliente", "texto"), ("factura", "texto"), ("total", "numero")], facturas),
        hacer_tabla([("cliente", "texto"), ("concepto", "texto"), ("importe", "numero")], banco),
    )


def _flujo_carmen():
    nodos = [
        _fuente("f-facturas", "facturas", "Facturas"),
        _fuente("f-banco", "banco", "Banco"),
        _caja("cliente", [{"modo": "repartida"}, {"modo": "repartida"}]),
        _paso(
            "conciliar",
            "unir_tablas",
            "Conciliar",
            {
                "conciliar": True,
                "columna_importe_principal": "total",
                "columna_importe_secundaria": "importe",
                "columna_grupo_principal": "cliente",
                "columna_grupo_secundaria": "cliente",
                "etiqueta_principal": "facturas",
                "etiqueta_secundaria": "banco",
                "etiqueta_ambas": "conciliada",
            },
        ),
        _salida(),
    ]
    conexiones = [
        _conexion("c1", "f-facturas", "caja", puerto=0),
        _conexion("c2", "f-banco", "caja", puerto=1),
        _conexion("c3", "caja", "conciliar", salida="entrada_0", puerto=0),
        _conexion("c4", "caja", "conciliar", salida="entrada_1", puerto=1),
        _conexion("c5", "conciliar", "caja", salida="salida_caja"),
        _conexion("c6", "caja", "salida"),
    ]
    return nodos, conexiones


def test_carmen_caja_concilia_por_cliente_sin_cruzar_importes():
    facturas, banco = _carmen()
    nodos, conexiones = _flujo_carmen()
    resultados = ejecutar_flujo(nodos, conexiones, {"facturas": facturas, "banco": banco})
    caja = resultados["caja"]
    assert caja.estado == "completado"
    filas = caja.tabla.filas
    # Orden estable: Ana (conciliada, solo factura, comisión), Bruno, Carmen.
    assert [(f["cliente"], f["está en"]) for f in filas] == [
        ("Ana", "conciliada"),
        ("Ana", "facturas"),
        ("Ana", "banco"),
        ("Bruno", "conciliada"),
        ("Bruno", "facturas"),
        ("Carmen", "conciliada"),
        ("Carmen", "facturas"),
    ]
    for fila in filas:
        if fila["está en"] == "conciliada":
            # El 500 de cada cliente se empareja solo con su propio cobro.
            assert fila["concepto"] == f"cobro {fila['cliente']}"
            assert fila["factura"] == f"F-{fila['cliente']}-1"
    assert resultados["salida"].estado == "completado"
    assert any("3 valores, 7 filas juntadas" in aviso for aviso in caja.avisos)


def test_inmobiliaria_limpia_leads_por_portal_una_sola_vez():
    leads = hacer_tabla(
        [
            ("portal", "texto"),
            ("correo", "texto"),
            ("presupuesto", "texto"),
            ("fecha", "texto"),
        ],
        [
            {
                "portal": "Idealista",
                "correo": "a@x.es",
                "presupuesto": "hasta 200 mil",
                "fecha": "2026-01-15",
            },
            {
                "portal": "Fotocasa",
                "correo": "b@x.es",
                "presupuesto": "150000",
                "fecha": "31/02/2026",
            },
            {
                "portal": "Idealista",
                "correo": "c@x.es",
                "presupuesto": "hasta 350 mil",
                "fecha": "2026-02-01",
            },
            {
                "portal": "Fotocasa",
                "correo": "d@x.es",
                "presupuesto": "hasta 180 mil",
                "fecha": "2026-03-01",
            },
        ],
    )
    nodos = [
        _fuente("f-leads", "leads", "Leads"),
        _caja("portal"),
        _paso(
            "quitar-hasta",
            "buscar_reemplazar",
            "Quitar «hasta»",
            {"columna": "presupuesto", "buscar": "hasta ", "reemplazo": ""},
        ),
        _paso(
            "mil",
            "buscar_reemplazar",
            "«mil» a ceros",
            {"columna": "presupuesto", "buscar": " mil", "reemplazo": "000"},
        ),
        _paso(
            "numero",
            "cambiar_tipo",
            "Presupuesto a número",
            {"columna": "presupuesto", "tipo_nuevo": "numero"},
        ),
        _paso(
            "fecha",
            "cambiar_tipo",
            "Fecha a fecha",
            {"columna": "fecha", "tipo_nuevo": "fecha"},
        ),
        _salida(),
    ]
    conexiones = [
        _conexion("c1", "f-leads", "caja"),
        _conexion("c2", "caja", "quitar-hasta", salida="entrada_0"),
        _conexion("c3", "quitar-hasta", "mil"),
        _conexion("c4", "mil", "numero"),
        _conexion("c5", "numero", "fecha"),
        _conexion("c6", "fecha", "caja", salida="salida_caja"),
        _conexion("c7", "caja", "salida"),
    ]
    resultados = ejecutar_flujo(nodos, conexiones, {"leads": leads})
    caja = resultados["caja"]
    assert caja.estado == "completado"
    assert [(f["portal"], f["correo"], f["presupuesto"]) for f in caja.tabla.filas] == [
        ("Idealista", "a@x.es", 200000),
        ("Idealista", "c@x.es", 350000),
        ("Fotocasa", "d@x.es", 180000),
    ]
    # La fecha imposible de Fotocasa queda apartada con procedencia.
    assert len(caja.filas_error) == 1
    assert "Fotocasa · paso «Fecha a fecha»" in caja.filas_error[0].motivo
    assert caja.filas_error[0].fila["correo"] == "b@x.es"
    assert any("apartadas dentro de la caja: Fotocasa (1)" in a for a in caja.avisos)


def test_grupo_que_falla_estado_parcial_y_los_demas_juntan():
    tabla = hacer_tabla(
        [("cliente", "texto"), ("importe", "numero")],
        [
            {"cliente": "Ana", "importe": "10"},
            {"cliente": "Bruno", "importe": "NO ES NUMERO"},
            {"cliente": "Carmen", "importe": "30"},
        ],
    )
    nodos = [
        _fuente("f", "datos", "Datos"),
        _caja("cliente"),
        _paso(
            "resumir",
            "agrupar_resumir",
            "Total por cliente",
            {
                "agrupar": ["cliente"],
                "medidas": [{"campo": "importe", "medida": "sumar", "nombre": "total"}],
            },
        ),
        _salida(),
    ]
    conexiones = [
        _conexion("c1", "f", "caja"),
        _conexion("c2", "caja", "resumir", salida="entrada_0"),
        _conexion("c3", "resumir", "caja", salida="salida_caja"),
        _conexion("c4", "caja", "salida"),
    ]
    resultados = ejecutar_flujo(nodos, conexiones, {"datos": tabla})
    caja = resultados["caja"]
    # Bruno apartado en la fuente no llega a la caja: Ana y Carmen juntan.
    assert caja.estado == "completado"
    assert [(f["cliente"], f["total"]) for f in caja.tabla.filas] == [
        ("Ana", 10),
        ("Carmen", 30),
    ]
    assert caja.errores_previos == 1


def test_parcial_cuando_un_valor_no_puede_completarse():
    # «Agrupar y resumir» sumando un texto que no es número bloquea
    # ese valor (0.9.3): Bruno no puede completarse, Ana y Carmen sí.
    tabla = hacer_tabla(
        [("cliente", "texto"), ("importe", "texto")],
        [
            {"cliente": "Ana", "importe": "10"},
            {"cliente": "Bruno", "importe": "NO ES NUMERO"},
            {"cliente": "Carmen", "importe": "30"},
        ],
    )
    nodos = [
        _fuente("f", "datos", "Datos"),
        _caja("cliente"),
        _paso(
            "total",
            "agrupar_resumir",
            "Total",
            {
                "agrupar": ["cliente"],
                "medidas": [{"campo": "importe", "medida": "sumar", "nombre": "total"}],
            },
        ),
        _salida(),
    ]
    conexiones = [
        _conexion("c1", "f", "caja"),
        _conexion("c2", "caja", "total", salida="entrada_0"),
        _conexion("c3", "total", "caja", salida="salida_caja"),
        _conexion("c4", "caja", "salida"),
    ]
    resultados = ejecutar_flujo(nodos, conexiones, {"datos": tabla})
    caja = resultados["caja"]
    assert caja.estado == "parcial"
    assert "Completado para 2 de 3 valores de «cliente»" in caja.motivo
    assert "Bruno" in caja.motivo
    assert [(f["cliente"], f["total"]) for f in caja.tabla.filas] == [
        ("Ana", 10),
        ("Carmen", 30),
    ]
    # Aguas abajo hereda el parcial, nunca disfrazado de completo.
    assert resultados["salida"].estado == "parcial"


def test_sin_valor_grupo_visible_y_columna_repuesta():
    tabla = hacer_tabla(
        [("cliente", "texto"), ("importe", "numero")],
        [
            {"cliente": "Ana", "importe": "10"},
            {"cliente": None, "importe": "7"},
            {"cliente": "Ana", "importe": "2"},
        ],
    )
    nodos = [
        _fuente("f", "datos", "Datos"),
        _caja("cliente"),
        _paso(
            "resumir",
            "agrupar_resumir",
            "Total",
            {
                "agrupar": [],
                "medidas": [{"campo": "importe", "medida": "sumar", "nombre": "total"}],
            },
        ),
        _salida(),
    ]
    conexiones = [
        _conexion("c1", "f", "caja"),
        _conexion("c2", "caja", "resumir", salida="entrada_0"),
        _conexion("c3", "resumir", "caja", salida="salida_caja"),
        _conexion("c4", "caja", "salida"),
    ]
    caja = ejecutar_flujo(nodos, conexiones, {"datos": tabla})["caja"]
    assert caja.estado == "completado"
    # La rama quitó «cliente»: se repone como identidad, sin valor = vacío.
    assert [(f["cliente"], f["total"]) for f in caja.tabla.filas] == [
        ("Ana", 12),
        (None, 7),
    ]


def test_compartida_entera_igual_para_todos():
    pedidos = hacer_tabla(
        [("cliente", "texto"), ("producto", "texto")],
        [
            {"cliente": "Ana", "producto": "pan"},
            {"cliente": "Bruno", "producto": "leche"},
        ],
    )
    precios = hacer_tabla(
        [("producto", "texto"), ("precio", "numero")],
        [{"producto": "pan", "precio": "1.20"}, {"producto": "leche", "precio": "0.95"}],
    )
    nodos = [
        _fuente("f-pedidos", "pedidos", "Pedidos"),
        _fuente("f-precios", "precios", "Precios"),
        _caja("cliente", [{"modo": "repartida"}, {"modo": "compartida"}]),
        _paso(
            "buscar",
            "buscar_en_otra",
            "Precio",
            {
                "clave_principal": "producto",
                "clave_secundaria": "producto",
                "columnas_a_traer": ["precio"],
            },
        ),
        _salida(),
    ]
    conexiones = [
        _conexion("c1", "f-pedidos", "caja", puerto=0),
        _conexion("c2", "f-precios", "caja", puerto=1),
        _conexion("c3", "caja", "buscar", salida="entrada_0", puerto=0),
        _conexion("c4", "caja", "buscar", salida="entrada_1", puerto=1),
        _conexion("c5", "buscar", "caja", salida="salida_caja"),
        _conexion("c6", "caja", "salida"),
    ]
    caja = ejecutar_flujo(nodos, conexiones, {"pedidos": pedidos, "precios": precios})["caja"]
    assert caja.estado == "completado"
    assert [(f["cliente"], f["precio"]) for f in caja.tabla.filas] == [
        ("Ana", "1.20"),
        ("Bruno", "0.95"),
    ]


def test_validacion_anidamiento_y_pared():
    caja = _caja()
    dentro = _paso("a", "filtrar", "Filtrar", {})
    anidada = Nodo(
        "caja2", "p", "repetir", "repetir_por_cada", None, "Otra", {}, 0, 0, padre_id="caja"
    )
    with pytest.raises(ValueError, match="no se puede repetir dentro"):
        validar_flujo([caja, dentro, anidada], [])
    fuente = _fuente("f", "datos", "Datos")
    with pytest.raises(ValueError, match="cruza la pared"):
        validar_flujo([fuente, caja, dentro], [_conexion("c1", "f", "a")])
    with pytest.raises(ValueError, match="solo puede haber pasos"):
        validar_flujo(
            [caja, Nodo("s", "p", "salida", None, None, "S", {}, 0, 0, padre_id="caja")],
            [],
        )


def test_caja_sin_configurar_error_llano():
    tabla = hacer_tabla([("cliente", "texto")], [{"cliente": "Ana"}])
    nodos = [_fuente("f", "datos", "Datos"), _caja(""), _salida()]
    conexiones = [_conexion("c1", "f", "caja"), _conexion("c2", "caja", "salida")]
    caja = ejecutar_flujo(nodos, conexiones, {"datos": tabla})["caja"]
    assert caja.estado == "error"
    assert "elige la columna por la que repetir" in caja.motivo


def test_catalogo_menu_repetir_en_operaciones():
    grupos = {g["grupo"]: [a["id"] for a in g["acciones"]] for g in catalogo_menu()}
    assert "repetir_por_cada" in grupos["Operaciones"]
    assert sum(len(v) for v in grupos.values()) == 50


def _servicio_con_carmen(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    proyecto = servicio.crear_proyecto("Carmen caja")
    pid = proyecto["id"]
    facturas = (
        "cliente,factura,total\n"
        + "\n".join(f"{c},F-{c}-1,500.00\n{c},F-{c}-2,120.00" for c in ("Ana", "Bruno", "Carmen"))
        + "\n"
    )
    banco = (
        "cliente,concepto,importe\n"
        + "\n".join(f"{c},cobro {c},-500.00" for c in ("Ana", "Bruno", "Carmen"))
        + "\nAna,comisión,-3.50\n"
    )
    servicio.subir_fuente(pid, "facturas.csv", facturas.encode())
    servicio.subir_fuente(pid, "banco.csv", banco.encode())
    flujo = servicio.obtener_flujo(pid)
    for indice, nodo_fuente in enumerate(n for n in flujo["nodos"] if n["tipo"] == "fuente"):
        nodo_fuente["x"] = 24
        nodo_fuente["y"] = 40 + indice * 210
    ids_fuente = [n["id"] for n in flujo["nodos"] if n["tipo"] == "fuente"]
    fuentes = {"facturas": ids_fuente[0], "banco": ids_fuente[1]}
    nodos = list(flujo["nodos"]) + [
        {
            "id": "caja",
            "tipo": "repetir",
            "accion": "repetir_por_cada",
            "fuente_id": None,
            "nombre": "Repetir por cada cliente",
            "parametros": {
                "columna": "cliente",
                "entradas": [{"modo": "repartida"}, {"modo": "repartida"}],
                "recogida": False,
                "ancho": 620,
                "alto": 360,
            },
            "x": 440,
            "y": 40,
            "padre_id": None,
        },
        {
            "id": "conciliar",
            "tipo": "accion",
            "accion": "unir_tablas",
            "fuente_id": None,
            "nombre": "Conciliar",
            "parametros": {
                "conciliar": True,
                "columna_importe_principal": "total",
                "columna_importe_secundaria": "importe",
                "columna_grupo_principal": "cliente",
                "columna_grupo_secundaria": "cliente",
                "etiqueta_principal": "facturas",
                "etiqueta_secundaria": "banco",
                "etiqueta_ambas": "conciliada",
            },
            "x": 500,
            "y": 170,
            "padre_id": "caja",
        },
        {
            "id": "salida",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Conciliación por cliente",
            "parametros": {},
            "x": 1140,
            "y": 40,
            "padre_id": None,
        },
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuentes["facturas"],
            "destino_id": "caja",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": fuentes["banco"],
            "destino_id": "caja",
            "salida": "correcta",
            "puerto": 1,
        },
        {
            "id": "c3",
            "origen_id": "caja",
            "destino_id": "conciliar",
            "salida": "entrada_0",
            "puerto": 0,
        },
        {
            "id": "c4",
            "origen_id": "caja",
            "destino_id": "conciliar",
            "salida": "entrada_1",
            "puerto": 1,
        },
        {
            "id": "c5",
            "origen_id": "conciliar",
            "destino_id": "caja",
            "salida": "salida_caja",
            "puerto": 0,
        },
        {
            "id": "c6",
            "origen_id": "caja",
            "destino_id": "salida",
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    servicio.guardar_flujo(pid, nodos, conexiones)
    return servicio, pid


def test_servicio_guardar_ejecutar_y_vigencia_caja(tmp_path):
    servicio, pid = _servicio_con_carmen(tmp_path)
    flujo = servicio.obtener_flujo(pid)
    hijo = next(n for n in flujo["nodos"] if n["id"] == "conciliar")
    assert hijo["padre_id"] == "caja"
    resultado = servicio.ejecutar_transformacion(pid)
    assert resultado["ejecucion"]["estado"] == "completada"
    panel = servicio.vista_previa(pid, "caja", limite=50)
    assert panel["estado_datos"]["codigo"] == "actual"
    assert panel["total"] == 7
    # Editar un paso de dentro marca la caja con cambios sin ejecutar.
    flujo = servicio.obtener_flujo(pid)
    for nodo in flujo["nodos"]:
        if nodo["id"] == "conciliar":
            nodo["parametros"]["etiqueta_ambas"] = "casada"
    servicio.guardar_flujo(pid, flujo["nodos"], flujo["conexiones"])
    vigencia = servicio.estado_ejecucion(pid)["nodos"]
    assert vigencia["caja"]["codigo"] == "cambios_sin_ejecutar"
    assert vigencia["conciliar"]["codigo"] == "cambios_sin_ejecutar"


def test_exportar_importar_con_caja_version2_y_sin_caja_version1(tmp_path):
    servicio, pid = _servicio_con_carmen(tmp_path)
    contenido, _nombre, _tipo = servicio.exportar_proyecto(pid, con_datos=True)
    datos = json.loads(contenido)
    assert datos["version"] == 2
    hijo = next(n for n in datos["nodos"] if n["nombre"] == "Conciliar")
    assert hijo["padre_clave"] is not None
    importado = servicio.importar_proyecto(contenido)
    flujo = servicio.obtener_flujo(importado["id"])
    caja = next(n for n in flujo["nodos"] if n["tipo"] == "repetir")
    hijo2 = next(n for n in flujo["nodos"] if n["nombre"] == "Conciliar")
    assert hijo2["padre_id"] == caja["id"]
    # Sin caja, el formato sigue siendo la versión 1.
    otro = servicio.crear_proyecto("Sin caja")
    contenido1, _n, _t = servicio.exportar_proyecto(otro["id"], con_datos=False)
    assert json.loads(contenido1)["version"] == 1


def test_duplicar_proyecto_con_caja_remapea_padre(tmp_path):
    servicio, pid = _servicio_con_carmen(tmp_path)
    copia = servicio.duplicar_proyecto(pid)
    flujo = servicio.obtener_flujo(copia["id"])
    caja = next(n for n in flujo["nodos"] if n["tipo"] == "repetir")
    hijo = next(n for n in flujo["nodos"] if n["nombre"] == "Conciliar")
    assert hijo["padre_id"] == caja["id"]
    assert caja["id"] != "caja"
