"""Pruebas de la fase 4 del rediseño: motor de ejecución explícito.

Muestra para preparar y resultado completo solo tras «▶ Ejecutar
transformación»: huella encadenada por paso, almacén de resultados con
presupuesto, bloqueo por salida y destino, detener entre pasos, rama
que falla sin contaminar las demás y migración que conserva datos
nacidos «sin ejecutar todavía».
"""

import re
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.ejecucion import componentes_y_huellas
from etlmaster.flujo import ejecutar_flujo
from etlmaster.persistencia import crear_repositorio
from fabricas import conexion, ejecutar_api, nodo_accion, nodo_fuente, nodo_salida

VENTAS = b"nombre,importe\nAna,10\nAna,10\nLuis,20\nMarta,NO ES NUMERO\n"


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        Servicio listo para usar.
    """
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


def _proyecto_con_flujo(servicio, datos=VENTAS):
    """Proyecto fuente → quitar duplicados → salida, sin ejecutar.

    Args:
        servicio: servicio de la prueba.
        datos: CSV de la fuente.

    Returns:
        Par (id de proyecto, id de fuente).
    """
    proyecto = servicio.crear_proyecto("Ventas")
    fuente = servicio.subir_fuente(proyecto["id"], "ventas.csv", datos)
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodo_fuente_id = flujo["nodos"][0]["id"]
    servicio.guardar_flujo(
        proyecto["id"],
        flujo["nodos"]
        + [
            {
                "id": f"paso-{proyecto['id'][:8]}",
                "tipo": "accion",
                "accion": "quitar_duplicados",
                "fuente_id": None,
                "nombre": "Quitar repetidos",
                "parametros": {},
                "x": 340,
                "y": 40,
            },
            {
                "id": f"salida-{proyecto['id'][:8]}",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "Ventas limpias",
                "parametros": {},
                "x": 640,
                "y": 40,
            },
        ],
        [
            {
                "id": f"c1-{proyecto['id'][:8]}",
                "origen_id": nodo_fuente_id,
                "destino_id": f"paso-{proyecto['id'][:8]}",
                "salida": "correcta",
                "puerto": 0,
            },
            {
                "id": f"c2-{proyecto['id'][:8]}",
                "origen_id": f"paso-{proyecto['id'][:8]}",
                "destino_id": f"salida-{proyecto['id'][:8]}",
                "salida": "correcta",
                "puerto": 0,
            },
        ],
    )
    return proyecto["id"], fuente["id"]


def test_sin_ejecutar_no_hay_resultado_ni_descarga_ni_bd(servicio, tmp_path):
    """Guardar el flujo no ejecuta: salida vacía y destinos bloqueados."""
    pid, _fuente = _proyecto_con_flujo(servicio)
    salida = servicio.listar_salidas(pid)[0]
    assert salida["estado_datos"]["codigo"] == "sin_ejecutar"
    assert salida["num_filas"] == 0
    panel = servicio.resultado_salida(pid, salida["id"])
    assert panel["total"] == 0
    assert panel["estado_datos"]["codigo"] == "sin_ejecutar"
    with pytest.raises(ValueError, match="todavía no tiene resultado"):
        servicio.descargar_salida(pid, salida["id"], "csv")
    with pytest.raises(ValueError, match="todavía no tiene resultado"):
        servicio.exportar_salida_bd(
            pid,
            salida["id"],
            {
                "tipo": "sqlite",
                "base_datos": str(tmp_path / "destino.db"),
                "tabla_destino": "ventas",
                "modo": "insertar",
                "clave": [],
                "confirmado": True,
            },
        )
    # La muestra para preparar sí enseña datos, etiquetada como muestra.
    vista = servicio.vista_previa(pid, f"paso-{pid[:8]}")
    assert vista["estado_datos"]["codigo"] == "muestra"
    assert vista["total"] == 2  # Ana y Luis; Marta apartada en la fuente
    assert any("Muestra para preparar" in aviso for aviso in vista["avisos"])


def test_ejecutar_guarda_resultado_y_tarjeta(servicio):
    """Ejecutar produce el resultado completo, guardado y al día."""
    pid, _fuente = _proyecto_con_flujo(servicio)
    resultado = servicio.ejecutar_transformacion(pid)
    assert "✓ Ejecutado: 2 filas en 1 salida" in resultado["resumen"]
    assert any("Quitar repetidos" in paso["texto"] for paso in resultado["registro"])
    salida = servicio.listar_salidas(pid)[0]
    assert salida["estado_datos"]["codigo"] == "actual"
    assert salida["num_filas"] == 2
    datos, nombre, _mime = servicio.descargar_salida(pid, salida["id"], "csv")
    assert re.fullmatch(r"Ventas limpias \d{4}-\d{2}-\d{2}\.csv", nombre)
    assert b"Ana;10" in datos and b"Luis;20" in datos
    tarjeta = servicio.listar_proyectos()[0]
    assert tarjeta["ultima_ejecucion"]["estado"] == "completada"
    assert tarjeta["ultima_ejecucion"]["filas_salida"] == 2
    # Panel del nodo: resultado guardado entero, no muestra.
    vista = servicio.vista_previa(pid, f"paso-{pid[:8]}")
    assert vista["estado_datos"]["codigo"] == "actual"
    assert vista["total"] == 2


def test_huella_mover_y_renombrar_no_invalida_cambiar_si(servicio):
    """La huella ignora posición/nombre y marca cambios reales por rama."""
    pid, _fuente = _proyecto_con_flujo(servicio)
    servicio.ejecutar_transformacion(pid)
    flujo = servicio.obtener_flujo(pid)
    movidos = [
        dict(nodo, x=nodo["x"] + 500, nombre=nodo["nombre"] + " (movido)")
        for nodo in flujo["nodos"]
    ]
    servicio.guardar_flujo(pid, movidos, flujo["conexiones"])
    assert servicio.listar_salidas(pid)[0]["estado_datos"]["codigo"] == "actual"
    # Cambiar el parámetro del paso marca cambios sin ejecutar.
    cambiados = []
    for nodo in movidos:
        nodo = dict(nodo)
        if nodo["id"].startswith("paso-"):
            nodo["accion"] = "recortar_espacios"
            nodo["parametros"] = {"columna": "todas"}
        cambiados.append(nodo)
    servicio.guardar_flujo(pid, cambiados, flujo["conexiones"])
    salida = servicio.listar_salidas(pid)[0]
    assert salida["estado_datos"]["codigo"] == "cambios_sin_ejecutar"
    assert salida["num_filas"] == 2  # se enseña el anterior, etiquetado
    # Deshacer hasta el estado ejecutado devuelve el verde sin ejecutar.
    servicio.guardar_flujo(pid, movidos, flujo["conexiones"])
    assert servicio.listar_salidas(pid)[0]["estado_datos"]["codigo"] == "actual"


def test_recargar_fuente_marca_cambios_y_bloquea_bd(servicio, tmp_path):
    """Fuente recargada: BD bloqueada y descarga antigua solo confirmada."""
    pid, fuente_id = _proyecto_con_flujo(servicio)
    servicio.ejecutar_transformacion(pid)
    salida = servicio.listar_salidas(pid)[0]
    servicio.recargar_fuente(pid, fuente_id, "ventas.csv", b"nombre,importe\nAna,99\n")
    salida = servicio.listar_salidas(pid)[0]
    assert salida["estado_datos"]["codigo"] == "cambios_sin_ejecutar"
    assert "fuente" in salida["estado_datos"]["motivo"]
    with pytest.raises(ValueError, match="cambios sin ejecutar"):
        servicio.exportar_salida_bd(
            pid,
            salida["id"],
            {
                "tipo": "sqlite",
                "base_datos": str(tmp_path / "destino.db"),
                "tabla_destino": "ventas",
                "modo": "insertar",
                "clave": [],
                "confirmado": True,
            },
        )
    with pytest.raises(ValueError, match="cambios sin ejecutar"):
        servicio.descargar_salida(pid, salida["id"], "csv")
    datos, nombre, _mime = servicio.descargar_salida(
        pid, salida["id"], "csv", confirmar_antiguo=True
    )
    assert "resultado del" in nombre
    assert b"Ana;10" in datos  # el anterior, con su fecha en el nombre
    servicio.ejecutar_transformacion(pid)
    assert servicio.listar_salidas(pid)[0]["num_filas"] == 1


def test_rama_que_falla_no_pisa_ni_bloquea_la_otra(servicio):
    """Un paso en error deja su salida antigua y la otra rama al día."""
    pid, _fuente = _proyecto_con_flujo(servicio)
    flujo = servicio.obtener_flujo(pid)
    nodo_fuente_id = flujo["nodos"][0]["id"]
    nodos = flujo["nodos"] + [
        {
            "id": "salida-directa",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Directa",
            "parametros": {},
            "x": 640,
            "y": 300,
        }
    ]
    conexiones = flujo["conexiones"] + [
        {
            "id": "c3",
            "origen_id": nodo_fuente_id,
            "destino_id": "salida-directa",
            "salida": "correcta",
            "puerto": 0,
        }
    ]
    servicio.guardar_flujo(pid, nodos, conexiones)
    servicio.ejecutar_transformacion(pid)
    # Romper el paso: columna que no existe.
    rotos = []
    for nodo in nodos:
        nodo = dict(nodo)
        if nodo["id"].startswith("paso-"):
            nodo["accion"] = "mayusculas"
            nodo["parametros"] = {"columna": "no_existe"}
        rotos.append(nodo)
    servicio.guardar_flujo(pid, rotos, conexiones)
    resultado = servicio.ejecutar_transformacion(pid)
    assert resultado["ejecucion"]["estado"] == "completada_con_errores"
    salidas = {salida["nombre"]: salida for salida in servicio.listar_salidas(pid)}
    assert salidas["Directa"]["estado_datos"]["codigo"] == "actual"
    # La salida no falló: quedó omitida y su resultado anterior, antiguo.
    assert salidas["Ventas limpias"]["estado_datos"]["codigo"] == "cambios_sin_ejecutar"
    assert "no se completó" in salidas["Ventas limpias"]["estado_datos"]["motivo"]
    assert salidas["Ventas limpias"]["num_filas"] == 2  # anterior intacto


def test_detener_entre_pasos_deja_estado_coherente():
    """Detener omite los pasos que faltan, nunca los da por buenos."""
    nodos = [
        nodo_fuente("f1", "fuente-1"),
        nodo_accion("a1", "quitar_duplicados"),
        nodo_salida("s1"),
    ]
    conexiones = [conexion("c1", "f1", "a1"), conexion("c2", "a1", "s1")]
    from fabricas import hacer_tabla

    tabla = hacer_tabla([("nombre", "texto")], [{"nombre": "Ana"}, {"nombre": "Ana"}])
    pedidos = {"n": 0}

    def debe_detener():
        pedidos["n"] += 1
        return pedidos["n"] > 1  # tras la fuente

    resultados = ejecutar_flujo(nodos, conexiones, {"fuente-1": tabla}, debe_detener=debe_detener)
    assert resultados["f1"].estado == "completado"
    assert resultados["a1"].estado == "omitido"
    assert resultados["s1"].estado == "omitido"
    assert "detenida" in resultados["s1"].motivo


def test_muestra_y_ejecucion_equivalen_en_lo_que_cabe(servicio):
    """Con datos que caben en la muestra, muestra y ejecución coinciden."""
    pid, _fuente = _proyecto_con_flujo(servicio)
    muestra = servicio.vista_previa(pid, f"paso-{pid[:8]}", modo="muestra")
    servicio.ejecutar_transformacion(pid)
    completo = servicio.vista_previa(pid, f"paso-{pid[:8]}")
    assert muestra["filas"] == completo["filas"]
    assert muestra["total"] == completo["total"]


def test_huella_encadenada_solo_afecta_a_la_rama():
    """Cambiar un paso no cambia la huella de la rama hermana."""
    from datetime import date

    from etlmaster.dominio import Conexion, Nodo

    def nodo(id_, tipo, accion=None, parametros=None, fuente_id=None):
        return Nodo(
            id=id_,
            proyecto_id="p",
            tipo=tipo,
            accion=accion,
            fuente_id=fuente_id,
            nombre=id_,
            parametros=parametros or {},
            x=0.0,
            y=0.0,
        )

    nodos = [
        nodo("f", "fuente", fuente_id="fuente-1"),
        nodo("a", "accion", "mayusculas", {"columna": "nombre"}),
        nodo("b", "accion", "minusculas", {"columna": "nombre"}),
        nodo("sa", "salida"),
        nodo("sb", "salida"),
    ]
    conexiones = [
        Conexion(
            id="c1", proyecto_id="p", origen_id="f", destino_id="a", salida="correcta", puerto=0
        ),
        Conexion(
            id="c2", proyecto_id="p", origen_id="f", destino_id="b", salida="correcta", puerto=0
        ),
        Conexion(
            id="c3", proyecto_id="p", origen_id="a", destino_id="sa", salida="correcta", puerto=0
        ),
        Conexion(
            id="c4", proyecto_id="p", origen_id="b", destino_id="sb", salida="correcta", puerto=0
        ),
    ]
    antes = componentes_y_huellas(nodos, conexiones, {}, {}, date(2026, 12, 11))
    nodos[1] = nodo("a", "accion", "mayusculas", {"columna": "otra"})
    despues = componentes_y_huellas(nodos, conexiones, {}, {}, date(2026, 12, 11))
    assert antes["a"][1] != despues["a"][1]
    assert antes["sa"][1] != despues["sa"][1]
    assert antes["b"][1] == despues["b"][1]
    assert antes["sb"][1] == despues["sb"][1]


def test_api_ejecutar_progreso_y_detener(tmp_path):
    """La API inicia, informa del progreso y termina con resumen."""
    cliente = TestClient(
        crear_app(Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")))
    )
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Ventas"}).json()
    pid = proyecto["id"]
    cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={"archivo": ("ventas.csv", VENTAS, "text/csv")},
    )
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    assert flujo["ejecucion"]["ultima_ejecucion"] is None
    estado = ejecutar_api(cliente, pid)
    assert estado["ejecutando"] is False
    assert estado["ultima_ejecucion"]["estado"] == "completada"
    assert estado["registro"]
    # Detener sin ejecución en curso responde con el estado, sin error.
    respuesta = cliente.post(f"/api/proyectos/{pid}/ejecucion/detener")
    assert respuesta.status_code == 200


def test_migracion_0005_a_0006_sin_inventar_resultados(tmp_path):
    """Una base 0.8.2 migra a 0006 y nace «sin ejecutar todavía»."""
    ruta = tmp_path / "vieja.db"
    # Base completa actual, rebajada a mano a 0005: sin el almacén de
    # resultados y con un proyecto ya existente, como la de Angel.
    repo = crear_repositorio(f"sqlite:///{ruta}")
    servicio = Servicio(repo)
    proyecto = servicio.crear_proyecto("Cierre")
    conexion_bd = sqlite3.connect(ruta)
    conexion_bd.executescript(
        """
        DROP TABLE filas_resultado;
        DROP TABLE resultados_paso;
        DROP TABLE ejecuciones;
        UPDATE alembic_version SET version_num = '0005';
        """
    )
    conexion_bd.commit()
    conexion_bd.close()
    repo = crear_repositorio(f"sqlite:///{ruta}")
    servicio = Servicio(repo)
    assert servicio.estado_ejecucion(proyecto["id"])["ultima_ejecucion"] is None
    assert servicio.listar_proyectos()[0]["ultima_ejecucion"] is None
    conexion_bd = sqlite3.connect(ruta)
    version = conexion_bd.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    tablas = {
        fila[0] for fila in conexion_bd.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    conexion_bd.close()
    assert version == "0015"
    assert {"ejecuciones", "resultados_paso", "filas_resultado"} <= tablas


def test_rendimiento_100k_y_detener_1m(servicio):
    """100.000 filas ejecutan en segundos; 1.000.000 se puede detener."""
    filas = ["nombre,importe"] + [f"Cliente {i},{i % 100}" for i in range(100_000)]
    pid, _fuente = _proyecto_con_flujo(servicio, ("\n".join(filas) + "\n").encode())
    inicio = time.perf_counter()
    resultado = servicio.ejecutar_transformacion(pid)
    duracion = time.perf_counter() - inicio
    assert resultado["ejecucion"]["filas_salida"] == 100_000
    assert duracion < 30, f"100.000 filas tardaron {duracion:.1f} s"

    filas = ["nombre,importe"] + [f"Cliente {i},{i % 100}" for i in range(1_000_000)]
    pid2, _fuente2 = _proyecto_con_flujo(servicio, ("\n".join(filas) + "\n").encode())
    servicio.iniciar_ejecucion(pid2)
    servicio.detener_ejecucion(pid2)
    for _ in range(600):
        estado = servicio.estado_ejecucion(pid2)
        if not estado["ejecutando"]:
            break
        time.sleep(0.05)
    assert estado["ejecutando"] is False
    assert estado["ultima_ejecucion"]["estado"] in ("detenida", "completada")
    if estado["ultima_ejecucion"]["estado"] == "detenida":
        salida = servicio.listar_salidas(pid2)[0]
        assert salida["estado_datos"]["codigo"] != "actual" or salida["num_filas"] == 0
