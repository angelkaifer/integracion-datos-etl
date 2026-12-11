"""Pruebas de la fase 6 del rediseño: migración y previa de impacto.

Un flujo guardado con pasos antiguos se abre convertido con aviso, los
retirados quedan marcados pero ejecutables, la previa de impacto se
calcula sobre muestra etiquetada sin guardar ni ejecutar, y apilar
admite más de dos tablas en el lienzo.
"""

from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

VENTAS = b"nombre,canal,importe\n Ana ,web,10\nBruno,tienda,20\nCarmen,web,30\n"


def _cliente(tmp_path) -> TestClient:
    """Cliente de prueba con base temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        Cliente HTTP de la aplicación.
    """
    return TestClient(crear_app(Servicio(crear_repositorio(f"sqlite:///{tmp_path}/e.db"))))


def _proyecto_con_ventas(cliente: TestClient) -> tuple[str, str]:
    """Proyecto con ventas.csv subido; devuelve (proyecto, nodo fuente).

    Args:
        cliente: cliente HTTP de la aplicación.

    Returns:
        Par (id de proyecto, id del nodo fuente en el lienzo).
    """
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Fase 6"}).json()
    pid = proyecto["id"]
    cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={"archivo": ("ventas.csv", VENTAS, "text/csv")},
    )
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    return pid, fuente["id"]


def _guardar(cliente: TestClient, pid: str, nodos: list, conexiones: list) -> dict:
    """Guarda el lienzo y devuelve la respuesta.

    Args:
        cliente: cliente HTTP de la aplicación.
        pid: id del proyecto.
        nodos: nodos del lienzo.
        conexiones: conexiones del lienzo.

    Returns:
        Respuesta JSON del guardado.
    """
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/flujo", json={"nodos": nodos, "conexiones": conexiones}
    )
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def test_flujo_antiguo_se_abre_convertido_con_aviso(tmp_path):
    """Minusculas y eliminar por número: uno se convierte, otro se marca."""
    cliente = _cliente(tmp_path)
    pid, fuente_id = _proyecto_con_ventas(cliente)
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    nodos = flujo["nodos"] + [
        {
            "id": "n-minus",
            "tipo": "accion",
            "accion": "minusculas",
            "fuente_id": None,
            "nombre": "Minúsculas",
            "parametros": {"columna": "canal"},
            "x": 300,
            "y": 40,
        },
        {
            "id": "n-eliminar",
            "tipo": "accion",
            "accion": "eliminar_filas",
            "fuente_id": None,
            "nombre": "Eliminar filas",
            "parametros": {"filas": "2"},
            "x": 560,
            "y": 40,
        },
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente_id,
            "destino_id": "n-minus",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": "n-minus",
            "destino_id": "n-eliminar",
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    _guardar(cliente, pid, nodos, conexiones)
    abierto = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    por_id = {n["id"]: n for n in abierto["nodos"]}
    assert por_id["n-minus"]["accion"] == "mayusculas"
    assert por_id["n-minus"]["parametros"].get("modo") == "minusculas"
    assert por_id["n-minus"]["retirada"] is False
    assert por_id["n-eliminar"]["accion"] == "eliminar_filas"
    assert por_id["n-eliminar"]["retirada"] is True
    assert abierto["avisos_migracion"]
    assert any("retirado" in aviso for aviso in abierto["avisos_migracion"])


def test_previa_impacto_sobre_muestra_sin_guardar(tmp_path):
    """La previa cuenta sobre muestra y no crea el nodo ni ejecuta."""
    cliente = _cliente(tmp_path)
    pid, fuente_id = _proyecto_con_ventas(cliente)
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/nodos/previa-impacto",
        json={
            "accion": "filtrar",
            "parametros": {
                "condiciones": [
                    {
                        "columna": "canal",
                        "operador": "igual",
                        "valor": "web",
                        "comparar_con": "valor",
                    }
                ],
                "conjuncion": "todas",
            },
            "entradas": [fuente_id],
        },
    )
    assert respuesta.status_code == 200, respuesta.text
    previa = respuesta.json()
    assert previa["filas_antes"] == 3
    assert previa["filas_despues"] == 2
    assert previa["muestra"] is True
    assert previa["total_muestra"] == 3
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    assert all(n["tipo"] == "fuente" for n in flujo["nodos"])
    ejecucion = cliente.get(f"/api/proyectos/{pid}/ejecucion").json()
    assert ejecucion.get("ultima_ejecucion") in (None, {}) or not ejecucion.get("ultima_ejecucion")


def test_previa_impacto_sin_conectar_explica(tmp_path):
    """Sin entradas conectadas, la previa lo dice en llano."""
    cliente = _cliente(tmp_path)
    pid, _fuente_id = _proyecto_con_ventas(cliente)
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/nodos/previa-impacto",
        json={"accion": "filtrar", "parametros": {}, "entradas": []},
    )
    assert respuesta.status_code == 422
    assert "Conecta" in respuesta.json()["detail"]


def test_apilar_tres_tablas_en_el_lienzo(tmp_path):
    """Apilar admite tres entradas; el resultado suma las filas."""
    cliente = _cliente(tmp_path)
    pid, fuente_id = _proyecto_con_ventas(cliente)
    for nombre, persona in (("febrero.csv", b"Elena"), ("marzo.csv", b"Lucia")):
        cliente.post(
            f"/api/proyectos/{pid}/fuentes",
            files={"archivo": (nombre, VENTAS.replace(b"Ana", persona), "text/csv")},
        )
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    fuentes = [n["id"] for n in flujo["nodos"] if n["tipo"] == "fuente"]
    assert len(fuentes) == 3
    nodos = flujo["nodos"] + [
        {
            "id": "n-apilar",
            "tipo": "accion",
            "accion": "apilar",
            "fuente_id": None,
            "nombre": "Apilar tablas",
            "parametros": {},
            "x": 400,
            "y": 40,
        },
        {
            "id": "n-salida",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Todo el trimestre",
            "parametros": {},
            "x": 700,
            "y": 40,
        },
    ]
    conexiones = [
        {
            "id": f"c{i}",
            "origen_id": fid,
            "destino_id": "n-apilar",
            "salida": "correcta",
            "puerto": i,
        }
        for i, fid in enumerate(fuentes)
    ] + [
        {
            "id": "c-salida",
            "origen_id": "n-apilar",
            "destino_id": "n-salida",
            "salida": "correcta",
            "puerto": 0,
        }
    ]
    _guardar(cliente, pid, nodos, conexiones)
    vista = cliente.get(f"/api/proyectos/{pid}/nodos/n-apilar/vista-previa").json()
    assert vista["total"] == 9
