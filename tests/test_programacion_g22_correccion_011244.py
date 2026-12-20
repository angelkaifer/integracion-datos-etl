"""Corrección G2.2 (0.11.244): los 4 parciales de la QA ciega.

P1 el HTML de la carpeta destino es HTML congelado de la salida
con título y procedencia dentro (fecha de la pasada y fuentes),
no la tabla genérica «Datos». P2 una salida con nombre muy largo
entrega con el nombre de archivo recortado seguro, conservando
sello y extensión, sin culpar a la carpeta. P3 quitar el destino
y redeclarar uno nuevo no resucita el aviso de la entrega fallida
vieja (migración 0027, versión de la declaración). P4 editar
nombre u horario no queda bloqueado por la carpeta desaparecida
ni por la salida borrada si el destino no se toca; cambiar el
destino sí se valida entero.
"""

import sqlite3
from pathlib import Path

import pytest
from tests.test_programacion_g11_ruta_vigilada import _proyecto_excel
from tests.test_programacion_g22_destino_carpeta import (
    _crear_con_destino,
    _ejecutar_ahora,
    _proyecto_personales,
    avisos,  # noqa: F401  (fixture reutilizada)
    entorno,  # noqa: F401  (fixture reutilizada)
)

from etlmaster import __version__
from etlmaster.aplicacion import _nombre_archivo_destino
from etlmaster.dominio import Columna, Tabla
from etlmaster.formatos import escribir_html

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_version_y_migracion_0027(entorno, tmp_path):  # noqa: F811
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    servicio, _reloj = entorno
    pid, _f, salida_id, _r = _proyecto_excel(servicio, tmp_path)
    destino_dir = tmp_path / "destino"
    destino_dir.mkdir()
    _crear_con_destino(servicio, pid, salida_id, destino_dir)
    conexion = sqlite3.connect(tmp_path / "g22.db")
    for tabla in ("programaciones", "ejecuciones_programadas"):
        columnas = {fila[1] for fila in conexion.execute(
            f"PRAGMA table_info({tabla})")}
        assert "destino_version" in columnas
    revision = conexion.execute(
        "SELECT version_num FROM alembic_version").fetchone()
    assert revision and revision[0] == "0027"
    conexion.close()
    # La salida borrada se enseña declarada en el select al editar.
    assert "una salida que ya no existe en este proyecto" in HTML


# --- P1: HTML congelado de la salida con procedencia --------------------


def test_html_destino_con_titulo_fecha_y_fuentes(entorno, tmp_path):  # noqa: F811
    servicio, _reloj = entorno
    pid, _f, salida_id, _r = _proyecto_personales(servicio, tmp_path)
    destino_dir = tmp_path / "destino"
    destino_dir.mkdir()
    programacion = _crear_con_destino(
        servicio, pid, salida_id, destino_dir,
        destino={"formato": "html"})
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    contenido = Path(vez["destino_archivo"]).read_text(encoding="utf-8")
    # Título de la salida, no «Datos» genérico.
    assert "<title>resultado</title>" in contenido
    assert "<h1>resultado</h1>" in contenido
    assert "<title>Datos</title>" not in contenido
    # Procedencia dentro: proyecto, programación, fecha y fuentes.
    assert "Procedencia" in contenido
    assert "del proyecto «Tienda»" in contenido
    assert "pasada programada buena «Ventas con destino»" in contenido
    assert "19/12/2026" in contenido
    assert "Fuentes de esta salida: «ventas»." in contenido
    assert "HTML congelado" in contenido
    assert "sin JavaScript ni red" in contenido
    assert "<script" not in contenido
    # Personales ocultos también en título y procedencia.
    assert "ana@example.com" not in contenido
    assert "612345678" not in contenido
    assert "Datos personales ocultos" in contenido
    # Sin rutas del equipo dentro del archivo.
    assert str(tmp_path) not in contenido


def test_html_generico_sin_titulo_como_siempre():
    tabla = Tabla(
        columnas=(Columna("importe", "numero"),),
        filas=({"importe": 10},))
    contenido = escribir_html(tabla).decode("utf-8")
    assert "<title>Datos</title>" in contenido
    assert "Procedencia" not in contenido
    # Título y procedencia se escapan como los datos.
    contenido = escribir_html(
        tabla, titulo="<script>x</script>",
        procedencia=["Fuente «<b>ventas</b>»"]).decode("utf-8")
    assert "<script>x</script>" not in contenido
    assert "&lt;script&gt;" in contenido
    assert "&lt;b&gt;ventas&lt;/b&gt;" in contenido


# --- P2: nombre de salida largo -----------------------------------------


def test_nombre_archivo_destino_recorta_seguro():
    nombre = _nombre_archivo_destino(
        "á" * 330, "2026-12-19 07-30-00", "csv")
    assert len(nombre.encode("utf-8")) <= 200
    assert nombre.endswith(" 2026-12-19 07-30-00.csv")
    assert nombre.startswith("á")
    corto = _nombre_archivo_destino(
        "resultado", "2026-12-19 07-30-00", "csv")
    assert corto == "resultado 2026-12-19 07-30-00.csv"


def test_salida_nombre_largo_entrega_sin_culpar_carpeta(
        entorno, tmp_path):  # noqa: F811
    servicio, _reloj = entorno
    pid, _f, salida_id, _r = _proyecto_excel(servicio, tmp_path)
    # Renombrar la salida con un nombre larguísimo, como en la QA.
    flujo = servicio.obtener_flujo(pid)
    for nodo in flujo["nodos"]:
        if nodo["tipo"] == "salida":
            nodo["nombre"] = "resultado de ventas " + "á" * 330
    servicio.guardar_flujo(pid, flujo["nodos"], flujo["conexiones"])
    servicio.ejecutar_transformacion(pid)
    destino_dir = tmp_path / "destino"
    destino_dir.mkdir()
    programacion = _crear_con_destino(
        servicio, pid, salida_id, destino_dir)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert vez["destino_error"] is None
    archivo = Path(vez["destino_archivo"])
    assert archivo.exists()
    assert len(archivo.name.encode("utf-8")) <= 210
    assert archivo.name.endswith("2026-12-19 07-30-00.csv")
    # Segunda entrega en el mismo segundo: sufijo, sin pisar.
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["destino_error"] is None
    assert Path(vez["destino_archivo"]).name.endswith(
        "2026-12-19 07-30-00 (2).csv")
    assert len(list(destino_dir.iterdir())) == 2


# --- P3: redeclarar no resucita el aviso viejo ---------------------------


def test_redeclarar_destino_no_resucita_aviso(entorno, tmp_path):  # noqa: F811
    servicio, _reloj = entorno
    pid, _f, salida_id, _r = _proyecto_excel(servicio, tmp_path)
    destino_dir = tmp_path / "destino"
    destino_dir.mkdir()
    programacion = _crear_con_destino(
        servicio, pid, salida_id, destino_dir)
    destino_dir.rmdir()
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["destino_error"]
    assert datos["aviso_ultima_pasada"] is not None
    # Editar nombre/horario con el mismo destino no limpia el aviso.
    servicio.editar_programacion(pid, programacion["id"], {
        "nombre": "Ventas renombrada", "frecuencia": "diaria",
        "hora": "08:00",
        "destino": {"carpeta": str(destino_dir),
                    "salida_id": salida_id, "formato": "csv",
                    "incluir_personales": False}})
    datos = servicio.listar_programaciones(pid)
    assert datos["aviso_ultima_pasada"] is not None
    # Historial anterior a la 0027 (sin versión guardada): el aviso
    # sigue hasta redeclarar, tampoco resucita después.
    from dataclasses import replace
    guardada = servicio.repo.listar_programaciones(pid)[0]
    servicio.repo.guardar_programacion(
        replace(guardada, destino_version=0))
    vez_guardada = servicio.repo.listar_ejecuciones_programadas(
        programacion["id"])[0]
    servicio.repo.guardar_ejecucion_programada(
        replace(vez_guardada, destino_version=None))
    assert servicio.listar_programaciones(
        pid)["aviso_ultima_pasada"] is not None
    # Quitar el destino limpia; redeclarar uno nuevo (carpeta que
    # existe) no resucita el fallo viejo.
    servicio.editar_programacion(pid, programacion["id"], {
        "nombre": "Ventas renombrada", "frecuencia": "diaria",
        "hora": "08:00", "destino": None})
    assert servicio.listar_programaciones(
        pid)["aviso_ultima_pasada"] is None
    nuevo_dir = tmp_path / "nuevo-destino"
    nuevo_dir.mkdir()
    servicio.editar_programacion(pid, programacion["id"], {
        "nombre": "Ventas renombrada", "frecuencia": "diaria",
        "hora": "08:00",
        "destino": {"carpeta": str(nuevo_dir),
                    "salida_id": salida_id, "formato": "csv",
                    "incluir_personales": False}})
    datos = servicio.listar_programaciones(pid)
    assert datos["aviso_ultima_pasada"] is None
    # Y si la entrega con el destino nuevo falla, avisa de nuevo.
    nuevo_dir.rmdir()
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["destino_error"]
    assert datos["aviso_ultima_pasada"] is not None
    assert str(nuevo_dir) in datos["aviso_ultima_pasada"]["texto"]


# --- P4: editar nombre/horario sin tocar el destino ----------------------


def test_editar_nombre_horario_carpeta_desaparecida(
        entorno, tmp_path):  # noqa: F811
    servicio, _reloj = entorno
    pid, _f, salida_id, _r = _proyecto_excel(servicio, tmp_path)
    destino_dir = tmp_path / "destino"
    destino_dir.mkdir()
    programacion = _crear_con_destino(
        servicio, pid, salida_id, destino_dir)
    destino_dir.rmdir()
    # La UI manda siempre el destino tal cual: no bloquea.
    editada = servicio.editar_programacion(pid, programacion["id"], {
        "nombre": "Otro nombre", "frecuencia": "laborables",
        "hora": "09:15", "horas": ["09:15"],
        "destino": {"carpeta": str(destino_dir),
                    "salida_id": salida_id, "formato": "csv",
                    "incluir_personales": False}})
    assert editada["nombre"] == "Otro nombre"
    assert editada["hora"] == "09:15"
    assert editada["destino"]["carpeta"] == str(destino_dir)
    # Cambiar el destino a una carpeta que no existe sí se valida.
    with pytest.raises(ValueError, match="No existe esa carpeta"):
        servicio.editar_programacion(pid, programacion["id"], {
            "nombre": "Otro nombre", "frecuencia": "laborables",
            "hora": "09:15",
            "destino": {"carpeta": str(tmp_path / "no-existe"),
                        "salida_id": salida_id, "formato": "csv",
                        "incluir_personales": False}})


def test_editar_nombre_horario_salida_borrada(entorno, tmp_path):  # noqa: F811
    servicio, _reloj = entorno
    pid, _f, salida_id, _r = _proyecto_excel(servicio, tmp_path)
    destino_dir = tmp_path / "destino"
    destino_dir.mkdir()
    programacion = _crear_con_destino(
        servicio, pid, salida_id, destino_dir)
    # La salida declarada se borra del proyecto.
    servicio.repo.guardar_salidas(pid, [])
    assert servicio.repo.obtener_salida(salida_id) is None
    # Select vacío (salida_id "") con el resto tal cual: no bloquea
    # y el destino declarado se conserva, declarado como roto.
    editada = servicio.editar_programacion(pid, programacion["id"], {
        "nombre": "Otro nombre", "frecuencia": "diaria",
        "hora": "10:00",
        "destino": {"carpeta": str(destino_dir), "salida_id": "",
                    "formato": "csv", "incluir_personales": False}})
    assert editada["nombre"] == "Otro nombre"
    assert editada["destino"]["salida_id"] == salida_id
    assert "ya no existe" in editada["destino_texto"]
    # Con el id declarado tal cual (opción enseñada en la UI) igual.
    editada = servicio.editar_programacion(pid, programacion["id"], {
        "nombre": "Otro nombre", "frecuencia": "diaria",
        "hora": "11:00",
        "destino": {"carpeta": str(destino_dir),
                    "salida_id": salida_id, "formato": "csv",
                    "incluir_personales": False}})
    assert editada["hora"] == "11:00"
    # Cambiar de salida a una inventada sí se valida.
    with pytest.raises(ValueError, match="Elige una salida"):
        servicio.editar_programacion(pid, programacion["id"], {
            "nombre": "Otro nombre", "frecuencia": "diaria",
            "hora": "11:00",
            "destino": {"carpeta": str(destino_dir),
                        "salida_id": "inventada", "formato": "csv",
                        "incluir_personales": False}})
