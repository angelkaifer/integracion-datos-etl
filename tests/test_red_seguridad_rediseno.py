"""Red de seguridad del rediseño: flujos guardados con el catálogo actual.

Cada fixture de ``tests/fixtures/red_seguridad/`` es un flujo guardado
completo (fuentes con sus tablas en bruto, nodos, conexiones y resultado
esperado) que se ejecuta tal cual con ``ejecutar_flujo``, no acción a
acción. Los esperados están derivados a mano de datos pequeños y cada
fixture explica en su ``descripcion`` cómo se llega a ellos; no son
capturas opacas de la salida actual.

La red fija el comportamiento de las 35 acciones del catálogo en el
momento de la fase 0 del rediseño, incluidos los tres nodos que se
retirarán en la fase 6 (``eliminar_filas``, ``invertir`` y
``columna_por_ejemplos``). Cuando el catálogo cambie, el test de
cobertura exacta fallará a propósito: habrá que demostrar la equivalencia
o la migración de estos flujos guardados antes de actualizar la red.

Formato del esperado por nodo: columnas con tipo, filas buenas, filas de
error con sus columnas malas y motivo, avisos, descartadas y
errores_previos. Una salida por la rama correcta puede declarar
``{"igual_que": "<nodo>"}`` porque el flujo la pasa tal cual; el esperado
completo vive entonces en el nodo referenciado.
"""

import json
from pathlib import Path

import pytest

from etlmaster.dominio import Conexion, Nodo
from etlmaster.flujo import ejecutar_flujo
from etlmaster.nodos import catalogo_menu, migrar_accion
from etlmaster.tipos import Columna, Tabla

DIRECTORIO = Path(__file__).resolve().parent / "fixtures" / "red_seguridad"
ACCIONES_RETIRADAS = {"eliminar_filas", "invertir", "columna_por_ejemplos"}
FIXTURE_COMBINADO = "07-combinado-retirados.json"
CLAVES_FIXTURE = {
    "nombre",
    "descripcion",
    "proyecto_id",
    "fuentes",
    "nodos",
    "conexiones",
    "esperado",
}
CLAVES_ESPERADO = {"columnas", "filas", "filas_error", "avisos", "descartadas", "errores_previos"}


def _cargar_fixtures() -> list[tuple[str, dict]]:
    """Fixtures guardados, en orden de nombre de archivo."""
    rutas = sorted(DIRECTORIO.glob("*.json"))
    assert rutas, f"No hay fixtures en {DIRECTORIO}."
    return [(ruta.name, json.loads(ruta.read_text(encoding="utf-8"))) for ruta in rutas]


FIXTURES = _cargar_fixtures()


def _tabla(datos: dict) -> Tabla:
    """Tabla en bruto de una fuente del fixture."""
    columnas = tuple(Columna(c["nombre"], c["tipo"]) for c in datos["columnas"])
    return Tabla(columnas, datos["filas"])


def _ejecutar(datos: dict) -> dict:
    """Ejecuta el flujo guardado completo y devuelve resultados por nodo."""
    proyecto_id = datos["proyecto_id"]
    nodos = [
        Nodo(
            n["id"],
            proyecto_id,
            n["tipo"],
            n["accion"],
            n["fuente_id"],
            n["nombre"],
            n["parametros"],
            n["x"],
            n["y"],
        )
        for n in datos["nodos"]
    ]
    conexiones = [
        Conexion(c["id"], proyecto_id, c["origen_id"], c["destino_id"], c["salida"], c["puerto"])
        for c in datos["conexiones"]
    ]
    tablas = {fuente_id: _tabla(tabla) for fuente_id, tabla in datos["fuentes"].items()}
    return ejecutar_flujo(nodos, conexiones, tablas)


def _resultado_comparable(resultado) -> dict:
    """Resultado de un nodo en el mismo formato que el esperado del fixture."""
    return {
        "columnas": [{"nombre": c.nombre, "tipo": c.tipo} for c in resultado.columnas],
        "filas": list(resultado.tabla.filas),
        "filas_error": [
            {
                "fila": error.fila,
                "columnas_malas": list(error.columnas_malas),
                "motivo": error.motivo,
            }
            for error in resultado.filas_error
        ],
        "avisos": list(resultado.avisos),
        "descartadas": resultado.descartadas,
        "errores_previos": resultado.errores_previos,
    }


def _canonico(datos: dict) -> str:
    """JSON canónico: distingue true de 1 y 20 de 20.0, que == confunde."""
    return json.dumps(datos, ensure_ascii=False, sort_keys=True)


def _esperado_resuelto(datos: dict, nodo_id: str) -> dict:
    """Esperado completo de un nodo, resolviendo el «igual_que» de salidas."""
    esperado = datos["esperado"][nodo_id]
    if set(esperado) == {"igual_que"}:
        referenciado = datos["esperado"][esperado["igual_que"]]
        assert set(referenciado) == CLAVES_ESPERADO, (
            f"«igual_que» de {nodo_id} debe apuntar a un esperado completo."
        )
        return referenciado
    assert set(esperado) == CLAVES_ESPERADO, (
        f"El esperado de {nodo_id} debe traer {sorted(CLAVES_ESPERADO)}."
    )
    return esperado


@pytest.mark.parametrize(
    ("nombre_archivo", "datos"), FIXTURES, ids=[nombre for nombre, _ in FIXTURES]
)
def test_flujo_guardado_reproduce_el_esperado(nombre_archivo, datos):
    """Cada flujo guardado reproduce su esperado nodo a nodo."""
    assert set(datos) == CLAVES_FIXTURE
    assert datos["descripcion"].strip(), "Cada fixture explica su derivación."
    nodos_por_id = {n["id"]: n for n in datos["nodos"]}
    assert len(nodos_por_id) == len(datos["nodos"]), "Ids de nodo repetidos."
    # El esperado cubre todas las acciones y salidas; las fuentes solo
    # cuando su partición forma parte de lo que se fija.
    obligatorios = {n["id"] for n in datos["nodos"] if n["tipo"] != "fuente"}
    assert obligatorios <= set(datos["esperado"]) <= set(nodos_por_id)
    assert any(n["tipo"] == "salida" for n in datos["nodos"])

    resultados = _ejecutar(datos)
    assert set(resultados) == set(nodos_por_id)
    for nodo_id, resultado in resultados.items():
        # Un nodo sin conectar o con parámetros que no encajan produce una
        # tabla vacía con aviso: en la red eso sería un fixture roto, no un
        # resultado válido que fijar.
        for aviso in resultado.avisos:
            assert not aviso.startswith("Conecta este nodo"), (
                f"{nombre_archivo}: el nodo {nodo_id} quedó sin conectar."
            )
            assert "todavía no puede trabajar" not in aviso, (
                f"{nombre_archivo}: el nodo {nodo_id} no pudo trabajar: {aviso}"
            )
        if nodo_id not in datos["esperado"]:
            continue
        obtenido = _resultado_comparable(resultado)
        esperado = _esperado_resuelto(datos, nodo_id)
        assert _canonico(obtenido) == _canonico(esperado), (
            f"{nombre_archivo}, nodo {nodo_id}:\n"
            f"esperado: {json.dumps(esperado, ensure_ascii=False, indent=2)}\n"
            f"obtenido: {json.dumps(obtenido, ensure_ascii=False, indent=2)}"
        )


def test_cobertura_del_catalogo_tras_la_fase_6():
    """Menú de 40; los fixtures cubren el catálogo de 35 de la fase 0."""
    cubiertas = {
        n["accion"] for _, datos in FIXTURES for n in datos["nodos"] if n["tipo"] == "accion"
    }
    catalogo = {accion["id"] for grupo in catalogo_menu() for accion in grupo["acciones"]}
    assert len(catalogo) == 44
    assert len(cubiertas) == 35
    # Las retiradas ya no están en el menú, pero siguen en los flujos.
    assert ACCIONES_RETIRADAS.isdisjoint(catalogo)
    assert ACCIONES_RETIRADAS.issubset(cubiertas)


@pytest.mark.parametrize(
    ("nombre_archivo", "datos"), FIXTURES, ids=[nombre for nombre, _ in FIXTURES]
)
def test_flujo_migrado_reproduce_el_mismo_esperado(nombre_archivo, datos):
    """Equivalencia fase 6: migrar cada paso no cambia el resultado."""
    migrados = dict(datos)
    nodos = []
    for nodo in datos["nodos"]:
        nodo = dict(nodo)
        if nodo["tipo"] == "accion":
            accion, parametros, _aviso = migrar_accion(nodo["accion"], dict(nodo["parametros"]))
            nodo["accion"] = accion
            nodo["parametros"] = parametros
        nodos.append(nodo)
    migrados["nodos"] = nodos
    resultados = _ejecutar(migrados)
    for nodo_id, resultado in resultados.items():
        if nodo_id not in datos["esperado"]:
            continue
        obtenido = _resultado_comparable(resultado)
        esperado = _esperado_resuelto(datos, nodo_id)
        assert _canonico(obtenido) == _canonico(esperado), (
            f"{nombre_archivo} migrado, nodo {nodo_id}:\n"
            f"esperado: {json.dumps(esperado, ensure_ascii=False, indent=2)}\n"
            f"obtenido: {json.dumps(obtenido, ensure_ascii=False, indent=2)}"
        )


def test_combinado_con_los_tres_retirados_y_rama_de_error():
    """El combinado encadena los tres retirados y entrega su rama de error."""
    datos = dict(FIXTURES)[FIXTURE_COMBINADO]
    acciones = [n["accion"] for n in datos["nodos"] if n["tipo"] == "accion"]
    assert set(acciones) == ACCIONES_RETIRADAS
    assert any(c["salida"] == "error" for c in datos["conexiones"]), (
        "El combinado debe tener una rama conectada a una salida de error."
    )
    # La cadena correcta arrastra las dos filas apartadas por la fuente y la
    # rama de error las entrega tal cual: eso es lo que la migración de la
    # fase 6 tendrá que reproducir sin estos tres nodos.
    assert datos["esperado"]["n-ejemplos"]["errores_previos"] == 2
    assert len(datos["esperado"]["s-error"]["filas"]) == 2
