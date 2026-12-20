"""Corrección D-1 QA entera Fase 3 (0.11.253): hoja eliminada (D4).

Decisión Angel D4: pasada completa o nada; si falla la importación
por hoja eliminada (o renombrada) no se mezclan renovados con
viejos, no se pisan las últimas cifras, notificación del sistema
local + aviso en el proyecto de qué no se importó y por qué
(servidor: aviso al entrar, sin correo D10). La fuente guarda las
opciones de lectura elegidas al cargar (hoja y cualquier otra:
separador, lista JSON/YAML, archivo del ZIP, tabla SQLite, ancho
fijo) y la pasada relee con ellas; fuente vieja sin elección
guardada no adivina en la pasada desatendida.
"""

import io
import json
import sqlite3
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook
from tests.test_programacion_g11_ruta_vigilada import (
    FILAS3,
    FILAS4,
    _conectar,
    _ejecutar_ahora,
    _suma,
)

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.formatos import EleccionNecesariaError
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
OTRA_100 = [{"fecha": "2026-12-05", "importe": 100}]


@pytest.fixture()
def avisos():
    grabadas = []

    def notificador(titulo, mensaje):
        grabadas.append((titulo, mensaje))
        return {"intentada": True, "entregada": True, "motivo": ""}

    notificador.grabadas = grabadas
    return notificador


@pytest.fixture()
def servicio(tmp_path, avisos):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/d1.db")
    yield Servicio(
        repo, retencion_cargas=0, notificador=avisos,
        dormir_pasada=lambda segundos: None)
    repo.cerrar()


def _libro(hojas):
    """XLSX real con las hojas dadas: {nombre: filas fecha/importe}."""
    libro = Workbook()
    primera = True
    for nombre, filas in hojas.items():
        hoja = libro.active if primera else libro.create_sheet()
        primera = False
        hoja.title = nombre
        hoja.append(["fecha", "importe"])
        for fila in filas:
            hoja.append([fila["fecha"], fila["importe"]])
    destino = io.BytesIO()
    libro.save(destino)
    return destino.getvalue()


def _proyecto(servicio, tmp_path, nombre_archivo, contenido, opciones=None,
              carpeta="carpeta"):
    """Proyecto con fuente cargada eligiendo, ejecutado y ruta vigilada."""
    pid = servicio.crear_proyecto("Tienda")["id"]
    ruta = tmp_path / carpeta / nombre_archivo
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido)
    fuente = servicio.subir_fuente(
        pid, nombre_archivo, contenido, opciones)
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    return pid, fuente["id"], salida_id, ruta


def _programacion_destino(servicio, pid, salida_id, carpeta_destino):
    carpeta_destino.mkdir(parents=True, exist_ok=True)
    return servicio.crear_programacion(pid, {
        "nombre": "Ventas de cada mañana", "frecuencia": "diaria",
        "hora": "07:30",
        "destino": {
            "carpeta": str(carpeta_destino), "salida_id": salida_id,
            "formato": "csv", "incluir_personales": False}})


def _proyecto_hoja_datos(servicio, tmp_path):
    """Libro Datos (suma 60, elegida) + Otra (999); ejecutado a 60."""
    contenido = _libro({
        "Datos": FILAS3,
        "Otra": [{"fecha": "2026-12-05", "importe": 999}]})
    pid, fuente_id, salida_id, ruta = _proyecto(
        servicio, tmp_path, "ventas.xlsx", contenido,
        {"hoja_excel": "Datos"})
    assert _suma(servicio, pid, salida_id) == (60, 3)
    fuente = servicio.repo.obtener_fuente(fuente_id)
    assert fuente.detalle["opciones_lectura"] == {"hoja_excel": "Datos"}
    return pid, fuente_id, salida_id, ruta


def test_version_011253():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


# --- Hoja eliminada / renombrada: completa o nada -----------------------


@pytest.mark.parametrize("renovado", [
    {"Otra": OTRA_100},
    {"Ventas": OTRA_100},
], ids=["eliminada", "renombrada"])
def test_hoja_elegida_ausente_no_importa_otra_en_silencio(
        servicio, tmp_path, avisos, renovado):
    pid, fuente_id, salida_id, ruta = _proyecto_hoja_datos(
        servicio, tmp_path)
    destino = tmp_path / "destino"
    programacion = _programacion_destino(servicio, pid, salida_id, destino)
    ruta.write_bytes(_libro(renovado))
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "ventas.xlsx" in vez["error"]
    assert "«Datos»" in vez["error"]
    assert "no se ha importado" in vez["error"]
    assert "Llegada de datos" in vez["error"]
    # No es un corrupto a medio guardar: ni ese texto ni reintento.
    assert "medio guardar" not in vez["error"]
    assert "Reintento" not in json.dumps(vez, default=str)
    # Cifras anteriores intactas, sin carga ni destino nuevos.
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    assert list(destino.iterdir()) == []
    aviso = datos["aviso_ultima_pasada"]
    assert aviso is not None
    assert "ventas.xlsx" in aviso["texto"]
    assert "«Datos»" in aviso["texto"]
    assert len(avisos.grabadas) == 1
    assert "no se ha ejecutado" in avisos.grabadas[0][1]


def test_hoja_elegida_sigue_entre_dos_importa_esa_sin_pedir(
        servicio, tmp_path, avisos):
    pid, fuente_id, salida_id, ruta = _proyecto_hoja_datos(
        servicio, tmp_path)
    destino = tmp_path / "destino"
    programacion = _programacion_destino(servicio, pid, salida_id, destino)
    # Datos renovada a 100 y Otra sigue ahí (y una hoja nueva más).
    ruta.write_bytes(_libro({
        "Otra": [{"fecha": "2026-12-05", "importe": 999}],
        "Datos": FILAS4,
        "Nueva": [{"fecha": "2026-12-06", "importe": 555}]}))
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert _suma(servicio, pid, salida_id) == (100, 4)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 2
    assert datos["aviso_ultima_pasada"] is None
    assert avisos.grabadas == []
    assert len(list(destino.iterdir())) == 1


def test_hoja_ausente_en_servidor_avisa_al_entrar_sin_correo(
        tmp_path, avisos):
    cuenta = tmp_path / "cuenta" / "datos"
    cuenta.mkdir(parents=True)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/srv.db")
    # Sin notificador inyectado, como en el servidor real: la
    # notificación del sistema se declara no disponible.
    servicio = Servicio(
        repo, retencion_cargas=0, modo_servidor=True, datos_dir=cuenta,
        dormir_pasada=lambda segundos: None)
    try:
        contenido = _libro({
            "Datos": FILAS3,
            "Otra": [{"fecha": "2026-12-05", "importe": 999}]})
        pid = servicio.crear_proyecto("Tienda")["id"]
        ruta = cuenta / "ventas.xlsx"
        ruta.write_bytes(contenido)
        fuente = servicio.subir_fuente(
            pid, "ventas.xlsx", contenido, {"hoja_excel": "Datos"})
        salida_id = _conectar(servicio, pid, [fuente["id"]])
        servicio.ejecutar_transformacion(pid)
        assert _suma(servicio, pid, salida_id) == (60, 3)
        servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
        destino = cuenta / "destino"
        programacion = _programacion_destino(
            servicio, pid, salida_id, destino)
        ruta.write_bytes(_libro({"Otra": OTRA_100}))
        datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
        assert vez["estado"] == "con_error"
        assert "«Datos»" in vez["error"]
        assert "ventas.xlsx" in vez["error"]
        assert _suma(servicio, pid, salida_id) == (60, 3)
        assert len(servicio.repo.listar_cargas(fuente["id"])) == 1
        assert list(destino.iterdir()) == []
        aviso = datos["aviso_ultima_pasada"]
        assert aviso is not None
        assert "«Datos»" in aviso["texto"]
        # Servidor: sin notificación del sistema y sin correo (D10).
        assert avisos.grabadas == []
        assert "notificación del sistema" in vez["error"]
        assert "correo" in vez["error"]
    finally:
        repo.cerrar()


# --- Fuente vieja sin elección guardada ---------------------------------


def _quitar_eleccion_guardada(servicio, fuente_id):
    """Deja la fuente como las de antes de 0.11.253: sin elección."""
    fuente = servicio.repo.obtener_fuente(fuente_id)
    detalle = dict(fuente.detalle)
    detalle.pop("opciones_lectura", None)
    fuente.detalle = detalle
    servicio.repo.guardar_fuente(fuente)


def test_fuente_vieja_varias_hojas_no_adivina_y_pide_recargar(
        servicio, tmp_path, avisos):
    pid, fuente_id, salida_id, ruta = _proyecto_hoja_datos(
        servicio, tmp_path)
    _quitar_eleccion_guardada(servicio, fuente_id)
    destino = tmp_path / "destino"
    programacion = _programacion_destino(servicio, pid, salida_id, destino)
    ruta.write_bytes(_libro({"Datos": FILAS4, "Otra": OTRA_100}))
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "no consta guardada la elección" in vez["error"]
    assert "«Datos»" in vez["error"] and "«Otra»" in vez["error"]
    assert "Vuelve a cargar" in vez["error"]
    assert "eligiendo" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    assert list(destino.iterdir()) == []
    assert datos["aviso_ultima_pasada"] is not None
    assert len(avisos.grabadas) == 1
    # En carga manual asistida sigue pidiendo elegir como hoy, y al
    # elegir la elección queda guardada para la próxima pasada.
    with pytest.raises(EleccionNecesariaError):
        servicio.recargar_fuente(
            pid, fuente_id, "ventas.xlsx", ruta.read_bytes())
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.xlsx", ruta.read_bytes(),
        {"hoja_excel": "Datos"})
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (100, 4)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"


def test_fuente_vieja_libro_de_una_hoja_sigue(servicio, tmp_path):
    pid, fuente_id, salida_id, ruta = _proyecto_hoja_datos(
        servicio, tmp_path)
    _quitar_eleccion_guardada(servicio, fuente_id)
    programacion = servicio.crear_programacion(pid, {
        "nombre": "Ventas", "frecuencia": "diaria", "hora": "07:30"})
    ruta.write_bytes(_libro({"Datos": FILAS4}))
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert _suma(servicio, pid, salida_id) == (100, 4)
    assert datos["aviso_ultima_pasada"] is None


def test_recargar_manual_cambia_la_eleccion_guardada(servicio, tmp_path):
    pid, fuente_id, salida_id, ruta = _proyecto_hoja_datos(
        servicio, tmp_path)
    programacion = servicio.crear_programacion(pid, {
        "nombre": "Ventas", "frecuencia": "diaria", "hora": "07:30"})
    # La persona recarga a mano aceptando un libro de una sola hoja
    # «Otra»: la pasada ya no queda atada a la hoja vieja «Datos».
    ruta.write_bytes(_libro({"Otra": OTRA_100}))
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.xlsx", ruta.read_bytes())
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (100, 1)
    ruta.write_bytes(_libro(
        {"Otra": [{"fecha": "2026-12-07", "importe": 7}]}))
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert _suma(servicio, pid, salida_id) == (7, 1)


# --- Otras opciones de lectura guardadas --------------------------------


def test_separador_csv_elegido_se_relee_igual(servicio, tmp_path):
    # Empate ; y , en cada fila: sin elección guardada la pasada
    # pediría elegir; con ella parte por punto y coma como al cargar.
    inicial = b"fecha;importe,nota\n2026-12-01;10,x\n2026-12-02;20,y\n"
    pid, fuente_id, salida_id, ruta = _proyecto(
        servicio, tmp_path, "ventas.csv", inicial,
        {"separador_csv": "punto y coma (;)"})
    filas = servicio.resultado_salida(pid, salida_id)["filas"]
    assert [f["importe,nota"] for f in filas] == ["10,x", "20,y"]
    programacion = servicio.crear_programacion(pid, {
        "nombre": "Ventas", "frecuencia": "diaria", "hora": "07:30"})
    ruta.write_bytes(
        b"fecha;importe,nota\n2026-12-03;30,z\n")
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    filas = servicio.resultado_salida(pid, salida_id)["filas"]
    assert [f["importe,nota"] for f in filas] == ["30,z"]


def test_clave_json_elegida_ausente_no_importa_otra_lista(
        servicio, tmp_path):
    inicial = json.dumps({
        "datos": FILAS3,
        "otra": [{"fecha": "2026-12-05", "importe": 999}]}).encode()
    pid, fuente_id, salida_id, ruta = _proyecto(
        servicio, tmp_path, "ventas.json", inicial,
        {"clave_json": "datos"})
    assert _suma(servicio, pid, salida_id) == (60, 3)
    programacion = servicio.crear_programacion(pid, {
        "nombre": "Ventas", "frecuencia": "diaria", "hora": "07:30"})
    # Sigue «datos» entre dos listas: importa esa sin pedir elegir.
    ruta.write_bytes(json.dumps({
        "otra": [{"fecha": "2026-12-05", "importe": 999}],
        "datos": FILAS4}).encode())
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert _suma(servicio, pid, salida_id) == (100, 4)
    # «datos» desaparece y solo queda «otra»: completa o nada.
    ruta.write_bytes(json.dumps({"otra": OTRA_100}).encode())
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "«datos»" in vez["error"]
    assert "no se ha importado" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (100, 4)
    assert datos["aviso_ultima_pasada"] is not None


def _zip(archivos):
    destino = io.BytesIO()
    with zipfile.ZipFile(destino, "w") as paquete:
        for nombre, contenido in archivos.items():
            paquete.writestr(nombre, contenido)
    return destino.getvalue()


def _csv(filas):
    lineas = ["fecha,importe"] + [
        f"{f['fecha']},{f['importe']}" for f in filas]
    return ("\n".join(lineas) + "\n").encode()


def test_archivo_zip_elegido_ausente_no_importa_otro(servicio, tmp_path):
    inicial = _zip({
        "ventas.csv": _csv(FILAS3),
        "otro.csv": _csv([{"fecha": "2026-12-05", "importe": 999}])})
    pid, fuente_id, salida_id, ruta = _proyecto(
        servicio, tmp_path, "ventas.zip", inicial,
        {"archivo_zip": "ventas.csv"})
    assert _suma(servicio, pid, salida_id) == (60, 3)
    programacion = servicio.crear_programacion(pid, {
        "nombre": "Ventas", "frecuencia": "diaria", "hora": "07:30"})
    ruta.write_bytes(_zip({
        "otro.csv": _csv(FILAS4),
        "ventas.csv": _csv(FILAS4)}))
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert _suma(servicio, pid, salida_id) == (100, 4)
    ruta.write_bytes(_zip({"otro.csv": _csv(OTRA_100)}))
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "«ventas.csv»" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (100, 4)
    assert datos["aviso_ultima_pasada"] is not None


def _sqlite(tablas):
    ruta = io.BytesIO()
    # sqlite3 necesita archivo: se crea en memoria y se serializa.
    conexion = sqlite3.connect(":memory:")
    for nombre, filas in tablas.items():
        conexion.execute(
            f'CREATE TABLE "{nombre}" (fecha TEXT, importe INTEGER)')
        conexion.executemany(
            f'INSERT INTO "{nombre}" VALUES (?, ?)',
            [(f["fecha"], f["importe"]) for f in filas])
    conexion.commit()
    datos = conexion.serialize()
    conexion.close()
    ruta.write(datos)
    return ruta.getvalue()


def test_tabla_sqlite_elegida_ausente_no_importa_otra(servicio, tmp_path):
    inicial = _sqlite({
        "ventas": FILAS3,
        "otra": [{"fecha": "2026-12-05", "importe": 999}]})
    pid, fuente_id, salida_id, ruta = _proyecto(
        servicio, tmp_path, "ventas.db", inicial,
        {"tabla_sqlite": "ventas"})
    assert _suma(servicio, pid, salida_id) == (60, 3)
    programacion = servicio.crear_programacion(pid, {
        "nombre": "Ventas", "frecuencia": "diaria", "hora": "07:30"})
    ruta.write_bytes(_sqlite({"otra": OTRA_100}))
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "«ventas»" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert datos["aviso_ultima_pasada"] is not None


def test_ancho_fijo_definido_se_relee_igual(servicio, tmp_path):
    columnas = [
        {"nombre": "fecha", "desde": 1, "hasta": 10},
        {"nombre": "importe", "desde": 12, "hasta": 16}]
    inicial = b"2026-12-01 10   \n2026-12-02 20   \n2026-12-03 30   \n"
    pid, fuente_id, salida_id, ruta = _proyecto(
        servicio, tmp_path, "ventas.dat", inicial,
        {"columnas_ancho_fijo": columnas})
    assert _suma(servicio, pid, salida_id) == (60, 3)
    programacion = servicio.crear_programacion(pid, {
        "nombre": "Ventas", "frecuencia": "diaria", "hora": "07:30"})
    ruta.write_bytes(
        b"2026-12-01 10   \n2026-12-02 20   \n"
        b"2026-12-03 30   \n2026-12-04 40   \n")
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert _suma(servicio, pid, salida_id) == (100, 4)


def test_eleccion_viaja_en_exportacion_sin_ruta(servicio, tmp_path):
    pid, fuente_id, _salida_id, ruta = _proyecto_hoja_datos(
        servicio, tmp_path)
    contenido, _nombre, _tipo = servicio.exportar_proyecto(pid)
    texto = contenido.decode("utf-8")
    assert "opciones_lectura" in texto
    assert "Datos" in texto
    assert str(ruta) not in texto
    importado = servicio.importar_proyecto(contenido)
    fuentes = servicio.repo.listar_fuentes(importado["id"])
    assert fuentes[0].detalle["opciones_lectura"] == {
        "hoja_excel": "Datos"}
    assert "ruta_vigilada" not in fuentes[0].detalle
