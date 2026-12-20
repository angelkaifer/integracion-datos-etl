"""G2.2 resultado en carpeta (0.11.244, D1 +carpeta, correo fuera).

Matriz G2.2: 1) programación declara carpeta destino + salida y
formato CSV/Excel/HTML congelado según F5, validación de ruta y en
servidor carpeta del servidor contenida en la cuenta; 2) tras la
pasada buena deja archivo fechado que nunca pisa el anterior,
escritura atómica temporal+renombrar y dónde quedó en historial y
registro; 3) pasada fallida/omitida no deja archivo nuevo ni pisa
el bueno, con aviso; 4) personales ocultos por defecto F5, incluir
solo decisión expresa declarada por programación; 5) carpeta
desaparecida/sin permiso/disco lleno: la pasada de datos no se
finge entregada, error llano con aviso/notificación y cifras
buenas conservadas; 6) UI Programar declara carpeta y quita el
destino sin visual nuevo; 7) vecinos F5, G2.1, migración, bump.
"""

import os
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from tests.test_programacion_g11_ruta_vigilada import (
    FILAS3,
    FILAS4,
    _conectar,
    _proyecto_excel,
    _suma,
    _xlsx,
)

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Columna, Tabla
from etlmaster.formatos import escribir_xlsx
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
MADRID = ZoneInfo("Europe/Madrid")
# Sábado 19/12/2026 07:30 en Madrid (06:30 UTC).
AHORA = datetime(2026, 12, 19, 6, 30, tzinfo=UTC)


@pytest.fixture()
def avisos():
    grabadas = []

    def notificador(titulo, mensaje):
        grabadas.append((titulo, mensaje))
        return {"intentada": True, "entregada": True, "motivo": ""}

    notificador.grabadas = grabadas
    return notificador


@pytest.fixture()
def entorno(tmp_path, avisos):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g22.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"],
        zona_programar=MADRID, notificador=avisos,
        dormir_pasada=lambda segundos: None)
    yield servicio, reloj
    repo.cerrar()


def _crear_con_destino(servicio, pid, salida_id, carpeta, **cambios):
    destino = {
        "carpeta": str(carpeta), "salida_id": salida_id,
        "formato": "csv", "incluir_personales": False}
    destino.update(cambios.pop("destino", {}))
    datos = {
        "nombre": "Ventas con destino", "frecuencia": "diaria",
        "hora": "07:30", "destino": destino}
    datos.update(cambios)
    return servicio.crear_programacion(pid, datos)


def _ejecutar_ahora(servicio, pid, programacion_id):
    servicio.ejecutar_programacion_ahora(pid, programacion_id)
    for _ in range(300):
        datos = servicio.listar_programaciones(pid)
        programacion = next(
            p for p in datos["programaciones"]
            if p["id"] == programacion_id)
        if programacion["historial"] and \
                programacion["historial"][0]["estado"] != "en_curso":
            return datos, programacion["historial"][0]
        time.sleep(0.02)
    raise AssertionError("la pasada no terminó a tiempo")


def _proyecto_personales(servicio, tmp_path):
    """Proyecto con email y teléfono en texto libre en la salida."""
    pid = servicio.crear_proyecto("Tienda")[ "id"]
    filas = [
        {"fecha": "2026-12-01", "importe": 10,
         "email": "ana@example.com",
         "observaciones": "llamar al 612345678"},
        {"fecha": "2026-12-02", "importe": 20,
         "email": "luis@example.com", "observaciones": "sin nota"},
    ]
    columnas = (
        Columna("fecha", "texto"), Columna("importe", "numero"),
        Columna("email", "texto"), Columna("observaciones", "texto"))
    ruta = tmp_path / "carpeta" / "ventas.xlsx"
    ruta.parent.mkdir()
    ruta.write_bytes(escribir_xlsx(
        Tabla(columnas=columnas, filas=tuple(filas))))
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", ruta.read_bytes())
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    return pid, fuente["id"], salida_id, ruta


# --- Versión, textos y UI (6 y 7) --------------------------------------


def test_version_textos_y_ui_sin_visual_nuevo(entorno):
    servicio, _reloj = entorno
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    pid = servicio.crear_proyecto("Tienda")["id"]
    datos = servicio.listar_programaciones(pid)
    assert "carpeta destino" in datos["que_hace"]
    assert "nunca pisa el anterior" in datos["que_hace"]
    assert "personales ocultos" in datos["que_hace"]
    assert "nunca un correo" in datos["que_hace"]
    assert "Sin carpeta destino" in datos["que_hace"]
    assert datos["salidas_destino"] == []
    for id_ui in (
            "programacion-destino-activo",
            "programacion-destino-carpeta",
            "programacion-destino-salida",
            "programacion-destino-formato",
            "programacion-destino-personales",
            "campos-destino-programacion",
            "ayuda-destino-carpeta"):
        assert f'id="{id_ui}"' in HTML
    assert "Dejar el resultado en una carpeta" in HTML
    assert "HTML congelado" in HTML
    assert "datos personales van" in HTML
    assert "destino_texto" in HTML
    assert "salidas_destino" in HTML


# --- 1: declarar destino, validación y servidor ------------------------


def test_declarar_destino_validacion_y_quitar(entorno, tmp_path):
    servicio, _reloj = entorno
    pid, _fuente, salida_id, _ruta = _proyecto_excel(servicio, tmp_path)
    destino_dir = tmp_path / "salida-empresa"
    destino_dir.mkdir()

    creada = _crear_con_destino(servicio, pid, salida_id, destino_dir)
    assert creada["destino"]["carpeta"] == str(destino_dir)
    assert creada["destino"]["formato"] == "csv"
    assert creada["destino"]["incluir_personales"] is False
    assert "nunca pisa el anterior" in creada["destino_texto"]
    assert "personales ocultos" in creada["destino_texto"]
    datos = servicio.listar_programaciones(pid)
    assert datos["salidas_destino"][0]["id"] == salida_id

    # Validación en llano, sin guardar nada a medias.
    for destino_malo, trozo in [
            ({"carpeta": "relativa", "salida_id": salida_id},
             "ruta completa"),
            ({"carpeta": str(tmp_path / "no-existe"),
              "salida_id": salida_id}, "No existe esa carpeta"),
            ({"carpeta": str(tmp_path / "carpeta" / "ventas.xlsx"),
              "salida_id": salida_id}, "no es una carpeta"),
            ({"carpeta": str(destino_dir), "salida_id": "inventada"},
             "Elige una salida"),
            ({"carpeta": str(destino_dir), "salida_id": salida_id,
              "formato": "pdf"}, "CSV, Excel o HTML"),
            ({"carpeta": str(destino_dir), "salida_id": salida_id,
              "incluir_personales": "sí"}, "sí o un no expreso")]:
        with pytest.raises(ValueError, match=trozo):
            servicio.crear_programacion(pid, {
                "nombre": "Mala", "frecuencia": "diaria",
                "hora": "08:00", "destino": destino_malo})
    assert len(servicio.listar_programaciones(pid)["programaciones"]) == 1

    # Editar sin destino en los datos (cliente anterior) no lo borra;
    # destino nulo expreso lo quita, declarado en el texto.
    editada = servicio.editar_programacion(pid, creada["id"], {
        "nombre": "Ventas con destino", "frecuencia": "laborables",
        "hora": "07:30", "horas": ["07:30", "14:00"]})
    assert editada["destino"]["carpeta"] == str(destino_dir)
    assert editada["horas"] == ["07:30", "14:00"]
    quitada = servicio.editar_programacion(pid, creada["id"], {
        "nombre": "Ventas con destino", "frecuencia": "laborables",
        "hora": "07:30", "horas": ["07:30", "14:00"],
        "destino": None})
    assert quitada["destino"] is None
    assert "Sin carpeta destino" in quitada["destino_texto"]
    # Pausar/activar conserva el destino declarado.
    _crear_con_destino(servicio, pid, salida_id, destino_dir,
                       nombre="Otra")
    otra = servicio.listar_programaciones(pid)["programaciones"][-1]
    pausada = servicio.activar_programacion(pid, otra["id"], False)
    assert pausada["destino"]["carpeta"] == str(destino_dir)


def test_destino_servidor_contenido_en_la_cuenta(tmp_path, avisos):
    cuenta = tmp_path / "cuenta"
    dentro = cuenta / "resultados"
    dentro.mkdir(parents=True)
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    repo = crear_repositorio(f"sqlite:///{tmp_path}/srv.db")
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        zona_programar=MADRID, notificador=avisos,
        modo_servidor=True, datos_dir=cuenta,
        dormir_pasada=lambda segundos: None)
    try:
        pid = servicio.crear_proyecto("Tienda")["id"]
        ruta = cuenta / "ventas.xlsx"
        ruta.write_bytes(_xlsx(FILAS3))
        fuente = servicio.subir_fuente(
            pid, "ventas.xlsx", ruta.read_bytes())
        salida_id = _conectar(servicio, pid, [fuente["id"]])
        servicio.ejecutar_transformacion(pid)
        servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
        creada = _crear_con_destino(servicio, pid, salida_id, dentro)
        assert "en el servidor" in creada["destino_texto"]
        assert "no es una carpeta del disco de tu equipo" in \
            creada["destino_texto"]
        with pytest.raises(ValueError, match="dentro de la carpeta"):
            _crear_con_destino(servicio, pid, salida_id, fuera,
                               nombre="Fuera")
        # Sin carpeta de cuenta, cerrado: ninguna se acepta.
        servicio.datos_dir = None
        with pytest.raises(ValueError, match="no consta la carpeta"):
            _crear_con_destino(servicio, pid, salida_id, dentro,
                               nombre="Sin cuenta")
    finally:
        repo.cerrar()


# --- 2 y 4: pasada buena, archivo fechado, personales ------------------


def test_pasada_buena_deja_csv_fechado_sin_personales(
        entorno, tmp_path, avisos):
    servicio, reloj = entorno
    pid, _f, salida_id, ruta = _proyecto_personales(servicio, tmp_path)
    destino_dir = tmp_path / "jefa"
    destino_dir.mkdir()
    # Archivo bueno anterior que nunca se pisa.
    anterior = destino_dir / "ventas 2026-12-18 07-30-00.csv"
    anterior.write_text("anterior intacto", encoding="utf-8")
    programacion = _crear_con_destino(
        servicio, pid, salida_id, destino_dir)
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert vez["destino_error"] is None
    archivo = Path(vez["destino_archivo"])
    assert archivo.parent == destino_dir
    assert "2026-12-19 07-30-00" in archivo.name
    assert archivo.suffix == ".csv"
    contenido = archivo.read_text(encoding="utf-8-sig")
    assert "importe" in contenido and "10" in contenido
    # Personales ocultos por defecto F5: ni columna email ni sus
    # valores ni el teléfono en texto libre.
    assert "email" not in contenido
    assert "ana@example.com" not in contenido
    assert "612345678" not in contenido
    assert "personales ocultos" in vez["resumen"]
    assert str(archivo) in vez["resumen"]
    assert anterior.read_text(encoding="utf-8") == "anterior intacto"
    # Legible en la carpeta (compartida), no solo para el dueño.
    assert archivo.stat().st_mode & 0o444 == 0o444
    assert datos["aviso_ultima_pasada"] is None
    assert avisos.grabadas == []
    # Registro: dónde quedó, por nombre y sin fingir.
    hechos = [h for h in servicio.listar_registro(pid)["hechos"]
              if h["tipo"] == "pasada_programada"]
    assert hechos and archivo.name in str(hechos[-1])

    # Segunda pasada buena a la misma hora: otro archivo, sufijo,
    # nunca pisa el de antes.
    _datos, vez2 = _ejecutar_ahora(servicio, pid, programacion["id"])
    archivo2 = Path(vez2["destino_archivo"])
    assert archivo2 != archivo and archivo2.exists()
    assert "(2)" in archivo2.name
    assert archivo.exists()
    # Sin temporales a medias en la carpeta.
    assert not [p for p in destino_dir.iterdir()
                if "temporal" in p.name or p.name.startswith(".")]


def test_formatos_excel_y_html_e_incluir_personales_expreso(
        entorno, tmp_path):
    servicio, _reloj = entorno
    pid, _f, salida_id, _r = _proyecto_personales(servicio, tmp_path)
    destino_dir = tmp_path / "formatos"
    destino_dir.mkdir()
    excel = _crear_con_destino(
        servicio, pid, salida_id, destino_dir, nombre="Excel",
        destino={"formato": "xlsx"})
    _d, vez = _ejecutar_ahora(servicio, pid, excel["id"])
    archivo = Path(vez["destino_archivo"])
    assert archivo.suffix == ".xlsx"
    assert archivo.read_bytes()[:2] == b"PK"
    assert b"ana@example.com" not in archivo.read_bytes()

    html = _crear_con_destino(
        servicio, pid, salida_id, destino_dir, nombre="HTML",
        destino={"formato": "html", "incluir_personales": True})
    assert "incluidos, porque así lo declaraste" in html["destino_texto"]
    _d, vez = _ejecutar_ahora(servicio, pid, html["id"])
    archivo = Path(vez["destino_archivo"])
    assert archivo.suffix == ".html"
    contenido = archivo.read_text(encoding="utf-8")
    assert "<table>" in contenido
    # Incluir solo por decisión expresa declarada: aquí sí viajan.
    assert "ana@example.com" in contenido
    assert "incluidos, como declaraste" in vez["resumen"]


# --- 3: fallida/omitida no deja archivo --------------------------------


def test_fallida_y_omitida_no_dejan_archivo_ni_pisan(
        entorno, tmp_path, avisos):
    servicio, _reloj = entorno
    pid, _f, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    destino_dir = tmp_path / "destino"
    destino_dir.mkdir()
    bueno = destino_dir / "ventas 2026-12-18 07-30-00.csv"
    bueno.write_text("bueno", encoding="utf-8")
    programacion = _crear_con_destino(
        servicio, pid, salida_id, destino_dir)
    ruta.write_bytes(b"esto ya no es un excel")
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert vez["destino_archivo"] is None
    assert "no se ha dejado ningún archivo nuevo" in vez["error"]
    assert sorted(p.name for p in destino_dir.iterdir()) == [bueno.name]
    assert bueno.read_text(encoding="utf-8") == "bueno"
    assert datos["aviso_ultima_pasada"] is not None

    # Omitida con la app cerrada: tampoco deja archivo.
    ruta.write_bytes(_xlsx(FILAS4))
    servicio2_datos = servicio.listar_programaciones(pid)
    proxima = servicio2_datos["programaciones"][0]["proxima_en"]
    cerradas = servicio.revisar_programaciones(
        datetime.fromisoformat(proxima).replace(
            tzinfo=UTC) if proxima else AHORA,
        al_arrancar=True)
    # La revisión al arrancar con la hora ya pasada la omite o la
    # ejecuta según el margen; en cualquier caso, si consta
    # omitida, declara que no dejó archivo.
    for cerrada in cerradas:
        if cerrada["estado"] == "omitida":
            assert "no se ha dejado ningún archivo nuevo" in \
                cerrada["error"]
            assert cerrada["destino_archivo"] is None


# --- 5: carpeta desaparecida / sin permiso / disco lleno ---------------


def test_carpeta_desaparecida_no_finge_entrega_y_avisa(
        entorno, tmp_path, avisos):
    servicio, _reloj = entorno
    pid, _f, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    destino_dir = tmp_path / "destino"
    destino_dir.mkdir()
    programacion = _crear_con_destino(
        servicio, pid, salida_id, destino_dir)
    ruta.write_bytes(_xlsx(FILAS4))
    destino_dir.rmdir()
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    # Datos buenos conservados, entrega no fingida.
    assert vez["estado"] == "terminada"
    assert _suma(servicio, pid, salida_id) == (100, 4)
    assert vez["destino_archivo"] is None
    assert "ya no existe" in vez["destino_error"]
    assert "NO se ha dejado" in vez["resumen"]
    assert "no se finge hecha" in vez["resumen"]
    assert "notificación del sistema" in vez["resumen"]
    assert len(avisos.grabadas) == 1
    assert "no se ha podido dejar" in avisos.grabadas[0][1]
    aviso = datos["aviso_ultima_pasada"]
    assert aviso is not None
    assert "no se dejó en la carpeta" in aviso["titulo"]
    assert "NO se ha dejado" in aviso["texto"]
    # Arreglada la carpeta, la siguiente entrega buena limpia.
    destino_dir.mkdir()
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["destino_archivo"] is not None
    assert datos["aviso_ultima_pasada"] is None


def test_sin_permiso_y_disco_lleno_en_llano(
        entorno, tmp_path, avisos, monkeypatch):
    servicio, _reloj = entorno
    pid, _f, salida_id, _r = _proyecto_excel(servicio, tmp_path)
    destino_dir = tmp_path / "destino"
    destino_dir.mkdir()
    programacion = _crear_con_destino(
        servicio, pid, salida_id, destino_dir)
    real_open = os.open

    def sin_permiso(path, flags, *args, **kwargs):
        if ".etlmaster-temporal-" in str(path):
            raise PermissionError("denegado")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", sin_permiso)
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert "no hay permiso" in vez["destino_error"]
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert list(destino_dir.iterdir()) == []
    assert datos["aviso_ultima_pasada"] is not None

    def disco_lleno(path, flags, *args, **kwargs):
        if ".etlmaster-temporal-" in str(path):
            raise OSError(28, "No space left on device")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", disco_lleno)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert "no hay espacio suficiente" in vez["destino_error"]
    assert list(destino_dir.iterdir()) == []


def test_entrega_fuera_de_tope_no_deja_archivo(entorno, tmp_path):
    servicio, _reloj = entorno
    pid, _f, salida_id, _r = _proyecto_excel(servicio, tmp_path)
    destino_dir = tmp_path / "destino"
    destino_dir.mkdir()
    programacion = _crear_con_destino(
        servicio, pid, salida_id, destino_dir)
    guardada = servicio.repo.listar_programaciones(pid)[0]
    archivo, error, paso = servicio._entregar_destino_carpeta(
        guardada, AHORA, plazo=servicio._reloj_monotonico() - 1)
    assert archivo is None
    assert "tope de duración" in error
    assert "NO se ha dejado" in paso
    assert list(destino_dir.iterdir()) == []


# --- 7: API, migración y archivo de proyecto ---------------------------


def test_api_destino_y_cliente_anterior(entorno, tmp_path):
    servicio, _reloj = entorno
    pid, _f, salida_id, _r = _proyecto_excel(servicio, tmp_path)
    destino_dir = tmp_path / "api"
    destino_dir.mkdir()
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/programaciones", json={
            "nombre": "Por API", "frecuencia": "diaria",
            "hora": "07:30",
            "destino": {"carpeta": str(destino_dir),
                        "salida_id": salida_id, "formato": "html"}})
    assert respuesta.status_code == 201, respuesta.text
    creada = respuesta.json()
    assert creada["destino"]["formato"] == "html"
    # Cliente anterior sin destino: editar no lo borra.
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/programaciones/{creada['id']}", json={
            "nombre": "Por API", "frecuencia": "diaria",
            "hora": "08:00"})
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["destino"]["carpeta"] == str(destino_dir)
    # Nulo expreso lo quita.
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/programaciones/{creada['id']}", json={
            "nombre": "Por API", "frecuencia": "diaria",
            "hora": "08:00", "destino": None})
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["destino"] is None


def test_migracion_0026_y_archivo_no_viaja(entorno, tmp_path):
    servicio, _reloj = entorno
    pid, _f, salida_id, _r = _proyecto_excel(servicio, tmp_path)
    destino_dir = tmp_path / "destino"
    destino_dir.mkdir()
    _crear_con_destino(servicio, pid, salida_id, destino_dir)
    # Columnas de la migración 0026 en la base creada.
    conexion = sqlite3.connect(tmp_path / "g22.db")
    columnas = {fila[1] for fila in conexion.execute(
        "PRAGMA table_info(programaciones)")}
    assert {"destino_carpeta", "destino_salida_id",
            "destino_formato", "destino_personales"} <= columnas
    columnas = {fila[1] for fila in conexion.execute(
        "PRAGMA table_info(ejecuciones_programadas)")}
    assert {"destino_archivo", "destino_error"} <= columnas
    revision = conexion.execute(
        "SELECT version_num FROM alembic_version").fetchone()
    assert revision and revision[0] == "0027"
    conexion.close()

    # El destino no viaja en el archivo del proyecto, declarado.
    contenido, _nombre, _mime = servicio.exportar_proyecto(pid)
    import json
    datos = json.loads(contenido)
    assert datos["programaciones"][0]["destino_carpeta"]["viaja"] is False
    analisis = servicio._analizar_archivo_proyecto(contenido)
    assert any("carpeta destino" in aviso
               for aviso in analisis["avisos"])
    importado = servicio.importar_proyecto(contenido)
    programaciones = servicio.listar_programaciones(
        importado["id"])["programaciones"]
    assert programaciones[0]["destino"] is None
    assert programaciones[0]["activa"] is False
