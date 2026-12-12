"""Pruebas de la corrección 0.9.1: aviso e incluir tal cual.

Al conectar a Salida y al ejecutar se enseña un informe de los valores
que no encajan en el tipo de su columna, con «Omitir esas filas» e
«Incluirlas tal cual en la salida». La opción por salida «Incluir las
filas apartadas tal cual» guarda/descarga esas filas con sus valores
originales; informes, totales y copia declaran sobre qué filas
calculan; en base de datos una columna con tipo no puede guardar un
valor de otro tipo y la previa lo cuenta como rechazada.
"""

import json
import sqlite3
import zipfile
from io import BytesIO

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

# 4 buenas (online 140,75 · tienda 320,50 · total 461,25) y 2 malas.
VENTAS = (
    b"cliente,canal,importe,fecha\n"
    b"Ana,online,100.25,2026-01-05\n"
    b"Luis,tienda,200.50,2026-01-06\n"
    b"Marta,online,40.50,2026-01-07\n"
    b"Pedro,tienda,120,2026-01-08\n"
    b"Roto,online,NO ES NUMERO,2026-01-09\n"
    b"Fecha,tienda,10,31/02/2026\n"
)


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        Servicio listo para usar.
    """
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


@pytest.fixture()
def cliente(servicio):
    """Cliente HTTP sobre el servicio de la prueba.

    Args:
        servicio: servicio con SQLite temporal.

    Returns:
        TestClient de la aplicación.
    """
    return TestClient(crear_app(servicio))


def _flujo(servicio, proyecto_id):
    """Guarda fuente → quitar filas con errores → salida.

    Args:
        servicio: servicio de la prueba.
        proyecto_id: proyecto ya creado con la fuente subida.
    """
    flujo = servicio.obtener_flujo(proyecto_id)
    nodo_fuente = next(nodo for nodo in flujo["nodos"] if nodo["tipo"] == "fuente")
    nodos = [
        nodo_fuente,
        {
            "id": "paso-errores",
            "tipo": "accion",
            "accion": "quitar_filas_con_errores",
            "fuente_id": None,
            "nombre": "Quitar filas con errores",
            "parametros": {},
            "x": 340,
            "y": 40,
        },
        {
            "id": "salida-ventas",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Ventas limpias",
            "parametros": {},
            "x": 700,
            "y": 40,
        },
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": nodo_fuente["id"],
            "destino_id": "paso-errores",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": "paso-errores",
            "destino_id": "salida-ventas",
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    servicio.guardar_flujo(proyecto_id, nodos, conexiones)


def _proyecto(servicio, *, ejecutar=True):
    """Proyecto con ventas conectado y, si se pide, ejecutado.

    Args:
        servicio: servicio de la prueba.
        ejecutar: ejecutar la transformación o dejarla sin ejecutar.

    Returns:
        Par (id de proyecto, salida listada).
    """
    proyecto = servicio.crear_proyecto("Ventas del mes", "")
    servicio.subir_fuente(proyecto["id"], "ventas.csv", VENTAS)
    _flujo(servicio, proyecto["id"])
    if ejecutar:
        servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    return proyecto["id"], salida


def test_defecto_sin_decidir_como_siempre(servicio):
    """Sin decidir: se omite, como hasta ahora, y se avisa."""
    proyecto_id, salida = _proyecto(servicio)

    assert salida["decision_apartadas"] == "sin_decidir"
    assert salida["incluir_apartadas"] is False
    assert salida["num_filas"] == 4
    assert salida["filas_buenas"] == 4
    assert salida["filas_apartadas"] == 2
    datos, _nombre, _mime = servicio.descargar_salida(proyecto_id, salida["id"], "csv")
    texto = datos.decode("utf-8-sig")
    assert "NO ES NUMERO" not in texto
    assert "31/02/2026" not in texto


def test_informe_al_conectar_es_muestra_y_al_ejecutar_real(servicio, cliente):
    """Al conectar, muestra etiquetada; ejecutado, números reales."""
    proyecto_id, salida = _proyecto(servicio, ejecutar=False)

    respuesta = cliente.get(
        f"/api/proyectos/{proyecto_id}/salidas/{salida['id']}/informe-no-encajan"
    )
    assert respuesta.status_code == 200, respuesta.text
    informe = respuesta.json()["informe"]
    assert informe["origen"] == "muestra"
    assert informe["filas"] == 2
    por_columna = {columna["columna"]: columna for columna in informe["columnas"]}
    assert por_columna["importe"]["tipo"] == "numero"
    assert por_columna["importe"]["filas"] == 1
    assert por_columna["importe"]["ejemplos"] == ["NO ES NUMERO"]
    assert por_columna["fecha"]["ejemplos"] == ["31/02/2026"]

    servicio.ejecutar_transformacion(proyecto_id)
    salida = servicio.listar_salidas(proyecto_id)[0]
    informe = salida["informe_no_encajan"]
    assert informe["origen"] == "ejecucion"
    assert informe["filas"] == 2
    assert informe["filas_guardadas"] == 2


def test_incluir_tal_cual_descarga_los_seis_formatos(servicio):
    """Incluyendo: las filas van tal cual en los 6 formatos."""
    proyecto_id, salida = _proyecto(servicio)
    actualizada = servicio.decidir_apartadas_salida(proyecto_id, salida["id"], "incluir")

    assert actualizada["decision_apartadas"] == "incluir"
    assert actualizada["num_filas"] == 6
    assert actualizada["filas_buenas"] == 4
    assert actualizada["filas_incluidas_tal_cual"] == 2
    assert any("incluye tal cual 2 filas" in aviso for aviso in actualizada["avisos"])

    datos, _n, _m = servicio.descargar_salida(proyecto_id, salida["id"], "csv")
    texto = datos.decode("utf-8-sig")
    assert "Roto;online;NO ES NUMERO;2026-01-09" in texto
    assert "Fecha;tienda;10;31/02/2026" in texto
    assert "Ana;online;100,25;2026-01-05" in texto

    datos, _n, _m = servicio.descargar_salida(proyecto_id, salida["id"], "tsv")
    assert "NO ES NUMERO" in datos.decode("utf-8-sig")

    datos, _n, _m = servicio.descargar_salida(proyecto_id, salida["id"], "json")
    filas = json.loads(datos)
    roto = next(fila for fila in filas if fila["cliente"] == "Roto")
    assert roto["importe"] == "NO ES NUMERO"
    ana = next(fila for fila in filas if fila["cliente"] == "Ana")
    assert ana["importe"] in (100.25, "100.25")  # valor guardado, con punto
    fecha = next(fila for fila in filas if fila["cliente"] == "Fecha")
    assert fecha["fecha"] == "31/02/2026"

    datos, _n, _m = servicio.descargar_salida(proyecto_id, salida["id"], "xml")
    assert "NO ES NUMERO" in datos.decode("utf-8")
    assert "31/02/2026" in datos.decode("utf-8")

    for formato in ("xlsx", "ods"):
        datos, _n, _m = servicio.descargar_salida(proyecto_id, salida["id"], formato)
        with zipfile.ZipFile(BytesIO(datos)) as paquete:
            contenido = b"".join(paquete.read(nombre) for nombre in paquete.namelist())
        assert b"NO ES NUMERO" in contenido, formato
        assert b"31/02/2026" in contenido, formato

    # La descarga aparte con motivo sigue existiendo en modo incluir.
    datos, _n, _m = servicio.descargar_apartadas_salida(proyecto_id, salida["id"], "csv")
    texto = datos.decode("utf-8-sig")
    assert "motivo" in texto.splitlines()[0]
    assert "NO ES NUMERO" in texto


def test_omitir_registrado_no_repite_y_vuelve_a_omitir(servicio):
    """Omitir elegido: queda registrado y la descarga no las lleva."""
    proyecto_id, salida = _proyecto(servicio)
    servicio.decidir_apartadas_salida(proyecto_id, salida["id"], "incluir")
    actualizada = servicio.decidir_apartadas_salida(proyecto_id, salida["id"], "omitir")

    assert actualizada["decision_apartadas"] == "omitir"
    assert actualizada["num_filas"] == 4
    datos, _n, _m = servicio.descargar_salida(proyecto_id, salida["id"], "csv")
    assert "NO ES NUMERO" not in datos.decode("utf-8-sig")

    with pytest.raises(ValueError, match="Omitir esas filas"):
        servicio.decidir_apartadas_salida(proyecto_id, salida["id"], "quiza")


def test_decision_persistente_duplicar_exportar_importar(servicio, tmp_path):
    """La elección sobrevive a recargar, duplicar y exportar/importar."""
    proyecto_id, salida = _proyecto(servicio)
    servicio.decidir_apartadas_salida(proyecto_id, salida["id"], "incluir")

    # Recargar la app: servicio nuevo sobre la misma base.
    otro = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    assert otro.listar_salidas(proyecto_id)[0]["decision_apartadas"] == "incluir"

    copia = servicio.duplicar_proyecto(proyecto_id)
    assert servicio.listar_salidas(copia["id"])[0]["decision_apartadas"] == "incluir"

    datos, _nombre, _mime = servicio.exportar_proyecto(proyecto_id)
    importado = servicio.importar_proyecto(datos)
    assert servicio.listar_salidas(importado["id"])[0]["decision_apartadas"] == "incluir"

    # Archivo de una versión anterior, sin la decisión: sin decidir.
    archivo = json.loads(datos)
    for salida_archivo in archivo["salidas"]:
        salida_archivo.pop("decision_apartadas", None)
    antiguo = servicio.importar_proyecto(json.dumps(archivo).encode("utf-8"))
    assert servicio.listar_salidas(antiguo["id"])[0]["decision_apartadas"] == "sin_decidir"


def test_exportar_bd_ambos_modos_sqlite_real(servicio, tmp_path):
    """Omitir exporta las buenas; incluir, previa con rechazadas claras."""
    proyecto_id, salida = _proyecto(servicio)
    destino = tmp_path / "destino.db"
    conexion = {
        "tipo": "sqlite",
        "servidor": "",
        "puerto": None,
        "base_datos": str(destino),
        "usuario": "",
        "contrasena": "",
        "tabla_destino": "ventas",
        "modo": "insertar",
        "clave": [],
    }

    previa = servicio.previsualizar_exportacion_bd(proyecto_id, salida["id"], conexion)
    assert previa["insertarian"] == 4
    assert previa["rechazadas"] == 0
    assert "no entran en la base de datos" in previa["mensaje"]
    resultado = servicio.exportar_salida_bd(proyecto_id, salida["id"], conexion)
    assert resultado["insertadas"] == 4
    with sqlite3.connect(destino) as bd:
        assert bd.execute("SELECT COUNT(*) FROM ventas").fetchone()[0] == 4
        assert bd.execute("SELECT SUM(importe) FROM ventas").fetchone()[0] == pytest.approx(461.25)

    servicio.decidir_apartadas_salida(proyecto_id, salida["id"], "incluir")
    previa = servicio.previsualizar_exportacion_bd(proyecto_id, salida["id"], conexion)
    assert previa["insertarian"] == 4
    assert previa["rechazadas"] == 2
    assert "no encajan en el tipo de su columna" in previa["mensaje"]
    assert "no puede guardar un valor de otro tipo" in previa["mensaje"]

    # Forzar la exportación no escribe nada ni convierte en silencio.
    with pytest.raises(ValueError):
        servicio.exportar_salida_bd(proyecto_id, salida["id"], conexion)
    with sqlite3.connect(destino) as bd:
        assert bd.execute("SELECT COUNT(*) FROM ventas").fetchone()[0] == 4


def test_informe_y_totales_ambos_modos(servicio):
    """El informe declara sus filas; sumar no inventa con el texto."""
    proyecto_id, salida = _proyecto(servicio)
    servicio.crear_informe(
        proyecto_id, "Ventas por canal", salida["id"], ["canal"], "sumar", "importe"
    )

    informe = servicio.dashboard(proyecto_id)["informes"][0]
    assert informe["filas_entrada"] == 4
    assert informe["filas_error"] == 2
    assert any("resume solo las 4 filas buenas" in aviso for aviso in informe["avisos"])
    assert informe["total"] == pytest.approx(461.25)

    servicio.decidir_apartadas_salida(proyecto_id, salida["id"], "incluir")
    informe = servicio.dashboard(proyecto_id)["informes"][0]
    assert informe["filas_entrada"] == 6
    assert informe["filas_incluidas_tal_cual"] == 2
    assert informe["filas_error"] == 0
    # 461,25 de las buenas + 10 de la fila de la fecha imposible, cuyo
    # importe sí es número; «NO ES NUMERO» no suma.
    assert informe["total"] == pytest.approx(471.25)
    assert any("incluidas tal cual 2 filas" in aviso for aviso in informe["avisos"])
    assert any("no ha entrado" in aviso and "importe" in aviso for aviso in informe["avisos"])
    por_canal = {fila["canal"]: fila for fila in informe["tabla"]["filas"]}
    # Online: 100,25 + 40,50; «NO ES NUMERO» no suma. Tienda suma el 10
    # de la fila de la fecha imposible, porque su importe sí es número.
    assert list(por_canal["online"].values())[1] == pytest.approx(140.75)
    assert list(por_canal["tienda"].values())[1] == pytest.approx(330.50)

    # Totales del panel de la salida en modo incluir.
    datos = servicio.resultado_salida(
        proyecto_id, salida["id"], 100, 0, "", False, "", "asc", "importe"
    )
    assert datos["total_general"] == 6
    assert datos["totales"]["cuenta"] == 6
    assert datos["totales"]["suma"] == pytest.approx(471.25)
    assert any("no suma" in aviso for aviso in datos["avisos_totales"])
    assert any("incluidas tal cual" in aviso for aviso in datos["avisos"])


def test_copia_pdf_declara_el_modo(servicio):
    """La copia congelada dice si incluye tal cual o deja fuera."""
    proyecto_id, salida = _proyecto(servicio)
    informe = servicio.crear_informe(
        proyecto_id, "Ventas por canal", salida["id"], ["canal"], "sumar", "importe"
    )
    servicio.decidir_apartadas_salida(proyecto_id, salida["id"], "incluir")
    datos, _nombre, _mime = servicio.exportar_copia_informe(proyecto_id, informe["id"], "pdf")
    assert b"incluidas tal cual 2" in datos
    assert b"no suman" in datos

    servicio.decidir_apartadas_salida(proyecto_id, salida["id"], "omitir")
    datos, _nombre, _mime = servicio.exportar_copia_informe(proyecto_id, informe["id"], "pdf")
    assert b"no est" in datos  # «no están en estas cifras», con acento


def test_interfaz_aviso_opcion_y_textos():
    """El aviso, sus acciones y la opción están en la interfaz."""
    from pathlib import Path

    html = (
        Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html"
    ).read_text(encoding="utf-8")
    assert "Hay valores que no encajan en su columna" in html
    assert "Omitir esas filas" in html
    assert "Incluirlas tal cual en la salida" in html
    assert "Incluir las filas apartadas tal cual" in html
    assert "informe-no-encajan" in html
    assert "decision-apartadas" in html
    assert "revisarNoEncajanAlConectar" in html
    assert "revisarNoEncajanTrasEjecutar" in html
