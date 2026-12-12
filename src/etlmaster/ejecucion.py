"""Huella de vigencia y presupuesto del almacén de resultados.

La vigencia nunca es una bandera guardada: se deriva comparando la huella
actual de cada paso con la huella del resultado guardado. La huella es
encadenada (cada paso incorpora las huellas de sus entradas), así que un
cambio aguas arriba marca como antiguos solo los pasos afectados, y
deshacer hasta el estado ejecutado devuelve el verde sin ejecutar nada.
Mover un nodo o renombrarlo no entra en la huella.
"""

import hashlib
import json
import math
from datetime import date

from .dominio import Carga, Conexion, Fuente, Nodo

# Versión del comportamiento de las acciones: si una acción cambia lo que
# produce con los mismos parámetros, se sube y los resultados anteriores
# quedan marcados como cambios sin ejecutar, nunca como actuales.
VERSION_ACCIONES = 2

# Presupuesto del almacén (propuesta de diseño aprobada): cada paso se
# guarda entero hasta 200.000 filas y 32 MiB; por encima, resumen con
# conteos exactos y muestra de 1.000 filas etiquetada. El proyecto guarda
# hasta 512 MiB con prioridad a las salidas, que siempre van enteras.
MAX_FILAS_PASO_COMPLETO = 200_000
MAX_BYTES_PASO_COMPLETO = 32 * 1024 * 1024
MAX_BYTES_PROYECTO = 512 * 1024 * 1024
FILAS_MUESTRA_ALMACEN = 1_000
# Muestra para preparar el flujo: primeras filas de cada fuente. El
# tamaño lo elige la persona entre estas opciones cerradas; el defecto
# es el de siempre, 1.000. La muestra nunca es el resultado oficial.
TAMANOS_MUESTRA_PREPARAR = (100, 500, 1_000, 5_000, 10_000)
FILAS_MUESTRA_PREPARAR = 1_000


def validar_tamano_muestra_preparar(valor: object) -> int:
    """Valida el tamaño de la muestra para preparar el flujo.

    Args:
        valor: tamaño pedido, tal cual llegó del transporte o del caso
            de uso.

    Returns:
        El tamaño, uno de ``TAMANOS_MUESTRA_PREPARAR``.

    Raises:
        ValueError: en lenguaje llano si no es uno de los tamaños
            admitidos (un booleano o un decimal tampoco valen).
    """
    if (
        isinstance(valor, bool)
        or not isinstance(valor, int)
        or valor not in TAMANOS_MUESTRA_PREPARAR
    ):
        raise ValueError("El tamaño de muestra debe ser 100, 500, 1.000, 5.000 o 10.000 filas.")
    return valor


def numero_es(valor: int) -> str:
    """Número con separador de miles en español: 10000 → «10.000».

    Args:
        valor: número entero a enseñar.

    Returns:
        Texto con punto como separador de miles.
    """
    return f"{valor:,}".replace(",", ".")


def etiqueta_muestra_preparar(tamano_muestra: int) -> str:
    """Etiqueta llana de la muestra para preparar, con su tamaño.

    Args:
        tamano_muestra: tamaño validado de la muestra.

    Returns:
        Texto como «◐ Muestra para preparar · primeras 1.000 filas de
        cada fuente», nunca solo un icono o un color.
    """
    return f"◐ Muestra para preparar · primeras {numero_es(tamano_muestra)} filas de cada fuente"


def _canonico(valor: object) -> object:
    """Valor en forma canónica JSON: dicts ordenados y números estables.

    Args:
        valor: parámetro tal cual llegó del lienzo.

    Returns:
        Equivalente JSON con claves ordenadas; los flotantes no finitos se
        representan como texto para que la huella no dependa de ``NaN``.
    """
    if isinstance(valor, dict):
        return {str(clave): _canonico(valor[clave]) for clave in sorted(valor, key=str)}
    if isinstance(valor, list | tuple):
        return [_canonico(elemento) for elemento in valor]
    if isinstance(valor, float) and not math.isfinite(valor):
        return {"numero_no_finito": str(valor)}
    return valor


def _huella_de(componentes: dict) -> str:
    """SHA-256 de los componentes canónicos de un paso.

    Args:
        componentes: piezas que identifican qué se ejecutaría.

    Returns:
        Huella hexadecimal.
    """
    texto = json.dumps(
        _canonico(componentes), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _depende_de_hoy(nodo: Nodo) -> bool:
    """Dice si un paso depende de la fecha de negocio de hoy.

    Hoy ninguna acción del catálogo depende de «hoy»; la costura queda
    preparada: un parámetro con el valor ``hoy`` (por ejemplo, un filtro
    futuro contra la fecha actual) mete la fecha en la huella.

    Args:
        nodo: nodo a comprobar.

    Returns:
        ``True`` si algún parámetro pide «hoy».
    """

    def busca(valor: object) -> bool:
        if isinstance(valor, str):
            return valor.strip().casefold() == "hoy"
        if isinstance(valor, dict):
            return any(busca(elemento) for elemento in valor.values())
        if isinstance(valor, list | tuple):
            return any(busca(elemento) for elemento in valor)
        return False

    return busca(dict(nodo.parametros))


def componentes_y_huellas(
    nodos: list[Nodo],
    conexiones: list[Conexion],
    fuentes: dict[str, Fuente],
    cargas: dict[str, Carga | None],
    fecha_negocio: date,
) -> dict[str, tuple[dict, str]]:
    """Componentes y huella encadenada de cada nodo del lienzo.

    Args:
        nodos: nodos del lienzo.
        conexiones: conexiones del lienzo.
        fuentes: fuente por id.
        cargas: carga vigente por id de fuente (``None`` si nunca cargó).
        fecha_negocio: fecha de hoy en Europe/Madrid, para los pasos que
            dependan de «hoy».

    Returns:
        Dict nodo_id → (componentes, huella). Los componentes guardan lo
        justo para explicar en llano por qué un resultado quedó antiguo:
        carga de cada origen, acción, parámetros y huellas de entrada.
        Posición y nombre quedan fuera a propósito.
    """
    por_id = {nodo.id: nodo for nodo in nodos}
    entradas: dict[str, list[Conexion]] = {}
    for conexion in conexiones:
        if conexion.salida.startswith("entrada_") or conexion.salida == "salida_caja":
            continue
        entradas.setdefault(conexion.destino_id, []).append(conexion)
    calculado: dict[str, tuple[dict, str]] = {}

    def resolver(nodo_id: str, vistos: frozenset[str]) -> tuple[dict, str]:
        if nodo_id in calculado:
            return calculado[nodo_id]
        nodo = por_id[nodo_id]
        if nodo.tipo == "fuente":
            fuente = fuentes.get(nodo.fuente_id or "")
            carga = cargas.get(nodo.fuente_id or "")
            componentes: dict = {
                "tipo": "fuente",
                "fuente_id": nodo.fuente_id,
                "fuente_nombre": fuente.nombre if fuente else nodo.nombre,
                "carga_id": carga.id if carga else None,
                "huella_contenido": fuente.huella_sha256 if fuente else None,
                "columnas": (
                    [[columna.nombre, columna.tipo] for columna in fuente.columnas]
                    if fuente
                    else []
                ),
                "num_filas": carga.num_filas if carga else 0,
            }
        else:
            lista_entradas = []
            for conexion in sorted(entradas.get(nodo_id, []), key=lambda enlace: enlace.puerto):
                if conexion.origen_id in por_id and conexion.origen_id not in vistos:
                    _componentes_origen, huella_origen = resolver(
                        conexion.origen_id, vistos | {nodo_id}
                    )
                else:
                    huella_origen = "sin-origen"
                lista_entradas.append(
                    {
                        "puerto": conexion.puerto,
                        "salida": conexion.salida,
                        "huella": huella_origen,
                    }
                )
            parametros = dict(nodo.parametros)
            if nodo.tipo == "repetir":
                # Recoger o redimensionar la caja es presentación: no
                # invalida el resultado. Su definición de dentro sí.
                parametros = {clave: parametros.get(clave) for clave in ("columna", "entradas")}
            componentes = {
                "tipo": nodo.tipo,
                "accion": nodo.accion,
                "version_acciones": VERSION_ACCIONES,
                "parametros": parametros,
                "entradas": lista_entradas,
            }
            if nodo.tipo == "repetir":
                hijos = [hijo for hijo in nodos if hijo.padre_id == nodo.id]
                nombre_hijo = {hijo.id: hijo.nombre for hijo in hijos}
                componentes["dentro"] = {
                    "pasos": [
                        {
                            "nombre": hijo.nombre,
                            "accion": hijo.accion,
                            "parametros": dict(hijo.parametros),
                        }
                        for hijo in hijos
                    ],
                    "conexiones": [
                        {
                            "origen": nombre_hijo.get(conexion.origen_id, "caja"),
                            "destino": nombre_hijo.get(conexion.destino_id, "caja"),
                            "salida": conexion.salida,
                            "puerto": conexion.puerto,
                        }
                        for conexion in conexiones
                        if conexion.origen_id in nombre_hijo or conexion.destino_id in nombre_hijo
                    ],
                }
            if _depende_de_hoy(nodo) or (
                nodo.tipo == "repetir"
                and any(_depende_de_hoy(hijo) for hijo in nodos if hijo.padre_id == nodo.id)
            ):
                componentes["fecha_negocio"] = fecha_negocio.isoformat()
        huella = _huella_de(componentes)
        calculado[nodo_id] = (componentes, huella)
        return calculado[nodo_id]

    for nodo in nodos:
        resolver(nodo.id, frozenset())
    return calculado


def motivo_cambio(componentes_guardados: dict, componentes_actuales: dict) -> str:
    """Explica en llano por qué un resultado guardado quedó antiguo.

    Args:
        componentes_guardados: piezas de la huella del resultado guardado.
        componentes_actuales: piezas de la huella de hoy.

    Returns:
        Frase breve: la fuente cambió, cambió el día o cambió un paso.
    """
    if componentes_actuales.get("tipo") == "fuente":
        nombre = componentes_actuales.get("fuente_nombre") or "la fuente"
        return f"la fuente «{nombre}» cambió desde la última ejecución"
    if componentes_guardados.get("fecha_negocio") != componentes_actuales.get("fecha_negocio"):
        return "cambió el día desde la última ejecución"
    if (
        componentes_guardados.get("accion") != componentes_actuales.get("accion")
        or componentes_guardados.get("parametros") != componentes_actuales.get("parametros")
        or componentes_guardados.get("version_acciones")
        != componentes_actuales.get("version_acciones")
    ):
        return "cambió este paso desde la última ejecución"
    return "cambió un paso anterior o una fuente desde la última ejecución"


def tamano_serializado(filas: list[dict], filas_error: list[dict]) -> int:
    """Bytes que ocupan unas filas serializadas a JSON UTF-8.

    Args:
        filas: filas buenas como dicts.
        filas_error: filas de error como dicts con fila, columnas malas
            y motivo.

    Returns:
        Tamaño en bytes del JSON compacto de ambas listas.
    """
    # Una sola pasada del codificador C sobre cada lista: fila a fila
    # en Python costaba segundos con 100.000 filas (0.9.8). El tamaño
    # es el mismo salvo los corchetes y comas de la lista.
    total = 0
    for lista in (filas, filas_error):
        if lista:
            total += len(
                json.dumps(lista, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            )
    return total
