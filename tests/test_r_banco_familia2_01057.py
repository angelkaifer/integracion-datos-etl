"""R lenguaje del banco, familia 2 (0.10.57, punto 15 del testeo 3).

Correlación Pearson/Spearman, regresión lineal construible por
variables, serie temporal con tendencia/media móvil/descomposición
estacional/previsión sencilla y gráficos de investigación, con
puertos tipados, inspección reconciliada, supuestos en llano,
semilla visible y código R visible/editable donde aplica con la
misma frontera de la familia 1. Sin R: descriptivos y gráficos
calculan, lo que contrasta espera en ámbar enviable sin cifras
inventadas y su tabla alimenta la pieza siguiente.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.banco import (
    CATALOGO_PIEZAS,
    ErrorPiezaBanco,
    aptitud_dashboard,
    codigo_r_generado,
    configuracion_faltante,
    ejecutar_pieza,
    es_codigo_tocado,
    es_vivo,
)
from etlmaster.dominio import CableBanco, PiezaBanco
from etlmaster.persistencia import crear_repositorio
from etlmaster.r_externo import MotorRscript, validar_codigo_r_editado
from etlmaster.tipos import Columna, Tabla

AHORA = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
INTERFAZ = (
    Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html"
).read_text(encoding="utf-8")

# Serie mensual de ejemplo: ventas = 10 + 2*paso (+5 cada tercer paso).
CSV = (
    "mes,gasto,ventas,canal\n"
    + "".join(
        f"2026-{i:02d}-01,{i},{10 + 2 * i + (5 if i % 3 == 0 else 0)},"
        f"{'Tienda' if i % 2 else 'Online'}\n"
        for i in range(1, 13)
    )
).encode()

TABLA = Tabla(
    (
        Columna("mes", "texto"),
        Columna("gasto", "numero"),
        Columna("ventas", "numero"),
        Columna("canal", "texto"),
    ),
    [
        {
            "mes": f"2026-{i:02d}-01",
            "gasto": i,
            "ventas": 10 + 2 * i + (5 if i % 3 == 0 else 0),
            "canal": "Tienda" if i % 2 else "Online",
        }
        for i in range(1, 13)
    ],
)


class MotorSinR:
    def estado(self):
        return {"disponible": False, "estado": "no_encontrado"}

    def correlacion(self, *args):
        raise ValueError("R no encontrado en este equipo.")

    def regresion(self, *args):
        raise ValueError("R no encontrado en este equipo.")

    def serie_temporal(self, *args):
        raise ValueError("R no encontrado en este equipo.")

    def ejecutar_codigo_banco(self, tabla, codigo, semilla):
        validar_codigo_r_editado(codigo)
        raise ValueError("R no encontrado en este equipo.")


class MotorSimulado:
    """R de mentira: contraste fijo y código tocado validado de verdad."""

    def __init__(self) -> None:
        self.llamadas: list[tuple] = []

    def estado(self):
        return {"disponible": True, "estado": "listo"}

    def correlacion(self, tabla, col_x, col_y, metodo):
        self.llamadas.append(("correlacion", metodo))
        return {
            "pearson_intervalo_min": 0.8,
            "pearson_intervalo_max": 0.99,
            "pearson_p": 0.001,
            "spearman_p": 0.002,
        }

    def regresion(self, tabla, respuesta, predictoras):
        self.llamadas.append(("regresion", respuesta, tuple(predictoras)))
        salida = {"r2": 0.91, "p_modelo": 0.0001}
        for i in range(len(predictoras) + 1):
            salida[f"coef_{i}_error"] = 0.5
            salida[f"coef_{i}_t"] = 4.0
            salida[f"coef_{i}_p"] = 0.001
        return salida

    def serie_temporal(self, valores, periodo, pasos):
        self.llamadas.append(("serie", periodo, pasos, len(valores)))
        salida = {}
        for i in range(1, pasos + 1):
            salida[f"prev_{i}"] = 30 + i
            salida[f"prev_{i}_min"] = 25 + i
            salida[f"prev_{i}_max"] = 35 + i
        return salida

    def ejecutar_codigo_banco(self, tabla, codigo, semilla):
        validar_codigo_r_editado(codigo)
        self.llamadas.append(("codigo", semilla))
        return {
            "tabla": {
                "columnas": [{"nombre": "valor", "tipo": "numero"}],
                "filas": [{"valor": 1}],
            },
            "cifra": {"valor": 1},
        }


@pytest.fixture
def servicio(tmp_path: Path):
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'prueba.db'}")
    yield Servicio(repo, reloj=lambda: AHORA, motor_r=MotorSinR())
    repo.cerrar()


def _entrada(tabla: Tabla = TABLA) -> list[dict]:
    return [
        {
            "cable": CableBanco("k", "p", "e", "x"),
            "origen_id": "e",
            "resultado": {
                "tabla": {
                    "columnas": [{"nombre": c.nombre, "tipo": c.tipo} for c in tabla.columnas],
                    "filas": tabla.filas,
                }
            },
        }
    ]


def _proyecto_con_salida(servicio: Servicio) -> tuple[str, str]:
    proyecto = servicio.crear_proyecto("Ventas")
    sufijo = proyecto["id"][:8]
    servicio.subir_fuente(proyecto["id"], "ventas.csv", CSV)
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = list(flujo["nodos"]) + [
        {
            "id": f"salida-{sufijo}",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "ventas limpias",
            "parametros": {},
            "x": 600,
            "y": 40,
        }
    ]
    servicio.guardar_flujo(
        proyecto["id"],
        nodos,
        [
            {
                "id": f"c-{sufijo}",
                "origen_id": fuente["id"],
                "destino_id": f"salida-{sufijo}",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    return proyecto["id"], servicio.listar_salidas(proyecto["id"])[0]["id"]


def _guardar_familia2(servicio: Servicio, proyecto_id: str, salida_id: str) -> dict:
    piezas = [
        {
            "id": "e1",
            "tipo": "elegir_tabla",
            "nombre": "ventas limpias",
            "parametros": {"salida_id": salida_id},
            "x": 20,
            "y": 20,
        },
        {
            "id": "cor1",
            "tipo": "correlacion",
            "nombre": "Gasto y ventas",
            "parametros": {
                "columna_x": "gasto",
                "columna_y": "ventas",
                "metodo": "ambos",
                "semilla": "20261213",
            },
            "x": 260,
            "y": 20,
        },
        {
            "id": "reg1",
            "tipo": "regresion",
            "nombre": "Ventas según gasto",
            "parametros": {
                "columna_respuesta": "ventas",
                "columnas_predictoras": ["gasto"],
                "semilla": "20261213",
            },
            "x": 500,
            "y": 20,
        },
        {
            "id": "ser1",
            "tipo": "serie_temporal",
            "nombre": "Ventas en el tiempo",
            "parametros": {
                "columna_tiempo": "mes",
                "columna_valor": "ventas",
                "periodo_estacional": "3",
                "pasos_prevision": "2",
                "ventana_media_movil": "0",
                "semilla": "20261213",
            },
            "x": 260,
            "y": 190,
        },
        {
            "id": "gres1",
            "tipo": "grafico_investigacion",
            "nombre": "Residuos",
            "parametros": {
                "tipo_investigacion": "residuos",
                "columna_x": "ajustado",
                "columna_y": "residuo",
            },
            "x": 740,
            "y": 20,
        },
        {
            "id": "gser1",
            "tipo": "grafico_investigacion",
            "nombre": "Serie con previsión",
            "parametros": {
                "tipo_investigacion": "serie_prevision",
                "columna_x": "mes",
                "columna_y": "ventas",
                "columna_prevision": "previsión",
                "columna_intervalo_min": "intervalo mínimo",
                "columna_intervalo_max": "intervalo máximo",
            },
            "x": 500,
            "y": 190,
        },
        {
            "id": "gcaja1",
            "tipo": "grafico_investigacion",
            "nombre": "Ventas por canal",
            "parametros": {
                "tipo_investigacion": "caja_grupo",
                "columna_grupo": "canal",
                "columna_y": "ventas",
            },
            "x": 740,
            "y": 190,
        },
    ]
    cables = [
        {
            "id": "k1",
            "origen_id": "e1",
            "destino_id": "cor1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        },
        {
            "id": "k2",
            "origen_id": "e1",
            "destino_id": "reg1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        },
        {
            "id": "k3",
            "origen_id": "e1",
            "destino_id": "ser1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        },
        {
            "id": "k4",
            "origen_id": "reg1",
            "destino_id": "gres1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        },
        {
            "id": "k5",
            "origen_id": "ser1",
            "destino_id": "gser1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        },
        {
            "id": "k6",
            "origen_id": "e1",
            "destino_id": "gcaja1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        },
    ]
    return servicio.guardar_banco(proyecto_id, piezas, cables)


def _pieza(banco: dict, pieza_id: str) -> dict:
    return next(p for p in banco["piezas"] if p["id"] == pieza_id)


def test_catalogo_familia2_puertos_familias_y_editable() -> None:
    por_id = {pieza["id"]: pieza for pieza in CATALOGO_PIEZAS}
    for tipo in ("correlacion", "regresion", "serie_temporal"):
        assert por_id[tipo]["entradas"] == [{"puerto": "tabla", "tipo": "tabla", "multiple": False}]
        assert {s["tipo"] for s in por_id[tipo]["salidas"]} == {"tabla", "cifra"}
        assert por_id[tipo]["codigo_r_editable"] is True
        assert por_id[tipo]["vivo"] is False
    assert por_id["correlacion"]["familia"] == "Relación entre dos columnas"
    assert por_id["regresion"]["familia"] == "Explicar con otras columnas"
    assert por_id["serie_temporal"]["familia"] == "Series en el tiempo"
    grafico = por_id["grafico_investigacion"]
    assert grafico["familia"] == "Gráficos de investigación"
    assert grafico["vivo"] is True
    assert grafico["codigo_r_editable"] is False
    assert grafico["salidas"] == [{"puerto": "grafico", "tipo": "grafico"}]
    # Familias contiguas en la paleta: sin repetir encabezado.
    familias = [pieza["familia"] for pieza in CATALOGO_PIEZAS]
    assert len(familias) == len(set(familias)) + sum(
        1 for a, b in zip(familias, familias[1:], strict=False) if a == b
    )


def test_correlacion_sin_r_coeficiente_y_cuentas() -> None:
    tabla = Tabla(
        (Columna("x", "numero"), Columna("y", "numero")),
        [
            {"x": 1, "y": 2},
            {"x": 2, "y": 4},
            {"x": 3, "y": 6},
            {"x": 4, "y": 8},
            {"x": None, "y": 10},
            {"x": 5, "y": None},
        ],
    )
    pieza = PiezaBanco("c", "p", "correlacion", "C", {"columna_x": "x", "columna_y": "y"})
    with pytest.raises(ErrorPiezaBanco) as error:
        ejecutar_pieza(pieza, _entrada(tabla), {"motor_r": MotorSinR()})
    datos = error.value.datos
    assert datos["espera_r"] is True and datos["sin_contraste_r"] is True
    assert datos["filas_entrada"] == 6
    assert datos["filas_usadas"] == 4 and datos["ausentes"] == 2
    assert datos["cifra"]["pearson_r"] == 1
    assert datos["cifra"]["spearman_rho"] == 1
    filas = {f["método"]: f for f in datos["tabla"]["filas"]}
    assert filas["Pearson"]["intervalo mínimo"] is None  # sin R no se inventa
    assert filas["Pearson"]["valor p"] is None
    assert any("no es causa" in s for s in datos["supuestos"])
    assert aptitud_dashboard(pieza, "error", datos)["apto"] is True


def test_correlacion_con_r_intervalo_y_p() -> None:
    motor = MotorSimulado()
    pieza = PiezaBanco(
        "c",
        "p",
        "correlacion",
        "C",
        {"columna_x": "gasto", "columna_y": "ventas", "metodo": "ambos"},
    )
    resultado = ejecutar_pieza(pieza, _entrada(), {"motor_r": motor})
    assert motor.llamadas == [("correlacion", "ambos")]
    assert resultado["cifra"]["intervalo_min"] == 0.8
    assert resultado["cifra"]["p_valor_pearson"] == 0.001
    filas = {f["método"]: f for f in resultado["tabla"]["filas"]}
    assert filas["Pearson"]["intervalo máximo"] == 0.99
    assert filas["Spearman"]["intervalo mínimo"] is None
    assert any("no da intervalo para Spearman" in s for s in resultado["supuestos"])


def test_correlacion_constante_freno_sin_conclusion() -> None:
    tabla = Tabla(
        (Columna("x", "numero"), Columna("y", "numero")),
        [{"x": 7, "y": i} for i in range(5)],
    )
    pieza = PiezaBanco("c", "p", "correlacion", "C", {"columna_x": "x", "columna_y": "y"})
    with pytest.raises(ErrorPiezaBanco) as error:
        ejecutar_pieza(pieza, _entrada(tabla), {"motor_r": MotorSimulado()})
    assert "vale lo mismo" in str(error.value)
    assert error.value.datos["sin_contraste_r"] is False
    assert aptitud_dashboard(pieza, "error", error.value.datos)["apto"] is False


def test_regresion_simple_y_multiple_a_mano() -> None:
    tabla = Tabla(
        (Columna("a", "numero"), Columna("b", "numero"), Columna("y", "numero")),
        [
            {"a": a, "b": b, "y": 1 + 2 * a + 3 * b}
            for a, b in [(0, 0), (1, 0), (0, 1), (1, 1), (2, 1), (1, 2), (3, 2)]
        ],
    )
    pieza = PiezaBanco(
        "r",
        "p",
        "regresion",
        "R",
        {"columna_respuesta": "y", "columnas_predictoras": ["a", "b"]},
    )
    with pytest.raises(ErrorPiezaBanco) as error:
        ejecutar_pieza(pieza, _entrada(tabla), {"motor_r": MotorSinR()})
    datos = error.value.datos
    coeficientes = {f["término"]: f["coeficiente"] for f in datos["tabla_coeficientes"]["filas"]}
    assert coeficientes == {"constante": 1, "a": 2, "b": 3}
    assert datos["cifra"]["r2"] == 1
    assert all(f["residuo"] == 0 for f in datos["tabla"]["filas"])
    assert datos["filas_usadas"] + datos["ausentes"] == datos["filas_entrada"]
    assert datos["grafico"]["tipo"] == "residuos"
    assert any("ajuste es perfecto" in aviso for aviso in datos["avisos"])


def test_regresion_colineal_exacta_freno() -> None:
    tabla = Tabla(
        (Columna("a", "numero"), Columna("b", "numero"), Columna("y", "numero")),
        [{"a": i, "b": 2 * i, "y": i + 1} for i in range(1, 8)],
    )
    pieza = PiezaBanco(
        "r",
        "p",
        "regresion",
        "R",
        {"columna_respuesta": "y", "columnas_predictoras": ["a", "b"]},
    )
    with pytest.raises(ErrorPiezaBanco) as error:
        ejecutar_pieza(pieza, _entrada(tabla), {"motor_r": MotorSimulado()})
    assert "colinealidad exacta" in str(error.value)
    assert error.value.datos["sin_contraste_r"] is False


def test_regresion_con_r_errores_estandar() -> None:
    motor = MotorSimulado()
    pieza = PiezaBanco(
        "r",
        "p",
        "regresion",
        "R",
        {"columna_respuesta": "ventas", "columnas_predictoras": ["gasto"]},
    )
    resultado = ejecutar_pieza(pieza, _entrada(), {"motor_r": motor})
    assert motor.llamadas == [("regresion", "ventas", ("gasto",))]
    filas = resultado["tabla_coeficientes"]["filas"]
    assert filas[1]["término"] == "gasto"
    assert filas[1]["error estándar"] == 0.5
    assert filas[1]["valor p"] == 0.001
    assert resultado["cifra"]["p_valor_modelo"] == 0.0001
    assert 0 < resultado["cifra"]["r2"] < 1
    residuos = [f["residuo"] for f in resultado["tabla"]["filas"]]
    assert sum(residuos) == pytest.approx(0, abs=1e-6)


def test_serie_temporal_descomposicion_y_prevision_sin_r() -> None:
    pieza = PiezaBanco(
        "s",
        "p",
        "serie_temporal",
        "S",
        {
            "columna_tiempo": "mes",
            "columna_valor": "ventas",
            "periodo_estacional": "3",
            "pasos_prevision": "2",
        },
    )
    with pytest.raises(ErrorPiezaBanco) as error:
        ejecutar_pieza(pieza, _entrada(), {"motor_r": MotorSinR()})
    datos = error.value.datos
    assert datos["espera_r"] is True
    assert datos["cifra"]["pendiente_por_paso"] == 2
    # Paso 13: 10 + 2*13 = 36 (sin plus estacional); paso 14: 38.
    assert datos["cifra"]["prevision_siguiente"] == 36
    filas = datos["tabla"]["filas"]
    assert len(filas) == 14
    assert filas[12]["previsión"] == 36 and filas[13]["previsión"] == 38
    assert filas[12]["intervalo mínimo"] is None  # sin R no se inventa
    for fila in filas[:12]:
        assert fila["tendencia"] + fila["estacional"] == pytest.approx(fila["ajustado"], abs=1e-6)
        assert fila["resto"] == pytest.approx(0, abs=1e-6)
    assert datos["grafico"]["tipo"] == "serie_prevision"
    assert datos["grafico"]["banda"] == []
    assert any("No promete acierto" in s for s in datos["supuestos"])
    assert aptitud_dashboard(pieza, "error", datos)["apto"] is True


def test_serie_con_r_intervalo_y_duplicados_freno() -> None:
    motor = MotorSimulado()
    pieza = PiezaBanco(
        "s",
        "p",
        "serie_temporal",
        "S",
        {
            "columna_tiempo": "mes",
            "columna_valor": "ventas",
            "periodo_estacional": "3",
            "pasos_prevision": "2",
        },
    )
    resultado = ejecutar_pieza(pieza, _entrada(), {"motor_r": motor})
    assert motor.llamadas == [("serie", 3, 2, 12)]
    filas = resultado["tabla"]["filas"]
    assert filas[12]["intervalo mínimo"] == 26
    assert filas[12]["intervalo máximo"] == 36
    assert len(resultado["grafico"]["banda"]) == 2

    duplicada = Tabla(
        (Columna("mes", "texto"), Columna("ventas", "numero")),
        [
            {"mes": "2026-01-01", "ventas": 1},
            {"mes": "2026-01-01", "ventas": 2},
            {"mes": "2026-02-01", "ventas": 3},
            {"mes": "2026-03-01", "ventas": 4},
        ],
    )
    with pytest.raises(ErrorPiezaBanco) as error:
        ejecutar_pieza(pieza, _entrada(duplicada), {"motor_r": motor})
    assert "el tiempo se repite" in str(error.value)
    assert error.value.datos["sin_contraste_r"] is False


def test_serie_sin_vueltas_estacionales_solo_tendencia() -> None:
    pieza = PiezaBanco(
        "s",
        "p",
        "serie_temporal",
        "S",
        {
            "columna_tiempo": "mes",
            "columna_valor": "ventas",
            "periodo_estacional": "12",
            "pasos_prevision": "1",
        },
    )
    with pytest.raises(ErrorPiezaBanco) as error:
        ejecutar_pieza(pieza, _entrada(), {"motor_r": MotorSinR()})
    datos = error.value.datos
    assert datos["cifra"]["periodo_estacional"] == 0
    assert any("dos vueltas completas" in aviso for aviso in datos["avisos"])
    assert all(f["estacional"] == 0 for f in datos["tabla"]["filas"])


def test_graficos_investigacion_sin_r_tabla_exacta() -> None:
    casos = {
        "dispersion_recta": {"columna_x": "gasto", "columna_y": "ventas"},
        "histograma": {"columna_y": "ventas"},
        "densidad": {"columna_y": "ventas"},
        "caja_grupo": {"columna_grupo": "canal", "columna_y": "ventas"},
    }
    for tipo, params in casos.items():
        pieza = PiezaBanco(
            "g",
            "p",
            "grafico_investigacion",
            "G",
            {"tipo_investigacion": tipo, **params},
        )
        resultado = ejecutar_pieza(pieza, _entrada(), {"motor_r": None})
        assert resultado["grafico"]["tipo"] == tipo
        assert resultado["grafico"]["puntos"]
        assert resultado["tabla"]["filas"]  # tabla exacta detrás
        assert resultado["filas_usadas"] + resultado["ausentes"] == 12
        assert aptitud_dashboard(pieza, "al_dia", resultado)["apto"] is True
    pieza = PiezaBanco(
        "g",
        "p",
        "grafico_investigacion",
        "G",
        {
            "tipo_investigacion": "dispersion_recta",
            "columna_x": "gasto",
            "columna_y": "ventas",
        },
    )
    resultado = ejecutar_pieza(pieza, _entrada(), {"motor_r": None})
    assert resultado["grafico"]["recta"]["pendiente"] == pytest.approx(2.13986, abs=1e-4)
    histograma = ejecutar_pieza(
        PiezaBanco(
            "g",
            "p",
            "grafico_investigacion",
            "G",
            {"tipo_investigacion": "histograma", "columna_y": "ventas", "intervalos": "4"},
        ),
        _entrada(),
        {"motor_r": None},
    )
    assert sum(f["filas"] for f in histograma["tabla"]["filas"]) == 12
    assert sum(f["porcentaje"] for f in histograma["tabla"]["filas"]) == pytest.approx(100)


def test_sin_r_cadena_espera_y_dashboard(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    banco = _guardar_familia2(servicio, proyecto_id, salida_id)
    # Gráfico de caja vivo sin R; las caras esperan ejecutar.
    assert _pieza(banco, "gcaja1")["estado"]["codigo"] == "al_dia"
    banco = servicio.ejecutar_banco(proyecto_id)
    for pieza_id in ("cor1", "reg1", "ser1"):
        pieza = _pieza(banco, pieza_id)
        assert pieza["estado"]["espera_r"] is True, pieza
        assert pieza["estado"]["etiqueta"] == "En espera: falta R"
        assert pieza["dashboard"]["apto"] is True
        assert pieza["dashboard"]["sin_contraste_r"] is True
    # La cadena sigue sin R sobre la tabla ya calculada, con aviso.
    for pieza_id in ("gres1", "gser1", "gcaja1"):
        assert _pieza(banco, pieza_id)["estado"]["codigo"] == "al_dia"
        assert _pieza(banco, pieza_id)["dashboard"]["apto"] is True
    inspeccion = servicio.inspeccionar_banco(proyecto_id, pieza_id="gres1")
    assert any("en espera de R" in aviso for aviso in inspeccion["avisos"])
    assert inspeccion["grafico"]["tipo"] == "residuos"
    inspeccion_reg = servicio.inspeccionar_banco(proyecto_id, pieza_id="reg1")
    assert inspeccion_reg["tabla_coeficientes"]["filas"][1]["término"] == "gasto"
    assert inspeccion_reg["tabla"]["filas"][0]["residuo"] is not None
    # Enviar a dashboard sin contraste: ajuste sí, p inventado no.
    servicio.enviar_pieza_dashboard(proyecto_id, "reg1", "Ventas según gasto")
    servicio.enviar_pieza_dashboard(proyecto_id, "ser1", "Ventas en el tiempo")
    servicio.enviar_pieza_dashboard(proyecto_id, "gres1", "Residuos")


def test_con_r_simulado_todo_al_dia(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    _guardar_familia2(servicio, proyecto_id, salida_id)
    servicio.motor_r = MotorSimulado()
    banco = servicio.ejecutar_banco(proyecto_id)
    for pieza_id in ("cor1", "reg1", "ser1", "gres1", "gser1"):
        assert _pieza(banco, pieza_id)["estado"]["codigo"] == "al_dia", pieza_id
    inspeccion = servicio.inspeccionar_banco(proyecto_id, pieza_id="ser1")
    assert inspeccion["grafico"]["banda"]
    assert inspeccion["tabla"]["filas"][12]["intervalo mínimo"] == 26


def test_codigo_r_generado_familia2_pasa_validacion() -> None:
    piezas = [
        PiezaBanco(
            "c",
            "p",
            "correlacion",
            "C",
            {"columna_x": "gasto", "columna_y": "ventas", "metodo": "ambos"},
        ),
        PiezaBanco(
            "r",
            "p",
            "regresion",
            "R",
            {
                "columna_respuesta": "ventas",
                "columnas_predictoras": ["gasto", "precio medio"],
            },
        ),
        PiezaBanco(
            "s",
            "p",
            "serie_temporal",
            "S",
            {"columna_tiempo": "mes", "columna_valor": "ventas"},
        ),
    ]
    for pieza in piezas:
        codigo = codigo_r_generado(pieza)
        assert "set.seed(20261213)" in codigo
        assert "resultado <-" in codigo
        validar_codigo_r_editado(codigo)  # el generado no usa lo prohibido
        assert not es_codigo_tocado(pieza)
        assert not es_vivo(pieza)  # caras: solo al ejecutar
    assert "cor.test" in codigo_r_generado(piezas[0])
    assert "lm(y ~ x1 + x2" in codigo_r_generado(piezas[1])
    assert 'interval = "prediction"' in codigo_r_generado(piezas[2])
    grafico = PiezaBanco(
        "g",
        "p",
        "grafico_investigacion",
        "G",
        {"tipo_investigacion": "caja_grupo", "columna_grupo": "canal", "columna_y": "ventas"},
    )
    assert "boxplot" in codigo_r_generado(grafico)


def test_codigo_tocado_familia2_solo_al_ejecutar(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    banco = _guardar_familia2(servicio, proyecto_id, salida_id)
    piezas = [
        {k: p[k] for k in ("id", "tipo", "nombre", "parametros", "x", "y")} for p in banco["piezas"]
    ]
    for pieza in piezas:
        if pieza["id"] == "reg1":
            pieza["parametros"] = {
                **pieza["parametros"],
                "semilla": "42",
                "codigo_r_editado": "resultado <- datos",
            }
    banco = servicio.guardar_banco(proyecto_id, piezas, banco["cables"])
    assert _pieza(banco, "reg1")["codigo_tocado"] is True
    assert _pieza(banco, "reg1")["estado"]["codigo"] == "desactualizada"
    datos = servicio.codigo_r_banco(proyecto_id, "reg1")
    assert datos["tocado"] is True and datos["editable"] is True
    assert "caja de arena absoluta" in datos["limites"]
    motor = MotorSimulado()
    servicio.motor_r = motor
    banco = servicio.ejecutar_banco(proyecto_id, "reg1")
    assert _pieza(banco, "reg1")["estado"]["codigo"] == "al_dia"
    assert ("codigo", 42) in motor.llamadas


@pytest.mark.parametrize(
    "codigo",
    [
        'system("ls")',
        'resultado <- read.csv("secreto.csv")',
        'download.file("https://ejemplo.invalid/x", "x")',
        'eval(parse(text = "system(1)"))',
        'base::system("ls")',
        '`lm`("y ~ x")',
        "resultado <<- datos",
        'rm(system); system("ls")',
        'getNamespace("base")$system("ls")',
    ],
)
def test_escape_codigo_editado_familia2(codigo: str) -> None:
    with pytest.raises(ValueError) as error:
        validar_codigo_r_editado(codigo)
    assert "no se ha ejecutado" in str(error.value)
    with pytest.raises(ValueError):
        MotorRscript().ejecutar_codigo_banco(TABLA, codigo, 20261213)


def test_configuracion_faltante_familia2() -> None:
    cables = [CableBanco("k", "proyecto", "e1", "p1", "tabla", "tabla")]
    regresion = PiezaBanco("p1", "proyecto", "regresion", "R", {})
    assert "explicar" in (configuracion_faltante(regresion, cables) or "")
    serie = PiezaBanco(
        "p1",
        "proyecto",
        "serie_temporal",
        "S",
        {"columna_tiempo": "mes", "columna_valor": "ventas", "pasos_prevision": "99"},
    )
    assert "1 a 24" in (configuracion_faltante(serie, cables) or "")


def test_interfaz_familia2() -> None:
    for texto in (
        "Correlación",
        "Regresión lineal",
        "Serie temporal",
        "Tipo de gráfico de investigación",
        "Columnas que explican (una: simple; varias: múltiple)",
        "Periodo estacional",
        "Pasos de previsión",
        "Dispersión con recta",
        "Caja por grupo",
        "Serie con previsión (tras «Serie temporal»)",
        "Coeficientes del modelo",
        "Residuos, fila a fila",
        "No promete acierto",
    ):
        assert texto in INTERFAZ, texto


def test_version_01057_en_todo() -> None:
    raiz = Path(__file__).resolve().parent.parent
    assert 'version = "0.10.71"' in (raiz / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.71"' in (raiz / "src" / "etlmaster" / "__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.71)" in (raiz / "README.md").read_text(encoding="utf-8")
    assert "## [0.10.59]" in (raiz / "CHANGELOG.md").read_text(encoding="utf-8")
