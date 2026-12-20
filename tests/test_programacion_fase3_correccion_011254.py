"""Corrección P-1 re-QA Fase 3 (0.11.254): elección guardada inválida.

D4 completa o nada: un detalle importado o corrupto con forma
válida pero valor inválido (separador inventado, ancho fijo
solapado/duplicado/de más) no importa mal ni pisa cifras, pero la
pasada lo trataba como archivo a medio guardar: reintentaba 30 s
sin decir que lo que falla es la elección guardada ni la salida de
recargar eligiendo. Ahora todas las opciones de lectura se validan
contra el dominio real del lector; valor inválido = error no
reintentable con aviso de qué fuente, qué elección no vale y la
salida, en local y en servidor, sin destino y sin correo (D10).
Descartar el valor en silencio no vale: la pasada adivinaría otra
cosa. En carga manual, la misma opción inválida es error llano.
"""

import json
import time
from pathlib import Path

import pytest
from tests.test_programacion_g11_ruta_vigilada import (
    _conectar,
    _ejecutar_ahora,
    _suma,
)

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.formatos import (
    EleccionInvalidaError,
    leer_archivo_con_avisos,
    validar_opciones_lectura,
)
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
CSV3 = b"fecha;importe\n2026-12-01;10\n2026-12-02;20\n2026-12-03;30\n"
CSV4 = CSV3 + b"2026-12-04;40\n"
DAT3 = b"2026-12-01 10   \n2026-12-02 20   \n2026-12-03 30   \n"
DAT4 = DAT3 + b"2026-12-04 40   \n"
ANCHO_VALIDO = [
    {"nombre": "fecha", "desde": 1, "hasta": 10},
    {"nombre": "importe", "desde": 12, "hasta": 16}]


@pytest.fixture()
def avisos():
    grabadas = []

    def notificador(titulo, mensaje):
        grabadas.append((titulo, mensaje))
        return {"intentada": True, "entregada": True, "motivo": ""}

    notificador.grabadas = grabadas
    return notificador


@pytest.fixture()
def esperas():
    return []


@pytest.fixture()
def servicio(tmp_path, avisos, esperas):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/p1.db")
    yield Servicio(
        repo, retencion_cargas=0, notificador=avisos,
        dormir_pasada=esperas.append)
    repo.cerrar()


def test_version_011254():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


# --- Dominio entero de las opciones de lectura -------------------------


@pytest.mark.parametrize("opciones", [
    {"separador_csv": "basura-inventada"},
    {"separador_csv": ""},
    {"separador_csv": 59},
    {"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": 1, "hasta": 10},
        {"nombre": "importe", "desde": 5, "hasta": 16}]},
    {"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": 1, "hasta": 10},
        {"nombre": "fecha", "desde": 12, "hasta": 16}]},
    {"columnas_ancho_fijo": [
        {"nombre": f"c{i}", "desde": i + 1, "hasta": i + 1}
        for i in range(1001)]},
    {"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": 0, "hasta": 10}]},
    {"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": -3, "hasta": 10}]},
    {"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": 10, "hasta": 1}]},
    {"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": 1, "hasta": 100_001}]},
    {"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": True, "hasta": 10}]},
    {"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": 1.5, "hasta": 10}]},
    {"columnas_ancho_fijo": [{"nombre": " ", "desde": 1, "hasta": 10}]},
    {"columnas_ancho_fijo": []},
    {"columnas_ancho_fijo": "fecha"},
    {"hoja_excel": 123},
    {"hoja_excel": ""},
    {"hoja_excel": "h" * 256},
    {"hoja_excel": "Datos\x00"},
    {"clave_json": 123},
    {"clave_json": "c" * 4097},
    {"archivo_zip": ""},
    {"archivo_zip": "../../etc/passwd"},
    {"archivo_zip": "/etc/passwd"},
    {"archivo_zip": "carpeta\\ventas.csv"},
    {"tabla_sqlite": ""},
    {"tabla_sqlite": 123},
    "texto suelto",
    ["hoja_excel"],
], ids=lambda o: str(o)[:40])
def test_opcion_invalida_no_se_descarta_en_silencio(opciones):
    with pytest.raises(EleccionInvalidaError) as fallo:
        validar_opciones_lectura(opciones)
    assert "no vale" in str(fallo.value) or "no valen" in str(fallo.value)


@pytest.mark.parametrize("opciones", [
    None,
    {},
    {"separador_csv": ","},
    {"separador_csv": ";"},
    {"separador_csv": "\t"},
    {"separador_csv": "|"},
    {"separador_csv": "coma (,)"},
    {"separador_csv": "punto y coma (;)"},
    {"separador_csv": "tabulador"},
    {"separador_csv": "barra vertical (|)"},
    # Adyacentes sin solape, orden de salida distinto al de
    # posiciones y hasta en el tope: elecciones reales que siguen.
    {"columnas_ancho_fijo": [
        {"nombre": "importe", "desde": 11, "hasta": 16},
        {"nombre": "fecha", "desde": 1, "hasta": 10}]},
    {"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": 1, "hasta": 100_000}]},
    {"columnas_ancho_fijo": [
        {"nombre": f"c{i}", "desde": i + 1, "hasta": i + 1}
        for i in range(1000)]},
    {"hoja_excel": "Datos"},
    {"hoja_excel": "h" * 255},
    # La lista bajo la clave «» existe de verdad y se puede elegir.
    {"clave_json": ""},
    {"clave_json": "c" * 4096},
    {"archivo_zip": "carpeta/ventas.csv"},
    {"tabla_sqlite": "ventas"},
    # Clave desconocida y conocida a None: no son elección, no mandan.
    {"inventada": "x", "hoja_excel": None},
], ids=lambda o: str(o)[:40])
def test_opcion_valida_en_el_limite_sigue(opciones):
    limpias = validar_opciones_lectura(opciones)
    assert isinstance(limpias, dict)


def test_carga_manual_opcion_invalida_error_llano(servicio, tmp_path):
    with pytest.raises(EleccionInvalidaError) as fallo:
        leer_archivo_con_avisos(
            "ventas.csv", CSV3, {"separador_csv": "basura-inventada"})
    assert "separador elegido no vale" in str(fallo.value)
    assert "basura-inventada" in str(fallo.value)
    assert "Elige de nuevo" in str(fallo.value)
    # También la opción que no toca a este formato: todas se validan.
    pid = servicio.crear_proyecto("Tienda")["id"]
    with pytest.raises(ValueError, match="la hoja elegida no vale"):
        servicio.subir_fuente(
            pid, "ventas.csv", CSV3, {"hoja_excel": "h" * 256})
    with pytest.raises(ValueError, match="se solapan"):
        servicio.subir_fuente(pid, "ventas.dat", DAT3, {
            "columnas_ancho_fijo": [
                {"nombre": "fecha", "desde": 1, "hasta": 10},
                {"nombre": "importe", "desde": 5, "hasta": 16}]})
    assert servicio.repo.listar_fuentes(pid) == []


# --- Pasada real: sin reintento, cifras intactas, aviso con salida -----


def _proyecto(servicio, tmp_path, nombre, contenido, opciones):
    pid = servicio.crear_proyecto("Tienda")["id"]
    ruta = tmp_path / "carpeta" / nombre
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido)
    fuente = servicio.subir_fuente(pid, nombre, contenido, opciones)
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (60, 3)
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    destino = tmp_path / "destino"
    destino.mkdir(exist_ok=True)
    programacion = servicio.crear_programacion(pid, {
        "nombre": "Ventas de cada mañana", "frecuencia": "diaria",
        "hora": "07:30",
        "destino": {
            "carpeta": str(destino), "salida_id": salida_id,
            "formato": "csv", "incluir_personales": False}})
    return pid, fuente["id"], salida_id, ruta, destino, programacion


def _corromper_eleccion(servicio, fuente_id, opciones):
    fuente = servicio.repo.obtener_fuente(fuente_id)
    detalle = dict(fuente.detalle)
    detalle["opciones_lectura"] = opciones
    fuente.detalle = detalle
    servicio.repo.guardar_fuente(fuente)


def _pasada_invalida(servicio, esperas, pid, programacion, fuente_id,
                     salida_id, destino, *trozos):
    inicio = time.monotonic()
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    # Sin reintento: ni espera grabada ni 30 s de reloj.
    assert esperas == []
    assert time.monotonic() - inicio < 10
    assert vez["estado"] == "con_error"
    for trozo in trozos:
        assert trozo in vez["error"], vez["error"]
    assert "elección de lectura guardada" in vez["error"]
    assert "no vale" in vez["error"]
    assert "Llegada de datos" in vez["error"]
    assert "eligiendo de nuevo" in vez["error"]
    assert "medio guardar" not in vez["error"]
    assert "puede estar" not in vez["error"]
    assert "Reintento" not in json.dumps(vez, default=str)
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    assert list(destino.iterdir()) == []
    aviso = datos["aviso_ultima_pasada"]
    assert aviso is not None
    assert "elección de lectura guardada" in aviso["texto"]
    return datos, vez


def test_pasada_separador_basura_sin_reintento(
        servicio, tmp_path, avisos, esperas):
    pid, fuente_id, salida_id, ruta, destino, programacion = _proyecto(
        servicio, tmp_path, "ventas.csv", CSV3, {"separador_csv": ";"})
    _corromper_eleccion(
        servicio, fuente_id, {"separador_csv": "basura-inventada"})
    ruta.write_bytes(CSV4)
    _pasada_invalida(
        servicio, esperas, pid, programacion, fuente_id, salida_id,
        destino, "ventas.csv", "basura-inventada",
        "el separador elegido no vale")
    assert len(avisos.grabadas) == 1
    # La salida funciona: recargar eligiendo deja la elección buena
    # guardada y la siguiente pasada importa el renovado.
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv", CSV4, {"separador_csv": ";"})
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (100, 4)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert esperas == []


@pytest.mark.parametrize("opciones,trozo", [
    ({"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": 1, "hasta": 10},
        {"nombre": "importe", "desde": 5, "hasta": 16}]}, "se solapan"),
    ({"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": 1, "hasta": 10},
        {"nombre": "fecha", "desde": 12, "hasta": 16}]},
     "dos columnas llamadas «fecha»"),
    ({"columnas_ancho_fijo": [
        {"nombre": f"c{i}", "desde": i + 1, "hasta": i + 1}
        for i in range(1001)]}, "máximo es 1000"),
    ({"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": -1, "hasta": 10}]},
     "las posiciones de «fecha» no valen"),
    ({"columnas_ancho_fijo": [
        {"nombre": "fecha", "desde": 10, "hasta": 1}]},
     "las posiciones de «fecha» no valen"),
], ids=["solapadas", "duplicadas", "mas-de-1000", "negativo", "invertido"])
def test_pasada_ancho_fijo_invalido_sin_reintento(
        servicio, tmp_path, avisos, esperas, opciones, trozo):
    pid, fuente_id, salida_id, ruta, destino, programacion = _proyecto(
        servicio, tmp_path, "ventas.dat", DAT3,
        {"columnas_ancho_fijo": ANCHO_VALIDO})
    _corromper_eleccion(servicio, fuente_id, opciones)
    ruta.write_bytes(DAT4)
    _pasada_invalida(
        servicio, esperas, pid, programacion, fuente_id, salida_id,
        destino, "ventas.dat", trozo)
    assert len(avisos.grabadas) == 1


def test_pasada_detalle_importado_con_basura_sin_reintento(
        servicio, tmp_path, avisos, esperas):
    # El repro de la QA: .etlmaster con datos cuyo detalle trae la
    # elección inválida; se importa igual, se declara la ruta y la
    # pasada bloquea nombrando la elección, sin reintentar.
    pid, fuente_id, salida_id, ruta, _destino, _prog = _proyecto(
        servicio, tmp_path, "ventas.csv", CSV3, {"separador_csv": ";"})
    contenido, _nombre, _tipo = servicio.exportar_proyecto(
        pid, con_datos=True)
    datos_archivo = json.loads(contenido.decode("utf-8"))
    datos_archivo["fuentes"][0]["detalle"]["opciones_lectura"] = {
        "separador_csv": "basura-inventada"}
    importado = servicio.importar_proyecto(
        json.dumps(datos_archivo).encode("utf-8"))
    pid2 = importado["id"]
    fuente2 = servicio.repo.listar_fuentes(pid2)[0]
    salida2 = servicio.repo.listar_salidas(pid2)[0].id
    servicio.ejecutar_transformacion(pid2)
    assert _suma(servicio, pid2, salida2) == (60, 3)
    ruta.write_bytes(CSV4)
    servicio.declarar_ruta_vigilada(pid2, fuente2.id, str(ruta))
    destino2 = tmp_path / "destino2"
    destino2.mkdir()
    programacion2 = servicio.crear_programacion(pid2, {
        "nombre": "Ventas", "frecuencia": "diaria", "hora": "07:30",
        "destino": {
            "carpeta": str(destino2), "salida_id": salida2,
            "formato": "csv", "incluir_personales": False}})
    _pasada_invalida(
        servicio, esperas, pid2, programacion2, fuente2.id, salida2,
        destino2, "ventas.csv", "basura-inventada")


def test_pasada_separador_basura_en_servidor_sin_reintento(
        tmp_path, avisos, esperas):
    cuenta = tmp_path / "cuenta" / "datos"
    cuenta.mkdir(parents=True)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/srv.db")
    servicio = Servicio(
        repo, retencion_cargas=0, modo_servidor=True, datos_dir=cuenta,
        dormir_pasada=esperas.append)
    try:
        pid = servicio.crear_proyecto("Tienda")["id"]
        ruta = cuenta / "ventas.csv"
        ruta.write_bytes(CSV3)
        fuente = servicio.subir_fuente(
            pid, "ventas.csv", CSV3, {"separador_csv": ";"})
        salida_id = _conectar(servicio, pid, [fuente["id"]])
        servicio.ejecutar_transformacion(pid)
        assert _suma(servicio, pid, salida_id) == (60, 3)
        servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
        destino = cuenta / "destino"
        destino.mkdir()
        programacion = servicio.crear_programacion(pid, {
            "nombre": "Ventas", "frecuencia": "diaria", "hora": "07:30",
            "destino": {
                "carpeta": str(destino), "salida_id": salida_id,
                "formato": "csv", "incluir_personales": False}})
        _corromper_eleccion(
            servicio, fuente["id"],
            {"separador_csv": "basura-inventada"})
        ruta.write_bytes(CSV4)
        _datos, vez = _pasada_invalida(
            servicio, esperas, pid, programacion, fuente["id"],
            salida_id, destino, "ventas.csv", "basura-inventada")
        # Servidor: aviso al entrar, sin notificación ni correo (D10).
        assert avisos.grabadas == []
        assert "notificación del sistema" in vez["error"]
        assert "correo" in vez["error"]
    finally:
        repo.cerrar()
