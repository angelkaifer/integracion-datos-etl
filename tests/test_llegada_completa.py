"""Pruebas de la llegada completa: base de datos, API, URL y Sheets.

SQLite se prueba contra un archivo real; API, URL y Google se simulan en
local sustituyendo las funciones de infraestructura, sin red.
"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from etlmaster import aplicacion
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con base SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        Servicio listo para usar.
    """
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


@pytest.fixture()
def cliente(servicio):
    """Cliente HTTP sobre el servicio de la prueba.

    Args:
        servicio: servicio real con SQLite temporal.

    Returns:
        TestClient listo para llamar a la API.
    """
    return TestClient(crear_app(servicio))


@pytest.fixture()
def proyecto(cliente):
    """Proyecto creado a través de la API.

    Args:
        cliente: cliente HTTP de la prueba.

    Returns:
        Dict del proyecto creado.
    """
    respuesta = cliente.post("/api/proyectos", json={"nombre": "Cierre mensual"})
    assert respuesta.status_code == 201
    return respuesta.json()


def test_tipos_base_datos_son_los_diez(cliente):
    """El catálogo de la tarjeta trae los 10 tipos."""
    respuesta = cliente.get("/api/bases-datos/tipos")
    assert respuesta.status_code == 200
    ids = [tipo["id"] for tipo in respuesta.json()["tipos"]]
    assert ids == [
        "postgres",
        "mysql",
        "mariadb",
        "sqlite",
        "sqlserver",
        "oracle",
        "db2",
        "firebird",
        "access",
        "sybase",
    ]


def test_cargar_sqlite_real_en_bruto_y_duplicado(cliente, proyecto, tmp_path):
    """SQLite real: probar, cargar en bruto con aviso y rechazar duplicado."""
    ruta = tmp_path / "demo.db"
    conexion = sqlite3.connect(ruta)
    conexion.execute("CREATE TABLE clientes (nombre TEXT, email TEXT, importe TEXT)")
    conexion.executemany(
        "INSERT INTO clientes VALUES (?, ?, ?)",
        [
            ("Ana Ruiz", "ana@ejemplo.es", "10.50"),
            ("Pedro Gil", "juan@email", "NO ES UN NÚMERO"),
            ("Carmen Paz", "carmen@ejemplo.es", "20"),
        ],
    )
    conexion.commit()
    conexion.close()
    datos = {"tipo": "sqlite", "base_datos": str(ruta), "contrasena": "secreta"}
    prueba = cliente.post(f"/api/proyectos/{proyecto['id']}/fuentes/base-datos/probar", json=datos)
    assert prueba.status_code == 200, prueba.text
    assert prueba.json()["tablas"] == ["clientes"]
    assert "secreta" not in prueba.text

    carga = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/base-datos",
        json={**datos, "tabla": "clientes"},
    )
    assert carga.status_code == 201, carga.text
    fuente = carga.json()
    assert fuente["origen"] == "base_datos"
    assert fuente["nombre"] == "clientes"
    assert fuente["num_filas"] == 3
    assert fuente["aviso"]["total"] >= 1
    assert "secreta" not in carga.text
    assert len(fuente["cargas"]) == 1

    filas = cliente.get(f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}/filas").json()[
        "filas"
    ]
    assert filas[1]["importe"] == "NO ES UN NÚMERO"
    assert filas[1]["email"] == "juan@email"

    duplicada = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/base-datos",
        json={**datos, "tabla": "clientes"},
    )
    assert duplicada.status_code == 400
    assert "ya está en este proyecto" in duplicada.json()["detail"]


def test_cargar_api_y_url_simuladas(cliente, proyecto, monkeypatch):
    """API y URL cargan en bruto y rechazan la misma dirección dos veces."""
    monkeypatch.setattr(
        aplicacion.fuentes_web,
        "leer_api",
        lambda direccion, clave=None, **_kw: (
            ["nombre", "importe"],
            [{"nombre": "Ana", "importe": "10"}, {"nombre": "Pedro", "importe": "mal"}],
        ),
    )
    vista = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/api/vista-previa",
        json={"direccion": "https://ejemplo.es/api/clientes"},
    )
    assert vista.status_code == 200, vista.text
    assert vista.json()["total"] == 2

    carga = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/api",
        json={"direccion": "https://ejemplo.es/api/clientes"},
    )
    assert carga.status_code == 201, carga.text
    assert carga.json()["origen"] == "api"
    repetida = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/api",
        json={"direccion": "https://ejemplo.es/api/clientes"},
    )
    assert repetida.status_code == 400

    monkeypatch.setattr(
        aplicacion.fuentes_web,
        "leer_archivo_url",
        lambda direccion, **_kw: (["a"], [{"a": "1"}], "csv"),
    )
    carga_url = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/url",
        json={"direccion": "https://ejemplo.es/datos.csv"},
    )
    assert carga_url.status_code == 201, carga_url.text
    assert carga_url.json()["origen"] == "url"
    assert carga_url.json()["nombre"] == "datos.csv"


def test_api_con_clave_sin_poner_avisa_del_env(cliente, proyecto, monkeypatch):
    """Si la API pide clave y no está en .env, el error dice dónde ponerla."""
    monkeypatch.delenv("ETLMASTER_FUENTE_API_CLAVE", raising=False)
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/api/vista-previa",
        json={"direccion": "https://ejemplo.es/api", "pide_clave": True},
    )
    assert respuesta.status_code == 400
    assert "ETLMASTER_FUENTE_API_CLAVE" in respuesta.json()["detail"]


class _GoogleFalso:
    """Google simulado: una hoja con una pestaña y datos sucios."""

    configurado = True

    def estado(self):
        """Estado conectado simulado."""
        return {"conectado": True, "correo": "angel@ejemplo.es"}

    def listar_hojas(self):
        """Hojas simuladas."""
        return [{"id": "1AbC_dEfGhIjKlMnOpQrStUvWxYz0123456789", "titulo": "Ventas diciembre"}]

    def pestanas(self, hoja_id):
        """Pestañas simuladas."""
        return {"titulo": "Ventas diciembre", "pestanas": ["Hoja 1"]}

    def leer_hoja(self, hoja_id, pestana):
        """Filas en bruto simuladas."""
        return ["nombre", "importe"], [{"nombre": "Ana", "importe": "NO ES UN NÚMERO"}]


def test_cargar_sheets_con_titulo_real(cliente, proyecto, servicio):
    """Sheets guarda el título real y rechaza hoja+pestaña repetidas."""
    servicio._google_cliente = _GoogleFalso()
    estado = cliente.get("/auth/google/estado").json()
    assert estado == {
        "configurado": True,
        "conectado": True,
        "correo": "angel@ejemplo.es",
    }
    carga = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/sheets",
        json={"hoja_id": "1AbC_dEfGhIjKlMnOpQrStUvWxYz0123456789", "pestana": "Hoja 1"},
    )
    assert carga.status_code == 201, carga.text
    assert carga.json()["nombre"] == "Ventas diciembre"
    assert carga.json()["origen"] == "sheets"
    repetida = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/sheets",
        json={
            "direccion": "https://docs.google.com/spreadsheets/d/1AbC_dEfGhIjKlMnOpQrStUvWxYz0123456789/edit",
            "pestana": "Hoja 1",
        },
    )
    assert repetida.status_code == 400
