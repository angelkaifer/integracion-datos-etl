"""Fábricas de tablas, nodos y entidades para los tests del dominio."""

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

from etlmaster.dominio import Conexion, Nodo, Proyecto
from etlmaster.tipos import Columna, Tabla, detectar_tipos

AHORA = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
EJEMPLOS = Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "examples"


def hacer_tabla(columnas: list[tuple[str, str]], filas: list[dict]) -> Tabla:
    """Tabla desde pares (nombre, tipo) y filas."""
    return Tabla(tuple(Columna(nombre, tipo) for nombre, tipo in columnas), filas)


def tabla_personas() -> Tabla:
    """Personas nombre|edad|correo, el ejemplo de seleccionar y renombrar."""
    return hacer_tabla(
        [("nombre", "texto"), ("edad", "entero"), ("correo", "email")],
        [
            {"nombre": "Lucía", "edad": "34", "correo": "lucia@example.com"},
            {"nombre": "Marcos", "edad": "41", "correo": "marcos@example.com"},
        ],
    )


def tabla_clientes() -> Tabla:
    """Clientes con correo, nombre y teléfono (texto)."""
    return hacer_tabla(
        [("email", "email"), ("nombre", "texto"), ("telefono", "texto")],
        [
            {
                "email": "lucia@example.com",
                "nombre": "Lucía Fernández",
                "telefono": "654123456",
            },
            {
                "email": "marcos@example.com",
                "nombre": "Marcos Ruiz",
                "telefono": "654987321",
            },
        ],
    )


def tabla_pedidos() -> Tabla:
    """Pedidos con correo del cliente e importe."""
    return hacer_tabla(
        [("id_pedido", "texto"), ("correo_cliente", "email"), ("importe", "numero")],
        [
            {
                "id_pedido": "P-101",
                "correo_cliente": "lucia@example.com",
                "importe": "29.99",
            },
            {
                "id_pedido": "P-102",
                "correo_cliente": "marcos@example.com",
                "importe": "15.50",
            },
            {
                "id_pedido": "P-103",
                "correo_cliente": "nadie@example.com",
                "importe": "199.00",
            },
        ],
    )


def tabla_ventas() -> Tabla:
    """Ventas por canal con importe, una fila mala y una vacía."""
    return hacer_tabla(
        [("cliente", "texto"), ("canal", "texto"), ("importe", "numero")],
        [
            {"cliente": " Lucía ", "canal": "web", "importe": "120.50"},
            {"cliente": "Marcos", "canal": "tienda", "importe": "85"},
            {"cliente": "Ana", "canal": "web", "importe": "45,99"},
            {"cliente": "Pedro", "canal": "web", "importe": "NO ES UN NÚMERO"},
            {"cliente": None, "canal": None, "importe": None},
        ],
    )


def leer_ejemplo_csv(nombre: str) -> tuple[list[str], list[dict]]:
    """Ejemplo CSV en bruto, como lo lee el módulo de formatos."""
    with open(EJEMPLOS / nombre, newline="", encoding="utf-8") as archivo:
        lector = csv.DictReader(archivo, skipinitialspace=True)
        return list(lector.fieldnames or []), list(lector)


def leer_ejemplo_json(nombre: str) -> tuple[list[str], list[dict]]:
    """Ejemplo JSON en bruto: columnas unión de claves en orden."""
    datos = json.loads((EJEMPLOS / nombre).read_text(encoding="utf-8"))
    columnas = list(dict.fromkeys(clave for fila in datos for clave in fila))
    return columnas, datos


def tabla_ejemplo(nombre: str) -> Tabla:
    """Tabla de un ejemplo con los tipos detectados, sin limpiar nada."""
    if nombre.endswith(".json"):
        columnas, filas = leer_ejemplo_json(nombre)
    else:
        columnas, filas = leer_ejemplo_csv(nombre)
    return Tabla(tuple(detectar_tipos(columnas, filas)), filas)


def proyecto(id_: str = "proyecto-1", nombre: str = "Ventas") -> Proyecto:
    """Proyecto de prueba."""
    return Proyecto(id_, nombre, AHORA)


def nodo_fuente(
    id_: str = "nodo-fuente",
    fuente_id: str = "fuente-1",
    nombre: str = "ventas.csv",
    proyecto_id: str = "proyecto-1",
) -> Nodo:
    """Nodo fuente de prueba."""
    return Nodo(id_, proyecto_id, "fuente", None, fuente_id, nombre, {}, 40.0, 40.0)


def nodo_accion(
    id_: str,
    accion: str,
    parametros: dict | None = None,
    nombre: str | None = None,
    proyecto_id: str = "proyecto-1",
) -> Nodo:
    """Nodo de acción de prueba."""
    return Nodo(
        id_,
        proyecto_id,
        "accion",
        accion,
        None,
        nombre or accion,
        parametros or {},
        300.0,
        40.0,
    )


def nodo_salida(
    id_: str = "nodo-salida",
    nombre: str = "Ventas limpias",
    proyecto_id: str = "proyecto-1",
) -> Nodo:
    """Nodo salida de prueba."""
    return Nodo(id_, proyecto_id, "salida", None, None, nombre, {}, 600.0, 40.0)


def conexion(
    id_: str,
    origen_id: str,
    destino_id: str,
    salida: str = "correcta",
    puerto: int = 0,
    proyecto_id: str = "proyecto-1",
) -> Conexion:
    """Conexión de prueba."""
    return Conexion(id_, proyecto_id, origen_id, destino_id, salida, puerto)


def esperar_ejecucion(cliente, proyecto_id, limite_segundos=60):
    """Espera a que la ejecución por API termine, con pausa entre consultas.

    Sin pausa, el sondeo satura el proceso y compite con el hilo que
    ejecuta: bajo carga agota sus intentos antes de que termine y el
    test falla sin que el código haya fallado (QA 0.10.2).

    Args:
        cliente: TestClient de la prueba.
        proyecto_id: id del proyecto.
        limite_segundos: plazo máximo de espera.

    Returns:
        Estado de ejecución final (sin ejecutar, con resumen y registro).
    """
    import time

    plazo = time.monotonic() + limite_segundos
    while True:
        estado = cliente.get(f"/api/proyectos/{proyecto_id}/ejecucion").json()
        if not estado["ejecutando"]:
            return estado
        if time.monotonic() >= plazo:
            raise AssertionError(f"La ejecución no terminó en {limite_segundos} segundos.")
        time.sleep(0.05)


def ejecutar_api(cliente, proyecto_id):
    """Pulsa «▶ Ejecutar transformación» por API y espera a que termine.

    Args:
        cliente: TestClient de la prueba.
        proyecto_id: id del proyecto.

    Returns:
        Estado de ejecución final (sin ejecutar, con resumen y registro).
    """
    respuesta = cliente.post(f"/api/proyectos/{proyecto_id}/ejecutar")
    assert respuesta.status_code == 202, respuesta.text
    return esperar_ejecucion(cliente, proyecto_id)
