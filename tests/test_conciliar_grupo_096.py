"""Conciliar por grupo (0.9.6): hueco del entorno Carmen gestoría.

Carmen repetía filtrar+filtrar+conciliar por cliente (24 pasos para 5
clientes) porque conciliar sin grupo cruzaría importes repetidos entre
clientes. Con columna de grupo, un solo nodo concilia cada cliente por
separado.
"""

import pytest

from etlmaster.nodos import accion_por_id, ejecutar_accion
from fabricas import hacer_tabla

PARAMETROS = {
    "conciliar": True,
    "columna_importe_principal": "total",
    "columna_importe_secundaria": "importe",
    "columna_grupo_principal": "cliente",
    "columna_grupo_secundaria": "cliente",
    "etiqueta_principal": "facturas",
    "etiqueta_secundaria": "banco",
    "etiqueta_ambas": "conciliada",
}


def _carmen():
    """5 clientes; el importe 500,00 se repite entre clientes."""
    facturas = []
    banco = []
    for cliente in ("Ana", "Luis", "Marta", "Pablo", "Lucía"):
        facturas.append({"cliente": cliente, "factura": f"F-{cliente}-1", "total": "500.00"})
        facturas.append({"cliente": cliente, "factura": f"F-{cliente}-2", "total": "120.00"})
        banco.append({"cliente": cliente, "concepto": f"cobro {cliente}", "importe": "-500.00"})
    # Solo en banco de Ana y solo en facturas de Luis.
    banco.append({"cliente": "Ana", "concepto": "comisión", "importe": "-3.50"})
    return (
        hacer_tabla([("cliente", "texto"), ("factura", "texto"), ("total", "numero")], facturas),
        hacer_tabla([("cliente", "texto"), ("concepto", "texto"), ("importe", "numero")], banco),
    )


def test_carmen_un_solo_nodo_por_cliente_sin_cruzar():
    facturas, banco = _carmen()
    resultado = ejecutar_accion("unir_tablas", PARAMETROS, [facturas, banco])
    estados = [f["está en"] for f in resultado.tabla.filas]
    assert estados.count("conciliada") == 5
    assert estados.count("facturas") == 5
    assert estados.count("banco") == 1
    # Cada factura de 500 se empareja con el cobro de su propio cliente.
    for fila in resultado.tabla.filas:
        if fila["está en"] == "conciliada":
            assert fila["concepto"] == f"cobro {fila['cliente']}"
    aviso = resultado.avisos[0]
    assert "5 grupos" in aviso
    assert "«Ana»: 1 conciliadas, 1 solo en la principal, 1 solo en la secundaria" in aviso


def test_sin_grupo_se_comporta_como_antes():
    facturas, banco = _carmen()
    parametros = {k: v for k, v in PARAMETROS.items() if "grupo" not in k}
    resultado = ejecutar_accion("unir_tablas", parametros, [facturas, banco])
    estados = [f["está en"] for f in resultado.tabla.filas]
    assert estados.count("conciliada") == 5
    assert "grupos" not in resultado.avisos[0]


def test_grupo_solo_en_un_lado_y_grupo_vacio_no_empareja():
    facturas = hacer_tabla(
        [("cliente", "texto"), ("total", "numero")],
        [
            {"cliente": "Ana", "total": "10.00"},
            {"cliente": None, "total": "20.00"},
            {"cliente": "  ", "total": "30.00"},
        ],
    )
    banco = hacer_tabla(
        [("cliente", "texto"), ("importe", "numero")],
        [
            {"cliente": "Luis", "importe": "-10.00"},
            {"cliente": None, "importe": "-20.00"},
            {"cliente": "", "importe": "-30.00"},
        ],
    )
    resultado = ejecutar_accion("unir_tablas", PARAMETROS, [facturas, banco])
    estados = [f["está en"] for f in resultado.tabla.filas]
    assert estados == ["facturas"] * 3 + ["banco"] * 3
    # La fila solo-banco enseña su cliente en la columna de grupo.
    assert resultado.tabla.filas[3]["cliente"] == "Luis"
    assert "sin grupo" in resultado.avisos[0]


def test_grupo_con_nombres_distintos_y_muchos_grupos():
    facturas, banco = [], []
    for i in range(35):
        facturas.append({"titular": f"cliente {i}", "total": "10.00"})
        banco.append({"ordenante": f"cliente {i}", "importe": "-10.00"})
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            **PARAMETROS,
            "columna_grupo_principal": "titular",
            "columna_grupo_secundaria": "ordenante",
        },
        [
            hacer_tabla([("titular", "texto"), ("total", "numero")], facturas),
            hacer_tabla([("ordenante", "texto"), ("importe", "numero")], banco),
        ],
    )
    assert [f["está en"] for f in resultado.tabla.filas] == ["conciliada"] * 35
    assert "35 grupos" in resultado.avisos[0]
    assert "y 27 grupos más" in resultado.avisos[0]


def test_grupo_en_una_sola_tabla_es_error_llano():
    facturas, banco = _carmen()
    parametros = dict(PARAMETROS)
    del parametros["columna_grupo_secundaria"]
    with pytest.raises(ValueError, match="columna de grupo en las dos"):
        ejecutar_accion("unir_tablas", parametros, [facturas, banco])


def test_error_de_tipo_sigue_a_la_salida_de_error_con_grupo():
    facturas = hacer_tabla(
        [("cliente", "texto"), ("total", "numero")],
        [
            {"cliente": "Ana", "total": "NO ES NUMERO"},
            {"cliente": "Ana", "total": "10.00"},
        ],
    )
    banco = hacer_tabla(
        [("cliente", "texto"), ("importe", "numero")],
        [{"cliente": "Ana", "importe": "-10.00"}],
    )
    resultado = ejecutar_accion("unir_tablas", PARAMETROS, [facturas, banco])
    assert len(resultado.filas_error) == 1
    assert [f["está en"] for f in resultado.tabla.filas] == ["conciliada"]


def test_catalogo_ofrece_grupo_opcional():
    parametros = {p["clave"]: p for p in accion_por_id("unir_tablas")["parametros"]}
    for clave in ("columna_grupo_principal", "columna_grupo_secundaria"):
        assert parametros[clave]["opcional"] is True
    assert "cada cliente se concilia por separado" in parametros["columna_grupo_principal"]["ayuda"]


def test_aviso_no_cuenta_doble_las_rescatadas_qa_095(tmp_path):
    """Regresión QA media 0.9.5: el aviso decía 116 y faltaban 9.

    Caso endurecido de QA: 368 leads, 100 presupuestos «hasta 200
    mil», 9 fechas «31/02/2026» (2 solapadas). Tras rescatar
    presupuesto→Texto salen 359 y el aviso debe decir 9, solo fecha.
    """
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    lineas = ["correo,presupuesto,fecha"]
    for i in range(368):
        presupuesto = "hasta 200 mil" if i < 100 else str(150000 + i)
        fecha = "31/02/2026" if i < 2 or 200 <= i < 207 else "2026-01-15"
        lineas.append(f"lead{i}@ejemplo.es,{presupuesto},{fecha}")
    proyecto = servicio.crear_proyecto("Inmobiliaria QA", "")
    servicio.subir_fuente(proyecto["id"], "leads.csv", ("\n".join(lineas) + "\n").encode())
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = [
        fuente,
        {
            "id": "n-tipo",
            "tipo": "accion",
            "accion": "cambiar_tipo",
            "fuente_id": None,
            "nombre": "Cambiar el tipo",
            "parametros": {"columna": "presupuesto", "tipo_nuevo": "texto"},
            "x": 380,
            "y": 40,
        },
        {
            "id": "salida-1",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Leads",
            "parametros": {},
            "x": 720,
            "y": 40,
        },
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente["id"],
            "destino_id": "n-tipo",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": "n-tipo",
            "destino_id": "salida-1",
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    servicio.guardar_flujo(proyecto["id"], nodos, conexiones)
    salida = servicio.listar_salidas(proyecto["id"])[0]
    # Al conectar (muestra): ya solo faltan las 9 de fecha.
    informe = servicio.informe_no_encajan_salida(proyecto["id"], salida["id"])["informe"]
    assert informe["filas"] == 9, informe
    assert [(c["columna"], c["filas"]) for c in informe["columnas"]] == [("fecha", 9)]
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    assert salida["num_filas"] == 359
    informe = servicio.informe_no_encajan_salida(proyecto["id"], salida["id"])["informe"]
    assert informe["origen"] == "ejecucion"
    assert informe["filas"] == 9, informe
    assert [(c["columna"], c["filas"]) for c in informe["columnas"]] == [("fecha", 9)]
