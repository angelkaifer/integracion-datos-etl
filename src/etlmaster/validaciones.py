"""Validaciones centralizadas: cada función comprueba y devuelve el valor.

Una sola vez aquí; las propiedades de las clases delegan en estas funciones.
"""

import math
import re
from collections.abc import Callable, Iterable
from datetime import datetime

# Caracteres que ningún texto guardado puede llevar tal cual: el
# nulo (la base de datos lo rechaza), los demás controles salvo
# tabulador y saltos de línea (rompen al releer CSV/XML y en los
# registros) y los surrogates sueltos (no se pueden guardar en
# UTF-8: un JSON artesanal los trae escapados, p. ej. «\ud800»,
# aunque ningún texto real los lleva; un par válido en el JSON ya
# llega combinado en su carácter, emoji incluido, y pasa).
# Controles es todo Cc: C0, DEL y también C1 (U+0080–U+009F,
# corrección P-3: se colaban en importación y datos y el aviso
# perdía el campo y la salida).
# Decisión P-3 sobre los Cf de suplantación visual: se rechazan
# igual, en nombres/elecciones y en datos, los de dirección
# bidi (U+202A–U+202E y U+2066–U+2069: invierten o reordenan lo
# que se lee, un nombre puede parecer otro en pantalla, en el
# aviso y en el historial), el BOM U+FEFF en cualquier posición
# del campo (el BOM de un archivo lo quita el decodificador
# antes de llegar aquí; dentro de un valor solo es un invisible
# que hace dos nombres iguales a la vista y distintos al
# guardar) y el guion suave U+00AD (invisible salvo al partir
# línea: misma suplantación, y el guion que se ve se escribe
# «-»). Ningún texto legítimo los necesita: el hebreo o el árabe
# se ordenan solos sin controles bidi explícitos. No se tocan
# ZWJ/ZWNJ (U+200D/U+200C: emoji compuestos y idiomas que los
# exigen), las marcas LRM/RLM ni ningún otro unicode legítimo.
_PATRON_TEXTO_NO_SANO = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff"
    "\u00ad\u202a-\u202e\u2066-\u2069\ufeff]")


class TextoNoSanoError(ValueError):
    """Un texto de fuera trae caracteres que no se pueden guardar.

    Surrogate suelto, carácter nulo, de control (C0, DEL o C1) o
    de formato que suplanta a la vista (bidi, BOM, guion suave)
    en algún campo de lo que entra (un ``.etlmaster``, el cuerpo
    JSON de la API, las opciones de una subida, un manifiesto):
    se rechaza entero
    antes de tocar nada, nunca se sanea en silencio cambiando un
    nombre o una elección. ``ruta`` nombra el campo tal cual se
    puede enseñar (``fuentes[0].detalle.opciones_lectura.hoja_excel``),
    ya sin el carácter malo dentro, para que quien llama componga
    el aviso en llano con su salida; ``es_clave`` dice si el texto
    malo es el nombre del campo y no su valor.
    """

    def __init__(self, ruta: str, es_clave: bool = False) -> None:
        super().__init__(
            f"el campo «{ruta}» trae caracteres que no se pueden guardar")
        self.ruta = ruta
        self.es_clave = es_clave


def texto_sano(valor: str) -> bool:
    """True si el texto se puede guardar y mostrar sin romperse.

    Sin carácter nulo ni demás controles (todo Cc, C1 incluido,
    salvo tabulador y saltos de línea), sin surrogates sueltos y
    sin los Cf que suplantan a la vista (bidi, BOM, guion suave;
    decisión y motivo junto al patrón). Tildes, eñes, emoji
    —también compuestos con ZWJ—, CJK y texto RTL son texto sano
    y pasan tal cual.
    """
    return _PATRON_TEXTO_NO_SANO.search(valor) is None


def _ruta_mostrable(ruta: str) -> str:
    """Ruta de campo enseñable: sin el carácter malo dentro.

    También sin bidi/BOM/guion suave: el aviso que nombra el campo
    no puede leerse al revés ni esconder el carácter que lo tumbó.
    """
    limpia = _PATRON_TEXTO_NO_SANO.sub("�", ruta)
    return limpia if len(limpia) <= 160 else limpia[:157] + "…"


def validar_texto_sano_profundo(valor: object) -> object:
    """Exige texto sano en todo lo que entra, claves incluidas.

    Recorre dicts, listas y tuplas en orden de llegada y falla en
    el primer texto malo, antes de que quien llama construya o
    guarde nada: el rechazo es entero y atómico, sin sanear en
    silencio ningún nombre ni elección. Lo que no es texto ni
    contenedor (números, booleanos, ``None``) no se toca.

    Args:
        valor: lo leído de fuera (JSON ya parseado, por ejemplo).

    Returns:
        El mismo valor, sin tocar, si todo su texto es sano.

    Raises:
        TextoNoSanoError: con la ruta del primer campo malo.
    """
    # Iterativo y con visitados: un YAML con referencias internas
    # puede traer el mismo contenedor dos veces (o en ciclo) y no
    # debe colgar la comprobación.
    pila: list[tuple[object, str, bool]] = [(valor, "", False)]
    visitados: set[int] = set()
    while pila:
        actual, ruta, es_clave = pila.pop()
        if isinstance(actual, str):
            if not texto_sano(actual):
                raise TextoNoSanoError(
                    _ruta_mostrable(ruta) or "el texto", es_clave=es_clave)
        elif isinstance(actual, dict):
            if id(actual) in visitados:
                continue
            visitados.add(id(actual))
            hijos = []
            for clave, hijo in actual.items():
                if isinstance(clave, str):
                    if clave.isidentifier():
                        ruta_hijo = f"{ruta}.{clave}" if ruta else clave
                    else:
                        ruta_hijo = f"{ruta}[«{clave}»]" if ruta else f"«{clave}»"
                    # La clave se comprueba en su sitio del orden,
                    # antes que su valor y que los campos siguientes.
                    hijos.append((clave, ruta_hijo, True))
                else:
                    ruta_hijo = ruta
                hijos.append((hijo, ruta_hijo, False))
            pila.extend(reversed(hijos))
        elif isinstance(actual, (list, tuple)):
            if id(actual) in visitados:
                continue
            visitados.add(id(actual))
            pila.extend(
                (hijo, f"{ruta}[{indice}]", False)
                for indice, hijo in reversed(list(enumerate(actual))))
    return valor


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
