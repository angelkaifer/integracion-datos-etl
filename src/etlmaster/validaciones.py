"""Validaciones centralizadas: cada función comprueba y devuelve el valor.

Una sola vez aquí; las propiedades de las clases delegan en estas funciones.
"""

import math
from collections.abc import Callable, Iterable
from datetime import datetime


def _is_str(valor: object, campo: str) -> str:
    """Comprueba que el valor es texto.

    Args:
        valor: valor recibido.
        campo: nombre del campo para el mensaje de error.

    Returns:
        El mismo texto.

    Raises:
        TypeError: si el valor no es un texto.
    """
    if not isinstance(valor, str):
        raise TypeError(f"«{campo}» debe ser un texto; se ha recibido {type(valor).__name__}.")
    return valor


def validar_texto(
    valor: object,
    campo: str,
    *,
    permitir_vacio: bool = False,
    recortar: bool = True,
    maximo: int | None = None,
) -> str:
    """Valida un texto obligatorio.

    Args:
        valor: valor recibido.
        campo: nombre del campo para el mensaje de error.
        permitir_vacio: si se acepta el texto vacío.
        recortar: si se quitan los espacios de los extremos antes de devolver.
        maximo: longitud máxima admitida, si la hay.

    Returns:
        El texto (recortado si se pidió).

    Raises:
        TypeError: si el valor no es un texto.
        ValueError: si está vacío y no se permite, o supera el máximo.
    """
    texto = _is_str(valor, campo)
    if recortar:
        texto = texto.strip()
    if not permitir_vacio and not texto.strip():
        raise ValueError(f"«{campo}» no puede estar vacío.")
    if maximo is not None and len(texto) > maximo:
        raise ValueError(f"«{campo}» no puede superar {maximo} caracteres.")
    return texto


def validar_texto_opcional(valor: object, campo: str) -> str | None:
    """Valida un texto que puede faltar.

    Args:
        valor: valor recibido; ``None`` significa que no hay texto.
        campo: nombre del campo para el mensaje de error.

    Returns:
        El texto recortado, o ``None`` si no había valor.

    Raises:
        TypeError: si el valor no es un texto ni ``None``.
        ValueError: si el texto está vacío (usa ``None`` para «sin valor»).
    """
    if valor is None:
        return None
    return validar_texto(valor, campo)


def validar_entero(
    valor: object,
    campo: str,
    *,
    minimo: int | None = None,
    maximo: int | None = None,
) -> int:
    """Valida un número entero (un booleano no cuenta como entero).

    Args:
        valor: valor recibido.
        campo: nombre del campo para el mensaje de error.
        minimo: valor mínimo admitido, si lo hay.
        maximo: valor máximo admitido, si lo hay.

    Returns:
        El entero.

    Raises:
        TypeError: si el valor no es un entero.
        ValueError: si queda fuera del rango admitido.
    """
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise TypeError(
            f"«{campo}» debe ser un número entero; se ha recibido {type(valor).__name__}."
        )
    if minimo is not None and valor < minimo:
        raise ValueError(f"«{campo}» debe ser como mínimo {minimo}; es {valor}.")
    if maximo is not None and valor > maximo:
        raise ValueError(f"«{campo}» debe ser como máximo {maximo}; es {valor}.")
    return valor


def validar_decimal(valor: object, campo: str) -> float:
    """Valida un número (entero o decimal) y lo devuelve como decimal.

    Args:
        valor: valor recibido.
        campo: nombre del campo para el mensaje de error.

    Returns:
        El número como ``float``.

    Raises:
        TypeError: si el valor no es un número.
        ValueError: si es infinito o NaN (una coordenada así se
            guardaba como NULL o salía como JSON inválido al navegador).
    """
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        raise TypeError(f"«{campo}» debe ser un número; se ha recibido {type(valor).__name__}.")
    try:
        numero = float(valor)
    except OverflowError:
        # Un entero de cientos de dígitos no cabe en un decimal:
        # error en llano, no un OverflowError técnico.
        raise ValueError(
            f"«{campo}» debe ser un número finito y usable; el recibido es demasiado grande."
        ) from None
    if not math.isfinite(numero):
        raise ValueError(f"«{campo}» debe ser un número finito; se ha recibido {valor}.")
    return numero


def validar_booleano(valor: object, campo: str) -> bool:
    """Valida un valor de sí/no.

    Args:
        valor: valor recibido.
        campo: nombre del campo para el mensaje de error.

    Returns:
        El booleano.

    Raises:
        TypeError: si el valor no es un booleano.
    """
    if not isinstance(valor, bool):
        raise TypeError(f"«{campo}» debe ser sí o no; se ha recibido {type(valor).__name__}.")
    return valor


def validar_en_opciones(valor: object, campo: str, opciones: Iterable[str]) -> str:
    """Valida que un texto es una de las opciones cerradas.

    Args:
        valor: valor recibido.
        campo: nombre del campo para el mensaje de error.
        opciones: valores admitidos.

    Returns:
        La opción elegida.

    Raises:
        TypeError: si el valor no es un texto.
        ValueError: si no está entre las opciones.
    """
    texto = _is_str(valor, campo)
    admitidas = tuple(opciones)
    if texto not in admitidas:
        lista = ", ".join(f"«{opcion}»" for opcion in admitidas)
        raise ValueError(f"«{campo}» debe ser una de estas opciones: {lista}.")
    return texto


def validar_opcional[T](
    valor: object, campo: str, validador: Callable[[object, str], T]
) -> T | None:
    """Valida un valor que puede faltar con el validador indicado.

    Args:
        valor: valor recibido; ``None`` significa que no hay valor.
        campo: nombre del campo para el mensaje de error.
        validador: función de validación a aplicar si hay valor.

    Returns:
        El valor validado, o ``None`` si no había valor.

    Raises:
        TypeError: si el validador rechaza el tipo.
        ValueError: si el validador rechaza el valor.
    """
    if valor is None:
        return None
    return validador(valor, campo)


def validar_fecha_hora(valor: object, campo: str) -> datetime:
    """Valida una marca de tiempo con zona horaria (nunca ingenua).

    Args:
        valor: valor recibido.
        campo: nombre del campo para el mensaje de error.

    Returns:
        La marca de tiempo tal cual.

    Raises:
        TypeError: si el valor no es una fecha con hora.
        ValueError: si no lleva zona horaria.
    """
    if not isinstance(valor, datetime):
        raise TypeError(
            f"«{campo}» debe ser una fecha con hora; se ha recibido {type(valor).__name__}."
        )
    if valor.tzinfo is None or valor.utcoffset() is None:
        raise ValueError(f"«{campo}» debe llevar zona horaria (se guarda en UTC).")
    return valor


def validar_diccionario(valor: object, campo: str) -> dict:
    """Valida un diccionario y devuelve una copia.

    Args:
        valor: valor recibido.
        campo: nombre del campo para el mensaje de error.

    Returns:
        Una copia del diccionario.

    Raises:
        TypeError: si el valor no es un diccionario.
    """
    if not isinstance(valor, dict):
        raise TypeError(
            f"«{campo}» debe ser un conjunto de valores con nombre; se ha "
            f"recibido {type(valor).__name__}."
        )
    return dict(valor)


def validar_tupla[T](
    valor: object,
    campo: str,
    *,
    tipo_elemento: type[T] | None = None,
    minimo: int = 0,
    maximo: int | None = None,
) -> tuple[T, ...]:
    """Valida una colección y la devuelve como tupla (copia inmutable).

    Args:
        valor: valor recibido (lista o tupla).
        campo: nombre del campo para el mensaje de error.
        tipo_elemento: tipo que debe tener cada elemento, si se exige.
        minimo: número mínimo de elementos.
        maximo: número máximo de elementos, si lo hay.

    Returns:
        La tupla con los elementos.

    Raises:
        TypeError: si no es una colección o un elemento no es del tipo exigido.
        ValueError: si el número de elementos queda fuera de rango.
    """
    if isinstance(valor, str) or not isinstance(valor, list | tuple):
        raise TypeError(f"«{campo}» debe ser una lista; se ha recibido {type(valor).__name__}.")
    elementos = tuple(valor)
    if tipo_elemento is not None:
        for elemento in elementos:
            if not isinstance(elemento, tipo_elemento):
                raise TypeError(
                    f"Cada elemento de «{campo}» debe ser "
                    f"{tipo_elemento.__name__}; se ha recibido "
                    f"{type(elemento).__name__}."
                )
    if len(elementos) < minimo:
        raise ValueError(
            f"«{campo}» debe tener al menos {minimo} "
            + ("elemento." if minimo == 1 else "elementos.")
        )
    if maximo is not None and len(elementos) > maximo:
        raise ValueError(
            f"«{campo}» debe tener como máximo {maximo} "
            + ("elemento." if maximo == 1 else "elementos.")
        )
    return elementos
