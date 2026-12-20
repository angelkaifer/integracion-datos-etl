"""Pruebas de la fase 7 del rediseño: muestra configurable y parciales.

La muestra para preparar admite 100, 500, 1.000, 5.000 o 10.000 filas
de cada fuente, etiquetada con su tamaño, y nunca marca nada como
ejecutado. La ejecución parcial «hasta» un paso ejecuta él y sus
ancestros con datos completos; la parcial «desde» un paso ejecuta él y
sus descendientes reutilizando lo guardado al día de fuera del alcance.
Las demás ramas conservan su estado y el alcance queda registrado.
"""

import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.ejecucion import (
    FILAS_MUESTRA_PREPARAR,
    TAMANOS_MUESTRA_PREPARAR,
    validar_tamano_muestra_preparar,
)
from etlmaster.flujo import ancestros, descendientes, ejecutar_flujo
from etlmaster.persistencia import crear_repositorio
from fabricas import conexion, hacer_tabla, nodo_accion, nodo_fuente, nodo_salida
from test_rediseno_fase4 import _proyecto_con_flujo


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        Servicio listo para usar.
    """
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


def _csv(filas: int) -> bytes:
    """CSV de ventas con filas únicas, sin errores.

    Args:
        filas: número de filas de datos.

    Returns:
        Bytes del CSV nombre,importe.
    """
    lineas = ["nombre,importe"] + [f"Cliente {i},{i}" for i in range(filas)]
    return ("\n".join(lineas) + "\n").encode()


def _anadir_salida_directa(servicio, pid: str) -> None:
    """Añade una segunda salida directa desde la fuente (otra rama).

    Args:
        servicio: servicio de la prueba.
        pid: id del proyecto con el flujo base de la fase 4.
    """
    flujo = servicio.obtener_flujo(pid)
    nodo_fuente_id = flujo["nodos"][0]["id"]
    servicio.guardar_flujo(
        pid,
        flujo["nodos"]
        + [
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
        ],
        flujo["conexiones"]
        + [
            {
                "id": "c-directa",
                "origen_id": nodo_fuente_id,
                "destino_id": "salida-directa",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )


def _salidas(servicio, pid: str) -> dict:
    """Salidas del proyecto por nombre.

    Args:
        servicio: servicio de la prueba.
        pid: id del proyecto.

    Returns:
        Dict nombre → salida con su estado_datos.
    """
    return {salida["nombre"]: salida for salida in servicio.listar_salidas(pid)}


def _cambiar_paso(servicio, pid: str) -> None:
    """Cambia la acción del paso: su rama queda con cambios sin ejecutar.

    Args:
        servicio: servicio de la prueba.
        pid: id del proyecto.
    """
    flujo = servicio.obtener_flujo(pid)
    nodos = []
    for nodo in flujo["nodos"]:
        nodo = dict(nodo)
        if nodo["id"].startswith("paso-"):
            nodo["accion"] = "recortar_espacios"
            nodo["parametros"] = {"columna": "todas"}
        nodos.append(nodo)
    servicio.guardar_flujo(pid, nodos, flujo["conexiones"])


def _exportar_bd(servicio, pid: str, salida_id: str, destino) -> dict:
    """Exporta una salida a una SQLite de destino.

    Args:
        servicio: servicio de la prueba.
        pid: id del proyecto.
        salida_id: id de la salida.
        destino: ruta del archivo SQLite destino.

    Returns:
        Resultado de la exportación.
    """
    return servicio.exportar_salida_bd(
        pid,
        salida_id,
        {
            "tipo": "sqlite",
            "base_datos": str(destino),
            "tabla_destino": "ventas",
            "modo": "insertar",
            "clave": [],
                "confirmado": True,
        },
    )


def test_muestra_configurable_aplica_tamano_y_etiqueta(servicio):
    """Cada tamaño recorta la muestra y se etiqueta con separador es-ES."""
    assert TAMANOS_MUESTRA_PREPARAR == (100, 500, 1_000, 5_000, 10_000)
    assert FILAS_MUESTRA_PREPARAR == 1_000
    pid, _fuente = _proyecto_con_flujo(servicio, _csv(300))
    paso = f"paso-{pid[:8]}"
    vista = servicio.vista_previa(pid, paso, modo="muestra", tamano_muestra=100)
    assert vista["total"] == 100
    etiqueta = "◐ Muestra para preparar · primeras 100 filas de cada fuente"
    assert vista["estado_datos"]["codigo"] == "muestra"
    assert vista["estado_datos"]["etiqueta"] == etiqueta
    assert vista["estado_datos"]["tamano_muestra"] == 100
    assert vista["muestra"] == {"tamano": 100, "etiqueta": etiqueta}
    assert any("primeras 100 filas" in aviso for aviso in vista["avisos"])
    vista = servicio.vista_previa(pid, paso, modo="muestra", tamano_muestra=500)
    assert vista["total"] == 300  # caben todas: la muestra no inventa filas
    assert vista["muestra"]["tamano"] == 500
    vista = servicio.vista_previa(pid, paso, modo="muestra")
    assert vista["muestra"] == {
        "tamano": 1000,
        "etiqueta": "◐ Muestra para preparar · primeras 1.000 filas de cada fuente",
    }
    # La previa de impacto usa el mismo tamaño y lo devuelve.
    nodo_fuente_id = servicio.obtener_flujo(pid)["nodos"][0]["id"]
    previa = servicio.previa_impacto(
        pid, "quitar_duplicados", {}, [nodo_fuente_id], tamano_muestra=100
    )
    assert previa["filas_antes"] == 100
    assert previa["tamano_muestra"] == 100
    assert previa["muestra"] is True
    # Sin muestra no hay clave de muestra ni tamaño en el estado.
    servicio.ejecutar_transformacion(pid)
    vista = servicio.vista_previa(pid, paso)
    assert vista["estado_datos"]["codigo"] == "actual"
    assert vista["estado_datos"]["tamano_muestra"] is None
    assert vista["muestra"] is None


@pytest.mark.parametrize("tamano", [0, 999, -100, "100", 100.0, True, None])
def test_muestra_tamano_invalido_rechazado_en_llano(servicio, tamano):
    """Un tamaño fuera de las opciones se rechaza con el texto del contrato."""
    mensaje = "El tamaño de muestra debe ser 100, 500, 1.000, 5.000 o 10.000 filas."
    with pytest.raises(ValueError, match="^El tamaño de muestra debe ser"):
        validar_tamano_muestra_preparar(tamano)
    pid, _fuente = _proyecto_con_flujo(servicio, _csv(10))
    with pytest.raises(ValueError) as fallo:
        servicio.vista_previa(pid, f"paso-{pid[:8]}", modo="muestra", tamano_muestra=tamano)
    assert str(fallo.value) == mensaje
    nodo_fuente_id = servicio.obtener_flujo(pid)["nodos"][0]["id"]
    with pytest.raises(ValueError) as fallo:
        servicio.previa_impacto(
            pid, "quitar_duplicados", {}, [nodo_fuente_id], tamano_muestra=tamano
        )
    assert str(fallo.value) == mensaje


def test_muestra_no_marca_ejecutado_ni_alimenta_salida(servicio, tmp_path):
    """Ni la muestra más grande produce resultado oficial ni desbloquea BD."""
    pid, _fuente = _proyecto_con_flujo(servicio, _csv(300))
    vista = servicio.vista_previa(pid, f"salida-{pid[:8]}", modo="muestra", tamano_muestra=10_000)
    assert vista["total"] == 300
    assert vista["muestra"]["tamano"] == 10_000
    salida = servicio.listar_salidas(pid)[0]
    assert salida["estado_datos"]["codigo"] == "sin_ejecutar"
    assert salida["num_filas"] == 0
    assert servicio.estado_ejecucion(pid)["ultima_ejecucion"] is None
    with pytest.raises(ValueError, match="todavía no tiene resultado"):
        _exportar_bd(servicio, pid, salida["id"], tmp_path / "destino.db")
    # Con cambios sin ejecutar, mirar la muestra tampoco devuelve el verde.
    servicio.ejecutar_transformacion(pid)
    _cambiar_paso(servicio, pid)
    servicio.vista_previa(pid, f"paso-{pid[:8]}", modo="muestra", tamano_muestra=500)
    salida = servicio.listar_salidas(pid)[0]
    assert salida["estado_datos"]["codigo"] == "cambios_sin_ejecutar"


def test_parcial_hasta_paso_intermedio(servicio):
    """Hasta un paso: él al día, aguas abajo y la otra rama como estaban."""
    pid, _fuente = _proyecto_con_flujo(servicio, _csv(20))
    _anadir_salida_directa(servicio, pid)
    paso = f"paso-{pid[:8]}"
    resultado = servicio.ejecutar_transformacion(pid, hasta_nodo_id=paso)
    assert resultado["resumen"].startswith("✓ Ejecutado hasta «Quitar repetidos»")
    assert "Las demás ramas no se han ejecutado." in resultado["resumen"]
    assert resultado["alcance"] == {
        "tipo": "hasta",
        "nodo_id": paso,
        "nodo_nombre": "Quitar repetidos",
        "etiqueta": "Ejecución parcial hasta «Quitar repetidos»",
    }
    # El registro solo trae el alcance: fuente y paso, nada más.
    assert [entrada["nodo_id"] for entrada in resultado["registro"]] == [
        servicio.obtener_flujo(pid)["nodos"][0]["id"],
        paso,
    ]
    assert resultado["nodos"][paso]["codigo"] == "actual"
    salidas = _salidas(servicio, pid)
    assert salidas["Ventas limpias"]["estado_datos"]["codigo"] == "sin_ejecutar"
    assert salidas["Directa"]["estado_datos"]["codigo"] == "sin_ejecutar"
    estado = servicio.estado_ejecucion(pid)
    assert estado["alcance"]["tipo"] == "hasta"
    assert estado["ultima_ejecucion"]["alcance"]["nodo_id"] == paso
    # Con todo al día y un cambio en el paso, hasta el paso no arrastra
    # la salida a verde: sigue con cambios sin ejecutar.
    servicio.ejecutar_transformacion(pid)
    _cambiar_paso(servicio, pid)
    resultado = servicio.ejecutar_transformacion(pid, hasta_nodo_id=paso)
    assert resultado["nodos"][paso]["codigo"] == "actual"
    salidas = _salidas(servicio, pid)
    assert salidas["Ventas limpias"]["estado_datos"]["codigo"] == "cambios_sin_ejecutar"
    assert salidas["Directa"]["estado_datos"]["codigo"] == "actual"


def test_parcial_hasta_una_salida_con_dos_salidas(servicio, tmp_path):
    """Hasta una salida: esa al día y exportable; la otra, bloqueada."""
    pid, _fuente = _proyecto_con_flujo(servicio, _csv(20))
    _anadir_salida_directa(servicio, pid)
    resultado = servicio.ejecutar_transformacion(pid, hasta_nodo_id=f"salida-{pid[:8]}")
    assert resultado["resumen"].startswith("✓ Ejecutado hasta «Ventas limpias»")
    assert "1 salida al día de 2" in resultado["resumen"]
    resumen = servicio.repo.ultima_ejecucion(pid).resumen
    assert resumen["salidas_al_dia"] == 1
    assert resumen["salidas_total"] == 2
    assert resumen["alcance"]["tipo"] == "hasta"
    salidas = _salidas(servicio, pid)
    assert salidas["Ventas limpias"]["estado_datos"]["codigo"] == "actual"
    assert salidas["Directa"]["estado_datos"]["codigo"] == "sin_ejecutar"
    destino = tmp_path / "destino.db"
    _exportar_bd(servicio, pid, salidas["Ventas limpias"]["id"], destino)
    conexion_bd = sqlite3.connect(destino)
    assert conexion_bd.execute("SELECT COUNT(*) FROM ventas").fetchone()[0] == 20
    conexion_bd.close()
    with pytest.raises(ValueError, match="todavía no tiene resultado"):
        _exportar_bd(servicio, pid, salidas["Directa"]["id"], tmp_path / "otro.db")
    # Ejecutar hasta la otra deja las dos al día, y el resumen cuenta
    # también la que ya lo estaba fuera del alcance.
    resultado = servicio.ejecutar_transformacion(pid, hasta_nodo_id="salida-directa")
    resumen = servicio.repo.ultima_ejecucion(pid).resumen
    assert resumen["salidas_al_dia"] == 2
    assert resumen["salidas_total"] == 2
    assert resumen["filas_salida"] == 40
    assert "2 salidas al día de 2" in resultado["resumen"]
    assert all(
        salida["estado_datos"]["codigo"] == "actual" for salida in servicio.listar_salidas(pid)
    )


def test_parcial_desde_reutiliza_aguas_arriba_vigente(servicio):
    """Desde un paso cambiado: reutiliza la fuente al día y pone al día su rama."""
    pid, _fuente = _proyecto_con_flujo(servicio, _csv(20))
    _anadir_salida_directa(servicio, pid)
    servicio.ejecutar_transformacion(pid)
    _cambiar_paso(servicio, pid)
    paso = f"paso-{pid[:8]}"
    resultado = servicio.ejecutar_transformacion(pid, desde_nodo_id=paso)
    assert resultado["resumen"].startswith("✓ Ejecutado desde «Quitar repetidos»")
    assert "Las demás ramas no se han ejecutado." in resultado["resumen"]
    assert resultado["alcance"]["etiqueta"] == "Ejecución parcial desde «Quitar repetidos»"
    # Solo el alcance en el registro: ni la fuente reutilizada ni la
    # otra rama se presentan como ejecutadas.
    assert [entrada["nodo_id"] for entrada in resultado["registro"]] == [
        paso,
        f"salida-{pid[:8]}",
    ]
    salidas = _salidas(servicio, pid)
    assert salidas["Ventas limpias"]["estado_datos"]["codigo"] == "actual"
    assert salidas["Ventas limpias"]["num_filas"] == 20
    assert salidas["Directa"]["estado_datos"]["codigo"] == "actual"
    resumen = servicio.repo.ultima_ejecucion(pid).resumen
    assert resumen["salidas_al_dia"] == 2
    assert resumen["alcance"]["tipo"] == "desde"


def test_parcial_desde_fuente_ejecuta_su_rama_entera(servicio):
    """Desde la fuente es válido: no hay entradas externas que exigir."""
    pid, fuente_id = _proyecto_con_flujo(servicio, _csv(20))
    servicio.ejecutar_transformacion(pid)
    servicio.recargar_fuente(pid, fuente_id, "ventas.csv", _csv(5))
    assert _salidas(servicio, pid)["Ventas limpias"]["estado_datos"]["codigo"] == (
        "cambios_sin_ejecutar"
    )
    nodo_fuente_id = servicio.obtener_flujo(pid)["nodos"][0]["id"]
    resultado = servicio.ejecutar_transformacion(pid, desde_nodo_id=nodo_fuente_id)
    assert resultado["ejecucion"]["estado"] == "completada"
    salida = _salidas(servicio, pid)["Ventas limpias"]
    assert salida["estado_datos"]["codigo"] == "actual"
    assert salida["num_filas"] == 5


def test_desde_sin_aguas_arriba_vigente_rechazado_en_llano(servicio):
    """Desde sin pasos anteriores al día: rechazo llano y sin registro."""
    pid, fuente_id = _proyecto_con_flujo(servicio, _csv(20))
    paso = f"paso-{pid[:8]}"
    mensaje = (
        "Para ejecutar desde «Quitar repetidos» hace falta que los pasos "
        "anteriores estén ejecutados y al día. Ejecuta hasta aquí primero "
        "o la transformación completa."
    )
    with pytest.raises(ValueError) as fallo:
        servicio.ejecutar_transformacion(pid, desde_nodo_id=paso)
    assert str(fallo.value) == mensaje
    with pytest.raises(ValueError) as fallo:
        servicio.iniciar_ejecucion(pid, desde_nodo_id=paso)
    assert str(fallo.value) == mensaje
    assert servicio.estado_ejecucion(pid)["ultima_ejecucion"] is None
    # Ejecutado pero con la fuente recargada después: tampoco vale.
    servicio.ejecutar_transformacion(pid)
    servicio.recargar_fuente(pid, fuente_id, "ventas.csv", _csv(5))
    with pytest.raises(ValueError) as fallo:
        servicio.ejecutar_transformacion(pid, desde_nodo_id=paso)
    assert str(fallo.value) == mensaje
    # La salida que sugiere el mensaje sí desbloquea el «desde».
    nodo_fuente_id = servicio.obtener_flujo(pid)["nodos"][0]["id"]
    servicio.ejecutar_transformacion(pid, hasta_nodo_id=nodo_fuente_id)
    resultado = servicio.ejecutar_transformacion(pid, desde_nodo_id=paso)
    assert resultado["ejecucion"]["estado"] == "completada"
    assert _salidas(servicio, pid)["Ventas limpias"]["num_filas"] == 5


def test_ambos_alcances_y_nodo_inexistente_rechazados(servicio):
    """Los dos alcances a la vez y un objetivo que no existe, en llano."""
    pid, _fuente = _proyecto_con_flujo(servicio, _csv(5))
    paso = f"paso-{pid[:8]}"
    with pytest.raises(ValueError, match="un solo alcance"):
        servicio.ejecutar_transformacion(pid, hasta_nodo_id=paso, desde_nodo_id=paso)
    with pytest.raises(ValueError, match="un solo alcance"):
        servicio.iniciar_ejecucion(pid, hasta_nodo_id=paso, desde_nodo_id=paso)
    with pytest.raises(ValueError, match="no existe"):
        servicio.ejecutar_transformacion(pid, hasta_nodo_id="no-esta")
    with pytest.raises(ValueError, match="no existe"):
        servicio.iniciar_ejecucion(pid, desde_nodo_id="no-esta")
    assert servicio.estado_ejecucion(pid)["ultima_ejecucion"] is None


def test_desde_paso_sin_conectar_queda_sin_conectar(servicio):
    """Decisión: «desde» un paso sin entradas no se rechaza; queda sin conectar.

    Es lo coherente con la completa: no hay entrada externa que exigir
    y el paso se presenta como sin conectar, nunca como resultado bueno.
    """
    pid, _fuente = _proyecto_con_flujo(servicio, _csv(5))
    flujo = servicio.obtener_flujo(pid)
    servicio.guardar_flujo(
        pid,
        flujo["nodos"]
        + [
            {
                "id": "suelto",
                "tipo": "accion",
                "accion": "quitar_duplicados",
                "fuente_id": None,
                "nombre": "Suelto",
                "parametros": {},
                "x": 340,
                "y": 500,
            },
            {
                "id": "salida-suelta",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "Suelta",
                "parametros": {},
                "x": 640,
                "y": 500,
            },
        ],
        flujo["conexiones"]
        + [
            {
                "id": "c-suelta",
                "origen_id": "suelto",
                "destino_id": "salida-suelta",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    resultado = servicio.ejecutar_transformacion(pid, desde_nodo_id="suelto")
    assert resultado["ejecucion"]["estado"] == "completada_con_errores"
    assert resultado["resumen"].startswith("Ejecución parcial desde «Suelto» terminada con avisos")
    estados = {entrada["nodo_id"]: entrada["estado"] for entrada in resultado["registro"]}
    assert estados == {"suelto": "sin_conectar", "salida-suelta": "omitido"}
    assert _salidas(servicio, pid)["Suelta"]["estado_datos"]["codigo"] == "sin_ejecutar"


def test_detener_en_parcial_y_alcance_en_flujo():
    """Detener entre pasos en una parcial, con el patrón de la fase 4.

    El progreso total es el tamaño del alcance y la entrada externa se
    toma del resultado reutilizable; sin él, el paso queda omitido.
    """
    nodos = [
        nodo_fuente("f1", "fuente-1"),
        nodo_accion("a1", "quitar_duplicados"),
        nodo_salida("s1"),
        nodo_salida("s2", "Directa"),
    ]
    conexiones = [
        conexion("c1", "f1", "a1"),
        conexion("c2", "a1", "s1"),
        conexion("c3", "f1", "s2"),
    ]
    assert ancestros("s1", conexiones) == {"f1", "a1", "s1"}
    assert descendientes("a1", conexiones) == {"a1", "s1"}
    tabla = hacer_tabla(
        [("nombre", "texto")], [{"nombre": "Ana"}, {"nombre": "Ana"}, {"nombre": "Luis"}]
    )
    completos = ejecutar_flujo(nodos, conexiones, {"fuente-1": tabla})
    totales = []
    pedidos = {"n": 0}

    def debe_detener():
        pedidos["n"] += 1
        return pedidos["n"] > 1  # tras el paso objetivo

    resultados = ejecutar_flujo(
        nodos,
        conexiones,
        {"fuente-1": tabla},
        solo_nodos=descendientes("a1", conexiones),
        reutilizables={"f1": completos["f1"]},
        al_empezar_paso=lambda nodo, paso, total: totales.append(total),
        debe_detener=debe_detener,
    )
    assert totales == [2, 2]  # alcance, no todo el lienzo
    assert set(resultados) == {"a1", "s1"}  # lo reutilizado no se presenta ejecutado
    assert resultados["a1"].estado == "completado"
    assert len(resultados["a1"].tabla.filas) == 2
    assert resultados["s1"].estado == "omitido"
    assert "detenida" in resultados["s1"].motivo
    # Sin reutilizable para la entrada externa: omitido con motivo llano.
    resultados = ejecutar_flujo(
        nodos,
        conexiones,
        {"fuente-1": tabla},
        solo_nodos=descendientes("a1", conexiones),
    )
    assert resultados["a1"].estado == "omitido"
    assert "no hay un resultado guardado al día" in resultados["a1"].motivo
    assert resultados["s1"].estado == "omitido"


def test_ejecucion_antigua_sin_alcance_se_expone_completa(servicio):
    """Una ejecución guardada antes de la fase 7 se lee como completa."""
    pid, _fuente = _proyecto_con_flujo(servicio, _csv(5))
    servicio.ejecutar_transformacion(pid)
    ejecucion = servicio.repo.ultima_ejecucion(pid)
    resumen = dict(ejecucion.resumen)
    resumen.pop("alcance", None)
    object.__setattr__(ejecucion, "resumen", resumen)
    servicio.repo.guardar_ejecucion(ejecucion, [])
    estado = servicio.estado_ejecucion(pid)
    assert estado["alcance"] == {
        "tipo": "completa",
        "nodo_id": None,
        "nodo_nombre": None,
        "etiqueta": "Ejecución completa",
    }
    assert estado["ultima_ejecucion"]["alcance"]["tipo"] == "completa"


def _esperar_ejecucion(cliente, pid: str) -> dict:
    """Espera a que la ejecución por API termine y devuelve su estado.

    Args:
        cliente: TestClient de la prueba.
        pid: id del proyecto.

    Returns:
        Estado de ejecución final.
    """
    for _ in range(600):
        estado = cliente.get(f"/api/proyectos/{pid}/ejecucion").json()
        if not estado["ejecutando"]:
            return estado
        time.sleep(0.05)
    raise AssertionError("La ejecución no terminó en 30 segundos.")


def test_api_muestra_y_ejecutar_con_y_sin_cuerpo(servicio):
    """API: tamaño de muestra, ejecutar sin cuerpo, con {} y parcial."""
    pid, fuente_id = _proyecto_con_flujo(servicio, _csv(300))
    cliente = TestClient(crear_app(servicio))
    paso = f"paso-{pid[:8]}"
    vista = cliente.get(
        f"/api/proyectos/{pid}/nodos/{paso}/vista-previa",
        params={"modo": "muestra", "tamano_muestra": 100},
    )
    assert vista.status_code == 200, vista.text
    assert vista.json()["total"] == 100
    assert vista.json()["muestra"]["tamano"] == 100
    assert vista.json()["estado_datos"]["tamano_muestra"] == 100
    invalida = cliente.get(
        f"/api/proyectos/{pid}/nodos/{paso}/vista-previa",
        params={"modo": "muestra", "tamano_muestra": 999},
    )
    assert invalida.status_code == 422
    assert "El tamaño de muestra debe ser" in invalida.json()["detail"]
    no_esta = cliente.get(f"/api/proyectos/{pid}/nodos/no-esta/vista-previa")
    assert no_esta.status_code == 404
    nodo_fuente_id = servicio.obtener_flujo(pid)["nodos"][0]["id"]
    previa = cliente.post(
        f"/api/proyectos/{pid}/nodos/previa-impacto",
        json={
            "accion": "quitar_duplicados",
            "parametros": {},
            "entradas": [nodo_fuente_id],
            "tamano_muestra": 100,
        },
    )
    assert previa.status_code == 200, previa.text
    assert previa.json()["filas_antes"] == 100
    assert previa.json()["tamano_muestra"] == 100
    previa_mala = cliente.post(
        f"/api/proyectos/{pid}/nodos/previa-impacto",
        json={
            "accion": "quitar_duplicados",
            "parametros": {},
            "entradas": [nodo_fuente_id],
            "tamano_muestra": 999,
        },
    )
    assert previa_mala.status_code == 422
    assert "El tamaño de muestra debe ser" in previa_mala.json()["detail"]
    # Sin cuerpo y con {}: la completa de siempre.
    respuesta = cliente.post(f"/api/proyectos/{pid}/ejecutar")
    assert respuesta.status_code == 202, respuesta.text
    estado = _esperar_ejecucion(cliente, pid)
    assert estado["alcance"]["tipo"] == "completa"
    assert estado["ultima_ejecucion"]["alcance"]["tipo"] == "completa"
    respuesta = cliente.post(f"/api/proyectos/{pid}/ejecutar", json={})
    assert respuesta.status_code == 202, respuesta.text
    estado = _esperar_ejecucion(cliente, pid)
    assert estado["alcance"]["tipo"] == "completa"
    # Parcial desde el paso cambiado, con cuerpo.
    _cambiar_paso(servicio, pid)
    respuesta = cliente.post(f"/api/proyectos/{pid}/ejecutar", json={"desde_nodo_id": paso})
    assert respuesta.status_code == 202, respuesta.text
    estado = _esperar_ejecucion(cliente, pid)
    assert estado["alcance"]["tipo"] == "desde"
    assert estado["alcance"]["nodo_id"] == paso
    assert estado["resumen"].startswith("✓ Ejecutado desde «Quitar repetidos»")
    assert _salidas(servicio, pid)["Ventas limpias"]["estado_datos"]["codigo"] == "actual"
    # Rechazos en llano antes de lanzar nada.
    ambos = cliente.post(
        f"/api/proyectos/{pid}/ejecutar",
        json={"hasta_nodo_id": paso, "desde_nodo_id": paso},
    )
    assert ambos.status_code == 422
    assert "un solo alcance" in ambos.json()["detail"]
    no_esta = cliente.post(f"/api/proyectos/{pid}/ejecutar", json={"hasta_nodo_id": "no-esta"})
    assert no_esta.status_code == 404
    servicio.recargar_fuente(pid, fuente_id, "ventas.csv", _csv(5))
    sin_vigente = cliente.post(f"/api/proyectos/{pid}/ejecutar", json={"desde_nodo_id": paso})
    assert sin_vigente.status_code == 422
    assert "hace falta que los pasos anteriores" in sin_vigente.json()["detail"]
