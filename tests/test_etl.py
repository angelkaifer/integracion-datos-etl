"""Pruebas del sincronizador ETL: dominio, deduplicación, idempotencia,
informes, fuentes, API y CLI.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from integracion_etl import validaciones as v
from integracion_etl.api import app
from integracion_etl.cli import main as cli_main
from integracion_etl.dominio import Cliente, Pedido
from integracion_etl.fuentes import FuenteApiSimulada, FuenteCsv, FuenteJson
from integracion_etl.informes import (
    clientes_nuevos_por_mes,
    generar_informes,
    ventas_por_mes_canal,
)
from integracion_etl.persistencia import RepositorioSql, crear_engine
from integracion_etl.puertos import ruta_ejemplos
from integracion_etl.servicios import Sincronizador


class FuenteFalsa:
    """Fuente en memoria para las pruebas."""

    def __init__(self, nombre: str, registros: list[dict]) -> None:
        self.nombre = nombre
        self._registros = registros

    def leer(self) -> list[dict]:
        return list(self._registros)


@pytest.fixture
def repo(tmp_path: Path) -> RepositorioSql:
    return RepositorioSql(crear_engine(f"sqlite:///{tmp_path}/prueba.db"))


def test_email_se_normaliza_y_el_invalido_se_rechaza() -> None:
    assert v.validar_email("  Lucia@Example.COM ") == "lucia@example.com"
    with pytest.raises(ValueError):
        v.validar_email("no-es-un-email")


def test_dni_exige_letra_de_control_correcta() -> None:
    assert v.validar_dni("12345678z") == "12345678Z"
    with pytest.raises(ValueError):
        v.validar_dni("12345678A")
    with pytest.raises(ValueError):
        v.validar_dni("1234")


def test_cliente_fusionar_solo_rellena_huecos() -> None:
    cliente = Cliente(nombre="Ana", email="ana@example.com", dni="11223344B")
    assert cliente.fusionar(Cliente(nombre="Ana", email="ana@example.com", telefono="600111222"))
    assert cliente.telefono == "600111222"
    assert not cliente.fusionar(
        Cliente(nombre="Ana", email="ana@example.com", telefono="699999999")
    )
    assert cliente.telefono == "600111222"


def test_pedido_rechaza_importe_no_positivo_y_canal_fuera_de_lista() -> None:
    with pytest.raises(ValueError):
        Pedido(
            id_externo="P1",
            cliente_email="a@example.com",
            fecha="2026-01-01",
            importe="0",
            canal="web",
            fuente="csv",
        )
    with pytest.raises(ValueError):
        Pedido(
            id_externo="P1",
            cliente_email="a@example.com",
            fecha="2026-01-01",
            importe="10",
            canal="presencial",
            fuente="csv",
        )


def test_deduplicacion_por_email_no_duplica_cliente(repo: RepositorioSql) -> None:
    sincronizador = Sincronizador(repo)
    fuente = FuenteFalsa(
        "csv",
        [
            {"tipo": "cliente", "nombre": "Ana", "email": "ANA@example.com", "dni": "11223344B"},
            {"tipo": "cliente", "nombre": "Ana", "email": "ana@example.com", "dni": "11223344B"},
        ],
    )
    ejecucion = sincronizador.sincronizar(fuente)
    assert repo.contar_clientes() == 1
    assert ejecucion.insertados == 1
    assert ejecucion.duplicados == 1


def test_deduplicacion_por_dni_actualiza_cliente_sin_email_repetido(repo: RepositorioSql) -> None:
    sincronizador = Sincronizador(repo)
    sincronizador.sincronizar(
        FuenteFalsa(
            "csv",
            [
                {
                    "tipo": "cliente",
                    "nombre": "Ana",
                    "email": "ana@example.com",
                    "dni": "11223344B",
                },
            ],
        )
    )
    # Mismo DNI, mismo email, ahora con teléfono: actualiza, no inserta.
    ejecucion = sincronizador.sincronizar(
        FuenteFalsa(
            "json",
            [
                {
                    "tipo": "cliente",
                    "nombre": "Ana",
                    "email": "ana@example.com",
                    "dni": "11223344B",
                    "telefono": "600111222",
                },
            ],
        )
    )
    assert repo.contar_clientes() == 1
    assert ejecucion.actualizados == 1
    assert repo.buscar_cliente_por_email("ana@example.com").telefono == "600111222"


def test_conflicto_mismo_email_con_dni_distinto(repo: RepositorioSql) -> None:
    sincronizador = Sincronizador(repo)
    sincronizador.sincronizar(
        FuenteFalsa(
            "csv",
            [
                {
                    "tipo": "cliente",
                    "nombre": "Ana",
                    "email": "ana@example.com",
                    "dni": "11223344B",
                },
            ],
        )
    )
    ejecucion = sincronizador.sincronizar(
        FuenteFalsa(
            "api",
            [
                {
                    "tipo": "cliente",
                    "nombre": "Otra",
                    "email": "ana@example.com",
                    "dni": "87654321X",
                },
            ],
        )
    )
    assert ejecucion.conflictos == 1
    assert repo.contar_clientes() == 1
    assert len(repo.listar_conflictos()) == 1


def test_conflicto_mismo_dni_con_email_distinto(repo: RepositorioSql) -> None:
    sincronizador = Sincronizador(repo)
    sincronizador.sincronizar(
        FuenteFalsa(
            "csv",
            [
                {
                    "tipo": "cliente",
                    "nombre": "Ana",
                    "email": "ana@example.com",
                    "dni": "11223344B",
                },
            ],
        )
    )
    ejecucion = sincronizador.sincronizar(
        FuenteFalsa(
            "api",
            [
                {
                    "tipo": "cliente",
                    "nombre": "Ana",
                    "email": "otra@example.com",
                    "dni": "11223344B",
                },
            ],
        )
    )
    assert ejecucion.conflictos == 1
    assert repo.contar_clientes() == 1


def test_idempotencia_reimportar_pedidos_no_duplica(repo: RepositorioSql) -> None:
    sincronizador = Sincronizador(repo)
    fuente = FuenteFalsa(
        "csv",
        [
            {
                "tipo": "pedido",
                "id_externo": "P1",
                "cliente_email": "a@example.com",
                "fecha": "2026-01-10",
                "importe": "50.00",
                "canal": "web",
            },
        ],
    )
    primera = sincronizador.sincronizar(fuente)
    segunda = sincronizador.sincronizar(fuente)
    assert primera.insertados == 1
    assert segunda.insertados == 0
    assert segunda.duplicados == 1
    assert repo.contar_pedidos() == 1


def test_error_en_una_fila_no_bloquea_el_resto(repo: RepositorioSql) -> None:
    sincronizador = Sincronizador(repo)
    ejecucion = sincronizador.sincronizar(
        FuenteFalsa(
            "csv",
            [
                {"tipo": "cliente", "nombre": "Bien", "email": "bien@example.com"},
                {"tipo": "cliente", "nombre": "Mal", "email": "sin-arroba"},
                {
                    "tipo": "pedido",
                    "id_externo": "P9",
                    "cliente_email": "bien@example.com",
                    "fecha": "2026-01-10",
                    "importe": "-5",
                    "canal": "web",
                },
            ],
        )
    )
    assert ejecucion.errores == 2
    assert ejecucion.insertados == 1
    assert repo.contar_clientes() == 1
    assert len(repo.listar_errores()) == 2


def test_ventas_por_mes_y_canal_agregan_importes() -> None:
    pedidos = [
        Pedido(
            id_externo="P1",
            cliente_email="a@example.com",
            fecha="2026-01-10",
            importe="100",
            canal="web",
            fuente="csv",
        ),
        Pedido(
            id_externo="P2",
            cliente_email="a@example.com",
            fecha="2026-01-20",
            importe="50.50",
            canal="web",
            fuente="csv",
        ),
        Pedido(
            id_externo="P3",
            cliente_email="a@example.com",
            fecha="2026-02-01",
            importe="20",
            canal="tienda",
            fuente="csv",
        ),
    ]
    filas = ventas_por_mes_canal(pedidos)
    assert filas[0] == {"mes": "2026-01", "canal": "web", "pedidos": 2, "total": "150.50"}
    assert filas[1]["mes"] == "2026-02"


def test_clientes_nuevos_por_mes() -> None:
    clientes = [
        Cliente(nombre="A", email="a@example.com", fecha_alta="2026-01-05"),
        Cliente(nombre="B", email="b@example.com", fecha_alta="2026-01-20"),
        Cliente(nombre="C", email="c@example.com"),
    ]
    assert clientes_nuevos_por_mes(clientes) == [
        {"mes": "2026-01", "clientes_nuevos": 2},
        {"mes": "sin fecha", "clientes_nuevos": 1},
    ]


def test_informes_generan_csv_y_html(repo: RepositorioSql, tmp_path: Path) -> None:
    Sincronizador(repo).sincronizar(
        FuenteFalsa(
            "csv",
            [
                {
                    "tipo": "cliente",
                    "nombre": "Ana",
                    "email": "ana@example.com",
                    "fecha_alta": "2026-01-05",
                },
                {
                    "tipo": "pedido",
                    "id_externo": "P1",
                    "cliente_email": "ana@example.com",
                    "fecha": "2026-01-10",
                    "importe": "30",
                    "canal": "web",
                },
            ],
        )
    )
    rutas = generar_informes(repo, tmp_path / "informes")
    assert (
        rutas["ventas_mes_canal"]
        .read_text(encoding="utf-8")
        .splitlines()[1]
        .startswith("2026-01,web,1,30.00")
    )
    assert "Informe de integración de datos" in rutas["informe_html"].read_text(encoding="utf-8")


def test_fuentes_leen_los_ejemplos() -> None:
    assert len(FuenteCsv(ruta_ejemplos("clientes.csv")).leer()) == 5
    assert len(FuenteJson(ruta_ejemplos("pedidos.json")).leer()) == 6
    api = FuenteApiSimulada(ruta_ejemplos("api_simulada.json"))
    assert len(api.obtener_clientes()) == 3
    assert len(api.obtener_pedidos()) == 2


def test_api_estado_refleja_la_base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ETL_DATABASE_URL", f"sqlite:///{tmp_path}/api.db")
    repo = RepositorioSql(crear_engine(f"sqlite:///{tmp_path}/api.db"))
    Sincronizador(repo).sincronizar(FuenteCsv(ruta_ejemplos("clientes.csv")))
    respuesta = TestClient(app).get("/estado")
    assert respuesta.status_code == 200
    assert respuesta.json()["clientes"] == 4
    assert respuesta.json()["ejecuciones"] == 1


def test_cli_sincronizar_dos_veces_no_duplica(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    bd = f"sqlite:///{tmp_path}/cli.db"
    assert cli_main(["--bd", bd, "sincronizar"]) == 0
    repo = RepositorioSql(crear_engine(bd))
    clientes_1, pedidos_1 = repo.contar_clientes(), repo.contar_pedidos()
    assert cli_main(["--bd", bd, "sincronizar"]) == 0
    assert repo.contar_clientes() == clientes_1
    assert repo.contar_pedidos() == pedidos_1
    assert len(repo.listar_ejecuciones()) == 6
