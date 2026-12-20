"""G1.1 programación automática (0.11.227): traer + ejecutar.

Decisiones Angel: D1 traer+ejecutar+carpeta (carpeta Fase 2), D2
segundo plano+servidor (Fase 3; ahora app/servidor en marcha
declarado), D4 pasada completa o nada sin mezclar renovados con
viejos ni pisar las últimas cifras, notificación del sistema +
aviso en el proyecto con qué no se importó y por qué, D10 correo
fuera. Caso: Excel renovado en la misma carpeta con el mismo nombre
y su ruta vigilada declarada.
"""

import json
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__, aplicacion, notificaciones
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Carga, Columna, Fuente, Tabla
from etlmaster.formatos import escribir_xlsx
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
FILAS3 = [
    {"fecha": "2026-12-01", "importe": 10},
    {"fecha": "2026-12-02", "importe": 20},
    {"fecha": "2026-12-03", "importe": 30},
]
FILAS4 = FILAS3 + [{"fecha": "2026-12-04", "importe": 40}]


@pytest.fixture()
def avisos():
    """Notificaciones del sistema grabadas, sin tocar el escritorio."""
    grabadas = []

    def notificador(titulo, mensaje):
        grabadas.append((titulo, mensaje))
        return {"intentada": True, "entregada": True, "motivo": ""}

    notificador.grabadas = grabadas
    return notificador


@pytest.fixture()
def servicio(tmp_path, avisos):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g11.db")
    yield Servicio(
        repo, retencion_cargas=0, notificador=avisos,
        # G1.3: reintento sin esperas reales en tests.
        dormir_pasada=lambda segundos: None)
    repo.cerrar()


def _xlsx(filas, columnas=("fecha", "importe")):
    tabla = Tabla(
        columnas=tuple(
            Columna(nombre, "texto" if nombre == "fecha" else "numero")
            for nombre in columnas
        ),
        filas=tuple(filas),
    )
    return escribir_xlsx(tabla)


def _conectar(servicio, pid, fuente_ids):
    """Flujo fuente(s) -> (apilar) -> salida; devuelve salida_id."""
    flujo = servicio.obtener_flujo(pid)
    nodos = [n for n in flujo["nodos"] if n["tipo"] == "fuente"]
    conocidos = {n.get("fuente_id") for n in nodos}
    for indice, fuente_id in enumerate(fuente_ids):
        if fuente_id not in conocidos:
            nodos.append({
                "id": f"nodo-fuente-{indice}", "tipo": "fuente",
                "accion": None, "fuente_id": fuente_id,
                "nombre": "fuente", "parametros": {},
                "x": 40, "y": 40 + indice * 120})
    por_fuente = {n["fuente_id"]: n["id"] for n in nodos if n.get("fuente_id")}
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


def _suma(servicio, pid, salida_id):
    filas = servicio.resultado_salida(pid, salida_id).get("filas") or []
    return sum(float(f["importe"]) for f in filas), len(filas)


def _programacion(servicio, pid):
    return servicio.crear_programacion(pid, {
        "nombre": "Ventas de cada mañana", "frecuencia": "diaria",
        "hora": "07:30"})


def _ejecutar_ahora(servicio, pid, programacion_id):
    servicio.ejecutar_programacion_ahora(pid, programacion_id)
    for _ in range(200):
        datos = servicio.listar_programaciones(pid)
        programacion = next(
            p for p in datos["programaciones"] if p["id"] == programacion_id)
        if programacion["historial"] and \
                programacion["historial"][0]["estado"] != "en_curso":
            return datos, programacion["historial"][0]
        time.sleep(0.02)
    raise AssertionError("la pasada no terminó a tiempo")


def _proyecto_excel(servicio, tmp_path):
    """Proyecto con ventas.xlsx (suma 60) y su ruta vigilada declarada."""
    pid = servicio.crear_proyecto("Tienda")["id"]
    ruta = tmp_path / "carpeta" / "ventas.xlsx"
    ruta.parent.mkdir()
    ruta.write_bytes(_xlsx(FILAS3))
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", ruta.read_bytes())
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (60, 3)
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    return pid, fuente["id"], salida_id, ruta


# --- Versión y textos ---------------------------------------------------


def test_version_y_textos_sin_no_recarga_fuentes(servicio):
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    pid = servicio.crear_proyecto("Tienda")["id"]
    datos = servicio.listar_programaciones(pid)
    assert "ruta vigilada" in datos["que_hace"]
    assert "completa o nada" in datos["que_hace"] or \
        "no se pisan las últimas cifras" in datos["que_hace"]
    assert "nunca un correo" in datos["que_hace"]
    assert "Sin carpeta destino" in datos["que_hace"]
    assert "segundo plano" in datos["limite"]
    assert "etlmaster programador" in datos["limite"]
    assert "segundo plano" in datos["limite"]
    assert "no recarga fuentes" not in HTML
    assert "aviso-ultima-pasada" in HTML
    assert "fuentes-pasada" in HTML
    assert "data-guardar-ruta" in HTML
    assert datos["aviso_ultima_pasada"] is None


# --- Ruta vigilada: el Excel renovado -----------------------------------


def test_excel_renovado_misma_carpeta_mismo_nombre(servicio, tmp_path, avisos):
    pid, fuente_id, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    datos = servicio.listar_programaciones(pid)
    assert datos["fuentes"][0]["clase_pasada"] == "ruta_vigilada"
    assert datos["fuentes"][0]["ruta_vigilada"] == str(ruta)
    # Carmen renueva el Excel en la misma carpeta con el mismo nombre.
    ruta.write_bytes(_xlsx(FILAS4))
    programacion = _programacion(servicio, pid)
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert "datos nuevos traídos, 4 filas" in vez["resumen"]
    assert _suma(servicio, pid, salida_id) == (100, 4)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 2
    assert datos["aviso_ultima_pasada"] is None
    assert avisos.grabadas == []


def test_sin_cambios_declarado_no_rejuvenece(servicio, tmp_path):
    pid, fuente_id, salida_id, _ruta = _proyecto_excel(servicio, tmp_path)
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert "sin cambios" in vez["resumen"]
    assert _suma(servicio, pid, salida_id) == (60, 3)


def test_corrupto_no_importa_no_pisa_avisa_y_notifica(
        servicio, tmp_path, avisos):
    pid, fuente_id, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(b"esto ya no es un excel")
    programacion = _programacion(servicio, pid)
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "se han pisado las últimas cifras" in vez["error"]
    assert "ventas.xlsx" in vez["error"]
    assert "ninguna carga nueva" in vez["error"]
    assert "notificación del sistema" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    aviso = datos["aviso_ultima_pasada"]
    assert aviso is not None
    assert aviso["programacion_nombre"] == "Ventas de cada mañana"
    assert "ventas.xlsx" in aviso["texto"]
    assert len(avisos.grabadas) == 1
    assert "no se ha ejecutado" in avisos.grabadas[0][1]
    # Arreglado el archivo, la siguiente pasada buena limpia el aviso.
    ruta.write_bytes(_xlsx(FILAS4))
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert datos["aviso_ultima_pasada"] is None
    assert _suma(servicio, pid, salida_id) == (100, 4)


def test_eliminado_bloquea_con_motivo_llano(servicio, tmp_path):
    pid, fuente_id, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.unlink()
    programacion = _programacion(servicio, pid)
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "ya no está" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    assert datos["aviso_ultima_pasada"] is not None


def test_columnas_incompatibles_bloquean(servicio, tmp_path):
    pid, fuente_id, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(_xlsx(
        [{"fecha": "2026-12-01", "total": 99}], columnas=("fecha", "total")))
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "columnas incompatibles" in vez["error"]
    assert "«importe»" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1


def test_archivo_sin_ruta_bloquea_hasta_declararla(servicio, tmp_path):
    pid = servicio.crear_proyecto("Tienda")["id"]
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", _xlsx(FILAS3))
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    datos = servicio.listar_programaciones(pid)
    assert datos["fuentes"][0]["clase_pasada"] == "archivo"
    assert "Sin ruta vigilada" in datos["fuentes"][0]["texto_pasada"]
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "sin ruta vigilada declarada" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (60, 3)


# --- Atomicidad de la mezcla --------------------------------------------


def test_mezcla_atomica_ninguna_carga_nueva_si_una_falla(
        servicio, tmp_path, monkeypatch):
    pid = servicio.crear_proyecto("Tienda")["id"]
    ruta = tmp_path / "ventas.csv"
    ruta.write_text("fecha,importe\n2026-12-01,10\n", encoding="utf-8")
    archivo = servicio.subir_fuente(pid, "ventas.csv", ruta.read_bytes())
    servicio.declarar_ruta_vigilada(pid, archivo["id"], str(ruta))
    origen = {"fallo": None}

    def leer_url(direccion, **_kw):
        if origen["fallo"]:
            raise ValueError(origen["fallo"])
        return ["fecha", "importe"], [dict(FILAS3[1])], "csv"

    monkeypatch.setattr(aplicacion.fuentes_web, "leer_archivo_url", leer_url)
    web = servicio.cargar_url(pid, "https://ejemplo.es/ventas.csv")
    salida_id = _conectar(servicio, pid, [archivo["id"], web["id"]])
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (30, 2)
    # El archivo se renueva bien pero la web cae: nada se importa.
    ruta.write_text(
        "fecha,importe\n2026-12-01,10\n2026-12-05,500\n", encoding="utf-8")
    origen["fallo"] = "La dirección no responde (404)."
    programacion = _programacion(servicio, pid)
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "404" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (30, 2)
    assert len(servicio.repo.listar_cargas(archivo["id"])) == 1
    assert len(servicio.repo.listar_cargas(web["id"])) == 1
    assert datos["aviso_ultima_pasada"] is not None


def test_bd_contrasena_bloquea_sin_guardarla(servicio, monkeypatch):
    pid = servicio.crear_proyecto("Tienda")["id"]

    def leer_bd(tipo, servidor, puerto, base, usuario, contrasena,
                tabla, direccion_fijada=None):
        if contrasena != "secreta-g11":
            raise ValueError("La base de datos rechaza la contraseña.")
        return ["fecha", "importe"], [dict(f) for f in FILAS3]

    monkeypatch.setattr(aplicacion.bases_datos, "leer_tabla_bd", leer_bd)
    fuente = servicio.cargar_base_datos(pid, {
        "tipo": "postgres", "servidor": "bd.ejemplo.es", "puerto": 5432,
        "base_datos": "tienda", "usuario": "angel",
        "contrasena": "secreta-g11", "tabla": "ventas"})
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (60, 3)
    datos = servicio.listar_programaciones(pid)
    assert datos["fuentes"][0]["clase_pasada"] == "contrasena"
    programacion = _programacion(servicio, pid)
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "no tiene llave guardada" in vez["error"]
    assert "Llaves de fuentes" in vez["error"]
    assert "secreta-g11" not in json.dumps(datos)
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente["id"])) == 1


def test_foto_bloquea_la_pasada(servicio):
    pid = servicio.crear_proyecto("Tienda")["id"]
    foto = Fuente(
        id="foto-1", proyecto_id=pid, nombre="Foto cierre",
        tipo_archivo="foto", huella_sha256="x",
        columnas=(Columna("fecha", "texto"), Columna("importe", "numero")),
        creado_en=datetime(2026, 12, 1, tzinfo=UTC), origen="foto",
        detalle={"salida_nombre": "resultado"})
    servicio.repo.guardar_fuente(foto)
    servicio.repo.guardar_carga(
        Carga(id="carga-foto", fuente_id="foto-1",
              fecha=datetime(2026, 12, 1, tzinfo=UTC), num_filas=1,
              aviso_total=0),
        [{"fecha": "2026-12-01", "importe": 10}])
    _conectar(servicio, pid, ["foto-1"])
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "foto fija" in vez["error"]


def test_sin_flujo_todas_y_huerfana_no_bloquea(servicio, tmp_path):
    pid, _fid, salida_id, _ruta = _proyecto_excel(servicio, tmp_path)
    # Huérfana sin conectar: no es necesaria y no bloquea.
    servicio.subir_fuente(pid, "otra.csv", b"fecha,importe\n2026-12-01,1\n")
    datos = servicio.listar_programaciones(pid)
    assert [f["nombre"] for f in datos["fuentes"]] == ["ventas.xlsx"]
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert _suma(servicio, pid, salida_id) == (60, 3)
    # Sin flujo, todas son necesarias.
    otro = servicio.crear_proyecto("Sin flujo")["id"]
    servicio.subir_fuente(otro, "a.csv", b"fecha,importe\n2026-12-01,1\n")
    servicio.subir_fuente(otro, "b.csv", b"fecha,importe\n2026-12-01,2\n")
    datos = servicio.listar_programaciones(otro)
    assert {f["nombre"] for f in datos["fuentes"]} == {"a.csv", "b.csv"}


# --- Declarar la ruta: validación y servidor ----------------------------


def test_declarar_ruta_validaciones_y_quitarla(servicio, tmp_path):
    pid = servicio.crear_proyecto("Tienda")["id"]
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", _xlsx(FILAS3))
    with pytest.raises(ValueError, match="ruta completa"):
        servicio.declarar_ruta_vigilada(pid, fuente["id"], "carpeta/ventas.xlsx")
    with pytest.raises(ValueError, match="No existe ningún archivo"):
        servicio.declarar_ruta_vigilada(
            pid, fuente["id"], str(tmp_path / "no-esta.xlsx"))
    with pytest.raises(ValueError, match="es una carpeta"):
        servicio.declarar_ruta_vigilada(pid, fuente["id"], str(tmp_path))
    csv_ruta = tmp_path / "ventas.csv"
    csv_ruta.write_text("fecha,importe\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mismo nombre y tipo"):
        servicio.declarar_ruta_vigilada(pid, fuente["id"], str(csv_ruta))
    ruta = tmp_path / "ventas.xlsx"
    ruta.write_bytes(_xlsx(FILAS3))
    detalle = servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    assert detalle["ruta_vigilada"] == str(ruta)
    assert "no trae ni ejecuta nada" in detalle["mensaje"]
    detalle = servicio.declarar_ruta_vigilada(pid, fuente["id"], "")
    assert detalle["ruta_vigilada"] is None
    assert "quitada" in detalle["mensaje"]
    # La ruta no viaja en el archivo del proyecto exportado.
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    exportado = servicio.exportar_proyecto(pid)
    assert str(ruta) not in json.dumps(exportado, default=str)


def test_ruta_en_servidor_es_del_servidor_no_de_tu_disco(tmp_path, avisos):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/srv.db")
    cuenta = tmp_path / "cuenta"
    cuenta.mkdir()
    servicio = Servicio(
        repo, retencion_cargas=0, modo_servidor=True,
        datos_dir=cuenta, notificador=avisos)
    try:
        pid = servicio.crear_proyecto("Tienda")["id"]
        fuente = servicio.subir_fuente(pid, "ventas.xlsx", _xlsx(FILAS3))
        fuera = tmp_path / "ventas.xlsx"
        fuera.write_bytes(_xlsx(FILAS3))
        with pytest.raises(ValueError, match="carpeta de datos de tu cuenta"):
            servicio.declarar_ruta_vigilada(pid, fuente["id"], str(fuera))
        dentro = cuenta / "ventas.xlsx"
        dentro.write_bytes(_xlsx(FILAS3))
        detalle = servicio.declarar_ruta_vigilada(
            pid, fuente["id"], str(dentro))
        assert "en el servidor" in detalle["ruta_vigilada_texto"]
        assert "no es una ruta del disco de tu equipo" in \
            detalle["ruta_vigilada_texto"]
        datos = servicio.listar_programaciones(pid)
        assert datos["modo_servidor"] is True
        assert "servidor de ETLMaster en marcha" in datos["limite"]
        assert "ruta del servidor, no del disco de tu equipo" in datos["limite"]
    finally:
        repo.cerrar()


def test_api_ruta_vigilada_y_listado(servicio, tmp_path):
    pid = servicio.crear_proyecto("Tienda")["id"]
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", _xlsx(FILAS3))
    ruta = tmp_path / "ventas.xlsx"
    ruta.write_bytes(_xlsx(FILAS3))
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/fuentes/{fuente['id']}/ruta-vigilada",
        json={"ruta": str(ruta)})
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["ruta_vigilada"] == str(ruta)
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/fuentes/{fuente['id']}/ruta-vigilada",
        json={"ruta": "relativa/ventas.xlsx"})
    assert respuesta.status_code == 422
    datos = cliente.get(f"/api/proyectos/{pid}/programaciones").json()
    assert datos["fuentes"][0]["clase_pasada"] == "ruta_vigilada"
    assert "aviso_ultima_pasada" in datos


# --- Notificación del sistema -------------------------------------------


def test_notificacion_modulo_best_effort_sin_correo():
    servidor = notificaciones.notificar_sistema(
        "T", "M", modo_servidor=True)
    assert servidor["intentada"] is False
    assert "servidor" in servidor["motivo"]
    sin_binario = notificaciones.notificar_sistema(
        "T", "M", sistema="Linux", buscar=lambda _n: None)
    assert sin_binario["entregada"] is False
    assert "notify-send" in sin_binario["motivo"]
    comandos = []

    class Resultado:
        returncode = 0

    ok = notificaciones.notificar_sistema(
        "Título", "Mensaje", sistema="Linux",
        buscar=lambda n: f"/usr/bin/{n}",
        ejecutar=lambda cmd, **kw: comandos.append(cmd) or Resultado())
    assert ok["entregada"] is True
    assert comandos[0][0] == "notify-send"
    windows = notificaciones.comando_notificacion(
        "T'itulo", "Men'saje", sistema="Windows")
    assert windows[0] == "powershell"
    assert "T''itulo" in windows[-1] and "Men''saje" in windows[-1]
    macos = notificaciones.comando_notificacion(
        'T"itulo', "Mensaje", sistema="Darwin")
    assert macos[0] == "osascript"
    assert '\\"itulo' in macos[-1]

    class Fallo:
        returncode = 1

    rechazada = notificaciones.notificar_sistema(
        "T", "M", sistema="Linux", buscar=lambda n: "/usr/bin/" + n,
        ejecutar=lambda cmd, **kw: Fallo())
    assert rechazada["intentada"] is True
    assert rechazada["entregada"] is False
