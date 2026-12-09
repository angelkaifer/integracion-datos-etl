"""Pruebas del cliente API asíncrono, el monitor de tareas y la
exportación genérica a CSV.

Sin pytest-asyncio: las corrutinas se ejecutan con `asyncio.run` en
tests síncronos. El cliente HTTP se prueba con `httpx.MockTransport`,
sin red real. La sincronización asíncrona desde una API real no está
conectada al motor genérico en 0.2.0 (esta fase solo usa archivos y la
API simulada del ejemplo); el adaptador sigue aquí y se prueba solo.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from integracion_etl.dominio import Campo, Proyecto, TablaDestino
from integracion_etl.fuentes import ApiHttpFuenteAsync
from integracion_etl.informes import exportar_tabla_csv
from integracion_etl.monitor import MonitorTareas
from integracion_etl.persistencia import RepositorioSql, crear_engine


@pytest.fixture
def repo(tmp_path: Path) -> RepositorioSql:
    return RepositorioSql(crear_engine(f"sqlite:///{tmp_path}/prueba.db"))


CLIENTES = [
    {"nombre": "Ana", "email": "ana@example.com", "dni": "11223344B"},
    {"nombre": "Luis", "email": "luis@example.com"},
]
PEDIDOS = [
    {
        "id_externo": "P1",
        "cliente_email": "ana@example.com",
        "fecha": "2026-01-10",
        "importe": "25.50",
        "canal": "web",
        "estado": "pagado",
    },
    {
        "id_externo": "P2",
        "cliente_email": "luis@example.com",
        "fecha": "2026-01-11",
        "importe": "10.00",
        "canal": "tienda",
        "estado": "pagado",
    },
]


def _transporte(respuestas: dict[str, list[httpx.Response]]) -> httpx.MockTransport:
    """MockTransport que devuelve en orden las respuestas de cada ruta."""
    llamadas: dict[str, int] = {}

    def manejador(peticion: httpx.Request) -> httpx.Response:
        ruta = peticion.url.path
        indice = llamadas.get(ruta, 0)
        llamadas[ruta] = indice + 1
        lista = respuestas[ruta]
        return lista[min(indice, len(lista) - 1)]

    return httpx.MockTransport(manejador)


def _fuente_ok() -> ApiHttpFuenteAsync:
    return ApiHttpFuenteAsync(
        "https://api.example.com",
        "token-de-prueba",
        esperas=(0.0, 0.0),
        transport=_transporte(
            {
                "/clientes": [httpx.Response(200, json=CLIENTES)],
                "/pedidos": [httpx.Response(200, json=PEDIDOS)],
            }
        ),
    )


def test_cliente_async_combina_clientes_y_pedidos_con_tipo() -> None:
    fuente = _fuente_ok()
    registros = asyncio.run(fuente.leer())
    assert len(registros) == 4
    assert [r["tipo"] for r in registros] == ["cliente", "cliente", "pedido", "pedido"]
    assert registros[0]["email"] == "ana@example.com"
    assert registros[2]["id_externo"] == "P1"


def test_cliente_async_reintenta_ante_500_y_lo_consigue() -> None:
    llamadas = {"n": 0}

    def manejador(peticion: httpx.Request) -> httpx.Response:
        llamadas["n"] += 1
        if llamadas["n"] < 3:
            return httpx.Response(500, json={"error": "fallo temporal"})
        return httpx.Response(200, json=CLIENTES)

    fuente = ApiHttpFuenteAsync(
        "https://api.example.com",
        "token-de-prueba",
        esperas=(0.0, 0.0),
        transport=httpx.MockTransport(manejador),
    )
    clientes = asyncio.run(fuente.obtener_clientes())
    assert len(clientes) == 2
    assert llamadas["n"] == 3


def test_cliente_async_falla_tras_tres_intentos_ante_500() -> None:
    llamadas = {"n": 0}

    def manejador(peticion: httpx.Request) -> httpx.Response:
        llamadas["n"] += 1
        return httpx.Response(500, json={"error": "fallo permanente"})

    fuente = ApiHttpFuenteAsync(
        "https://api.example.com",
        "token-de-prueba",
        esperas=(0.0, 0.0),
        transport=httpx.MockTransport(manejador),
    )
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(fuente.obtener_clientes())
    assert llamadas["n"] == 3


def test_cliente_async_no_reintenta_ante_404() -> None:
    llamadas = {"n": 0}

    def manejador(peticion: httpx.Request) -> httpx.Response:
        llamadas["n"] += 1
        return httpx.Response(404, json={"error": "no existe"})

    fuente = ApiHttpFuenteAsync(
        "https://api.example.com",
        "token-de-prueba",
        esperas=(0.0, 0.0),
        transport=httpx.MockTransport(manejador),
    )
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(fuente.obtener_clientes())
    assert llamadas["n"] == 1


def test_registros_de_la_api_pasan_la_validacion_de_la_tabla() -> None:
    """Los registros que devuelve la API se validan con la tabla destino."""
    tabla = TablaDestino(
        nombre="clientes",
        campos=[
            Campo(nombre="nombre", tipo="texto", obligatorio=True),
            Campo(nombre="email", tipo="texto", obligatorio=True, formato="email"),
            Campo(nombre="dni", tipo="texto", formato="dni"),
        ],
        clave=["email"],
    )
    registros = asyncio.run(_fuente_ok().leer())
    clientes = [r for r in registros if r["tipo"] == "cliente"]
    assert tabla.validar_registro(clientes[0])["email"] == "ana@example.com"
    assert tabla.validar_registro(clientes[1])["dni"] is None


def test_monitor_transiciones_y_progreso() -> None:
    monitor = MonitorTareas()
    monitor.crear("sync", "Sincronización de prueba", total=4)
    estado = monitor.estado("sync")
    assert estado["estado"] == "pendiente"
    assert estado["progreso"] == 0.0
    assert estado["duracion_segundos"] is None
    monitor.iniciar("sync")
    monitor.avanzar("sync", 2)
    estado = monitor.estado("sync")
    assert estado["estado"] == "en_curso"
    assert estado["progreso"] == 0.5
    assert estado["avanzados"] == 2
    assert estado["duracion_segundos"] is not None
    monitor.avanzar("sync", 2)
    monitor.completar("sync")
    estado = monitor.estado("sync")
    assert estado["estado"] == "completada"
    assert estado["progreso"] == 1.0
    assert monitor.estado()["sync"]["estado"] == "completada"
    with pytest.raises(ValueError):
        monitor.avanzar("sync")


def test_monitor_fallar_guarda_el_motivo() -> None:
    monitor = MonitorTareas()
    monitor.crear("sync", "Sincronización de prueba")
    monitor.iniciar("sync")
    monitor.fallar("sync", "la API no responde")
    estado = monitor.estado("sync")
    assert estado["estado"] == "fallida"
    assert estado["error"] == "la API no responde"
    assert estado["duracion_segundos"] is not None


def test_exportar_tabla_csv_generica(repo: RepositorioSql, tmp_path: Path) -> None:
    proyecto = Proyecto(
        nombre="Clientes",
        tablas=[
            TablaDestino(
                nombre="clientes",
                campos=[
                    Campo(nombre="nombre", tipo="texto", obligatorio=True),
                    Campo(nombre="email", tipo="texto", obligatorio=True, formato="email"),
                    Campo(nombre="fecha_alta", tipo="fecha"),
                ],
                clave=["email"],
            )
        ],
    )
    repo.crear_proyecto(proyecto)
    tabla = proyecto.tabla_por_nombre("clientes")
    repo.insertar_registro(
        proyecto.id,
        tabla,
        tabla.validar_registro(
            {"nombre": "Ana", "email": "ana@example.com", "fecha_alta": "2026-01-05"}
        ),
    )
    ruta = exportar_tabla_csv(repo, proyecto.id, tabla, tmp_path / "clientes.csv")
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    assert lineas[0] == "nombre,email,fecha_alta"
    assert lineas[1] == "Ana,ana@example.com,2026-01-05"
