"""Rendimiento y disco lleno (0.9.8): hueco del entorno Sofía.

100.500 pedidos: ejecutar tardaba 33-48 s en la VM, la BD crecía
~221 MB por tanda y con el disco lleno la ejecución moría por
«database or disk is full» con la descarga en 500. Aquí: el error
llega en llano sin perder lo anterior, re-ejecutar sin cambios no
lee las filas de cada paso y las filas se guardan sin repetir los
nombres de columna. Más la observación baja de QA 0.9.6: el detalle
del aviso sumaba 11 sobre un titular de 9 por filas solapadas.
"""

import errno
import threading
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import (
    MENSAJE_SIN_ESPACIO,
    ErrorEspacioDisco,
    crear_repositorio,
    es_error_espacio,
)
from fabricas import ejecutar_api, esperar_ejecucion

VENTAS = ("cliente,canal,importe\nLucía,web,120.50\nMarcos,tienda,85\nAna,web,45.99\n").encode()


def _cliente(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)), raise_server_exceptions=False), repo


def _proyecto_con_salida(cliente):
    proyecto_id = cliente.post("/api/proyectos", json={"nombre": "Sofía"}).json()["id"]
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto_id}/fuentes",
        files={"archivo": ("ventas.csv", VENTAS, "text/csv")},
    )
    assert respuesta.status_code == 201, respuesta.text
    flujo = cliente.get(f"/api/proyectos/{proyecto_id}/flujo").json()
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida = {
        "id": "nodo-salida",
        "tipo": "salida",
        "accion": None,
        "fuente_id": None,
        "nombre": "Ventas limpias",
        "parametros": {},
        "x": 40.0,
        "y": 460.0,
    }
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto_id}/flujo",
        json={
            "nodos": flujo["nodos"] + [salida],
            "conexiones": [
                {
                    "id": "c1",
                    "origen_id": fuente["id"],
                    "destino_id": salida["id"],
                    "salida": "correcta",
                    "puerto": 0,
                }
            ],
        },
    )
    assert respuesta.status_code == 200, respuesta.text
    return proyecto_id


def _disco_lleno(*_args, **_kwargs):
    raise OperationalError("INSERT", {}, Exception("database or disk is full"))


def test_es_error_espacio_cubre_sqlite_postgres_y_sistema():
    assert es_error_espacio(Exception("database or disk is full"))
    assert es_error_espacio(OSError(errno.ENOSPC, "No space left on device"))
    assert es_error_espacio(OperationalError("INSERT", {}, Exception("No space left on device")))
    assert not es_error_espacio(ValueError("otra cosa"))


def test_disco_lleno_al_cargar_en_llano_sin_fuente_huerfana(tmp_path, monkeypatch):
    cliente, repo = _cliente(tmp_path)
    proyecto_id = cliente.post("/api/proyectos", json={"nombre": "Sofía"}).json()["id"]
    monkeypatch.setattr(repo, "guardar_carga", _disco_lleno)
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto_id}/fuentes",
        files={"archivo": ("ventas.csv", VENTAS, "text/csv")},
    )
    assert respuesta.status_code == 507
    assert respuesta.json()["detail"] == MENSAJE_SIN_ESPACIO
    # Nada a medias: ni fuente huérfana ni nodo en el lienzo.
    detalle = cliente.get(f"/api/proyectos/{proyecto_id}").json()
    assert detalle["fuentes"] == []
    flujo = cliente.get(f"/api/proyectos/{proyecto_id}/flujo").json()
    assert flujo["nodos"] == []


def test_disco_lleno_al_ejecutar_en_llano_y_resultado_anterior_intacto(tmp_path, monkeypatch):
    cliente, repo = _cliente(tmp_path)
    proyecto_id = _proyecto_con_salida(cliente)
    estado = ejecutar_api(cliente, proyecto_id)
    assert "3 filas" in estado["resumen"]

    monkeypatch.setattr(repo, "guardar_ejecucion", _disco_lleno)
    respuesta = cliente.post(f"/api/proyectos/{proyecto_id}/ejecutar")
    assert respuesta.status_code == 202
    estado = esperar_ejecucion(cliente, proyecto_id)
    assert estado["error"] == MENSAJE_SIN_ESPACIO
    assert estado["resumen"] == MENSAJE_SIN_ESPACIO
    # El proyecto se abre y la salida anterior sigue descargable.
    monkeypatch.undo()
    salidas = cliente.get(f"/api/proyectos/{proyecto_id}/salidas").json()
    descarga = cliente.get(
        f"/api/proyectos/{proyecto_id}/salidas/{salidas[0]['id']}/descargar",
        params={"formato": "csv"},
    )
    assert descarga.status_code == 200
    assert "Lucía" in descarga.text


def test_iniciar_ejecucion_consta_en_curso_aunque_el_hilo_tarde(tmp_path, monkeypatch):
    """QA 0.10.2: bajo carga el hilo tardaba más de 1 s en registrarse.

    Iniciar esperaba ese plazo y devolvía el estado anterior con
    «ejecutando» falso; quien consultaba creía que ya había terminado
    y leía un error que aún no existía. Ahora la ejecución consta en
    curso antes de lanzar el hilo, tarde lo que tarde en arrancar.
    """
    cliente, repo = _cliente(tmp_path)
    proyecto_id = _proyecto_con_salida(cliente)
    ejecutar_api(cliente, proyecto_id)
    servicio = Servicio(repo)
    soltar = threading.Event()
    cargar_flujo = repo.cargar_flujo

    def cargar_flujo_lento(pid):
        if threading.current_thread().name.startswith("ejecucion-"):
            soltar.wait(timeout=30)
        return cargar_flujo(pid)

    monkeypatch.setattr(repo, "cargar_flujo", cargar_flujo_lento)
    monkeypatch.setattr(repo, "guardar_ejecucion", _disco_lleno)
    try:
        estado = servicio.iniciar_ejecucion(proyecto_id)
        assert estado["ejecutando"] is True
        assert servicio.estado_ejecucion(proyecto_id)["ejecutando"] is True
    finally:
        soltar.set()
    plazo = time.monotonic() + 60
    while servicio.estado_ejecucion(proyecto_id)["ejecutando"]:
        assert time.monotonic() < plazo, "La ejecución no terminó en 60 segundos."
        time.sleep(0.05)
    estado = servicio.estado_ejecucion(proyecto_id)
    assert estado["error"] == MENSAJE_SIN_ESPACIO
    assert estado["resumen"] == MENSAJE_SIN_ESPACIO


def test_disco_lleno_al_descargar_en_llano_sin_500(tmp_path, monkeypatch):
    cliente, repo = _cliente(tmp_path)
    proyecto_id = _proyecto_con_salida(cliente)
    ejecutar_api(cliente, proyecto_id)
    salidas = cliente.get(f"/api/proyectos/{proyecto_id}/salidas").json()

    def sin_espacio(*_args, **_kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(repo, "resultado_por_huella", sin_espacio)
    descarga = cliente.get(
        f"/api/proyectos/{proyecto_id}/salidas/{salidas[0]['id']}/descargar",
        params={"formato": "csv"},
    )
    assert descarga.status_code == 507
    assert descarga.json()["detail"] == MENSAJE_SIN_ESPACIO


def test_error_espacio_es_value_error_llano():
    with pytest.raises(ValueError, match="No hay espacio suficiente"):
        raise ErrorEspacioDisco(MENSAJE_SIN_ESPACIO)


def test_detalle_aviso_suma_titular_con_solapadas():
    """QA 0.9.6: 9 fechas malas, 2 también con presupuesto mal."""
    apartadas = [
        {
            "fila": {"fecha": "31/02/2026", "presupuesto": "hasta 200 mil"},
            "columnas_malas": ("fecha", "presupuesto"),
            "motivo": "x",
            "tipos": {"fecha": "fecha", "presupuesto": "texto"},
        }
    ] * 2 + [
        {
            "fila": {"fecha": "31/02/2026", "presupuesto": "200000"},
            "columnas_malas": ("fecha",),
            "motivo": "x",
            "tipos": {"fecha": "fecha", "presupuesto": "texto"},
        }
    ] * 7
    informe = Servicio._informe_no_encajan(apartadas, 9, "ejecucion")
    assert informe["filas"] == 9
    assert sum(columna["filas"] for columna in informe["columnas"]) == 9
    assert [columna["columna"] for columna in informe["columnas"]] == ["fecha"]
    assert informe["columnas"][0]["solapadas"] == 2


def test_filas_guardadas_sin_repetir_nombres_de_columna(tmp_path):
    cliente, repo = _cliente(tmp_path)
    proyecto_id = _proyecto_con_salida(cliente)
    ejecutar_api(cliente, proyecto_id)
    with repo.motor.connect() as conexion:
        cargadas = [
            fila[0] for fila in conexion.exec_driver_sql("SELECT datos_json FROM filas_cargadas")
        ]
        resultados = [
            fila[0]
            for fila in conexion.exec_driver_sql(
                "SELECT datos_json FROM filas_resultado WHERE clase='correcta'"
            )
        ]
    assert cargadas and all(texto.startswith("[") for texto in cargadas)
    assert resultados and all(texto.startswith("[") for texto in resultados)
    assert not any("cliente" in texto for texto in cargadas + resultados)
    # Y se leen de vuelta tal cual.
    salidas = cliente.get(f"/api/proyectos/{proyecto_id}/salidas").json()
    descarga = cliente.get(
        f"/api/proyectos/{proyecto_id}/salidas/{salidas[0]['id']}/descargar",
        params={"formato": "csv"},
    )
    assert "Lucía" in descarga.text and "120,50" in descarga.text


def test_reejecutar_sin_cambios_no_lee_filas_reutilizadas(tmp_path, monkeypatch):
    cliente, repo = _cliente(tmp_path)
    proyecto_id = _proyecto_con_salida(cliente)
    ejecutar_api(cliente, proyecto_id)
    lecturas = []
    original = repo.resultado_por_huella

    def espia(*args, **kwargs):
        lecturas.append(kwargs.get("incluir_filas", True))
        return original(*args, **kwargs)

    monkeypatch.setattr(repo, "resultado_por_huella", espia)
    estado = ejecutar_api(cliente, proyecto_id)
    assert "3 filas" in estado["resumen"]
    assert lecturas and not any(lecturas)
