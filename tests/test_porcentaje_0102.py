"""Medida porcentaje en Agrupar e informes (0.10.2), hueco de entornos.

Food cost de restaurante (coste como % de ventas por familia) y
ocupación (% del total) no tenían porcentaje directo. Dos medidas:
«porcentaje» (suma respecto a otra columna del grupo) y
«porcentaje_total» (suma del grupo respecto al total). El valor se
guarda en puntos porcentuales (28,5 = 28,5 %) en una columna de tipo
porcentaje; denominador cero o vacío deja la celda vacía con aviso en
llano, nunca un 0 % engañoso; los negativos se calculan tal cual.

Incluye la regresión de la observación baja de QA 0.10.1: tras apilar
tres portales y rescatar con «Cambiar el tipo», el aviso decía «1 fila
no ha pasado» con la rescatada ya en la salida.
"""

import pytest

from etlmaster import formatos
from etlmaster.informes import calcular_informe
from etlmaster.nodos import ejecutar_accion
from etlmaster.tipos import clasificar_valor, convertir, detectar_tipos, encaja
from fabricas import hacer_tabla


def restaurante():
    """Ventas y coste por familia, con una familia sin ventas."""
    return hacer_tabla(
        [("familia", "texto"), ("coste", "numero"), ("ventas", "numero")],
        [
            {"familia": "cocina", "coste": 200, "ventas": 700},
            {"familia": "cocina", "coste": 85, "ventas": 300},
            {"familia": "barra", "coste": 90, "ventas": 300},
            {"familia": "terraza", "coste": 10, "ventas": 0},
        ],
    )


def test_tipo_porcentaje_clasifica_encaja_y_convierte():
    assert clasificar_valor("28,5 %") == "porcentaje"
    assert clasificar_valor("-5 %") == "porcentaje"
    assert clasificar_valor("28,5") != "porcentaje"
    assert encaja("28,5 %", "porcentaje")
    assert not encaja("28,5 %", "numero")
    assert encaja(28.5, "porcentaje")
    assert convertir("28,5 %", "porcentaje") == 28.5
    assert convertir(28.5, "porcentaje") == 28.5
    with pytest.raises(ValueError):
        convertir("28,5 %", "numero")
    columnas = detectar_tipos(["ocupacion"], [{"ocupacion": "80 %"}, {"ocupacion": "65,5 %"}])
    assert columnas[0].tipo == "porcentaje"


def test_informe_food_cost_exacto_y_total_general():
    tabla, avisos, total = calcular_informe(
        restaurante(), ("familia",), "porcentaje", "coste", "ventas"
    )
    assert tabla.columnas[-1].nombre == "coste como % de ventas"
    assert tabla.columnas[-1].tipo == "porcentaje"
    por_familia = {f["familia"]: f["coste como % de ventas"] for f in tabla.filas}
    assert por_familia == {"cocina": 28.5, "barra": 30, "terraza": None}
    # Total general: 385/1300, nunca la suma de porcentajes de grupo.
    assert total == pytest.approx(385 / 1300 * 100)
    assert any("suma cero" in aviso and "queda vacío" in aviso for aviso in avisos)


def test_informe_porcentaje_del_total_suma_cien():
    tabla, avisos, total = calcular_informe(
        restaurante(), ("familia",), "porcentaje_total", "ventas"
    )
    valores = [f["ventas (% del total)"] for f in tabla.filas]
    assert sum(valores) == pytest.approx(100)
    assert total == 100
    assert not avisos


def test_porcentaje_total_con_total_cero_queda_vacio():
    tabla = hacer_tabla(
        [("familia", "texto"), ("ventas", "numero")],
        [{"familia": "cocina", "ventas": 0}, {"familia": "barra", "ventas": 0}],
    )
    resultado, avisos, total = calcular_informe(tabla, ("familia",), "porcentaje_total", "ventas")
    assert [f["ventas (% del total)"] for f in resultado.filas] == [None, None]
    assert total is None
    assert any("suma cero" in aviso for aviso in avisos)


def test_porcentaje_negativo_se_calcula_tal_cual():
    tabla = hacer_tabla(
        [("familia", "texto"), ("coste", "numero"), ("ventas", "numero")],
        [{"familia": "cocina", "coste": 50, "ventas": -200}],
    )
    resultado, _avisos, total = calcular_informe(
        tabla, ("familia",), "porcentaje", "coste", "ventas"
    )
    assert resultado.filas[0]["coste como % de ventas"] == -25
    assert total == -25


def test_valor_malo_en_numerador_o_denominador_bloquea_sin_cifra():
    for campo_malo in ("coste", "ventas"):
        filas = [{"familia": "cocina", "coste": 10, "ventas": 100}]
        filas[0][campo_malo] = "NO ES NUMERO"
        tabla = hacer_tabla(
            [("familia", "texto"), ("coste", "numero"), ("ventas", "numero")], filas
        )
        with pytest.raises(ValueError, match="no encaja"):
            calcular_informe(tabla, ("familia",), "porcentaje", "coste", "ventas")


def test_agrupar_porcentaje_y_porcentaje_total():
    resultado = ejecutar_accion(
        "agrupar_resumir",
        {
            "agrupar": ["familia"],
            "medidas": [
                {"campo": "coste", "medida": "porcentaje", "campo_base": "ventas"},
                {"campo": "ventas", "medida": "porcentaje_total"},
            ],
        },
        [restaurante()],
    )
    assert [c.tipo for c in resultado.tabla.columnas[1:]] == ["porcentaje", "porcentaje"]
    cocina = resultado.tabla.filas[0]
    assert cocina["coste como % de ventas"] == 28.5
    assert cocina["ventas (% del total)"] == pytest.approx(1000 / 1300 * 100)
    terraza = resultado.tabla.filas[2]
    assert terraza["coste como % de ventas"] is None
    assert any("suma cero" in aviso for aviso in resultado.avisos)


def test_agrupar_porcentaje_sin_base_es_error_en_llano():
    with pytest.raises(ValueError, match="respecto a la que se calcula"):
        ejecutar_accion(
            "agrupar_resumir",
            {"agrupar": ["familia"], "medidas": [{"campo": "coste", "medida": "porcentaje"}]},
            [restaurante()],
        )


def test_formatos_presentan_porcentaje_y_releen():
    tabla = hacer_tabla(
        [("familia", "texto"), ("food cost", "porcentaje")],
        [
            {"familia": "cocina", "food cost": 28.5},
            {"familia": "terraza", "food cost": None},
            {"familia": "barra", "food cost": -5},
        ],
    )
    assert "28,5 %" in formatos.escribir_csv(tabla).decode("utf-8-sig")
    assert "-5 %" in formatos.escribir_csv(tabla).decode("utf-8-sig")
    assert "28,5 %" in formatos.escribir_html(tabla).decode("utf-8")
    assert "28,5 %" in formatos.escribir_xml(tabla).decode("utf-8")
    assert '"food cost": 28.5' in formatos.escribir_json(tabla).decode("utf-8")
    # En papel el porcentaje sale exacto, sin redondear a dos decimales.
    assert formatos._numero_visible(76.9230769231, "porcentaje") == "76,9230769231 %"
    assert formatos._numero_visible(30, "porcentaje") == "30 %"
    # Excel/Calc: porcentaje de verdad, al releer vuelve «28,5 %».
    for extension, escritor in (("xlsx", formatos.escribir_xlsx), ("ods", formatos.escribir_ods)):
        _columnas, filas = formatos.leer_archivo(f"salida.{extension}", escritor(tabla))
        assert filas[0]["food cost"] == "28,5 %", extension
        assert filas[2]["food cost"] == "-5 %", extension
    _columnas, filas = formatos.leer_archivo("salida.avro", formatos.escribir_avro(tabla))
    assert filas[0]["food cost"] == 28.5


def _servicio_restaurante(tmp_path):
    """Servicio con restaurante ejecutado y salida lista para informes."""
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    proyecto = servicio.crear_proyecto("Restaurante", "")
    servicio.subir_fuente(
        proyecto["id"],
        "ventas.csv",
        b"familia,coste,ventas\ncocina,285,1000\nbarra,90,300\nterraza,10,0\n",
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = [
        fuente,
        {
            "id": "salida-1",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Ventas",
            "parametros": {},
            "x": 720,
            "y": 40,
        },
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente["id"],
            "destino_id": "salida-1",
            "salida": "correcta",
            "puerto": 0,
        }
    ]
    servicio.guardar_flujo(proyecto["id"], nodos, conexiones)
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    return servicio, proyecto["id"], salida["id"]


def test_informe_porcentaje_servicio_grafico_y_edicion(tmp_path):
    servicio, proyecto_id, salida_id = _servicio_restaurante(tmp_path)
    informe = servicio.crear_informe(
        proyecto_id,
        "Food cost por familia",
        salida_id,
        ["familia"],
        "porcentaje",
        "coste",
        campo_base="ventas",
    )
    assert informe["campo_base"] == "ventas"
    assert informe["grafico"]["tipo_columna"] == "porcentaje"
    filas = {f["familia"]: f["coste como % de ventas"] for f in informe["tabla"]["filas"]}
    assert filas == {"cocina": 28.5, "barra": 30, "terraza": None}
    assert any("suma cero" in aviso for aviso in informe["avisos"])
    # Editar a porcentaje del total limpia el denominador guardado.
    editado = servicio.editar_informe(
        proyecto_id,
        informe["id"],
        "Ventas (% del total)",
        salida_id,
        ["familia"],
        "porcentaje_total",
        "ventas",
    )
    assert editado["campo_base"] is None
    assert editado["total"] == 100
    with pytest.raises(ValueError, match="respecto a la que quieres el porcentaje"):
        servicio.crear_informe(
            proyecto_id, "Sin base", salida_id, ["familia"], "porcentaje", "coste"
        )


def test_aviso_tras_apilar_y_rescatar_no_contradice_qa_0101(tmp_path):
    """Regresión QA baja 0.10.1: apilar + rescate, ninguna falta.

    Tres portales, «hasta 200 mil» apartada en su fuente, Apilar la
    lleva a su salida de error y «Cambiar el tipo» a Texto la rescata:
    la salida lleva las 5 filas y no debe haber aviso de no pasadas,
    ni en muestra ni tras ejecutar. Sin el rescate, el aviso cuenta
    solo la que de verdad falta (1, no 2 contando fuente y junta).
    """
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    proyecto = servicio.crear_proyecto("Portales QA", "")
    servicio.subir_fuente(
        proyecto["id"],
        "portal-a.csv",
        b"correo,presupuesto\nana@ejemplo.es,200000\nleo@ejemplo.es,180000\n",
    )
    servicio.subir_fuente(
        proyecto["id"],
        "portal-b.csv",
        b"correo,presupuesto,zona\nluis@ejemplo.es,hasta 200 mil,norte\n"
        b"eva@ejemplo.es,150000,sur\n",
    )
    servicio.subir_fuente(
        proyecto["id"], "portal-c.csv", b"correo,presupuesto\nmia@ejemplo.es,170000\n"
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuentes = [n for n in flujo["nodos"] if n["tipo"] == "fuente"]
    assert len(fuentes) == 3

    def nodo(nodo_id, accion, parametros, x):
        return {
            "id": nodo_id,
            "tipo": "accion",
            "accion": accion,
            "fuente_id": None,
            "nombre": accion,
            "parametros": parametros,
            "x": x,
            "y": 40,
        }

    salida_nodo = {
        "id": "salida-1",
        "tipo": "salida",
        "accion": None,
        "fuente_id": None,
        "nombre": "Leads",
        "parametros": {},
        "x": 900,
        "y": 40,
    }
    conexiones_apilar = [
        {
            "id": f"c{i}",
            "origen_id": fuente["id"],
            "destino_id": "n-apilar",
            "salida": "correcta",
            "puerto": i,
        }
        for i, fuente in enumerate(fuentes)
    ]
    apilar = nodo(
        "n-apilar",
        "apilar",
        {"columna_origen": True, "origenes": ["portal A", "portal B", "portal C"]},
        380,
    )
    # Sin rescate: falta solo la de «hasta 200 mil», contada una vez.
    servicio.guardar_flujo(
        proyecto["id"],
        [*fuentes, apilar, salida_nodo],
        [
            *conexiones_apilar,
            {
                "id": "c-salida",
                "origen_id": "n-apilar",
                "destino_id": "salida-1",
                "salida": "correcta",
                "puerto": 0,
            },
        ],
    )
    salida = servicio.listar_salidas(proyecto["id"])[0]
    informe = servicio.informe_no_encajan_salida(proyecto["id"], salida["id"])["informe"]
    assert informe["filas"] == 1, informe
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    assert salida["num_filas"] == 4
    informe = servicio.informe_no_encajan_salida(proyecto["id"], salida["id"])["informe"]
    assert informe["filas"] == 1, informe

    # Con rescate: las 5 llegan y no hay aviso de no pasadas.
    cambiar = nodo("n-tipo", "cambiar_tipo", {"columna": "presupuesto", "tipo_nuevo": "texto"}, 640)
    servicio.guardar_flujo(
        proyecto["id"],
        [*fuentes, apilar, cambiar, salida_nodo],
        [
            *conexiones_apilar,
            {
                "id": "c-tipo",
                "origen_id": "n-apilar",
                "destino_id": "n-tipo",
                "salida": "correcta",
                "puerto": 0,
            },
            {
                "id": "c-salida",
                "origen_id": "n-tipo",
                "destino_id": "salida-1",
                "salida": "correcta",
                "puerto": 0,
            },
        ],
    )
    salida = servicio.listar_salidas(proyecto["id"])[0]
    assert servicio.informe_no_encajan_salida(proyecto["id"], salida["id"])["informe"] is None
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    assert salida["num_filas"] == 5
    assert servicio.informe_no_encajan_salida(proyecto["id"], salida["id"])["informe"] is None


def test_interfaz_ofrece_porcentaje_con_denominador():
    from pathlib import Path

    html = (Path(__file__).parent.parent / "src/etlmaster/interfaz.html").read_text(
        encoding="utf-8"
    )
    assert 'value="porcentaje">Porcentaje de otra columna' in html
    assert 'value="porcentaje_total">Porcentaje del total' in html
    assert "Respecto a qué columna" in html
    assert "campo_base" in html
    assert 'porcentaje: "porcentaje"' in html
