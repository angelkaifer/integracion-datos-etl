"""Pruebas de la fase 2 del rediseño: Proyectos y renumeración 1–5."""

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

VENTAS = b"cliente,importe\nAna,10\nAna,10\nBruno,NO ES NUMERO\n"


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


def _crear(cliente, nombre="Cierre mensual", descripcion="Ventas de cada mes"):
    respuesta = cliente.post("/api/proyectos", json={"nombre": nombre, "descripcion": descripcion})
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def _subir(cliente, proyecto_id):
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto_id}/fuentes",
        files={"archivo": ("ventas.csv", VENTAS, "text/csv")},
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def test_renumeracion_1_a_5_en_la_interfaz(cliente):
    """Las pestañas y títulos dicen 1 Proyectos … 5 Informes, sin restos."""
    raiz = cliente.get("/").text
    for texto in (
        "1 · Proyectos",
        "2 · Llegada de datos",
        "3 · Trabajo con los datos",
        "4 · Salida e informes",
        "5 · Informes de datos",
    ):
        assert texto in raiz
    for viejo in ("1 · Llegada", "2 · Trabajo", "3 · Salida", "4 · Informes"):
        assert viejo not in raiz


def test_resumen_de_tarjeta_completo(cliente):
    """La tarjeta trae descripción, conteos, fuentes, avisos y contrato."""
    proyecto = _crear(cliente)
    _subir(cliente, proyecto["id"])
    lista = cliente.get("/api/proyectos").json()
    assert len(lista) == 1
    resumen = lista[0]
    assert resumen["descripcion"] == "Ventas de cada mes"
    assert resumen["num_fuentes"] == 1
    assert resumen["num_pasos"] == 0
    assert resumen["num_salidas"] == 0
    assert resumen["num_informes"] == 0
    assert resumen["fuentes"][0]["nombre"] == "ventas.csv"
    assert resumen["fuentes"][0]["origen"] == "archivo"
    assert resumen["salida_principal"] is None
    assert resumen["avisos_total"] >= 1
    assert resumen["ultima_actividad"]
    assert resumen["ultima_ejecucion"] is None
    assert resumen["archivado"] is False
    assert resumen["eliminado_en"] is None


def test_renombrar_con_descripcion(cliente):
    """Renombrar guarda nombre y descripción y se ve en la lista."""
    proyecto = _crear(cliente)
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto['id']}",
        json={"nombre": "Cierre de diciembre", "descripcion": "Solo diciembre"},
    )
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["nombre"] == "Cierre de diciembre"
    assert respuesta.json()["descripcion"] == "Solo diciembre"
    detalle = cliente.get(f"/api/proyectos/{proyecto['id']}").json()
    assert detalle["descripcion"] == "Solo diciembre"


def test_duplicar_con_datos_y_solo_pasos(cliente):
    """Duplicar copia el proyecto; sin datos, las fuentes quedan sin filas."""
    proyecto = _crear(cliente)
    _subir(cliente, proyecto["id"])

    con_datos = cliente.post(f"/api/proyectos/{proyecto['id']}/duplicar", json={"con_datos": True})
    assert con_datos.status_code == 201, con_datos.text
    copia = con_datos.json()
    assert copia["nombre"] == "Cierre mensual (copia)"
    assert copia["num_fuentes"] == 1
    detalle = cliente.get(f"/api/proyectos/{copia['id']}").json()
    assert detalle["fuentes"][0]["num_filas"] == 3

    solo_pasos = cliente.post(
        f"/api/proyectos/{proyecto['id']}/duplicar", json={"con_datos": False}
    )
    assert solo_pasos.status_code == 201, solo_pasos.text
    detalle2 = cliente.get(f"/api/proyectos/{solo_pasos.json()['id']}").json()
    assert detalle2["fuentes"][0]["num_filas"] == 0


def test_archivar_y_desarchivar(cliente):
    """Archivar marca el proyecto y desarchivar lo devuelve."""
    proyecto = _crear(cliente)
    respuesta = cliente.post(f"/api/proyectos/{proyecto['id']}/archivar", json={"archivado": True})
    assert respuesta.status_code == 200
    assert respuesta.json()["archivado"] is True
    respuesta = cliente.post(f"/api/proyectos/{proyecto['id']}/archivar", json={"archivado": False})
    assert respuesta.json()["archivado"] is False


def test_papelera_restaurar_y_purgar(cliente):
    """Eliminar va a la papelera, bloquea el uso, restaura y purga."""
    proyecto = _crear(cliente)
    respuesta = cliente.delete(f"/api/proyectos/{proyecto['id']}")
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["eliminado_en"]

    lista = cliente.get("/api/proyectos").json()
    assert lista[0]["eliminado_en"]
    detalle = cliente.get(f"/api/proyectos/{proyecto['id']}")
    assert detalle.status_code == 404
    assert "papelera" in detalle.json()["detail"]

    restaurado = cliente.post(f"/api/proyectos/{proyecto['id']}/restaurar", json={})
    assert restaurado.status_code == 200
    assert restaurado.json()["eliminado_en"] is None
    assert cliente.get(f"/api/proyectos/{proyecto['id']}").status_code == 200

    # Purgar sin pasar por la papelera no se permite.
    assert cliente.post(f"/api/proyectos/{proyecto['id']}/purgar").status_code == 400
    cliente.delete(f"/api/proyectos/{proyecto['id']}")
    assert cliente.post(f"/api/proyectos/{proyecto['id']}/purgar").status_code == 204
    assert cliente.get("/api/proyectos").json() == []


def test_papelera_caduca_a_los_30_dias(tmp_path):
    """Lo que lleva más de 30 días en la papelera se borra al listar."""
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    ahora = datetime(2026, 12, 11, tzinfo=UTC)
    servicio = Servicio(repo, reloj=lambda: ahora)
    proyecto = servicio.crear_proyecto("Viejo")
    servicio.borrar_proyecto(proyecto["id"])
    guardado = repo.obtener_proyecto(proyecto["id"])
    guardado.eliminado_en = ahora - timedelta(days=31)
    repo.guardar_proyecto(guardado)
    assert servicio.listar_proyectos() == []
    assert repo.obtener_proyecto(proyecto["id"]) is None


def test_ejemplo_guiado_bajo_demanda(cliente):
    """La app nace vacía y el ejemplo solo aparece al pedirlo."""
    assert cliente.get("/api/proyectos").json() == []
    respuesta = cliente.post("/api/proyectos/ejemplo", json={})
    assert respuesta.status_code == 201, respuesta.text
    ejemplo = respuesta.json()
    assert ejemplo["num_fuentes"] == 1
    assert ejemplo["num_pasos"] == 1
    assert ejemplo["num_salidas"] == 1
    assert ejemplo["salida_principal"] == "Ventas limpias"
    salidas = cliente.get(f"/api/proyectos/{ejemplo['id']}/salidas").json()
    assert len(salidas) == 1


def test_migracion_desde_080_conserva_datos(tmp_path):
    """Una base 0.8.0 (revisión 0004) migra a 0005 conservando todo."""
    ruta = tmp_path / "vieja.db"
    conexion = sqlite3.connect(ruta)
    conexion.executescript(
        """
        CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL);
        INSERT INTO alembic_version VALUES ('0004');
        CREATE TABLE proyectos (id VARCHAR NOT NULL PRIMARY KEY,
            nombre VARCHAR NOT NULL, creado_en VARCHAR NOT NULL);
        INSERT INTO proyectos VALUES ('p1', 'Cierre mensual', '2026-12-01T10:00:00+00:00');
        CREATE TABLE fuentes (id VARCHAR NOT NULL PRIMARY KEY,
            proyecto_id VARCHAR NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
            nombre VARCHAR NOT NULL, tipo_archivo VARCHAR NOT NULL,
            huella_sha256 VARCHAR NOT NULL, columnas_json TEXT NOT NULL,
            creado_en VARCHAR NOT NULL,
            origen VARCHAR NOT NULL DEFAULT 'archivo',
            identidad VARCHAR NOT NULL DEFAULT '',
            detalle_json TEXT NOT NULL DEFAULT '{}');
        INSERT INTO fuentes VALUES ('f1', 'p1', 'ventas.csv', 'csv', 'abc',
            '[{"nombre": "cliente", "tipo": "texto"}]',
            '2026-12-01T10:00:00+00:00', 'archivo', '', '{}');
        CREATE TABLE cargas (id VARCHAR NOT NULL PRIMARY KEY,
            fuente_id VARCHAR NOT NULL REFERENCES fuentes(id) ON DELETE CASCADE,
            fecha VARCHAR NOT NULL, num_filas INTEGER NOT NULL,
            aviso_total INTEGER NOT NULL, orden INTEGER NOT NULL);
        CREATE TABLE filas_cargadas (id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
            carga_id VARCHAR NOT NULL REFERENCES cargas(id) ON DELETE CASCADE,
            orden INTEGER NOT NULL, datos_json TEXT NOT NULL);
        CREATE TABLE nodos (id VARCHAR NOT NULL PRIMARY KEY,
            proyecto_id VARCHAR NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
            tipo VARCHAR NOT NULL, accion VARCHAR,
            fuente_id VARCHAR REFERENCES fuentes(id) ON DELETE CASCADE,
            nombre VARCHAR NOT NULL, parametros_json TEXT NOT NULL,
            x FLOAT NOT NULL, y FLOAT NOT NULL, orden INTEGER NOT NULL);
        CREATE TABLE conexiones (id VARCHAR NOT NULL PRIMARY KEY,
            proyecto_id VARCHAR NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
            origen_id VARCHAR NOT NULL REFERENCES nodos(id) ON DELETE CASCADE,
            destino_id VARCHAR NOT NULL REFERENCES nodos(id) ON DELETE CASCADE,
            salida VARCHAR NOT NULL, puerto INTEGER NOT NULL, orden INTEGER NOT NULL);
        CREATE TABLE salidas (id VARCHAR NOT NULL PRIMARY KEY,
            proyecto_id VARCHAR NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
            nodo_id VARCHAR NOT NULL, nombre VARCHAR NOT NULL,
            esquema_json TEXT NOT NULL, orden INTEGER NOT NULL);
        CREATE TABLE informes (id VARCHAR NOT NULL PRIMARY KEY,
            proyecto_id VARCHAR NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
            salida_id VARCHAR NOT NULL REFERENCES salidas(id) ON DELETE CASCADE,
            nombre VARCHAR NOT NULL, agrupar_json TEXT NOT NULL,
            medida VARCHAR NOT NULL, campo_medida VARCHAR,
            creado_en VARCHAR NOT NULL, orden INTEGER NOT NULL,
            tipo VARCHAR NOT NULL DEFAULT 'informe',
            parametros_json TEXT NOT NULL DEFAULT '{}');
        CREATE TABLE copias_informe (id VARCHAR NOT NULL PRIMARY KEY,
            informe_id VARCHAR REFERENCES informes(id) ON DELETE SET NULL,
            proyecto_id VARCHAR REFERENCES proyectos(id) ON DELETE CASCADE,
            informe_nombre VARCHAR, fecha VARCHAR NOT NULL,
            destino VARCHAR NOT NULL, formato VARCHAR NOT NULL,
            datos_json TEXT NOT NULL, orden INTEGER NOT NULL);
        CREATE TABLE actividad (id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
            proyecto_id VARCHAR NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
            fecha VARCHAR NOT NULL, texto TEXT NOT NULL);
        """
    )
    conexion.commit()
    conexion.close()

    repo = crear_repositorio(f"sqlite:///{ruta}")
    servicio = Servicio(repo)
    lista = servicio.listar_proyectos()
    assert len(lista) == 1
    assert lista[0]["nombre"] == "Cierre mensual"
    assert lista[0]["descripcion"] == ""
    assert lista[0]["archivado"] is False
    assert lista[0]["num_fuentes"] == 1
    conexion = sqlite3.connect(ruta)
    version = conexion.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    conexion.close()
    assert version == "0014"
