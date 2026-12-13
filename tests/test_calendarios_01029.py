"""Calendarios de dominio, híbrido por fases (0.10.29).

Mecanismo genérico editable: crear calendario como tabla visible con
procedencia (festivos/tramos de la persona, turnos, tarifario P1–P6
ilustrativo no normativo, escolar, ejercicio) y aplicar un calendario
creado o importado marcando laborable/periodo, con huecos de cobertura
y conflictos visibles. Sin contenido oficial precargado.
"""

import pytest

from etlmaster.calendarios import catalogo_calendarios
from etlmaster.dominio import Conexion, Nodo
from etlmaster.flujo import ejecutar_flujo
from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla

FESTIVOS = "01/01/2027 Año Nuevo; 06/01/2027 Reyes"


def _calendario_enero(**extra):
    parametros = {
        "nombre": "Festivos de mi localidad 2027",
        "ambito": "Mi localidad",
        "tipo_calendario": "laboral",
        "desde": "01/01/2027",
        "hasta": "31/01/2027",
        "festivos": FESTIVOS,
        "fuente": "boletín consultado en enero",
        "version": "1",
    }
    parametros.update(extra)
    return ejecutar_accion("crear_calendario", parametros, [])


def test_crear_laboral_procedencia_y_conteo_exacto():
    resultado = _calendario_enero()
    filas = resultado.tabla.filas
    assert len(filas) == 31
    # Enero 2027: 21 días de lunes a viernes menos 2 festivos = 19.
    assert sum(1 for fila in filas if fila["es laborable"] is True) == 19
    assert sum(1 for fila in filas if fila["es laborable"] is False) == 12
    ano_nuevo = filas[0]
    assert ano_nuevo["fecha"] == "2027-01-01"
    assert ano_nuevo["día de la semana"] == "viernes"
    assert ano_nuevo["nombre"] == "Año Nuevo"
    assert ano_nuevo["tipo"] == "festivo"
    assert ano_nuevo["es laborable"] is False
    assert ano_nuevo["ámbito"] == "Mi localidad"
    assert ano_nuevo["vigencia"] == "01/01/2027 a 31/01/2027"
    assert ano_nuevo["fuente"] == "boletín consultado en enero"
    assert ano_nuevo["versión"] == "1"
    assert "2 días con festivo o cierre declarado" in resultado.avisos[0]


def test_sin_fuente_ni_regla_no_se_supone_nada():
    resultado = ejecutar_accion(
        "crear_calendario",
        {
            "desde": "04/01/2027",
            "hasta": "05/01/2027",
            "dias_laborables": "sin_declarar",
        },
        [],
    )
    assert [fila["es laborable"] for fila in resultado.tabla.filas] == [None, None]
    assert [fila["tipo"] for fila in resultado.tabla.filas] == [
        "sin comprobar",
        "sin comprobar",
    ]
    assert all(fila["fuente"] == "sin fuente declarada" for fila in resultado.tabla.filas)
    avisos = " ".join(resultado.avisos)
    assert "Sin fuente declarada" in avisos
    assert "no se ha supuesto lunes a viernes" in avisos


def test_tramo_solape_y_fuera_de_vigencia_avisados():
    resultado = _calendario_enero(
        festivos="01/01/2027 Año Nuevo; 01/01/2027..02/01/2027 Cierre; 15/08/2027 Asunción"
    )
    filas = resultado.tabla.filas
    assert filas[0]["nombre"] == "Año Nuevo + Cierre"
    assert "Solape en este día" in filas[0]["notas"]
    assert filas[1]["tipo"] == "cierre"
    avisos = " ".join(resultado.avisos)
    assert "1 día con solape" in avisos
    assert "1 festivo o tramo fuera de la vigencia" in avisos


def test_turnos_patron_minutos_planificados_y_festivo():
    resultado = ejecutar_accion(
        "crear_calendario",
        {
            "tipo_calendario": "turnos",
            "desde": "01/03/2027",
            "hasta": "09/03/2027",
            "festivos": "02/03/2027 Parada",
            "minutos_turno": 480,
            "minutos_descanso": 30,
        },
        [],
    )
    filas = resultado.tabla.filas
    assert [fila["turno"] for fila in filas] == [
        "mañana",
        "mañana",
        "tarde",
        "tarde",
        "noche",
        "noche",
        "descanso",
        "descanso",
        "mañana",
    ]
    # OEE: 480 − 30 = 450 planificados; festivo y descanso, 0.
    assert [fila["minutos planificados"] for fila in filas] == [
        450,
        0,
        450,
        450,
        450,
        450,
        0,
        0,
        450,
    ]
    assert filas[1]["tipo"] == "festivo"
    assert filas[1]["turno"] == "mañana"


def test_tarifario_p1_p6_ilustrativo_por_hora():
    resultado = ejecutar_accion(
        "crear_calendario",
        {
            "tipo_calendario": "tarifario",
            "desde": "01/01/2027",
            "hasta": "04/01/2027",
            "festivos": "01/01/2027 Año Nuevo",
        },
        [],
    )
    filas = resultado.tabla.filas
    assert len(filas) == 4 * 24
    por_clave = {(fila["fecha"], fila["hora"]): fila for fila in filas}
    # Enero, temporada alta ilustrativa: punta P1, valle P3, festivo P6.
    assert por_clave[("2027-01-04", 10)]["periodo"] == "P1"
    assert por_clave[("2027-01-04", 3)]["periodo"] == "P3"
    assert por_clave[("2027-01-01", 10)]["periodo"] == "P6"
    assert por_clave[("2027-01-02", 10)]["periodo"] == "P6"
    assert all("no normativo" in fila["notas"] for fila in filas)
    assert any("ilustrativa, no normativa" in aviso for aviso in resultado.avisos)


def test_escolar_y_ejercicio():
    escolar = ejecutar_accion(
        "crear_calendario",
        {"tipo_calendario": "escolar", "desde": "01/09/2027", "hasta": "01/07/2028"},
        [],
    )
    periodos = {fila["fecha"]: fila["periodo"] for fila in escolar.tabla.filas}
    assert periodos["2027-09-01"] == "primer trimestre"
    assert periodos["2028-07-01"] == "verano"

    ejercicio = ejecutar_accion(
        "crear_calendario",
        {
            "tipo_calendario": "ejercicio",
            "desde": "01/07/2026",
            "hasta": "01/07/2027",
            "inicio_ejercicio": "01/07",
        },
        [],
    )
    periodos = {fila["fecha"]: fila["periodo"] for fila in ejercicio.tabla.filas}
    assert periodos["2026-07-01"] == "ejercicio 2026-2027 · trimestre 1"
    assert periodos["2026-10-01"] == "ejercicio 2026-2027 · trimestre 2"
    assert periodos["2027-06-30"] == "ejercicio 2026-2027 · trimestre 4"
    assert periodos["2027-07-01"] == "ejercicio 2027-2028 · trimestre 1"


def _vencimientos():
    return hacer_tabla(
        [("documento", "texto"), ("vence", "texto"), ("hasta", "texto")],
        [
            {"documento": "seguro", "vence": "01/01/2027", "hasta": "10/01/2027"},
            {"documento": "alquiler", "vence": "04/01/2027", "hasta": "04/01/2027"},
            {"documento": "impuesto", "vence": "15/01/2028", "hasta": "20/01/2028"},
            {"documento": "roto", "vence": "31/02/2027", "hasta": ""},
        ],
    )


def test_aplicar_marca_desplaza_cuenta_y_hueco_sin_comprobar():
    calendario = _calendario_enero().tabla
    resultado = ejecutar_accion(
        "aplicar_calendario",
        {"columna": "vence", "desplazar": "siguiente", "columna_hasta": "hasta"},
        [_vencimientos(), calendario],
    )
    filas = {fila["documento"]: fila for fila in resultado.tabla.filas}
    assert filas["seguro"]["es laborable"] == "no"
    assert filas["seguro"]["nombre del día"] == "Año Nuevo"
    assert filas["seguro"]["fecha ajustada"] == "2027-01-04"
    # Del 1 al 10 de enero: laborables 4, 5, 7 y 8 = 4.
    assert filas["seguro"]["días laborables"] == 4
    assert filas["seguro"]["días sin comprobar"] == 0
    assert filas["alquiler"]["es laborable"] == "sí"
    assert filas["alquiler"]["fecha ajustada"] == "2027-01-04"
    # Fuera de vigencia: sin comprobar, nunca laborable por defecto.
    assert filas["impuesto"]["es laborable"] == "sin comprobar"
    assert filas["impuesto"]["fecha ajustada"] is None
    assert filas["impuesto"]["días laborables"] == 0
    assert filas["impuesto"]["días sin comprobar"] == 6
    assert len(resultado.filas_error) == 1
    avisos = " ".join(resultado.avisos)
    assert "cobertura del 01/01/2027 al 31/01/2027" in avisos
    assert "fuente: boletín consultado en enero" in avisos
    assert "1 fechas quedan sin comprobar" in avisos


def test_aplicar_excluir_conserva_sin_comprobar():
    calendario = _calendario_enero().tabla
    resultado = ejecutar_accion(
        "aplicar_calendario",
        {"columna": "vence", "modo": "excluir"},
        [_vencimientos(), calendario],
    )
    assert [fila["documento"] for fila in resultado.tabla.filas] == [
        "alquiler",
        "impuesto",
    ]
    assert resultado.descartadas == 1
    assert any("1 fila excluida" in aviso for aviso in resultado.avisos)


def test_calendario_importado_ambitos_y_conflicto_visible():
    importado = hacer_tabla(
        [
            ("día", "texto"),
            ("nombre", "texto"),
            ("es laborable", "texto"),
            ("ámbito", "texto"),
        ],
        [
            {
                "día": "2027-01-04",
                "nombre": "Fiesta local",
                "es laborable": "no",
                "ámbito": "Sevilla",
            },
            {"día": "2027-01-04", "nombre": "", "es laborable": "sí", "ámbito": "Madrid"},
            {"día": "no es fecha", "nombre": "Roto", "es laborable": "no", "ámbito": "Sevilla"},
        ],
    )
    datos = hacer_tabla([("vence", "texto")], [{"vence": "04/01/2027"}])
    sin_ambito = ejecutar_accion(
        "aplicar_calendario",
        {"columna": "vence", "fecha_secundaria": "día"},
        [datos, importado],
    )
    assert sin_ambito.tabla.filas[0]["es laborable"] == "conflicto en el calendario"
    assert any("conflicto" in aviso for aviso in sin_ambito.avisos)
    assert any("1 filas del calendario" in aviso for aviso in sin_ambito.avisos)

    sevilla = ejecutar_accion(
        "aplicar_calendario",
        {"columna": "vence", "fecha_secundaria": "día", "ambito": "Sevilla"},
        [datos, importado],
    )
    assert sevilla.tabla.filas[0]["es laborable"] == "no"
    assert sevilla.tabla.filas[0]["nombre del día"] == "Fiesta local"


def test_aplicar_tarifario_por_hora_trae_periodo():
    calendario = ejecutar_accion(
        "crear_calendario",
        {
            "tipo_calendario": "tarifario",
            "desde": "04/01/2027",
            "hasta": "04/01/2027",
        },
        [],
    ).tabla
    consumo = hacer_tabla(
        [("momento", "texto"), ("kwh", "numero")],
        [
            {"momento": "2027-01-04 10:00", "kwh": "12.5"},
            {"momento": "2027-01-04 03:00", "kwh": "4"},
        ],
    )
    resultado = ejecutar_accion("aplicar_calendario", {"columna": "momento"}, [consumo, calendario])
    assert [fila["periodo"] for fila in resultado.tabla.filas] == ["P1", "P3"]


def test_errores_en_llano():
    with pytest.raises(ValueError, match="Escribe la fecha de inicio"):
        ejecutar_accion("crear_calendario", {"hasta": "31/01/2027"}, [])
    with pytest.raises(ValueError, match="termina el"):
        ejecutar_accion("crear_calendario", {"desde": "31/01/2027", "hasta": "01/01/2027"}, [])
    with pytest.raises(ValueError, match="no empieza por una fecha"):
        _calendario_enero(festivos="Año Nuevo")
    with pytest.raises(ValueError, match="366 días como mucho"):
        ejecutar_accion(
            "crear_calendario",
            {
                "tipo_calendario": "tarifario",
                "desde": "01/01/2027",
                "hasta": "31/12/2028",
            },
            [],
        )


def test_catalogo_menu_y_estructuras_como_datos():
    menu = catalogo_menu()
    assert [len(grupo["acciones"]) for grupo in menu] == [14, 9, 32]
    crear = accion_por_id("crear_calendario")
    assert crear["num_entradas"] == 0
    assert "festivos" in crear["sinonimos"]
    aplicar = accion_por_id("aplicar_calendario")
    assert aplicar["num_entradas"] == 2
    estructuras = catalogo_calendarios()
    assert [estructura["clave"] for estructura in estructuras] == [
        "laboral",
        "turnos",
        "tarifario",
        "escolar",
        "ejercicio",
    ]
    assert next(e for e in estructuras if e["clave"] == "tarifario")["ilustrativa"]


def test_flujo_crear_sin_entrada_hasta_salida():
    nodos = [
        Nodo(
            "cal",
            "p",
            "accion",
            "crear_calendario",
            None,
            "Calendario 2027",
            {"desde": "01/01/2027", "hasta": "31/01/2027", "festivos": FESTIVOS},
            0,
            0,
        ),
        Nodo("salida", "p", "salida", None, None, "Resultado", {}, 400, 0),
    ]
    conexiones = [Conexion("c1", "p", "cal", "salida", "correcta", 0)]
    resultados = ejecutar_flujo(nodos, conexiones, {})
    assert resultados["cal"].estado == "completado"
    assert len(resultados["salida"].tabla.filas) == 31
