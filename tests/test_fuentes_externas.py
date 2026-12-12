"""Pruebas de las fuentes externas: bases de datos, web y Google Sheets.

SQLite se prueba contra un archivo real; la web y Google, con
``httpx.MockTransport`` (sin red). La llegada es en bruto: los valores
«malos» y los espacios llegan tal cual.
"""

import base64
import hashlib
import json
import os
import sqlite3
import stat
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from etlmaster.bases_datos import (
    TIPOS_BD,
    construir_url_bd,
    explicar_error_bd,
    leer_tabla_bd,
    probar_conexion,
    tipo_bd,
)
from etlmaster.fuentes_web import leer_api, leer_archivo_url, validar_direccion
from etlmaster.google_oauth import GoogleOAuth, extraer_id_hoja

# ---------------------------------------------------------------- bases de datos


def test_catalogo_tiene_los_diez_tipos_con_su_puerto() -> None:
    assert [tipo["id"] for tipo in TIPOS_BD] == [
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
    puertos = {tipo["id"]: tipo["puerto"] for tipo in TIPOS_BD}
    assert puertos == {
        "postgres": 5432,
        "mysql": 3306,
        "mariadb": 3306,
        "sqlite": None,
        "sqlserver": 1433,
        "oracle": 1521,
        "db2": 50000,
        "firebird": 3050,
        "access": None,
        "sybase": 5000,
    }
    for tipo in TIPOS_BD:
        assert set(tipo) == {"id", "nombre", "puerto", "servidor", "archivo"}
        assert tipo["servidor"] is not tipo["archivo"]


def test_tipo_bd_desconocido_es_value_error_llano() -> None:
    with pytest.raises(ValueError, match="no reconocido"):
        tipo_bd("mongo")


@pytest.mark.parametrize(
    ("tipo_id", "esperado"),
    [
        ("postgres", "postgresql+psycopg://ana:clave@db.local:5432/ventas"),
        ("mysql", "mysql+pymysql://ana:clave@db.local:3306/ventas"),
        ("mariadb", "mariadb+pymysql://ana:clave@db.local:3306/ventas"),
        ("oracle", "oracle+oracledb://ana:clave@db.local:1521/?service_name=ventas"),
        ("db2", "db2+ibm_db://ana:clave@db.local:50000/ventas"),
        ("firebird", "firebird+firebird://ana:clave@db.local:3050/ventas"),
    ],
)
def test_construir_url_servidor_con_puerto_habitual(tipo_id: str, esperado: str) -> None:
    url = construir_url_bd(tipo_id, "db.local", None, "ventas", "ana", "clave")
    assert url == esperado


def test_construir_url_sqlserver_con_odbc_18_y_certificado() -> None:
    url = construir_url_bd("sqlserver", "db.local", 1444, "ventas", "ana", "clave")
    assert url.startswith("mssql+pyodbc://ana:clave@db.local:1444/ventas?")
    assert "driver=ODBC+Driver+18+for+SQL+Server" in url
    assert "TrustServerCertificate=yes" in url


def test_construir_url_sybase_segun_sistema() -> None:
    url = construir_url_bd("sybase", "db.local", None, "ventas", "ana", "clave")
    assert url.startswith("sybase+pyodbc://ana:clave@db.local:5000/ventas?")
    if sys.platform == "win32":
        assert "driver=Adaptive+Server+Enterprise" in url
    else:
        assert "driver=FreeTDS" in url
        assert "TDS_Version=5.0" in url


def test_construir_url_sqlite_y_access_son_archivo() -> None:
    assert construir_url_bd("sqlite", base_datos="/tmp/datos.db") == "sqlite:////tmp/datos.db"
    assert construir_url_bd("sqlite", base_datos="datos.db") == "sqlite:///datos.db"
    url = construir_url_bd("access", base_datos=r"C:\datos\ventas.accdb")
    assert url.startswith("access+pyodbc:///?odbc_connect=")
    cadena = parse_qs(urlparse(url).query)["odbc_connect"][0]
    assert "DRIVER={Microsoft Access Driver (*.mdb, *.accdb)}" in cadena
    assert r"DBQ={C:\datos\ventas.accdb}" in cadena  # escapado ODBC con llaves


def test_construir_url_escapa_usuario_y_contrasena() -> None:
    url = construir_url_bd("postgres", "db.local", None, "ventas", "ana@empresa", "cl@ve:1/2")
    assert "ana%40empresa:cl%40ve%3A1%2F2@db.local" in url


@pytest.mark.parametrize(
    "argumentos",
    [
        ("postgres", None, None, "ventas", "ana", "clave"),
        ("postgres", "db.local", None, None, "ana", "clave"),
        ("postgres", "db.local", 70000, "ventas", "ana", "clave"),
        ("sqlite", None, None, None, None, None),
        ("access", None, None, "", None, None),
    ],
)
def test_construir_url_sin_datos_es_value_error_llano(argumentos: tuple) -> None:
    with pytest.raises(ValueError):
        construir_url_bd(*argumentos)


def test_explicar_error_controlador_ausente_dice_el_paquete() -> None:
    mensaje = explicar_error_bd(ModuleNotFoundError("No module named 'pymysql'"), "mysql")
    assert "pymysql" in mensaje
    assert "pip install" not in mensaje
    mensaje = explicar_error_bd(
        Exception("Can't load plugin: sqlalchemy.dialects:db2.ibm_db"), "db2"
    )
    assert "ibm-db-sa" in mensaje


@pytest.mark.skipif(sys.platform == "win32", reason="en Windows Access sí funciona")
def test_explicar_error_access_fuera_de_windows() -> None:
    mensaje = explicar_error_bd(Exception("IM002 Data source name not found"), "access")
    assert "solo funciona en Windows" in mensaje


def test_explicar_error_red_credenciales_y_base_inexistente() -> None:
    red = explicar_error_bd(
        Exception("could not connect to server: Connection refused"), "postgres", "db.local", 5432
    )
    assert "No se puede llegar a db.local:5432" in red
    credenciales = explicar_error_bd(
        Exception('FATAL: password authentication failed for user "ana"'), "postgres"
    )
    assert "no acepta ese usuario o esa contraseña" in credenciales
    credenciales = explicar_error_bd(Exception("(1045, 'Access denied for user')"), "mysql")
    assert "no acepta ese usuario o esa contraseña" in credenciales
    inexistente = explicar_error_bd(Exception("(1049, 'Unknown database')"), "mysql")
    assert "no existe en ese servidor" in inexistente


def test_explicar_error_odbc_ausente_y_sin_prefijos_duplicados() -> None:
    mensaje = explicar_error_bd(Exception("IM002: Data source name not found"), "sqlserver")
    assert "ODBC Driver 18" in mensaje
    raro = explicar_error_bd(
        Exception("(psycopg.OperationalError) algo raro [SQL: SELECT 1]"), "postgres"
    )
    assert raro.startswith("No se ha podido conectar con PostgreSQL.")
    assert "algo raro" not in raro
    assert raro.count("No se ha podido conectar") == 1


def _sqlite_de_prueba(ruta: Path) -> str:
    conexion = sqlite3.connect(ruta)
    conexion.execute(
        "CREATE TABLE clientes (nombre TEXT, email TEXT, importe NUMERIC, "
        "fecha DATE, adjunto BLOB, notas TEXT)"
    )
    conexion.execute("CREATE TABLE pedidos (id INTEGER, cliente TEXT)")
    conexion.executemany(
        "INSERT INTO clientes VALUES (?, ?, ?, ?, ?, ?)",
        [
            (" Lucía Fernández ", "lucia@example.com", 120.50, "2026-01-05", b"hola", "ok"),
            ("Elena Sanz", "juan@email", "NO ES UN NÚMERO", "32/13/2026", b"\x00\xff", None),
        ],
    )
    conexion.execute("INSERT INTO pedidos VALUES (1, 'Ana')")
    conexion.commit()
    conexion.close()
    return str(ruta)


def test_probar_conexion_y_leer_tabla_sqlite_real(tmp_path: Path) -> None:
    ruta = _sqlite_de_prueba(tmp_path / "datos.db")

    tablas = probar_conexion("sqlite", None, None, ruta, None, None)
    assert tablas == ["clientes", "pedidos"]

    columnas, filas = leer_tabla_bd("sqlite", None, None, ruta, None, None, "clientes")
    assert columnas == ["nombre", "email", "importe", "fecha", "adjunto", "notas"]
    # En bruto: espacios, email roto y fecha imposible tal cual.
    assert filas[0]["nombre"] == " Lucía Fernández "
    assert filas[0]["importe"] == 120.50
    assert filas[0]["adjunto"] == "hola"
    assert filas[1]["email"] == "juan@email"
    assert filas[1]["importe"] == "NO ES UN NÚMERO"
    assert filas[1]["fecha"] == "32/13/2026"
    assert filas[1]["adjunto"] == "0x00ff"
    assert filas[1]["notas"] is None


def test_leer_tabla_que_no_existe_no_acepta_sql_libre(tmp_path: Path) -> None:
    ruta = _sqlite_de_prueba(tmp_path / "datos.db")
    with pytest.raises(ValueError, match="no existe en esa base de datos"):
        leer_tabla_bd("sqlite", None, None, ruta, None, None, "clientes; DROP TABLE pedidos")
    # La tabla sigue ahí: no se ejecutó nada.
    assert probar_conexion("sqlite", None, None, ruta, None, None) == ["clientes", "pedidos"]


@pytest.mark.skipif(sys.platform == "win32", reason="en Windows Access sí funciona")
def test_access_fuera_de_windows_falla_antes_de_intentar() -> None:
    with pytest.raises(ValueError, match="solo se pueden abrir en"):
        probar_conexion("access", None, None, "ventas.accdb", None, None)
    with pytest.raises(ValueError, match="solo se pueden abrir en"):
        leer_tabla_bd("access", None, None, "ventas.accdb", None, None, "clientes")


# ---------------------------------------------------------------- web: API y URL


def _transporte(respuesta) -> httpx.MockTransport:
    """MockTransport que responde siempre lo mismo o ejecuta el manejador."""
    if callable(respuesta):
        return httpx.MockTransport(respuesta)
    return httpx.MockTransport(lambda peticion: respuesta)


def test_validar_direccion_normaliza_y_rechaza_lo_que_no_es_web() -> None:
    assert validar_direccion("  HTTPS://Ejemplo.COM/datos?x=1#seccion ") == (
        "https://ejemplo.com/datos?x=1"
    )
    for mala in ("", "ejemplo.com/datos", "ftp://ejemplo.com/x", "https://", "https://a b.com"):
        with pytest.raises(ValueError):
            validar_direccion(mala)
    with pytest.raises(ValueError, match="No pongas el usuario"):
        validar_direccion("https://ana:clave@ejemplo.com/datos")


def test_leer_api_lista_de_objetos_en_bruto_con_clave() -> None:
    peticiones: list[httpx.Request] = []

    def manejador(peticion: httpx.Request) -> httpx.Response:
        peticiones.append(peticion)
        return httpx.Response(
            200,
            json=[
                {"cliente": " Lucía ", "importe": 85, "direccion": {"ciudad": "Sevilla"}},
                {"cliente": "Elena", "email": "juan@email", "importe": "NO ES UN NÚMERO"},
            ],
        )

    columnas, filas = leer_api(
        "https://api.ejemplo.com/clientes", clave="secreta", transporte=_transporte(manejador)
    )

    assert columnas == ["cliente", "importe", "direccion", "email"]
    assert filas[0]["cliente"] == " Lucía "
    assert filas[0]["direccion"] == '{"ciudad": "Sevilla"}'
    assert filas[0]["email"] is None
    assert filas[1]["importe"] == "NO ES UN NÚMERO"
    assert peticiones[0].headers["accept"] == "application/json"
    assert peticiones[0].headers["authorization"] == "Bearer secreta"


def test_leer_api_objeto_con_lista_dentro() -> None:
    respuesta = httpx.Response(
        200, json={"total": 2, "datos": [{"nombre": "Ana"}, {"nombre": "Luis", "edad": 30}]}
    )
    columnas, filas = leer_api("https://api.ejemplo.com/x", transporte=_transporte(respuesta))
    assert columnas == ["nombre", "edad"]
    assert filas == [{"nombre": "Ana", "edad": None}, {"nombre": "Luis", "edad": 30}]


@pytest.mark.parametrize(
    ("respuesta", "mensaje"),
    [
        (httpx.Response(401, json={"error": "no"}), "no acepta la clave"),
        (httpx.Response(403, text="prohibido"), "no acepta la clave"),
        (httpx.Response(404, text="no"), "no hay nada"),
        (httpx.Response(200, text="<html>hola</html>"), "no ha devuelto datos que se puedan leer"),
        (httpx.Response(200, json=[]), "sin filas"),
        (httpx.Response(200, json={"datos": []}), "sin filas"),
        (httpx.Response(200, json=[1, 2]), "no ha devuelto filas que se puedan leer"),
    ],
)
def test_leer_api_errores_llanos(respuesta: httpx.Response, mensaje: str) -> None:
    with pytest.raises(ValueError, match=mensaje):
        leer_api("https://api.ejemplo.com/x", transporte=_transporte(respuesta))


def test_leer_api_sin_respuesta_es_error_llano() -> None:
    def manejador(peticion: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sin red", request=peticion)

    with pytest.raises(ValueError, match="No se ha podido conectar con la API"):
        leer_api("https://api.ejemplo.com/x", transporte=_transporte(manejador))


def test_leer_archivo_url_csv_por_contenido_y_json_por_tipo() -> None:
    csv_respuesta = httpx.Response(
        200,
        content="cliente,importe\n Lucía ,120.50\nElena,NO ES UN NÚMERO\n".encode(),
        headers={"content-type": "text/plain"},
    )
    columnas, filas, formato = leer_archivo_url(
        "https://ejemplo.com/descarga", transporte=_transporte(csv_respuesta)
    )
    assert formato == "csv"
    assert columnas == ["cliente", "importe"]
    assert filas[0]["cliente"] == " Lucía "
    assert filas[1]["importe"] == "NO ES UN NÚMERO"

    json_respuesta = httpx.Response(
        200,
        content=json.dumps([{"cliente": "Ana", "importe": 85}]).encode(),
        headers={"content-type": "application/json"},
    )
    columnas, filas, formato = leer_archivo_url(
        "https://ejemplo.com/datos", transporte=_transporte(json_respuesta)
    )
    assert formato == "json"
    assert filas == [{"cliente": "Ana", "importe": 85}]


def test_leer_archivo_url_por_extension_y_errores() -> None:
    respuesta = httpx.Response(200, content=b"a,b\n1,2\n", headers={"content-type": "text/plain"})
    _columnas, _filas, formato = leer_archivo_url(
        "https://ejemplo.com/datos.csv?version=2", transporte=_transporte(respuesta)
    )
    assert formato == "csv"
    with pytest.raises(ValueError, match="no hay nada"):
        leer_archivo_url("https://ejemplo.com/no.csv", transporte=_transporte(httpx.Response(404)))
    with pytest.raises(ValueError, match="vacío"):
        leer_archivo_url(
            "https://ejemplo.com/vacio.csv",
            transporte=_transporte(httpx.Response(200, content=b"")),
        )


# ---------------------------------------------------------------- Google Sheets

_ID_HOJA = "1AbC_dEfGhIjKlMnOpQrStUvWxYz0123456789abcd"


class _GoogleFalso:
    """Respuestas de Google para las pruebas, registrando las peticiones."""

    def __init__(self) -> None:
        self.peticiones: list[httpx.Request] = []
        self.error_token: httpx.Response | None = None
        self.error_drive: httpx.Response | None = None

    def __call__(self, peticion: httpx.Request) -> httpx.Response:
        self.peticiones.append(peticion)
        ruta = peticion.url.path
        if peticion.url.host == "oauth2.googleapis.com":
            assert ruta == "/token"  # nunca /token/token
            if self.error_token is not None:
                return self.error_token
            formulario = parse_qs(peticion.content.decode())
            if formulario.get("grant_type") == ["refresh_token"]:
                return httpx.Response(200, json={"access_token": "token-nuevo", "expires_in": 3600})
            return httpx.Response(
                200,
                json={
                    "access_token": "token-acceso",
                    "refresh_token": "token-refresco",
                    "expires_in": 3600,
                },
            )
        if peticion.url.host == "openidconnect.googleapis.com":
            assert ruta == "/v1/userinfo"
            return httpx.Response(200, json={"email": "ana@example.com"})
        if ruta == "/drive/v3/files":
            if self.error_drive is not None:
                return self.error_drive
            return httpx.Response(
                200,
                json={
                    "files": [
                        {"id": _ID_HOJA, "name": "Ventas 2026"},
                        {"id": "otra-hoja", "name": "Clientes"},
                    ]
                },
            )
        if ruta == f"/v4/spreadsheets/{_ID_HOJA}":
            return httpx.Response(
                200,
                json={
                    "properties": {"title": "Ventas 2026"},
                    "sheets": [
                        {"properties": {"title": "Enero"}},
                        {"properties": {"title": "Febrero"}},
                    ],
                },
            )
        if ruta.startswith(f"/v4/spreadsheets/{_ID_HOJA}/values/"):
            return httpx.Response(
                200,
                json={
                    "values": [
                        ["cliente", "email", "importe", ""],
                        [" Lucía ", "lucia@example.com", "120,50"],
                        ["Elena", "juan@email", "NO ES UN NÚMERO", "nota", "sobra"],
                    ]
                },
            )
        return httpx.Response(404, json={"error": {"status": "NOT_FOUND", "message": "no"}})


def _google(tmp_path: Path, falso: _GoogleFalso) -> GoogleOAuth:
    return GoogleOAuth(
        "cliente-id",
        "cliente-secreto",
        tmp_path / "google_token.json",
        transporte=httpx.MockTransport(falso),
    )


def _conectar(google: GoogleOAuth) -> str:
    parametros = parse_qs(urlparse(google.url_login()).query)
    return google.intercambiar_codigo("codigo-123", parametros["state"][0])


def test_google_sin_configurar_no_deja_empezar(tmp_path: Path) -> None:
    google = GoogleOAuth("", "", tmp_path / "token.json")
    assert google.configurado is False
    assert google.estado() == {"conectado": False, "correo": None}
    with pytest.raises(ValueError, match="Google Sheets todavía no está preparado"):
        google.url_login()
    with pytest.raises(ValueError, match="No hay sesión con Google"):
        google.token_valido()


def test_google_url_login_con_pkce_state_y_ambitos(tmp_path: Path) -> None:
    google = _google(tmp_path, _GoogleFalso())
    assert google.configurado is True
    url = google.url_login()
    partes = urlparse(url)
    parametros = parse_qs(partes.query)
    assert f"{partes.scheme}://{partes.netloc}{partes.path}" == (
        "https://accounts.google.com/o/oauth2/v2/auth"
    )
    assert parametros["client_id"] == ["cliente-id"]
    assert parametros["redirect_uri"] == ["http://127.0.0.1:8103/auth/google/callback"]
    assert parametros["response_type"] == ["code"]
    assert parametros["code_challenge_method"] == ["S256"]
    assert parametros["state"][0]
    ambitos = parametros["scope"][0]
    assert "openid" in ambitos and "email" in ambitos
    assert "https://www.googleapis.com/auth/spreadsheets.readonly" in ambitos
    assert "https://www.googleapis.com/auth/drive.readonly" in ambitos


def test_google_intercambio_guarda_token_0600_y_estado(tmp_path: Path) -> None:
    falso = _GoogleFalso()
    google = _google(tmp_path, falso)
    parametros = parse_qs(urlparse(google.url_login()).query)
    reto = parametros["code_challenge"][0]

    correo = google.intercambiar_codigo("codigo-123", parametros["state"][0])

    assert correo == "ana@example.com"
    assert google.estado() == {"conectado": True, "correo": "ana@example.com"}
    ruta_token = tmp_path / "google_token.json"
    if os.name == "posix":
        assert stat.S_IMODE(ruta_token.stat().st_mode) == 0o600
    guardado = json.loads(ruta_token.read_text(encoding="utf-8"))
    assert guardado["refresh_token"] == "token-refresco"
    # El verificador enviado al canje es el que genera el reto PKCE.
    peticion_token = falso.peticiones[0]
    formulario = parse_qs(peticion_token.content.decode())
    verificador = formulario["code_verifier"][0]
    resumen = hashlib.sha256(verificador.encode("ascii")).digest()
    assert base64.urlsafe_b64encode(resumen).decode("ascii").rstrip("=") == reto
    assert formulario["grant_type"] == ["authorization_code"]
    assert formulario["redirect_uri"] == ["http://127.0.0.1:8103/auth/google/callback"]

    google.desconectar()
    assert google.estado() == {"conectado": False, "correo": None}
    assert not ruta_token.exists()


def test_google_state_que_no_coincide_no_conecta(tmp_path: Path) -> None:
    google = _google(tmp_path, _GoogleFalso())
    google.url_login()
    with pytest.raises(ValueError, match="caducó o no se inició aquí"):
        google.intercambiar_codigo("codigo-123", "state-falso")


@pytest.mark.parametrize(
    ("error", "mensaje"),
    [
        (
            {"error": "redirect_uri_mismatch", "error_description": "Bad Request"},
            "dirección de vuelta no está registrada",
        ),
        ({"error": "access_denied"}, "Has denegado el permiso"),
        ({"error": "invalid_grant"}, "ya caducó o ya se usó"),
    ],
)
def test_google_errores_del_canje_en_llano(tmp_path: Path, error: dict, mensaje: str) -> None:
    falso = _GoogleFalso()
    falso.error_token = httpx.Response(400, json=error)
    google = _google(tmp_path, falso)
    parametros = parse_qs(urlparse(google.url_login()).query)
    with pytest.raises(ValueError, match=mensaje):
        google.intercambiar_codigo("codigo-123", parametros["state"][0])


def test_google_listar_pestanas_y_leer_en_bruto(tmp_path: Path) -> None:
    falso = _GoogleFalso()
    google = _google(tmp_path, falso)
    _conectar(google)

    assert google.listar_hojas() == [
        {"id": _ID_HOJA, "titulo": "Ventas 2026"},
        {"id": "otra-hoja", "titulo": "Clientes"},
    ]
    assert google.pestanas(_ID_HOJA) == {"titulo": "Ventas 2026", "pestanas": ["Enero", "Febrero"]}

    columnas, filas = google.leer_hoja(
        f"https://docs.google.com/spreadsheets/d/{_ID_HOJA}/edit#gid=0", "Enero"
    )
    # Cabecera vacía -> «columna 4»; fila larga amplía con «columna 5».
    assert columnas == ["cliente", "email", "importe", "columna 4", "columna 5"]
    assert filas[0] == {
        "cliente": " Lucía ",
        "email": "lucia@example.com",
        "importe": "120,50",
        "columna 4": None,
        "columna 5": None,
    }
    assert filas[1]["importe"] == "NO ES UN NÚMERO"
    assert filas[1]["columna 5"] == "sobra"
    # Todas las peticiones de lectura llevan el token de acceso.
    lecturas = [p for p in falso.peticiones if p.method == "GET"]
    assert all(p.headers["authorization"] == "Bearer token-acceso" for p in lecturas)


def test_google_api_no_activada_se_explica(tmp_path: Path) -> None:
    falso = _GoogleFalso()
    falso.error_drive = httpx.Response(
        403,
        json={
            "error": {
                "status": "PERMISSION_DENIED",
                "message": "Google Drive API has not been used in project 123 before",
            }
        },
    )
    google = _google(tmp_path, falso)
    _conectar(google)
    with pytest.raises(ValueError, match="no está activada"):
        google.listar_hojas()


def test_google_token_caducado_se_refresca_solo(tmp_path: Path) -> None:
    falso = _GoogleFalso()
    google = _google(tmp_path, falso)
    (tmp_path / "google_token.json").write_text(
        json.dumps(
            {
                "access_token": "token-viejo",
                "refresh_token": "token-refresco",
                "expira_en": 0,
                "correo": "ana@example.com",
            }
        ),
        encoding="utf-8",
    )
    assert google.token_valido() == "token-nuevo"
    guardado = json.loads((tmp_path / "google_token.json").read_text(encoding="utf-8"))
    assert guardado["access_token"] == "token-nuevo"
    assert guardado["refresh_token"] == "token-refresco"
    assert guardado["correo"] == "ana@example.com"


def test_extraer_id_hoja_de_url_o_suelto() -> None:
    assert extraer_id_hoja(f"https://docs.google.com/spreadsheets/d/{_ID_HOJA}/edit") == _ID_HOJA
    assert extraer_id_hoja(f"  {_ID_HOJA}  ") == _ID_HOJA
    with pytest.raises(ValueError, match="No se reconoce la hoja"):
        extraer_id_hoja("esto no es una hoja")
