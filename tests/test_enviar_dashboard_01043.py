"""Enviar a dashboard desde el banco de construcción (0.10.43).

Botón «Enviar a dashboard» en los resultados aptos, como pidió Angel:
solo llega a Informes lo que la persona envía, una tarjeta vinculada
por pieza (reenviar actualiza), con procedencia y fecha, sin
redirección automática. Criterio de aptitud pieza a pieza, tarjeta
desactualizada o en error sin cifras viejas como actuales, comparar
sin R con descriptivos marcados sin contraste, vuelta al banco desde
la tarjeta, copia congelada con procedencia, migración 0012 y
exportar/importar con tarjetas vinculadas (formato versión 4).
"""

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.banco import aptitud_dashboard
from etlmaster.dominio import Informe, PiezaBanco
from etlmaster.persistencia import aplicar_migraciones, crear_repositorio
from test_banco_construccion_01042 import (
    AHORA,
    MotorRSimulado,
    MotorRSinR,
    _piezas_ventas,
    _proyecto_con_salida,
)

DASHBOARD_JS = (
    Path(__file__).resolve().parent.parent
    / "src" / "etlmaster" / "activos" / "dashboard.js"
).read_text(encoding="utf-8")
INTERFAZ = (
    Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html"
).read_text(encoding="utf-8")


@pytest.fixture
def servicio(tmp_path: Path):
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'prueba.db'}")
    yield Servicio(repo, reloj=lambda: AHORA, motor_r=MotorRSinR())
    repo.cerrar()


def _banco_ventas(servicio: Servicio) -> tuple[str, list[dict], list[dict]]:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    servicio.guardar_banco(proyecto_id, piezas, cables)
    return proyecto_id, piezas, cables


def _aptitudes(banco: dict) -> dict[str, dict]:
    return {pieza["id"]: pieza["dashboard"] for pieza in banco["piezas"]}


def _tarjeta(servicio: Servicio, proyecto_id: str, pieza_id: str) -> dict:
    return next(
        informe
        for informe in servicio.dashboard(proyecto_id)["informes"]
        if informe.get("pieza_id") == pieza_id
    )


def test_aptitud_pieza_a_pieza(servicio: Servicio) -> None:
    proyecto_id, _piezas, _cables = _banco_ventas(servicio)
    aptitudes = _aptitudes(servicio.obtener_banco(proyecto_id))
    # Al día con resultado presentable: tabla, resumen y gráfico aptos.
    for pieza_id in ("e1", "f1", "a1", "g1"):
        assert aptitudes[pieza_id]["apto"] is True, pieza_id
    assert aptitudes["g1"]["clase"] == "grafico"
    # Comparar sin ejecutar y texto que espera su cifra: no aptos.
    for pieza_id in ("cmp1", "t1"):
        assert aptitudes[pieza_id]["apto"] is False
        assert "desactualizada" in aptitudes[pieza_id]["motivo"]
    # Sin R, comparar ejecutado es apto sin contraste; texto sigue no.
    servicio.ejecutar_banco(proyecto_id, hasta_pieza_id="cmp1")
    aptitudes = _aptitudes(servicio.obtener_banco(proyecto_id))
    assert aptitudes["cmp1"]["apto"] is True
    assert aptitudes["cmp1"]["sin_contraste_r"] is True
    assert aptitudes["t1"]["apto"] is False
    # Con R y ejecutado todo, comparar y texto son aptos plenos.
    servicio.motor_r = MotorRSimulado()
    servicio.ejecutar_banco(proyecto_id)
    aptitudes = _aptitudes(servicio.obtener_banco(proyecto_id))
    assert aptitudes["cmp1"]["apto"] is True
    assert aptitudes["cmp1"]["sin_contraste_r"] is False
    assert aptitudes["t1"]["apto"] is True
    assert aptitudes["t1"]["clase"] == "texto"


def test_aptitud_sin_configurar_error_y_vacio(servicio: Servicio) -> None:
    proyecto_id, piezas, cables = _banco_ventas(servicio)
    # Sin configurar: agrupar sin columna.
    piezas[2]["parametros"] = {"medida": "media"}
    banco = servicio.guardar_banco(proyecto_id, piezas, cables)
    assert _aptitudes(banco)["a1"]["apto"] is False
    assert "no se puede enviar" in _aptitudes(banco)["a1"]["motivo"]
    # Error: resumir una columna de texto como número.
    piezas[2]["parametros"] = {
        "agrupar": "canal",
        "medida": "media",
        "campo_medida": "canal",
    }
    banco = servicio.guardar_banco(proyecto_id, piezas, cables)
    assert _aptitudes(banco)["a1"]["apto"] is False
    assert "error" in _aptitudes(banco)["a1"]["motivo"]
    # Vacío: filtro que deja cero filas y gráfico sin puntos.
    piezas[1]["parametros"]["valor"] = "1999"
    piezas[2]["parametros"] = {
        "agrupar": "canal",
        "medida": "media",
        "campo_medida": "importe",
    }
    banco = servicio.guardar_banco(proyecto_id, piezas, cables)
    aptitudes = _aptitudes(banco)
    assert aptitudes["f1"]["apto"] is False
    assert "no tiene filas" in aptitudes["f1"]["motivo"]
    assert aptitudes["g1"]["apto"] is False
    assert "sin puntos" in aptitudes["g1"]["motivo"] or "puntos" in aptitudes["g1"]["motivo"]
    # Freno de supuestos: grupo con una sola fila no es un resultado.
    pieza = PiezaBanco("c", proyecto_id, "comparar_grupos", "Comparar")
    parcial = {
        "tabla": {"columnas": [], "filas": [{"canal": "Online"}]},
        "cifra": {"diferencia": 7},
        "sin_contraste_r": False,
    }
    aptitud = aptitud_dashboard(pieza, "error", parcial, "grupo pequeño")
    assert aptitud["apto"] is False


def test_enviar_crea_tarjeta_vinculada_y_reenviar_actualiza(
    servicio: Servicio,
) -> None:
    proyecto_id, _piezas, _cables = _banco_ventas(servicio)
    # Nada llega solo: antes de enviar no hay tarjetas.
    assert servicio.dashboard(proyecto_id)["informes"] == []
    respuesta = servicio.enviar_pieza_dashboard(proyecto_id, "g1", "Ventas por canal")
    assert respuesta["creada"] is True
    assert "Enviado al dashboard" in respuesta["mensaje"]
    tarjeta = _tarjeta(servicio, proyecto_id, "g1")
    assert tarjeta["nombre"] == "Ventas por canal"
    assert tarjeta["tipo"] == "pieza"
    assert tarjeta["pieza_nombre"] == "Gráfico de barras"
    assert "banco de construcción" in tarjeta["procedencia_texto"]
    assert tarjeta["grafico_banco"]["puntos"] == [
        {"x": "Online", "y": 38},
        {"x": "Tienda", "y": 31},
    ]
    assert tarjeta["tabla"]["filas"] == [
        {"canal": "Online", "media de importe": 38},
        {"canal": "Tienda", "media de importe": 31},
    ]
    assert tarjeta["estado_datos"]["codigo"] == "actual"
    assert tarjeta["ejecutado_en"] == AHORA.isoformat()
    # Reenviar actualiza la misma tarjeta y su título, no crea otra.
    respuesta = servicio.enviar_pieza_dashboard(proyecto_id, "g1", "Ventas 2026")
    assert respuesta["creada"] is False
    assert respuesta["informe_id"] == tarjeta["id"]
    informes = servicio.dashboard(proyecto_id)["informes"]
    assert len(informes) == 1
    assert informes[0]["nombre"] == "Ventas 2026"
    # El banco sabe que la pieza ya está en el dashboard.
    assert _aptitudes(servicio.obtener_banco(proyecto_id))["g1"]["en_dashboard"] == {
        "informe_id": tarjeta["id"],
        "nombre": "Ventas 2026",
    }
    # Título editable después, en la propia tarjeta.
    editada = servicio.editar_informe(
        proyecto_id, tarjeta["id"], "Ventas por canal 2026", "", [], "pieza", tipo="pieza"
    )
    assert editada["nombre"] == "Ventas por canal 2026"
    assert editada["pieza_id"] == "g1"
    # Enviar una pieza no apta falla en llano y no crea nada.
    with pytest.raises(ValueError, match="desactualizada"):
        servicio.enviar_pieza_dashboard(proyecto_id, "cmp1")
    assert len(servicio.dashboard(proyecto_id)["informes"]) == 1


def test_tarjeta_se_actualiza_al_reejecutar_con_fecha(
    servicio: Servicio,
) -> None:
    reloj = {"ahora": AHORA}
    servicio.reloj = lambda: reloj["ahora"]  # noqa: SLF001 - reloj de prueba
    proyecto_id, piezas, cables = _banco_ventas(servicio)
    servicio.enviar_pieza_dashboard(proyecto_id, "a1")
    tarjeta = _tarjeta(servicio, proyecto_id, "a1")
    assert tarjeta["tabla"]["filas"][0]["media de importe"] == 38
    # Cambiar el filtro recalcula la pieza viva y la tarjeta la sigue.
    piezas[1]["parametros"]["valor"] = "2025"
    servicio.guardar_banco(proyecto_id, piezas, cables)
    tarjeta = _tarjeta(servicio, proyecto_id, "a1")
    assert tarjeta["tabla"]["filas"] == [{"canal": "Online", "media de importe": 10, "filas": 1}]
    # Datos nuevos y reejecutar la salida: la tarjeta se actualiza
    # con las cifras nuevas y la fecha de la ejecución nueva.
    reloj["ahora"] = AHORA + timedelta(days=1)
    flujo = servicio.obtener_flujo(proyecto_id)
    fuente_id = next(n["fuente_id"] for n in flujo["nodos"] if n["tipo"] == "fuente")
    servicio.recargar_fuente(
        proyecto_id,
        fuente_id,
        "ventas.csv",
        b"canal,anio,importe\nOnline,2025,20\nTienda,2026,30\n",
    )
    servicio.ejecutar_transformacion(proyecto_id)
    tarjeta = _tarjeta(servicio, proyecto_id, "a1")
    assert tarjeta["tabla"]["filas"] == [{"canal": "Online", "media de importe": 20, "filas": 1}]
    assert tarjeta["ejecutado_en"] == (AHORA + timedelta(days=1)).isoformat()
    assert tarjeta["estado_datos"]["codigo"] == "actual"


def test_tarjeta_desactualizada_y_en_error_sin_cifras_viejas(
    servicio: Servicio,
) -> None:
    servicio.motor_r = MotorRSimulado()
    proyecto_id, piezas, cables = _banco_ventas(servicio)
    servicio.ejecutar_banco(proyecto_id, hasta_pieza_id="cmp1")
    servicio.enviar_pieza_dashboard(proyecto_id, "cmp1")
    servicio.enviar_pieza_dashboard(proyecto_id, "a1")
    # Cambiar la entrada deja comparar desactualizada: lo guardado se
    # enseña etiquetado como antiguo con su fecha, nunca como actual.
    piezas[1]["parametros"]["valor"] = "2025"
    servicio.guardar_banco(proyecto_id, piezas, cables)
    tarjeta = _tarjeta(servicio, proyecto_id, "cmp1")
    assert tarjeta["estado_datos"]["codigo"] == "desactualizada"
    assert tarjeta["antiguo"] is True
    assert any("último resultado guardado" in aviso for aviso in tarjeta["avisos"])
    assert tarjeta["ejecutado_en"] == AHORA.isoformat()
    # Reejecutar la pieza la pone al día otra vez.
    piezas[1]["parametros"]["valor"] = "2026"
    servicio.guardar_banco(proyecto_id, piezas, cables)
    servicio.ejecutar_banco(proyecto_id, hasta_pieza_id="cmp1")
    tarjeta = _tarjeta(servicio, proyecto_id, "cmp1")
    assert tarjeta["estado_datos"]["codigo"] == "actual"
    assert tarjeta["antiguo"] is False
    # Error en la pieza: la tarjeta lo dice y no enseña cifras.
    piezas[2]["parametros"]["campo_medida"] = "canal"
    servicio.guardar_banco(proyecto_id, piezas, cables)
    tarjeta = _tarjeta(servicio, proyecto_id, "a1")
    assert tarjeta["estado_datos"]["codigo"] == "error"
    assert tarjeta["tabla"]["filas"] == []
    assert any("no enseña cifras viejas" in aviso for aviso in tarjeta["avisos"])


def test_tarjeta_comparar_sin_r_y_resto_perfecto(servicio: Servicio) -> None:
    proyecto_id, _piezas, _cables = _banco_ventas(servicio)
    servicio.ejecutar_banco(proyecto_id, hasta_pieza_id="cmp1")
    servicio.enviar_pieza_dashboard(proyecto_id, "cmp1")
    servicio.enviar_pieza_dashboard(proyecto_id, "g1")
    tarjeta = _tarjeta(servicio, proyecto_id, "cmp1")
    assert tarjeta["sin_contraste_r"] is True
    assert tarjeta["cifra"]["diferencia"] == 7
    assert "p_valor" not in tarjeta["cifra"]
    assert any("R no encontrado" in aviso for aviso in tarjeta["avisos"])
    assert tarjeta["supuestos"]
    assert tarjeta["ejecutado_en"] == AHORA.isoformat()
    # Sin R, la tarjeta del gráfico está perfecta.
    grafico = _tarjeta(servicio, proyecto_id, "g1")
    assert grafico["estado_datos"]["codigo"] == "actual"
    assert grafico["grafico_banco"]["puntos"]


def test_quitar_tarjeta_no_borra_pieza_y_borrar_pieza_avisa(
    servicio: Servicio,
) -> None:
    proyecto_id, piezas, cables = _banco_ventas(servicio)
    respuesta = servicio.enviar_pieza_dashboard(proyecto_id, "g1")
    servicio.borrar_informe(proyecto_id, respuesta["informe_id"])
    banco = servicio.obtener_banco(proyecto_id)
    assert any(pieza["id"] == "g1" for pieza in banco["piezas"])
    assert _aptitudes(banco)["g1"]["en_dashboard"] is None
    # Borrar la pieza con tarjeta: aviso y tarjeta marcada sin origen.
    servicio.enviar_pieza_dashboard(proyecto_id, "g1")
    piezas_sin = [pieza for pieza in piezas if pieza["id"] != "g1"]
    cables_sin = [cable for cable in cables if cable["destino_id"] != "g1"]
    banco = servicio.guardar_banco(proyecto_id, piezas_sin, cables_sin)
    assert any("marcada sin origen" in aviso for aviso in banco["avisos"])
    tarjeta = _tarjeta(servicio, proyecto_id, "g1")
    assert tarjeta["estado_datos"]["codigo"] == "sin_origen"
    assert tarjeta["procedencia"]["sin_origen"] is True
    assert tarjeta["tabla"]["filas"] == []
    assert tarjeta["pieza_nombre"] == "Gráfico de barras"


def test_copia_congelada_incluye_tarjeta_con_procedencia(
    servicio: Servicio,
) -> None:
    servicio.motor_r = MotorRSimulado()
    proyecto_id, piezas, cables = _banco_ventas(servicio)
    servicio.ejecutar_banco(proyecto_id)
    grafica = servicio.enviar_pieza_dashboard(proyecto_id, "g1", "Ventas por canal")
    texto = servicio.enviar_pieza_dashboard(proyecto_id, "t1")
    contenido, nombre, _mime = servicio.exportar_copia_informe(
        proyecto_id, grafica["informe_id"], "csv"
    )
    assert nombre.endswith(".csv")
    assert b"Online" in contenido and b"38" in contenido
    tarjeta = _tarjeta(servicio, proyecto_id, "g1")
    assert len(tarjeta["copias"]) == 1
    contenido, _nombre, _mime = servicio.exportar_copia_informe(
        proyecto_id, texto["informe_id"], "pdf"
    )
    assert contenido.startswith(b"%PDF")
    # Desactualizada: solo congelando lo antiguo a sabiendas, con fecha.
    comparar = servicio.enviar_pieza_dashboard(proyecto_id, "cmp1")
    piezas[1]["parametros"]["valor"] = "2025"
    servicio.guardar_banco(proyecto_id, piezas, cables)
    with pytest.raises(ValueError, match="cambios sin ejecutar"):
        servicio.exportar_copia_informe(proyecto_id, comparar["informe_id"], "csv")
    contenido, _nombre, _mime = servicio.exportar_copia_informe(
        proyecto_id, comparar["informe_id"], "csv", confirmar_antiguo=True
    )
    assert b"Tienda" in contenido


def test_exportar_importar_y_duplicar_con_tarjetas(servicio: Servicio) -> None:
    proyecto_id, _piezas, _cables = _banco_ventas(servicio)
    # Sin tarjetas, el formato sigue siendo la versión 3 del banco.
    datos, _nombre, _mime = servicio.exportar_proyecto(proyecto_id, con_datos=True)
    assert json.loads(datos)["version"] == 3
    servicio.enviar_pieza_dashboard(proyecto_id, "g1", "Ventas por canal")
    datos, _nombre, _mime = servicio.exportar_proyecto(proyecto_id, con_datos=True)
    archivo = json.loads(datos)
    assert archivo["version"] == 4
    tarjeta_archivo = next(informe for informe in archivo["informes"] if informe["tipo"] == "pieza")
    assert tarjeta_archivo["pieza_clave"]
    assert "salida_clave" not in tarjeta_archivo
    importado = servicio.importar_proyecto(datos)
    banco = servicio.obtener_banco(importado["id"])
    con_tarjeta = [pieza for pieza in banco["piezas"] if pieza["dashboard"]["en_dashboard"]]
    assert len(con_tarjeta) == 1
    assert con_tarjeta[0]["dashboard"]["en_dashboard"]["nombre"] == "Ventas por canal"
    # Duplicar copia la tarjeta vinculada a la pieza copiada.
    copia = servicio.duplicar_proyecto(proyecto_id)
    banco_copia = servicio.obtener_banco(copia["id"])
    assert any(pieza["dashboard"]["en_dashboard"] for pieza in banco_copia["piezas"])
    # Una tarjeta en un archivo de versión anterior no entra a medias.
    archivo["version"] = 3
    with pytest.raises(ValueError, match="versión anterior"):
        servicio.importar_proyecto(json.dumps(archivo).encode())


def test_exactamente_una_fuente_en_el_dominio() -> None:
    base = {
        "id": "i1",
        "proyecto_id": "p1",
        "nombre": "Tarjeta",
        "agrupar": (),
        "medida": "pieza",
        "campo_medida": None,
        "creado_en": datetime(2026, 12, 13, tzinfo=UTC),
        "tipo": "pieza",
    }
    Informe(salida_id=None, pieza_id="pieza-1", **base)
    with pytest.raises(ValueError, match="exactamente una fuente"):
        Informe(salida_id="s1", pieza_id="pieza-1", **base)
    with pytest.raises(ValueError, match="exactamente una fuente"):
        Informe(salida_id=None, pieza_id=None, **base)


def test_migracion_0012_compatible_e_idempotente(tmp_path: Path) -> None:
    ruta = tmp_path / "migracion.db"
    from alembic import command

    from etlmaster.persistencia import _configuracion_alembic

    motor = create_engine(f"sqlite:///{ruta}")
    configuracion = _configuracion_alembic()
    with motor.begin() as conexion:
        configuracion.attributes["connection"] = conexion
        command.upgrade(configuracion, "0011")
    motor.dispose()
    with sqlite3.connect(ruta) as bd:
        bd.execute(
            "INSERT INTO proyectos (id, nombre, creado_en, descripcion, "
            "archivado, eliminado_en) VALUES ('p1', 'Ventas', "
            "'2026-12-13T10:00:00+00:00', '', 0, NULL)"
        )
        bd.execute(
            "INSERT INTO salidas (id, proyecto_id, nodo_id, nombre, "
            "esquema_json, orden, nombre_propio) VALUES ('s1', 'p1', 'n1', "
            "'Ventas limpias', '[]', 0, 0)"
        )
        bd.execute(
            "INSERT INTO informes (id, proyecto_id, salida_id, nombre, "
            "agrupar_json, medida, campo_medida, creado_en, orden, tipo, "
            "parametros_json) VALUES ('i1', 'p1', 's1', 'Ventas por canal', "
            "'[\"canal\"]', 'sumar', 'importe', '2026-12-13T10:00:00+00:00', "
            "0, 'informe', '{}')"
        )
        bd.execute(
            "INSERT INTO copias_informe (id, informe_id, proyecto_id, "
            "informe_nombre, fecha, destino, formato, datos_json, orden) "
            "VALUES ('copia1', 'i1', 'p1', 'Ventas por canal', "
            "'2026-12-13T10:00:00+00:00', 'archivo CSV', 'csv', '[]', 1)"
        )
        bd.commit()
    repo = crear_repositorio(f"sqlite:///{ruta}")
    # Recrear informes no desvincula las copias congeladas de su informe.
    assert [copia.id for copia in repo.listar_copias("i1")] == ["copia1"]
    informes = repo.listar_informes("p1")
    assert len(informes) == 1
    assert informes[0].salida_id == "s1"
    assert informes[0].pieza_id is None
    # La tarjeta de pieza convive con el informe de siempre.
    repo.guardar_informe(
        Informe(
            id="i2",
            proyecto_id="p1",
            salida_id=None,
            nombre="Tarjeta",
            agrupar=(),
            medida="pieza",
            campo_medida=None,
            creado_en=AHORA,
            tipo="pieza",
            pieza_id="pieza-1",
            parametros={"pieza_nombre": "Gráfico"},
        )
    )
    assert len(repo.listar_informes("p1")) == 2
    repo.cerrar()
    motor = create_engine(f"sqlite:///{ruta}")
    aplicar_migraciones(motor)  # segunda pasada: idempotente
    columnas = {columna["name"] for columna in inspect(motor).get_columns("informes")}
    assert "pieza_id" in columnas
    with motor.connect() as conexion:
        version = conexion.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == "0015"
    motor.dispose()


def test_api_enviar_sin_redireccion_e_interfaz(servicio: Servicio) -> None:
    cliente = TestClient(crear_app(servicio))
    proyecto_id, _piezas, _cables = _banco_ventas(servicio)
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto_id}/banco/piezas/g1/enviar-dashboard",
        json={"nombre": "Ventas por canal"},
    )
    assert respuesta.status_code == 201, respuesta.text
    datos = respuesta.json()
    assert "Enviado al dashboard" in datos["mensaje"]
    assert datos["tarjeta"]["pieza_id"] == "g1"
    # No apta: error en llano, sin crear tarjeta.
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto_id}/banco/piezas/cmp1/enviar-dashboard",
        json={},
    )
    assert respuesta.status_code == 400
    assert "desactualizada" in respuesta.json()["detail"]
    # Interfaz: botón en la pieza y en el panel con motivo, aviso con
    # «Ir a Informes» sin redirigir, y vuelta al banco desde la tarjeta.
    assert "Enviar a dashboard" in INTERFAZ
    assert 'id="banco-enviar-dashboard"' in INTERFAZ
    assert 'id="banco-enviar-motivo"' in INTERFAZ
    assert '"Ir a Dashboard"' in INTERFAZ
    assert "mensajeConAccion" in INTERFAZ
    enviar_js = INTERFAZ.split("async function enviarPiezaBanco")[1].split(
        "async function ejecutarBanco"
    )[0]
    assert 'mostrarEtapa("informes")' in enviar_js  # solo en el botón opcional
    assert enviar_js.count("mostrarEtapa") == 1
    assert "data-ver-pieza-banco" in DASHBOARD_JS
    assert "Ver la pieza en el banco" in DASHBOARD_JS
    assert "bancoPiezaPendiente" in INTERFAZ
    assert "Puedes deshacerlo" in DASHBOARD_JS  # quitar sin confirmación, con deshacer (F2-15)
    assert "En el dashboard" in INTERFAZ
