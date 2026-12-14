"""Pruebas de persistencia y del servicio sobre SQLite temporal.

Cubren el proyecto completo (fuente + cargas + filas en bruto, flujo de
nodos y conexiones, salida con su esquema guardado, informe y copia
congelada), el historial de cargas conservado, el borrado en cascada y
las reglas de duplicados y recarga del servicio.
"""

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.dominio import (
    Carga,
    Columna,
    Conexion,
    CopiaInforme,
    Fuente,
    Informe,
    Nodo,
    Proyecto,
    Salida,
)
from etlmaster.persistencia import RepositorioSql, crear_repositorio

AHORA = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)


@pytest.fixture
def repo(tmp_path: Path) -> RepositorioSql:
    """Repositorio SQLite en un archivo temporal."""
    repositorio = crear_repositorio(f"sqlite:///{tmp_path / 'prueba.db'}")
    yield repositorio
    repositorio.cerrar()


def _proyecto_completo(repo: RepositorioSql) -> dict[str, str]:
    """Guarda un proyecto con fuente, dos cargas, flujo, salida e informe.

    Returns:
        Dict con los ids creados.
    """
    repo.guardar_proyecto(Proyecto(id="p1", nombre="Ventas", creado_en=AHORA))
    repo.guardar_fuente(
        Fuente(
            id="f1",
            proyecto_id="p1",
            nombre="ventas.csv",
            tipo_archivo="csv",
            huella_sha256="abc123",
            columnas=(
                Columna(nombre="cliente", tipo="texto"),
                Columna(nombre="importe", tipo="numero"),
            ),
            creado_en=AHORA,
        )
    )
    repo.guardar_carga(
        Carga(id="c1", fuente_id="f1", fecha=AHORA, num_filas=1, aviso_total=1),
        [{"cliente": "Ana", "importe": "NO ES UN NÚMERO"}],
    )
    repo.guardar_carga(
        Carga(id="c2", fuente_id="f1", fecha=AHORA, num_filas=2, aviso_total=0),
        [
            {"cliente": "Ana", "importe": "10.50"},
            {"cliente": "Luis", "importe": None},
        ],
    )
    repo.guardar_flujo(
        "p1",
        [
            Nodo(
                id="n1",
                proyecto_id="p1",
                tipo="fuente",
                accion=None,
                fuente_id="f1",
                nombre="ventas.csv",
                parametros={},
                x=40.0,
                y=40.0,
            ),
            Nodo(
                id="n2",
                proyecto_id="p1",
                tipo="accion",
                accion="ordenar",
                fuente_id=None,
                nombre="Ordenar",
                parametros={"columna": "cliente", "direccion": "ascendente"},
                x=340.0,
                y=40.0,
            ),
            Nodo(
                id="n3",
                proyecto_id="p1",
                tipo="salida",
                accion=None,
                fuente_id=None,
                nombre="Ventas limpias",
                parametros={},
                x=640.0,
                y=40.0,
            ),
        ],
        [
            Conexion(
                id="x1",
                proyecto_id="p1",
                origen_id="n1",
                destino_id="n2",
                salida="correcta",
                puerto=0,
            ),
            Conexion(
                id="x2",
                proyecto_id="p1",
                origen_id="n2",
                destino_id="n3",
                salida="correcta",
                puerto=0,
            ),
        ],
    )
    repo.guardar_salidas(
        "p1",
        [
            Salida(
                id="s1",
                proyecto_id="p1",
                nodo_id="n3",
                nombre="Ventas limpias",
                esquema=(
                    Columna(nombre="cliente", tipo="texto"),
                    Columna(nombre="importe", tipo="numero"),
                ),
            )
        ],
    )
    repo.guardar_informe(
        Informe(
            id="i1",
            proyecto_id="p1",
            salida_id="s1",
            nombre="Importe por cliente",
            agrupar=("cliente",),
            medida="sumar",
            campo_medida="importe",
            creado_en=AHORA,
        )
    )
    repo.guardar_copia(
        CopiaInforme(
            id="copia1",
            informe_id="i1",
            fecha=AHORA,
            destino="archivo CSV",
            formato="csv",
            proyecto_id="p1",
            informe_nombre="Importe por cliente",
        ),
        [{"cliente": "Ana", "total de importe": 10.5}],
    )
    repo.registrar_actividad("p1", "Fuente «ventas.csv» subida.", AHORA)
    return {"proyecto": "p1", "fuente": "f1", "salida": "s1", "informe": "i1"}


def test_guardar_y_cargar_proyecto_completo(repo: RepositorioSql) -> None:
    ids = _proyecto_completo(repo)

    proyecto = repo.obtener_proyecto(ids["proyecto"])
    assert proyecto is not None
    assert proyecto.nombre == "Ventas"
    assert proyecto.creado_en == AHORA

    fuentes = repo.listar_fuentes("p1")
    assert [fuente.nombre for fuente in fuentes] == ["ventas.csv"]
    assert fuentes[0].columnas == (
        Columna(nombre="cliente", tipo="texto"),
        Columna(nombre="importe", tipo="numero"),
    )

    # Historial conservado: dos cargas, la última es la segunda aunque
    # compartan fecha, y las filas vuelven en bruto y en orden.
    cargas = repo.listar_cargas("f1")
    assert [carga.id for carga in cargas] == ["c1", "c2"]
    ultima = repo.ultima_carga("f1")
    assert ultima is not None
    assert ultima.id == "c2"
    assert repo.filas_de_carga("c1") == [{"cliente": "Ana", "importe": "NO ES UN NÚMERO"}]
    assert repo.filas_de_carga("c2") == [
        {"cliente": "Ana", "importe": "10.50"},
        {"cliente": "Luis", "importe": None},
    ]

    nodos, conexiones = repo.cargar_flujo("p1")
    assert [nodo.id for nodo in nodos] == ["n1", "n2", "n3"]
    assert nodos[0].fuente_id == "f1"
    assert nodos[1].accion == "ordenar"
    assert nodos[1].parametros == {"columna": "cliente", "direccion": "ascendente"}
    assert nodos[1].x == 340.0
    assert [(c.origen_id, c.destino_id, c.salida, c.puerto) for c in conexiones] == [
        ("n1", "n2", "correcta", 0),
        ("n2", "n3", "correcta", 0),
    ]

    salida = repo.obtener_salida("s1")
    assert salida is not None
    assert salida.esquema == (
        Columna(nombre="cliente", tipo="texto"),
        Columna(nombre="importe", tipo="numero"),
    )

    informes = repo.listar_informes("p1")
    assert len(informes) == 1
    assert informes[0].agrupar == ("cliente",)
    assert informes[0].medida == "sumar"
    copias = repo.listar_copias("i1")
    assert len(copias) == 1
    assert copias[0].destino == "archivo CSV"
    assert copias[0].fecha == AHORA

    actividad = repo.listar_actividad("p1")
    assert actividad[0]["texto"] == "Fuente «ventas.csv» subida."
    assert actividad[0]["fecha"] == AHORA


def test_guardar_flujo_y_salidas_sustituye_sin_borrar_informes(
    repo: RepositorioSql,
) -> None:
    _proyecto_completo(repo)

    # Guardar el flujo otra vez (mover un nodo) no rompe la salida.
    nodos, conexiones = repo.cargar_flujo("p1")
    repo.guardar_flujo("p1", nodos, conexiones)
    assert repo.obtener_salida("s1") is not None

    # Refrescar el esquema de la misma salida conserva su informe y copia.
    repo.guardar_salidas(
        "p1",
        [
            Salida(
                id="s1",
                proyecto_id="p1",
                nodo_id="n3",
                nombre="Ventas limpias",
                esquema=(Columna(nombre="cliente", tipo="texto"),),
            )
        ],
    )
    salida = repo.obtener_salida("s1")
    assert salida is not None
    assert salida.esquema == (Columna(nombre="cliente", tipo="texto"),)
    assert len(repo.listar_informes("p1")) == 1
    assert len(repo.listar_copias("i1")) == 1

    # Quitar la salida borra su informe, pero el registro de la copia
    # congelada se conserva en el proyecto (fecha y destino).
    repo.guardar_salidas("p1", [])
    assert repo.listar_salidas("p1") == []
    assert repo.listar_informes("p1") == []
    assert repo.listar_copias("i1") == []
    conservadas = repo.listar_copias_conservadas("p1")
    assert len(conservadas) == 1
    assert conservadas[0].destino == "archivo CSV"


def test_borrar_proyecto_borra_todo_en_cascada(repo: RepositorioSql) -> None:
    _proyecto_completo(repo)
    repo.guardar_proyecto(Proyecto(id="p2", nombre="Otro", creado_en=AHORA))

    repo.borrar_proyecto("p1")

    assert repo.obtener_proyecto("p1") is None
    assert [proyecto.id for proyecto in repo.listar_proyectos()] == ["p2"]
    assert repo.listar_fuentes("p1") == []
    assert repo.listar_cargas("f1") == []
    assert repo.filas_de_carga("c2") == []
    assert repo.cargar_flujo("p1") == ([], [])
    assert repo.listar_salidas("p1") == []
    assert repo.listar_informes("p1") == []
    assert repo.listar_copias("i1") == []
    assert repo.listar_actividad("p1") == []


def test_borrar_fuente_borra_cargas_y_su_nodo(repo: RepositorioSql) -> None:
    _proyecto_completo(repo)

    repo.borrar_fuente("f1")

    assert repo.obtener_fuente("f1") is None
    assert repo.listar_cargas("f1") == []
    nodos, conexiones = repo.cargar_flujo("p1")
    assert [nodo.id for nodo in nodos] == ["n2", "n3"]
    assert [conexion.id for conexion in conexiones] == ["x2"]


# -- Servicio: duplicados, historial, esquema de salida y copia ------------


@pytest.fixture
def servicio(repo: RepositorioSql) -> Servicio:
    """Servicio con reloj fijo sobre el repositorio temporal."""
    return Servicio(repo, reloj=lambda: AHORA)


CSV_VENTAS = b"cliente,importe\nAna,10\nLuis,20\nAna,5\n"
CSV_VENTAS_NUEVO = b"cliente,importe\nAna,10\nLuis,20\nAna,5\nMarta,7\n"


def test_servicio_subir_duplicado_por_nombre_y_por_huella(servicio: Servicio) -> None:
    proyecto = servicio.crear_proyecto("Ventas")
    detalle = servicio.subir_fuente(proyecto["id"], "clientes.csv", CSV_VENTAS)
    assert detalle["num_filas"] == 3
    assert detalle["columnas"] == [
        {"nombre": "cliente", "tipo": "texto"},
        {"nombre": "importe", "tipo": "entero"},
    ]

    with pytest.raises(
        ValueError,
        match="Ya hay una fuente con ese nombre en este proyecto: «clientes.csv».",
    ):
        servicio.subir_fuente(proyecto["id"], "clientes.csv", CSV_VENTAS_NUEVO)

    with pytest.raises(
        ValueError,
        match="mismo contenido que la fuente «clientes.csv»",
    ):
        servicio.subir_fuente(proyecto["id"], "otros.csv", CSV_VENTAS)


def test_servicio_recargar_conserva_historial_e_identico_consta(
    servicio: Servicio,
) -> None:
    proyecto = servicio.crear_proyecto("Ventas")
    fuente = servicio.subir_fuente(proyecto["id"], "clientes.csv", CSV_VENTAS)

    # Idéntico (también renombrado): se vuelve a cargar y consta en el
    # historial, con aviso de que los datos no han cambiado.
    detalle = servicio.recargar_fuente(proyecto["id"], fuente["id"], "renombrado.csv", CSV_VENTAS)
    assert len(detalle["cargas"]) == 2
    assert "idéntico" in detalle["aviso_recarga"]

    detalle = servicio.recargar_fuente(
        proyecto["id"], fuente["id"], "clientes.csv", CSV_VENTAS_NUEVO
    )
    assert detalle["num_filas"] == 4
    assert len(detalle["cargas"]) == 3
    assert detalle["cargas"][0]["num_filas"] == 4  # la más reciente primero
    assert detalle["cargas"][1]["num_filas"] == 3


def test_servicio_flujo_salida_con_esquema_informe_y_copia_congelada(
    servicio: Servicio,
) -> None:
    proyecto = servicio.crear_proyecto("Ventas")
    fuente = servicio.subir_fuente(proyecto["id"], "clientes.csv", CSV_VENTAS)
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodo_fuente = flujo["nodos"][0]
    assert nodo_fuente["fuente_id"] == fuente["id"]
    assert (nodo_fuente["x"], nodo_fuente["y"]) == (40.0, 40.0)

    servicio.guardar_flujo(
        proyecto["id"],
        [
            nodo_fuente,
            {
                "id": "salida-1",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "Ventas limpias",
                "parametros": {},
                "x": 400,
                "y": 40,
            },
        ],
        [
            {
                "id": "conexion-1",
                "origen_id": nodo_fuente["id"],
                "destino_id": "salida-1",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )

    # Guardar el flujo no ejecuta: sin ejecutar todavía, 0 filas.
    salidas = servicio.listar_salidas(proyecto["id"])
    assert salidas[0]["estado_datos"]["codigo"] == "sin_ejecutar"
    assert salidas[0]["num_filas"] == 0
    servicio.ejecutar_transformacion(proyecto["id"])
    salidas = servicio.listar_salidas(proyecto["id"])
    assert len(salidas) == 1
    # El esquema resultante quedó guardado.
    assert salidas[0]["esquema"] == [
        {"nombre": "cliente", "tipo": "texto"},
        {"nombre": "importe", "tipo": "entero"},
    ]
    assert salidas[0]["num_filas"] == 3

    informe = servicio.crear_informe(
        proyecto["id"],
        "Importe por cliente",
        salidas[0]["id"],
        ["cliente"],
        "sumar",
        "importe",
    )
    assert informe["tabla"]["filas"] == [
        {"cliente": "Ana", "total de importe": 15},
        {"cliente": "Luis", "total de importe": 20},
    ]

    datos, nombre, mime = servicio.exportar_copia_informe(proyecto["id"], informe["id"], "csv")
    assert re.fullmatch(r"Importe por cliente \d{4}-\d{2}-\d{2}\.csv", nombre)
    assert mime.startswith("text/csv")
    assert b"Ana;15" in datos

    tablero = servicio.dashboard(proyecto["id"])
    copias = tablero["informes"][0]["copias"]
    assert len(copias) == 1
    assert copias[0]["destino"] == "archivo CSV"
    assert copias[0]["formato"] == "csv"
    assert copias[0]["fecha"] == AHORA.isoformat()
    # Tras recargar, el informe enseña el resultado anterior etiquetado
    # hasta ejecutar; al ejecutar, se calcula sobre el resultado nuevo.
    servicio.recargar_fuente(proyecto["id"], fuente["id"], "clientes.csv", CSV_VENTAS_NUEVO)
    tablero = servicio.dashboard(proyecto["id"])
    assert tablero["informes"][0]["estado_datos"]["codigo"] == "cambios_sin_ejecutar"
    assert {"cliente": "Marta", "total de importe": 7} not in tablero["informes"][0]["tabla"][
        "filas"
    ]
    servicio.ejecutar_transformacion(proyecto["id"])
    tablero = servicio.dashboard(proyecto["id"])
    assert {"cliente": "Marta", "total de importe": 7} in tablero["informes"][0]["tabla"]["filas"]
    assert len(tablero["informes"][0]["copias"]) == 1  # la copia no cambia


def _tres_cargas(servicio: Servicio) -> tuple[str, str]:
    """Sube una fuente y la recarga dos veces; devuelve (proyecto, fuente)."""
    proyecto = servicio.crear_proyecto("Ventas")
    fuente = servicio.subir_fuente(proyecto["id"], "clientes.csv", CSV_VENTAS)
    servicio.recargar_fuente(proyecto["id"], fuente["id"], "clientes.csv", CSV_VENTAS_NUEVO)
    servicio.recargar_fuente(
        proyecto["id"],
        fuente["id"],
        "clientes.csv",
        b"cliente,importe\nAna,10\nLuis,20\nAna,5\nMarta,7\nElena,3\n",
    )
    return proyecto["id"], fuente["id"]


def test_retencion_dos_conserva_las_dos_ultimas_cargas(repo: RepositorioSql) -> None:
    servicio = Servicio(repo, reloj=lambda: AHORA, retencion_cargas=2)

    proyecto_id, fuente_id = _tres_cargas(servicio)

    cargas = repo.listar_cargas(fuente_id)
    assert [carga.num_filas for carga in cargas] == [4, 5]
    detalle = servicio.detalle_proyecto(proyecto_id)
    assert len(detalle["fuentes"][0]["cargas"]) == 2
    assert detalle["fuentes"][0]["num_filas"] == 5


def test_retencion_cero_conserva_todas_las_cargas(repo: RepositorioSql) -> None:
    servicio = Servicio(repo, reloj=lambda: AHORA, retencion_cargas=0)

    _proyecto_id, fuente_id = _tres_cargas(servicio)

    cargas = repo.listar_cargas(fuente_id)
    assert [carga.num_filas for carga in cargas] == [3, 4, 5]
