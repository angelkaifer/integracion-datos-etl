"""Pruebas del backend de la fase 3 del rediseño: panel inferior de datos.

Los tres endpoints (filas de fuente, vista previa de nodo y resultado de
salida) comparten contrato: nombre, origen, estado_datos, columnas con
con_aviso, filas y filas_panel de la página, totales de filas y de errores
tras buscar y generales, paginación, totales de columna y avisos_totales.
Buscar, solo_errores, ordenar y los totales se resuelven en servidor sobre
el conjunto completo de buenas y errores.
"""

import time

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.panel_datos import consultar_panel, preparar_resultado
from etlmaster.persistencia import crear_repositorio
from etlmaster.tipos import Columna
from fabricas import ejecutar_api

# Fase 4: el contrato estado_datos lleva valores reales. La fuente enseña
# sus datos en bruto; nodo y salida, el resultado guardado al ejecutar.
ESTADO_FUENTE = {
    "codigo": "actual",
    "etiqueta": "✓ Datos en bruto de la última carga",
    "ejecutado_en": None,
    "cambios_sin_ejecutar": False,
    "motivo": "",
}

# Una fila mala (Marcos: correo, importe y fecha), un vacío (Bruno), un
# decimal español con miles y una fecha española (Elena).
DATOS = (
    "nombre,correo,importe,fecha,activo\n"
    'Lucía,lucia@example.com,"45,99",2026-02-05,sí\n'
    "Marcos,juan@email,NO ES NUMERO,32/13/2026,no\n"
    "Ana,ana@example.com,10,2026-01-01,sí\n"
    "Bruno,bruno@example.com,,2025-12-31,no\n"
    'Elena,elena@example.com,"1.250,50",05/02/2026,no\n'
).encode()


@pytest.fixture()
def cliente(tmp_path):
    """Cliente HTTP con servicio real y base SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        TestClient listo para llamar a la API.
    """
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)))


@pytest.fixture()
def escenario(cliente):
    """Proyecto con la fuente de ejemplo subida.

    Args:
        cliente: cliente HTTP de la prueba.

    Returns:
        Par (id de proyecto, detalle de la fuente).
    """
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Panel"}).json()
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("datos.csv", DATOS, "text/csv")},
    )
    assert respuesta.status_code == 201, respuesta.text
    return proyecto["id"], respuesta.json()


def _url_fuente(pid, fuente):
    """URL del panel de la fuente del escenario."""
    return f"/api/proyectos/{pid}/fuentes/{fuente['id']}/filas"


def _guardar_flujo(cliente, pid, nodos_extra, conexiones):
    """Guarda el flujo con el nodo fuente ya creado más los nodos dados."""
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    fuente_nodo = flujo["nodos"][0]
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/flujo",
        json={"nodos": flujo["nodos"] + nodos_extra, "conexiones": conexiones},
    )
    assert respuesta.status_code == 200, respuesta.text
    return fuente_nodo


def _flujo_salida_directa(cliente, pid):
    """Flujo fuente → salida y devuelve (nodo fuente, salida listada)."""
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    fuente_nodo = flujo["nodos"][0]
    salida = {
        "id": "nodo-salida",
        "tipo": "salida",
        "accion": None,
        "fuente_id": None,
        "nombre": "Datos tal cual",
        "parametros": {},
        "x": 40.0,
        "y": 400.0,
    }
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente_nodo["id"],
            "destino_id": "nodo-salida",
            "salida": "correcta",
            "puerto": 0,
        }
    ]
    _guardar_flujo(cliente, pid, [salida], conexiones)
    ejecutar_api(cliente, pid)
    listadas = cliente.get(f"/api/proyectos/{pid}/salidas").json()
    return fuente_nodo, listadas[0]


def _flujo_con_accion(cliente, pid, accion, parametros, nombre):
    """Flujo fuente → acción → salida; devuelve (nodo acción, salida)."""
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    fuente_nodo = flujo["nodos"][0]
    nodo_accion = {
        "id": "nodo-accion",
        "tipo": "accion",
        "accion": accion,
        "fuente_id": None,
        "nombre": nombre,
        "parametros": parametros,
        "x": 40.0,
        "y": 220.0,
    }
    salida = {
        "id": "nodo-salida",
        "tipo": "salida",
        "accion": None,
        "fuente_id": None,
        "nombre": "Resultado",
        "parametros": {},
        "x": 40.0,
        "y": 420.0,
    }
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente_nodo["id"],
            "destino_id": "nodo-accion",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": "nodo-accion",
            "destino_id": "nodo-salida",
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    _guardar_flujo(cliente, pid, [nodo_accion, salida], conexiones)
    ejecutar_api(cliente, pid)
    return nodo_accion, cliente.get(f"/api/proyectos/{pid}/salidas").json()[0]


# -- Fuente: contrato, error en bruto, con_aviso y motivo -------------------


def test_fuente_contrato_y_estado(cliente, escenario):
    """La fuente enseña todas las filas en bruto con su error marcado."""
    pid, fuente = escenario
    panel = cliente.get(_url_fuente(pid, fuente)).json()
    assert panel["nombre"] == "datos.csv"
    assert "en bruto" in panel["origen"] and "última carga" in panel["origen"]
    assert panel["estado_datos"] == ESTADO_FUENTE
    assert panel["total"] == 5
    assert panel["total_general"] == 5
    assert panel["total_filas_error"] == 1
    assert panel["total_filas_error_general"] == 1
    assert panel["desde"] == 0 and panel["mostrando"] == 5
    assert panel["pagina"] == 1 and panel["paginas"] == 1
    assert panel["totales"] is None and panel["avisos_totales"] == []
    # Retrocompatibilidad: filas como dicts de la página, en orden original.
    assert [fila["nombre"] for fila in panel["filas"]] == [
        "Lucía",
        "Marcos",
        "Ana",
        "Bruno",
        "Elena",
    ]
    assert panel["filas"][1]["importe"] == "NO ES NUMERO"
    numeros = [fila["numero"] for fila in panel["filas_panel"]]
    assert numeros == [1, 2, 3, 4, 5]
    marcos = panel["filas_panel"][1]
    assert marcos["es_error"] is True
    assert marcos["columnas_malas"] == ["correo", "importe", "fecha"]
    assert "«correo» no es un correo válido" in marcos["motivo"]
    assert "«importe» no es un número" in marcos["motivo"]
    assert "«fecha» no es una fecha válida" in marcos["motivo"]
    assert panel["filas_panel"][0]["es_error"] is False
    assert panel["filas_panel"][0]["motivo"] is None
    assert panel["filas_panel"][0]["columnas_malas"] == []
    con_aviso = {c["nombre"]: c["con_aviso"] for c in panel["columnas"]}
    assert con_aviso == {
        "nombre": False,
        "correo": True,
        "importe": True,
        "fecha": True,
        "activo": False,
    }
    assert panel["filas_error"][0]["fila"]["nombre"] == "Marcos"


def test_fuente_buscar_sin_acentos_y_representaciones(cliente, escenario):
    """Buscar ignora acentos y mayúsculas y mira la forma visible."""
    pid, fuente = escenario
    url = _url_fuente(pid, fuente)
    for texto, esperado in (
        ("lucia", 1),
        ("LUCÍA", 1),
        ("05/02/2026", 2),  # fecha ISO y fecha española del mismo día
        ("2026-02-05", 2),
        ("45,99", 1),
        ("45.99", 1),  # decimal con coma buscado con punto
        ("1250,50", 1),  # miles con punto buscado sin ellos
        ("sí", 2),
        ("no existe esto", 0),
    ):
        panel = cliente.get(url, params={"buscar": texto}).json()
        assert panel["total"] == esperado, texto
        assert panel["total_general"] == 5
    panel = cliente.get(url, params={"buscar": "elena"}).json()
    assert panel["filas_panel"][0]["numero"] == 5  # número estable al filtrar
    assert panel["total_filas_error"] == 0
    assert panel["total_filas_error_general"] == 1
    # con_aviso es del conjunto general, aunque la búsqueda oculte el error.
    assert {c["nombre"]: c["con_aviso"] for c in panel["columnas"]}["importe"] is True


def test_fuente_solo_errores_despues_de_buscar(cliente, escenario):
    """Solo_errores filtra después de buscar; los totales lo reflejan."""
    pid, fuente = escenario
    url = _url_fuente(pid, fuente)
    panel = cliente.get(url, params={"solo_errores": "true"}).json()
    assert panel["total"] == 1
    assert panel["total_filas_error"] == 1
    assert panel["filas_panel"][0]["valores"]["nombre"] == "Marcos"
    panel = cliente.get(url, params={"buscar": "ana", "solo_errores": "true"}).json()
    assert panel["total"] == 0
    assert panel["total_filas_error"] == 0
    assert panel["total_filas_error_general"] == 1
    assert panel["pagina"] == 1 and panel["paginas"] == 1 and panel["desde"] == 0


def test_fuente_ordenar_tidado_con_vacios_al_final(cliente, escenario):
    """Ordenar es tipado, estable por número y con vacíos siempre al final."""
    pid, fuente = escenario
    url = _url_fuente(pid, fuente)

    def nombres(**params):
        panel = cliente.get(url, params=params).json()
        return [fila["valores"]["nombre"] for fila in panel["filas_panel"]]

    # Importe: números como número, el texto de error después y el vacío
    # al final en ascendente y en descendente.
    assert nombres(ordenar="importe") == ["Ana", "Lucía", "Elena", "Marcos", "Bruno"]
    assert nombres(ordenar="importe", direccion="desc") == [
        "Elena",
        "Lucía",
        "Ana",
        "Marcos",
        "Bruno",
    ]
    # Fecha ISO y española como fecha; a igualdad, número ascendente también
    # en descendente; la fecha imposible va después.
    assert nombres(ordenar="fecha") == ["Bruno", "Ana", "Lucía", "Elena", "Marcos"]
    assert nombres(ordenar="fecha", direccion="desc") == [
        "Lucía",
        "Elena",
        "Ana",
        "Bruno",
        "Marcos",
    ]
    # Sí/no como booleano y texto sin acentos.
    assert nombres(ordenar="activo") == ["Marcos", "Bruno", "Elena", "Lucía", "Ana"]
    assert nombres(ordenar="activo", direccion="desc") == [
        "Lucía",
        "Ana",
        "Marcos",
        "Bruno",
        "Elena",
    ]
    assert nombres(ordenar="nombre") == ["Ana", "Bruno", "Elena", "Lucía", "Marcos"]
    panel = cliente.get(url, params={"ordenar": "importe", "direccion": "desc"}).json()
    assert [fila["numero"] for fila in panel["filas_panel"]] == [5, 1, 3, 2, 4]


def test_fuente_paginacion_y_desde_pasado(cliente, escenario):
    """Páginas coherentes; desde pasado del final devuelve la última."""
    pid, fuente = escenario
    url = _url_fuente(pid, fuente)
    panel = cliente.get(url, params={"limite": 2, "desde": 2}).json()
    assert (panel["pagina"], panel["paginas"], panel["mostrando"]) == (2, 3, 2)
    assert [fila["numero"] for fila in panel["filas_panel"]] == [3, 4]
    panel = cliente.get(url, params={"limite": 2, "desde": 99}).json()
    assert panel["desde"] == 4
    assert (panel["pagina"], panel["paginas"], panel["mostrando"]) == (3, 3, 1)
    assert panel["filas_panel"][0]["numero"] == 5
    panel = cliente.get(url, params={"buscar": "nadie", "desde": 40}).json()
    assert panel["total"] == 0 and panel["desde"] == 0 and panel["mostrando"] == 0


def test_fuente_totales_cuenta_suma_media(cliente, escenario):
    """Totales en servidor sobre el conjunto filtrado, no solo la página."""
    pid, fuente = escenario
    url = _url_fuente(pid, fuente)
    panel = cliente.get(url, params={"columna_total": "importe", "limite": 1}).json()
    assert panel["totales"]["columna"] == "importe"
    assert panel["totales"]["cuenta"] == 4  # no vacíos, incluido el texto malo
    # Con un valor que no es número no hay suma parcial: bloquea sin cifra.
    assert panel["totales"]["suma"] is None
    assert panel["totales"]["media"] is None
    assert any(
        "No se ha calculado la suma ni la media" in aviso for aviso in panel["avisos_totales"]
    )
    panel = cliente.get(url, params={"buscar": "example.com", "columna_total": "importe"}).json()
    assert panel["totales"]["cuenta"] == 3
    assert panel["totales"]["suma"] == pytest.approx(1306.49)
    panel = cliente.get(url, params={"solo_errores": "true", "columna_total": "importe"}).json()
    assert panel["totales"] == {
        "columna": "importe",
        "cuenta": 1,
        "suma": None,
        "media": None,
    }
    panel = cliente.get(url, params={"columna_total": "nombre"}).json()
    assert panel["totales"]["cuenta"] == 5
    assert panel["totales"]["suma"] is None and panel["totales"]["media"] is None


def test_totales_enormes_no_dan_500(cliente, escenario):
    """Una suma que desborda float va a None con aviso llano, nunca 500."""
    pid, _fuente = escenario
    contenido = b"importe\n1e308\n1e308\n5\n"
    fuente = cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={"archivo": ("enorme.csv", contenido, "text/csv")},
    ).json()
    respuesta = cliente.get(_url_fuente(pid, fuente), params={"columna_total": "importe"})
    assert respuesta.status_code == 200, respuesta.text
    panel = respuesta.json()
    assert panel["totales"]["cuenta"] == 3
    assert panel["totales"]["suma"] is None
    assert panel["totales"]["media"] is None
    assert panel["avisos_totales"] and "demasiado grandes" in panel["avisos_totales"][0]


def test_buscar_ordenar_totales_y_pagina_a_la_vez(cliente, escenario):
    """La consulta completa se resuelve junta en el servidor."""
    pid, fuente = escenario
    panel = cliente.get(
        _url_fuente(pid, fuente),
        params={
            "buscar": "example.com",
            "ordenar": "importe",
            "direccion": "desc",
            "limite": 2,
            "columna_total": "importe",
        },
    ).json()
    assert panel["total"] == 4
    assert [fila["valores"]["nombre"] for fila in panel["filas_panel"]] == ["Elena", "Lucía"]
    assert panel["totales"]["suma"] == pytest.approx(1306.49)


# -- Nodo -------------------------------------------------------------------


def test_nodo_fuente_buenas_y_errores_juntos(cliente, escenario):
    """El nodo fuente particiona: buenas 1..N y el error a continuación."""
    pid, _fuente = escenario
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    nodo = flujo["nodos"][0]
    ejecutar_api(cliente, pid)
    panel = cliente.get(f"/api/proyectos/{pid}/nodos/{nodo['id']}/vista-previa").json()
    assert panel["nombre"] == "datos.csv"
    assert "en bruto" in panel["origen"]
    assert panel["estado_datos"]["codigo"] == "actual"
    assert panel["estado_datos"]["ejecutado_en"] is not None
    assert panel["estado_datos"]["cambios_sin_ejecutar"] is False
    assert panel["total"] == 5 and panel["total_general"] == 5
    assert panel["total_filas_error"] == 1
    assert [fila["numero"] for fila in panel["filas_panel"]] == [1, 2, 3, 4, 5]
    assert panel["filas_panel"][-1]["valores"]["nombre"] == "Marcos"
    assert panel["filas_panel"][-1]["es_error"] is True
    assert panel["filas_panel"][-1]["columnas_malas"] == ["correo", "importe", "fecha"]
    assert panel["filas_panel"][-1]["motivo"]
    # Retrocompatibilidad del nodo.
    assert panel["mostrando"] == 5
    assert panel["filas_error"][0]["fila"]["nombre"] == "Marcos"
    assert "avisos" in panel and "descartadas" in panel
    assert "sugerencias" in panel and "correcciones" in panel
    panel = cliente.get(
        f"/api/proyectos/{pid}/nodos/{nodo['id']}/vista-previa",
        params={"limite": 2, "desde": 99},
    ).json()
    assert panel["desde"] == 4 and panel["pagina"] == 3 and panel["mostrando"] == 1


def test_nodo_accion_errores_previos_solo_en_aviso(cliente, escenario):
    """Tras una acción, el error de la fuente no llega: solo se avisa."""
    pid, _fuente = escenario
    accion, _salida = _flujo_con_accion(
        cliente, pid, "recortar_espacios", {"columna": "todas"}, "Recortar"
    )
    url = f"/api/proyectos/{pid}/nodos/{accion['id']}/vista-previa"
    panel = cliente.get(url).json()
    assert panel["nombre"] == "Recortar"
    assert "Después de «datos.csv»" in panel["origen"]
    assert "Limpiar espacios" in panel["origen"]
    assert panel["total"] == 4 and panel["total_general"] == 4
    assert panel["total_filas_error"] == 0
    assert panel["total_filas_error_general"] == 0
    assert any("pasado hasta aquí" in aviso for aviso in panel["avisos"])
    panel = cliente.get(url, params={"buscar": "marcos", "solo_errores": "true"}).json()
    assert panel["total"] == 0 and panel["total_filas_error"] == 0


def test_nodo_con_errores_propios(cliente):
    """Cambiar el tipo aparta filas propias: el panel las enseña juntas."""
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Tipos"}).json()
    pid = proyecto["id"]
    contenido = (
        'nombre,importe\nLucía,"45,99"\nMarcos,NO ES NUMERO\nAna,10\nBruno,OTRO\nElena,PEOR\n'
    ).encode()
    cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={"archivo": ("importes.csv", contenido, "text/csv")},
    )
    accion, salida = _flujo_con_accion(
        cliente,
        pid,
        "cambiar_tipo",
        {"columna": "importe", "tipo_nuevo": "numero"},
        "Importe a número",
    )
    url = f"/api/proyectos/{pid}/nodos/{accion['id']}/vista-previa"
    panel = cliente.get(url, params={"columna_total": "importe"}).json()
    assert panel["total"] == 5
    assert panel["total_filas_error"] == 3
    assert [fila["numero"] for fila in panel["filas_panel"] if fila["es_error"]] == [3, 4, 5]
    assert panel["totales"]["cuenta"] == 5
    # Tres valores que no son número: suma y media bloqueadas sin cifra.
    assert panel["totales"]["suma"] is None
    assert panel["totales"]["media"] is None
    assert any(
        "No se ha calculado la suma ni la media" in aviso for aviso in panel["avisos_totales"]
    )
    panel = cliente.get(url, params={"buscar": "lucia", "solo_errores": "true"}).json()
    assert panel["total"] == 0 and panel["total_filas_error"] == 0
    assert panel["total_filas_error_general"] == 3
    # La salida hereda esos errores propios del predecesor.
    panel_salida = cliente.get(f"/api/proyectos/{pid}/salidas/{salida['id']}").json()
    assert panel_salida["total"] == 5
    assert panel_salida["total_filas_error"] == 3
    assert "viene de «Importe a número»" in panel_salida["origen"]


# -- Salida -----------------------------------------------------------------


def test_salida_directa_hereda_errores(cliente, escenario):
    """La salida de la fuente enseña buenas y el error heredado."""
    pid, _fuente = escenario
    _nodo, salida = _flujo_salida_directa(cliente, pid)
    url = f"/api/proyectos/{pid}/salidas/{salida['id']}"
    panel = cliente.get(url).json()
    assert panel["nombre"] == "Datos tal cual"
    assert "Resultado de la salida" in panel["origen"]
    assert "viene de «datos.csv»" in panel["origen"]
    assert panel["estado_datos"]["codigo"] == "actual"
    assert panel["estado_datos"]["ejecutado_en"] is not None
    assert panel["estado_datos"]["cambios_sin_ejecutar"] is False
    assert panel["total"] == 5 and panel["total_filas_error"] == 1
    assert panel["filas_panel"][-1]["valores"]["nombre"] == "Marcos"
    assert panel["filas_panel"][-1]["es_error"] is True
    # Buscar también encuentra la fila de error.
    panel = cliente.get(url, params={"buscar": "marcos"}).json()
    assert panel["total"] == 1 and panel["total_filas_error"] == 1
    panel = cliente.get(url, params={"solo_errores": "true", "ordenar": "nombre"}).json()
    assert panel["total"] == 1
    panel = cliente.get(url, params={"limite": 2, "desde": 99}).json()
    assert panel["desde"] == 4 and panel["mostrando"] == 1


def test_salida_avisa_errores_previos_no_visibles(cliente, escenario):
    """Si el error quedó aguas arriba, la salida lo avisa en llano."""
    pid, _fuente = escenario
    _accion, salida = _flujo_con_accion(
        cliente, pid, "recortar_espacios", {"columna": "todas"}, "Recortar"
    )
    panel = cliente.get(f"/api/proyectos/{pid}/salidas/{salida['id']}").json()
    assert panel["total"] == 4
    assert panel["total_filas_error"] == 0
    assert any("pasado hasta aquí" in aviso for aviso in panel["avisos"])


# -- Parámetros malos en lenguaje llano --------------------------------------


def test_parametros_malos_son_error_llano(cliente, escenario):
    """Columna o dirección malas: 400 llano; forma mala: 422 llano."""
    pid, fuente = escenario
    _nodo, salida = _flujo_salida_directa(cliente, pid)
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    urls = [
        _url_fuente(pid, fuente),
        f"/api/proyectos/{pid}/nodos/{flujo['nodos'][0]['id']}/vista-previa",
        f"/api/proyectos/{pid}/salidas/{salida['id']}",
    ]
    for url in urls:
        respuesta = cliente.get(url, params={"ordenar": "no_esta"})
        assert respuesta.status_code == 400, respuesta.text
        assert "no está en estos datos" in respuesta.json()["detail"]
        respuesta = cliente.get(url, params={"direccion": "de_lado"})
        assert respuesta.status_code == 400, respuesta.text
        assert "ascendente o descendente" in respuesta.json()["detail"]
        respuesta = cliente.get(url, params={"columna_total": "no_esta"})
        assert respuesta.status_code == 400, respuesta.text
        assert "totales" in respuesta.json()["detail"]
        for params in ({"limite": 0}, {"desde": -1}, {"solo_errores": "quizas"}):
            respuesta = cliente.get(url, params=params)
            assert respuesta.status_code == 422, respuesta.text
            assert respuesta.json()["detail"]


# -- Valores JSON tipados y módulo puro ---------------------------------------


def test_fuente_json_bool_y_decimal(cliente):
    """Booleanos y decimales JSON se buscan y ordenan por su forma visible."""
    proyecto = cliente.post("/api/proyectos", json={"nombre": "JSON"}).json()
    pid = proyecto["id"]
    contenido = (
        '[{"nombre": "Lucía", "importe": 45.99, "activo": true,'
        ' "fecha": "2026-02-05"},'
        ' {"nombre": "Ana", "importe": 10, "activo": false,'
        ' "fecha": "2026-01-01"}]'
    ).encode()
    fuente = cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={"archivo": ("datos.json", contenido, "application/json")},
    ).json()
    url = _url_fuente(pid, fuente)
    for texto in ("sí", "45,99", "05/02/2026"):
        assert cliente.get(url, params={"buscar": texto}).json()["total"] == 1, texto
    panel = cliente.get(url, params={"ordenar": "activo"}).json()
    assert [fila["valores"]["nombre"] for fila in panel["filas_panel"]] == ["Ana", "Lucía"]
    panel = cliente.get(url, params={"columna_total": "importe"}).json()
    assert panel["totales"]["suma"] == pytest.approx(55.99)


def test_panel_puro_errores_y_totales():
    """El módulo puro valida parámetros y suma con Decimal exacto."""
    columnas = (Columna("importe", "numero"),)
    datos = preparar_resultado(
        columnas,
        [{"importe": "0,1"}, {"importe": "0,2"}],
        [({"importe": "mal"}, ("importe",), "«importe» no es un número.")],
    )
    panel = consultar_panel(datos, limite=10, columna_total="importe")
    # La fila de error «mal» bloquea la suma: sin cifra parcial.
    assert panel["totales"]["suma"] is None
    assert panel["totales"]["media"] is None
    assert panel["totales"]["cuenta"] == 3
    assert any(
        "No se ha calculado la suma ni la media" in aviso for aviso in panel["avisos_totales"]
    )
    # Sin la fila mala, la suma con Decimal exacto es 0,1 + 0,2 = 0,3.
    assert panel["filas_panel"][-1]["numero"] == 3
    limpios = preparar_resultado(columnas, [{"importe": "0,1"}, {"importe": "0,2"}], [])
    panel = consultar_panel(limpios, limite=10, columna_total="importe")
    assert panel["totales"]["suma"] == pytest.approx(0.3)
    with pytest.raises(ValueError, match="ascendente o descendente"):
        consultar_panel(datos, limite=10, direccion="de_lado")
    with pytest.raises(ValueError, match="no está en estos datos"):
        consultar_panel(datos, limite=10, ordenar="otra")
    with pytest.raises(ValueError, match="al menos 1"):
        consultar_panel(datos, limite=0)


# -- Rendimiento con 100.000 filas --------------------------------------------


def test_rendimiento_100k_con_cache(cliente):
    """100.000 filas: tras cargar el proyecto, consultar va en centésimas.

    La cota es generosa a propósito (no un assert frágil de tiempo); las
    cifras finas se miden aparte. Lo que se fija aquí es que buscar,
    ordenar, totales y página sobre lo ya preparado no re-leen ni
    re-preparan el conjunto entero en cada petición.
    """
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Grande"}).json()
    pid = proyecto["id"]
    lineas = ["nombre,importe,fecha"]
    lineas += [f"Persona {i},{i % 1000}.50,2026-01-{(i % 28) + 1:02d}" for i in range(100_000)]
    contenido = ("\n".join(lineas) + "\n").encode()
    fuente = cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={"archivo": ("grande.csv", contenido, "text/csv")},
    ).json()
    # La interfaz ya cargó el proyecto antes de pedir los datos.
    cliente.get(f"/api/proyectos/{pid}")
    url = _url_fuente(pid, fuente)
    consultas = [
        {"limite": 50, "desde": 99_950},
        {"buscar": "persona 99999"},
        {"ordenar": "importe", "direccion": "desc", "limite": 50},
        {"columna_total": "importe", "limite": 50},
        {"buscar": "persona 99", "ordenar": "fecha", "columna_total": "importe"},
    ]
    for params in consultas:
        cliente.get(url, params=params)  # primera: calienta lo que falte
        inicio = time.perf_counter()
        respuesta = cliente.get(url, params=params)
        duracion = time.perf_counter() - inicio
        assert respuesta.status_code == 200, respuesta.text
        assert duracion < 2, (params, duracion)
    panel = cliente.get(url, params={"columna_total": "importe"}).json()
    assert panel["total"] == 100_000
    assert panel["totales"]["cuenta"] == 100_000
    esperado = sum((i % 1000) + 0.5 for i in range(100_000))
    assert panel["totales"]["suma"] == pytest.approx(esperado)
