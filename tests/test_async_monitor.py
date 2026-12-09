"""Pruebas del cliente API asíncrono, el monitor de tareas, la
sincronización asíncrona y la exportación para hoja de cálculo.

Sin pytest-asyncio: las corrutinas se ejecutan con `asyncio.run` en
tests síncronos. El cliente HTTP se prueba con `httpx.MockTransport`,
sin red real.
"""

from __future__ import annotations

import asyncio
import csv
from pathlib import Path

import httpx
import pytest

from integracion_etl.dominio import Cliente, Pedido
from integracion_etl.fuentes import ApiHttpFuenteAsync
from integracion_etl.informes import exportar_hoja_csv
from integracion_etl.monitor import MonitorTareas
from integracion_etl.persistencia import RepositorioSql, crear_engine
from integracion_etl.servicios import Sincronizador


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


class FuenteAsyncFalsa:
    """Fuente asíncrona en memoria para las pruebas."""

    nombre = "api"

    def __init__(self, clientes: list[dict], pedidos: list[dict]) -> None:
        self._clientes = clientes
        self._pedidos = pedidos

    async def obtener_clientes(self) -> list[dict]:
        return list(self._clientes)

    async def obtener_pedidos(self) -> list[dict]:
        return list(self._pedidos)


class FuenteAsyncRota:
    """Fuente asíncrona que siempre falla al leer."""

    nombre = "api"

    async def obtener_clientes(self) -> list[dict]:
        raise httpx.ConnectError("sin conexión", request=httpx.Request("GET", "/clientes"))

    async def obtener_pedidos(self) -> list[dict]:
        return []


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


def test_sincronizacion_async_registra_progreso_y_resumen(
    repo: RepositorioSql,
) -> None:
    monitor = MonitorTareas()
    fuente = FuenteAsyncFalsa(CLIENTES, PEDIDOS)
    ejecucion = asyncio.run(Sincronizador(repo).sincronizar_async(fuente, monitor=monitor))
    assert ejecucion.leidos == 4
    assert ejecucion.insertados == 4
    assert ejecucion.actualizados == 0
    assert ejecucion.conflictos == 0
    assert ejecucion.errores == 0
    assert repo.contar_clientes() == 2
    assert repo.contar_pedidos() == 2
    estado = monitor.estado("sincronizacion")
    assert estado["estado"] == "completada"
    assert estado["progreso"] == 1.0
    assert estado["avanzados"] == 4
    assert estado["total"] == 4


def test_sincronizacion_async_es_idempotente(repo: RepositorioSql) -> None:
    sincronizador = Sincronizador(repo)
    fuente = FuenteAsyncFalsa(CLIENTES, PEDIDOS)
    primera = asyncio.run(sincronizador.sincronizar_async(fuente))
    segunda = asyncio.run(sincronizador.sincronizar_async(fuente))
    assert primera.insertados == 4
    assert segunda.insertados == 0
    assert segunda.duplicados == 4
    assert repo.contar_clientes() == 2
    assert repo.contar_pedidos() == 2


def test_sincronizacion_async_con_fuente_rota_marca_el_monitor(
    repo: RepositorioSql,
) -> None:
    monitor = MonitorTareas()
    ejecucion = asyncio.run(
        Sincronizador(repo).sincronizar_async(FuenteAsyncRota(), monitor=monitor)
    )
    assert ejecucion.errores == 1
    estado = monitor.estado("sincronizacion")
    assert estado["estado"] == "fallida"
    assert estado["error"]


def test_exportar_hoja_csv_con_cabeceras_correctas(tmp_path: Path) -> None:
    clientes = [
        Cliente(
            nombre="Ana",
            email="ana@example.com",
            dni="11223344B",
            telefono="600111222",
            fecha_alta="2026-01-05",
        )
    ]
    pedidos = [
        Pedido(
            id_externo="P1",
            cliente_email="ana@example.com",
            fecha="2026-01-10",
            importe="25.50",
            canal="web",
            fuente="api",
            estado="pagado",
        )
    ]
    rutas = exportar_hoja_csv(tmp_path, clientes, pedidos)
    with rutas["clientes"].open(newline="", encoding="utf-8") as fichero:
        filas = list(csv.DictReader(fichero))
    assert list(filas[0].keys()) == ["nombre", "email", "dni", "telefono", "fecha_alta"]
    assert filas[0] == {
        "nombre": "Ana",
        "email": "ana@example.com",
        "dni": "11223344B",
        "telefono": "600111222",
        "fecha_alta": "2026-01-05",
    }
    with rutas["pedidos"].open(newline="", encoding="utf-8") as fichero:
        filas = list(csv.DictReader(fichero))
    assert list(filas[0].keys()) == [
        "id_externo",
        "cliente_email",
        "fecha",
        "importe",
        "canal",
        "estado",
    ]
    assert filas[0]["importe"] == "25.50"
    assert filas[0]["canal"] == "web"
