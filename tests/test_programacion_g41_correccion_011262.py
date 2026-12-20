"""Corrección P3-resto4 G4.1 tras re-QA ciega entera 0.11.261.

0 defectos / 1 parcial (punto 16): la casilla como extra JSON
en caminos sin campo declarado (crear proyecto, duplicar,
crear programación, activar, ejecutar, ejecutar-ahora) y
anidada en diccionarios libres (``opciones.a``, ``definicion``
del nombre previsto de exportación) se ignoraba en silencio.

Guardia central del cuerpo JSON en ``/api/`` y ``/auth/``:
escaneo de ``guardar_llave`` a cualquier nivel; el campo
declarado de cada camino pasa a su lógica (honra, declara o
rechaza como siempre) y el resto marcado se rechaza en llano
diciendo dónde sí se guarda, sin aplicar nada; raro es error
de forma con la vara JSON del campo declarado (nulo y
espacios incluidos); sin marcar pasa. Datos legítimos: la
columna llamada así dentro de un archivo que se carga y la
clave directa de cada fila de ``ejemplos`` al deducir son
datos, no casilla; ``definicion``/``opciones``/``parametros``
y el extra de acción no tienen excepción.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from fabricas import ejecutar_api, esperar_ejecucion

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
CENTINELA = "llave-centinela-p3-resto4"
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
    repo = crear_repositorio(f"sqlite:///{tmp_path}/p3r4.db")
    yield Servicio(
        repo, retencion_cargas=0, llavero=llavero,
        dormir_pasada=lambda segundos: None)
    repo.cerrar()


@pytest.fixture()
def cliente(servicio):
    return TestClient(crear_app(servicio))


def _proyecto_con_salida(cliente):
    pid = cliente.post(
        "/api/proyectos", json={"nombre": "Extra JSON"}).json()["id"]
    subida = cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={"archivo": ("clientes.csv", CLIENTES, "text/csv")})
    assert subida.status_code == 201, subida.text
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    nodo = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida_nodo = {
        "id": "nodo-salida", "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "Clientes",
        "parametros": {}, "x": 40.0, "y": 460.0}
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/flujo",
        json={"nodos": flujo["nodos"] + [salida_nodo],
              "conexiones": [{
                  "id": "c1", "origen_id": nodo["id"],
                  "destino_id": "nodo-salida",
                  "salida": "correcta", "puerto": 0}]})
    assert respuesta.status_code == 200, respuesta.text
    ejecutar_api(cliente, pid)
    salida = cliente.get(f"/api/proyectos/{pid}/salidas").json()[0]
    return pid, salida, nodo, subida.json()["id"]


def _assert_rechazo_guardia(respuesta, codigo=400):
    assert respuesta.status_code == codigo, respuesta.text
    texto = respuesta.json()["detail"]
    if codigo == 400:
        assert "no guarda ninguna llave" in texto, texto
        assert "se ignoraría" in texto, texto
    else:
        assert "no tiene la forma esperada" in texto, texto
    assert "«Llaves de fuentes»" in texto, texto
    assert "No se ha guardado nada" in texto, texto
    assert CENTINELA not in respuesta.text


def test_version_011262():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_extra_json_caminos_qa_nunca_silencio(cliente, llavero):
    """El parcial: crear/duplicar/programar/activar/ejecutar."""
    pid, salida, nodo, _fuente = _proyecto_con_salida(cliente)
    antes = len(cliente.get("/api/proyectos").json())
    # Crear proyecto: marcada, rara y nula rechazan sin crear;
    # sin marcar crea como siempre.
    for valor in (True, 1, "true"):
        _assert_rechazo_guardia(cliente.post(
            "/api/proyectos",
            json={"nombre": "No", "guardar_llave": valor}))
    for raro in ("si", None, " true ", 2, [True], {"a": 1}):
        _assert_rechazo_guardia(cliente.post(
            "/api/proyectos",
            json={"nombre": "No", "guardar_llave": raro}), 422)
    assert len(cliente.get("/api/proyectos").json()) == antes
    creado = cliente.post(
        "/api/proyectos",
        json={"nombre": "Sí", "guardar_llave": False})
    assert creado.status_code == 201, creado.text
    # Duplicar: marcada no duplica; sin marcar duplica.
    _assert_rechazo_guardia(cliente.post(
        f"/api/proyectos/{pid}/duplicar",
        json={"con_datos": True, "guardar_llave": True}))
    assert len(cliente.get("/api/proyectos").json()) == antes + 1
    duplicado = cliente.post(
        f"/api/proyectos/{pid}/duplicar",
        json={"con_datos": False, "guardar_llave": "false"})
    assert duplicado.status_code == 201, duplicado.text
    # Crear programación: marcada y «si» rechazan sin crear.
    base_prog = f"/api/proyectos/{pid}/programaciones"
    datos_prog = {
        "nombre": "Cada mañana", "frecuencia": "diaria",
        "hora": "07:30"}
    _assert_rechazo_guardia(cliente.post(
        base_prog, json={**datos_prog, "guardar_llave": True}))
    _assert_rechazo_guardia(cliente.post(
        base_prog, json={**datos_prog, "guardar_llave": "si"}),
        422)
    assert cliente.get(base_prog).json()["programaciones"] == []
    programacion = cliente.post(
        base_prog, json={**datos_prog, "guardar_llave": 0})
    assert programacion.status_code == 201, programacion.text
    prog_id = programacion.json()["id"]
    # Activar: marcada no activa; sin marcar activa.
    activar = f"{base_prog}/{prog_id}/activar"
    pausada = cliente.post(activar, json={"activa": False})
    assert pausada.status_code == 200, pausada.text
    _assert_rechazo_guardia(cliente.post(
        activar, json={"activa": True, "guardar_llave": True}))
    estado = cliente.get(base_prog).json()["programaciones"][0]
    assert estado["activa"] is False, estado
    activada = cliente.post(
        activar, json={"activa": True, "guardar_llave": False})
    assert activada.status_code == 200, activada.text
    assert cliente.get(base_prog).json()["programaciones"][0]["activa"] is True
    # Ejecutar transformación y ejecutar-ahora.
    _assert_rechazo_guardia(cliente.post(
        f"/api/proyectos/{pid}/ejecutar",
        json={"guardar_llave": True}))
    _assert_rechazo_guardia(cliente.post(
        f"/api/proyectos/{pid}/ejecutar",
        json={"guardar_llave": "si"}), 422)
    ejecutada = cliente.post(
        f"/api/proyectos/{pid}/ejecutar",
        json={"guardar_llave": False})
    assert ejecutada.status_code == 202, ejecutada.text
    esperar_ejecucion(cliente, pid)
    ahora = f"{base_prog}/{prog_id}/ejecutar-ahora"
    _assert_rechazo_guardia(cliente.post(
        ahora, json={"guardar_llave": True}))
    _assert_rechazo_guardia(cliente.post(
        ahora, json={"guardar_llave": None}), 422)
    pasada = cliente.post(ahora, json={"guardar_llave": False})
    assert pasada.status_code == 200, pasada.text
    assert llavero.valores == {}


def test_extra_json_todo_camino_y_metodo(cliente, llavero):
    """GET/DELETE/auth y extra en cualquier acción, sin aplicar."""
    pid, salida, nodo, _fuente = _proyecto_con_salida(cliente)
    _assert_rechazo_guardia(cliente.request(
        "GET", "/api/proyectos", json={"guardar_llave": True}))
    sin = cliente.request(
        "GET", "/api/proyectos", json={"guardar_llave": False})
    assert sin.status_code == 200, sin.text
    _assert_rechazo_guardia(cliente.request(
        "DELETE", f"/api/proyectos/{pid}",
        json={"guardar_llave": True}))
    assert cliente.get(f"/api/proyectos/{pid}").status_code == 200
    _assert_rechazo_guardia(cliente.post(
        "/api/cuenta/login",
        json={"correo": "a@b.es", "contrasena": CENTINELA,
              "guardar_llave": True}))
    _assert_rechazo_guardia(cliente.post(
        "/auth/google/desconectar", json={"guardar_llave": 1}))
    # En otro método ni el camino con campo declarado honra.
    _assert_rechazo_guardia(cliente.request(
        "GET", f"/api/proyectos/{pid}/fuentes/url",
        json={"guardar_llave": True}))
    # Anidada en lista y en diccionario libre de una acción.
    _assert_rechazo_guardia(cliente.post(
        "/api/proyectos",
        json={"nombre": "No",
              "descripcion": "x",
              "extra": [{"guardar_llave": True}]}))
    assert llavero.valores == {}


def test_anidada_diccionarios_libres_nunca_silencio(
        cliente, llavero):
    """``definicion``/``parametros``/flujo: anidada rechaza."""
    pid, salida, nodo, fuente_id = _proyecto_con_salida(cliente)
    # Nombre previsto de exportación con definicion marcada.
    nombre = (f"/api/proyectos/{pid}/dashboard/paneles/no-esta"
              "/nombre-previsto-exportacion")
    _assert_rechazo_guardia(cliente.post(
        nombre, json={"definicion": {"guardar_llave": True}}))
    _assert_rechazo_guardia(cliente.post(
        nombre, json={"definicion": {"a": {
            "guardar_llave": "si"}}}), 422)
    sin = cliente.post(
        nombre, json={"definicion": {"guardar_llave": False}})
    assert "no guarda ninguna llave" not in sin.text, sin.text
    # Previa de impacto: más hondo que parametros, y la forma
    # JSON de la declarada en parametros (nulo/espacios).
    previa = f"/api/proyectos/{pid}/nodos/previa-impacto"
    cuerpo = {"accion": "filtrar", "parametros": {},
              "entradas": [nodo["id"]]}
    _assert_rechazo_guardia(cliente.post(
        previa,
        json={**cuerpo,
              "parametros": {"a": {"guardar_llave": True}}}))
    for raro in (None, " true "):
        _assert_rechazo_guardia(cliente.post(
            previa,
            json={**cuerpo,
                  "parametros": {"guardar_llave": raro}}), 422)
    # El nombre de columna como valor no es casilla.
    valor_columna = cliente.post(
        previa,
        json={**cuerpo,
              "parametros": {"columna": "guardar_llave"}})
    assert "no guarda ninguna llave" not in \
        valor_columna.text, valor_columna.text
    # Flujo: parametros de un nodo con la casilla marcada.
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    nodos = [dict(n) for n in flujo["nodos"]]
    nodos[0] = {**nodos[0],
                "parametros": {"guardar_llave": True}}
    _assert_rechazo_guardia(cliente.put(
        f"/api/proyectos/{pid}/flujo",
        json={"nodos": nodos,
              "conexiones": flujo["conexiones"]}))
    assert llavero.valores == {}


def test_opciones_anidada_subir_recargar(cliente, llavero):
    """``opciones.a`` marcada o rara rechaza; sin marcar pasa."""
    pid = cliente.post(
        "/api/proyectos", json={"nombre": "Opciones"}).json()["id"]
    base = f"/api/proyectos/{pid}/fuentes"
    subida = cliente.post(
        base,
        files={"archivo": ("clientes.csv", CLIENTES, "text/csv")})
    assert subida.status_code == 201, subida.text
    fuente_id = subida.json()["id"]
    otros = b"nombre,canal,importe\nLucia,web,21\n"
    for ruta in (base, f"{base}/{fuente_id}/recargar"):
        for opciones in (
                {"a": {"guardar_llave": True}},
                {"a": [{"guardar_llave": 1}]},
                {"a": {"b": {"guardar_llave": "true"}}}):
            respuesta = cliente.post(
                ruta,
                files={"archivo": ("otros.csv", otros,
                                   "text/csv")},
                data={"opciones": json.dumps(opciones)})
            assert respuesta.status_code == 400, (
                ruta, opciones, respuesta.text)
            assert "no guarda ninguna llave" in \
                respuesta.json()["detail"]
        rara = cliente.post(
            ruta,
            files={"archivo": ("otros.csv", otros, "text/csv")},
            data={"opciones": json.dumps(
                {"a": {"guardar_llave": "si"}})})
        assert rara.status_code == 400, rara.text
        assert "no tiene la forma esperada" in \
            rara.json()["detail"]
    detalle = cliente.get(f"/api/proyectos/{pid}").json()
    assert [f["id"] for f in detalle["fuentes"]] == [fuente_id]
    sin = cliente.post(
        f"{base}/{fuente_id}/recargar",
        files={"archivo": ("clientes.csv", CLIENTES, "text/csv")},
        data={"opciones": json.dumps(
            {"a": {"guardar_llave": False}})})
    assert sin.status_code == 200, sin.text
    assert llavero.valores == {}


def test_datos_legitimos_columna_guardar_llave(
        cliente, llavero):
    """Columna de datos así llamada carga y deduce sin romperse."""
    pid, salida, nodo, _fuente = _proyecto_con_salida(cliente)
    # Archivo CSV y JSON con la columna y valores raros de celda.
    csv_datos = "guardar_llave,importe\ntrue,3\nsi,4\n2,5\n"
    subida = cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={"archivo": ("datos.csv", csv_datos, "text/csv")})
    assert subida.status_code == 201, subida.text
    json_datos = json.dumps([
        {"guardar_llave": True, "importe": 3},
        {"guardar_llave": "si", "importe": 4},
        {"guardar_llave": None, "importe": 5}])
    subida_json = cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={"archivo": ("datos.json", json_datos,
                           "application/json")})
    assert subida_json.status_code == 201, subida_json.text
    # Fila de ejemplos: la clave directa es la columna de los
    # datos de ejemplo, con cualquier valor de celda.
    deducir = f"/api/proyectos/{pid}/deducir-ejemplos"
    cuerpo = {
        "entrada_nodo_id": nodo["id"],
        "nueva_columna": "otra",
        "ejemplos": [
            {"fila": 0, "valor": "LUCÍA",
             "guardar_llave": "si"},
            {"fila": 1, "valor": "MARCOS",
             "guardar_llave": 2}]}
    deduccion = cliente.post(deducir, json=cuerpo)
    assert deduccion.status_code == 200, deduccion.text
    # Pero el extra de la acción y lo más hondo que la fila sí
    # son casilla y rechazan.
    _assert_rechazo_guardia(cliente.post(
        deducir, json={**cuerpo, "guardar_llave": True}))
    hondo = {
        **cuerpo,
        "ejemplos": [{"fila": 0, "valor": "LUCÍA",
                      "a": {"guardar_llave": True}}]}
    _assert_rechazo_guardia(cliente.post(deducir, json=hondo))
    assert llavero.valores == {}


def test_declarados_pasan_a_su_logica(cliente, tmp_path, llavero):
    """Con campo declarado: honra/declara/rechaza como siempre."""
    pid, salida, nodo, _fuente = _proyecto_con_salida(cliente)
    # Cargar BD SQLite con casilla: pasa la guardia y la
    # respuesta declara que ahí no se guarda (aviso_llave).
    conexion = {
        "tipo": "sqlite",
        "base_datos": str(tmp_path / "origen.db"),
        "tabla": "ventas", "contrasena": CENTINELA}
    import sqlite3
    with sqlite3.connect(tmp_path / "origen.db") as bd:
        bd.execute("create table ventas (importe integer)")
        bd.execute("insert into ventas values (7)")
    carga = cliente.post(
        f"/api/proyectos/{pid}/fuentes/base-datos",
        json={**conexion, "guardar_llave": True})
    assert carga.status_code == 201, carga.text
    assert "se ignoraría" not in carga.text
    assert CENTINELA not in carga.text
    # Probar BD y URL marcadas: rechazo propio, no el genérico.
    for ruta, cuerpo in (
            (f"/api/proyectos/{pid}/fuentes/base-datos/probar",
             {**conexion, "guardar_llave": True}),
            (f"/api/proyectos/{pid}/fuentes/url",
             {"direccion": "https://ejemplo.invalid/d.csv",
              "guardar_llave": True}),
            (f"/api/proyectos/{pid}/salidas/{salida['id']}/foto",
             {"guardar_llave": True})):
        respuesta = cliente.post(ruta, json=cuerpo)
        assert respuesta.status_code == 400, (ruta, respuesta.text)
        assert "no guarda ninguna llave" in \
            respuesta.json()["detail"], (ruta, respuesta.text)
        assert "se ignoraría" not in respuesta.text, ruta
    # Rara en declarada: forma llana 422, como siempre.
    rara = cliente.post(
        f"/api/proyectos/{pid}/fuentes/url",
        json={"direccion": "https://ejemplo.invalid/d.csv",
              "guardar_llave": None})
    assert rara.status_code == 422, rara.text
    assert "casilla de guardar la llave" in rara.json()["detail"]
    # Actualizar: contrasenas[].guardar_llave marcada rechaza
    # en su lógica; anidada más hondo, en la guardia.
    actualizar = f"/api/proyectos/{pid}/dashboard/actualizar-ahora"
    respuesta = cliente.post(actualizar, json={
        "salida_id": salida["id"],
        "contrasenas": [{
            "nombre": "Clientes", "contrasena": CENTINELA,
            "guardar_llave": True}]})
    assert respuesta.status_code == 400, respuesta.text
    assert "se ignoraría" not in respuesta.text
    assert CENTINELA not in respuesta.text
    _assert_rechazo_guardia(cliente.post(actualizar, json={
        "salida_id": salida["id"],
        "contrasenas": [{
            "nombre": "Clientes",
            "a": {"guardar_llave": True}}]}))
    assert llavero.valores == {}
