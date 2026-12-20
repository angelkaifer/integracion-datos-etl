"""F4 Grupo 4: «Actualizar ahora» manual y honesto (matriz 20 puntos).

D2 A (Angel, 2026-12-18): recarga las alimentadoras reconsultables
de la salida que se mira (URL/API/Sheets/BD de archivo desde lo
guardado; BD de servidor con su contraseña pedida en el momento y
nunca guardada), declara archivo/foto con enlace a Llegada y solo
reejecuta si ninguna reconsultable falló. Sin tocar Programar.
Sheets se siembra con el arnés simulado existente (cliente Google
falso); Sheets real queda declarado como hueco en el informe.
"""
import json
import shutil
import socket
import sqlite3
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__, aplicacion
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Carga, Columna, Fuente
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
FILAS3 = [
    {"fecha": "2026-12-01", "importe": 10},
    {"fecha": "2026-12-02", "importe": 20},
    {"fecha": "2026-12-03", "importe": 30},
]
FILAS4 = FILAS3 + [{"fecha": "2026-12-04", "importe": 40}]


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f4g4.db")
    yield Servicio(repo, retencion_cargas=0)
    repo.cerrar()


def _conectar(servicio, pid, fuente_ids):
    """Flujo fuente(s) -> (apilar) -> salida; devuelve salida_id."""
    flujo = servicio.obtener_flujo(pid)
    # Solo los nodos fuente: reconectar no duplica salida ni apilar.
    nodos = [n for n in flujo["nodos"] if n["tipo"] == "fuente"]
    conocidos = {n.get("fuente_id") for n in nodos if n["tipo"] == "fuente"}
    for indice, fuente_id in enumerate(fuente_ids):
        if fuente_id not in conocidos:
            nodos.append({
                "id": f"nodo-fuente-{indice}", "tipo": "fuente",
                "accion": None, "fuente_id": fuente_id,
                "nombre": "fuente", "parametros": {},
                "x": 40, "y": 40 + indice * 120})
    por_fuente = {n["fuente_id"]: n["id"] for n in nodos
                  if n["tipo"] == "fuente" and n.get("fuente_id")}
    destino = "salida-1"
    if len(fuente_ids) > 1:
        nodos.append({
            "id": "apilar-1", "tipo": "accion", "accion": "apilar",
            "fuente_id": None, "nombre": "Apilar", "parametros": {},
            "x": 400, "y": 40})
        destino = "apilar-1"
    nodos.append({
        "id": "salida-1", "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 640, "y": 40})
    conexiones = [{
        "id": f"c-{indice}", "origen_id": por_fuente[fuente_id],
        "destino_id": destino, "salida": "correcta", "puerto": indice,
    } for indice, fuente_id in enumerate(fuente_ids)]
    if destino == "apilar-1":
        conexiones.append({
            "id": "c-salida", "origen_id": "apilar-1",
            "destino_id": "salida-1", "salida": "correcta", "puerto": 0})
    servicio.guardar_flujo(pid, nodos, conexiones)
    return servicio.repo.listar_salidas(pid)[0].id


def _esperar(servicio, pid, timeout=15):
    limite = time.time() + timeout
    while time.time() < limite:
        estado = servicio.estado_actualizacion(pid)
        if not estado["actualizando"]:
            return estado
        time.sleep(0.02)
    raise AssertionError("la actualización no terminó a tiempo")


def _actualizar(servicio, pid, salida_id, **kwargs):
    servicio.iniciar_actualizacion(pid, salida_id, **kwargs)
    return _esperar(servicio, pid)


def _contexto(servicio, pid):
    return servicio.dashboard(pid)["arranque"]["contexto"]


def _suma_salida(servicio, pid, salida_id):
    resultado = servicio.resultado_salida(pid, salida_id)
    filas = resultado.get("filas") or []
    return sum(float(f["importe"]) for f in filas), len(filas)


def _proyecto_url(servicio, monkeypatch, filas):
    """Proyecto con alimentadora URL sembrada, ejecutado (suma 60)."""
    pid = servicio.crear_proyecto("Tienda")["id"]
    estado_origen = {"filas": [dict(f) for f in filas], "fallo": None}

    def leer(direccion, **_kw):
        if estado_origen["fallo"]:
            raise ValueError(estado_origen["fallo"])
        return (["fecha", "importe"],
                [dict(f) for f in estado_origen["filas"]], "csv")

    monkeypatch.setattr(aplicacion.fuentes_web, "leer_archivo_url", leer)
    fuente = servicio.cargar_url(pid, "https://ejemplo.es/ventas.csv")
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    return pid, fuente["id"], salida_id, estado_origen


def test_p2_trae_datos_nuevos_cuenta_a_mano(servicio, monkeypatch):
    pid, fuente_id, salida_id, origen = _proyecto_url(
        servicio, monkeypatch, FILAS3)
    assert _suma_salida(servicio, pid, salida_id) == (60, 3)
    origen["filas"] = [dict(f) for f in FILAS4]  # 10+20+30+40 = 100
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["ejecutado"] is True
    assert estado["fuentes"][0]["estado"] == "llego"
    assert "datos nuevos traídos, 4 filas" in estado["fuentes"][0]["texto"]
    assert _suma_salida(servicio, pid, salida_id) == (100, 4)
    fuente = _contexto(servicio, pid)["fuentes"][0]
    assert fuente["historial_total"] == 2
    assert fuente["num_filas"] == 4
    assert fuente["reconsulta"] == "directa"
    # Sin fuente duplicada ni nodo nuevo.
    assert len(servicio.repo.listar_fuentes(pid)) == 1
    assert servicio.repo.listar_fuentes(pid)[0].id == fuente_id


def test_p8_identica_se_declara_sin_cambios(servicio, monkeypatch):
    pid, _fid, salida_id, _origen = _proyecto_url(
        servicio, monkeypatch, FILAS3)
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["fuentes"][0]["estado"] == "sin_cambios"
    assert "sin cambios" in estado["fuentes"][0]["texto"]
    assert "Actualizado sin cambios" in estado["resumen"]
    assert _suma_salida(servicio, pid, salida_id) == (60, 3)
    fuente = _contexto(servicio, pid)["fuentes"][0]
    assert fuente["historial_total"] == 2  # se registra igual
    assert fuente["recarga_identica"] is True


def test_p9_columnas_cambiadas_se_avisan(servicio, monkeypatch):
    pid, _fid, salida_id, origen = _proyecto_url(
        servicio, monkeypatch, FILAS3)
    monkeypatch.setattr(
        aplicacion.fuentes_web, "leer_archivo_url",
        lambda direccion, **_kw: (
            ["fecha", "importe", "canal"],
            [{**f, "canal": "tienda"} for f in FILAS3], "csv"))
    estado = _actualizar(servicio, pid, salida_id)
    assert "columnas han cambiado" in estado["fuentes"][0]["texto"]
    assert "canal" in estado["fuentes"][0]["texto"]


def test_p10_fuente_caida_no_reejecuta_y_declara_hora_buena(
        servicio, monkeypatch):
    pid, _fid, salida_id, origen = _proyecto_url(
        servicio, monkeypatch, FILAS3)
    llegada_antes = _contexto(servicio, pid)["fuentes"][0]["llegada_en"]
    origen["fallo"] = "La dirección no responde (404)."
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["ejecutado"] is False
    assert estado["fuentes"][0]["estado"] == "fallo"
    assert "última hora buena" in estado["fuentes"][0]["texto"]
    assert "hora de Madrid" in estado["fuentes"][0]["texto"]
    assert "No se ha recalculado" in estado["resumen"]
    assert _suma_salida(servicio, pid, salida_id) == (60, 3)
    fuente = _contexto(servicio, pid)["fuentes"][0]
    assert fuente["historial_total"] == 1  # la caída no deja carga
    assert fuente["llegada_en"] == llegada_antes


def test_p3_bd_de_archivo_sqlite_real(servicio, tmp_path):
    ruta = tmp_path / "ventas.db"
    conexion = sqlite3.connect(ruta)
    conexion.execute("CREATE TABLE ventas (fecha TEXT, importe INTEGER)")
    conexion.executemany("INSERT INTO ventas VALUES (?, ?)",
                         [("2026-12-01", 10), ("2026-12-02", 20)])
    conexion.commit()
    conexion.close()
    pid = servicio.crear_proyecto("Tienda")["id"]
    fuente = servicio.cargar_base_datos(pid, {
        "tipo": "sqlite", "base_datos": str(ruta), "tabla": "ventas"})
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    assert _suma_salida(servicio, pid, salida_id) == (30, 2)
    conexion = sqlite3.connect(ruta)
    conexion.execute("INSERT INTO ventas VALUES ('2026-12-03', 70)")
    conexion.commit()
    conexion.close()
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["fuentes"][0]["estado"] == "llego"
    assert _suma_salida(servicio, pid, salida_id) == (100, 3)
    assert _contexto(servicio, pid)["fuentes"][0]["historial_total"] == 2


def test_p3_api_con_clave_del_entorno_y_sin_clave_falla_llano(
        servicio, monkeypatch):
    pid = servicio.crear_proyecto("Tienda")["id"]
    claves_vistas = []

    def leer_api(direccion, clave=None, **_kw):
        claves_vistas.append(clave)
        return ["fecha", "importe"], [dict(f) for f in FILAS3]

    monkeypatch.setattr(aplicacion.fuentes_web, "leer_api", leer_api)
    monkeypatch.setenv("ETLMASTER_FUENTE_API_CLAVE", "clave-secreta-g4")
    monkeypatch.delenv("ETLMASTER_FUENTE_API_DESTINOS", raising=False)
    fuente = servicio.cargar_api(
        pid, "https://ejemplo.es/api/ventas", pide_clave=True)
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["fuentes"][0]["estado"] == "sin_cambios"
    assert claves_vistas[-1] == "clave-secreta-g4"
    assert "clave-secreta-g4" not in json.dumps(estado)
    # Sin clave puesta: fallo declarado, la clave no viaja.
    monkeypatch.delenv("ETLMASTER_FUENTE_API_CLAVE", raising=False)
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["fuentes"][0]["estado"] == "fallo"
    assert "Llaves de fuentes" in estado["fuentes"][0]["texto"]
    assert estado["ejecutado"] is False


class _GoogleFalso:
    configurado = True

    def __init__(self):
        self.filas = [dict(f) for f in FILAS3]
        self.fallo = None

    def estado(self):
        return {"conectado": True, "correo": "angel@ejemplo.es"}

    def pestanas(self, hoja_id):
        return {"titulo": "Ventas diciembre", "pestanas": ["Hoja 1"]}

    def leer_hoja(self, hoja_id, pestana):
        if self.fallo:
            raise ValueError(self.fallo)
        return ["fecha", "importe"], [dict(f) for f in self.filas]


def test_p3_sheets_simulado_y_desconectado_declara_reconectar(servicio):
    google = _GoogleFalso()
    servicio._google_cliente = google
    pid = servicio.crear_proyecto("Tienda")["id"]
    fuente = servicio.cargar_sheets(
        pid, hoja_id="1AbC_dEfGhIjKlMnOpQrStUvWxYz0123456789",
        pestana="Hoja 1")
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    google.filas = [dict(f) for f in FILAS4]
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["fuentes"][0]["estado"] == "llego"
    assert _suma_salida(servicio, pid, salida_id) == (100, 4)
    google.fallo = "No hay sesión con Google: conecta tu cuenta."
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["fuentes"][0]["estado"] == "fallo"
    assert "Llegada de datos" in estado["fuentes"][0]["texto"]
    assert "contraseña de Google" in estado["fuentes"][0]["texto"]


def _proyecto_bd_servidor(servicio, monkeypatch):
    pid = servicio.crear_proyecto("Tienda")["id"]
    contrasenas_vistas = []

    def leer_bd(tipo, servidor, puerto, base, usuario, contrasena,
                tabla, direccion_fijada=None):
        contrasenas_vistas.append(contrasena)
        if contrasena != "secreta-bd-g4":
            raise ValueError(
                "La base de datos rechaza el usuario o la contraseña.")
        return ["fecha", "importe"], [dict(f) for f in FILAS4]

    monkeypatch.setattr(aplicacion.bases_datos, "leer_tabla_bd", leer_bd)
    fuente = servicio.cargar_base_datos(pid, {
        "tipo": "postgres", "servidor": "bd.ejemplo.es", "puerto": 5432,
        "base_datos": "tienda", "usuario": "angel",
        "contrasena": "secreta-bd-g4", "tabla": "ventas"})
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    return pid, fuente, salida_id, contrasenas_vistas


def test_p4_bd_servidor_contrasena_en_el_momento_sin_guardarla(
        servicio, monkeypatch):
    pid, fuente, salida_id, vistas = _proyecto_bd_servidor(
        servicio, monkeypatch)
    contexto = _contexto(servicio, pid)
    assert contexto["fuentes"][0]["reconsulta"] == "contrasena"
    assert contexto["fuentes"][0]["tabla_bd"] == "ventas"
    assert "secreta-bd-g4" not in json.dumps(contexto)
    # Cancelar (sin contraseña): sin tocar y declarado; el resto
    # sigue y se reejecuta con lo cargado.
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["fuentes"][0]["estado"] == "sin_tocar"
    assert "queda sin tocar" in estado["fuentes"][0]["texto"]
    assert "No se ha traído ningún dato nuevo" in estado["resumen"]
    assert _contexto(servicio, pid)["fuentes"][0]["historial_total"] == 1
    # Con la correcta recarga; el secreto no aparece en ningún sitio.
    estado = _actualizar(servicio, pid, salida_id, contrasenas=[{
        "nombre": fuente["nombre"], "tabla": "ventas",
        "contrasena": "secreta-bd-g4"}])
    assert estado["fuentes"][0]["estado"] == "sin_cambios"
    assert vistas[-1] == "secreta-bd-g4"
    assert "secreta-bd-g4" not in json.dumps(estado)
    assert "secreta-bd-g4" not in json.dumps(servicio.dashboard(pid))
    detalle = servicio.repo.listar_fuentes(pid)[0].detalle
    assert "secreta-bd-g4" not in json.dumps(detalle)
    # Con la incorrecta: fallo llano sin el valor tecleado.
    estado = _actualizar(servicio, pid, salida_id, contrasenas=[{
        "nombre": fuente["nombre"], "tabla": "ventas",
        "contrasena": "mal-tecleada-g4"}])
    assert estado["fuentes"][0]["estado"] == "fallo"
    assert "mal-tecleada-g4" not in json.dumps(estado)


def test_p5_archivo_y_foto_se_declaran_sin_fingir(
        servicio, monkeypatch):
    pid, _fid, _salida, origen = _proyecto_url(
        servicio, monkeypatch, FILAS3)
    archivo = servicio.subir_fuente(
        pid, "gastos.csv", b"fecha,importe\n2026-12-01,5\n")
    ahora = datetime.now(UTC)
    foto = Fuente(
        id="foto-g4", proyecto_id=pid, nombre="foto noviembre",
        tipo_archivo="foto", huella_sha256="huella-foto",
        columnas=(Columna("fecha", "fecha"), Columna("importe", "numero"),
                  Columna("fecha de la foto", "fecha")),
        creado_en=ahora - timedelta(days=20), origen="foto",
        identidad="foto|salida|2026-11-30|huella",
        detalle={"foto": True, "salida_nombre": "resultado",
                 "fecha_foto": "2026-11-30"})
    servicio.repo.guardar_fuente(foto)
    servicio.repo.guardar_carga(Carga(
        id="carga-foto", fuente_id="foto-g4",
        fecha=ahora - timedelta(days=20), num_filas=1, aviso_total=0),
        [{"fecha": "2026-11-30", "importe": 7,
          "fecha de la foto": "2026-11-30"}])
    url_id = next(f.id for f in servicio.repo.listar_fuentes(pid)
                  if f.origen == "url")
    salida_id = _conectar(servicio, pid, [url_id, archivo["id"], "foto-g4"])
    servicio.ejecutar_transformacion(pid)
    origen["filas"] = [dict(f) for f in FILAS4]
    estado = _actualizar(servicio, pid, salida_id)
    por_nombre = {f["nombre"]: f for f in estado["fuentes"]}
    assert por_nombre["gastos.csv"]["estado"] == "archivo"
    assert "vuelve a cargarlo en" in por_nombre["gastos.csv"]["texto"]
    assert por_nombre["foto noviembre"]["estado"] == "foto"
    assert "no se actualiza" in por_nombre["foto noviembre"]["texto"]
    assert estado["hay_archivos"] is True
    fuentes = {f["nombre"]: f for f in _contexto(servicio, pid)["fuentes"]}
    assert fuentes["gastos.csv"]["historial_total"] == 1
    assert fuentes["foto noviembre"]["historial_total"] == 1
    assert fuentes["ventas.csv"]["historial_total"] == 2


def test_p6_sin_reconsultables_no_promete_frescura(servicio):
    pid = servicio.crear_proyecto("Tienda")["id"]
    archivo = servicio.subir_fuente(
        pid, "ventas.csv", b"fecha,importe\n2026-12-01,10\n")
    salida_id = _conectar(servicio, pid, [archivo["id"]])
    servicio.ejecutar_transformacion(pid)
    llegada = _contexto(servicio, pid)["fuentes"][0]["llegada_en"]
    with pytest.raises(ValueError, match="Ninguna fuente"):
        servicio.iniciar_actualizacion(pid, salida_id)
    # Solo recalcular, a elección y declarado: llegada intacta.
    estado = _actualizar(servicio, pid, salida_id, solo_recalcular=True)
    assert estado["ejecutado"] is True
    assert "Solo recalculado" in estado["resumen"]
    assert "no se ha traído ningún dato nuevo" in estado["resumen"]
    assert _contexto(servicio, pid)["fuentes"][0]["llegada_en"] == llegada
    assert _contexto(servicio, pid)["fuentes"][0]["historial_total"] == 1


def test_p13_doble_clic_y_ejecucion_en_curso_no_duplican(
        servicio, monkeypatch):
    pid, _fid, salida_id, origen = _proyecto_url(
        servicio, monkeypatch, FILAS3)
    origen["filas"] = [dict(f) for f in FILAS4]
    leer_original = aplicacion.fuentes_web.leer_archivo_url

    def leer_lento(direccion, **kw):
        time.sleep(0.4)
        return leer_original(direccion, **kw)

    monkeypatch.setattr(
        aplicacion.fuentes_web, "leer_archivo_url", leer_lento)
    servicio.iniciar_actualizacion(pid, salida_id)
    with pytest.raises(ValueError, match="Ya se están actualizando"):
        servicio.iniciar_actualizacion(pid, salida_id)
    with pytest.raises(ValueError, match="actualizando las fuentes"):
        servicio.iniciar_ejecucion(pid)
    estado = _esperar(servicio, pid)
    assert estado["ejecutado"] is True
    # Una sola carga nueva pese al doble intento.
    assert _contexto(servicio, pid)["fuentes"][0]["historial_total"] == 2


def test_p14_detener_entre_fuentes_honesto(servicio, monkeypatch):
    pid = servicio.crear_proyecto("Tienda")["id"]

    def leer(direccion, **_kw):
        time.sleep(0.35)
        return ["fecha", "importe"], [dict(f) for f in FILAS4], "csv"

    monkeypatch.setattr(aplicacion.fuentes_web, "leer_archivo_url", leer)
    ids = []
    for nombre in ("a.csv", "b.csv"):
        fuente = servicio.cargar_url(pid, f"https://ejemplo.es/{nombre}")
        ids.append(fuente["id"])
    salida_id = _conectar(servicio, pid, ids)
    servicio.ejecutar_transformacion(pid)
    servicio.iniciar_actualizacion(pid, salida_id)
    time.sleep(0.1)
    servicio.detener_actualizacion(pid)
    estado = _esperar(servicio, pid)
    assert estado["detenida"] is True
    assert estado["ejecutado"] is False
    estados = [f["estado"] for f in estado["fuentes"]]
    assert "detenida" in estados
    assert "detenida" in estado["resumen"].lower()
    # Detenida no es caída: el resumen no habla de una fuente caída
    # que no cayó (parcial P14 de la QA 0.11.138).
    assert "fuente caída" not in estado["resumen"]
    assert "cuando quieras" in estado["resumen"]
    # Lo ya llegado queda en el historial, declarado.
    historiales = [f["historial_total"]
                   for f in _contexto(servicio, pid)["fuentes"]]
    assert sum(historiales) == 3  # 2 iniciales + 1 que llegó


def test_p16_solo_alimentadoras_de_esta_salida(servicio, monkeypatch):
    pid, _fid, salida_id, origen = _proyecto_url(
        servicio, monkeypatch, FILAS3)
    otra = servicio.cargar_url(pid, "https://ejemplo.es/otra.csv")
    origen["filas"] = [dict(f) for f in FILAS4]
    estado = _actualizar(servicio, pid, salida_id)
    assert [f["nombre"] for f in estado["fuentes"]] == ["ventas.csv"]
    cargas_otra = servicio.repo.listar_cargas(otra["id"])
    assert len(cargas_otra) == 1  # no alimentadora: no se recarga


def test_p17_sin_ejecutar_trae_y_ejecuta(servicio, monkeypatch):
    pid = servicio.crear_proyecto("Tienda")["id"]
    monkeypatch.setattr(
        aplicacion.fuentes_web, "leer_archivo_url",
        lambda direccion, **_kw: (
            ["fecha", "importe"], [dict(f) for f in FILAS3], "csv"))
    fuente = servicio.cargar_url(pid, "https://ejemplo.es/ventas.csv")
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    # Sin ejecutar todavía: actualizar trae (sin cambios) y ejecuta.
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["ejecutado"] is True
    assert _suma_salida(servicio, pid, salida_id) == (60, 3)
    reloj = _contexto(servicio, pid)["reloj"]
    assert reloj["ejecutado_en"] is not None
    # Sin alimentadoras: no promete nada y lo declara.
    otro = servicio.crear_proyecto("Vacío")["id"]
    with pytest.raises(ValueError):
        servicio.iniciar_actualizacion(otro, salida_id)


def test_p18_servidor_bd_archivo_no_se_intenta_y_cuota(
        servicio, monkeypatch, tmp_path):
    ruta = tmp_path / "ventas.db"
    conexion = sqlite3.connect(ruta)
    conexion.execute("CREATE TABLE ventas (fecha TEXT, importe INTEGER)")
    conexion.execute("INSERT INTO ventas VALUES ('2026-12-01', 10)")
    conexion.commit()
    conexion.close()
    pid = servicio.crear_proyecto("Tienda")["id"]
    fuente = servicio.cargar_base_datos(pid, {
        "tipo": "sqlite", "base_datos": str(ruta), "tabla": "ventas"})
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    servicio.modo_servidor = True
    assert _contexto(servicio, pid)["fuentes"][0]["reconsulta"] == \
        "no_en_servidor"
    with pytest.raises(ValueError, match="Ninguna fuente"):
        servicio.iniciar_actualizacion(pid, salida_id)
    servicio.modo_servidor = False
    # Cuota comprobada antes de guardar: fallo llano sin carga nueva.
    def cuota(estimado):
        raise ValueError("Has llegado al límite de espacio de tu cuenta.")

    servicio.comprobar_cuota_carga = cuota
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["fuentes"][0]["estado"] == "fallo"
    assert "límite de espacio" in estado["fuentes"][0]["texto"]
    assert _contexto(servicio, pid)["fuentes"][0]["historial_total"] == 1


def test_cadencia_g3_se_conserva_al_reconsultar(servicio, monkeypatch):
    pid, _fid, salida_id, origen = _proyecto_url(
        servicio, monkeypatch, FILAS3)
    servicio.guardar_cadencia_fuente(pid, salida_id, "ventas.csv", 7)
    origen["filas"] = [dict(f) for f in FILAS4]
    _actualizar(servicio, pid, salida_id)
    fuente = _contexto(servicio, pid)["fuentes"][0]
    assert fuente["cadencia_dias"] == 7
    assert fuente["tarde"] is False


def test_api_rutas_y_contrasena_solo_en_cuerpo(servicio, monkeypatch):
    pid, fuente, salida_id, _vistas = _proyecto_bd_servidor(
        servicio, monkeypatch)
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/dashboard/actualizar-ahora",
        json={"salida_id": salida_id, "contrasenas": [{
            "nombre": fuente["nombre"], "tabla": "ventas",
            "contrasena": "secreta-bd-g4"}]})
    assert respuesta.status_code == 202, respuesta.text
    assert "secreta-bd-g4" not in respuesta.text
    for _ in range(200):
        estado = cliente.get(
            f"/api/proyectos/{pid}/dashboard/actualizar-ahora").json()
        if not estado["actualizando"]:
            break
        time.sleep(0.02)
    assert estado["ejecutado"] is True
    assert "secreta-bd-g4" not in json.dumps(estado)
    detener = cliente.post(
        f"/api/proyectos/{pid}/dashboard/actualizar-ahora/detener",
        json={})
    assert detener.status_code == 200


def test_p1_p12_p15_p19_js_boton_dialogo_resumen_y_f3():
    # Botón en cabecera con alcance declarado y ayuda.
    assert "data-actualizar-ahora" in JS
    assert "↻ Actualizar ahora" in JS
    assert "Trae datos nuevos de las fuentes conectadas de " in JS
    assert "solo recalcula con lo ya cargado" in JS
    assert "botonActualizarHtml(contexto)" in JS
    # Trabajando por fuente, detener y doble clic.
    assert "data-detener-actualizacion" in JS
    assert "Trayendo datos nuevos" in JS
    assert "Ya se están actualizando" in JS
    assert "/dashboard/actualizar-ahora" in JS
    assert "/dashboard/actualizar-ahora/detener" in JS
    # Contraseña en el momento, sin guardarla; cancelar declarado.
    assert 'type="password"' in JS
    assert "no se guarda" in JS
    assert "No traerla ahora (queda como está)" in JS
    assert 'id="dialogo-actualizar-ahora"' in HTML
    # Archivo/foto declarados con enlace a Llegada.
    assert "data-actualizar-ir-llegada" in JS
    assert 'mostrarEtapa("llegada")' in JS
    assert "foto fija" in JS
    # Sin reconsultables: elección declarada, sin prometer frescura.
    assert "Solo recalcular con lo cargado" in JS
    assert "Ninguna fuente de esta salida se puede traer" in JS
    # F3: filtros/cruce/comparación/foco y sesión sin guardar.
    assert "filtrosAntes" in JS
    assert "interaccionAntes" in JS
    assert "descriptorFocoActual" in JS
    assert "restaurarFocoActualizacion(foco)" in JS
    # Una sola restaurarFoco (la de zona de F2/F3): la de G4 se llama
    # restaurarFocoActualizacion y no la sombrea por hoisting, que
    # rompía la devolución del foco al repintar (P15).
    assert JS.count("function restaurarFoco(") == 1
    assert "function restaurarFocoActualizacion(descriptor)" in JS
    # El anuncio al detener es el resumen del servidor, honesto por
    # fase, no un texto fijo de «la fuente que esté llegando» (P14).
    detener_js = JS.split("async function detenerActualizacion()", 1)[1]
    detener_js = detener_js.split("async function", 1)[0]
    assert "estadoNuevo.resumen" in detener_js
    assert "fuente que esté" not in detener_js
    # Resumen por fuente que no caduca y se anuncia.
    assert "resumen-actualizacion" in JS
    assert "resumen-actualizacion" in HTML
    assert "Cerrar aviso" in JS
    # CSS cabecera/diálogo que envuelve en estrecho.
    assert "data-actualizar-ahora" in HTML
    assert "#dialogo-actualizar-ahora" in HTML


def test_p14_caida_y_detenida_a_la_vez_resumen_honesto(
        servicio, monkeypatch):
    """Una llega, otra cae y la tercera se detiene: ambas verdades."""
    pid = servicio.crear_proyecto("Tienda")["id"]
    fase = {"actualizar": False}

    def leer(direccion, **_kw):
        if not fase["actualizar"]:
            return ["fecha", "importe"], [dict(f) for f in FILAS3], "csv"
        if direccion.endswith("b.csv"):
            time.sleep(0.4)
            raise ValueError("La dirección no responde (404).")
        return ["fecha", "importe"], [dict(f) for f in FILAS4], "csv"

    monkeypatch.setattr(aplicacion.fuentes_web, "leer_archivo_url", leer)
    ids = []
    for nombre in ("a.csv", "b.csv", "c.csv"):
        fuente = servicio.cargar_url(pid, f"https://ejemplo.es/{nombre}")
        ids.append(fuente["id"])
    salida_id = _conectar(servicio, pid, ids)
    servicio.ejecutar_transformacion(pid)
    fase["actualizar"] = True
    servicio.iniciar_actualizacion(pid, salida_id)
    time.sleep(0.15)  # a.csv ya llegó; b.csv está en curso y caerá
    servicio.detener_actualizacion(pid)
    estado = _esperar(servicio, pid)
    assert estado["detenida"] is True
    assert estado["ejecutado"] is False
    estados = [f["estado"] for f in estado["fuentes"]]
    assert estados == ["llego", "fallo", "detenida"], estados
    assert "Actualización detenida" in estado["resumen"]
    assert "una fuente no ha llegado" in estado["resumen"]
    assert "cuando la fuente caída vuelva" in estado["resumen"]


def _pasos_lentos(monkeypatch, segundos=0.3, al_terminar_extra=None):
    """Ejecución real con pasos lentos sembrados (detener entre pasos)."""
    original = aplicacion.ejecutar_flujo

    def lento(nodos, conexiones, tablas, **kwargs):
        al_empezar = kwargs.get("al_empezar_paso")
        al_terminar = kwargs.get("al_terminar_paso")

        def empezar(nodo, paso, total):
            if al_empezar:
                al_empezar(nodo, paso, total)
            time.sleep(segundos)

        def terminar(nodo, resultado, paso, total):
            if al_terminar:
                al_terminar(nodo, resultado, paso, total)
            if al_terminar_extra:
                al_terminar_extra(nodo, paso, total)

        kwargs["al_empezar_paso"] = empezar
        kwargs["al_terminar_paso"] = terminar
        return original(nodos, conexiones, tablas, **kwargs)

    monkeypatch.setattr(aplicacion, "ejecutar_flujo", lento)


def test_p14_detener_ya_ejecutando_entre_pasos_concluyente(
        servicio, monkeypatch):
    pid, _fid, salida_id, origen = _proyecto_url(
        servicio, monkeypatch, FILAS3)
    assert _suma_salida(servicio, pid, salida_id) == (60, 3)
    origen["filas"] = [dict(f) for f in FILAS4]  # llegará 100
    _pasos_lentos(monkeypatch)
    servicio.iniciar_actualizacion(pid, salida_id)
    limite = time.time() + 10
    while servicio.estado_actualizacion(pid)["fase"] != "ejecutando":
        assert time.time() < limite
        time.sleep(0.02)
    al_detener = servicio.detener_actualizacion(pid)
    # Ya recalculando no hay fuente llegando: el texto es entre pasos.
    assert "entre pasos" in al_detener["resumen"]
    assert "fuente que esté llegando" not in al_detener["resumen"]
    estado = _esperar(servicio, pid)
    assert estado["detenida"] is True
    assert "Recálculo detenido entre pasos" in estado["resumen"]
    assert "fuente caída" not in estado["resumen"]
    # Lo llegado queda en el historial; las cifras son las anteriores.
    assert _contexto(servicio, pid)["fuentes"][0]["historial_total"] == 2
    assert _suma_salida(servicio, pid, salida_id) == (60, 3)


def test_p14_detener_tarde_que_completa_se_declara(
        servicio, monkeypatch):
    """Detener tras el último paso: completa y el resumen lo dice."""
    pid, _fid, salida_id, origen = _proyecto_url(
        servicio, monkeypatch, FILAS3)
    origen["filas"] = [dict(f) for f in FILAS4]

    def detener_al_final(_nodo, paso, total):
        if paso == total:
            servicio.detener_actualizacion(pid)

    _pasos_lentos(monkeypatch, segundos=0.01,
                  al_terminar_extra=detener_al_final)
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["ejecutado"] is True
    assert estado["detenida"] is False
    assert "Se pidió detener, pero el recálculo ya estaba " \
        "terminando" in estado["resumen"]
    assert _suma_salida(servicio, pid, salida_id) == (100, 4)


def test_p15_js_comparacion_detalle_foco_y_edicion_sin_guardar():
    """P15 por trozos: qué conserva terminarActualizacion de verdad."""
    trozo = JS.split("async function terminarActualizacion(", 1)[1]
    trozo = trozo.split("function pintarResumenActualizacion", 1)[0]
    # Comparación y cruce viven en arranque.interaccion: se fotografían
    # antes de repintar y se restauran si el repintado los pierde,
    # tras éxito y tras fallo (el trozo no distingue: siempre corre).
    assert "interaccionAntes" in trozo
    assert "definicion().arranque.interaccion = interaccionAntes" in trozo
    assert "filtrosAntes" in trozo
    # Detalle abierto: su estado (PD.detalleEstado) no se limpia aquí.
    assert "detalleEstado.clear" not in trozo
    assert "detalleEstado" not in trozo
    # Foco: se captura antes y se devuelve al final.
    assert "descriptorFocoActual()" in trozo
    assert "restaurarFocoActualizacion(foco)" in trozo
    # Edición sin guardar: en sesión el panel local no se sustituye,
    # las cifras se recalculan en sitio y nada se guarda en silencio.
    assert "if (editando && PD.editando && estadoFinal.ejecutado)" in trozo
    assert "recalcularAfectadas(" in trozo
    assert "guardarSesion" not in trozo
    assert "sucioSesion = false" not in trozo
    # Y pintar() tampoco pisa el panel local mientras se edita.
    pintar = JS.split("function pintar(dashboard)", 1)[1][:4000]
    assert "} else if (!PD.editando) {" in pintar


def test_p18_servidor_cuota_antes_de_guardar_sin_carga_nueva(
        servicio, monkeypatch):
    pid, _fid, salida_id, origen = _proyecto_url(
        servicio, monkeypatch, FILAS3)
    origen["filas"] = [dict(f) for f in FILAS4]
    servicio.modo_servidor = True
    estimados = []

    def cuota(estimado):
        estimados.append(estimado)
        raise ValueError("Has llegado al límite de espacio de tu cuenta.")

    servicio.comprobar_cuota_carga = cuota
    estado = _actualizar(servicio, pid, salida_id)
    assert estimados and estimados[0] > 0  # cuota comprobada de verdad
    assert estado["fuentes"][0]["estado"] == "fallo"
    assert "límite de espacio" in estado["fuentes"][0]["texto"]
    assert estado["ejecutado"] is False
    assert _contexto(servicio, pid)["fuentes"][0]["historial_total"] == 1
    assert _suma_salida(servicio, pid, salida_id) == (60, 3)


def test_p18_servidor_ip_fijada_en_actualizacion_bd(
        servicio, monkeypatch):
    pid, fuente, salida_id, _vistas = _proyecto_bd_servidor(
        servicio, monkeypatch)
    fijadas = []

    def leer_bd(tipo, servidor, puerto, base, usuario, contrasena,
                tabla, direccion_fijada=None):
        fijadas.append(direccion_fijada)
        return ["fecha", "importe"], [dict(f) for f in FILAS4]

    monkeypatch.setattr(aplicacion.bases_datos, "leer_tabla_bd", leer_bd)
    resoluciones = []

    def resolver(*args, **kwargs):
        resoluciones.append(args)
        if len(resoluciones) > 1:
            raise AssertionError("no se debe resolver dos veces")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                 ("93.184.216.34", 5432))]

    monkeypatch.setattr(socket, "getaddrinfo", resolver)
    servicio.modo_servidor = True
    estado = _actualizar(servicio, pid, salida_id, contrasenas=[{
        "nombre": fuente["nombre"], "tabla": "ventas",
        "contrasena": "secreta-bd-g4"}])
    assert estado["fuentes"][0]["estado"] == "sin_cambios"
    # La IP pública validada viaja al lector tal cual, resuelta una vez.
    assert fijadas == ["93.184.216.34"]
    assert len(resoluciones) == 1
    # Destino interno en servidor: rechazado sin llegar a conectar.
    guardada = servicio.repo.listar_fuentes(pid)[0]
    servicio.repo.guardar_fuente(Fuente(
        id=guardada.id, proyecto_id=pid, nombre=guardada.nombre,
        tipo_archivo=guardada.tipo_archivo,
        huella_sha256=guardada.huella_sha256,
        columnas=guardada.columnas, creado_en=guardada.creado_en,
        origen=guardada.origen, identidad=guardada.identidad,
        detalle={**guardada.detalle, "servidor": "127.0.0.1"}))
    estado = _actualizar(servicio, pid, salida_id, contrasenas=[{
        "nombre": fuente["nombre"], "tabla": "ventas",
        "contrasena": "secreta-bd-g4"}])
    assert estado["fuentes"][0]["estado"] == "fallo"
    assert "red interna" in estado["fuentes"][0]["texto"]
    assert fijadas == ["93.184.216.34"]  # no conectó otra vez
    assert estado["ejecutado"] is False


def test_p4_confirmar_lee_contrasena_antes_de_cerrar_y_borra():
    """P4 (defecto re-QA 0.11.139): confirmar cerraba el diálogo —y
    cerrar borra los campos de contraseña— antes de ejecutar la
    acción pendiente que los lee, así que la contraseña correcta
    tecleada nunca llegaba al servidor. Sonda Node con el manejador
    real extraído de dashboard.js: la acción debe leer el valor
    tecleado y, tras confirmar, el campo debe quedar borrado
    también si la acción lanza. Con el orden viejo lee ""."""
    node = shutil.which("node")
    if not node:
        pytest.skip("sin node para la sonda JS")
    manejador = "const botonConfirmarAct" + JS.split(
        "const botonConfirmarAct", 1)[1].split(
        "const botonCancelarAct", 1)[0]
    guion = (
        'let campo = { value: "secreta-tecleada" };\n'
        "let leido = null;\n"
        "let cerrado = false;\n"
        "let confirmarActualizacionPendiente =\n"
        "  () => { leido = campo.value; };\n"
        "function cerrarDialogoActualizar() {\n"
        '  campo.value = ""; cerrado = true;\n'
        "  confirmarActualizacionPendiente = null;\n"
        "}\n"
        "const boton = { addEventListener: (evento, fn) => {\n"
        "  boton.fn = fn; } };\n"
        "const $ = () => boton;\n"
        + manejador
        + "boton.fn();\n"
        "console.log(JSON.stringify(\n"
        "  { leido, resto: campo.value, cerrado }));\n"
        'campo.value = "otra-tecleada"; cerrado = false;\n'
        "confirmarActualizacionPendiente =\n"
        '  () => { throw new Error("boom"); };\n'
        "let lanzo = false;\n"
        "try { boton.fn(); } catch (error) { lanzo = true; }\n"
        "console.log(JSON.stringify(\n"
        "  { lanzo, resto: campo.value, cerrado }));\n")
    salida = subprocess.run(
        [node, "-e", guion], capture_output=True, text=True,
        timeout=30, check=False)
    assert salida.returncode == 0, salida.stderr
    primero, segundo = [
        json.loads(linea) for linea in salida.stdout.splitlines()]
    assert primero == {"leido": "secreta-tecleada", "resto": "",
                       "cerrado": True}
    assert segundo == {"lanzo": True, "resto": "", "cerrado": True}


def test_p1_ayuda_sin_traibles_no_promete_traer_de_lista_vacia():
    """P1 (parcial QA final 0.11.140): sin ninguna traíble, el
    title/aria-label decía «Trae datos nuevos de las fuentes
    conectadas de esta salida ()…», promesa de traer con la lista
    vacía. Sonda Node con claseReconsulta + textoAyudaActualizar
    reales extraídas de dashboard.js, fuentes sembradas por clase:
    sin traíbles debe declarar que ninguna se puede traer desde
    aquí, nombrar cada clase presente y ofrecer Llegada (si hay
    archivos) o solo recalcular; con traíbles conserva la promesa
    con su lista y declara foto/BD de archivo en servidor si están.
    Con el texto viejo reproduce el «()» de la QA."""
    node = shutil.which("node")
    if not node:
        pytest.skip("sin node para la sonda JS")
    funciones = "function claseReconsulta" + JS.split(
        "function claseReconsulta", 1)[1].split(
        "function botonActualizarHtml", 1)[0]
    casos = {
        "solo_archivo": [{"nombre": "solo.csv",
                          "reconsulta": "archivo"}],
        "solo_foto": [{"nombre": "foto-enero",
                       "reconsulta": "foto"}],
        "solo_no_en_servidor": [{"nombre": "ventas.db",
                                 "reconsulta": "no_en_servidor"}],
        "archivo_y_foto": [
            {"nombre": "solo.csv", "reconsulta": "archivo"},
            {"nombre": "foto-enero", "reconsulta": "foto"}],
        "mixta": [
            {"nombre": "ventas.csv", "reconsulta": "directa"},
            {"nombre": "solo.csv", "reconsulta": "archivo"},
            {"nombre": "foto-enero", "reconsulta": "foto"},
            {"nombre": "ventas.db", "reconsulta": "no_en_servidor"}],
        "traible_sola": [{"nombre": "ventas.csv",
                          "reconsulta": "directa"}],
    }
    guion = (
        funciones
        + "const casos = " + json.dumps(casos) + ";\n"
        + "const salida = {};\n"
        + "for (const [nombre, fuentes] of Object.entries(casos)) {\n"
        + "  salida[nombre] = textoAyudaActualizar(fuentes);\n}\n"
        + "console.log(JSON.stringify(salida));\n")
    salida = subprocess.run(
        [node, "-e", guion], capture_output=True, text=True,
        timeout=30, check=False)
    assert salida.returncode == 0, salida.stderr
    textos = json.loads(salida.stdout)
    for nombre in ("solo_archivo", "solo_foto",
                   "solo_no_en_servidor", "archivo_y_foto"):
        texto = textos[nombre]
        assert "()" not in texto, (nombre, texto)
        assert not texto.startswith("Trae datos nuevos"), (nombre, texto)
        assert "Ninguna fuente de esta salida se puede traer " \
            "desde aquí" in texto, (nombre, texto)
        assert "no traería datos nuevos" in texto, (nombre, texto)
        assert "solo recalcular con lo ya cargado" in texto, \
            (nombre, texto)
        assert "sin que la llegada de ninguna fuente se mueva" \
            in texto, (nombre, texto)
        assert "«▶ Ejecutar transformación» también solo recalcula" \
            in texto, (nombre, texto)
    assert "Los archivos sin ruta vigilada declarada («solo.csv») " \
        "se vuelven a cargar en " \
        "«2 · Llegada de datos»: desde aquí no se traen" \
        in textos["solo_archivo"]
    assert "Al pulsar puedes ir a «2 · Llegada de datos» o solo " \
        "recalcular" in textos["solo_archivo"]
    assert "La foto fija («foto-enero») no se actualiza" \
        in textos["solo_foto"]
    assert "ir a «2 · Llegada de datos»" not in textos["solo_foto"]
    assert "La base de datos de archivo («ventas.db») en el " \
        "servicio web no se conecta a archivos del servidor" \
        in textos["solo_no_en_servidor"]
    assert "ir a «2 · Llegada de datos»" \
        not in textos["solo_no_en_servidor"]
    assert "«solo.csv»" in textos["archivo_y_foto"]
    assert "«foto-enero»" in textos["archivo_y_foto"]
    mixta = textos["mixta"]
    assert mixta.startswith(
        "Trae datos nuevos de las fuentes conectadas de esta "
        "salida («ventas.csv») y después recalcula las cifras.")
    assert "Los archivos sin ruta vigilada declarada («solo.csv»)" in mixta
    assert "La foto fija («foto-enero») no se actualiza" in mixta
    assert "La base de datos de archivo («ventas.db»)" in mixta
    assert textos["traible_sola"] == (
        "Trae datos nuevos de las fuentes conectadas de esta "
        "salida («ventas.csv») y después recalcula las cifras. "
        "«▶ Ejecutar transformación» solo recalcula con lo ya "
        "cargado.")


def test_p20_historial_abierto_repinta_tras_actualizar():
    """P20 (parcial QA final2 0.11.141): con «Fuentes e historial de
    cargas» abierto y actualizando a 4 filas, el flotante seguía
    diciendo última carga 3 filas / «solo consta esta carga». Sonda
    Node con repintarHistorialFuentesAbierto real extraída de
    dashboard.js: repinta solo en modo historial y misma salida,
    conserva editor de cadencia sin guardar, foco y scroll; una
    «De dónde sale» de pieza y otra salida no se pisan."""
    node = shutil.which("node")
    if not node:
        pytest.skip("sin node para la sonda JS")
    funcion = "function repintarHistorialFuentesAbierto()" + JS.split(
        "function repintarHistorialFuentesAbierto()", 1)[1].split(
        "\n  /* F4 G4 (D2 A)", 1)[0]
    guion = (
        'let flotanteProcedenciaModo = '
        '{ tipo: "historial", salidaId: "salida-1" };\n'
        "let contextoNuevo = { reloj: { salida_id: \"salida-1\", "
        'salida: "resultado" }, que_se_mira: "resultado" };\n'
        "function arranqueActual() { return { contexto: contextoNuevo }; }\n"
        "let enlazadoCon = null;\n"
        "function enlazarCadenciaFuentes(contexto) "
        "{ enlazadoCon = contexto; }\n"
        'let fase = "vieja";\n'
        "function detalleFuentesHtml(contexto) { fase = \"nueva\"; "
        "cuerpo.scrollTop = 0; zona.scrollTop = 0; "
        'return "HISTORIAL NUEVO 4 filas"; }\n'
        "let focoPuesto = null;\n"
        "function elemento(extra) { return Object.assign({\n"
        "  attrs: {}, focus() { focoPuesto = this; },\n"
        "  hasAttribute(n) { return n in this.attrs; },\n"
        "  getAttribute(n) { return this.attrs[n]; } }, extra || {}); }\n"
        'const selectViejo = elemento({ value: "n", '
        'dataset: { cadenciaSelect: "0" }, '
        'attrs: { "data-cadencia-select": "0" } });\n'
        'const entradaVieja = elemento({ value: "9", '
        'attrs: { "data-cadencia-dias": "0" } });\n'
        'const errorViejo = { hidden: false, textContent: "mal" };\n'
        'const guardarViejo = elemento('
        '{ attrs: { "data-cadencia-guardar": "0" } });\n'
        'const selectNuevo = elemento({ value: "", options: '
        '[{ value: "" }, { value: "1" }, { value: "7" }, '
        '{ value: "30" }, { value: "n" }] });\n'
        'const entradaNueva = elemento({ value: "" });\n'
        "const zonaDiasNueva = { hidden: true };\n"
        'const errorNuevo = { hidden: true, textContent: "" };\n'
        'const guardarNuevo = elemento('
        '{ attrs: { "data-cadencia-guardar": "0" } });\n'
        "const cuerpo = { innerHTML: \"HISTORIAL VIEJO 3 filas\", "
        "scrollTop: 33,\n"
        "  contains(el) { return [selectViejo, entradaVieja, "
        "guardarViejo].includes(el); },\n"
        "  querySelectorAll(sel) { return "
        'sel === "[data-cadencia-select]" ? [selectViejo] : []; },\n'
        "  querySelector(sel) {\n"
        '    if (fase === "vieja") {\n'
        '      if (sel.includes("data-cadencia-dias=")) '
        "return entradaVieja;\n"
        '      if (sel.includes("data-cadencia-error")) '
        "return errorViejo;\n"
        "      return null; }\n"
        '    if (sel.includes("data-cadencia-select")) '
        "return selectNuevo;\n"
        '    if (sel.includes("data-cadencia-dias-zona")) '
        "return zonaDiasNueva;\n"
        '    if (sel.includes("data-cadencia-dias=")) '
        "return entradaNueva;\n"
        '    if (sel.includes("data-cadencia-error")) '
        "return errorNuevo;\n"
        '    if (sel.includes("data-cadencia-guardar")) '
        "return guardarNuevo;\n"
        "    return null; } };\n"
        "const zona = { hidden: false, scrollTop: 44 };\n"
        'const titulo = { textContent: "viejo" };\n'
        "const $ = (id) => ({ "
        '"dashboard-procedencia-flotante": zona, '
        '"procedencia-flotante-cuerpo": cuerpo, '
        '"procedencia-flotante-titulo": titulo }[id]);\n'
        "const document = { activeElement: guardarViejo };\n"
        + funcion
        + "const salida = {};\n"
        "salida.repintado = repintarHistorialFuentesAbierto();\n"
        "salida.cuerpo = cuerpo.innerHTML;\n"
        "salida.titulo = titulo.textContent;\n"
        "salida.select = selectNuevo.value;\n"
        "salida.dias = entradaNueva.value;\n"
        "salida.zonaDiasOculta = zonaDiasNueva.hidden;\n"
        "salida.error = errorNuevo.textContent;\n"
        "salida.errorVisible = !errorNuevo.hidden;\n"
        "salida.focoEnGuardarNuevo = focoPuesto === guardarNuevo;\n"
        "salida.scrollCuerpo = cuerpo.scrollTop;\n"
        "salida.scrollZona = zona.scrollTop;\n"
        "salida.enlazado = enlazadoCon === contextoNuevo;\n"
        'cuerpo.innerHTML = "PROCEDENCIA PIEZA";\n'
        'flotanteProcedenciaModo = { tipo: "procedencia" };\n'
        "salida.procedenciaRepintada = "
        "repintarHistorialFuentesAbierto();\n"
        "salida.procedenciaIntacta = cuerpo.innerHTML;\n"
        'flotanteProcedenciaModo = { tipo: "historial", '
        'salidaId: "otra-salida" };\n'
        "salida.otraSalidaRepintada = "
        "repintarHistorialFuentesAbierto();\n"
        'flotanteProcedenciaModo = { tipo: "historial", '
        'salidaId: "salida-1" };\n'
        "zona.hidden = true;\n"
        "salida.ocultoRepintado = repintarHistorialFuentesAbierto();\n"
        "console.log(JSON.stringify(salida));\n")
    resultado = subprocess.run(
        [node, "-e", guion], capture_output=True, text=True,
        timeout=30, check=False)
    assert resultado.returncode == 0, resultado.stderr
    salida = json.loads(resultado.stdout)
    assert salida["repintado"] is True
    assert salida["cuerpo"] == "HISTORIAL NUEVO 4 filas"
    assert salida["titulo"] == \
        "Fuentes e historial de cargas de la salida «resultado»"
    # Editor sin guardar, foco y scroll conservados.
    assert salida["select"] == "n"
    assert salida["dias"] == "9"
    assert salida["zonaDiasOculta"] is False
    assert salida["error"] == "mal" and salida["errorVisible"] is True
    assert salida["focoEnGuardarNuevo"] is True
    assert salida["scrollCuerpo"] == 33
    assert salida["scrollZona"] == 44
    assert salida["enlazado"] is True
    # Ni procedencia de pieza, ni otra salida, ni oculto se repintan.
    assert salida["procedenciaRepintada"] is False
    assert salida["procedenciaIntacta"] == "PROCEDENCIA PIEZA"
    assert salida["otraSalidaRepintada"] is False
    assert salida["ocultoRepintado"] is False
    # El modo se registra al abrir y se limpia al cerrar, y
    # terminarActualizacion repinta tras refrescar el contexto.
    assert 'flotanteProcedenciaModo = { tipo: "historial",' in JS
    assert 'flotanteProcedenciaModo = { tipo: "procedencia" };' in JS
    assert JS.count("flotanteProcedenciaModo = null;") >= 2
    terminar = JS.split("async function terminarActualizacion(", 1)[1]
    terminar = terminar.split("function pintarResumenActualizacion", 1)[0]
    assert "historialRepintado = repintarHistorialFuentesAbierto();" \
        in terminar
    assert "El historial de fuentes abierto se ha repintado" in terminar


def test_p15_detalle_abierto_repinta_tras_actualizar():
    """P15 (parcial QA final2 0.11.141): con «Filas detrás» abierto
    (filtro ≥25: 1 fila/30 €) y actualizando a 70 €, el diálogo
    seguía en 30 €. Sonda Node con repintarDetalleCifraAbierto real:
    solo repinta abierto y con su pieza en el panel. La clausura de
    bajarAlDetalle conserva contexto/buscador/orden, quita la cifra
    vieja del título y terminarActualizacion compone un solo
    anuncio con el resumen."""
    node = shutil.which("node")
    if not node:
        pytest.skip("sin node para la sonda JS")
    funcion = "async function repintarDetalleCifraAbierto()" + JS.split(
        "async function repintarDetalleCifraAbierto()", 1)[1].split(
        "\n  function columnasComparables", 1)[0]
    guion = (
        "let detalleCifraAbierto = { piezaId: \"pieza-1\", "
        "repintar: async () => ({ texto: \"2 filas detrás\" }) };\n"
        "const dialogo = { open: true };\n"
        "const $ = () => dialogo;\n"
        "function piezaPorId(id) { "
        "return id === \"pieza-1\" ? { id } : null; }\n"
        + funcion
        + "(async () => { const salida = {};\n"
        "salida.abierto = await repintarDetalleCifraAbierto();\n"
        "dialogo.open = false;\n"
        "salida.cerrado = await repintarDetalleCifraAbierto();\n"
        "dialogo.open = true;\n"
        "detalleCifraAbierto = { piezaId: \"otra\", "
        "repintar: async () => ({ texto: \"no\" }) };\n"
        "salida.sinPieza = await repintarDetalleCifraAbierto();\n"
        "detalleCifraAbierto = null;\n"
        "salida.sinAbierto = await repintarDetalleCifraAbierto();\n"
        "console.log(JSON.stringify(salida)); })();\n")
    resultado = subprocess.run(
        [node, "-e", guion], capture_output=True, text=True,
        timeout=30, check=False)
    assert resultado.returncode == 0, resultado.stderr
    salida = json.loads(resultado.stdout)
    assert salida["abierto"] == {"texto": "2 filas detrás"}
    assert salida["cerrado"] is None
    assert salida["sinPieza"] is None
    assert salida["sinAbierto"] is None
    # Clausura real: registro al abrir, limpieza al cerrar, mismo
    # contexto/buscador/orden y título sin la cifra de antes.
    bajar = JS.split("async function bajarAlDetalle(", 1)[1]
    bajar = bajar.split("async function repintarDetalleCifraAbierto", 1)[0]
    assert "detalleCifraAbierto = { piezaId," in bajar
    assert "repintar: () => pintar({ trasActualizar: true })" in bajar
    assert "detalleCifraAbierto = null;" in bajar
    assert "alcance = alcanceSinCifra;" in bajar
    assert "textoFiltrosDetalle = declararFiltros();" in bajar
    assert "buscar: estadoDetalle.buscar || null" in bajar
    assert "orden_columna: estadoDetalle.ordenColumna" in bajar
    assert "contexto: contexto || null" in bajar
    assert "if (!trasActualizar) anunciar(textoAnuncio);" in bajar
    assert "return { error: detalleLlano };" in bajar
    terminar = JS.split("async function terminarActualizacion(", 1)[1]
    terminar = terminar.split("function pintarResumenActualizacion", 1)[0]
    assert "detalleRepintado = await repintarDetalleCifraAbierto();" \
        in terminar
    assert "El detalle abierto se ha repintado: " in terminar
    assert "El detalle abierto no se ha podido repintar: " in terminar
    # Solo mismo proyecto y panel que al empezar a actualizar.
    assert "estado.proyectoId === proyectoId && PD.panel &&" in terminar
    assert "PD.panel.id === panelId" in terminar


def _proyecto_bd_archivo(servicio, tmp_path, nombre="ventas.db",
                         conectar=True):
    """Proyecto con única alimentadora BD de archivo SQLite real."""
    ruta = tmp_path / nombre
    conexion = sqlite3.connect(ruta)
    conexion.execute("CREATE TABLE ventas (fecha TEXT, importe INTEGER)")
    conexion.executemany("INSERT INTO ventas VALUES (?, ?)",
                         [("2026-12-01", 10), ("2026-12-02", 20)])
    conexion.commit()
    conexion.close()
    pid = servicio.crear_proyecto("Tienda")["id"]
    fuente = servicio.cargar_base_datos(pid, {
        "tipo": "sqlite", "base_datos": str(ruta), "tabla": "ventas"})
    salida_id = _conectar(servicio, pid, [fuente["id"]]) if conectar \
        else None
    if conectar:
        servicio.ejecutar_transformacion(pid)
    return pid, fuente, salida_id


def test_p18_error_api_bd_archivo_servidor_no_atribuye_archivo_ni_foto(
        servicio, tmp_path):
    """P18 (parcial QA final2 0.11.141): con una BD de archivo en
    modo servidor como única alimentadora, el error del servicio/API
    decía «los archivos se vuelven a cargar en Llegada y una foto
    fija no se actualiza», atribuyendo a archivo/foto lo que es una
    BD de archivo que en el servicio web no se conecta. El texto
    debe nombrar solo las clases presentes, como la ayuda y el
    diálogo UI; y la línea de solo-recalcular, ser específica."""
    pid, fuente, salida_id = _proyecto_bd_archivo(servicio, tmp_path)
    servicio.modo_servidor = True
    assert _contexto(servicio, pid)["fuentes"][0]["reconsulta"] == \
        "no_en_servidor"
    with pytest.raises(ValueError) as error:
        servicio.iniciar_actualizacion(pid, salida_id)
    texto = str(error.value)
    assert "Ninguna fuente de esta salida se puede traer" in texto
    assert "base de datos de archivo" in texto
    assert "servicio web no se conecta a archivos del servidor" in texto
    assert "los archivos se vuelven a cargar" not in texto
    assert "foto fija" not in texto
    assert "No se ha traído ni recalculado nada" in texto
    # La misma verdad por la API real (detail tal cual).
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/dashboard/actualizar-ahora",
        json={"salida_id": salida_id, "contrasenas": []})
    assert respuesta.status_code == 400, respuesta.text
    detalle = respuesta.json()["detail"]
    assert "base de datos de archivo" in detalle
    assert "foto fija" not in detalle
    assert "los archivos se vuelven a cargar" not in detalle
    # Solo-recalcular: línea específica, no la genérica, y no se
    # intenta (historial intacto).
    estado = _actualizar(servicio, pid, salida_id, solo_recalcular=True)
    linea = estado["fuentes"][0]["texto"]
    assert "base de datos de archivo" in linea
    assert "servicio web no se conecta a archivos del servidor" in linea
    assert "no se ha traído en este recálculo" not in linea
    assert _contexto(servicio, pid)["fuentes"][0]["historial_total"] == 1


def test_p18_error_solo_foto_no_habla_de_archivos(servicio):
    """Espejo del mismo texto: solo foto no habla de archivos."""
    pid = servicio.crear_proyecto("Foto")["id"]
    ahora = datetime.now(UTC)
    servicio.repo.guardar_fuente(Fuente(
        id="foto-sola-g4", proyecto_id=pid, nombre="foto enero",
        tipo_archivo="foto", huella_sha256="huella-foto-sola",
        columnas=(Columna("fecha", "fecha"), Columna("importe", "numero"),
                  Columna("fecha de la foto", "fecha")),
        creado_en=ahora, origen="foto",
        identidad="foto|salida|2026-01-31|huella",
        detalle={"foto": True, "salida_nombre": "resultado",
                 "fecha_foto": "2026-01-31"}))
    servicio.repo.guardar_carga(Carga(
        id="carga-foto-sola", fuente_id="foto-sola-g4", fecha=ahora,
        num_filas=1, aviso_total=0),
        [{"fecha": "2026-01-31", "importe": 7,
          "fecha de la foto": "2026-01-31"}])
    salida_id = _conectar(servicio, pid, ["foto-sola-g4"])
    servicio.ejecutar_transformacion(pid)
    with pytest.raises(ValueError) as error:
        servicio.iniciar_actualizacion(pid, salida_id)
    texto = str(error.value)
    assert "foto fija" in texto and "«foto enero»" in texto
    assert "archivos se vuelven" not in texto
    assert "base de datos de archivo" not in texto


def test_p18_error_solo_archivo_no_habla_de_foto(servicio):
    pid2 = servicio.crear_proyecto("Archivo")["id"]
    archivo = servicio.subir_fuente(
        pid2, "ventas.csv", b"fecha,importe\n2026-12-01,10\n")
    salida2 = _conectar(servicio, pid2, [archivo["id"]])
    servicio.ejecutar_transformacion(pid2)
    with pytest.raises(ValueError) as error:
        servicio.iniciar_actualizacion(pid2, salida2)
    texto = str(error.value)
    assert "archivos" in texto and "«ventas.csv»" in texto
    assert "foto" not in texto
    assert "base de datos de archivo" not in texto


def test_p18_error_archivo_y_bd_servidor_sin_foto(servicio, tmp_path):
    pid3, fuente_bd, _salida3 = _proyecto_bd_archivo(
        servicio, tmp_path, nombre="mixta.db", conectar=False)
    archivo3 = servicio.subir_fuente(
        pid3, "gastos.csv", b"fecha,importe\n2026-12-01,5\n")
    salida3 = _conectar(servicio, pid3, [fuente_bd["id"], archivo3["id"]])
    servicio.ejecutar_transformacion(pid3)
    servicio.modo_servidor = True
    with pytest.raises(ValueError) as error:
        servicio.iniciar_actualizacion(pid3, salida3)
    texto = str(error.value)
    assert "«gastos.csv»" in texto and "archivos" in texto
    assert "base de datos de archivo" in texto
    assert "foto" not in texto


def test_version_01142():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in \
        (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
