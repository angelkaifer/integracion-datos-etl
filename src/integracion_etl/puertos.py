"""Puertos: contratos que la infraestructura debe cumplir.

El dominio y los servicios solo conocen estos Protocol; las fuentes
concretas (CSV, JSON, API) y la persistencia (SQLite/Postgres) viven
fuera, en `fuentes.py` y `persistencia.py`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from .dominio import Cliente, Conflicto, Ejecucion, ErrorImportacion, Pedido


class FuenteDatos(Protocol):
    """Fuente de registros brutos (filas ya leídas, sin validar)."""

    nombre: str

    def leer(self) -> list[dict]:
        """Devuelve los registros brutos como lista de diccionarios."""
        ...


class ApiExterna(Protocol):
    """Puerto para una API real: la implementación HTTP vive en fuentes."""

    def obtener_clientes(self) -> list[dict]:
        """Clientes remotos como registros brutos."""
        ...

    def obtener_pedidos(self) -> list[dict]:
        """Pedidos remotos como registros brutos."""
        ...


class Repositorio(Protocol):
    """Persistencia de clientes, pedidos, auditoría y conflictos."""

    def guardar_cliente(self, cliente: Cliente) -> tuple[Cliente, str]:
        """Inserta o fusiona; devuelve (cliente, 'insertado'|'actualizado')."""
        ...

    def buscar_cliente_por_email(self, email: str) -> Cliente | None: ...

    def buscar_cliente_por_dni(self, dni: str) -> Cliente | None: ...

    def existe_pedido(self, id_externo: str, fuente: str) -> bool: ...

    def guardar_pedido(self, pedido: Pedido) -> Pedido: ...

    def listar_clientes(self) -> list[Cliente]: ...

    def listar_pedidos(self) -> list[Pedido]: ...

    def guardar_ejecucion(self, ejecucion: Ejecucion) -> Ejecucion: ...

    def listar_ejecuciones(self) -> list[Ejecucion]: ...

    def guardar_conflicto(self, conflicto: Conflicto) -> Conflicto: ...

    def listar_conflictos(self) -> list[Conflicto]: ...

    def guardar_error(self, error: ErrorImportacion) -> ErrorImportacion: ...

    def listar_errores(self) -> list[ErrorImportacion]: ...

    def contar_clientes(self) -> int: ...

    def contar_pedidos(self) -> int: ...


def ruta_ejemplos(nombre: str) -> Path:
    """Ruta de un fichero de ejemplo dentro del proyecto."""
    return Path(__file__).resolve().parents[2] / "examples" / nombre
