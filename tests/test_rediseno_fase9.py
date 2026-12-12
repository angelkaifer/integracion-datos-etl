"""Pruebas de la fase 9 del rediseño: Salida e Informes reforzados.

Filas que no han pasado a la salida con descarga aparte y motivo,
tarjeta que aclara que no están en la descarga, decimales con coma (CSV español
e informe en papel), aviso de esquema cambiado, vista previa por
números antes de exportar a base de datos, informe roto con estado
propio y copia congelada en PDF con el origen de las cifras.
"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.bases_datos import escribir_tabla_bd, previsualizar_tabla_bd
from etlmaster.formatos import escribir_csv, escribir_json, escribir_pdf
from etlmaster.persistencia import crear_repositorio
from fabricas import hacer_tabla

# 4 buenas (online 140,75 · tienda 320,50 · total 461,25) y 2 malas:
# importe «NO ES NUMERO» y fecha «31/02/2026», como en la auditoría QA.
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


def _flujo(servicio, proyecto_id, *, con_canal=True):
    """Guarda fuente → quitar filas con errores → salida.

    Args:
        servicio: servicio de la prueba.
        proyecto_id: proyecto ya creado con la fuente subida.
        con_canal: si False, añade un paso que quita la columna canal
            (para el informe roto y el esquema cambiado).
    """
    flujo = servicio.obtener_flujo(proyecto_id)
    nodo_fuente = next(nodo for nodo in flujo["nodos"] if nodo["tipo"] == "fuente")
    nodo_fuente_id = nodo_fuente["id"]
    nodos = [nodo_fuente] + [
        {
            "id": "paso-errores",
            "tipo": "accion",
            "accion": "quitar_filas_con_errores",
            "fuente_id": None,
            "nombre": "Quitar filas con errores",
            "parametros": {},
            "x": 340,
            "y": 40,
        }
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": nodo_fuente_id,
            "destino_id": "paso-errores",
            "salida": "correcta",
            "puerto": 0,
        }
    ]
    anterior = "paso-errores"
    if not con_canal:
        nodos.append(
            {
                "id": "paso-columnas",
                "tipo": "accion",
                "accion": "seleccionar_renombrar",
                "fuente_id": None,
                "nombre": "Seleccionar columnas",
                "parametros": {
                    "columnas": [
                        {"origen": "cliente", "destino": "cliente"},
                        {"origen": "importe", "destino": "importe"},
                        {"origen": "fecha", "destino": "fecha"},
                    ]
                },
                "x": 500,
                "y": 40,
            }
        )
        conexiones.append(
            {
                "id": "c1b",
                "origen_id": anterior,
                "destino_id": "paso-columnas",
                "salida": "correcta",
                "puerto": 0,
            }
        )
        anterior = "paso-columnas"
    nodos.append(
        {
            "id": "salida-ventas",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Ventas limpias",
            "parametros": {},
            "x": 700,
            "y": 40,
        }
    )
    conexiones.append(
        {
            "id": "c2",
            "origen_id": anterior,
            "destino_id": "salida-ventas",
            "salida": "correcta",
            "puerto": 0,
        }
    )
    servicio.guardar_flujo(proyecto_id, nodos, conexiones)


def _proyecto_ejecutado(servicio):
    """Proyecto con ventas ejecutado e informe por canal.

    Args:
        servicio: servicio de la prueba.

    Returns:
        Par (id de proyecto, salida listada).
    """
    proyecto = servicio.crear_proyecto("Ventas del mes", "")
    servicio.subir_fuente(proyecto["id"], "ventas.csv", VENTAS)
    _flujo(servicio, proyecto["id"])
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    servicio.crear_informe(
        proyecto["id"], "Ventas por canal", salida["id"], ["canal"], "sumar", "importe"
    )
    return proyecto["id"], salida


def test_tarjeta_aclara_apartadas_y_descarga_aparte_con_motivo(servicio, cliente):
    """4 buenas, 2 que no han pasado fuera de la descarga y bajables con motivo."""
    proyecto_id, salida = _proyecto_ejecutado(servicio)

    assert salida["num_filas"] == 4
    assert salida["filas_apartadas"] == 2
    assert salida["filas_apartadas_descargables"] == 2
    assert salida["esquema_cambiado"] is False

    datos, nombre, mime = servicio.descargar_salida(proyecto_id, salida["id"], "csv")
    texto = datos.decode("utf-8-sig")
    assert "NO ES NUMERO" not in texto
    assert "100,25" in texto  # CSV español: coma decimal
    assert texto.splitlines()[0] == "cliente;canal;importe;fecha"

    datos, nombre, mime = servicio.descargar_apartadas_salida(proyecto_id, salida["id"], "csv")
    texto = datos.decode("utf-8-sig")
    assert "filas que no han pasado a la salida" in nombre
    assert "NO ES NUMERO" in texto
    assert "31/02/2026" in texto
    assert "motivo" in texto.splitlines()[0]
    assert "no_paso_en" in texto.splitlines()[0]
    assert "ventas.csv" in texto  # en la fuente no pasaron las que no encajan

    respuesta = cliente.get(
        f"/api/proyectos/{proyecto_id}/salidas/{salida['id']}/descargar-apartadas",
        params={"formato": "csv"},
    )
    assert respuesta.status_code == 200, respuesta.text
    assert "NO ES NUMERO" in respuesta.text


def test_csv_espanol_y_json_numerico():
    """CSV con ; y coma decimal; el texto «20.00» y JSON no cambian."""
    tabla = hacer_tabla(
        [("cliente", "texto"), ("importe texto", "numero"), ("importe", "numero")],
        [{"cliente": "Ana", "importe texto": "20.00", "importe": 140.75}],
    )
    texto = escribir_csv(tabla).decode("utf-8-sig")
    assert texto.splitlines()[0] == "cliente;importe texto;importe"
    assert "Ana;20,00;140,75" in texto
    assert b"140.75" in escribir_json(tabla)


def test_esquema_cambiado_avisa_sin_ejecutar(servicio):
    """Editar el flujo sin ejecutar: la tarjeta dice el esquema nuevo."""
    proyecto_id, salida = _proyecto_ejecutado(servicio)

    _flujo(servicio, proyecto_id, con_canal=False)

    salida = servicio.listar_salidas(proyecto_id)[0]
    assert salida["esquema_cambiado"] is True
    assert "canal" in salida["aviso_esquema"]
    assert any("esquema ha cambiado" in aviso for aviso in salida["avisos"])
    # Descargar lo anterior sin confirmar lo dice en el error.
    with pytest.raises(ValueError, match="esquema ha cambiado"):
        servicio.descargar_salida(proyecto_id, salida["id"], "csv")
    # Confirmado, baja el resultado guardado con su esquema de entonces.
    datos, _nombre, _mime = servicio.descargar_salida(
        proyecto_id, salida["id"], "csv", confirmar_antiguo=True
    )
    assert "canal" in datos.decode("utf-8-sig").splitlines()[0]


def test_informe_roto_estado_propio_y_dashboard_sigue(servicio):
    """Quitar canal y re-ejecutar: informe roto, no ámbar ni genérico."""
    proyecto_id, salida = _proyecto_ejecutado(servicio)
    servicio.crear_informe(
        proyecto_id, "Ventas por cliente", salida["id"], ["cliente"], "sumar", "importe"
    )

    _flujo(servicio, proyecto_id, con_canal=False)
    servicio.ejecutar_transformacion(proyecto_id)

    dashboard = servicio.dashboard(proyecto_id)
    por_nombre = {informe["nombre"]: informe for informe in dashboard["informes"]}
    roto = por_nombre["Ventas por canal"]
    assert roto["roto"] is True
    assert roto["estado_datos"]["codigo"] == "informe_roto"
    assert "canal" in roto["avisos"][0]
    assert "Editar" in roto["avisos"][0] or "edita" in roto["avisos"][0].lower()
    sano = por_nombre["Ventas por cliente"]
    assert sano["roto"] is False
    assert sano["ejecutado_en"]
    assert sano["salida_nombre"] == "Ventas limpias"


def test_previa_bd_por_numeros_sin_escribir(servicio, tmp_path):
    """Previa: insertarían/actualizarían/rechazadas, y no escribe nada."""
    proyecto_id, salida = _proyecto_ejecutado(servicio)
    destino = tmp_path / "destino.db"
    conexion = {
        "tipo": "sqlite",
        "servidor": "",
        "puerto": None,
        "base_datos": str(destino),
        "usuario": "",
        "contrasena": "",
    }
    datos = {**conexion, "tabla_destino": "ventas", "modo": "insertar", "clave": []}
    previa = servicio.previsualizar_exportacion_bd(proyecto_id, salida["id"], datos)
    assert previa["insertarian"] == 4
    assert previa["actualizarian"] == 0
    assert previa["rechazadas"] == 0
    assert previa["tabla_existe"] is False
    assert previa["filas_apartadas"] == 2
    assert "No se borra" in previa["mensaje"]
    assert "todo-o-nada" in previa["mensaje"]
    # La previa no ha creado la tabla.
    with sqlite3.connect(destino) as bd:
        tablas = bd.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    assert tablas == []

    resultado = servicio.exportar_salida_bd(proyecto_id, salida["id"], datos)
    assert resultado["insertadas"] == 4
    assert resultado["filas_apartadas"] == 2

    # Actualizar por cliente: las 4 ya están, ninguna se duplica.
    datos_actualizar = {**datos, "modo": "actualizar", "clave": ["cliente"]}
    previa = servicio.previsualizar_exportacion_bd(proyecto_id, salida["id"], datos_actualizar)
    assert previa["insertarian"] == 0
    assert previa["actualizarian"] == 4
    resultado = servicio.exportar_salida_bd(proyecto_id, salida["id"], datos_actualizar)
    assert resultado["actualizadas"] == 4
    with sqlite3.connect(destino) as bd:
        assert bd.execute("SELECT COUNT(*) FROM ventas").fetchone()[0] == 4


def test_previa_bd_rechazadas_clave_vacia_y_repetida(tmp_path):
    """Clave vacía y repetida cuentan como rechazadas con motivo."""
    destino = tmp_path / "destino.db"
    conexion = {
        "tipo": "sqlite",
        "servidor": "",
        "puerto": None,
        "base_datos": str(destino),
        "usuario": "",
        "contrasena": "",
    }
    columnas = [{"nombre": "email", "tipo": "texto"}, {"nombre": "importe", "tipo": "numero"}]
    filas = [
        {"email": "ana@example.com", "importe": 10},
        {"email": "", "importe": 20},
        {"email": "ana@example.com", "importe": 30},
        {"email": "luis@example.com", "importe": 40},
    ]
    previa = previsualizar_tabla_bd(conexion, "clientes", columnas, filas, "actualizar", ["email"])
    assert previa["insertarian"] == 2
    assert previa["actualizarian"] == 0
    assert previa["rechazadas"] == 2
    assert "clave vacía" in previa["motivo_rechazo"]
    assert "clave repetida" in previa["motivo_rechazo"]
    # Y exportar sigue sin escribir nada hasta corregirlas.
    with pytest.raises(ValueError, match="clave"):
        escribir_tabla_bd(conexion, "clientes", columnas, filas, "actualizar", ["email"])


def test_copia_pdf_con_origen_y_coma_decimal(servicio):
    """PDF %PDF, texto extraíble con origen, total y coma decimal."""
    proyecto_id, _salida = _proyecto_ejecutado(servicio)
    informe = servicio.dashboard(proyecto_id)["informes"][0]

    datos, nombre, mime = servicio.exportar_copia_informe(proyecto_id, informe["id"], "pdf")

    assert datos.startswith(b"%PDF-")
    assert nombre.endswith(".pdf")
    assert mime == "application/pdf"
    texto = datos.decode("cp1252", errors="ignore")
    assert "Ventas por canal" in texto
    assert "Origen de estas cifras" in texto
    assert "Ventas limpias" in texto
    assert "140,75" in texto
    assert "320,50" in texto
    assert "461,25" in texto
    assert "Página 1 de 1" in texto
    # La copia queda registrada como las demás.
    informe = servicio.dashboard(proyecto_id)["informes"][0]
    assert informe["copias"][-1]["formato"] == "pdf"


def test_pdf_pagina_y_cabecera_repetida():
    """Muchas filas: varias páginas y cabecera en cada una."""
    tabla = hacer_tabla(
        [("cliente", "texto"), ("importe", "numero")],
        [{"cliente": f"Cliente {indice}", "importe": indice + 0.5} for indice in range(120)],
    )
    datos = escribir_pdf(tabla, titulo="Listado", origen=("Origen de prueba.",), total=7260)
    texto = datos.decode("cp1252", errors="ignore")
    assert datos.startswith(b"%PDF-")
    assert texto.count("(cliente)") >= 2
    assert "Página 2 de" in texto
    assert "7.260,00" in texto


def test_interfaz_fase9_textos(servicio, cliente):
    """La interfaz trae tarjeta aclarada, apartadas, previa y PDF."""
    html = cliente.get("/").text
    assert "filas buenas" in html
    assert "no han pasado por valores que no encajan" in html
    assert "descargar-apartadas" in html
    assert "Ver qué pasaría antes de escribir" in html
    assert "exportar-bd/previa" not in html  # va por rutaExportarBd() + "/previa"
    assert '"/previa"' in html
    assert "FORMATO_PDF" in html and "FORMATOS_DESCARGA" in html
    assert "Corregir en Trabajo" in html
    assert "cifras de la ejecución del" in html


def test_volver_a_flujo_ya_ejecutado_recupera_su_resultado(servicio):
    """Quitar canal, ejecutar, volver a ponerlo y ejecutar: manda lo nuevo.

    Regresión vista en destino real: la ejecución reutilizaba el
    resultado guardado de la huella original sin recalcular, pero la
    salida y el informe seguían enseñando el resultado intermedio
    (sin canal, informe roto) como si ejecutar no hubiera hecho nada.
    """
    proyecto_id, salida = _proyecto_ejecutado(servicio)

    _flujo(servicio, proyecto_id, con_canal=False)
    servicio.ejecutar_transformacion(proyecto_id)
    assert servicio.dashboard(proyecto_id)["informes"][0]["roto"] is True

    _flujo(servicio, proyecto_id, con_canal=True)
    servicio.ejecutar_transformacion(proyecto_id)

    salida = servicio.listar_salidas(proyecto_id)[0]
    assert [columna["nombre"] for columna in salida["esquema"]] == [
        "cliente",
        "canal",
        "importe",
        "fecha",
    ]
    assert salida["esquema_cambiado"] is False
    assert salida["estado_datos"]["codigo"] == "actual"
    informe = servicio.dashboard(proyecto_id)["informes"][0]
    assert informe["roto"] is False
    assert informe["total"] == 461.25
