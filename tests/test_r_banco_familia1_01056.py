"""R lenguaje del banco, familia 1 (0.10.56, punto 15 del testeo 3).

Descriptivos, frecuencias/proporciones, comparación con tamaño del
efecto y tabla de contingencia (chi-cuadrado/Fisher con supuestos en
llano y semilla visible), con código R visible y editable donde
aplica: tocar marca la pieza, deshacer/volver al generado siempre
disponibles, el código tocado solo corre al pulsar ejecutar y por el
control estricto (entra una tabla, sale una tabla/resultado, sin
archivos, red ni sistema), con la frontera declarada sin prometer
aislamiento absoluto. Sin R: descriptivos calculan, lo que contrasta
queda en espera en ámbar y el dashboard funciona perfecto.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.banco import (
    CATALOGO_PIEZAS,
    aptitud_dashboard,
    codigo_r_generado,
    codigo_r_pieza,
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

CSV = (
    b"canal,pago,importe\n"
    b"Tienda,tarjeta,30\nTienda,efectivo,32\nTienda,tarjeta,34\n"
    b"Online,tarjeta,40\nOnline,tarjeta,\nOnline,efectivo,36\n"
    b"Online,tarjeta,44\n,tarjeta,10\n"
)

TABLA = Tabla(
    (Columna("canal", "texto"), Columna("pago", "texto"), Columna("importe", "numero")),
    [
        {"canal": "Tienda", "pago": "tarjeta", "importe": 30},
        {"canal": "Tienda", "pago": "efectivo", "importe": 32},
        {"canal": "Online", "pago": "tarjeta", "importe": 40},
        {"canal": "Online", "pago": "tarjeta", "importe": None},
        {"canal": "Online", "pago": "", "importe": 36},
        {"canal": "", "pago": "efectivo", "importe": 10},
    ],
)


class MotorSinR:
    def estado(self):
        return {"disponible": False, "estado": "no_encontrado"}

    def comparar_grupos(self, *args):
        raise ValueError(
            "R no encontrado en este equipo, así que esta pieza no se puede contrastar."
        )

    def contingencia(self, *args):
        raise ValueError(
            "R no encontrado en este equipo, así que esta pieza no se puede contrastar."
        )

    def ejecutar_codigo_banco(self, tabla, codigo, semilla):
        validar_codigo_r_editado(codigo)
        raise ValueError(
            "R no encontrado en este equipo, así que el código tocado no se puede ejecutar."
        )


class MotorSimulado:
    """R de mentira: contraste fijo y código tocado validado de verdad."""

    def __init__(self) -> None:
        self.llamadas_contingencia: list[tuple] = []
        self.llamadas_codigo: list[tuple] = []

    def estado(self):
        return {"disponible": True, "estado": "listo"}

    def comparar_grupos(self, *args):
        return {
            "intervalo_min": 1.0,
            "intervalo_max": 9.0,
            "p_valor": 0.03,
            "p_valor_mann_whitney": 0.05,
            "shapiro_a": 0.5,
            "shapiro_b": 0.4,
        }

    def contingencia(self, tabla, col_filas, col_columnas, metodo, simular, semilla):
        self.llamadas_contingencia.append((metodo, simular, semilla))
        return {"p_valor": 0.21}

    def ejecutar_codigo_banco(self, tabla, codigo, semilla):
        validar_codigo_r_editado(codigo)
        self.llamadas_codigo.append((codigo, semilla))
        if "falla_a_proposito" in codigo:
            raise ValueError(
                "Tu código R ha fallado en esta pieza: objeto "
                "«falla_a_proposito» no encontrado. Revisa el código, "
                "deshaz el cambio o vuelve al código generado; el resto "
                "del banco sigue igual."
            )
        return {
            "tabla": {
                "columnas": [
                    {"nombre": "canal", "tipo": "texto"},
                    {"nombre": "media", "tipo": "numero"},
                ],
                "filas": [{"canal": "Online", "media": 40}, {"canal": "Tienda", "media": 32}],
            },
            "cifra": {"diferencia": 8},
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


def _guardar_familia1(servicio: Servicio, proyecto_id: str, salida_id: str) -> dict:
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
            "id": "d1",
            "tipo": "descriptivos",
            "nombre": "Descriptivos importe",
            "parametros": {"columna_valor": "importe", "columna_grupo": "canal"},
            "x": 260,
            "y": 20,
        },
        {
            "id": "fr1",
            "tipo": "frecuencias",
            "nombre": "Frecuencias canal",
            "parametros": {"columna": "canal"},
            "x": 500,
            "y": 20,
        },
        {
            "id": "cmp1",
            "tipo": "comparar_grupos",
            "nombre": "Comparar grupos",
            "parametros": {
                "columna_grupo": "canal",
                "columna_valor": "importe",
                "grupo_a": "Tienda",
                "grupo_b": "Online",
                "semilla": "20261213",
            },
            "x": 260,
            "y": 190,
        },
        {
            "id": "ct1",
            "tipo": "contingencia",
            "nombre": "Canal por pago",
            "parametros": {
                "columna_filas": "canal",
                "columna_columnas": "pago",
                "metodo": "auto",
                "semilla": "20261213",
            },
            "x": 500,
            "y": 190,
        },
    ]
    cables = [
        {
            "id": f"k{i}",
            "origen_id": "e1",
            "destino_id": destino,
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        }
        for i, destino in enumerate(("d1", "fr1", "cmp1", "ct1"), start=1)
    ]
    return servicio.guardar_banco(proyecto_id, piezas, cables)


def _pieza(banco: dict, pieza_id: str) -> dict:
    return next(p for p in banco["piezas"] if p["id"] == pieza_id)


def test_catalogo_familia1_puertos_y_editable() -> None:
    por_id = {pieza["id"]: pieza for pieza in CATALOGO_PIEZAS}
    for tipo in ("descriptivos", "frecuencias", "contingencia"):
        assert por_id[tipo]["entradas"] == [{"puerto": "tabla", "tipo": "tabla", "multiple": False}]
        assert {s["tipo"] for s in por_id[tipo]["salidas"]} == {"tabla", "cifra"}
        assert por_id[tipo]["codigo_r_editable"] is True
    assert por_id["descriptivos"]["familia"] == "Descriptivos"
    assert por_id["comparar_grupos"]["familia"] == "Comparación de grupos"
    assert por_id["contingencia"]["familia"] == "Tablas de contingencia"
    assert por_id["contingencia"]["vivo"] is False


def test_descriptivos_sin_r_cuentas_reconciliadas() -> None:
    pieza = PiezaBanco(
        "d", "p", "descriptivos", "D", {"columna_valor": "importe", "columna_grupo": "canal"}
    )
    resultado = ejecutar_pieza(pieza, _entrada(), {"motor_r": None})
    assert resultado["filas_entrada"] == 6
    assert resultado["filas_usadas"] + resultado["ausentes"] == 6
    por_grupo = {f["grupo"]: f for f in resultado["tabla"]["filas"]}
    # Online: 40 y 36 usados, 1 ausente; media y mediana 38 a mano.
    assert por_grupo["Online"]["media"] == 38
    assert por_grupo["Online"]["ausentes"] == 1
    assert por_grupo["Tienda"]["media"] == 31
    assert por_grupo["sin valor"]["filas usadas"] == 1
    assert any("Se han usado 5 de 6" in aviso for aviso in resultado["avisos"])


def test_frecuencias_proporciones_y_ausentes() -> None:
    pieza = PiezaBanco("f", "p", "frecuencias", "F", {"columna": "canal"})
    resultado = ejecutar_pieza(pieza, _entrada(), {"motor_r": None})
    filas = resultado["tabla"]["filas"]
    assert filas[0] == {
        "canal": "Online",
        "filas": 3,
        "porcentaje": 60,
        "porcentaje del total": 50,
        "porcentaje acumulado": 60,
    }
    assert filas[-1]["canal"] == "sin valor"
    assert filas[-1]["porcentaje"] is None
    assert resultado["filas_usadas"] + resultado["ausentes"] == 6


def test_contingencia_sin_r_espera_ambar_y_apta_dashboard(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    banco = _guardar_familia1(servicio, proyecto_id, salida_id)
    # Descriptivos y frecuencias al día sin R; las caras esperan ejecutar.
    assert _pieza(banco, "d1")["estado"]["codigo"] == "al_dia"
    assert _pieza(banco, "fr1")["estado"]["codigo"] == "al_dia"
    assert _pieza(banco, "d1")["dashboard"]["apto"] is True
    banco = servicio.ejecutar_banco(proyecto_id)
    for pieza_id in ("cmp1", "ct1"):
        pieza = _pieza(banco, pieza_id)
        assert pieza["estado"]["espera_r"] is True
        assert pieza["estado"]["etiqueta"] == "En espera: falta R"
        assert pieza["dashboard"]["apto"] is True
        assert pieza["dashboard"]["sin_contraste_r"] is True
    inspeccion = servicio.inspeccionar_banco(proyecto_id, pieza_id="ct1")
    assert inspeccion["cifra"]["p_valor"] if "p_valor" in (inspeccion["cifra"] or {}) else True
    assert "p_valor" not in (inspeccion["cifra"] or {})
    assert inspeccion["cifra"]["cramer_v"] is not None
    assert inspeccion["semilla"] == 20261213
    assert any("independiente" in supuesto for supuesto in inspeccion["supuestos"])
    # Enviar a dashboard sin contraste: conteos sí, p inventado no.
    servicio.enviar_pieza_dashboard(proyecto_id, "ct1", "Canal por pago")


def test_contingencia_con_r_auto_fisher_y_semilla() -> None:
    motor = MotorSimulado()
    pieza = PiezaBanco(
        "ct",
        "p",
        "contingencia",
        "CT",
        {"columna_filas": "canal", "columna_columnas": "pago", "metodo": "auto", "semilla": "777"},
    )
    resultado = ejecutar_pieza(pieza, _entrada(), {"motor_r": motor})
    # Cruce 2x2 con esperado mínimo 0,5: automático elige Fisher exacto.
    assert motor.llamadas_contingencia == [("fisher", False, 777)]
    assert resultado["cifra"]["p_valor"] == 0.21
    assert resultado["semilla"] == 777
    assert any("Fisher" in supuesto for supuesto in resultado["supuestos"])


def test_comparar_tamano_efecto_sin_r() -> None:
    pieza = PiezaBanco(
        "c",
        "p",
        "comparar_grupos",
        "C",
        {
            "columna_grupo": "canal",
            "columna_valor": "importe",
            "grupo_a": "Tienda",
            "grupo_b": "Online",
        },
    )
    with pytest.raises(Exception) as error:
        ejecutar_pieza(pieza, _entrada(), {"motor_r": MotorSinR()})
    cifra = error.value.datos["cifra"]
    assert cifra["diferencia"] == 7
    assert cifra["diferencia_medianas"] == 7
    # d a mano: combinada sqrt(((2-1)*2 + (2-1)*8)/2) = sqrt(5); 7/sqrt(5).
    assert cifra["tamano_efecto_d"] == pytest.approx(7 / 5**0.5, abs=1e-9)
    assert cifra["tamano_efecto_g"] < cifra["tamano_efecto_d"]
    assert any("Tamaño del efecto" in s for s in error.value.datos["supuestos"])


def test_codigo_r_generado_contrato_y_tocado() -> None:
    pieza = PiezaBanco(
        "d", "p", "descriptivos", "D", {"columna_valor": "importe", "columna_grupo": "canal"}
    )
    generado = codigo_r_generado(pieza)
    assert "set.seed(20261213)" in generado
    assert "resultado <-" in generado
    assert 'datos[["importe"]]' in generado
    assert not es_codigo_tocado(pieza)
    assert es_vivo(pieza)
    tocada = PiezaBanco(
        "d",
        "p",
        "descriptivos",
        "D",
        {"columna_valor": "importe", "codigo_r_editado": "resultado <- datos"},
    )
    assert es_codigo_tocado(tocada)
    assert not es_vivo(tocada)  # nunca se ejecuta sola
    assert codigo_r_pieza(tocada) == "resultado <- datos"
    # Guardar el mismo texto generado deja de estar tocada.
    igual = PiezaBanco(
        "d",
        "p",
        "descriptivos",
        "D",
        {"columna_valor": "importe", "columna_grupo": "canal", "codigo_r_editado": generado},
    )
    assert not es_codigo_tocado(igual)


def test_codigo_tocado_solo_al_ejecutar_y_volver_al_generado(
    servicio: Servicio,
) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    banco = _guardar_familia1(servicio, proyecto_id, salida_id)
    piezas = [
        {k: p[k] for k in ("id", "tipo", "nombre", "parametros", "x", "y")} for p in banco["piezas"]
    ]
    for pieza in piezas:
        if pieza["id"] == "d1":
            pieza["parametros"] = {**pieza["parametros"], "codigo_r_editado": "resultado <- datos"}
    banco = servicio.guardar_banco(proyecto_id, piezas, banco["cables"])
    tocada = _pieza(banco, "d1")
    assert tocada["codigo_tocado"] is True
    # Al guardar no se ejecuta: queda desactualizada, no al día ni error.
    assert tocada["estado"]["codigo"] == "desactualizada"
    datos = servicio.codigo_r_banco(proyecto_id, "d1")
    assert datos["tocado"] is True and datos["editable"] is True
    assert datos["codigo"] == "resultado <- datos"
    assert "resultado <-" in datos["codigo_generado"]
    assert "caja de arena absoluta" in datos["limites"]
    # Ejecutar sin R: espera en ámbar aislada, el resto sigue al día.
    banco = servicio.ejecutar_banco(proyecto_id, "d1")
    assert _pieza(banco, "d1")["estado"]["espera_r"] is True
    assert _pieza(banco, "fr1")["estado"]["codigo"] == "al_dia"
    # Volver al código generado: viva y al día otra vez.
    piezas = [
        {k: p[k] for k in ("id", "tipo", "nombre", "parametros", "x", "y")} for p in banco["piezas"]
    ]
    for pieza in piezas:
        if pieza["id"] == "d1":
            pieza["parametros"] = {**pieza["parametros"], "codigo_r_editado": ""}
    banco = servicio.guardar_banco(proyecto_id, piezas, banco["cables"])
    assert _pieza(banco, "d1")["codigo_tocado"] is False
    assert _pieza(banco, "d1")["estado"]["codigo"] == "al_dia"


def test_codigo_tocado_con_r_y_error_aislado(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    banco = _guardar_familia1(servicio, proyecto_id, salida_id)
    piezas = [
        {k: p[k] for k in ("id", "tipo", "nombre", "parametros", "x", "y")} for p in banco["piezas"]
    ]
    for pieza in piezas:
        if pieza["id"] == "d1":
            pieza["parametros"] = {
                **pieza["parametros"],
                "semilla": "42",
                "codigo_r_editado": "resultado <- datos",
            }
    servicio.guardar_banco(proyecto_id, piezas, banco["cables"])
    motor = MotorSimulado()
    servicio.motor_r = motor
    banco = servicio.ejecutar_banco(proyecto_id, "d1")
    assert _pieza(banco, "d1")["estado"]["codigo"] == "al_dia"
    assert motor.llamadas_codigo == [("resultado <- datos", 42)]
    inspeccion = servicio.inspeccionar_banco(proyecto_id, pieza_id="d1")
    assert inspeccion["codigo_tocado"] is True
    assert inspeccion["filas_usadas"] is None  # no se inventa la cuenta
    assert inspeccion["dashboard"]["apto"] is True
    # Error de R en llano, aislado a la pieza.
    piezas = [
        {k: p[k] for k in ("id", "tipo", "nombre", "parametros", "x", "y")} for p in banco["piezas"]
    ]
    for pieza in piezas:
        if pieza["id"] == "d1":
            pieza["parametros"] = {
                **pieza["parametros"],
                "codigo_r_editado": "resultado <- falla_a_proposito",
            }
    servicio.guardar_banco(proyecto_id, piezas, banco["cables"])
    banco = servicio.ejecutar_banco(proyecto_id, "d1")
    assert _pieza(banco, "d1")["estado"]["codigo"] == "error"
    assert "ha fallado en esta pieza" in _pieza(banco, "d1")["estado"]["motivo"]
    assert _pieza(banco, "fr1")["estado"]["codigo"] == "al_dia"


@pytest.mark.parametrize(
    "codigo",
    [
        'system("ls")',
        'system2("ls")',
        'resultado <- read.csv("secreto.csv")',
        'write.csv(datos, "fuera.csv")',
        'download.file("https://ejemplo.invalid/x", "x")',
        'resultado <- url("https://ejemplo.invalid")',
        "library(utils); resultado <- datos",
        'eval(parse(text = "system(1)"))',
        'get("system")("ls")',
        'base::system("ls")',
        '`system`("ls")',
        "resultado <<- datos",
        'setwd("/tmp"); resultado <- datos',
        'socketConnection("ejemplo.invalid", 80)',
        'rm(system); system("ls")',
        'as.environment("package:base")',
        'getNamespace("base")$system("ls")',
    ],
)
def test_escape_codigo_editado_rechazado_sin_tumbar(codigo: str) -> None:
    with pytest.raises(ValueError) as error:
        validar_codigo_r_editado(codigo)
    assert "no se ha ejecutado" in str(error.value)
    # También por el motor real, antes de buscar R: nunca llega a correr.
    with pytest.raises(ValueError):
        MotorRscript().ejecutar_codigo_banco(TABLA, codigo, 20261213)


def test_codigo_normal_no_rechazado() -> None:
    validar_codigo_r_editado(
        'x <- "system"  # una cadena que dice system es inofensiva\n'
        'resultado <- aggregate(datos[["importe"]], '
        'by = list(datos[["canal"]]), FUN = function(v) mean(v, na.rm = TRUE))\n'
        'p <- stats::median(datos[["importe"]], na.rm = TRUE)'
    )


def test_guardar_codigo_demasiado_largo_rechaza(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    banco = _guardar_familia1(servicio, proyecto_id, salida_id)
    piezas = [
        {k: p[k] for k in ("id", "tipo", "nombre", "parametros", "x", "y")} for p in banco["piezas"]
    ]
    piezas[1]["parametros"] = {**piezas[1]["parametros"], "codigo_r_editado": "x" * 20_001}
    with pytest.raises(ValueError, match="código R tocado"):
        servicio.guardar_banco(proyecto_id, piezas, banco["cables"])


def test_aptitud_contingencia_y_descriptivos() -> None:
    pieza = PiezaBanco("ct", "p", "contingencia", "CT", {})
    resultado = {"tabla": {"filas": [{"a": 1}]}, "sin_contraste_r": True}
    assert aptitud_dashboard(pieza, "error", resultado)["apto"] is True
    assert aptitud_dashboard(pieza, "error", {"tabla": {"filas": []}})["apto"] is False


def test_interfaz_r_lenguaje_del_banco_y_editor() -> None:
    assert "pueden calcularse" not in INTERFAZ
    assert "Análisis con R" not in INTERFAZ
    assert "R, el lenguaje del banco" in INTERFAZ
    assert "R es el lenguaje del banco" in INTERFAZ
    for texto in (
        "Guardar código tocado",
        "Deshacer",
        "Volver al código generado",
        "Código R tocado",
        "Columna numérica a describir",
        "contar valores",
        "contingencia",
        "Semilla (para el valor p simulado)",
    ):
        assert texto in INTERFAZ
    assert 'id="banco-codigo-r"' in INTERFAZ
    assert "<textarea" in INTERFAZ.split('id="banco-codigo-r"')[0][-200:]


def test_version_01056_en_todo() -> None:
    raiz = Path(__file__).resolve().parent.parent
    assert 'version = "0.10.74"' in (raiz / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.74"' in (
        raiz / "src" / "etlmaster" / "__init__.py"
    ).read_text(encoding="utf-8")
    assert "## Estado (0.10.74)" in (raiz / "README.md").read_text(encoding="utf-8")
    assert "## [0.10.59]" in (raiz / "CHANGELOG.md").read_text(encoding="utf-8")
