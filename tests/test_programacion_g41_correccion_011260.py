"""Corrección P3-resto2 G4.1 tras re-QA ciega entera 0.11.259.

0 defectos / 1 parcial (punto 16): los dos «probar» de escritura
(exportar-bd/probar y exportar-copia-bd/probar) respondían 200
ignorando ``guardar_llave: true`` en silencio, contra lo que
declaraba ``BaseDatosEntrada``, y la vista previa API ignoraba la
casilla ya marcada que envía la interfaz con una nota que decía
«al cargar puedes marcar guardarla».

Barrido: todo camino que recibe ``guardar_llave`` lo honra
guardando al cargar (BD/API), lo declara en su nota (vista previa
API: todavía no, surtirá al cargar) o lo rechaza en llano diciendo
dónde sí (probar carga/escritura, previa, exportar, copia,
actualizar, recargar/subir archivo, URL y Sheets). Nunca silencio.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__, aplicacion
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from fabricas import ejecutar_api

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
CENTINELA = "llave-centinela-p3-resto2"
CLIENTES = (
    "nombre,canal,importe\n"
    "Lucía,web,20\nMarcos,tienda,45\nAna,web,10\n").encode()


class LlaveroFalso:
    def __init__(self):
        self.valores = {}

    def guardar(self, referencia, valor):
        self.valores[referencia] = valor

    def leer(self, referencia):
        return self.valores.get(referencia)

    def borrar(self, referencia):
        self.valores.pop(referencia, None)

    def tiene(self, referencia):
        return self.leer(referencia) is not None

    def descripcion(self):
        return "En el llavero falso de prueba."


@pytest.fixture()
def llavero():
    return LlaveroFalso()


@pytest.fixture()
def servicio(tmp_path, llavero):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/p3r2.db")
    yield Servicio(
        repo, retencion_cargas=0, llavero=llavero,
        dormir_pasada=lambda segundos: None)
    repo.cerrar()


@pytest.fixture()
def cliente(servicio):
    return TestClient(crear_app(servicio))


def _proyecto_con_salida_e_informe(cliente):
    proyecto = cliente.post(
        "/api/proyectos", json={"nombre": "Barrido llaves"}).json()
    pid = proyecto["id"]
    cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={"archivo": ("clientes.csv", CLIENTES, "text/csv")})
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    nodo = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida_nodo = {
        "id": "nodo-salida", "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "Clientes",
        "parametros": {}, "x": 40.0, "y": 460.0}
    conexion = {
        "id": "c1", "origen_id": nodo["id"],
        "destino_id": "nodo-salida", "salida": "correcta",
        "puerto": 0}
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/flujo",
        json={"nodos": flujo["nodos"] + [salida_nodo],
              "conexiones": [conexion]})
    assert respuesta.status_code == 200, respuesta.text
    ejecutar_api(cliente, pid)
    salida = cliente.get(
        f"/api/proyectos/{pid}/salidas").json()[0]
    informe = cliente.post(
        f"/api/proyectos/{pid}/informes", json={
            "nombre": "Ventas por canal",
            "salida_id": salida["id"], "agrupar": ["canal"],
            "medida": "sumar", "campo_medida": "importe"})
    assert informe.status_code == 201, informe.text
    return pid, salida, informe.json()


def test_version_011260():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_probar_escritura_rechaza_casilla_y_sin_ella_ok(
        cliente, tmp_path, llavero):
    """El parcial: los dos probar de escritura, con y sin casilla."""
    pid, salida, informe = _proyecto_con_salida_e_informe(cliente)
    conexion = {
        "tipo": "sqlite",
        "base_datos": str(tmp_path / "destino.db"),
        "contrasena": CENTINELA}
    bases = [
        f"/api/proyectos/{pid}/salidas/{salida['id']}"
        "/exportar-bd/probar",
        f"/api/proyectos/{pid}/informes/{informe['id']}"
        "/exportar-copia-bd/probar",
    ]
    for base in bases:
        con = cliente.post(
            base, json={**conexion, "guardar_llave": True})
        assert con.status_code == 400, (base, con.text)
        texto = con.json()["detail"]
        assert "no guarda ninguna llave" in texto
        assert "separada de traer datos" in texto
        assert "«Llaves de fuentes»" in texto
        assert "No se ha escrito ni guardado nada" in texto
        assert CENTINELA not in con.text
        sin = cliente.post(
            base, json={**conexion, "guardar_llave": False})
        assert sin.status_code == 200, (base, sin.text)
        assert sin.json()["ok"] is True
        assert CENTINELA not in sin.text
    assert llavero.valores == {}


def test_barrido_http_guardar_llave_nunca_silencio(
        cliente, tmp_path, llavero, monkeypatch):
    pid, salida, informe = _proyecto_con_salida_e_informe(cliente)
    conexion = {
        "tipo": "sqlite",
        "base_datos": str(tmp_path / "destino2.db"),
        "contrasena": CENTINELA}
    escritura = {**conexion, "tabla_destino": "clientes",
                 "modo": "insertar", "clave": [],
                 "confirmado": True, "guardar_llave": True}
    rechazos = [
        # Probar carga BD.
        (f"/api/proyectos/{pid}/fuentes/base-datos/probar",
         {**conexion, "guardar_llave": True}),
        # Previa, exportar y copia BD.
        (f"/api/proyectos/{pid}/salidas/{salida['id']}"
         "/exportar-bd/previa", escritura),
        (f"/api/proyectos/{pid}/salidas/{salida['id']}"
         "/exportar-bd", escritura),
        (f"/api/proyectos/{pid}/informes/{informe['id']}"
         "/exportar-copia-bd", escritura),
        # Actualizar: casilla arriba y dentro de una contraseña.
        (f"/api/proyectos/{pid}/dashboard/actualizar-ahora",
         {"salida_id": salida["id"], "guardar_llave": True}),
        (f"/api/proyectos/{pid}/dashboard/actualizar-ahora",
         {"salida_id": salida["id"], "contrasenas": [{
             "nombre": "Clientes", "tabla": "clientes",
             "contrasena": CENTINELA, "guardar_llave": True}]}),
        # URL y Sheets: sin credencial que guardar.
        (f"/api/proyectos/{pid}/fuentes/url",
         {"direccion": "https://ejemplo.invalid/datos.csv",
          "guardar_llave": True}),
        (f"/api/proyectos/{pid}/fuentes/sheets",
         {"hoja_id": "x", "pestana": "Hoja1",
          "guardar_llave": True}),
    ]
    for ruta, cuerpo in rechazos:
        respuesta = cliente.post(ruta, json=cuerpo)
        assert respuesta.status_code == 400, (ruta, respuesta.text)
        texto = respuesta.json()["detail"]
        assert "no guarda ninguna llave" in texto, (ruta, texto)
        assert "«Llaves de fuentes»" in texto, (ruta, texto)
        assert CENTINELA not in respuesta.text
    # Recargar/subir archivo con la casilla en opciones.
    fuente_id = cliente.get(
        f"/api/proyectos/{pid}").json()["fuentes"][0]["id"]
    for ruta in (f"/api/proyectos/{pid}/fuentes",
                 f"/api/proyectos/{pid}/fuentes/{fuente_id}"
                 "/recargar"):
        respuesta = cliente.post(
            ruta,
            files={"archivo": ("otros.csv", CLIENTES, "text/csv")},
            data={"opciones": json.dumps(
                {"guardar_llave": True})})
        assert respuesta.status_code == 400, (ruta, respuesta.text)
        assert "no guarda ninguna llave" in \
            respuesta.json()["detail"]
    assert llavero.valores == {}


def test_vista_previa_api_declara_casilla_marcada_y_sin_marcar(
        servicio, llavero, monkeypatch):
    def leer_falso(direccion, clave=None, bloquear_internas=False):
        return ["fecha"], [{"fecha": "2026-12-01"}]

    monkeypatch.setattr(
        aplicacion.fuentes_web, "leer_api", leer_falso)
    direccion = "https://ejemplo.invalid/ventas"
    marcada = servicio.vista_previa_api(
        direccion, pide_clave=True, clave=CENTINELA,
        guardar_llave=True)
    nota = marcada["nota_clave"]
    assert "todavía no se ha guardado" in nota
    assert "tienes marcada «Guardar el token como llave de " \
        "esta fuente»" in nota
    assert "se guardará al cargar" in nota
    assert "en el llavero de este equipo" in nota
    assert "puedes marcar" not in nota
    assert llavero.valores == {}
    assert CENTINELA not in json.dumps(marcada)

    sin = servicio.vista_previa_api(
        direccion, pide_clave=True, clave=CENTINELA,
        guardar_llave=False)
    assert "no se guarda; al cargar puedes marcar" in \
        sin["nota_clave"]
    assert "«Llaves de fuentes»" in sin["nota_clave"]

    marcada_sin_token = servicio.vista_previa_api(
        direccion, pide_clave=False, clave="",
        guardar_llave=True)
    nota = marcada_sin_token["nota_clave"]
    assert "no se ha escrito token que guardar" in nota
    assert "no se ha guardado ninguna llave" in nota
    assert "al cargar, quedará guardado" in nota
    assert llavero.valores == {}


def test_vista_previa_api_http_pasa_la_casilla(
        cliente, llavero, monkeypatch):
    def leer_falso(direccion, clave=None, bloquear_internas=False):
        assert clave == CENTINELA
        return ["fecha"], [{"fecha": "2026-12-01"}]

    monkeypatch.setattr(
        aplicacion.fuentes_web, "leer_api", leer_falso)
    pid = cliente.post(
        "/api/proyectos", json={"nombre": "Previa API"}).json()["id"]
    cuerpo = {
        "direccion": "https://ejemplo.invalid/ventas",
        "pide_clave": True, "clave": CENTINELA}
    marcada = cliente.post(
        f"/api/proyectos/{pid}/fuentes/api/vista-previa",
        json={**cuerpo, "guardar_llave": True})
    assert marcada.status_code == 200, marcada.text
    assert "se guardará al cargar" in marcada.json()["nota_clave"]
    assert CENTINELA not in marcada.text
    sin = cliente.post(
        f"/api/proyectos/{pid}/fuentes/api/vista-previa",
        json={**cuerpo, "guardar_llave": False})
    assert sin.status_code == 200, sin.text
    assert "puedes marcar" in sin.json()["nota_clave"]
    assert llavero.valores == {}


def test_probar_carga_con_y_sin_casilla_servicio(
        servicio, llavero, monkeypatch):
    monkeypatch.setattr(
        aplicacion.bases_datos, "probar_conexion",
        lambda *a, **k: ["ventas"])
    datos = {
        "tipo": "postgres", "servidor": "93.184.216.34",
        "base_datos": "demo", "contrasena": CENTINELA}
    with pytest.raises(ValueError, match="Probar la conexión no "
                                         "guarda"):
        servicio.probar_base_datos(
            {**datos, "guardar_llave": True})
    sin = servicio.probar_base_datos(
        {**datos, "guardar_llave": False})
    assert sin["ok"] is True
    assert "al probar no se ha guardado" in sin["mensaje"]
    assert CENTINELA not in json.dumps(sin)
    assert llavero.valores == {}


def test_textos_interfaz_probar_y_vista_previa_no_guardan():
    html = " ".join(HTML.split())
    assert "al cargar la tabla (probar la conexión no la " \
        "guarda todavía)" in html
    assert "al cargar (la vista previa no lo guarda todavía" \
        in html
    assert html.count("nunca en el proyecto ni en copias") >= 2
