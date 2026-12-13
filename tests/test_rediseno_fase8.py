"""Pruebas de la fase 8 del rediseño: Proyectos completo e historial.

Historial en llano sin inventar hechos, descarga registrada, exportar e
importar el proyecto como archivo .etlmaster (solo pasos por defecto,
sin credenciales, importar con revisión, nunca sobrescribe y nada se
ejecuta al importar) y las tres plantillas de preparación con pasos
hechos, fuente sin datos y salida sin ejecutar.
"""

import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Fuente, Proyecto
from etlmaster.persistencia import crear_repositorio
from etlmaster.tipos import Columna

VENTAS = b"cliente,importe,canal\nLucia,100,web\nMarcos,50,tienda\nLucia,100,web\n"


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


def _proyecto_completo(servicio, nombre="Ventas del mes"):
    """Proyecto fuente → quitar repetidos → salida, ejecutado e informe.

    Args:
        servicio: servicio de la prueba.
        nombre: nombre del proyecto.

    Returns:
        Par (id de proyecto, id de fuente).
    """
    proyecto = servicio.crear_proyecto(nombre, "Ventas para revisar")
    fuente = servicio.subir_fuente(proyecto["id"], "ventas.csv", VENTAS)
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodo_fuente_id = flujo["nodos"][0]["id"]
    servicio.guardar_flujo(
        proyecto["id"],
        flujo["nodos"]
        + [
            {
                "id": "paso-repetidos",
                "tipo": "accion",
                "accion": "quitar_duplicados",
                "fuente_id": None,
                "nombre": "Quitar repetidos",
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
                "x": 640,
                "y": 40,
            },
        ],
        [
            {
                "id": "c1",
                "origen_id": nodo_fuente_id,
                "destino_id": "paso-repetidos",
                "salida": "correcta",
                "puerto": 0,
            },
            {
                "id": "c2",
                "origen_id": "paso-repetidos",
                "destino_id": "salida-ventas",
                "salida": "correcta",
                "puerto": 0,
            },
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    servicio.crear_informe(
        proyecto["id"], "Importe por canal", salida["id"], ["canal"], "sumar", "importe"
    )
    return proyecto["id"], fuente["id"]


def _subir_archivo(cliente, ruta, contenido, nombre="proyecto.etlmaster"):
    """Sube un archivo .etlmaster en multipart como haría la interfaz.

    Args:
        cliente: TestClient de la prueba.
        ruta: ruta POST de revisar o importar.
        contenido: bytes del archivo.
        nombre: nombre del archivo subido.

    Returns:
        Respuesta HTTP.
    """
    return cliente.post(ruta, files={"archivo": (nombre, contenido, "application/json")})


def test_historial_vacio_sin_inventar_y_404(cliente, servicio):
    """Sin registros, listas vacías; inexistente o papelera, 404 en llano."""
    # Proyecto antiguo guardado sin actividad ni ejecuciones ni cargas.
    servicio.repo.guardar_proyecto(
        Proyecto(
            id="antiguo",
            nombre="Antiguo",
            creado_en=datetime(2025, 1, 1, tzinfo=UTC),
        )
    )
    respuesta = cliente.get("/api/proyectos/antiguo/historial")
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json() == {"ejecuciones": [], "cargas": [], "actividad": []}

    assert cliente.get("/api/proyectos/no-esta/historial").status_code == 404
    assert cliente.get("/api/proyectos/no-esta/exportar").status_code == 404

    proyecto = servicio.crear_proyecto("Para la papelera")
    servicio.borrar_proyecto(proyecto["id"])
    en_papelera = cliente.get(f"/api/proyectos/{proyecto['id']}/historial")
    assert en_papelera.status_code == 404
    assert "papelera" in en_papelera.json()["detail"]
    assert cliente.get(f"/api/proyectos/{proyecto['id']}/exportar").status_code == 404


def test_historial_ordenado_lo_mas_reciente_primero(cliente, servicio):
    """Ejecuciones, cargas y actividad salen recientes primero, con datos."""
    pid, fuente_id = _proyecto_completo(servicio)
    servicio.recargar_fuente(pid, fuente_id, "ventas.csv", b"cliente,importe,canal\nAna,10,web\n")
    servicio.ejecutar_transformacion(pid)
    salida = servicio.listar_salidas(pid)[0]
    servicio.descargar_salida(pid, salida["id"], "csv")

    historial = cliente.get(f"/api/proyectos/{pid}/historial").json()
    assert len(historial["ejecuciones"]) == 2
    primera, segunda = historial["ejecuciones"]
    assert primera["filas_salida"] == 1  # la última ejecución, 1 fila
    assert segunda["filas_salida"] == 2
    assert primera["estado"] == "completada"
    assert primera["etiqueta"] == "✓ Ejecutado"
    assert primera["alcance"]["tipo"] == "completa"
    assert primera["resumen"]
    assert primera["duracion_ms"] is not None
    assert [carga["num_filas"] for carga in historial["cargas"]] == [1, 3]
    assert all(carga["fuente"] == "ventas.csv" for carga in historial["cargas"])
    assert historial["actividad"][0]["texto"].startswith(
        "Salida «Ventas limpias» descargada en CSV con 1 fila."
    )


def test_descarga_registrada_y_antigua_confirmada(servicio):
    """Descargar consta en actividad; el resultado antiguo, también."""
    pid, _fuente_id = _proyecto_completo(servicio)
    salida = servicio.listar_salidas(pid)[0]
    servicio.descargar_salida(pid, salida["id"], "json")
    textos = [h["texto"] for h in servicio.historial_proyecto(pid)["actividad"]]
    assert textos[0] == "Salida «Ventas limpias» descargada en JSON con 2 filas."

    # Cambiar el paso deja el resultado antiguo: sin confirmar no descarga
    # ni registra; confirmando, consta que era el anterior.
    flujo = servicio.obtener_flujo(pid)
    for nodo in flujo["nodos"]:
        if nodo["id"] == "paso-repetidos":
            nodo["parametros"] = {"columnas": ["cliente"]}
    servicio.guardar_flujo(pid, flujo["nodos"], flujo["conexiones"])
    with pytest.raises(ValueError, match="cambios sin ejecutar"):
        servicio.descargar_salida(pid, salida["id"], "csv")
    textos = [h["texto"] for h in servicio.historial_proyecto(pid)["actividad"]]
    assert not any("descargada en CSV" in texto for texto in textos)

    servicio.descargar_salida(pid, salida["id"], "csv", confirmar_antiguo=True)
    textos = [h["texto"] for h in servicio.historial_proyecto(pid)["actividad"]]
    assert "descargada en CSV con 2 filas" in textos[0]
    assert "resultado anterior" in textos[0]
    assert "confirmarlo expresamente" in textos[0]


def test_exportar_solo_pasos_sin_filas_ni_secretos(cliente, servicio):
    """Solo pasos: sin filas, sin credenciales y con actividad registrada."""
    pid, _fuente_id = _proyecto_completo(servicio)
    # Fuente de base de datos con secreto en el detalle (nunca debería
    # guardarse, pero si estuviera, no puede salir en el archivo) y un
    # parámetro con token junto a una clave_principal que sí debe viajar.
    servicio.repo.guardar_fuente(
        Fuente(
            id="fuente-bd",
            proyecto_id=pid,
            nombre="clientes_bd",
            tipo_archivo="base_datos",
            huella_sha256="huella-bd",
            columnas=(Columna("correo", "email"),),
            creado_en=datetime(2026, 12, 11, tzinfo=UTC),
            origen="base_datos",
            detalle={
                "tipo": "postgres",
                "servidor": "localhost",
                "usuario": "angel",
                "tabla": "clientes",
                "contrasena": "secreto123",
                "direccion": "https://api.example.com/datos?api_key=secreto123&pagina=1",
            },
        )
    )
    flujo = servicio.obtener_flujo(pid)
    for nodo in flujo["nodos"]:
        if nodo["id"] == "paso-repetidos":
            nodo["parametros"] = {"clave_principal": "cliente", "token": "secreto123"}
    servicio.guardar_flujo(pid, flujo["nodos"], flujo["conexiones"])

    respuesta = cliente.get(f"/api/proyectos/{pid}/exportar")
    assert respuesta.status_code == 200, respuesta.text
    assert ".etlmaster" in respuesta.headers["content-disposition"]
    assert b"secreto123" not in respuesta.content
    assert b"Lucia" not in respuesta.content  # ni una fila
    datos = respuesta.json()
    assert datos["formato"] == "etlmaster-proyecto"
    assert datos["version"] == 1
    assert datos["con_datos"] is False
    assert datos["proyecto"] == {"nombre": "Ventas del mes", "descripcion": "Ventas para revisar"}
    assert all("cargas" not in fuente for fuente in datos["fuentes"])
    detalle_bd = next(f for f in datos["fuentes"] if f["origen"] == "base_datos")["detalle"]
    assert "contrasena" not in detalle_bd
    assert detalle_bd["usuario"] == "angel"
    assert detalle_bd["direccion"] == "https://api.example.com/datos?pagina=1"
    paso = next(n for n in datos["nodos"] if n["tipo"] == "accion")
    assert paso["parametros"] == {"clave_principal": "cliente"}
    assert datos["salidas"][0]["esquema"]
    assert datos["informes"][0]["nombre"] == "Importe por canal"
    textos = [h["texto"] for h in servicio.historial_proyecto(pid)["actividad"]]
    assert textos[0] == (
        "Proyecto exportado a un archivo .etlmaster solo con los pasos, sin datos."
    )


def test_exportar_con_datos_y_revisar_no_crea(cliente, servicio):
    """Con datos viajan las cargas; revisar enseña números y no crea nada."""
    pid, _fuente_id = _proyecto_completo(servicio)
    respuesta = cliente.get(f"/api/proyectos/{pid}/exportar", params={"con_datos": "true"})
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["con_datos"] is True
    cargas = datos["fuentes"][0]["cargas"]
    assert len(cargas) == 1
    assert cargas[0]["num_filas"] == 3
    assert cargas[0]["filas"][0]["cliente"] == "Lucia"
    textos = [h["texto"] for h in servicio.historial_proyecto(pid)["actividad"]]
    assert textos[0] == "Proyecto exportado a un archivo .etlmaster con los datos cargados."

    antes = len(servicio.listar_proyectos())
    revision = _subir_archivo(cliente, "/api/proyectos/importar/revisar", respuesta.content)
    assert revision.status_code == 200, revision.text
    cuerpo = revision.json()
    assert cuerpo["nombre"] == "Ventas del mes"
    assert cuerpo["con_datos"] is True
    assert cuerpo["num_fuentes"] == 1
    assert cuerpo["num_pasos"] == 1
    assert cuerpo["num_salidas"] == 1
    assert cuerpo["num_informes"] == 1
    assert cuerpo["total_filas"] == 3
    assert cuerpo["fuentes"] == ["ventas.csv"]
    assert any("lleva datos: 3 filas" in aviso for aviso in cuerpo["avisos"])
    assert any("(importado)" in aviso for aviso in cuerpo["avisos"])
    assert len(servicio.listar_proyectos()) == antes


def test_importar_remapea_no_sobrescribe_ni_ejecuta(cliente, servicio):
    """Importar crea copia con ids nuevos, sin ejecutar y con sus datos."""
    pid, fuente_id = _proyecto_completo(servicio)
    contenido = cliente.get(f"/api/proyectos/{pid}/exportar", params={"con_datos": "true"}).content

    primera = _subir_archivo(cliente, "/api/proyectos/importar", contenido)
    assert primera.status_code == 201, primera.text
    importado = primera.json()
    assert importado["nombre"] == "Ventas del mes (importado)"
    assert importado["id"] != pid
    assert importado["ultima_ejecucion"] is None
    assert importado["num_fuentes"] == 1
    assert importado["num_pasos"] == 1
    assert importado["num_informes"] == 1

    detalle = servicio.detalle_proyecto(importado["id"])
    assert detalle["fuentes"][0]["id"] != fuente_id
    assert detalle["fuentes"][0]["num_filas"] == 3
    assert len(detalle["fuentes"][0]["cargas"]) == 1
    salida = servicio.listar_salidas(importado["id"])[0]
    assert salida["estado_datos"]["codigo"] == "sin_ejecutar"
    assert [c["nombre"] for c in salida["esquema"]] == ["cliente", "importe", "canal"]
    historial = servicio.historial_proyecto(importado["id"])
    assert historial["ejecuciones"] == []
    assert (
        "importado desde un archivo .etlmaster con sus datos"
        in (historial["actividad"][0]["texto"])
    )

    # Segunda importación del mismo archivo: numerada, sin pisar a nadie.
    segunda = _subir_archivo(cliente, "/api/proyectos/importar", contenido)
    assert segunda.status_code == 201, segunda.text
    assert segunda.json()["nombre"] == "Ventas del mes (importado 2)"
    nombres = [p["nombre"] for p in servicio.listar_proyectos()]
    assert nombres.count("Ventas del mes") == 1

    # Y el importado funciona: ejecutar produce el mismo resultado.
    servicio.ejecutar_transformacion(importado["id"])
    assert servicio.listar_salidas(importado["id"])[0]["num_filas"] == 2


def test_importar_solo_pasos_fuente_sin_cargas(cliente, servicio):
    """Solo pasos: la fuente queda registrada sin cargas, para recargar."""
    pid, _fuente_id = _proyecto_completo(servicio)
    contenido = cliente.get(f"/api/proyectos/{pid}/exportar").content
    revision = _subir_archivo(cliente, "/api/proyectos/importar/revisar", contenido).json()
    assert revision["con_datos"] is False
    assert revision["total_filas"] == 0
    assert any("volver a cargar" in aviso for aviso in revision["avisos"])

    importado = _subir_archivo(cliente, "/api/proyectos/importar", contenido).json()
    detalle = servicio.detalle_proyecto(importado["id"])
    assert detalle["fuentes"][0]["num_filas"] == 0
    assert detalle["fuentes"][0]["cargas"] == []
    assert detalle["fuentes"][0]["columnas"]


def test_importar_invalido_400_sin_crear(cliente, servicio):
    """Archivo inválido o paso desconocido: 400 en llano y nada creado."""
    pid, _fuente_id = _proyecto_completo(servicio)
    valido = json.loads(cliente.get(f"/api/proyectos/{pid}/exportar").content)

    def variante(cambio):
        """Copia del archivo válido con un cambio aplicado.

        Args:
            cambio: función que muta el dict del archivo.

        Returns:
            Bytes JSON del archivo cambiado.
        """
        datos = json.loads(json.dumps(valido))
        cambio(datos)
        return json.dumps(datos).encode()

    casos = [
        b"esto no es json",
        json.dumps({"formato": "otra-cosa", "version": 1}).encode(),
        # La 4 es el formato con tarjetas del banco (0.10.43); una
            # versión futura desconocida se rechaza en llano.
            variante(lambda d: d.update(version=5)),
        variante(
            lambda d: d["nodos"].__setitem__(1, {**d["nodos"][1], "accion": "paso_inventado"})
        ),
        variante(
            lambda d: d["conexiones"].append(
                {
                    "origen_clave": "n1",
                    "destino_clave": "no-esta",
                    "salida": "correcta",
                    "puerto": 0,
                }
            )
        ),
        variante(
            lambda d: d["informes"].append(
                {
                    "salida_clave": "no-esta",
                    "nombre": "Roto",
                    "agrupar": [],
                    "medida": "contar",
                    "campo_medida": None,
                    "tipo": "informe",
                    "parametros": {},
                }
            )
        ),
    ]
    antes = len(servicio.listar_proyectos())
    for contenido in casos:
        revision = _subir_archivo(cliente, "/api/proyectos/importar/revisar", contenido)
        assert revision.status_code == 400, revision.text
        assert revision.json()["detail"]
        importacion = _subir_archivo(cliente, "/api/proyectos/importar", contenido)
        assert importacion.status_code == 400, importacion.text
        assert "No se ha importado nada" in importacion.json()["detail"]
    assert len(servicio.listar_proyectos()) == antes


def test_importar_paso_retirado_y_fusionado(cliente, servicio):
    """Retirados conocidos entran con aviso; los fusionados se convierten."""
    pid, _fuente_id = _proyecto_completo(servicio)
    datos = json.loads(cliente.get(f"/api/proyectos/{pid}/exportar").content)
    paso = next(n for n in datos["nodos"] if n["tipo"] == "accion")
    paso["accion"] = "invertir"
    paso["parametros"] = {"columna": "canal"}
    contenido = json.dumps(datos).encode()
    revision = _subir_archivo(cliente, "/api/proyectos/importar/revisar", contenido).json()
    assert any("retirado" in aviso for aviso in revision["avisos"])
    importado = _subir_archivo(cliente, "/api/proyectos/importar", contenido)
    assert importado.status_code == 201, importado.text
    flujo = servicio.obtener_flujo(importado.json()["id"])
    nodo = next(n for n in flujo["nodos"] if n["tipo"] == "accion")
    assert nodo["accion"] == "invertir"
    assert nodo["retirada"] is True

    paso["accion"] = "minusculas"
    paso["parametros"] = {"columna": "cliente"}
    contenido = json.dumps(datos).encode()
    importado = _subir_archivo(cliente, "/api/proyectos/importar", contenido)
    assert importado.status_code == 201, importado.text
    flujo = servicio.obtener_flujo(importado.json()["id"])
    nodo = next(n for n in flujo["nodos"] if n["tipo"] == "accion")
    assert nodo["accion"] == "mayusculas"
    assert nodo["parametros"]["modo"] == "minusculas"


def test_plantillas_crean_flujo_valido_sin_datos(cliente, servicio):
    """Tres plantillas honestas: sin filas, sin ejecutar y ejecutables."""
    respuesta = cliente.get("/api/plantillas")
    assert respuesta.status_code == 200, respuesta.text
    plantillas = respuesta.json()
    genericas = [p for p in plantillas if p["id"].startswith("preparar-")]
    assert [p["id"] for p in genericas] == [
        "preparar-facturas-vencidas",
        "preparar-clientes-sin-repetidos",
        "preparar-inventario",
    ]
    plantillas = genericas
    for plantilla in plantillas:
        assert plantilla["nombre"].startswith("Preparar")
        assert plantilla["que_no_hace"].startswith("No ")
        assert "espera columnas:" in plantilla["descripcion"].lower()
        assert len(plantilla["pasos"]) >= 3

    datos_ejemplo = {
        "preparar-facturas-vencidas": (
            b"numero,cliente,fecha_vencimiento,importe,estado\n"
            b"F1,Ana,2000-01-01,100,pendiente\n"
            b"F2,Luis,2000-02-01,50,pagada\n"
            b"F3,Marta,2999-01-01,70,pendiente\n"
        ),
        "preparar-clientes-sin-repetidos": (
            b"nombre,correo,telefono\n Ana ,ana@x.es,111\nAna,ana@x.es,111\nLuis,,222\n"
        ),
        "preparar-inventario": (
            b"producto,stock,stock_minimo,precio\n"
            b"Tornillos,0,10,0.5\nTuercas,3,10,2\nCajas,50,10,1\n"
        ),
    }
    filas_esperadas = {
        "preparar-facturas-vencidas": 1,
        "preparar-clientes-sin-repetidos": 1,
        "preparar-inventario": 3,
    }
    for plantilla in plantillas:
        creada = cliente.post(
            "/api/proyectos/desde-plantilla", json={"plantilla_id": plantilla["id"]}
        )
        assert creada.status_code == 201, creada.text
        resumen = creada.json()
        assert resumen["num_fuentes"] == len(plantilla["fuentes"])
        assert resumen["num_pasos"] == len(plantilla["pasos"])
        assert resumen["num_salidas"] == 1
        assert resumen["ultima_ejecucion"] is None
        detalle = servicio.detalle_proyecto(resumen["id"])
        fuente = detalle["fuentes"][0]
        assert fuente["num_filas"] == 0
        assert fuente["cargas"] == []
        assert fuente["columnas"]
        salida = servicio.listar_salidas(resumen["id"])[0]
        assert salida["estado_datos"]["codigo"] == "sin_ejecutar"

        # Al cargar un archivo con las columnas esperadas y ejecutar, el
        # flujo de la plantilla produce el resultado prometido.
        servicio.recargar_fuente(
            resumen["id"], fuente["id"], fuente["nombre"], datos_ejemplo[plantilla["id"]]
        )
        servicio.ejecutar_transformacion(resumen["id"])
        salida = servicio.listar_salidas(resumen["id"])[0]
        assert salida["num_filas"] == filas_esperadas[plantilla["id"]]

    desconocida = cliente.post("/api/proyectos/desde-plantilla", json={"plantilla_id": "no-esta"})
    assert desconocida.status_code == 404
