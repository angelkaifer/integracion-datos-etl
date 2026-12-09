"""Puertos: contratos que la infraestructura debe cumplir.

El dominio y los servicios solo conocen estos Protocol; las fuentes
concretas (CSV, JSON, Excel, API simulada) y la persistencia
(SQLite/Postgres) viven fuera, en `fuentes.py` y `persistencia.py`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from .dominio import (
    Conflicto,
    Ejecucion,
    ErrorImportacion,
    Fuente,
    InformeGuardado,
    Proyecto,
    RutaFuente,
    TablaDestino,
)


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
    """Persistencia de proyectos, tablas, fuentes, informes y auditoría."""

    def crear_proyecto(self, proyecto: Proyecto) -> Proyecto: ...

    def listar_proyectos(self) -> list[Proyecto]: ...

    def obtener_proyecto(self, proyecto_id: int) -> Proyecto | None: ...

    def agregar_tabla(self, proyecto_id: int, tabla: TablaDestino) -> TablaDestino: ...

    def eliminar_proyecto(self, proyecto_id: int) -> None: ...

    def asegurar_tabla_datos(self, proyecto_id: int, tabla: TablaDestino) -> object: ...

    def buscar_por_clave(
        self, proyecto_id: int, tabla: TablaDestino, clave: dict
    ) -> dict | None: ...

    def insertar_registro(self, proyecto_id: int, tabla: TablaDestino, registro: dict) -> int: ...

    def actualizar_registro(
        self, proyecto_id: int, tabla: TablaDestino, registro_id: int, registro: dict
    ) -> None: ...

    def listar_registros(self, proyecto_id: int, tabla: TablaDestino) -> list[dict]: ...

    def contar_registros(self, proyecto_id: int, tabla: TablaDestino) -> int: ...

    def guardar_fuente(
        self, fuente: Fuente, contenido: bytes, rutas: list[RutaFuente] | None = None
    ) -> Fuente: ...

    def listar_fuentes(self, proyecto_id: int) -> list[Fuente]: ...

    def obtener_fuente(self, fuente_id: int) -> Fuente | None: ...

    def contenido_fuente(self, fuente_id: int) -> bytes: ...

    def actualizar_rutas_fuente(self, fuente_id: int, rutas: list[RutaFuente]) -> None: ...

    def eliminar_fuente(self, fuente_id: int) -> None: ...

    def guardar_informe(self, informe: InformeGuardado) -> InformeGuardado: ...

    def listar_informes(self, proyecto_id: int) -> list[InformeGuardado]: ...

    def obtener_informe(self, informe_id: int) -> InformeGuardado | None: ...

    def eliminar_informe(self, informe_id: int) -> None: ...

    def guardar_ejecucion(self, ejecucion: Ejecucion) -> Ejecucion: ...

    def listar_ejecuciones(self, proyecto_id: int | None = None) -> list[Ejecucion]: ...

    def guardar_conflicto(self, conflicto: Conflicto) -> Conflicto: ...

    def listar_conflictos(self, proyecto_id: int | None = None) -> list[Conflicto]: ...

    def guardar_error(self, error: ErrorImportacion) -> ErrorImportacion: ...

    def listar_errores(self, proyecto_id: int | None = None) -> list[ErrorImportacion]: ...


def ruta_ejemplos(nombre: str) -> Path:
    """Ruta de un fichero de ejemplo dentro del proyecto."""
    return Path(__file__).resolve().parents[2] / "examples" / nombre
