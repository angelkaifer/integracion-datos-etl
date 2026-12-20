"""Bucle 0.11.32: estadística, informes, panel, asistencia, config/CLI,
API web, jerarquías y Sheets sin pérdidas mudas."""

import sys
from decimal import Decimal

import httpx
import pytest

from etlmaster import __version__
from etlmaster.asistencia import _sin_acentos, sugerir_siguiente
from etlmaster.config import Config
from etlmaster.estadistica import resumen_columna
from etlmaster.fuentes_web import _detectar_formato, leer_api
from etlmaster.google_oauth import extraer_id_hoja
from etlmaster.informes import calcular_informe
from etlmaster.jerarquias import Articulo, MotorCoste, Relacion, explotar
from etlmaster.panel_datos import consultar_panel, normalizar_texto, preparar_fuente
from etlmaster.tipos import Columna, Tabla
from etlmaster.validaciones import validar_decimal


def _tabla(columnas, filas):
    return Tabla(tuple(Columna(n, t) for n, t in columnas), filas)


def _resumen(valores):
    tabla, avisos = resumen_columna(_tabla([("x", "numero")], [{"x": v} for v in valores]), "x")
    return {f["concepto"]: f["valor"] for f in tabla.filas}, avisos


# -- Estadística: ni cero inventado ni infinito --------------------------


def test_estadistica_valores_diminutos_no_salen_cero():
    resumen, _ = _resumen([1e-12, 2e-12])
    assert resumen["Media"] == pytest.approx(1.5e-12)
    assert resumen["Mínimo"] == pytest.approx(1e-12)
    assert resumen["Máximo"] == pytest.approx(2e-12)
    assert resumen["Desviación típica"] > 0


def test_estadistica_enteros_enormes_exactos():
    resumen, _ = _resumen([10**20 + 1, 10**20 + 3])
    assert resumen["Media"] == 10**20 + 2
    assert resumen["Mínimo"] == 10**20 + 1
    assert resumen["Máximo"] == 10**20 + 3
    assert resumen["Desviación típica"] == pytest.approx(2**0.5)


def test_estadistica_dos_enormes_iguales_sin_infinito():
    resumen, avisos = _resumen([1e308, 1e308])
    assert resumen["Media"] == pytest.approx(1e308)
    assert resumen["Mediana"] == pytest.approx(1e308)
    assert resumen["Desviación típica"] == 0
    assert resumen["Valores atípicos"] == 0
    assert avisos == ()


def test_estadistica_extremos_opuestos_cuartiles_y_atipicos():
    resumen, avisos = _resumen([-1e308, 1e308])
    assert resumen["Media"] == 0
    assert resumen["Cuartil 1 (25 %)"] == pytest.approx(-5e307)
    assert resumen["Cuartil 3 (75 %)"] == pytest.approx(5e307)
    assert resumen["Desviación típica"] == pytest.approx(2**0.5 * 1e308)
    assert resumen["Valores atípicos"] == 0
    assert avisos == ()


# -- Informes: zona horaria y grupos enormes -----------------------------


def test_informe_minimo_fecha_hora_respeta_la_zona():
    tabla, _, _ = calcular_informe(
        _tabla(
            [("g", "texto"), ("cuando", "fecha_hora")],
            [
                {"g": "a", "cuando": "2026-01-01T02:00:00+02:00"},
                {"g": "a", "cuando": "2026-01-01T01:00:00+00:00"},
            ],
        ),
        ("g",),
        "minimo",
        "cuando",
    )
    # 02:00+02:00 es las 00:00 UTC: es el instante menor.
    assert tabla.filas[0]["mínimo de cuando"] == "2026-01-01T02:00:00+02:00"


def test_informe_maximo_fecha_hora_respeta_la_zona():
    tabla, _, _ = calcular_informe(
        _tabla(
            [("g", "texto"), ("cuando", "fecha_hora")],
            [
                {"g": "a", "cuando": "2026-01-01T02:00:00+02:00"},
                {"g": "a", "cuando": "2026-01-01T01:00:00+00:00"},
            ],
        ),
        ("g",),
        "maximo",
        "cuando",
    )
    assert tabla.filas[0]["máximo de cuando"] == "2026-01-01T01:00:00+00:00"


def test_informe_grupos_enteros_enormes_ordenan_sin_desbordar():
    tabla, _, _ = calcular_informe(
        _tabla(
            [("g", "entero"), ("x", "numero")],
            [{"g": 10**400, "x": 1}, {"g": 2, "x": 1}, {"g": -(10**400), "x": 1}],
        ),
        ("g",),
        "contar",
        None,
    )
    assert [f["g"] for f in tabla.filas] == [-(10**400), 2, 10**400]


# -- Panel: hora con fracción, ñ descompuesta, fecha visible, totales ----


def test_panel_ordena_hora_por_fraccion_de_segundo():
    datos = preparar_fuente(
        (Columna("h", "hora"),),
        [{"h": "12:00:00.500"}, {"h": "12:00:00.250"}, {"h": "11:59:59.999"}],
    )
    filas = consultar_panel(datos, limite=10, ordenar="h")["filas_panel"]
    assert [f["valores"]["h"] for f in filas] == [
        "11:59:59.999",
        "12:00:00.250",
        "12:00:00.500",
    ]


def test_panel_busca_enne_descompuesta_como_enne():
    assert normalizar_texto("nin\u0303o") == "niño"
    datos = preparar_fuente((Columna("n", "texto"),), [{"n": "nin\u0303o"}])
    assert consultar_panel(datos, limite=10, buscar="niño")["total"] == 1
    assert consultar_panel(datos, limite=10, buscar="nino")["total"] == 0
    assert consultar_panel(datos, limite=10, buscar="nin\u0303o")["total"] == 1


def test_panel_busca_fecha_hora_por_su_fecha_visible():
    datos = preparar_fuente(
        (Columna("cuando", "fecha_hora"),),
        [{"cuando": "2026-01-01T00:30:00+02:00"}],
    )
    assert consultar_panel(datos, limite=10, buscar="01/01/2026")["total"] == 1


def test_panel_totales_enormes_no_ensena_cifra_redondeada():
    datos = preparar_fuente((Columna("x", "entero"),), [{"x": 10**60 + 1}, {"x": 10**60 + 2}])
    resultado = consultar_panel(datos, limite=10, columna_total="x")
    assert resultado["totales"]["cuenta"] == 2
    assert resultado["totales"]["suma"] is None
    assert resultado["totales"]["media"] is None
    assert resultado["avisos_totales"]


# -- Asistencia: duplicados numéricos y espacios Unicode -----------------


def test_asistencia_duplicada_1_y_1_0_es_la_misma_fila():
    sugerencias = sugerir_siguiente(_tabla([("a", "numero")], [{"a": 1}, {"a": 1.0}]))
    assert any(s["accion"] == "quitar_duplicados" for s in sugerencias)


def test_asistencia_espacios_unicode_se_sugiere_limpiar():
    sugerencias = sugerir_siguiente(
        _tabla(
            [("a", "texto")],
            [{"a": "\u00a0hola\u00a0"}, {"a": "hola\u2003mundo"}],
        )
    )
    assert any(s["accion"] == "recortar_espacios" for s in sugerencias)


def test_sin_acentos_conserva_enne_descompuesta():
    assert _sin_acentos("nin\u0303o José") == "niño Jose"


# -- Configuración y CLI --------------------------------------------------


@pytest.mark.parametrize(
    "variable",
    [
        "ETLMASTER_PUERTO",
        "ETLMASTER_MAX_SUBIDA_MB",
        "ETLMASTER_SESION_HORAS",
        "ETLMASTER_RETENCION_CARGAS",
        "ETLMASTER_RED_LOCAL",
        "ETLMASTER_MODO_SERVIDOR",
        "ETLMASTER_REGISTRO_ABIERTO",
    ],
)
def test_config_variable_vacia_es_valor_por_defecto(monkeypatch, variable):
    monkeypatch.setenv(variable, "  ")
    config = Config()
    assert config.puerto == 8103
    assert config.max_subida_mb == 100
    assert config.sesion_horas == 24
    assert config.retencion_cargas == 0
    assert config.red_local is False
    assert config.modo_servidor is False
    # F7 G3 D2: sin definir, solo la primera cuenta; abrir a
    # cualquiera exige ETLMASTER_REGISTRO_ABIERTO=1 expreso.
    assert config.registro_abierto is None
    assert config.sesion_inactividad_minutos == 30


@pytest.mark.parametrize("puerto", [0, -1, 65536, 99999])
def test_config_puerto_fuera_de_rango_se_rechaza(puerto):
    with pytest.raises(ValueError):
        Config(puerto=puerto)


@pytest.mark.parametrize(
    "kwargs", [{"host": ""}, {"host": "  "}, {"database_url": ""}, {"database_url": "  "}]
)
def test_config_host_y_base_vacios_se_rechazan(kwargs):
    with pytest.raises(ValueError):
        Config(**kwargs)


def test_cli_comando_desconocido_no_arranca_servidor(monkeypatch, capsys):
    from etlmaster import cli

    monkeypatch.setattr(sys, "argv", ["etlmaster", "copiar", "a@b.es", "x.zip"])
    monkeypatch.setattr(cli.uvicorn, "run", lambda *a, **k: pytest.fail("no debe arrancar"))
    with pytest.raises(SystemExit) as salida:
        cli.main()
    assert salida.value.code == 2
    assert "Uso" in capsys.readouterr().out


def test_cli_ayuda_no_arranca_servidor(monkeypatch, capsys):
    from etlmaster import cli

    monkeypatch.setattr(sys, "argv", ["etlmaster", "--help"])
    monkeypatch.setattr(cli.uvicorn, "run", lambda *a, **k: pytest.fail("no debe arrancar"))
    cli.main()
    assert "Uso" in capsys.readouterr().out


def test_cli_copia_sin_modo_servidor_lo_explica(monkeypatch, capsys):
    from etlmaster import cli

    monkeypatch.delenv("ETLMASTER_MODO_SERVIDOR", raising=False)
    monkeypatch.setattr(sys, "argv", ["etlmaster", "copia", "a@b.es", "x.zip"])
    monkeypatch.setattr(cli.uvicorn, "run", lambda *a, **k: pytest.fail("no debe arrancar"))
    with pytest.raises(SystemExit) as salida:
        cli.main()
    assert salida.value.code == 2
    assert "modo servidor" in capsys.readouterr().out


# -- API web y detección de formato ---------------------------------------


def _api(cuerpo: bytes):
    transporte = httpx.MockTransport(
        lambda peticion: httpx.Response(
            200, content=cuerpo, headers={"content-type": "application/json"}
        )
    )
    return leer_api("https://api.ejemplo.com/datos", transporte=transporte)


@pytest.mark.parametrize(
    "cuerpo",
    [
        b'[{"a": 1, "a": 2}]',
        b'[{"a": Infinity}]',
        b'[{"a": NaN}]',
        b'[{"a": 1e999}]',
    ],
)
def test_api_json_sin_perdidas_mudas(cuerpo):
    with pytest.raises(ValueError):
        _api(cuerpo)


def test_api_numero_con_mas_precision_llega_como_texto_exacto():
    columnas, filas = _api(b'[{"a": 1.123456789012345678}]')
    assert columnas == ["a"]
    assert filas == [{"a": "1.123456789012345678"}]


def test_api_objeto_con_enlaces_y_datos_trae_los_datos():
    columnas, filas = _api(b'{"enlaces": [{"rel": "next"}], "datos": [{"nombre": "Ana"}]}')
    assert columnas == ["nombre"]
    assert filas == [{"nombre": "Ana"}]


def test_api_objeto_con_varias_listas_desconocidas_no_elige_a_ciegas():
    with pytest.raises(ValueError, match="varias listas"):
        _api(b'{"una": [{"a": 1}], "otra": [{"b": 2}]}')


def test_detectar_html_tras_comentario():
    assert (
        _detectar_formato(
            "https://ejemplo.com/datos",
            "application/octet-stream",
            b"<!-- generado -->\n<html><body><table></table></body></html>",
        )
        == "html"
    )


# -- Jerarquías: Decimal exacto más allá de 28 dígitos --------------------


def test_jerarquia_cantidad_bruta_exacta():
    relacion = Relacion(
        "A",
        "B",
        Decimal("123456789012345678901234567890"),
        merma=Decimal("99.99999999999999999999999999"),
    )
    assert relacion.cantidad_bruta == Decimal("123456789012345678901234567890" + "0" * 28)


def test_jerarquia_coste_exacto():
    relaciones = [
        Relacion("A", "B", Decimal(3)),
        Relacion("B", "C", Decimal("0.333333333333333333333333333333")),
    ]
    motor = MotorCoste(
        relaciones,
        {"C": Articulo("C", precio=Decimal("123456789012345678901234567890"))},
        manda="calculado",
        convertir=lambda cantidad, _u, _v, _ctx: cantidad,
    )
    coste = motor.coste("A").coste_total
    assert coste == Decimal("123456789012345678901234567889.876543210987654321098765432110")


def test_jerarquia_explosion_exacta():
    relaciones = [Relacion("A", "B", Decimal("123456789012345678901234567890123"))]
    resultados, errores = explotar(
        relaciones,
        {},
        producto="A",
        cantidad_pedida=Decimal(3),
        unidad_pedida=None,
        descontar_almacen=False,
        convertir=lambda cantidad, _u, _v, _ctx: cantidad,
    )
    assert errores == {}
    necesidad = {r.pieza: r.necesidad_bruta for r in resultados}["B"]
    assert necesidad == Decimal("370370367037037036703703703670369")


# -- Sheets y validaciones -------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "https://docs.google.com/document/d/ABCDEFGHIJKLMNOPQRSTUV/edit",
        "https://evil.example/spreadsheets/d/ABCDEFGHIJKLMNOPQRSTUV/edit",
        "mira /d/ABCDEFGHIJKLMNOPQRSTUV aqui",
    ],
)
def test_extraer_id_hoja_no_acepta_otros_documentos(texto):
    with pytest.raises(ValueError):
        extraer_id_hoja(texto)


def test_extraer_id_hoja_acepta_drive_y_docs():
    identificador = "ABCDEFGHIJKLMNOPQRSTUV"
    assert (
        extraer_id_hoja(f"https://docs.google.com/spreadsheets/d/{identificador}/edit")
        == identificador
    )
    assert extraer_id_hoja(f"https://drive.google.com/file/d/{identificador}/view") == identificador


def test_validar_decimal_entero_enorme_error_en_llano():
    with pytest.raises(ValueError):
        validar_decimal(10**400, "coordenada")


def test_version_01130():
    assert __version__ == "0.11.122"
