"""Servicio de sincronización: normaliza, deduplica, valida y audita.

Un registro bruto se clasifica por su campo "tipo" (cliente/pedido);
si no lo trae, se infiere: con "importe" es un pedido, si no un cliente.
Cada registro se procesa de forma atómica respecto al resto: un error
en una fila no impide importar las demás, y queda registrado.
"""

from __future__ import annotations

import asyncio
import json

from .dominio import Cliente, Conflicto, Ejecucion, ErrorImportacion, Pedido
from .monitor import MonitorTareas
from .puertos import FuenteDatos, Repositorio


def _es_pedido(registro: dict) -> bool:
    tipo = str(registro.get("tipo", "")).strip().lower()
    if tipo == "pedido":
        return True
    if tipo == "cliente":
        return False
    return "importe" in registro


def _cliente_desde_registro(registro: dict) -> Cliente:
    return Cliente(
        nombre=registro.get("nombre") or registro.get("email") or "",
        email=registro.get("email"),
        dni=registro.get("dni"),
        telefono=registro.get("telefono"),
        fecha_alta=registro.get("fecha_alta") or registro.get("fecha"),
    )


def _pedido_desde_registro(registro: dict, fuente: str) -> Pedido:
    return Pedido(
        id_externo=str(registro.get("id_externo") or registro.get("id") or ""),
        cliente_email=registro.get("cliente_email") or registro.get("email"),
        fecha=registro.get("fecha"),
        importe=registro.get("importe"),
        canal=registro.get("canal") or "web",
        fuente=fuente,
        estado=registro.get("estado") or "pagado",
    )


class Sincronizador:
    """Orquesta una sincronización completa desde una fuente."""

    def __init__(self, repositorio: Repositorio) -> None:
        self._repo = repositorio

    def sincronizar(self, fuente: FuenteDatos) -> Ejecucion:
        """Importa todos los registros de la fuente y audita el resultado."""
        ejecucion = Ejecucion(fuente=fuente.nombre)
        self._repo.guardar_ejecucion(ejecucion)
        for registro in fuente.leer():
            self._procesar_registro(registro, fuente.nombre, ejecucion)
        ejecucion.cerrar()
        return self._repo.guardar_ejecucion(ejecucion)

    async def sincronizar_async(
        self,
        fuente: object,
        monitor: MonitorTareas | None = None,
        tarea_id: str = "sincronizacion",
    ) -> Ejecucion:
        """Sincronización asíncrona desde una fuente HTTP.

        Obtiene clientes y pedidos en paralelo con `asyncio.gather`
        (la fuente expone `obtener_clientes()` y `obtener_pedidos()`
        asíncronos, o un `leer()` asíncrono) y luego aplica las mismas
        reglas que `sincronizar`: normalización, deduplicación,
        conflictos e idempotencia. Si se pasa un monitor, registra el
        progreso por registro procesado. Devuelve la misma auditoría
        (`Ejecucion` con insertados/actualizados/conflictos) que la
        sincronización síncrona.
        """
        nombre = getattr(fuente, "nombre", "api")
        ejecucion = Ejecucion(fuente=nombre)
        self._repo.guardar_ejecucion(ejecucion)
        if monitor is not None:
            monitor.crear(tarea_id, f"Sincronización desde {nombre}")
            monitor.iniciar(tarea_id)
        try:
            registros = await self._leer_async(fuente)
        except Exception as error:  # noqa: BLE001 - el fallo queda auditado y en el monitor
            ejecucion.errores += 1
            ejecucion.cerrar()
            if monitor is not None:
                monitor.fallar(tarea_id, str(error))
            return self._repo.guardar_ejecucion(ejecucion)
        if monitor is not None:
            monitor.establecer_total(tarea_id, len(registros))
        for registro in registros:
            self._procesar_registro(registro, nombre, ejecucion)
            if monitor is not None:
                monitor.avanzar(tarea_id)
        if monitor is not None:
            monitor.completar(tarea_id)
        ejecucion.cerrar()
        return self._repo.guardar_ejecucion(ejecucion)

    async def _leer_async(self, fuente: object) -> list[dict]:
        """Lee los registros de una fuente asíncrona (clientes + pedidos)."""
        obtener_clientes = getattr(fuente, "obtener_clientes", None)
        obtener_pedidos = getattr(fuente, "obtener_pedidos", None)
        if asyncio.iscoroutinefunction(obtener_clientes) and asyncio.iscoroutinefunction(
            obtener_pedidos
        ):
            clientes, pedidos = await asyncio.gather(obtener_clientes(), obtener_pedidos())
            registros = [{"tipo": "cliente", **c} for c in clientes]
            registros += [{"tipo": "pedido", **p} for p in pedidos]
            return registros
        leer = getattr(fuente, "leer", None)
        if asyncio.iscoroutinefunction(leer):
            return list(await leer())
        if callable(leer):
            return list(leer())
        raise TypeError(f"La fuente {type(fuente).__name__} no expone lectura asíncrona")

    def _procesar_registro(self, registro: dict, fuente_nombre: str, ejecucion: Ejecucion) -> None:
        """Procesa un registro bruto: lo importa o registra el error."""
        ejecucion.leidos += 1
        try:
            if _es_pedido(registro):
                self._importar_pedido(registro, fuente_nombre, ejecucion)
            else:
                self._importar_cliente(registro, ejecucion)
        except (TypeError, ValueError) as error:
            ejecucion.errores += 1
            self._repo.guardar_error(
                ErrorImportacion(
                    fuente=fuente_nombre,
                    fila=json.dumps(registro, default=str, ensure_ascii=False),
                    motivo=str(error),
                    ejecucion_id=ejecucion.id,
                )
            )

    def _importar_cliente(self, registro: dict, ejecucion: Ejecucion) -> None:
        cliente = _cliente_desde_registro(registro)
        existente = self._repo.buscar_cliente_por_email(cliente.email)
        if existente is not None and cliente.dni is not None and existente.dni is not None:
            if existente.dni != cliente.dni:
                self._registrar_conflicto(
                    ejecucion,
                    "email_dni",
                    f"Email {cliente.email} ya existe con DNI {existente.dni}, "
                    f"el registro trae DNI {cliente.dni}",
                )
                return
        if existente is None and cliente.dni is not None:
            por_dni = self._repo.buscar_cliente_por_dni(cliente.dni)
            if por_dni is not None and por_dni.email != cliente.email:
                self._registrar_conflicto(
                    ejecucion,
                    "dni_email",
                    f"DNI {cliente.dni} ya existe con email {por_dni.email}, "
                    f"el registro trae email {cliente.email}",
                )
                return
        _, resultado = self._repo.guardar_cliente(cliente)
        if resultado == "insertado":
            ejecucion.insertados += 1
        elif resultado == "actualizado":
            ejecucion.actualizados += 1
        else:
            ejecucion.duplicados += 1

    def _importar_pedido(self, registro: dict, fuente: str, ejecucion: Ejecucion) -> None:
        pedido = _pedido_desde_registro(registro, fuente)
        if self._repo.existe_pedido(pedido.id_externo, fuente):
            ejecucion.duplicados += 1
            return
        self._repo.guardar_pedido(pedido)
        ejecucion.insertados += 1

    def _registrar_conflicto(self, ejecucion: Ejecucion, tipo: str, detalle: str) -> None:
        ejecucion.conflictos += 1
        self._repo.guardar_conflicto(
            Conflicto(tipo=tipo, detalle=detalle, ejecucion_id=ejecucion.id)
        )
