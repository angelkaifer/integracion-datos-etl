"""Auditoría integral de seguridad y accesibilidad (0.10.17).

Regresiones de los hallazgos corregidos: SSRF por redirección, clave
API que no viaja en claro ni a otro origen, CSRF desde otro puerto de
localhost, cabeceras, ReDoS en el patrón de calidad, entradas
hostiles que agotan la pila y secretos que no quedan en el registro.
"""

import httpx
import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio, _limpiar_direccion
from etlmaster.bases_datos import _redactar_secretos, construir_url_bd
from etlmaster.formatos import leer_archivo
from etlmaster.fuentes_web import leer_api
from etlmaster.nodos import _patron_peligroso
from etlmaster.persistencia import crear_repositorio


@pytest.fixture()
def cliente(tmp_path):
    """Cliente HTTP con servicio real y base SQLite temporal."""
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)), raise_server_exceptions=False)


def test_redireccion_a_red_interna_no_se_sigue():
    """Una URL pública no puede redirigir a loopback ni a metadatos."""
    destinos = [
        "http://127.0.0.1:8103/api/proyectos",
        "http://192.168.1.1/datos",
        "http://[::ffff:169.254.169.254]/latest/meta-data/",
        "http://[fd00:ec2::254]/",
        "http://metadata.google.internal./",
        "http://0x7f000001/datos",
        "http://2130706433/datos",
        "http://100.100.100.200/latest/meta-data/",
    ]
    for destino in destinos:
        pedidos = []

        def manejador(peticion, destino=destino, pedidos=pedidos):
            pedidos.append(str(peticion.url))
            if len(pedidos) == 1:
                return httpx.Response(302, headers={"location": destino})
            return httpx.Response(200, json=[{"secreto": 1}])

        with pytest.raises(ValueError, match="dirección interna"):
            leer_api(
                "https://publico.example/datos",
                transporte=httpx.MockTransport(manejador),
            )
        assert len(pedidos) == 1, destino


def test_clave_api_no_viaja_en_claro_ni_a_otro_origen():
    """Downgrade https→http y cambio de puerto retiran la clave."""
    with pytest.raises(ValueError, match="https"):
        leer_api("http://publico.example/datos", clave="secreta")
    vistos = []

    def manejador(peticion):
        vistos.append(peticion.headers.get("authorization"))
        if len(vistos) == 1:
            return httpx.Response(302, headers={"location": "http://publico.example:8080/datos"})
        return httpx.Response(200, json=[{"a": 1}])

    leer_api(
        "https://publico.example/datos",
        clave="secreta",
        transporte=httpx.MockTransport(manejador),
    )
    assert vistos == ["Bearer secreta", None]


def test_csrf_otro_puerto_localhost_rechazado(cliente):
    """Otra página en localhost:<otro puerto> no puede mutar."""
    respuesta = cliente.post(
        "/api/proyectos",
        json={"nombre": "X"},
        headers={"origin": "http://localhost:9999", "host": "127.0.0.1:8103"},
    )
    assert respuesta.status_code == 403
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    respuesta = cliente.post(
        "/api/proyectos",
        json={"nombre": "X"},
        headers={"sec-fetch-site": "cross-site", "host": "127.0.0.1:8103"},
    )
    assert respuesta.status_code == 403
    # GET sensible cross-site tampoco dispara el servicio.
    respuesta = cliente.get(
        "/api/r/estado",
        headers={"origin": "https://evil.example", "host": "127.0.0.1:8103"},
    )
    assert respuesta.status_code == 403


def test_cabeceras_seguridad_y_csp(cliente):
    """CSP completa, CORP y no-store también en /auth/."""
    respuesta = cliente.get("/")
    csp = respuesta.headers["content-security-policy"]
    assert "object-src 'none'" in csp
    assert "base-uri 'none'" in csp
    assert "frame-ancestors 'none'" in csp
    assert respuesta.headers["cross-origin-resource-policy"] == "same-origin"
    respuesta = cliente.get("/auth/google/estado")
    assert respuesta.headers["cache-control"] == "no-store"


def test_cuerpo_demasiado_grande_413(cliente):
    """Un JSON desbocado se rechaza antes de parsearlo."""
    respuesta = cliente.post(
        "/api/proyectos",
        content=b'{"nombre": "' + b"x" * (17 * 1024 * 1024) + b'"}',
        headers={"content-type": "application/json"},
    )
    assert respuesta.status_code == 413


def test_patron_redos_rechazado_y_legitimo_ok():
    """Cuantificadores anidados fuera; patrones de formato dentro."""
    assert _patron_peligroso(r"(a+)+$")
    assert _patron_peligroso(r"(a|aa)+")
    assert _patron_peligroso(r"(\w)\1")
    assert not _patron_peligroso(r"\d{5}")
    assert not _patron_peligroso(r"[A-Z]{3}-\d+")


def test_entradas_anidadas_error_llano():
    """JSON/XML/EIAC con 5.000 niveles: error llano, nunca RecursionError."""
    for nombre, datos in [
        ("x.json", b"[" * 5000 + b"]" * 5000),
        ("x.xml", b"<a>" * 5000 + b"</a>" * 5000),
        ("x.eiac", b"<a>" * 5000 + b"</a>" * 5000),
    ]:
        with pytest.raises(ValueError, match="anidados"):
            leer_archivo(nombre, datos)


def test_columnas_distintas_tope_temprano():
    """4.000 claves distintas se rechazan sin densificar la tabla."""
    import json

    datos = json.dumps([{f"c{i}": i} for i in range(4000)]).encode()
    with pytest.raises(ValueError, match="1000 columnas"):
        leer_archivo("x.json", datos)


def test_secretos_fuera_de_log_y_exportacion():
    """PWD en el log y parámetros firmados en la dirección, tapados."""
    assert "CLAVE" not in _redactar_secretos("fallo PWD=CLAVE;SERVER=x")
    assert "CLAVE" not in _redactar_secretos("postgres://u:CLAVE@h/bd")
    limpia = _limpiar_direccion("https://x.es/d?key=1&sig=2&X-Amz-Signature=3&ok=4")
    assert limpia == "https://x.es/d?ok=4"


def test_sqlite_ruta_con_interrogante_no_es_parametro():
    """«?uri=true» en la ruta SQLite no se convierte en parámetro URL."""
    url = construir_url_bd("sqlite", base_datos="/tmp/x.db?uri=true&mode=ro")
    assert "?uri" not in url
    assert "%3Furi" in url


def test_interfaz_ids_seguros_y_grupos_accesibles(cliente):
    """Ids sin clave cruda, opcional visible y foco de grupo."""
    html = cliente.get("/").text
    assert "const idSeguro" in html
    assert '"param-" + idSeguro(parametro.clave)' in html
    assert '" (opcional)"' in html
    assert 'aria-describedby="ayuda-param-' in html
    assert "control.querySelector('input[type=\"checkbox\"]')" in html
    assert "@media (max-width:480px)" in html
    assert "overflow-wrap:anywhere" in html
