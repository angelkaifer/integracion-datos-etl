"""Corrección P3-resto3 G4.1 tras re-QA ciega entera 0.11.260.

0 defectos / 1 parcial (punto 16): subir y recargar ignoraban en
silencio ``guardar_llave=true`` como campo de formulario suelto
(201/200); solo rechazaban dentro del JSON ``opciones``.

Barrido completo de transportes: campo suelto en los ocho
multipart con archivo (subir, recargar, importar, revisar,
restaurar y probar copia local y de cuenta), casilla en la
dirección (query) en cualquier ruta de acción, formulario
urlencoded/multipart hacia los endpoints JSON (BD/API, URL,
Sheets, actualizar, probar, previa, exportar: 422 en llano,
nunca silencio), JSON extra en exportar/previa/foto donde no
había campo declarado y anidada en ``parametros`` de la previa
de impacto. Tipos raros con la misma vara en todo transporte:
«true»/1 marcada, «false»/0 sin marcar (antes un «false» en
texto dentro de ``opciones`` contaba como marcada), «si» error
de forma en llano. Sin casilla, todo como siempre.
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
CENTINELA = "llave-centinela-p3-resto3"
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
    repo = crear_repositorio(f"sqlite:///{tmp_path}/p3r3.db")
    yield Servicio(
        repo, retencion_cargas=0, llavero=llavero,
        dormir_pasada=lambda segundos: None)
    repo.cerrar()


@pytest.fixture()
def cliente(servicio):
    return TestClient(crear_app(servicio))


def _proyecto_con_salida_e_informe(cliente):
    proyecto = cliente.post(
        "/api/proyectos", json={"nombre": "Barrido suelto"}).json()
    pid = proyecto["id"]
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
    return pid, salida, informe.json(), nodo


def test_version_011261():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_subir_recargar_campo_suelto_opciones_y_sin_casilla(
        cliente, llavero):
    """El parcial: campo suelto marcado rechaza como opciones."""
    pid = cliente.post(
        "/api/proyectos", json={"nombre": "Suelto"}).json()["id"]
    base = f"/api/proyectos/{pid}/fuentes"
    # Sin casilla, como siempre.
    subida = cliente.post(
        base,
        files={"archivo": ("clientes.csv", CLIENTES, "text/csv")})
    assert subida.status_code == 201, subida.text
    fuente_id = subida.json()["id"]
    recarga = f"{base}/{fuente_id}/recargar"
    otros = b"nombre,canal,importe\nLucia,web,21\n"
    for ruta in (base, recarga):
        for valor in ("true", "1", "yes", "on"):
            respuesta = cliente.post(
                ruta,
                files={"archivo": ("otros.csv", otros, "text/csv")},
                data={"guardar_llave": valor})
            assert respuesta.status_code == 400, (
                ruta, valor, respuesta.text)
            texto = respuesta.json()["detail"]
            assert "no guarda ninguna llave" in texto
            assert "«Llaves de fuentes»" in texto
            assert "No se ha guardado nada" in texto
        # Dentro de opciones, marcada en cualquier tipo válido.
        for valor in (True, 1, "true"):
            respuesta = cliente.post(
                ruta,
                files={"archivo": ("otros.csv", otros, "text/csv")},
                data={"opciones": json.dumps(
                    {"guardar_llave": valor})})
            assert respuesta.status_code == 400, (
                ruta, valor, respuesta.text)
            assert "no guarda ninguna llave" in \
                respuesta.json()["detail"]
        # Tipo raro: forma en llano, nunca silencio ni adivinanza.
        for raro in ("si", ""):
            respuesta = cliente.post(
                ruta,
                files={"archivo": ("otros.csv", otros,
                                   "text/csv")},
                data={"guardar_llave": raro})
            assert respuesta.status_code == 400, respuesta.text
            assert "casilla de guardar la llave no tiene la " \
                "forma esperada" in respuesta.json()["detail"]
        # Repetida: cualquier marcada manda, no la última.
        respuesta = cliente.post(
            ruta,
            files=[("archivo", ("otros.csv", otros, "text/csv")),
                   ("guardar_llave", (None, "true")),
                   ("guardar_llave", (None, "false"))])
        assert respuesta.status_code == 400, respuesta.text
        assert "no guarda ninguna llave" in \
            respuesta.json()["detail"]
        respuesta = cliente.post(
            ruta,
            files={"archivo": ("otros.csv", otros, "text/csv")},
            data={"opciones": json.dumps({"guardar_llave": "si"})})
        assert respuesta.status_code == 400, respuesta.text
        assert "no tiene la forma esperada" in \
            respuesta.json()["detail"]
    # Nada se subió ni se recargó con la casilla marcada.
    detalle = cliente.get(f"/api/proyectos/{pid}").json()
    assert [f["id"] for f in detalle["fuentes"]] == [fuente_id]
    assert len(detalle["fuentes"][0].get("cargas") or []) <= 1
    # Sin marcar, suelto u opciones, como siempre: 201 y 200.
    subida2 = cliente.post(
        base,
        files={"archivo": ("otros.csv", otros, "text/csv")},
        data={"guardar_llave": "false",
              "opciones": json.dumps({"guardar_llave": "false"})})
    assert subida2.status_code == 201, subida2.text
    recarga2 = cliente.post(
        recarga,
        files={"archivo": ("clientes.csv", CLIENTES, "text/csv")},
        data={"guardar_llave": "0",
              "opciones": json.dumps({"guardar_llave": 0})})
    assert recarga2.status_code == 200, recarga2.text
    assert llavero.valores == {}


def test_barrido_multipart_otros_campo_suelto(cliente, llavero):
    """Importar/revisar y copias: el campo suelto tampoco se ignora."""
    archivo = {"archivo": ("x.zip", b"no-es-zip", "application/zip")}
    for ruta, accion in (
            ("/api/proyectos/importar/revisar",
             "Revisar un proyecto importado"),
            ("/api/proyectos/importar", "Importar un proyecto"),
            ("/api/copia/probar", "Probar una copia"),
            ("/api/copia/restaurar", "Restaurar una copia"),
            ("/api/cuenta/copia/probar",
             "Probar la copia de tu cuenta"),
            ("/api/cuenta/restaurar",
             "Restaurar la copia de tu cuenta")):
        respuesta = cliente.post(
            ruta, files=archivo, data={"guardar_llave": "true"})
        assert respuesta.status_code == 400, (ruta, respuesta.text)
        texto = respuesta.json()["detail"]
        assert texto.startswith(accion), (ruta, texto)
        assert "no guarda ninguna llave" in texto
        assert "«Llaves de fuentes»" in texto
        # Sin casilla: el error de siempre, ajeno a la casilla.
        sin = cliente.post(ruta, files=archivo)
        assert "no guarda ninguna llave" not in sin.text, (
            ruta, sin.text)
        rara = cliente.post(
            ruta, files=archivo, data={"guardar_llave": "si"})
        assert rara.status_code == 400, (ruta, rara.text)
        assert "no tiene la forma esperada" in \
            rara.json()["detail"]
    assert llavero.valores == {}


def test_barrido_query_guardar_llave_nunca_silencio(
        cliente, tmp_path, llavero):
    """La casilla en la dirección rechaza en todo camino de acción."""
    pid, salida, informe, nodo = \
        _proyecto_con_salida_e_informe(cliente)
    conexion = {
        "tipo": "sqlite",
        "base_datos": str(tmp_path / "destino.db"),
        "contrasena": CENTINELA}
    marcados = [
        ("get", f"/api/proyectos/{pid}/exportar", None),
        ("get", f"/api/proyectos/{pid}/salidas/{salida['id']}"
                "/descargar?formato=csv", None),
        ("get", f"/api/proyectos/{pid}/nodos/{nodo['id']}"
                "/vista-previa", None),
        ("get", "/api/copia", None),
        ("get", "/api/llaves-fuentes", None),
        ("post", f"/api/proyectos/{pid}/fuentes/url",
         {"direccion": "https://ejemplo.invalid/datos.csv"}),
        ("post", f"/api/proyectos/{pid}/fuentes/sheets",
         {"hoja_id": "x", "pestana": "Hoja1"}),
        ("post", f"/api/proyectos/{pid}/fuentes/api",
         {"direccion": "https://ejemplo.invalid/ventas"}),
        ("post", f"/api/proyectos/{pid}/fuentes/api/vista-previa",
         {"direccion": "https://ejemplo.invalid/ventas"}),
        ("post", f"/api/proyectos/{pid}/fuentes/base-datos",
         conexion),
        ("post", f"/api/proyectos/{pid}/fuentes/base-datos/probar",
         conexion),
        ("post", f"/api/proyectos/{pid}/dashboard"
                 "/actualizar-ahora",
         {"salida_id": salida["id"]}),
        ("post", f"/api/proyectos/{pid}/salidas/{salida['id']}"
                 "/exportar-bd/probar", conexion),
        ("post", f"/api/proyectos/{pid}/salidas/{salida['id']}"
                 "/exportar-bd/previa",
         {**conexion, "tabla_destino": "c", "modo": "insertar"}),
        ("post", f"/api/proyectos/{pid}/informes/{informe['id']}"
                 "/exportar-copia", {"formato": "csv"}),
        ("post", f"/api/proyectos/{pid}/nodos/previa-impacto",
         {"accion": "filtrar", "parametros": {},
          "entradas": [nodo["id"]]}),
    ]
    for metodo, ruta, cuerpo in marcados:
        separador = "&" if "?" in ruta else "?"
        respuesta = getattr(cliente, metodo)(
            ruta + separador + "guardar_llave=true",
            **({"json": cuerpo} if cuerpo is not None else {}))
        assert respuesta.status_code == 400, (
            ruta, respuesta.text)
        texto = respuesta.json()["detail"]
        assert "no viaja en la dirección" in texto, (ruta, texto)
        assert "«Llaves de fuentes»" in texto
        assert CENTINELA not in respuesta.text
    # Repetida con una marcada también rechaza; rara, forma llana.
    repetida = cliente.get(
        f"/api/proyectos/{pid}/exportar"
        "?guardar_llave=false&guardar_llave=1")
    assert repetida.status_code == 400, repetida.text
    rara = cliente.get(
        f"/api/proyectos/{pid}/exportar?guardar_llave=si")
    assert rara.status_code == 422, rara.text
    assert "no tiene la forma esperada" in rara.json()["detail"]
    # Sin marcar en la dirección, como siempre.
    for valor in ("false", "0", "no", "off"):
        respuesta = cliente.get(
            f"/api/proyectos/{pid}/exportar"
            f"?guardar_llave={valor}")
        assert respuesta.status_code == 200, (valor, respuesta.text)
    assert llavero.valores == {}


def test_formulario_hacia_json_nunca_silencio(
        cliente, tmp_path, llavero):
    """Form/multipart a endpoints JSON: 422 en llano, no se aplica."""
    pid, salida, informe, nodo = \
        _proyecto_con_salida_e_informe(cliente)
    conexion = {
        "tipo": "sqlite",
        "base_datos": str(tmp_path / "destino.db"),
        "contrasena": CENTINELA, "guardar_llave": "true"}
    rutas = [
        (f"/api/proyectos/{pid}/fuentes/url",
         {"direccion": "https://ejemplo.invalid/d.csv",
          "guardar_llave": "true"}),
        (f"/api/proyectos/{pid}/fuentes/sheets",
         {"hoja_id": "x", "pestana": "Hoja1",
          "guardar_llave": "true"}),
        (f"/api/proyectos/{pid}/fuentes/api",
         {"direccion": "https://ejemplo.invalid/v",
          "guardar_llave": "true"}),
        (f"/api/proyectos/{pid}/fuentes/api/vista-previa",
         {"direccion": "https://ejemplo.invalid/v",
          "guardar_llave": "true"}),
        (f"/api/proyectos/{pid}/fuentes/base-datos", conexion),
        (f"/api/proyectos/{pid}/fuentes/base-datos/probar",
         conexion),
        (f"/api/proyectos/{pid}/dashboard/actualizar-ahora",
         {"salida_id": salida["id"], "guardar_llave": "true"}),
        (f"/api/proyectos/{pid}/salidas/{salida['id']}"
         "/exportar-bd/probar", conexion),
        (f"/api/proyectos/{pid}/salidas/{salida['id']}"
         "/exportar-bd", conexion),
        (f"/api/proyectos/{pid}/informes/{informe['id']}"
         "/exportar-copia",
         {"formato": "csv", "guardar_llave": "true"}),
        (f"/api/proyectos/{pid}/nodos/previa-impacto",
         {"accion": "filtrar", "guardar_llave": "true"}),
    ]
    for ruta, datos in rutas:
        for envio in ({"data": datos},
                      {"files": {
                          clave: (None, valor)
                          for clave, valor in datos.items()}}):
            respuesta = cliente.post(ruta, **envio)
            assert respuesta.status_code == 422, (
                ruta, envio.keys(), respuesta.text)
            assert CENTINELA not in respuesta.text
    assert llavero.valores == {}


def test_exportar_previa_foto_json_extra_y_anidada(
        cliente, llavero):
    """Exportar/previa/foto sin campo declarado: ya no se ignora."""
    pid, salida, informe, nodo = \
        _proyecto_con_salida_e_informe(cliente)
    # Exportar copia de informe y foto de salida, con y sin.
    copia = f"/api/proyectos/{pid}/informes/{informe['id']}" \
            "/exportar-copia"
    con = cliente.post(
        copia, json={"formato": "csv", "guardar_llave": True})
    assert con.status_code == 400, con.text
    assert "Exportar una copia no guarda ninguna llave" in \
        con.json()["detail"]
    assert "No se ha exportado ni guardado nada" in \
        con.json()["detail"]
    sin = cliente.post(
        copia, json={"formato": "csv", "guardar_llave": False})
    assert sin.status_code == 200, sin.text
    foto = f"/api/proyectos/{pid}/salidas/{salida['id']}/foto"
    con = cliente.post(foto, json={"guardar_llave": True})
    assert con.status_code == 400, con.text
    assert "no guarda ninguna llave" in con.json()["detail"]
    sin = cliente.post(
        foto, json={"nombre": "cierre", "guardar_llave": False})
    assert sin.status_code == 201, sin.text
    # Exportar del Dashboard: las siete rutas rechazan antes de
    # mirar el panel; sin casilla manda el error de siempre.
    for sufijo in ("foto-exportacion", "preparar-exportacion",
                   "nombre-previsto-exportacion", "exportar-pdf",
                   "exportar-png", "exportar-html",
                   "exportar-datos"):
        ruta = f"/api/proyectos/{pid}/dashboard/paneles/no-esta" \
               f"/{sufijo}"
        con = cliente.post(ruta, json={"guardar_llave": True})
        assert con.status_code == 400, (sufijo, con.text)
        assert "Exportar no guarda ninguna llave" in \
            con.json()["detail"]
        sin = cliente.post(ruta, json={"guardar_llave": False})
        assert "no guarda ninguna llave" not in sin.text, (
            sufijo, sin.text)
    # Previa de impacto: arriba y anidada en parametros.
    previa = f"/api/proyectos/{pid}/nodos/previa-impacto"
    cuerpo = {"accion": "filtrar", "parametros": {},
              "entradas": [nodo["id"]]}
    for extra in ({"guardar_llave": True},
                  {"parametros": {"guardar_llave": True}},
                  {"parametros": {"guardar_llave": "true"}}):
        con = cliente.post(previa, json={**cuerpo, **extra})
        assert con.status_code == 400, (extra, con.text)
        assert "vista previa de un paso no guarda" in \
            con.json()["detail"]
    rara = cliente.post(
        previa,
        json={**cuerpo, "parametros": {"guardar_llave": "si"}})
    # 0.11.263: la guardia central juzga la forma en el cuerpo
    # JSON como el campo declarado: rara es 422 en llano.
    assert rara.status_code == 422, rara.text
    assert "no tiene la forma esperada" in rara.json()["detail"]
    sin = cliente.post(
        previa,
        json={**cuerpo, "guardar_llave": False,
              "parametros": {"guardar_llave": "false"}})
    assert "no guarda ninguna llave" not in sin.text, sin.text
    assert llavero.valores == {}


def test_tipos_raros_servicio_misma_vara(
        servicio, llavero, monkeypatch):
    """En el servicio, «false» no marca y «si» no se adivina."""
    pid = servicio.crear_proyecto("Tipos")["id"]
    fuente = servicio.subir_fuente(
        pid, "clientes.csv", CLIENTES,
        {"guardar_llave": "false"}, guardar_llave=False)
    assert fuente["id"]
    with pytest.raises(ValueError, match="no tiene la forma"):
        servicio.subir_fuente(
            pid, "otros.csv", b"a\n1\n",
            {"guardar_llave": "si"})
    with pytest.raises(ValueError, match="no guarda ninguna"):
        servicio.recargar_fuente(
            pid, fuente["id"], "clientes.csv", CLIENTES,
            guardar_llave="true")
    monkeypatch.setattr(
        aplicacion.bases_datos, "probar_conexion",
        lambda *a, **k: ["ventas"])
    datos = {
        "tipo": "postgres", "servidor": "93.184.216.34",
        "base_datos": "demo", "contrasena": CENTINELA}
    sin = servicio.probar_base_datos(
        {**datos, "guardar_llave": "false"})
    assert sin["ok"] is True
    with pytest.raises(ValueError, match="no tiene la forma"):
        servicio.probar_base_datos(
            {**datos, "guardar_llave": "si"})
    with pytest.raises(ValueError, match="no guarda ninguna"):
        servicio.probar_base_datos(
            {**datos, "guardar_llave": 1})
    assert llavero.valores == {}
