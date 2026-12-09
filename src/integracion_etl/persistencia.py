"""Persistencia con SQLAlchemy Core 2.0.

Las mismas tablas sirven para SQLite (por defecto) y para Postgres:
solo cambia la URL. Los traductores convierten entre filas de BD y
objetos de dominio; el dominio nunca ve SQLAlchemy.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    create_engine,
    select,
)
from sqlalchemy.engine import Engine

from .dominio import Cliente, Conflicto, Ejecucion, ErrorImportacion, Pedido

metadata = MetaData()

tabla_clientes = Table(
    "clientes",
    metadata,
    # id interno; la identidad de negocio es email (único) o DNI (único).
    Column("id", Integer, primary_key=True),
    Column("email", String(254), unique=True, nullable=False),
    Column("dni", String(10), unique=True, nullable=True),
    Column("nombre", String(200), nullable=False),
    Column("telefono", String(40), nullable=True),
    Column("fecha_alta", Date, nullable=True),
)

tabla_pedidos = Table(
    "pedidos",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("id_externo", String(100), nullable=False),
    Column("fuente", String(50), nullable=False),
    Column("cliente_id", Integer, ForeignKey("clientes.id"), nullable=False),
    Column("fecha", Date, nullable=False),
    Column("importe", Numeric(12, 2), nullable=False),
    Column("canal", String(20), nullable=False),
    Column("estado", String(20), nullable=False, default="pagado"),
)

tabla_ejecuciones = Table(
    "ejecuciones",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("fuente", String(50), nullable=False),
    Column("iniciada", DateTime, nullable=False),
    Column("terminada", DateTime, nullable=True),
    Column("leidos", Integer, nullable=False, default=0),
    Column("insertados", Integer, nullable=False, default=0),
    Column("actualizados", Integer, nullable=False, default=0),
    Column("duplicados", Integer, nullable=False, default=0),
    Column("errores", Integer, nullable=False, default=0),
    Column("conflictos", Integer, nullable=False, default=0),
)

tabla_conflictos = Table(
    "conflictos",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("tipo", String(50), nullable=False),
    Column("detalle", Text, nullable=False),
    Column("ejecucion_id", Integer, ForeignKey("ejecuciones.id"), nullable=True),
)

tabla_errores = Table(
    "errores_importacion",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("fuente", String(50), nullable=False),
    Column("fila", Text, nullable=False),
    Column("motivo", Text, nullable=False),
    Column("ejecucion_id", Integer, ForeignKey("ejecuciones.id"), nullable=True),
)


def crear_engine(database_url: str) -> Engine:
    """Crea el engine y las tablas si no existen (sin migraciones aquí)."""
    engine = create_engine(database_url)
    metadata.create_all(engine)
    return engine


def _cliente_desde_fila(fila: object) -> Cliente:
    return Cliente(
        id=fila.id,  # type: ignore[attr-defined]
        nombre=fila.nombre,  # type: ignore[attr-defined]
        email=fila.email,  # type: ignore[attr-defined]
        dni=fila.dni,  # type: ignore[attr-defined]
        telefono=fila.telefono,  # type: ignore[attr-defined]
        fecha_alta=fila.fecha_alta,  # type: ignore[attr-defined]
    )


def _pedido_desde_fila(fila: object, email_por_id: dict[int, str]) -> Pedido:
    return Pedido(
        id=fila.id,  # type: ignore[attr-defined]
        id_externo=fila.id_externo,  # type: ignore[attr-defined]
        cliente_email=email_por_id[fila.cliente_id],  # type: ignore[attr-defined]
        fecha=fila.fecha,  # type: ignore[attr-defined]
        importe=Decimal(str(fila.importe)),  # type: ignore[attr-defined]
        canal=fila.canal,  # type: ignore[attr-defined]
        fuente=fila.fuente,  # type: ignore[attr-defined]
        estado=fila.estado,  # type: ignore[attr-defined]
    )


class RepositorioSql:
    """Repositorio SQLAlchemy Core (SQLite y Postgres con el mismo código)."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def guardar_cliente(self, cliente: Cliente) -> tuple[Cliente, str]:
        """Inserta o fusiona por email/DNI; devuelve (cliente, resultado)."""
        with self._engine.begin() as conexion:
            existente = self._buscar_por_email(conexion, cliente.email)
            if existente is None and cliente.dni is not None:
                existente = self._buscar_por_dni(conexion, cliente.dni)
            if existente is None:
                resultado = conexion.execute(
                    tabla_clientes.insert().values(
                        email=cliente.email,
                        dni=cliente.dni,
                        nombre=cliente.nombre,
                        telefono=cliente.telefono,
                        fecha_alta=cliente.fecha_alta,
                    )
                )
                cliente.id = resultado.inserted_primary_key[0]
                return cliente, "insertado"
            cambio = existente.fusionar(cliente)
            if cambio:
                conexion.execute(
                    tabla_clientes.update()
                    .where(tabla_clientes.c.id == existente.id)
                    .values(
                        dni=existente.dni,
                        telefono=existente.telefono,
                        fecha_alta=existente.fecha_alta,
                    )
                )
                return existente, "actualizado"
            return existente, "duplicado"

    def _buscar_por_email(self, conexion: object, email: str) -> Cliente | None:
        fila = conexion.execute(  # type: ignore[attr-defined]
            select(tabla_clientes).where(tabla_clientes.c.email == email)
        ).first()
        return None if fila is None else _cliente_desde_fila(fila)

    def _buscar_por_dni(self, conexion: object, dni: str) -> Cliente | None:
        fila = conexion.execute(  # type: ignore[attr-defined]
            select(tabla_clientes).where(tabla_clientes.c.dni == dni)
        ).first()
        return None if fila is None else _cliente_desde_fila(fila)

    def buscar_cliente_por_email(self, email: str) -> Cliente | None:
        with self._engine.connect() as conexion:
            return self._buscar_por_email(conexion, email)

    def buscar_cliente_por_dni(self, dni: str) -> Cliente | None:
        with self._engine.connect() as conexion:
            return self._buscar_por_dni(conexion, dni)

    def existe_pedido(self, id_externo: str, fuente: str) -> bool:
        # El id externo identifica el pedido en cualquier fuente: el mismo
        # pedido llegado por CSV y por API es un duplicado, no dos ventas.
        # La fuente se conserva en la firma por compatibilidad y auditoría.
        with self._engine.connect() as conexion:
            fila = conexion.execute(
                select(tabla_pedidos.c.id).where(tabla_pedidos.c.id_externo == id_externo)
            ).first()
            return fila is not None

    def guardar_pedido(self, pedido: Pedido) -> Pedido:
        with self._engine.begin() as conexion:
            cliente = self._buscar_por_email(conexion, pedido.cliente_email)
            if cliente is None:
                # Pedido de un cliente aún no importado: se crea el cliente
                # mínimo con su email; la siguiente importación lo completa.
                resultado = conexion.execute(
                    tabla_clientes.insert().values(
                        email=pedido.cliente_email, nombre=pedido.cliente_email, dni=None
                    )
                )
                cliente_id = resultado.inserted_primary_key[0]
            else:
                cliente_id = cliente.id
            resultado = conexion.execute(
                tabla_pedidos.insert().values(
                    id_externo=pedido.id_externo,
                    fuente=pedido.fuente,
                    cliente_id=cliente_id,
                    fecha=pedido.fecha,
                    importe=pedido.importe,
                    canal=pedido.canal,
                    estado=pedido.estado,
                )
            )
            pedido.id = resultado.inserted_primary_key[0]
            return pedido

    def listar_clientes(self) -> list[Cliente]:
        with self._engine.connect() as conexion:
            return [_cliente_desde_fila(f) for f in conexion.execute(select(tabla_clientes)).all()]

    def listar_pedidos(self) -> list[Pedido]:
        with self._engine.connect() as conexion:
            clientes = {c.id: c.email for c in self.listar_clientes()}
            return [
                _pedido_desde_fila(f, clientes)
                for f in conexion.execute(select(tabla_pedidos)).all()
            ]

    def guardar_ejecucion(self, ejecucion: Ejecucion) -> Ejecucion:
        with self._engine.begin() as conexion:
            if ejecucion.id is None:
                resultado = conexion.execute(
                    tabla_ejecuciones.insert().values(
                        fuente=ejecucion.fuente,
                        iniciada=ejecucion.iniciada,
                        terminada=ejecucion.terminada,
                        leidos=ejecucion.leidos,
                        insertados=ejecucion.insertados,
                        actualizados=ejecucion.actualizados,
                        duplicados=ejecucion.duplicados,
                        errores=ejecucion.errores,
                        conflictos=ejecucion.conflictos,
                    )
                )
                ejecucion.id = resultado.inserted_primary_key[0]
            else:
                conexion.execute(
                    tabla_ejecuciones.update()
                    .where(tabla_ejecuciones.c.id == ejecucion.id)
                    .values(
                        terminada=ejecucion.terminada,
                        leidos=ejecucion.leidos,
                        insertados=ejecucion.insertados,
                        actualizados=ejecucion.actualizados,
                        duplicados=ejecucion.duplicados,
                        errores=ejecucion.errores,
                        conflictos=ejecucion.conflictos,
                    )
                )
            return ejecucion

    def listar_ejecuciones(self) -> list[Ejecucion]:
        with self._engine.connect() as conexion:
            filas = conexion.execute(
                select(tabla_ejecuciones).order_by(tabla_ejecuciones.c.id)
            ).all()
            return [
                Ejecucion(
                    id=f.id,
                    fuente=f.fuente,
                    iniciada=f.iniciada,
                    terminada=f.terminada,
                    leidos=f.leidos,
                    insertados=f.insertados,
                    actualizados=f.actualizados,
                    duplicados=f.duplicados,
                    errores=f.errores,
                    conflictos=f.conflictos,
                )
                for f in filas
            ]

    def guardar_conflicto(self, conflicto: Conflicto) -> Conflicto:
        with self._engine.begin() as conexion:
            resultado = conexion.execute(
                tabla_conflictos.insert().values(
                    tipo=conflicto.tipo,
                    detalle=conflicto.detalle,
                    ejecucion_id=conflicto.ejecucion_id,
                )
            )
            conflicto.id = resultado.inserted_primary_key[0]
            return conflicto

    def listar_conflictos(self) -> list[Conflicto]:
        with self._engine.connect() as conexion:
            return [
                Conflicto(id=f.id, tipo=f.tipo, detalle=f.detalle, ejecucion_id=f.ejecucion_id)
                for f in conexion.execute(select(tabla_conflictos)).all()
            ]

    def guardar_error(self, error: ErrorImportacion) -> ErrorImportacion:
        with self._engine.begin() as conexion:
            resultado = conexion.execute(
                tabla_errores.insert().values(
                    fuente=error.fuente,
                    fila=error.fila,
                    motivo=error.motivo,
                    ejecucion_id=error.ejecucion_id,
                )
            )
            error.id = resultado.inserted_primary_key[0]
            return error

    def listar_errores(self) -> list[ErrorImportacion]:
        with self._engine.connect() as conexion:
            return [
                ErrorImportacion(
                    id=f.id,
                    fuente=f.fuente,
                    fila=f.fila,
                    motivo=f.motivo,
                    ejecucion_id=f.ejecucion_id,
                )
                for f in conexion.execute(select(tabla_errores)).all()
            ]

    def contar_clientes(self) -> int:
        return len(self.listar_clientes())

    def contar_pedidos(self) -> int:
        return len(self.listar_pedidos())
