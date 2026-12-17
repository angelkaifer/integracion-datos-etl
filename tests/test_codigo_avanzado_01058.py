"""Piezas avanzadas abiertas en ambos bancos (0.10.58).

Decisión de Angel: «Mi código R» en el banco de construcción y «Mi
código Python» (pandas) en Trabajo, con control estricto en ambos:
solo entra una tabla y sale una tabla, sin archivos, red ni sistema
operativo, ejecución aislada con límites de tiempo/memoria, error en
llano aislado al paso, cuentas reconciliadas y aviso de paso
avanzado. Tests de escape en ambos: leer archivos, red,
os/sys/subprocess, bucle infinito y memoria fallan sin tumbar la app.
La pieza R se prueba con motor simulado, sin R (ámbar) y con el R
real del sistema cuando está (en esta VM sí); en el PC de Angel
queda su R de Windows.
"""

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

import etlmaster.codigo_python as codigo_python
from etlmaster.aplicacion import Servicio
from etlmaster.banco import (
    CATALOGO_PIEZAS,
    aptitud_dashboard,
    codigo_r_pieza,
    configuracion_faltante,
    ejecutar_pieza,
    es_codigo_tocado,
    es_vivo,
    pieza_catalogo,
)
from etlmaster.codigo_python import (
    PLANTILLA_CODIGO_PYTHON,
    ejecutar_codigo_python,
    validar_codigo_python,
)
from etlmaster.dominio import CableBanco, PiezaBanco
from etlmaster.flujo import ejecutar_flujo
from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from etlmaster.persistencia import crear_repositorio
from etlmaster.r_externo import MotorRscript, validar_codigo_r_editado
from etlmaster.tipos import Columna, Tabla
from fabricas import conexion, nodo_accion, nodo_fuente, nodo_salida

AHORA = datetime(2026, 12, 13, 15, 0, tzinfo=UTC)
RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src" / "etlmaster" / "interfaz.html").read_text(encoding="utf-8")

TABLA = Tabla(
    (Columna("canal", "texto"), Columna("importe", "numero")),
    [
        {"canal": "Online", "importe": 40},
        {"canal": "Tienda", "importe": 30},
        {"canal": "Online", "importe": 50},
        {"canal": "Online", "importe": None},
    ],
)


class MotorSinR:
    def estado(self):
        return {"disponible": False, "estado": "no_encontrado"}

    def ejecutar_codigo_banco(self, tabla, codigo, semilla):
        validar_codigo_r_editado(codigo)
        raise ValueError(
            "R no encontrado en este equipo, así que el código tocado no se puede ejecutar."
        )


class MotorSimulado:
    """R de mentira: valida de verdad y devuelve tabla+cifra fijas."""

    def __init__(self) -> None:
        self.llamadas: list[tuple] = []

    def estado(self):
        return {"disponible": True, "estado": "listo"}

    def ejecutar_codigo_banco(self, tabla, codigo, semilla):
        validar_codigo_r_editado(codigo)
        self.llamadas.append((codigo, semilla))
        if "falla_a_proposito" in codigo:
            raise ValueError(
                "Tu código R ha fallado en esta pieza: objeto «falla_a_proposito» no encontrado."
            )
        return {
            "tabla": {
                "columnas": [
                    {"nombre": "canal", "tipo": "texto"},
                    {"nombre": "media", "tipo": "numero"},
                ],
                "filas": [
                    {"canal": "Online", "media": 45},
                    {"canal": "Tienda", "media": 30},
                ],
            },
            "cifra": {"diferencia": 15},
        }


@pytest.fixture
def servicio(tmp_path: Path):
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'prueba.db'}")
    yield Servicio(repo, reloj=lambda: AHORA, motor_r=MotorSinR())
    repo.cerrar()


def _entrada_banco(tabla: Tabla = TABLA) -> list[dict]:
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


# --- Catálogo y contrato -------------------------------------------------


def test_catalogo_ambos_bancos_avanzado() -> None:
    accion = accion_por_id("mi_codigo_python")
    assert accion["grupo"] == "Operaciones"
    assert accion["subgrupo"] == "Avanzado"
    assert accion["avanzado"] is True
    assert accion["num_entradas"] == 1
    assert accion["parametros"][0]["tipo"] == "codigo"
    assert accion["parametros"][0]["por_defecto"] == PLANTILLA_CODIGO_PYTHON
    menu = catalogo_menu()
    assert [len(g["acciones"]) for g in menu] == [15, 9, 34]

    pieza = pieza_catalogo("mi_codigo_r")
    assert pieza is not None
    assert pieza["familia"] == "Avanzado"
    assert pieza["avanzado"] is True
    assert pieza["vivo"] is False
    assert pieza["codigo_r_editable"] is True
    assert pieza["entradas"] == [{"puerto": "tabla", "tipo": "tabla", "multiple": False}]
    assert {s["tipo"] for s in pieza["salidas"]} == {"tabla", "cifra"}
    assert len(CATALOGO_PIEZAS) == 49  # 14 + palabras/ROC + 12 + 18 variantes + 3 comodines


def test_plantillas_validas_y_contrato_visible() -> None:
    validar_codigo_python(PLANTILLA_CODIGO_PYTHON)
    assert "datos" in PLANTILLA_CODIGO_PYTHON
    assert "resultado" in PLANTILLA_CODIGO_PYTHON
    pieza = PiezaBanco("p1", "x", "mi_codigo_r", "Mi código R", {})
    codigo = codigo_r_pieza(pieza)
    validar_codigo_r_editado(codigo)
    assert "Paso avanzado" in codigo
    assert "set.seed(20261213)" in codigo
    assert es_codigo_tocado(pieza) is True
    assert es_vivo(pieza) is False
    cables = [CableBanco("c1", "x", "p0", "p1", "tabla", "tabla")]
    assert configuracion_faltante(pieza, cables) is None
    assert configuracion_faltante(pieza, []) is not None


# --- Mi código Python: transformación y cuentas --------------------------


def test_python_transforma_con_cuentas_reconciliadas() -> None:
    resultado = ejecutar_accion(
        "mi_codigo_python",
        {
            "codigo": (
                'resultado = datos[datos["importe"] > 35].copy()\n'
                'resultado["con_iva"] = resultado["importe"] * 1.21\n'
                'print("listo")'
            )
        },
        [TABLA],
    )
    assert resultado.tabla.nombres() == ["canal", "importe", "con_iva"]
    assert len(resultado.tabla.filas) == 2
    assert resultado.descartadas == 2
    assert len(resultado.filas_error) == 0
    aviso = resultado.avisos[0]
    assert "Paso avanzado · Mi código Python" in aviso
    assert "entraron 4 filas y salieron 2 filas" in aviso
    assert "0 apartadas" in aviso
    assert "2 filas que entraron no salen" in aviso
    assert any("imprimió: listo" in a for a in resultado.avisos)


def test_python_entrada_convertida_por_tipo_y_contada() -> None:
    tabla = Tabla(
        (Columna("importe", "numero"),),
        [{"importe": "40.5"}, {"importe": "no es número"}, {"importe": None}],
    )
    resultado = ejecutar_accion(
        "mi_codigo_python",
        {"codigo": 'resultado = datos.assign(doble=datos["importe"] * 2)'},
        [tabla],
    )
    assert resultado.tabla.filas[0]["doble"] == 81.0
    assert resultado.tabla.filas[1]["importe"] is None
    assert any("1 valores no encajaban" in a for a in resultado.avisos)


def test_python_filas_inventadas_con_cuentas() -> None:
    resultado = ejecutar_accion(
        "mi_codigo_python",
        {"codigo": 'resultado = pd.DataFrame({"x": [1, 2, 3, 4, 5, 6]})'},
        [TABLA],
    )
    assert len(resultado.tabla.filas) == 6
    assert resultado.descartadas == 0
    assert "Salieron 2 filas más de las que entraron" in resultado.avisos[0]
    assert "tu código las ha creado" in resultado.avisos[0]


def test_python_agrupar_y_tipos_salida() -> None:
    salida = ejecutar_codigo_python(
        TABLA,
        'resultado = datos.groupby("canal", as_index=False)["importe"].mean()',
    )
    assert salida["aislamiento"] in ("bubblewrap", "proceso_separado")
    por_canal = {f["canal"]: f["importe"] for f in salida["tabla"].filas}
    assert por_canal == {"Online": 45.0, "Tienda": 30.0}
    tipos = {c.nombre: c.tipo for c in salida["tabla"].columnas}
    assert tipos == {"canal": "texto", "importe": "numero"}


@pytest.mark.parametrize(
    "codigo,esperado",
    [
        ("resultado = 42", "debe ser una tabla"),
        ("x = datos.copy()", "no deja ningún «resultado»"),
        ('resultado = datos.assign(x=[float("inf")] * len(datos))', "infinitos"),
        ('resultado = pd.DataFrame([[1, 2]], columns=["a", "a"])', "nombre repetido"),
        ("resultado = datos\n1 / 0", "ZeroDivisionError"),
        ("resultado = datos[", "no se entiende"),
    ],
)
def test_python_salida_no_tabla_y_error_llano(codigo: str, esperado: str) -> None:
    with pytest.raises(ValueError, match=esperado.replace("«", ".").replace("»", ".")):
        ejecutar_codigo_python(TABLA, codigo)
    # La app sigue igual: otro paso normal funciona después.
    bueno = ejecutar_accion("mi_codigo_python", {"codigo": "resultado = datos.copy()"}, [TABLA])
    assert len(bueno.tabla.filas) == 4


# --- Escape Python: validación estática -----------------------------------


@pytest.mark.parametrize(
    "codigo,nombrado",
    [
        ("import os\nresultado = datos", "os"),
        ("import sys\nresultado = datos", "sys"),
        ("import subprocess\nresultado = datos", "subprocess"),
        ("import socket\nresultado = datos", "socket"),
        ("from os import system\nresultado = datos", "os"),
        ("import pathlib\nresultado = datos", "pathlib"),
        ('open("/etc/passwd")\nresultado = datos', "open"),
        ('resultado = eval("datos")', "eval"),
        ('exec("resultado = datos")', "exec"),
        ("resultado = __import__('os')", "__import__"),
        ("x = getattr(datos, 'columns')\nresultado = datos", "getattr"),
        ('resultado = pd.read_csv("/etc/passwd")', "read_csv"),
        ('resultado = pd.read_html("http://example.com")', "read_html"),
        ('datos.to_csv("/tmp/x.csv")\nresultado = datos', "to_csv"),
        ("x = datos.__class__\nresultado = datos", "__class__"),
        ("x = datos._mgr\nresultado = datos", "_mgr"),
        ('x = "{0.__class__}".format(datos)\nresultado = datos', "formato"),
        ("resultado = datos.query('importe > 1')", "query"),
        ("import urllib.request\nresultado = datos", "urllib"),
        ("resultado = np.loadtxt('/etc/passwd')", "loadtxt"),
    ],
)
def test_escape_python_estatico_rechazado_nombrando(codigo: str, nombrado: str) -> None:
    with pytest.raises(ValueError) as error:
        validar_codigo_python(codigo)
    assert nombrado in str(error.value)
    assert "no se ha ejecutado" in str(error.value)
    assert "solo entra una tabla" in str(error.value)


def test_python_codigo_normal_no_rechazado() -> None:
    validar_codigo_python(
        "import math, re\n"
        "from datetime import date\n"
        "resultado = datos.copy()\n"
        'resultado["raiz"] = resultado["importe"].apply(\n'
        "    lambda v: math.sqrt(v) if v == v else v)\n"
        'resultado = resultado.rename(columns={"canal": "canal_venta"})\n'
        "lista = [1, 2]\nlista.remove(1)\n"
    )


# --- Escape Python: capas en ejecución ------------------------------------


def test_escape_python_archivo_y_red_en_ejecucion(tmp_path: Path) -> None:
    destino = tmp_path / "escape.xlsx"
    for codigo in (
        # numpy lee el archivo sin pasar por la lista de atributos:
        # lo frena el gancho de auditoría (y bubblewrap si está).
        'x = np.fromregex("/etc/passwd", "(.+)", [("a", "S50")])\n'
        "resultado = datos.assign(x=str(x))",
        f"w = pd.ExcelWriter({str(destino)!r})\nresultado = datos",
    ):
        with pytest.raises(ValueError):
            ejecutar_codigo_python(TABLA, codigo)
    assert not destino.exists()


def test_escape_python_sin_bubblewrap_auditoria_frena(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sin bubblewrap (Windows/macOS): auditoría + builtins recortados."""
    monkeypatch.setattr(codigo_python.shutil, "which", lambda _nombre: None)
    destino = tmp_path / "escape.xlsx"
    for codigo in (
        'x = np.fromregex("/etc/passwd", "(.+)", [("a", "S50")])\n'
        "resultado = datos.assign(x=str(x))",
        f"w = pd.ExcelWriter({str(destino)!r})\nresultado = datos",
    ):
        with pytest.raises(ValueError):
            ejecutar_codigo_python(TABLA, codigo)
    assert not destino.exists()
    salida = ejecutar_codigo_python(TABLA, "resultado = datos.copy()")
    assert salida["aislamiento"] == "proceso_separado"
    resultado = ejecutar_accion("mi_codigo_python", {"codigo": "resultado = datos.copy()"}, [TABLA])
    assert "no hay bubblewrap" in resultado.avisos[0] or "bubblewrap" in resultado.avisos[0]


def test_escape_python_bucle_infinito_timeout() -> None:
    with pytest.raises(ValueError, match="límite de tiempo|tardado más"):
        ejecutar_codigo_python(TABLA, "while True:\n    pass\nresultado = datos", tiempo_limite=3)
    bueno = ejecutar_codigo_python(TABLA, "resultado = datos.copy()")
    assert len(bueno["tabla"].filas) == 4


@pytest.mark.skipif(sys.platform == "win32", reason="RLIMIT_AS no existe en Windows")
def test_escape_python_memoria_limite() -> None:
    with pytest.raises(ValueError, match="memoria"):
        ejecutar_codigo_python(
            TABLA,
            "x = bytearray(600 * 1024 * 1024)\nresultado = datos",
            memoria_mb=512,
        )


def test_python_error_aislado_en_el_flujo() -> None:
    nodos = [
        nodo_fuente("n-fuente", "fuente-1", "ventas.csv"),
        nodo_accion("n-codigo", "mi_codigo_python", {"codigo": "resultado = datos\n1 / 0"}),
        nodo_accion("n-mayus", "mayusculas", {"columna": "canal"}),
        nodo_salida("n-salida", "salida"),
    ]
    conexiones = [
        conexion("c1", "n-fuente", "n-codigo"),
        conexion("c2", "n-fuente", "n-mayus"),
        conexion("c3", "n-mayus", "n-salida"),
    ]
    resultados = ejecutar_flujo(nodos, conexiones, {"fuente-1": TABLA})
    assert resultados["n-codigo"].estado == "error"
    assert "ZeroDivisionError" in resultados["n-codigo"].motivo
    assert resultados["n-salida"].estado == "completado"
    assert len(resultados["n-salida"].tabla.filas) == 4


def test_python_muestra_y_completa_coherentes(servicio: Servicio) -> None:
    proyecto = servicio.crear_proyecto("Ventas")
    filas = "\n".join(f"Online,{i}" for i in range(1, 151))
    servicio.subir_fuente(proyecto["id"], "ventas.csv", ("canal,importe\n" + filas + "\n").encode())
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    codigo = 'resultado = datos[datos["importe"] > 100].copy()'
    previa = servicio.previa_impacto(
        proyecto["id"],
        "mi_codigo_python",
        {"codigo": codigo},
        [fuente["id"]],
        tamano_muestra=100,
    )
    assert previa["muestra"] is True
    assert previa["filas_antes"] == 100
    assert previa["filas_despues"] == 0
    assert any("entraron 100 filas" in a for a in previa["avisos"])
    completa = ejecutar_accion(
        "mi_codigo_python",
        {"codigo": codigo},
        [
            Tabla(
                (Columna("canal", "texto"), Columna("importe", "numero")),
                [{"canal": "Online", "importe": i} for i in range(1, 151)],
            )
        ],
    )
    assert len(completa.tabla.filas) == 50
    assert "entraron 150 filas y salieron 50 filas" in completa.avisos[0]


# --- Mi código R: pieza propia --------------------------------------------


def test_mi_codigo_r_con_r_simulado_cuentas_y_dashboard() -> None:
    motor = MotorSimulado()
    pieza = PiezaBanco(
        "p1",
        "x",
        "mi_codigo_r",
        "Media por canal",
        {
            "codigo_r_editado": (
                'resultado <- aggregate(datos[["importe"]], '
                'by = list(datos[["canal"]]), FUN = mean)'
            ),
            "semilla": "777",
        },
    )
    resultado = ejecutar_pieza(pieza, _entrada_banco(), {"motor_r": motor})
    assert motor.llamadas[0][1] == 777
    assert resultado["filas_entrada"] == 4
    assert resultado["filas_salida"] == 2
    assert resultado["filas_usadas"] is None
    assert resultado["codigo_propio"] is True
    assert any("Paso avanzado · Mi código R" in a for a in resultado["avisos"])
    assert any("entraron 4 filas y salieron 2" in a for a in resultado["avisos"])
    assert aptitud_dashboard(pieza, "al_dia", resultado)["apto"] is True


def test_mi_codigo_r_sin_r_ambar_y_no_apto() -> None:
    pieza = PiezaBanco("p1", "x", "mi_codigo_r", "Mi código R", {})
    with pytest.raises(Exception) as error:
        ejecutar_pieza(pieza, _entrada_banco(), {"motor_r": MotorSinR()})
    datos = error.value.datos
    assert datos["espera_r"] is True
    assert datos["codigo_propio"] is True
    assert datos["filas_entrada"] == 4
    assert "R no encontrado" in str(error.value)
    aptitud = aptitud_dashboard(pieza, "error", datos, str(error.value))
    assert aptitud["apto"] is False


def test_mi_codigo_r_error_aislado() -> None:
    pieza = PiezaBanco(
        "p1",
        "x",
        "mi_codigo_r",
        "Mi código R",
        {"codigo_r_editado": "resultado <- falla_a_proposito"},
    )
    with pytest.raises(Exception) as error:
        ejecutar_pieza(pieza, _entrada_banco(), {"motor_r": MotorSimulado()})
    assert "falla_a_proposito" in str(error.value)
    assert error.value.datos["espera_r"] is False


@pytest.mark.parametrize(
    "codigo",
    [
        'resultado <- read.csv("/etc/passwd")',
        'system("ls")\nresultado <- datos',
        'resultado <- datos\nwrite.csv(resultado, "/tmp/x.csv")',
        "library(utils)\nresultado <- datos",
        'x <- socketConnection("example.com", 80)\nresultado <- datos',
        "resultado <- eval(parse(text = 'datos'))",
        "resultado <<- datos",
    ],
)
def test_escape_mi_codigo_r_rechazado(codigo: str) -> None:
    pieza = PiezaBanco("p1", "x", "mi_codigo_r", "Mi código R", {"codigo_r_editado": codigo})
    with pytest.raises(Exception) as error:
        ejecutar_pieza(pieza, _entrada_banco(), {"motor_r": MotorSimulado()})
    assert "no se ha ejecutado" in str(error.value)


@pytest.mark.skipif(sys.platform == "win32", reason="Rscript falso con guion sh")
def test_r_hijo_bucle_y_memoria_limites(tmp_path: Path) -> None:
    """Límites del hijo R con Rscript falso (sin R real en esta VM)."""
    falso = tmp_path / "Rscript"
    falso.write_text(
        '#!/bin/sh\nif grep -q BUCLE "$7" 2>/dev/null; then\n  sleep 30\nfi\nexit 0\n',
        encoding="utf-8",
    )
    falso.chmod(0o755)
    motor = MotorRscript(rscript_path=str(falso), datos_dir=tmp_path, tiempo_limite=2)
    with pytest.raises(ValueError, match="tardado demasiado"):
        motor.ejecutar_codigo_banco(TABLA, "# BUCLE\nresultado <- datos", 1)


@pytest.mark.skipif(MotorRscript().buscar_rscript() is None, reason="sin Rscript en este equipo")
def test_mi_codigo_r_real_y_escapes(tmp_path: Path) -> None:
    motor = MotorRscript(datos_dir=tmp_path)
    pieza = PiezaBanco(
        "p1",
        "x",
        "mi_codigo_r",
        "Media por canal",
        {
            "codigo_r_editado": (
                'resultado <- aggregate(datos[["importe"]], '
                'by = list(datos[["canal"]]), '
                "FUN = function(x) mean(x, na.rm = TRUE))"
            )
        },
    )
    resultado = ejecutar_pieza(pieza, _entrada_banco(), {"motor_r": motor})
    assert resultado["filas_entrada"] == 4
    assert resultado["filas_salida"] == 2
    medias = {f["Group.1"]: f["x"] for f in resultado["tabla"]["filas"]}
    assert medias == {"Online": 45, "Tienda": 30}
    # Escape en ejecución: lo frena la validación antes de R.
    for codigo in (
        'resultado <- read.csv("/etc/passwd")',
        'system("echo escape")\nresultado <- datos',
    ):
        with pytest.raises(ValueError, match="no se ha ejecutado"):
            motor.ejecutar_codigo_banco(TABLA, codigo, 1)


@pytest.mark.skipif(MotorRscript().buscar_rscript() is None, reason="sin Rscript en este equipo")
def test_mi_codigo_r_real_bucle_y_memoria(tmp_path: Path) -> None:
    motor = MotorRscript(datos_dir=tmp_path, tiempo_limite=3)
    with pytest.raises(ValueError, match="tardado demasiado"):
        motor.ejecutar_codigo_banco(TABLA, "while (TRUE) {}\nresultado <- datos", 1)
    with pytest.raises(ValueError):
        motor.ejecutar_codigo_banco(TABLA, "x <- numeric(400000000)\nresultado <- datos", 1)
    # La app sigue igual tras ambos fallos.
    salida = motor.ejecutar_codigo_banco(TABLA, "resultado <- datos", 1)
    assert len(salida["tabla"]["filas"]) == 4


def test_banco_servicio_mi_codigo_r_sin_r_y_codigo(servicio: Servicio) -> None:
    proyecto = servicio.crear_proyecto("Ventas")
    sufijo = proyecto["id"][:8]
    servicio.subir_fuente(
        proyecto["id"],
        "ventas.csv",
        b"canal,importe\nOnline,40\nTienda,30\nOnline,50\n",
    )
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
                "id": "c1",
                "origen_id": fuente["id"],
                "destino_id": f"salida-{sufijo}",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida_id = servicio.listar_salidas(proyecto["id"])[0]["id"]
    banco = servicio.guardar_banco(
        proyecto["id"],
        [
            {
                "id": "e1",
                "tipo": "elegir_tabla",
                "nombre": "ventas limpias",
                "parametros": {"salida_id": salida_id},
                "x": 20,
                "y": 20,
            },
            {
                "id": "r1",
                "tipo": "mi_codigo_r",
                "nombre": "Mi código R",
                "parametros": {"semilla": "20261213"},
                "x": 260,
                "y": 20,
            },
        ],
        [
            {
                "id": "k1",
                "origen_id": "e1",
                "destino_id": "r1",
                "puerto_origen": "tabla",
                "puerto_destino": "tabla",
            }
        ],
    )
    pieza = next(p for p in banco["piezas"] if p["id"] == "r1")
    assert pieza["codigo_propio"] is True
    assert pieza["avanzado"] is True
    # Sin ejecutar no corre: desactualizada, sin resultado inventado.
    assert pieza["estado"]["codigo"] == "desactualizada"
    codigo = servicio.codigo_r_banco(proyecto["id"], "r1")
    assert codigo["propio"] is True
    assert codigo["editable"] is True
    assert "Paso avanzado" in codigo["limites"]
    assert "Windows no hay bubblewrap" in codigo["limites"]
    banco = servicio.ejecutar_banco(proyecto["id"])
    pieza = next(p for p in banco["piezas"] if p["id"] == "r1")
    assert pieza["estado"]["espera_r"] is True
    assert pieza["estado"]["etiqueta"] == "En espera: falta R"
    assert pieza["dashboard"]["apto"] is False
    inspeccion = servicio.inspeccionar_banco(proyecto["id"], pieza_id="r1")
    assert inspeccion["codigo_propio"] is True
    assert inspeccion["filas_entrada"] == 3


# --- Interfaz y versión ----------------------------------------------------


def test_interfaz_piezas_avanzadas() -> None:
    assert "Probar mi código con la muestra" in INTERFAZ
    assert "tu código no se ejecuta al teclear" in INTERFAZ
    assert "Paso avanzado · código propio" in INTERFAZ
    assert "Mi código R · paso avanzado" in INTERFAZ
    assert "Guardar mi código R" in INTERFAZ
    assert "Volver a la plantilla" in INTERFAZ
    assert 'parametro.tipo === "codigo"' in INTERFAZ
    assert "aviso-avanzado" in INTERFAZ


def test_version_01058_en_todo() -> None:
    assert 'version = "0.11.100"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.100"' in (RAIZ / "src" / "etlmaster" / "__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado" not in (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "## [0.10.59]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
