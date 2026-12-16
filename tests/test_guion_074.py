"""Regresiones del guion de pruebas ejecutado en la VM (0.7.4).

Fallos encontrados ejecutando el guion paso a paso: un nodo sin
configurar contaminaba salidas y dashboard, la etiqueta vacía del
gráfico salía en blanco, el total de filas en error de una salida no
contaba las apartadas aguas arriba y eliminar un informe borraba el
registro de sus copias congeladas.
"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.flujo import ejecutar_flujo
from etlmaster.persistencia import crear_repositorio
from fabricas import conexion, ejecutar_api, nodo_accion, nodo_fuente, nodo_salida, tabla_ventas


def test_nodo_sin_configurar_no_contamina_otras_ramas():
    """Un nodo roto avisa en su rama; la salida buena sigue calculando."""
    nodos = [
        nodo_fuente("n-fuente", "fuente-ventas", "ventas.csv"),
        nodo_accion("n-roto", "columna_por_ejemplos", {"nueva_columna": "x"}),
        nodo_salida("n-salida", "Ventas"),
    ]
    conexiones = [
        conexion("c1", "n-fuente", "n-roto"),
        conexion("c2", "n-fuente", "n-salida"),
    ]
    resultados = ejecutar_flujo(nodos, conexiones, {"fuente-ventas": tabla_ventas()})
    assert resultados["n-roto"].tabla.filas == ()
    assert "todavía no puede trabajar" in resultados["n-roto"].avisos[0]
    assert "ejemplos" in resultados["n-roto"].avisos[0]
    # La salida directa de la fuente conserva sus filas buenas.
    assert len(resultados["n-salida"].tabla.filas) == 4
    assert len(resultados["n-salida"].filas_error) == 1


@pytest.fixture()
def cliente(tmp_path):
    """Cliente HTTP con servicio real y base SQLite temporal."""
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)))


def _proyecto_con_salida(cliente):
    """Proyecto con ventas y salida directa; devuelve proyecto y salida."""
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Guion"}).json()
    datos = b"canal,importe\nweb,10\n,5\ntienda,NO ES NUMERO\n"
    cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("ventas.csv", datos, "text/csv")},
    )
    flujo = cliente.get(f"/api/proyectos/{proyecto['id']}/flujo").json()
    nodo_fuente_id = next(n["id"] for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida = {
        "id": "nodo-salida",
        "tipo": "salida",
        "accion": None,
        "fuente_id": None,
        "nombre": "Ventas",
        "parametros": {},
        "x": 40.0,
        "y": 460.0,
    }
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto['id']}/flujo",
        json={
            "nodos": flujo["nodos"] + [salida],
            "conexiones": [
                {
                    "id": "c1",
                    "origen_id": nodo_fuente_id,
                    "destino_id": "nodo-salida",
                    "salida": "correcta",
                    "puerto": 0,
                }
            ],
        },
    )
    assert respuesta.status_code == 200, respuesta.text
    ejecutar_api(cliente, proyecto["id"])
    salida_guardada = cliente.get(f"/api/proyectos/{proyecto['id']}/salidas").json()[0]
    return proyecto, salida_guardada


def test_salida_cuenta_filas_apartadas_aguas_arriba(cliente):
    """La salida no menciona las apartadas aguas arriba (0.9.4)."""
    proyecto, salida = _proyecto_con_salida(cliente)
    assert salida["num_filas"] == 2
    assert "total_filas_error" not in salida


def test_grafico_etiqueta_sin_valor_y_copias_conservadas(cliente):
    """Barra del grupo vacío etiquetada; borrar informe conserva copias."""
    proyecto, salida = _proyecto_con_salida(cliente)
    informe = cliente.post(
        f"/api/proyectos/{proyecto['id']}/informes",
        json={
            "nombre": "Ventas por canal",
            "salida_id": salida["id"],
            "agrupar": ["canal"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
    ).json()
    etiquetas = [dato["etiqueta"] for dato in informe["grafico"]["datos"]]
    assert "sin valor" in etiquetas
    assert "" not in etiquetas

    base = f"/api/proyectos/{proyecto['id']}/informes/{informe['id']}"
    assert cliente.post(f"{base}/exportar-copia", json={"formato": "csv"}).status_code == 200
    assert cliente.delete(base).status_code == 204
    dashboard = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard").json()
    assert dashboard["informes"] == []
    conservadas = dashboard["copias_conservadas"]
    assert len(conservadas) == 1
    assert conservadas[0]["informe_nombre"] == "Ventas por canal"
    assert conservadas[0]["destino"] == "archivo CSV"
    assert conservadas[0]["fecha"]


def test_migracion_0004_conserva_copias_con_proyecto(tmp_path):
    """Base en 0003 con copia: al migrar, la copia gana proyecto y nombre."""
    from alembic import command
    from sqlalchemy import create_engine

    from etlmaster.persistencia import _configuracion_alembic

    ruta = tmp_path / "etlmaster.db"
    motor = create_engine(f"sqlite:///{ruta}")
    configuracion = _configuracion_alembic()
    with motor.begin() as conexion:
        configuracion.attributes["connection"] = conexion
        command.upgrade(configuracion, "0003")
    motor.dispose()
    with sqlite3.connect(ruta) as bd:
        bd.execute("INSERT INTO proyectos VALUES ('p1', 'Ventas', '2026-12-11T10:00:00+00:00')")
        bd.execute("INSERT INTO salidas VALUES ('s1', 'p1', 'n1', 'Ventas', '[]', 0)")
        bd.execute(
            "INSERT INTO informes VALUES ('i1', 'p1', 's1', 'Ventas por canal', "
            "'[\"canal\"]', 'sumar', 'importe', '2026-12-11T10:00:00+00:00', 0, "
            "'informe', '{}')"
        )
        bd.execute(
            "INSERT INTO copias_informe VALUES ('copia1', 'i1', "
            "'2026-12-11T10:00:00+00:00', 'archivo CSV', 'csv', '[]', 1)"
        )
        bd.commit()

    repo = crear_repositorio(f"sqlite:///{ruta}")
    copias = repo.listar_copias("i1")
    assert len(copias) == 1
    assert copias[0].proyecto_id == "p1"
    assert copias[0].informe_nombre == "Ventas por canal"
    repo.borrar_informe("i1")
    conservadas = repo.listar_copias_conservadas("p1")
    assert len(conservadas) == 1
    assert conservadas[0].informe_id is None
    assert conservadas[0].destino == "archivo CSV"
    with sqlite3.connect(ruta) as bd:
        version = bd.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    assert version == "0015"
    repo.cerrar()


def test_interfaz_guion_074(cliente):
    """La página trae los arreglos de interfaz del guion ejecutado."""
    pagina = cliente.get("/").text + cliente.get("/activos/dashboard.js").text
    # Guardar columna por ejemplos conserva los ejemplos escritos.
    assert "parametros.ejemplos = leerEjemplosDialogo()" in pagina
    # Clic simple en cualquier nodo abre el panel inferior en vistazo.
    assert 'id="panel-datos"' in pagina
    assert "abrirPanel(nodo" in pagina
    assert 'id="ver-datos-fuente"' not in pagina
    assert 'id="panel-nodo"' not in pagina
    # Eliminar desde el menú contextual pide confirmación.
    assert 'op === "eliminar"' in pagina
    assert "¿Seguro que quieres eliminar el paso" in pagina
    # Ayuda con clic derecho en el panel superior de pasos.
    assert "abrirAyudaAccion(accionDe(boton.dataset.accion), boton)" in pagina
    # Nodos nuevos en rejilla visible y lienzo a todo el ancho (fase 5:
    # sin panel lateral fijo, pasos en la cinta superior).
    assert "menu-lateral" not in pagina
    assert 'id="cinta-pasos"' in pagina
    assert "function mostrarNodoNuevo" in pagina
    # Copias conservadas visibles tras eliminar el informe.
    assert "Copias fijas de hoy conservadas" in pagina
    assert "El registro de sus copias fijas de hoy se conserva" in pagina
