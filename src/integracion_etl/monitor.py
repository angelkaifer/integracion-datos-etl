"""Monitor de tareas: seguimiento del progreso sin dependencias.

Lógica pura, sin imports de FastAPI, SQLAlchemy ni httpx: una tarea
pasa por pendiente -> en curso -> completada o fallida, y `estado()`
expone el progreso (avanzados / total), el estado actual y la duración.
Sirve para que la CLI, la API o un proceso largo informen de cómo va
una sincronización sin acoplarse al transporte.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

ESTADOS = ("pendiente", "en_curso", "completada", "fallida")


@dataclass
class Tarea:
    """Una tarea monitorizada, con su progreso y sus marcas de tiempo."""

    tarea_id: str
    descripcion: str
    total: int | None = None
    avanzados: int = 0
    estado: str = "pendiente"
    iniciada: datetime | None = None
    terminada: datetime | None = None
    error: str | None = None

    @property
    def progreso(self) -> float | None:
        """Fracción 0..1 completada, o None si no hay total conocido."""
        if self.total is None or self.total <= 0:
            return None
        return min(1.0, self.avanzados / self.total)

    @property
    def duracion_segundos(self) -> float | None:
        """Segundos desde el inicio, o None si aún no ha empezado."""
        if self.iniciada is None:
            return None
        fin = self.terminada or datetime.now()
        return (fin - self.iniciada).total_seconds()

    def como_diccionario(self) -> dict:
        """Estado legible de la tarea, listo para JSON o para la CLI."""
        return {
            "tarea_id": self.tarea_id,
            "descripcion": self.descripcion,
            "estado": self.estado,
            "avanzados": self.avanzados,
            "total": self.total,
            "progreso": self.progreso,
            "duracion_segundos": self.duracion_segundos,
            "error": self.error,
        }


class MonitorTareas:
    """Registro en memoria de tareas y su progreso."""

    def __init__(self) -> None:
        self._tareas: dict[str, Tarea] = {}

    def crear(self, tarea_id: str, descripcion: str, total: int | None = None) -> Tarea:
        """Crea una tarea en estado pendiente (falla si el id ya existe)."""
        if tarea_id in self._tareas:
            raise ValueError(f"MonitorTareas: la tarea {tarea_id!r} ya existe")
        if total is not None and total < 0:
            raise ValueError("MonitorTareas: el total no puede ser negativo")
        tarea = Tarea(tarea_id=tarea_id, descripcion=descripcion, total=total)
        self._tareas[tarea_id] = tarea
        return tarea

    def iniciar(self, tarea_id: str) -> Tarea:
        """Pasa la tarea a en curso y marca el inicio."""
        tarea = self._tarea(tarea_id)
        if tarea.estado != "pendiente":
            raise ValueError(
                f"MonitorTareas: no se puede iniciar {tarea_id!r} en estado {tarea.estado!r}"
            )
        tarea.estado = "en_curso"
        tarea.iniciada = datetime.now()
        return tarea

    def establecer_total(self, tarea_id: str, total: int) -> Tarea:
        """Fija el total cuando se conoce después de iniciar la tarea."""
        tarea = self._tarea(tarea_id)
        if tarea.estado not in ("pendiente", "en_curso"):
            raise ValueError(
                f"MonitorTareas: no se puede fijar el total de {tarea_id!r} "
                f"en estado {tarea.estado!r}"
            )
        if total < 0:
            raise ValueError("MonitorTareas: el total no puede ser negativo")
        tarea.total = total
        return tarea

    def avanzar(self, tarea_id: str, n: int = 1) -> Tarea:
        """Suma n unidades al progreso (falla si la tarea no está en curso)."""
        tarea = self._tarea(tarea_id)
        if tarea.estado != "en_curso":
            raise ValueError(
                f"MonitorTareas: no se puede avanzar {tarea_id!r} en estado {tarea.estado!r}"
            )
        if n < 0:
            raise ValueError("MonitorTareas: no se puede avanzar en negativo")
        tarea.avanzados += n
        return tarea

    def completar(self, tarea_id: str) -> Tarea:
        """Marca la tarea como completada y cierra su duración."""
        tarea = self._tarea(tarea_id)
        if tarea.estado != "en_curso":
            raise ValueError(
                f"MonitorTareas: no se puede completar {tarea_id!r} en estado {tarea.estado!r}"
            )
        tarea.estado = "completada"
        tarea.terminada = datetime.now()
        return tarea

    def fallar(self, tarea_id: str, error: str) -> Tarea:
        """Marca la tarea como fallida, guardando el motivo del fallo."""
        tarea = self._tarea(tarea_id)
        if tarea.estado not in ("pendiente", "en_curso"):
            raise ValueError(
                f"MonitorTareas: no se puede marcar como fallida {tarea_id!r} "
                f"en estado {tarea.estado!r}"
            )
        tarea.estado = "fallida"
        tarea.terminada = datetime.now()
        tarea.error = error
        return tarea

    def estado(self, tarea_id: str | None = None) -> dict:
        """Estado de una tarea, o de todas si no se indica id.

        Devuelve el diccionario de `Tarea.como_diccionario()` para una
        tarea, o un diccionario tarea_id -> estado para todas.
        """
        if tarea_id is not None:
            return self._tarea(tarea_id).como_diccionario()
        return {tid: tarea.como_diccionario() for tid, tarea in self._tareas.items()}

    def _tarea(self, tarea_id: str) -> Tarea:
        try:
            return self._tareas[tarea_id]
        except KeyError:
            raise ValueError(f"MonitorTareas: tarea desconocida {tarea_id!r}") from None
