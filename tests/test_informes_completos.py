"""Pruebas de informes completos: 9 medidas, gráfico y copias congeladas.

Los valores esperados están calculados a mano. El flujo por API cubre
salida → informe por canal con sumar → dashboard → copia CSV y copia a
SQLite real, con fecha y destino registrados y filas que no han pasado
a la salida dichas en lenguaje llano.
"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.informes import MEDIDAS_INFORME, calcular_informe
from etlmaster.persistencia import crear_repositorio
from etlmaster.tipos import Columna, Tabla, ValorQueNoEncajaError
from fabricas import ejecutar_api

VENTAS = (
    b"canal,zona,vendedor,importe,cliente\n"
    b"web,norte,Ana,10,c1\n"
    b"web,norte,Ana,20,c2\n"
    b"web,sur,Luis,30,c1\n"
    b"tienda,norte,Ana,5,c3\n"
    b"tienda,sur,Luis,NO ES NUMERO,c4\n"
)


def _tabla_ventas() -> Tabla:
    """Tabla de ventas con un vacío y un importe imposible, tal cual."""
    columnas = (
        Columna("canal", "texto"),
        Columna("zona", "texto"),
        Columna("vendedor", "texto"),
        Columna("importe", "numero"),
        Columna("cliente", "texto"),
        Columna("fecha", "fecha"),
    )
    filas = [
        {
            "canal": "web",
            "zona": "norte",
            "vendedor": "Ana",
            "importe": "10",
            "cliente": "c1",
            "fecha": "2026-01-03",
        },
        {
            "canal": "web",
            "zona": "norte",
            "vendedor": "Ana",
            "importe": "20",
            "cliente": "c2",
            "fecha": "2026-01-01",
        },
        {
            "canal": "web",
            "zona": "sur",
            "vendedor": "Luis",
            "importe": "30",
            "cliente": "c1",
            "fecha": "2026-01-02",
        },
        {
            "canal": "tienda",
            "zona": "norte",
            "vendedor": "Ana",
            "importe": "5",
            "cliente": "c3",
            "fecha": "2026-01-04",
        },
        {
            "canal": "tienda",
            "zona": "norte",
            "vendedor": "Luis",
            "importe": "",
            "cliente": "c3",
            "fecha": "2026-01-05",
        },
        {
            "canal": "tienda",
            "zona": "sur",
            "vendedor": "Luis",
            "importe": "NO ES NUMERO",
            "cliente": "c4",
            "fecha": "2026-01-06",
        },
    ]
    return Tabla(columnas, filas)


def _tabla_ventas_limpia() -> Tabla:
    """La misma tabla sin el importe imposible: solo buenas y un vacío."""
    tabla = _tabla_ventas()
    return Tabla(
        tabla.columnas,
        [fila for fila in tabla.filas if fila["importe"] != "NO ES NUMERO"],
    )


def _valores(tabla: Tabla) -> dict[str, object]:
    """Devuelve {canal: medida} de una tabla agrupada por canal."""
    columna_medida = tabla.columnas[-1].nombre
    return {fila["canal"]: fila[columna_medida] for fila in tabla.filas}


@pytest.mark.parametrize(
    ("medida", "campo", "esperado", "total"),
    [
        ("contar", None, {"tienda": 3, "web": 3}, 6),
        ("sumar", "importe", {"tienda": 5, "web": 60}, 65),
        ("media", "importe", {"tienda": 5, "web": 20}, 16.25),
        ("minimo", "importe", {"tienda": 5, "web": 10}, None),
        ("maximo", "importe", {"tienda": 5, "web": 30}, None),
        ("distintos", "cliente", {"tienda": 2, "web": 2}, None),
        ("primero", "cliente", {"tienda": "c3", "web": "c1"}, None),
        ("ultimo", "cliente", {"tienda": "c4", "web": "c1"}, None),
        ("mediana", "importe", {"tienda": 5, "web": 20}, 15),
    ],
)
def test_nueve_medidas_calculadas_a_mano(medida, campo, esperado, total):
    """Las 9 medidas por canal dan el valor calculado a mano y el total."""
    assert medida in MEDIDAS_INFORME
    if medida == "contar":
        esperado = {"tienda": 2, "web": 3}
        total = 5
    if medida == "distintos":
        esperado = {"tienda": 1, "web": 2}
    if medida == "ultimo":
        esperado = {"tienda": "c3", "web": "c1"}
    tabla, _avisos, total_calculado = calcular_informe(
        _tabla_ventas_limpia(), ("canal",), medida, campo
    )
    assert _valores(tabla) == esperado
    assert total_calculado == total
    if medida in ("sumar", "media", "minimo", "maximo", "mediana"):
        # Con «NO ES NUMERO» dentro, la medida bloquea sin cifra: nunca
        # un total parcial obviando el valor que no encaja.
        with pytest.raises(ValorQueNoEncajaError, match="ninguna cifra"):
            calcular_informe(_tabla_ventas(), ("canal",), medida, campo)


def test_agrupar_por_tres_campos_sin_maximo():
    """Agrupar por canal+zona+vendedor: grupos y sumas a mano."""
    tabla, avisos, total = calcular_informe(
        _tabla_ventas_limpia(),
        ("canal", "zona", "vendedor"),
        "sumar",
        "importe",
    )
    assert [columna.nombre for columna in tabla.columnas] == [
        "canal",
        "zona",
        "vendedor",
        "total de importe",
    ]
    grupos = {
        (fila["canal"], fila["zona"], fila["vendedor"]): fila["total de importe"]
        for fila in tabla.filas
    }
    assert grupos == {
        ("tienda", "norte", "Ana"): 5,
        # Luis en tienda/norte solo trae el importe vacío: la suma
        # queda vacía con aviso, no un cero inventado (0.11.14).
        ("tienda", "norte", "Luis"): None,
        ("web", "norte", "Ana"): 30,
        ("web", "sur", "Luis"): 30,
    }
    assert any("no tiene valores" in aviso for aviso in avisos)
    assert total == 65
    assert sum(valor for valor in grupos.values() if valor is not None) == total


def test_minimo_de_fecha_y_mediana_par():
    """Mínimo sobre fechas y mediana de un número par de valores."""
    tabla, _avisos, _total = calcular_informe(_tabla_ventas(), ("canal",), "minimo", "fecha")
    assert _valores(tabla) == {"tienda": "2026-01-04", "web": "2026-01-01"}

    tabla_par = Tabla(
        (Columna("canal", "texto"), Columna("importe", "numero")),
        [
            {"canal": "web", "importe": 10},
            {"canal": "web", "importe": 20},
        ],
    )
    mediana, _avisos, _total = calcular_informe(tabla_par, ("canal",), "mediana", "importe")
    assert _valores(mediana) == {"web": 15}


@pytest.fixture()
def cliente(tmp_path):
    """Cliente HTTP con servicio real y base SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        TestClient listo para llamar a la API.
    """
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)))


def _proyecto_con_salida(cliente) -> tuple[dict, dict]:
    """Proyecto con ventas y salida tras cambiar importe a número.

    La fila con «NO ES NUMERO» no pasa a la Salida; llegan 4 filas buenas.

    Args:
        cliente: cliente HTTP de la prueba.

    Returns:
        Tupla (proyecto, salida).
    """
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Ventas"}).json()
    subida = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("ventas.csv", VENTAS, "text/csv")},
    )
    assert subida.status_code == 201, subida.text
    flujo = cliente.get(f"/api/proyectos/{proyecto['id']}/flujo").json()
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = flujo["nodos"] + [
        {
            "id": "nodo-tipo",
            "tipo": "accion",
            "accion": "cambiar_tipo",
            "fuente_id": None,
            "nombre": "Cambiar el tipo",
            "parametros": {"columna": "importe", "tipo_nuevo": "numero"},
            "x": 40.0,
            "y": 260.0,
        },
        {
            "id": "nodo-salida",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Ventas limpias",
            "parametros": {},
            "x": 40.0,
            "y": 460.0,
        },
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente["id"],
            "destino_id": "nodo-tipo",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": "nodo-tipo",
            "destino_id": "nodo-salida",
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    guardado = cliente.put(
        f"/api/proyectos/{proyecto['id']}/flujo",
        json={"nodos": nodos, "conexiones": conexiones},
    )
    assert guardado.status_code == 200, guardado.text
    ejecutar_api(cliente, proyecto["id"])
    salida = cliente.get(f"/api/proyectos/{proyecto['id']}/salidas").json()[0]
    return proyecto, salida


def _crear_informe(cliente, proyecto_id, salida_id, **cambios):
    """Crea el informe Ventas por canal sumando importe, con cambios."""
    cuerpo = {
        "nombre": "Ventas por canal",
        "salida_id": salida_id,
        "agrupar": ["canal"],
        "medida": "sumar",
        "campo_medida": "importe",
    }
    cuerpo.update(cambios)
    return cliente.post(f"/api/proyectos/{proyecto_id}/informes", json=cuerpo)


def test_flujo_dashboard_copia_csv_y_sqlite(cliente, tmp_path):
    """Salida → informe → dashboard con gráfico → copias CSV y SQLite."""
    proyecto, salida = _proyecto_con_salida(cliente)
    creado = _crear_informe(cliente, proyecto["id"], salida["id"])
    assert creado.status_code == 201, creado.text
    informe = creado.json()

    dashboard = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard").json()
    assert "calidad_proyecto" not in dashboard
    calidad = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard/calidad").json()
    assert [elemento["id"] for elemento in calidad["calidad_proyecto"]["elementos"]] == [
        "filas_salidas",
        "fuentes",
        "salidas",
        "avisos",
        "actividad",
    ]
    assert all(elemento["por_defecto"] for elemento in calidad["calidad_proyecto"]["elementos"])
    detalle = dashboard["informes"][0]
    assert detalle["id"] == informe["id"]
    filas = {fila["canal"]: fila["total de importe"] for fila in detalle["tabla"]["filas"]}
    assert filas == {"tienda": 5, "web": 60}
    assert detalle["total"] == 65
    assert sum(filas.values()) == detalle["total"]
    assert detalle["filas_entrada"] == 4
    assert detalle["filas_error"] == 0
    assert not any("no ha pasado" in aviso for aviso in detalle["avisos"])
    assert detalle["grafico"]["tipo"] == "barras"
    assert {dato["etiqueta"]: dato["valor"] for dato in detalle["grafico"]["datos"]} == filas

    base = f"/api/proyectos/{proyecto['id']}/informes/{informe['id']}"
    copia_csv = cliente.post(f"{base}/exportar-copia", json={"formato": "csv"})
    assert copia_csv.status_code == 200, copia_csv.text
    assert "canal;total de importe" in copia_csv.text
    assert "web;60" in copia_csv.text

    ruta_destino = str(tmp_path / "copias.db")
    conexion = {"tipo": "sqlite", "base_datos": ruta_destino}
    prueba = cliente.post(f"{base}/exportar-copia-bd/probar", json=conexion)
    assert prueba.status_code == 200, prueba.text
    assert prueba.json()["ok"] is True
    assert prueba.json()["tablas"] == []

    copia_bd = cliente.post(
        f"{base}/exportar-copia-bd",
        json={
            **conexion,
            "tabla_destino": "ventas_por_canal",
            "modo": "insertar",
            "clave": [],
            "confirmado": True,
        },
    )
    assert copia_bd.status_code == 200, copia_bd.text
    assert copia_bd.json()["insertadas"] == 2
    assert copia_bd.json()["actualizadas"] == 0
    assert copia_bd.json()["copia"]["destino"] == (
        "base de datos SQLite · tabla «ventas_por_canal»"
    )
    assert copia_bd.json()["copia"]["fecha"]
    with sqlite3.connect(ruta_destino) as bd:
        guardadas = bd.execute(
            'SELECT canal, "total de importe" FROM ventas_por_canal ORDER BY canal'
        ).fetchall()
    assert guardadas == [("tienda", 5), ("web", 60)]

    # Actualizar por clave sobre la misma tabla: 2 actualizadas, 0 nuevas.
    actualizada = cliente.post(
        f"{base}/exportar-copia-bd",
        json={
            **conexion,
            "tabla_destino": "ventas_por_canal",
            "modo": "actualizar",
            "clave": ["canal"],
            "confirmado": True,
        },
    )
    assert actualizada.status_code == 200, actualizada.text
    assert actualizada.json()["insertadas"] == 0
    assert actualizada.json()["actualizadas"] == 2

    dashboard = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard").json()
    copias = dashboard["informes"][0]["copias"]
    assert [copia["formato"] for copia in copias] == ["csv", "base_datos", "base_datos"]
    assert copias[0]["destino"] == "archivo CSV"
    assert all(copia["fecha"] and copia["destino"] for copia in copias)


def test_editar_y_eliminar_informe_conserva_copias(cliente):
    """Editar cambia agrupación/medida y conserva copias; eliminar quita."""
    proyecto, salida = _proyecto_con_salida(cliente)
    informe = _crear_informe(cliente, proyecto["id"], salida["id"]).json()
    base = f"/api/proyectos/{proyecto['id']}/informes/{informe['id']}"
    assert cliente.post(f"{base}/exportar-copia", json={"formato": "json"}).status_code == 200

    editado = cliente.put(
        base,
        json={
            "nombre": "Ventas por canal, zona y vendedor",
            "salida_id": salida["id"],
            "agrupar": ["canal", "zona", "vendedor"],
            "medida": "contar",
            "campo_medida": None,
        },
    )
    assert editado.status_code == 200, editado.text
    detalle = editado.json()
    assert detalle["id"] == informe["id"]
    assert detalle["agrupar"] == ["canal", "zona", "vendedor"]
    assert detalle["total"] == 4
    assert len(detalle["copias"]) == 1
    assert detalle["copias"][0]["formato"] == "json"

    assert cliente.delete(base).status_code == 204
    dashboard = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard").json()
    assert dashboard["informes"] == []
    # El registro de la copia se conserva aunque el informe se elimine.
    assert len(dashboard["copias_conservadas"]) == 1
    assert dashboard["copias_conservadas"][0]["formato"] == "json"


def test_medida_numerica_sobre_texto_explica_en_llano(cliente):
    """Sumar una columna de texto se rechaza explicando el porqué."""
    proyecto, salida = _proyecto_con_salida(cliente)
    respuesta = _crear_informe(cliente, proyecto["id"], salida["id"], campo_medida="canal")
    assert respuesta.status_code == 400
    detalle = respuesta.json()["detail"]
    assert "«canal» es de tipo texto" in detalle
    assert "columna de números" in detalle


def test_interfaz_informes_completa(cliente):
    """La página trae dashboard, 9 medidas, gráfico y copia a base de datos."""
    raiz = cliente.get("/")
    assert raiz.status_code == 200
    for texto in (
        "Construir en el banco",
        "Añadido por ti",
        "Gráfico de barras",
        "Exportar copia fija de hoy (copia congelada)",
        "Copia fija de hoy a base de datos",
        "Editar informe",
        'value="mediana"',
        'value="distintos"',
        "uno o más campos, sin máximo",
    ):
        assert texto in raiz.text + cliente.get("/activos/dashboard.js").text
