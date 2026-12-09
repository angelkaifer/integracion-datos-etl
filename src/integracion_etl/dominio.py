"""Dominio puro: clientes, pedidos y ejecuciones.

Sin imports de FastAPI, SQLAlchemy ni ninguna infraestructura. La
validación se hace en las propiedades, que delegan en `validaciones.py`,
y el constructor asigna por propiedad (`self.x = x`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from . import validaciones as v


class Cliente:
    """Cliente de la pyme, identificado por email o por DNI."""

    def __init__(
        self,
        nombre: str,
        email: str,
        dni: str | None = None,
        telefono: str | None = None,
        fecha_alta: date | str | None = None,
        id: int | None = None,
    ) -> None:
        # La validación vive en las propiedades; el constructor asigna por propiedad.
        self.nombre = nombre
        self.email = email
        self.dni = dni
        self.telefono = telefono
        self.fecha_alta = fecha_alta
        self.id = id

    def __repr__(self) -> str:
        return f"Cliente(email={self.email!r}, nombre={self.nombre!r})"

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, Cliente) and self.email == otro.email and self.dni == otro.dni

    @property
    def nombre(self) -> str:
        return self._nombre

    @nombre.setter
    def nombre(self, valor: object) -> None:
        self._nombre = v.validar_texto(valor, "nombre")

    @property
    def email(self) -> str:
        return self._email

    @email.setter
    def email(self, valor: object) -> None:
        self._email = v.validar_email(valor, "email")

    @property
    def dni(self) -> str | None:
        return self._dni

    @dni.setter
    def dni(self, valor: object) -> None:
        self._dni = v.validar_opcional_dni(valor, "dni")

    @property
    def telefono(self) -> str | None:
        return self._telefono

    @telefono.setter
    def telefono(self, valor: object) -> None:
        self._telefono = v.validar_opcional_texto(valor, "telefono")

    @property
    def fecha_alta(self) -> date | None:
        return self._fecha_alta

    @fecha_alta.setter
    def fecha_alta(self, valor: object) -> None:
        self._fecha_alta = None if valor is None else v.validar_fecha(valor, "fecha_alta")

    def fusionar(self, otro: "Cliente") -> bool:
        """Completa los campos vacíos con los del otro registro.

        Devuelve True si cambió algo. Nunca sobrescribe un dato existente:
        el primer registro gana y solo se rellenan huecos.
        """
        cambiado = False
        if self.dni is None and otro.dni is not None:
            self.dni = otro.dni
            cambiado = True
        if self.telefono is None and otro.telefono is not None:
            self.telefono = otro.telefono
            cambiado = True
        if self.fecha_alta is None and otro.fecha_alta is not None:
            self.fecha_alta = otro.fecha_alta
            cambiado = True
        return cambiado


class Pedido:
    """Pedido de un cliente, con identificador externo único por fuente."""

    def __init__(
        self,
        id_externo: str,
        cliente_email: str,
        fecha: date | str,
        importe: Decimal | str | int | float,
        canal: str,
        fuente: str,
        estado: str = "pagado",
        id: int | None = None,
    ) -> None:
        self.id_externo = id_externo
        self.cliente_email = cliente_email
        self.fecha = fecha
        self.importe = importe
        self.canal = canal
        self.fuente = fuente
        self.estado = estado
        self.id = id

    def __repr__(self) -> str:
        return f"Pedido(id_externo={self.id_externo!r}, importe={self.importe})"

    @property
    def id_externo(self) -> str:
        return self._id_externo

    @id_externo.setter
    def id_externo(self, valor: object) -> None:
        self._id_externo = v.validar_texto(valor, "id_externo")

    @property
    def cliente_email(self) -> str:
        return self._cliente_email

    @cliente_email.setter
    def cliente_email(self, valor: object) -> None:
        self._cliente_email = v.validar_email(valor, "cliente_email")

    @property
    def fecha(self) -> date:
        return self._fecha

    @fecha.setter
    def fecha(self, valor: object) -> None:
        self._fecha = v.validar_fecha(valor, "fecha")

    @property
    def importe(self) -> Decimal:
        return self._importe

    @importe.setter
    def importe(self, valor: object) -> None:
        self._importe = v.validar_importe(valor, "importe")

    @property
    def canal(self) -> str:
        return self._canal

    @canal.setter
    def canal(self, valor: object) -> None:
        self._canal = v.validar_canal(valor, "canal")

    @property
    def fuente(self) -> str:
        return self._fuente

    @fuente.setter
    def fuente(self, valor: object) -> None:
        self._fuente = v.validar_texto(valor, "fuente")

    @property
    def estado(self) -> str:
        return self._estado

    @estado.setter
    def estado(self, valor: object) -> None:
        self._estado = v.validar_texto(valor, "estado")

    @property
    def mes(self) -> str:
        """Mes del pedido en formato AAAA-MM, para los informes."""
        return self.fecha.strftime("%Y-%m")


@dataclass
class Conflicto:
    """Registro rechazado por contradecir a uno ya existente."""

    tipo: str
    detalle: str
    ejecucion_id: int | None = None
    id: int | None = None


@dataclass
class ErrorImportacion:
    """Fila de origen que no pudo normalizarse ni validarse."""

    fuente: str
    fila: str
    motivo: str
    ejecucion_id: int | None = None
    id: int | None = None


@dataclass
class Ejecucion:
    """Auditoría de una sincronización: contadores y duración."""

    fuente: str
    iniciada: datetime = field(default_factory=lambda: datetime.now())
    terminada: datetime | None = None
    leidos: int = 0
    insertados: int = 0
    actualizados: int = 0
    duplicados: int = 0
    errores: int = 0
    conflictos: int = 0
    id: int | None = None

    def cerrar(self) -> None:
        """Marca el fin de la ejecución."""
        self.terminada = datetime.now()

    @property
    def duracion_segundos(self) -> float | None:
        """Duración en segundos, o None si aún no ha terminado."""
        if self.terminada is None:
            return None
        return (self.terminada - self.iniciada).total_seconds()
