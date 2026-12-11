"""Puertos del dominio: lo que la aplicación necesita de la persistencia.

La infraestructura implementa ``Repositorio``; el dominio no sabe si debajo
hay SQLite, Postgres o memoria.
"""

from datetime import datetime
from typing import Protocol, runtime_checkable

from .dominio import (
    Carga,
    Conexion,
    CopiaInforme,
    Fuente,
    Informe,
    Nodo,
    Proyecto,
    Salida,
)


@runtime_checkable
class Repositorio(Protocol):
    """Persistencia completa de ETLMaster, con tipos del dominio."""

    # --- Proyectos ---

    def guardar_proyecto(self, proyecto: Proyecto) -> None:
        """Guarda un proyecto nuevo o actualizado.

        Args:
            proyecto: proyecto a guardar.
        """
        ...

    def listar_proyectos(self) -> list[Proyecto]:
        """Lista todos los proyectos.

        Returns:
            Proyectos guardados.
        """
        ...

    def obtener_proyecto(self, proyecto_id: str) -> Proyecto | None:
        """Busca un proyecto por id.

        Args:
            proyecto_id: identificador del proyecto.

        Returns:
            El proyecto, o ``None`` si no existe.
        """
        ...

    def borrar_proyecto(self, proyecto_id: str) -> None:
        """Borra un proyecto y todo lo suyo en una transacción.

        Args:
            proyecto_id: identificador del proyecto.
        """
        ...

    # --- Fuentes ---

    def guardar_fuente(self, fuente: Fuente) -> None:
        """Guarda una fuente nueva o actualizada.

        Args:
            fuente: fuente a guardar.
        """
        ...

    def listar_fuentes(self, proyecto_id: str) -> list[Fuente]:
        """Lista las fuentes de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.

        Returns:
            Fuentes del proyecto.
        """
        ...

    def obtener_fuente(self, fuente_id: str) -> Fuente | None:
        """Busca una fuente por id.

        Args:
            fuente_id: identificador de la fuente.

        Returns:
            La fuente, o ``None`` si no existe.
        """
        ...

    def borrar_fuente(self, fuente_id: str) -> None:
        """Borra una fuente con sus cargas y filas.

        Args:
            fuente_id: identificador de la fuente.
        """
        ...

    # --- Cargas ---

    def guardar_carga(self, carga: Carga, filas: list[dict]) -> None:
        """Guarda una carga con sus filas en bruto.

        Args:
            carga: carga a guardar.
            filas: filas tal cual llegaron, nombre→valor.
        """
        ...

    def listar_cargas(self, fuente_id: str) -> list[Carga]:
        """Lista el historial de cargas de una fuente.

        Args:
            fuente_id: identificador de la fuente.

        Returns:
            Cargas de la fuente.
        """
        ...

    def borrar_carga(self, carga_id: str) -> None:
        """Borra una carga del historial con sus filas (purga por retención).

        Args:
            carga_id: identificador de la carga.
        """
        ...

    def filas_de_carga(self, carga_id: str) -> list[dict]:
        """Filas en bruto de una carga, en orden.

        Args:
            carga_id: identificador de la carga.

        Returns:
            Filas nombre→valor tal cual llegaron.
        """
        ...

    def ultima_carga(self, fuente_id: str) -> Carga | None:
        """Carga más reciente de una fuente.

        Args:
            fuente_id: identificador de la fuente.

        Returns:
            La última carga, o ``None`` si nunca se cargó.
        """
        ...

    # --- Flujo ---

    def guardar_flujo(
        self,
        proyecto_id: str,
        nodos: list[Nodo],
        conexiones: list[Conexion],
    ) -> None:
        """Sustituye atómicamente el flujo del lienzo de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.
            nodos: nodos del lienzo.
            conexiones: conexiones entre nodos.
        """
        ...

    def cargar_flujo(self, proyecto_id: str) -> tuple[list[Nodo], list[Conexion]]:
        """Carga el flujo del lienzo de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.

        Returns:
            Nodos y conexiones guardados (listas vacías si no hay flujo).
        """
        ...

    # --- Salidas ---

    def guardar_salidas(self, proyecto_id: str, salidas: list[Salida]) -> None:
        """Sustituye las salidas guardadas de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.
            salidas: salidas con su esquema resultante.
        """
        ...

    def listar_salidas(self, proyecto_id: str) -> list[Salida]:
        """Lista las salidas guardadas de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.

        Returns:
            Salidas del proyecto.
        """
        ...

    def obtener_salida(self, salida_id: str) -> Salida | None:
        """Busca una salida por id.

        Args:
            salida_id: identificador de la salida.

        Returns:
            La salida, o ``None`` si no existe.
        """
        ...

    # --- Informes ---

    def guardar_informe(self, informe: Informe) -> None:
        """Guarda un informe nuevo o actualizado.

        Args:
            informe: informe a guardar.
        """
        ...

    def listar_informes(self, proyecto_id: str) -> list[Informe]:
        """Lista los informes de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.

        Returns:
            Informes del proyecto.
        """
        ...

    def borrar_informe(self, informe_id: str) -> None:
        """Borra un informe con sus copias.

        Args:
            informe_id: identificador del informe.
        """
        ...

    def guardar_copia(self, copia: CopiaInforme, datos: list[dict]) -> None:
        """Guarda una copia congelada de informe con sus datos.

        Args:
            copia: copia a guardar.
            datos: filas congeladas del informe, nombre→valor.
        """
        ...

    def listar_copias(self, informe_id: str) -> list[CopiaInforme]:
        """Lista las copias congeladas de un informe.

        Args:
            informe_id: identificador del informe.

        Returns:
            Copias del informe.
        """
        ...

    # --- Actividad ---

    def registrar_actividad(self, proyecto_id: str, texto: str, fecha: datetime) -> None:
        """Registra una actividad del proyecto.

        Args:
            proyecto_id: identificador del proyecto.
            texto: qué ha pasado, en lenguaje llano.
            fecha: cuándo pasó (UTC).
        """
        ...

    def listar_actividad(self, proyecto_id: str, limite: int = 10) -> list[dict]:
        """Actividad reciente de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.
            limite: cuántas actividades como máximo.

        Returns:
            Lista de ``{"fecha": ..., "texto": ...}``, de reciente a antigua.
        """
        ...
