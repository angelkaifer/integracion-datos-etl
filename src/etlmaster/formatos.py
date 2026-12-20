"""Lectura y escritura de archivos en bruto en todos los formatos admitidos.

Entrada: CSV, TSV, texto delimitado (.txt), ancho fijo (.dat y .txt sin
separador, definiendo columnas), JSON (lista de objetos u objeto con una
lista dentro), JSONL/NDJSON, XML, Excel (.xlsx, .xlsm y .xls antiguo),
ODS, YAML, HTML con tablas, Avro, BC3 de construcción (FIEBDC-3),
EIAC de seguros (XML), SEPA bancario (XML pain.001/pain.008/
camt.053), SQLite arrastrado, ZIP con archivos de datos,
Parquet/Feather/ORC con el extra opcional «parquet» y los formatos de
texto comprimidos en .gz. Salida: CSV, XLSX, ODS, JSON, XML, TSV,
JSONL, YAML, HTML, SQLite, Avro y Parquet/Feather/ORC con el extra.

La llegada es en bruto: ``leer_archivo`` devuelve las filas tal cual vienen,
sin limpiar, convertir ni rechazar valores («NO ES UN NÚMERO», una fecha
imposible o un email roto llegan tal cual; corregirlos es trabajo del
lienzo). Solo un archivo corrupto o no admitido es error de fuente, con un
``ValueError`` en lenguaje llano.

La escritura convierte una ``Tabla`` del dominio a bytes descargables sin
limpiar nada: None sale vacío (``null`` en JSON) y los booleanos salen como
«sí»/«no» (``true``/``false`` en JSON). Un importe guardado como texto
«20.00» sale «20.00» en los formatos máquina; en el CSV español sale
«20,00» con separador punto y coma, como guarda Excel en español. Si el
valor ya es un número (20.0), sale como número y los ceros finales no
existen que conservar. La copia de informe en PDF va aparte
(``escribir_pdf``), con el origen de las cifras.
"""

import csv
import gzip
import html as html_modulo
import io
import json
import math
import re
import sqlite3
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from html.parser import HTMLParser
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import UUID

from etlmaster.validaciones import (
    TextoNoSanoError,
    texto_sano,
    validar_texto_sano_profundo,
)

if TYPE_CHECKING:
    from etlmaster.dominio import Tabla

# Valor de celda tal cual llegó (mismo criterio que el dominio).
Valor = str | int | float | bool | None

# Topes contra archivos desbocados, antes de materializar donde se puede:
# filas y columnas como siempre, y bytes descomprimidos (gz, zip, ODS,
# XLSX/XLSM) con un máximo holgado sobre el de subida (100 MB por defecto).
MAX_FILAS = 2_000_000
MAX_COLUMNAS = 1000
MAX_BYTES_DESCOMPRIMIDOS = 200 * 1024 * 1024
MAX_ENTRADAS_ZIP = 1000
# Una entrada que descomprime más de 100 veces su tamaño y pasa de 10 MB
# es una bomba de descompresión, no un archivo de datos.
_RATIO_BOMBA = 100
_BYTES_BOMBA = 10 * 1024 * 1024

# Extensiones que cuentan como archivo de datos (también dentro de un ZIP).
EXTENSIONES_DATOS = frozenset(
    {
        ".csv",
        ".tsv",
        ".txt",
        ".dat",
        ".json",
        ".jsonl",
        ".ndjson",
        ".xml",
        ".xlsx",
        ".xlsm",
        ".xls",
        ".ods",
        ".yaml",
        ".yml",
        ".html",
        ".htm",
        ".avro",
        ".sqlite",
        ".db",
        ".sqlite3",
        ".parquet",
        ".feather",
        ".arrow",
        ".orc",
        ".bc3",
        ".eiac",
        ".sepa",
        ".gz",
    }
)
# Formatos de texto que pueden venir comprimidos en .gz.
_EXTENSIONES_TEXTO_GZ = frozenset(
    {
        ".csv",
        ".tsv",
        ".txt",
        ".dat",
        ".json",
        ".jsonl",
        ".ndjson",
        ".xml",
        ".yaml",
        ".yml",
        ".html",
        ".htm",
        ".bc3",
        ".eiac",
        ".sepa",
    }
)

_FORMATOS_ADMITIDOS = (
    "CSV, TSV, texto delimitado (.txt), ancho fijo (.dat), JSON, "
    "JSONL/NDJSON, XML, Excel (.xlsx, .xlsm y .xls), ODS, YAML, HTML con "
    "tablas, Avro, BC3 de construcción (.bc3), EIAC de seguros (.eiac), "
    "SEPA bancario (.xml o .sepa), "
    "SQLite (.sqlite, .db o .sqlite3), un ZIP con archivos "
    "de datos, Parquet/Feather/ORC (con el extra «parquet») y los formatos "
    "de texto comprimidos en .gz"
)


class EleccionNecesariaError(ValueError):
    """El archivo trae varias tablas posibles y hay que elegir una.

    No es un archivo corrupto: la interfaz enseña las opciones y vuelve a
    subir el mismo archivo con ``opciones`` (``archivo_zip``,
    ``tabla_sqlite``, ``clave_json``, ``separador_csv`` o
    ``columnas_ancho_fijo``). El
    atributo ``eleccion`` lleva el contrato con la interfaz:
    ``{"tipo": ..., "titulo": str, "opciones": [str, ...]}`` y, para
    ancho fijo, además ``"lineas"`` con las primeras líneas del archivo.
    """

    def __init__(self, mensaje: str, eleccion: dict) -> None:
        super().__init__(mensaje)
        self.eleccion = eleccion


class EleccionGuardadaAusenteError(ValueError):
    """Lo elegido al cargar ya no está en el archivo renovado.

    La hoja, tabla, lista o archivo de dentro del ZIP que la persona
    eligió al cargar ha desaparecido o se ha renombrado. No es un
    archivo corrupto ni un fallo transitorio: en la pasada desatendida
    no se importa otra cosa en su lugar en silencio (D4, hoja
    eliminada) y no se reintenta como si estuviera a medio guardar.
    El texto ya viene en llano del lector de cada formato.
    """


class EleccionInvalidaError(ValueError):
    """La elección de lectura en sí no vale, antes de mirar el archivo.

    Separador que no es ningún candidato, columnas de ancho fijo
    solapadas, duplicadas o fuera de rango, hoja, lista, archivo o
    tabla con un texto que ninguna elección real puede producir
    (detalle importado o corrupto en la base, o una opción inválida
    en carga manual). Hermano de ``EleccionGuardadaAusenteError``:
    no es un archivo corrupto ni a medio guardar, así que la pasada
    desatendida no reintenta ni descarta el valor en silencio para
    adivinar otra cosa; avisa de qué elección guardada no vale y de
    que se arregla volviendo a cargar eligiendo de nuevo. El texto
    es el motivo en llano, sin el prefijo del archivo: quien llama
    añade la fuente y la salida que toca en su contexto.
    """


# Elecciones de lectura que una persona puede hacer al cargar y que
# la fuente guarda para releer el archivo renovado igual (ruta
# vigilada): hoja de Excel/ODS, separador CSV, lista JSON/YAML,
# archivo de dentro del ZIP, tabla SQLite y columnas de ancho fijo.
# No hay opción de codificación ni de fila de cabecera: se detectan
# igual en cada lectura. HTML no ofrece elección (tabla mayor
# avisada), así que no hay nada que guardar de él.
OPCIONES_LECTURA_TEXTO = (
    "hoja_excel", "separador_csv", "clave_json", "archivo_zip",
    "tabla_sqlite",
)

# Nombre llano de cada separador candidato, para pedir elección sin
# enseñar un tabulador invisible como opción. Es también el dominio
# entero de ``separador_csv``: el separador tal cual o su nombre
# llano, nada más (ver ``validar_opciones_lectura``).
_NOMBRE_SEPARADOR = {
    ",": "coma (,)",
    ";": "punto y coma (;)",
    "\t": "tabulador",
    "|": "barra vertical (|)",
}

# Topes de cordura de una elección de texto guardada: holgados sobre
# cualquier elección real (una hoja de Excel llega a 31 caracteres,
# una de Sheets a 100) y solo cortan el detalle importado o corrupto
# con un texto desbocado que ninguna elección real produce.
_MAX_HOJA = 255
_MAX_TEXTO_ELECCION = 4096
_MAX_NOMBRE_COLUMNA_ANCHO = 255
_MAX_POSICION_ANCHO = 100_000

# Cómo se nombra cada elección en llano en el aviso de que no vale.
_NOMBRE_ELECCION = {
    "hoja_excel": "la hoja elegida",
    "clave_json": "la lista elegida",
    "archivo_zip": "el archivo de dentro del ZIP elegido",
    "tabla_sqlite": "la tabla elegida",
}


def _mostrar_eleccion(valor: Any) -> str:
    """Valor de una elección para el aviso, corto y sin controles.

    Un detalle corrupto puede traer miles de caracteres o saltos de
    línea: el aviso nombra el valor sin volcarlo entero ni romper
    el texto del historial.
    """
    texto = valor if isinstance(valor, str) else repr(valor)
    texto = "".join(
        caracter if caracter.isprintable() else "�" for caracter in texto)
    if len(texto) > 80:
        texto = texto[:77] + "…"
    return texto


def _texto_eleccion_sano(valor: str) -> bool:
    """True si el texto puede guardarse y mostrarse sin romperse.

    Texto sano (``validaciones.texto_sano``): sin carácter nulo ni
    demás controles (C1 incluido), sin surrogates sueltos ni Cf de
    suplantación visual (bidi, BOM, guion suave), que ninguna hoja,
    lista, archivo o tabla real lleva.
    """
    return texto_sano(valor)


def _validar_texto_eleccion(clave: str, valor: Any) -> str:
    """Valida una elección de texto contra el dominio del lector.

    La clave JSON vacía sí vale: una lista puede vivir bajo la clave
    «» de verdad y elegirla es una elección real que el lector
    honra. Hoja, archivo del ZIP y tabla vacíos no nombran nada que
    exista. El archivo del ZIP además es una ruta de dentro del ZIP:
    absoluta, con «..» o con barras invertidas no puede salir de
    ninguna elección real (la interfaz ofrece las rutas de dentro,
    con «/») y no se lee fuera del ZIP por ella.
    """
    nombre = _NOMBRE_ELECCION[clave]
    if not isinstance(valor, str):
        raise EleccionInvalidaError(
            f"{nombre} no vale: consta como "
            f"«{_mostrar_eleccion(valor)}» y debe ser el nombre tal "
            "cual, en texto.")
    tope = _MAX_HOJA if clave == "hoja_excel" else _MAX_TEXTO_ELECCION
    if len(valor) > tope:
        raise EleccionInvalidaError(
            f"{nombre} no vale: el nombre guardado es demasiado "
            f"largo (más de {tope} caracteres) para ser una elección "
            "real.")
    if not _texto_eleccion_sano(valor):
        raise EleccionInvalidaError(
            f"{nombre} «{_mostrar_eleccion(valor)}» no vale: lleva "
            "caracteres que ningún nombre real lleva.")
    if clave != "clave_json" and not valor:
        raise EleccionInvalidaError(
            f"{nombre} no vale: consta vacía y no nombra nada.")
    if clave == "archivo_zip" and (
        valor.startswith(("/", "\\"))
        or re.match(r"[A-Za-z]:", valor)
        or ".." in re.split(r"[/\\]", valor)
        or "\\" in valor
    ):
        raise EleccionInvalidaError(
            f"{nombre} «{_mostrar_eleccion(valor)}» no vale: debe "
            "ser la ruta de un archivo de dentro del ZIP, sin salir "
            "de él.")
    return valor


def _validar_columnas_ancho_fijo(valor: Any) -> list:
    """Valida la definición de ancho fijo entera, como el lector.

    Lista de 1 a 1000 columnas (``MAX_COLUMNAS``) con nombre único
    no vacío y posiciones enteras 1 ≤ desde ≤ hasta ≤ 100000, sin
    solapes. El orden de la definición es el orden de salida y
    puede no ser el de las posiciones: eso es una elección real y
    se honra tal cual; el solape se comprueba ordenando por
    posición, igual que al leer.
    """
    if not isinstance(valor, list) or not valor:
        raise EleccionInvalidaError(
            "la definición de columnas de ancho fijo no vale: debe "
            "ser una lista de columnas con nombre, desde y hasta, "
            "con al menos una columna.")
    if len(valor) > MAX_COLUMNAS:
        raise EleccionInvalidaError(
            "la definición de columnas de ancho fijo no vale: trae "
            f"{len(valor)} columnas y el máximo es {MAX_COLUMNAS}.")
    definicion = []
    nombres_vistos: set[str] = set()
    for posicion, columna in enumerate(valor, start=1):
        if not isinstance(columna, dict):
            raise EleccionInvalidaError(
                f"la columna {posicion} de ancho fijo no vale: debe "
                "llevar nombre, desde y hasta.")
        nombre_columna = columna.get("nombre")
        desde, hasta = columna.get("desde"), columna.get("hasta")
        if (
            not isinstance(nombre_columna, str)
            or not nombre_columna.strip()
            or len(nombre_columna) > _MAX_NOMBRE_COLUMNA_ANCHO
            or not _texto_eleccion_sano(nombre_columna)
        ):
            raise EleccionInvalidaError(
                f"la columna {posicion} de ancho fijo no vale: "
                "necesita un nombre de verdad.")
        if nombre_columna in nombres_vistos:
            raise EleccionInvalidaError(
                "la definición de columnas de ancho fijo no vale: "
                f"hay dos columnas llamadas «{nombre_columna}» y "
                "cada una necesita su nombre.")
        if (
            isinstance(desde, bool) or isinstance(hasta, bool)
            or not isinstance(desde, int)
            or not isinstance(hasta, int)
            or desde < 1 or hasta < desde
            or hasta > _MAX_POSICION_ANCHO
        ):
            raise EleccionInvalidaError(
                "la definición de columnas de ancho fijo no vale: "
                f"las posiciones de «{nombre_columna}» no valen, "
                "«desde» y «hasta» deben ser números enteros con "
                f"1 ≤ desde ≤ hasta ≤ {_MAX_POSICION_ANCHO}.")
        nombres_vistos.add(nombre_columna)
        definicion.append(
            {"nombre": nombre_columna, "desde": desde, "hasta": hasta})
    ordenadas = sorted(definicion, key=lambda c: c["desde"])
    for anterior, siguiente in zip(ordenadas, ordenadas[1:], strict=False):
        if siguiente["desde"] <= anterior["hasta"]:
            raise EleccionInvalidaError(
                "la definición de columnas de ancho fijo no vale: "
                f"las columnas «{anterior['nombre']}» y "
                f"«{siguiente['nombre']}» se solapan "
                f"({anterior['desde']}–{anterior['hasta']} y "
                f"{siguiente['desde']}–{siguiente['hasta']}).")
    return definicion


def validar_opciones_lectura(opciones: Any) -> dict:
    """Elecciones de lectura válidas, o error llano de la que no vale.

    Dominio único de todas las opciones, el mismo que el lector
    honra al leer: separador entre los candidatos que el lector
    acepta (tal cual o su nombre llano), ancho fijo con rangos
    válidos sin solape ni duplicados ni pasar el tope, y hoja,
    lista, archivo del ZIP y tabla como texto sano con límites.

    Una clave conocida presente con un valor que no vale NO se
    descarta en silencio: descartarla dejaría a la pasada adivinar
    otra cosa (otro separador, otra hoja) o importar algo distinto
    de lo elegido sin decirlo. En su lugar sale
    ``EleccionInvalidaError`` con qué elección no vale y por qué,
    para que la pasada avise sin reintentar y la carga manual lo
    rechace en el acto, igual de llano. Solo se descartan las
    claves desconocidas (no son ninguna elección y no pueden
    mandar) y las conocidas a ``None`` (sin elección, como siempre
    las ha tratado el lector).

    Args:
        opciones: dict de elecciones tal cual llegó, ``None`` o
            cualquier cosa si el detalle venía corrupto.

    Returns:
        Dict nuevo solo con las elecciones conocidas y válidas;
        vacío si no había ninguna.

    Raises:
        EleccionInvalidaError: si una elección presente no vale.
    """
    if opciones is None:
        return {}
    if not isinstance(opciones, dict):
        raise EleccionInvalidaError(
            "las opciones de lectura guardadas no valen: no tienen "
            "la forma de una elección (hoja, separador, lista, "
            "archivo, tabla o columnas de ancho fijo).")
    limpias: dict = {}
    for clave in OPCIONES_LECTURA_TEXTO:
        if clave not in opciones or opciones[clave] is None:
            continue
        valor = opciones[clave]
        if clave == "separador_csv":
            if not isinstance(valor, str) or valor not in (
                *_NOMBRE_SEPARADOR, *_NOMBRE_SEPARADOR.values()
            ):
                raise EleccionInvalidaError(
                    "el separador elegido no vale: consta como "
                    f"«{_mostrar_eleccion(valor)}» y debe ser coma, "
                    "punto y coma, tabulador o barra vertical.")
            limpias[clave] = valor
        else:
            limpias[clave] = _validar_texto_eleccion(clave, valor)
    if "columnas_ancho_fijo" in opciones \
            and opciones["columnas_ancho_fijo"] is not None:
        limpias["columnas_ancho_fijo"] = _validar_columnas_ancho_fijo(
            opciones["columnas_ancho_fijo"])
    return limpias


def _error_lectura(nombre: str, motivo: str) -> ValueError:
    """Construye el error llano de fuente para un archivo ilegible.

    Args:
        nombre: nombre del archivo que se intentó leer.
        motivo: explicación breve en lenguaje llano.

    Returns:
        ValueError listo para mostrar a la persona usuaria.
    """
    return ValueError(f"No se ha podido leer el archivo «{nombre}»: {motivo}")


def _error_eleccion_ausente(
    nombre: str, motivo: str
) -> EleccionGuardadaAusenteError:
    """Como ``_error_lectura``, pero lo elegido ya no está (D4).

    Mismo texto llano de siempre para la carga con persona delante;
    el tipo distinto deja a la pasada desatendida distinguirlo de un
    archivo corrupto o a medio guardar: no reintenta ni importa otra
    hoja, tabla, lista o archivo en su lugar.
    """
    return EleccionGuardadaAusenteError(
        f"No se ha podido leer el archivo «{nombre}»: {motivo}")


def _decodificar_texto(nombre: str, contenido: bytes, que: str = "texto") -> str:
    """Decodifica un archivo de texto: UTF-8 (con o sin BOM) o UTF-16 con marca.

    Args:
        nombre: nombre del archivo, para los mensajes de error.
        contenido: bytes del archivo.
        que: nombre llano del formato («JSON», «YAML»…) para el error.

    Returns:
        El texto decodificado, sin tocar su contenido.

    Raises:
        ValueError: en llano si no es texto UTF-8/UTF-16 válido.
    """
    if contenido[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            return contenido.decode("utf-16")
        except UnicodeDecodeError:
            raise _error_lectura(
                nombre,
                f"no es un archivo de {que} válido. Guárdalo en UTF-8 y vuelve a subirlo.",
            ) from None
    try:
        return contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise _error_lectura(
            nombre,
            f"no es un archivo de {que} en UTF-8. Guárdalo en UTF-8 y vuelve a subirlo.",
        ) from None


def _decodificar_texto_heredado(
    nombre: str, contenido: bytes, que: str = "texto"
) -> tuple[str, str | None]:
    """Decodifica texto delimitado/HTML admitiendo el ANSI de Windows.

    Excel en español y muchos ERP guardan el CSV en Windows-1252
    («ANSI»): «Lucía;1.234,56 €» no es UTF-8 y se rechazaba entero,
    obligando a re-guardar a mano el archivo más común. Aquí se lee
    como cp1252 y se avisa; JSON/YAML siguen exigiendo UTF-8, que es
    lo que manda su formato. Un binario renombrado no cuela: si trae
    caracteres de control (NUL y demás) se rechaza como antes.

    Returns:
        Par (texto, aviso o None si ya venía en UTF-8/UTF-16).
    """
    # NUL y demás controles son UTF-8 «válido»: sin este corte, un
    # binario renombrado a .csv cargaba como texto con basura dentro.
    # UTF-16 con marca sí lleva NUL legítimos y queda fuera del corte.
    if contenido[:2] not in (b"\xff\xfe", b"\xfe\xff") and any(
        byte < 0x20 and byte not in (0x09, 0x0A, 0x0C, 0x0D) for byte in contenido
    ):
        raise _error_lectura(
            nombre,
            f"no es un archivo de {que} en UTF-8. Guárdalo en UTF-8 y vuelve a subirlo.",
        )
    try:
        return _decodificar_texto(nombre, contenido, que), None
    except ValueError:
        if contenido[:2] in (b"\xff\xfe", b"\xfe\xff"):
            raise
    if any(byte < 0x20 and byte not in (0x09, 0x0A, 0x0C, 0x0D) for byte in contenido):
        raise _error_lectura(
            nombre,
            f"no es un archivo de {que} en UTF-8. Guárdalo en UTF-8 y vuelve a subirlo.",
        )
    try:
        texto = contenido.decode("cp1252")
    except UnicodeDecodeError:
        raise _error_lectura(
            nombre,
            f"no es un archivo de {que} en UTF-8. Guárdalo en UTF-8 y vuelve a subirlo.",
        ) from None
    return texto, (
        "El archivo venía en la codificación antigua de Windows (ANSI, "
        "como guarda Excel en español sin pedir UTF-8) y se ha leído así, "
        "con sus acentos, eñes y euros. Si algún carácter sale raro, "
        "guárdalo en UTF-8 y vuelve a subirlo."
    )


def _texto_guardable(valor: object) -> bool:
    """True si todo el texto del valor es sano y se puede guardar.

    Sin surrogates sueltos (no caben en UTF-8), sin carácter nulo
    (la base de datos lo rechaza), sin demás controles (C1
    incluido) ni Cf de suplantación visual: el mismo texto sano
    que se exige a lo importado y a la API.
    """
    try:
        validar_texto_sano_profundo(valor)
    except TextoNoSanoError:
        return False
    return True


class _NumeroTexto(str):
    """Literal numérico que llega como texto (precisión/infinito/no-número).

    Lleva el motivo para contarlo solo si de verdad entra en lo cargado:
    contar al parsear contaba también las listas JSON/YAML no elegidas.
    """

    def __new__(cls, literal: str, motivo: str):
        objeto = super().__new__(cls, literal)
        objeto.motivo = motivo
        return objeto


def _contar(avisos_contador: dict | None, clave: str) -> None:
    """Suma uno a un contador de avisos, si quien llama lo lleva."""
    if avisos_contador is not None:
        avisos_contador[clave] = avisos_contador.get(clave, 0) + 1


def _binario_texto(crudo: bytes, avisos_contador: dict | None = None) -> str:
    """Binario como texto UTF-8 si lo es y si no en hexadecimal «0x…».

    Las dos salidas se cuentan: un binario que resulta ser texto llega
    como texto y hay que decirlo, porque en el archivo era binario y
    quien lo mire en la tabla no puede saberlo.
    """
    try:
        texto = crudo.decode("utf-8")
    except UnicodeDecodeError:
        _contar(avisos_contador, "binario")
        return "0x" + crudo.hex()
    _contar(avisos_contador, "binario_texto")
    return texto


def _es_vacio_centinela(valor: Any) -> bool:
    """True si es el vacío centinela de pandas (NaT/NA), no un dato.

    Pyarrow convierte el mínimo de un timestamp en NaT de pandas, que es
    subclase de ``datetime`` y llegaba como el texto «NaT» en la celda:
    un vacío disfrazado de fecha. Llega vacío y avisado.
    """
    return type(valor).__name__ in ("NaTType", "NAType")


def _texto_clave(clave: Any, avisos_contador: dict | None = None) -> str:
    """Nombre de columna desde una clave que no es texto, sin repr.

    ``str(b'hola')`` es «b'hola'», la representación de Python, no el
    dato: una clave binaria llega como su texto (o hexadecimal), una
    fecha como ISO y un conjunto/lista como texto JSON, igual que los
    valores anidados.
    """
    if isinstance(clave, _NumeroTexto):
        _contar(avisos_contador, clave.motivo)
        return str(clave)
    if isinstance(clave, str):
        return clave
    if isinstance(clave, (bytes, bytearray, memoryview)):
        return _binario_texto(bytes(clave), avisos_contador)
    if isinstance(clave, (datetime, date, time)) and not _es_vacio_centinela(clave):
        return clave.isoformat()
    if isinstance(clave, float) and not math.isfinite(clave):
        return "Infinity" if clave > 0 else "-Infinity" if clave < 0 else "NaN"
    if isinstance(clave, (list, tuple, set, frozenset, dict)):
        return json.dumps(
            _normalizar_anidado(clave, avisos_contador), ensure_ascii=False, allow_nan=False
        )
    return str(clave)


def _normalizar_anidado(valor: Any, avisos_contador: dict | None = None) -> Any:
    """Deja un valor anidado listo para JSON válido, sin perder nada.

    ``json.dumps(..., default=str)`` metía la representación de Python
    de un binario (``"b'\\\\xff'"``), entrecomillaba fechas y decimales
    y escribía ``Infinity``/``NaN``, que no es JSON válido. Aquí el
    binario llega como texto o hexadecimal «0x…» (contado), fecha,
    decimal y UUID como su texto, un conjunto como lista ordenada
    (contado: un conjunto no tiene orden ni repetidos), el infinito y
    el no-número como texto «Infinity»/«NaN» y las claves que no son
    texto como su texto, renombrando con «(2)» si dos claves se llaman
    igual al pasar a texto para que ninguna tape a la otra.
    """
    if isinstance(valor, _NumeroTexto):
        _contar(avisos_contador, valor.motivo)
        return str(valor)
    if valor is None or isinstance(valor, (str, bool, int)):
        return valor
    if isinstance(valor, float):
        if math.isfinite(valor):
            return valor
        _contar(avisos_contador, "no_finito")
        return "Infinity" if valor > 0 else "-Infinity" if valor < 0 else "NaN"
    if _es_vacio_centinela(valor):
        _contar(avisos_contador, "vacio_centinela")
        return None
    if isinstance(valor, (bytes, bytearray, memoryview)):
        return _binario_texto(bytes(valor), avisos_contador)
    if isinstance(valor, dict):
        claves = [_texto_clave(clave, avisos_contador) for clave in valor]
        avisos_renombre: list[str] = []
        unicas = _nombres_unicos(claves, avisos_renombre)
        if avisos_renombre and avisos_contador is not None:
            avisos_contador.setdefault("renombres", []).extend(avisos_renombre)
        return {
            unica: _normalizar_anidado(subvalor, avisos_contador)
            for unica, subvalor in zip(unicas, valor.values(), strict=True)
        }
    if isinstance(valor, (list, tuple)):
        return [_normalizar_anidado(subvalor, avisos_contador) for subvalor in valor]
    if isinstance(valor, (set, frozenset)):
        _contar(avisos_contador, "conjunto")
        normalizados = [_normalizar_anidado(subvalor, avisos_contador) for subvalor in valor]
        return sorted(normalizados, key=lambda v: (type(v).__name__, str(v)))
    # Fecha, duración, Decimal, UUID y cualquier otro escalar con texto
    # propio: el mismo criterio que una celda suelta.
    return _valor_celda(valor, avisos_contador)


def _valor_celda(valor: Any, avisos_contador: dict | None = None) -> Valor:
    """Deja un valor de cualquier formato como valor de celda en bruto.

    Escalar (texto, entero, decimal, sí/no, vacío) tal cual; infinito y
    no-número tal cual pero contados para avisar, porque en la tabla no
    se distinguen de una cifra. Fecha, hora y
    fecha-hora como texto ISO; una duración (``timedelta``, tipo duration
    de Arrow) como «H:MM» —«30:15» si pasa de un día, «-1:30» si es
    negativa y con segundos si los hay—, que es como la lee el tipo
    duración; un decimal exacto (``Decimal``) como texto sin perder
    precisión; un UUID como su texto, sin comillas; binario como texto si
    es UTF-8 válido y si no en
    hexadecimal con prefijo ``0x`` (las dos salidas se cuentan en
    ``avisos_contador`` para avisar); objeto, lista o conjunto anidados
    como texto JSON válido (también contado), sin representaciones de
    Python dentro.
    """
    if _es_vacio_centinela(valor):
        _contar(avisos_contador, "vacio_centinela")
        return None
    if isinstance(valor, _NumeroTexto):
        _contar(avisos_contador, valor.motivo)
        return str(valor)
    if isinstance(valor, float) and not math.isfinite(valor):
        _contar(avisos_contador, "no_finito")
        return "Infinity" if valor > 0 else "-Infinity" if valor < 0 else "NaN"
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    if isinstance(valor, (datetime, date, time)):
        return valor.isoformat()
    if isinstance(valor, timedelta):
        # Sin esto caía al JSON con default=str y llegaba «"7:30:00"»
        # entrecomillado (o «"1 day, 6:15:00"»), ilegible como duración.
        signo = "-" if valor < timedelta(0) else ""
        total_us = abs((valor.days * 86_400 + valor.seconds) * 1_000_000 + valor.microseconds)
        horas, resto_us = divmod(total_us, 3_600_000_000)
        minutos, resto_us = divmod(resto_us, 60_000_000)
        segundos, microsegundos = divmod(resto_us, 1_000_000)
        texto = f"{signo}{horas}:{minutos:02d}"
        if segundos or microsegundos:
            texto += f":{segundos:02d}"
            if microsegundos:
                texto += "." + f"{microsegundos:06d}".rstrip("0")
        return texto
    if isinstance(valor, (Decimal, UUID)):
        return str(valor)
    if isinstance(valor, (bytes, bytearray, memoryview)):
        return _binario_texto(bytes(valor), avisos_contador)
    _contar(avisos_contador, "anidado")
    return json.dumps(
        _normalizar_anidado(valor, avisos_contador), ensure_ascii=False, allow_nan=False
    )


def _filas_desde_objetos(
    datos: list[dict], avisos_contador: dict | None = None
) -> tuple[list[str], list[dict]]:
    """Columnas (unión de claves en orden) y filas desde una lista de objetos."""
    if len(datos) > MAX_FILAS:
        raise ValueError(
            "El archivo tiene más de 2.000.000 de filas, el máximo. "
            "Divídelo en partes y vuelve a subirlo. No se ha cargado nada."
        )
    claves = []
    vistas: set[str] = set()
    # Una clave binaria se cuenta una vez por clave distinta, no por
    # fila: el aviso habla de columnas, no de celdas.
    textos_clave: dict[tuple[str, Any], str] = {}

    def texto_de(clave: Any) -> str:
        try:
            marca = (type(clave).__name__, clave)
            hash(marca)
        except TypeError:
            return _texto_clave(clave, avisos_contador)
        if marca not in textos_clave:
            textos_clave[marca] = _texto_clave(clave, avisos_contador)
        return textos_clave[marca]

    for fila in datos:
        for clave in fila:
            texto_clave = texto_de(clave)
            if texto_clave not in vistas:
                vistas.add(texto_clave)
                claves.append(texto_clave)
                if len(claves) > MAX_COLUMNAS:
                    raise ValueError(
                        "El archivo tiene más de 1000 columnas distintas, el "
                        "máximo. Quita las que no necesites y vuelve a "
                        "subirlo. No se ha cargado nada."
                    )
    avisos_renombre: list[str] = []
    columnas = _nombres_unicos(list(claves), avisos_renombre)
    if avisos_renombre and avisos_contador is not None:
        avisos_contador.setdefault("renombres", []).extend(avisos_renombre)
    renombre = dict(zip(claves, columnas, strict=True))
    filas = []
    for fila in datos:
        por_clave: dict[str, Any] = {}
        for clave, valor in fila.items():
            texto_clave = texto_de(clave)
            if texto_clave in por_clave:
                # 1 y «1» en YAML son claves distintas pero la misma
                # columna: quedarse con una perdería la otra en silencio.
                raise ValueError(
                    f"Hay una clave repetida al pasar a columna "
                    f"(«{texto_clave}»): dos claves del archivo se llaman "
                    "igual como columna y una taparía a la otra. "
                    "Renombra una en el archivo y vuelve a subirlo. "
                    "No se ha cargado nada."
                )
            por_clave[texto_clave] = valor
        filas.append(
            {
                renombre[clave]: _valor_celda(por_clave.get(clave), avisos_contador)
                for clave in claves
            }
        )
    return columnas, filas


def _avisos_contador(avisos_contador: dict, avisos: list[str]) -> None:
    """Pasa los contadores de binarios/anidados a avisos en llano."""
    if avisos_contador.get("anidado"):
        cantidad = avisos_contador["anidado"]
        avisos.append(
            f"Hay {cantidad} {'valor' if cantidad == 1 else 'valores'} con objetos "
            "o listas dentro: han llegado como texto JSON en su celda."
        )
    for aviso in avisos_contador.get("renombres") or []:
        if aviso not in avisos:
            avisos.append(aviso)
    if avisos_contador.get("binario"):
        cantidad = avisos_contador["binario"]
        avisos.append(
            "Hay 1 valor binario que no es texto: ha llegado en "
            "hexadecimal (empieza por «0x») para no perderlo."
            if cantidad == 1
            else f"Hay {cantidad} valores binarios que no son texto: han "
            "llegado en hexadecimal (empiezan por «0x») para no perderlos."
        )
    if avisos_contador.get("binario_texto"):
        cantidad = avisos_contador["binario_texto"]
        avisos.append(
            "Hay 1 valor binario que era texto: ha llegado como texto, tal cual se leía."
            if cantidad == 1
            else f"Hay {cantidad} valores binarios que eran texto: han "
            "llegado como texto, tal cual se leían."
        )
    if avisos_contador.get("texto_no_utf8"):
        cantidad = avisos_contador["texto_no_utf8"]
        avisos.append(
            "Hay 1 valor de texto que no era UTF-8 válido: ha llegado en "
            "hexadecimal (empieza por «0x») para no perderlo."
            if cantidad == 1
            else f"Hay {cantidad} valores de texto que no eran UTF-8 "
            "válido: han llegado en hexadecimal (empiezan por «0x») "
            "para no perderlos."
        )
    if avisos_contador.get("conjunto"):
        cantidad = avisos_contador["conjunto"]
        avisos.append(
            "Hay 1 valor que era un conjunto (sin orden ni repetidos, "
            "como el «!!set» de YAML): ha llegado como lista JSON "
            "ordenada en su celda."
            if cantidad == 1
            else f"Hay {cantidad} valores que eran conjuntos (sin orden "
            "ni repetidos, como el «!!set» de YAML): han llegado como "
            "lista JSON ordenada en su celda."
        )
    if avisos_contador.get("no_finito"):
        cantidad = avisos_contador["no_finito"]
        avisos.append(
            f"Hay {cantidad} "
            f"{'valor que es' if cantidad == 1 else 'valores que son'} "
            "infinito o no-número: han llegado como texto, porque no "
            "son cifras con las que se pueda calcular; revísalos en el lienzo."
        )
    if avisos_contador.get("fuera_rango"):
        cantidad = avisos_contador["fuera_rango"]
        avisos.append(
            "Hay 1 número demasiado grande o demasiado pequeño para "
            "guardarlo como número (como «1e400» o «1e-400»): ha "
            "llegado como texto, tal cual venía, para no convertirlo "
            "en infinito ni en cero."
            if cantidad == 1
            else f"Hay {cantidad} números demasiado grandes o demasiado "
            "pequeños para guardarlos como número (como «1e400» o "
            "«1e-400»): han llegado como texto, tal cual venían, para "
            "no convertirlos en infinito ni en cero."
        )
    if avisos_contador.get("precision"):
        cantidad = avisos_contador["precision"]
        avisos.append(
            "Hay 1 número con más precisión de la que cabe en un "
            "número (como «1.123456789012345678»): ha llegado como "
            "texto, tal cual venía, para no redondearlo en silencio."
            if cantidad == 1
            else f"Hay {cantidad} números con más precisión de la que "
            "cabe en un número: han llegado como texto, tal cual "
            "venían, para no redondearlos en silencio."
        )
    if avisos_contador.get("vacio_centinela"):
        cantidad = avisos_contador["vacio_centinela"]
        avisos.append(
            "Hay 1 fecha vacía («NaT» en el archivo): ha llegado vacía."
            if cantidad == 1
            else f"Hay {cantidad} fechas vacías («NaT» en el archivo): han llegado vacías."
        )


def _aviso_filas_vacias_finales(cantidad: int) -> str:
    """Aviso en llano de filas vacías del final no cargadas."""
    if cantidad == 1:
        return (
            "La última fila venía vacía y no se ha cargado: en una hoja "
            "es formato, no un dato. Si esa fila importaba, ponle un "
            "valor en alguna columna y vuelve a subirlo."
        )
    return (
        f"Las últimas {cantidad} filas venían vacías y no se han "
        "cargado: en una hoja son formato, no datos. Si alguna "
        "importaba, ponle un valor en alguna columna y vuelve a subirlo."
    )


def _aviso_columnas_vacias_finales(cantidad: int) -> str:
    """Aviso en llano de columnas vacías del final no cargadas."""
    if cantidad == 1:
        return (
            "La última columna venía vacía y no se ha cargado: en una "
            "hoja es formato, no un dato. Si esa columna importaba, "
            "ponle un nombre o un valor y vuelve a subirlo."
        )
    return (
        f"Las últimas {cantidad} columnas venían vacías y no se han "
        "cargado: en una hoja son formato, no datos. Si alguna "
        "importaba, ponle un nombre o un valor y vuelve a subirlo."
    )


def _es_celda_vacia(valor: Any) -> bool:
    return valor is None or (isinstance(valor, str) and not valor.strip())


def _recortar_columnas_vacias_finales(filas_crudas: list[list]) -> int:
    """Quita las columnas finales sin nombre ni datos; devuelve cuántas.

    Una columna con nombre y datos vacíos es una columna de verdad y
    se queda; una sin cabecera pero con datos también (renombrada).
    Solo caen las que no traen nada en ninguna fila, cabecera
    incluida: antes llegaban como «columna N» inventadas o
    desaparecían sin aviso según el formato.
    """
    ancho = max((len(fila) for fila in filas_crudas), default=0)
    recortadas = 0
    while ancho > 1 and all(
        _es_celda_vacia(fila[ancho - 1]) if ancho - 1 < len(fila) else True for fila in filas_crudas
    ):
        ancho -= 1
        recortadas += 1
    if recortadas:
        for fila in filas_crudas:
            del fila[ancho:]
    return recortadas


def _tabla_desde_filas_crudas(
    nombre: str, filas_crudas: list[list], que: str
) -> tuple[list[str], list[dict], list[str]]:
    """Tabla desde filas crudas con cabecera en la primera fila.

    Las filas vacías del final son formato, no datos, y se avisa de
    cuántas no se cargan; una vacía entre datos se conserva. Si una
    fila trae más celdas que la cabecera, la cabecera se amplía con
    «columna N» para no perder ninguna celda.
    """
    vacias_finales = 0
    while filas_crudas and all(valor is None or valor == "" for valor in filas_crudas[-1]):
        filas_crudas.pop()
        vacias_finales += 1
    if not filas_crudas:
        raise _error_lectura(nombre, f"{que} está vacío, no tiene ni cabecera.")
    columnas_vacias = _recortar_columnas_vacias_finales(filas_crudas)
    ancho = max(len(fila) for fila in filas_crudas)
    cabecera = list(filas_crudas[0]) + [None] * (ancho - len(filas_crudas[0]))
    avisos_renombre: list[str] = []
    columnas = _nombres_unicos(cabecera, avisos_renombre)
    filas = [
        {
            columna: campos[indice] if indice < len(campos) else None
            for indice, columna in enumerate(columnas)
        }
        for campos in filas_crudas[1:]
    ]
    # También si la única fila de datos venía vacía: sin aviso, la
    # tabla llegaba sin filas y nadie sabía que había una fila.
    avisos = [_aviso_filas_vacias_finales(vacias_finales)] if vacias_finales else []
    if columnas_vacias:
        avisos.append(_aviso_columnas_vacias_finales(columnas_vacias))
    return columnas, filas, avisos_renombre + avisos


def _comprobar_topes(nombre: str, columnas: list[str], filas: list[dict]) -> None:
    """Topes de filas/columnas con error llano, no cuelgue."""
    if len(columnas) > MAX_COLUMNAS:
        raise _error_lectura(
            nombre,
            f"tiene {len(columnas)} columnas y el máximo es 1000. "
            "Quita las que no necesites y vuelve a subirlo. No se ha cargado nada.",
        )
    if len(filas) > MAX_FILAS:
        raise _error_lectura(
            nombre,
            "tiene más de 2.000.000 de filas, el máximo. "
            "Divídelo en partes y vuelve a subirlo. No se ha cargado nada.",
        )


def _comprobar_paquete_zip(
    nombre: str, paquete: zipfile.ZipFile, max_entradas: int = 10_000
) -> list[zipfile.ZipInfo]:
    """Topes de un contenedor zip (ZIP, ODS, XLSX/XLSM) antes de leerlo.

    Comprueba número de entradas, tamaño descomprimido total y ratio de
    descompresión por entrada (bomba) usando los metadatos, sin
    descomprimir nada todavía.
    """
    entradas = paquete.infolist()
    if len(entradas) > max_entradas:
        raise _error_lectura(
            nombre,
            f"trae {len(entradas)} archivos dentro y el máximo es "
            f"{max_entradas}. No se ha cargado nada.",
        )
    total = 0
    for entrada in entradas:
        total += entrada.file_size
        if (
            entrada.file_size > _BYTES_BOMBA
            and entrada.compress_size > 0
            and entrada.file_size > _RATIO_BOMBA * entrada.compress_size
        ):
            raise _error_lectura(
                nombre,
                "parece una bomba de descompresión (un archivo de dentro "
                "crece más de 100 veces al abrirlo) y se ha rechazado por "
                "seguridad. No se ha cargado nada.",
            )
    if total > MAX_BYTES_DESCOMPRIMIDOS:
        raise _error_lectura(
            nombre,
            "al descomprimirlo pasa de 200 MB, el máximo. "
            "Divídelo en partes y vuelve a subirlo. No se ha cargado nada.",
        )
    return entradas


def _leer_entrada_zip(nombre: str, paquete: zipfile.ZipFile, entrada: zipfile.ZipInfo) -> bytes:
    """Lee una entrada zip en memoria con tope, nunca a disco."""
    try:
        with paquete.open(entrada) as flujo:
            datos = flujo.read(MAX_BYTES_DESCOMPRIMIDOS + 1)
    except RuntimeError:
        raise _error_lectura(
            nombre,
            "lleva archivos protegidos con contraseña y no se pueden leer. "
            "Quita la contraseña y vuelve a subirlo. No se ha cargado nada.",
        ) from None
    except Exception:
        raise _error_lectura(
            nombre, "está dañado por dentro y no se ha podido abrir. No se ha cargado nada."
        ) from None
    if len(datos) > MAX_BYTES_DESCOMPRIMIDOS:
        raise _error_lectura(
            nombre,
            "al descomprimirlo pasa de 200 MB, el máximo. No se ha cargado nada.",
        )
    return datos


def _nombres_unicos(cabeceras: list[Any], avisos: list[str] | None = None) -> list[str]:
    """Normaliza solo los nombres de columna, sin tocar los datos.

    Un nombre vacío pasa a «columna N» (su posición, desde 1) y un nombre
    repetido pasa a «nombre (2)», «nombre (3)»… para no perder ninguna
    columna. El resto de nombres se conserva tal cual. Cada renombre se
    avisa en llano si quien llama pasa ``avisos``: cambiar el nombre de
    una columna sin decirlo es perder información en silencio.

    Args:
        cabeceras: valores de la fila de cabecera, tal cual llegaron.
        avisos: lista donde anotar los renombres, si se quiere aviso.

    Returns:
        Lista de nombres únicos, en el mismo orden.
    """
    nombres: list[str] = []
    usados: set[str] = set()
    renombres: list[str] = []
    for posicion, cabecera in enumerate(cabeceras, start=1):
        # Sin representación de Python: una cabecera binaria llega
        # como su texto, no como «b'…'».
        nombre = "" if cabecera is None or _es_vacio_centinela(cabecera) else _texto_clave(cabecera)
        original = nombre
        if not nombre.strip():
            nombre = f"columna {posicion}"
        if nombre in usados:
            sufijo = 2
            while f"{nombre} ({sufijo})" in usados:
                sufijo += 1
            nombre = f"{nombre} ({sufijo})"
        if nombre != original:
            renombres.append(
                f"la columna {posicion} sin nombre ahora es «{nombre}»"
                if not original.strip()
                else f"«{original}» repetida ahora es «{nombre}»"
            )
        usados.add(nombre)
        nombres.append(nombre)
    if renombres and avisos is not None:
        avisos.append(
            "Hay nombres de columna repetidos o vacíos y se han "
            "renombrado para no perder ninguna columna: " + "; ".join(renombres) + "."
        )
    return nombres


def _valor_json(valor: Any) -> Valor:
    """Deja un valor JSON como valor de celda en bruto.

    Args:
        valor: valor leído de un objeto JSON.

    Returns:
        El valor tal cual si es escalar; un objeto o lista anidados se
        conservan como texto JSON para no perder la información.
    """
    return _valor_celda(valor)


def _lineas_solo_salto(texto: str) -> list[str]:
    """Líneas partidas solo por ``\\n`` y ``\\r\\n``, como manda el formato.

    ``str.splitlines`` también parte por U+2028, U+2029 y U+0085
    (y por un ``\\r`` suelto): en JSONL y en ancho fijo esos
    caracteres pueden ser dato dentro del valor o del campo, y
    partir por ellos rompía la fila o inventaba otra. Un salto
    final no crea una línea en blanco extra, igual que splitlines.
    """
    if not texto:
        return []
    lineas = re.split(r"\r\n|\n", texto)
    if texto.endswith("\n"):
        lineas.pop()
    return lineas


def _texto_duracion(minutos: int | float) -> str:
    """Duración en minutos como «7h 30min», que se detecta duración.

    «7:30» a secas se detectaría como hora del día y la duración se
    perdería al releer el archivo; con «h/min» (y «s» si hay segundos)
    llega como duración, igual que el porcentaje llega «28,5 %».
    La descomposición es exacta (``partes_duracion``): una duración
    enorme sale con sus cifras, no con las que inventaba el float.
    """
    from .tipos import partes_duracion

    signo, horas, minutos_resto, segundos = partes_duracion(minutos)
    base = f"{signo}{horas}h {minutos_resto}min"
    if segundos:
        texto_segundos = f"{segundos:.6f}".rstrip("0").rstrip(".")
        base += f" {texto_segundos}s"
    return base


_SIMBOLOS_MONEDA_LLEGADA = {"€": "EUR", "$": "USD", "£": "GBP", "¥": "JPY", "₹": "INR", "₽": "RUB"}
_CODIGOS_MONEDA_LLEGADA = frozenset(
    [
        "EUR",
        "USD",
        "GBP",
        "JPY",
        "CHF",
        "MXN",
        "ARS",
        "COP",
        "CLP",
        "PEN",
        "BRL",
        "CAD",
        "AUD",
        "CNY",
        "INR",
        "RUB",
        "KRW",
        "TRY",
        "ZAR",
        "PLN",
        "SEK",
        "NOK",
        "DKK",
        "CZK",
        "HUF",
        "RON",
        "BGN",
        "ILS",
        "AED",
        "SAR",
        "QAR",
        "KWD",
    ]
)


def _clave_moneda(etiqueta: str) -> str:
    """Clave comparable de una moneda («€» y «EUR» son la misma)."""
    return _SIMBOLOS_MONEDA_LLEGADA.get(etiqueta, etiqueta.upper())


def _texto_importe_moneda(
    valor: int | float | Decimal,
    etiqueta: str,
    decimales: int = 2,
    decimales_minimos: int | None = None,
) -> str:
    """Importe con su moneda escrita en español («1.234,56 €»).

    Así la moneda no se pierde al llegar (antes un importe en dólares
    llegaba como número a secas y se sumaba con euros sin señal) y el
    tipo número lo sigue entendiendo, adorno incluido. Los decimales
    del formato mandan como mínimo, pero la precisión real del valor
    no se redondea en silencio: un importe ODS de 1,234 € o un XLSX
    «#,##0.## €» de 1,234 llega con sus tres decimales, no 1,23.
    """
    numero = Decimal(str(valor))
    necesarios = max(0, -numero.as_tuple().exponent) if numero.is_finite() else 0
    finales = max(decimales, necesarios)
    minimos = decimales if decimales_minimos is None else decimales_minimos
    texto = f"{numero:,.{finales}f}"
    if "." in texto and finales > minimos:
        entero, fraccion = texto.split(".")
        fraccion = fraccion.rstrip("0")
        if len(fraccion) < minimos:
            fraccion = fraccion.ljust(minimos, "0")
        texto = entero + ("." + fraccion if fraccion else "")
    texto = texto.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return f"{texto} {etiqueta}"


def _secciones_formato(formato: str) -> list[str]:
    """Secciones de un formato Excel separadas por «;» de verdad.

    Un «;» dentro de comillas, escapado o en un corchete es literal,
    no separa la sección de positivos de la de negativos.
    """
    secciones: list[str] = []
    actual: list[str] = []
    en_comillas = False
    en_corchete = False
    indice = 0
    while indice < len(formato):
        caracter = formato[indice]
        if caracter == "\\" and indice + 1 < len(formato):
            actual.append(formato[indice : indice + 2])
            indice += 2
            continue
        if caracter == '"':
            en_comillas = not en_comillas
        elif not en_comillas and caracter == "[":
            en_corchete = True
        elif not en_comillas and caracter == "]":
            en_corchete = False
        if caracter == ";" and not en_comillas and not en_corchete:
            secciones.append("".join(actual))
            actual = []
        else:
            actual.append(caracter)
        indice += 1
    secciones.append("".join(actual))
    return secciones


def _moneda_en_seccion(seccion: str) -> tuple[str, int, int] | None:
    """Moneda y decimales (máximo, mínimo) de una sección, o None.

    «#,##0.##» admite hasta dos decimales y ninguno obligatorio;
    «#,##0.0#», uno obligatorio y otro opcional. Contar solo los
    ceros tras el punto convertía 1,2 € en «1 €».
    """
    sin_corchetes = re.sub(r"\[[^\]]*\]", "", seccion)
    patron = re.sub(r'"[^"]*"|\\.', "", sin_corchetes)
    decimales_max = decimales_min = 0
    coincidencia = re.search(r"\.(0+[#?]*|[#?]+)", patron)
    if coincidencia:
        decimales_max = len(coincidencia.group(1))
        decimales_min = coincidencia.group(1).count("0")
    elif not re.search(r"[0#?]", patron):
        return None
    corchete = re.search(r"\[\$([^\]\-]*)?(?:-[^\]]*)?\]", seccion)
    if corchete:
        dentro = (corchete.group(1) or "").strip()
        if dentro in _SIMBOLOS_MONEDA_LLEGADA:
            return dentro, decimales_max, decimales_min
        if dentro.upper() in _CODIGOS_MONEDA_LLEGADA:
            return (
                ("€" if dentro.upper() == "EUR" else dentro.upper()),
                decimales_max,
                decimales_min,
            )
        if not dentro:
            return "$", decimales_max, decimales_min
    for simbolo in _SIMBOLOS_MONEDA_LLEGADA:
        if simbolo in seccion:
            return simbolo, decimales_max, decimales_min
    codigo = re.search(
        r"\b(" + "|".join(sorted(_CODIGOS_MONEDA_LLEGADA)) + r")\b", seccion, re.IGNORECASE
    )
    if codigo:
        etiqueta = codigo.group(1).upper()
        return ("€" if etiqueta == "EUR" else etiqueta), decimales_max, decimales_min
    return None


def _decimales_seccion(seccion: str) -> tuple[int, int]:
    """Decimales (máximo, mínimo) que declara una sección numérica."""
    patron = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", seccion)
    coincidencia = re.search(r"\.(0+[#?]*|[#?]+)", patron)
    if not coincidencia:
        return 0, 0
    return len(coincidencia.group(1)), coincidencia.group(1).count("0")


def _moneda_de_formato(
    formato: str, valor: int | float | Decimal | None = None
) -> tuple[str, int, int] | None:
    """Moneda y decimales de un formato numérico de Excel, o None.

    Reconoce «#,##0.00 €», «#,##0.## €», «[$$-409]#,##0.00»,
    «[$€-x-euro]», contable «_($* #,##0.00_)» y códigos
    («#,##0.00 USD»). Con secciones («positivo;negativo;cero») manda
    la que toca según el signo del valor: antes un negativo con
    formato «… €;-… $» llegaba en euros y con los decimales del
    positivo. Si la moneda solo está en otra sección (contable que
    la escribe solo en negativos), se toma de ahí sin perderla.
    """
    if not formato:
        return None
    secciones = _secciones_formato(formato)
    monedas = [_moneda_en_seccion(seccion) for seccion in secciones]
    if not any(monedas):
        return None
    # Secciones con condición («[>=1000]…;[<0]…;resto»): la primera
    # cuya condición cumple el valor; sin valor, la primera moneda.
    condiciones = [
        re.match(r"\s*\[(>=|<=|<>|>|<|=)\s*(-?[\d.,]+)\]", seccion) for seccion in secciones
    ]
    elegida: int | None = None
    if any(condiciones):
        if valor is not None:
            numero = float(valor)
            for indice, condicion in enumerate(condiciones):
                if condicion is None:
                    elegida = indice
                    break
                operador, limite = condicion.groups()
                limite_numero = float(limite.replace(",", "."))
                cumple = {
                    ">=": numero >= limite_numero,
                    "<=": numero <= limite_numero,
                    "<>": numero != limite_numero,
                    ">": numero > limite_numero,
                    "<": numero < limite_numero,
                    "=": numero == limite_numero,
                }[operador]
                if cumple:
                    elegida = indice
                    break
        if elegida is None:
            elegida = next(i for i, moneda in enumerate(monedas) if moneda)
    elif valor is None or len(secciones) == 1:
        elegida = 0
    elif float(valor) < 0:
        elegida = 1 if len(secciones) > 1 else 0
    elif float(valor) == 0 and len(secciones) > 2:
        elegida = 2
    else:
        elegida = 0
    moneda = monedas[elegida]
    if moneda is not None:
        return moneda
    # La sección que toca no nombra moneda, pero otra sí: la moneda
    # es del formato entero y los decimales, de la sección que toca.
    otra = next(moneda for moneda in monedas if moneda)
    decimales_max, decimales_min = _decimales_seccion(secciones[elegida])
    return otra[0], decimales_max, decimales_min


def _con_enlace_y_comentario(valor: Valor, enlaces: list[str], comentarios: list[str]) -> Valor:
    """Valor con su enlace y su comentario escritos, sin perderlos.

    El enlace llega junto al texto («Ver factura (https://…)») o solo
    si la celda estaba vacía; el comentario, al final como
    «[Comentario: Ana: Revisar IVA]». Sin enlace ni comentario, el
    valor llega tal cual, con su tipo.
    """
    if not enlaces and not comentarios:
        return valor
    if valor is None:
        texto = ""
    elif isinstance(valor, bool):
        texto = "sí" if valor else "no"
    else:
        texto = str(valor)
    if enlaces and texto.strip():
        # Sangría del XML alrededor del enlace no es dato.
        texto = texto.strip()
    for enlace in enlaces:
        if enlace and enlace != texto.strip() and enlace not in texto:
            texto = f"{texto} ({enlace})" if texto.strip() else enlace
    for comentario in comentarios:
        if comentario.strip():
            texto = (
                f"{texto}\n[Comentario: {comentario.strip()}]"
                if texto.strip()
                else (f"[Comentario: {comentario.strip()}]")
            )
    return texto


def _aviso_ocultas(
    filas: int = 0, columnas: int = 0, celdas: int = 0, hoja: bool = False
) -> str | None:
    """Aviso en llano de lo oculto que ha llegado igual, con cuentas."""
    partes = []
    if hoja:
        partes.append("la hoja entera oculta")
    if filas:
        partes.append(f"{filas} {'fila oculta' if filas == 1 else 'filas ocultas'}")
    if columnas:
        partes.append(f"{columnas} {'columna oculta' if columnas == 1 else 'columnas ocultas'}")
    if celdas:
        partes.append(f"{celdas} {'celda oculta' if celdas == 1 else 'celdas ocultas'}")
    if not partes:
        return None
    return (
        "Hay " + ", ".join(partes) + " en el archivo: han llegado igual "
        "que lo visible, porque en bruto no se descarta nada por estar "
        "oculto. Si era información que no debía contar, quítala antes "
        "de sumar."
    )


def _avisos_enlace_comentario_moneda(
    avisos: list[str], enlaces: int, comentarios: int, monedas: dict[str, int]
) -> None:
    """Avisos en llano de enlace/comentario/moneda que han llegado."""
    if enlaces:
        avisos.append(
            f"Hay {enlaces} {'enlace' if enlaces == 1 else 'enlaces'} en las "
            "celdas: la dirección ha llegado junto al texto de la celda, "
            "entre paréntesis, para no perderla."
        )
    if comentarios:
        avisos.append(
            f"Hay {comentarios} {'comentario' if comentarios == 1 else 'comentarios'} "
            "en las celdas: ha llegado al final del texto de su celda, "
            "como «[Comentario: …]», para no perderlo."
            if comentarios == 1
            else f"Hay {comentarios} comentarios en las celdas: han llegado "
            "al final del texto de su celda, como «[Comentario: …]», "
            "para no perderlos."
        )
    if monedas:
        total = sum(monedas.values())
        etiquetas = ", ".join(sorted(monedas))
        if len(monedas) == 1:
            avisos.append(
                f"Hay {total} {'importe' if total == 1 else 'importes'} con "
                f"moneda ({etiquetas}): "
                + (
                    "ha llegado escrito con su moneda, para que no se "
                    "confunda con un número a secas."
                    if total == 1
                    else "han llegado escritos con su moneda, para que no se "
                    "confundan con un número a secas."
                )
            )
        else:
            avisos.append(
                f"Hay {total} importes con monedas distintas ({etiquetas}): "
                "cada importe lleva su moneda escrita; no los sumes entre "
                "sí sin convertirlos antes a una misma moneda."
            )


def _valor_xlsx(valor: Any, formato: str = "") -> Valor:
    """Deja un valor de celda XLSX como valor en bruto.

    Args:
        valor: valor leído con openpyxl.
        formato: formato numérico de la celda; distingue una fecha sin hora
            (que Excel guarda como medianoche) de una fecha con hora, y
            una duración («[h]:mm», que openpyxl entrega como
            ``timedelta``) de una hora del día.

    Returns:
        Fechas y horas como texto ISO, duraciones como «7h 30min»; el
        resto, tal cual.
    """
    if isinstance(valor, timedelta):
        # Duración de Excel: str(timedelta) daba «1 day, 1:00:00» y se
        # detectaba como texto, perdiendo las horas.
        return _texto_duracion(valor.total_seconds() / 60)
    if (
        isinstance(valor, datetime | time)
        and (moneda := _moneda_de_formato(formato or "")) is not None
    ):
        # Moneda con código sin comillas («#,##0.00 USD»): las letras
        # del código (d, h, y, s) hacen que openpyxl crea que es una
        # fecha y entregue un datetime de 1903. El importe es el
        # número de serie de Excel de ese momento, no una fecha.
        if isinstance(valor, datetime):
            from openpyxl.utils.datetime import to_excel

            numero = float(to_excel(valor))
        else:
            numero = (
                valor.hour * 3600 + valor.minute * 60 + valor.second + valor.microsecond / 1e6
            ) / 86400
        return _texto_importe_moneda(numero, moneda[0], moneda[1], moneda[2])
    if (
        isinstance(valor, int | float)
        and not isinstance(valor, bool)
        and re.search(r"\[[hms]\]", re.sub(r'"[^"]*"|\\.[^\\]]', "", formato or "").lower())
    ):
        # Formato transcurrido [h]/[m]/[s] con el valor como fracción
        # de día, sin convertir a timedelta por openpyxl.
        return _texto_duracion(float(valor) * 1440)
    if isinstance(valor, datetime):
        formato_limpio = re.sub(r'"[^"]*"|\[[^\]]*\]', "", formato or "").lower()
        sin_hora = valor.time() == time(0, 0) and not re.search(r"[hs]", formato_limpio)
        return valor.date().isoformat() if sin_hora else valor.isoformat()
    if isinstance(valor, (date, time)):
        return valor.isoformat()
    if (
        isinstance(valor, int | float)
        and not isinstance(valor, bool)
        and "%" in re.sub(r'"[^"]*"|\\.', "", formato or "")
    ):
        # Celda porcentaje de Excel: guarda la fracción (0,285) y enseña
        # 28,5 %. Llega como texto «28,5 %» para que se detecte como
        # porcentaje y no como el número 0,285.
        puntos = _numero_limpio(float(valor) * 100)
        if isinstance(puntos, float) and puntos.is_integer():
            puntos = int(puntos)
        return repr(puntos).replace(".", ",") + " %"
    if (
        isinstance(valor, int | float)
        and not isinstance(valor, bool)
        and (moneda := _moneda_de_formato(formato or "", valor)) is not None
    ):
        # Importe con moneda de Excel: llega escrito con su moneda
        # («1.234,56 €», «20,00 $»), como el porcentaje llega «28,5 %».
        return _texto_importe_moneda(valor, moneda[0], moneda[1], moneda[2])
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    return str(valor)


def _conteo_separadores(linea: str) -> dict[str, int]:
    """Cuántos separadores candidatos lleva una línea fuera de comillas."""
    conteo = {",": 0, ";": 0, "\t": 0, "|": 0}
    en_comillas = False
    for caracter in linea:
        if caracter == '"':
            en_comillas = not en_comillas
        elif not en_comillas and caracter in conteo:
            conteo[caracter] += 1
    return conteo


def _candidatos_separador(texto: str) -> list[str]:
    """Separadores que empatan a mejor candidato, en orden de siempre.

    Excel en español guarda el CSV con punto y coma (la coma es el decimal),
    así que contar solo comas rechazaría el archivo más común; los ERP y la
    banca exportan .txt con «|». Mirar solo la cabecera fallaba cuando un
    nombre de columna lleva coma («Apellidos, nombre;Importe»): en la
    cabecera empatan coma y punto y coma, pero en los datos el punto y
    coma se repite igual en cada fila y la coma varía (decimal, apellidos).
    Gana el candidato cuyo conteo por fila es más constante en las
    primeras filas y, a igualdad de constancia, el de más campos.

    Si dos candidatos empatan en todo («a;b,c» con «1;2,3»: el punto y
    coma separa y la coma es decimal, o al revés), no hay heurística que
    lo resuelva sin adivinar: se devuelven los empatados para que quien
    llama pida elección en vez de partir mal en silencio.

    Args:
        texto: contenido CSV ya decodificado.

    Returns:
        Lista con el separador detectado, o con los empatados si hay
        empate exacto entre varios.
    """
    lineas = [linea for linea in texto.splitlines() if linea.strip()][:21]
    if not lineas:
        return [","]
    conteos = [_conteo_separadores(linea) for linea in lineas]
    if not any(conteos[0].values()):
        # Cabecera de una sola columna: sin separador a la vista
        # manda el punto y coma español, o la coma decimal de los
        # datos («28,5 %») se partiría en dos campos al releer el
        # CSV que la propia app exporta.
        return [";"]
    # El separador tiene que estar en la cabecera: si solo hay un
    # candidato en ella, es ese aunque otro aparezca en los datos
    # («a,b» con «1;2» es coma y el punto y coma es dato). Con varios
    # en la cabecera, deciden los datos entre esos.
    presentes = [candidato for candidato in (",", ";", "\t", "|") if conteos[0][candidato]]
    if len(presentes) == 1:
        return presentes
    puntos_por_candidato: dict[str, tuple[int, int, int]] = {}
    for candidato in presentes:
        por_fila = [conteo[candidato] for conteo in conteos]
        # Conteo típico (moda; a igualdad, el mayor): las filas que lo
        # repiten y cuánto se desvían las demás dicen si es separador
        # de verdad o un carácter que aparece dentro de los datos.
        moda = max(set(por_fila), key=lambda valor: (por_fila.count(valor), valor))
        if moda == 0:
            continue
        puntos_por_candidato[candidato] = (
            por_fila.count(moda),
            -sum(abs(valor - moda) for valor in por_fila),
            moda,
        )
    if not puntos_por_candidato:
        return [","]
    mejores = max(puntos_por_candidato.values())
    return [candidato for candidato in presentes if puntos_por_candidato.get(candidato) == mejores]


def _delimitador_csv(texto: str) -> str:
    """Separador detectado; si hay empate, el primero de siempre.

    Solo para quien no puede pedir elección (detectar si un .txt lleva
    separador claro); la lectura de verdad usa
    ``_candidatos_separador`` y pide elección si hay empate.
    """
    return _candidatos_separador(texto)[0]


def _separador_elegido(nombre: str, opciones: dict | None) -> str | None:
    """Separador ya elegido por la persona (``opciones["separador_csv"]``).

    Acepta el separador tal cual (``";"``) o su nombre llano
    (``"punto y coma (;)"``), que es lo que enseña el diálogo de
    elección. Una elección que no es ningún candidato es error llano,
    no una detección a escondidas.
    """
    elegido = (opciones or {}).get("separador_csv")
    if elegido is None:
        return None
    for separador, nombre_llano in _NOMBRE_SEPARADOR.items():
        if elegido in (separador, nombre_llano):
            return separador
    raise EleccionInvalidaError(
        f"No se ha podido leer el archivo «{nombre}»: el separador "
        "elegido no vale: debe ser coma, punto y coma, tabulador o "
        "barra vertical. No se ha cargado nada."
    )


def _delimitador_claro(texto: str) -> str | None:
    """Separador evidente en la primera línea con contenido, o None.

    Para un .txt: si la cabecera no lleva coma, punto y coma, tabulador
    ni «|» fuera de comillas, no se adivina: puede ser ancho fijo y se
    pide definir las columnas. Si lleva alguno, cuál es se decide
    mirando también las filas de datos (ver ``_delimitador_csv``).
    """
    for linea in texto.splitlines():
        if not linea.strip():
            continue
        sep = re.fullmatch(r"sep=([^\r\n])", linea.strip(), re.IGNORECASE)
        if sep and sep.group(1) in ",;|\t":
            return sep.group(1)
        if not any(_conteo_separadores(linea).values()):
            return None
        return _delimitador_csv(texto)
    return None


def _filas_csv(
    nombre: str, texto: str, delimitador: str = ",", contador: dict | None = None
) -> list[list[str]]:
    """Parte el texto CSV en filas de campos tal cual vienen.

    Solo se quita un espacio tras cada coma, que es formato; el resto de
    espacios (al principio de la primera columna, dobles, al final o dentro
    de comillas) se conserva tal cual, porque la llegada es en bruto y
    recortarlos es trabajo del lienzo. No se usa ``skipinitialspace`` del
    módulo csv porque también recorta el espacio inicial de la primera
    columna, que sí es dato. Texto tras la comilla de cierre de un campo
    («"x"basura») se conserva pegado al valor y se cuenta en
    ``contador["tras_comilla"]`` para avisarlo: es un CSV mal formado y
    pegarlo en silencio esconde el defecto.

    Args:
        nombre: nombre del archivo, para los mensajes de error.
        texto: contenido CSV ya decodificado.
        delimitador: separador de campos ya decidido.
        contador: donde contar el texto tras comilla de cierre.

    Returns:
        Filas de campos; una línea en blanco sale como lista vacía.

    Raises:
        ValueError: si una comilla queda sin cerrar.
    """
    filas: list[list[str]] = []
    indice = 0
    total = len(texto)
    while indice < total:
        if texto[indice] in "\r\n":
            # Línea en blanco: no es una fila de datos.
            indice += 2 if texto[indice : indice + 2] == "\r\n" else 1
            filas.append([])
            continue
        campos: list[str] = []
        while True:
            if campos and indice < total and texto[indice] == " ":
                indice += 1  # el espacio tras la coma es formato
            if indice < total and texto[indice] == '"':
                indice += 1
                partes: list[str] = []
                while True:
                    if indice >= total:
                        raise _error_lectura(
                            nombre,
                            "el CSV está mal formado (una comilla queda sin cerrar). "
                            "Corrige el archivo y vuelve a subirlo.",
                        )
                    if texto[indice] == '"':
                        if texto[indice + 1 : indice + 2] == '"':
                            partes.append('"')
                            indice += 2
                        else:
                            indice += 1
                            break
                    else:
                        partes.append(texto[indice])
                        indice += 1
                campo = "".join(partes)
                # Lo que siga tras la comilla de cierre se conserva tal
                # cual, pero contado: «"x"basura» no es un campo válido
                # y pegarlo sin decirlo esconde un CSV mal formado.
                inicio = indice
                while indice < total and texto[indice] not in delimitador + "\r\n":
                    indice += 1
                if indice > inicio:
                    _contar(contador, "tras_comilla")
                campo += texto[inicio:indice]
            else:
                inicio = indice
                while indice < total and texto[indice] not in delimitador + "\r\n":
                    indice += 1
                campo = texto[inicio:indice]
            campos.append(campo)
            if indice < total and texto[indice] == delimitador:
                indice += 1
                if indice >= total or texto[indice] in "\r\n":
                    campos.append("")
                    break
                continue
            break
        if texto[indice : indice + 2] == "\r\n":
            indice += 2
        elif indice < total and texto[indice] in "\r\n":
            indice += 1
        filas.append(campos)
    return filas


def _leer_delimitado(
    nombre: str,
    contenido: bytes,
    delimitador: str | None = None,
    que: str = "CSV",
    opciones: dict | None = None,
) -> tuple[list[str], list[dict], list[str]]:
    """Lee texto delimitado en bruto: valores tal cual, sin limpiar nada.

    Sirve para CSV (separador detectado entre coma, punto y coma,
    tabulador y «|»), TSV (tabulador fijo) y .txt delimitado. Si dos
    separadores empatan como candidatos se pide elegir
    (``EleccionNecesariaError`` tipo ``separador_csv``; la respuesta
    llega en ``opciones["separador_csv"]``) en vez de partir mal en
    silencio. Las líneas en blanco no se cargan como filas y se avisa
    de cuántas había; una fila de campos vacíos (,,,,,,) sí se
    conserva tal cual.

    Args:
        nombre: nombre del archivo, para los mensajes de error.
        contenido: bytes del archivo.
        delimitador: separador fijo, o None para detectarlo.
        que: nombre llano del formato para los errores.
        opciones: puede llevar ``separador_csv`` ya elegido.

    Returns:
        Terna (columnas, filas, avisos); cada fila es un dict con todas
        las columnas (None en los campos que faltan) y los avisos dicen
        los renombres de cabecera repetida o vacía.

    Raises:
        ValueError: si el archivo está vacío, no es texto UTF-8, está mal
            formado o una fila tiene más campos que la cabecera.
        EleccionNecesariaError: si el separador empata entre varios.
    """
    # Excel guarda «Texto Unicode» en UTF-16 con tabuladores: se acepta
    # por su marca de orden de bytes, sin tocar los valores. Y el CSV
    # ANSI de Excel en español (cp1252) se lee avisando, no se rechaza.
    texto, aviso_codificacion = _decodificar_texto_heredado(nombre, contenido, que)
    aviso_sep = None
    # Excel escribe «sep=;» como primera línea para fijar el separador:
    # es directiva de formato, no cabecera; sin consumirla la cabecera
    # real entraba como dato y todo salía desplazado.
    coincidencia_sep = re.match(r"\ufeff?sep=([^\r\n])\r?\n", texto, re.IGNORECASE)
    if coincidencia_sep and coincidencia_sep.group(1) in ",;|\t":
        delimitador = coincidencia_sep.group(1)
        texto = texto[coincidencia_sep.end() :]
        aviso_sep = (
            "El archivo traía la directiva de Excel «sep="
            + ("tabulador" if delimitador == "\t" else delimitador)
            + "» para fijar el separador: se ha usado ese separador y "
            "la directiva no se ha cargado como fila."
        )
    if delimitador is None:
        delimitador = _separador_elegido(nombre, opciones)
    if delimitador is None:
        candidatos = _candidatos_separador(texto)
        if len(candidatos) > 1:
            nombres = [_NOMBRE_SEPARADOR[candidato] for candidato in candidatos]
            raise EleccionNecesariaError(
                f"No se ha podido leer el archivo «{nombre}»: no se sabe "
                f"qué separa las columnas, porque {' y '.join(nombres)} "
                "aparecen igual de seguido en cada fila (por ejemplo, el "
                "punto y coma separa y la coma es el decimal, o al "
                "revés). Elige el separador y vuelve a intentarlo. "
                "No se ha cargado nada.",
                {
                    "tipo": "separador_csv",
                    "titulo": "Elige qué separa las columnas",
                    "opciones": nombres,
                },
            )
        delimitador = candidatos[0]
    # Las líneas en blanco no son filas de datos; una fila de campos vacíos
    # (,,,,,,) sí se conserva tal cual. Las blancas se cuentan y se
    # avisan: una línea en blanco entre datos podía ser una fila vacía
    # y desaparecer sin señal es perderla en silencio.
    contador: dict = {}
    todas = _filas_csv(nombre, texto, delimitador, contador)
    lineas_blanco = sum(1 for fila in todas if fila == [])
    filas_crudas = [fila for fila in todas if fila != []]
    if not filas_crudas:
        raise _error_lectura(nombre, "está vacío, no tiene ni cabecera.")
    avisos: list[str] = [a for a in (aviso_codificacion, aviso_sep) if a]
    if lineas_blanco:
        avisos.append(
            "El archivo trae 1 línea en blanco que no se ha cargado "
            "como fila. Si era una fila vacía de verdad, escríbela con "
            "sus separadores (por ejemplo «,,») y vuelve a subirlo."
            if lineas_blanco == 1
            else f"El archivo trae {lineas_blanco} líneas en blanco que "
            "no se han cargado como filas. Si alguna era una fila vacía "
            "de verdad, escríbela con sus separadores (por ejemplo "
            "«,,») y vuelve a subirlo."
        )
    if contador.get("tras_comilla"):
        cantidad = contador["tras_comilla"]
        avisos.append(
            "Hay 1 campo con texto tras la comilla de cierre (como "
            '«"x"basura»): ese texto se ha conservado pegado al '
            "valor. Revisa el archivo si no era parte del dato."
            if cantidad == 1
            else f"Hay {cantidad} campos con texto tras la comilla de "
            'cierre (como «"x"basura»): ese texto se ha conservado '
            "pegado al valor. Revisa el archivo si no era parte del dato."
        )
    columnas = _nombres_unicos(list(filas_crudas[0]), avisos)
    filas: list[dict] = []
    for numero, campos in enumerate(filas_crudas[1:], start=2):
        if len(campos) > len(columnas):
            raise _error_lectura(
                nombre,
                f"la fila {numero} tiene {len(campos)} campos y la cabecera "
                f"solo {len(columnas)}. Revisa esa fila y vuelve a subirlo.",
            )
        completos: list[Valor] = list(campos) + [None] * (len(columnas) - len(campos))
        filas.append(dict(zip(columnas, completos, strict=True)))
    return columnas, filas, avisos


def _lista_de_objetos_elegida(
    nombre: str, datos: Any, opciones: dict | None, que: str
) -> tuple[list[dict], list[str], Any]:
    """Saca la lista de filas de una raíz lista u objeto con listas dentro.

    Lista de objetos tal cual. Objeto (``{"datos": [...]}``): si lleva una
    sola lista de objetos se carga avisando de la clave; si lleva varias
    se pide elegir con ``EleccionNecesariaError`` tipo ``clave_json`` (la
    respuesta llega en ``opciones["clave_json"]``). El resto de claves
    de la raíz (un total, una moneda, otra lista no elegida) no se carga
    y se avisa nombrándolas: desaparecer en silencio es perder datos.
    La clave puede no ser texto en YAML («yes: [...]»): se busca por su
    valor original, no por su texto, o la lectura explotaba con un
    KeyError sin traducir.

    Returns:
        Terna (filas crudas, avisos, clave original elegida o None si la
        raíz ya era la lista).
    """
    avisos: list[str] = []
    if isinstance(datos, list):
        if any(not isinstance(fila, dict) for fila in datos):
            raise _error_lectura(
                nombre,
                'debe ser una lista de objetos, por ejemplo [{"nombre": "Ana", '
                '"importe": 10}], o un objeto con una lista de objetos dentro.',
            )
        if not datos:
            raise _error_lectura(nombre, "la lista viene vacía: no trae ninguna fila.")
        return datos, avisos, None
    if isinstance(datos, dict):
        candidatas = [
            (clave, _texto_clave(clave))
            for clave, valor in datos.items()
            if isinstance(valor, list) and valor and all(isinstance(fila, dict) for fila in valor)
        ]
        textos = [texto for _clave, texto in candidatas]
        elegida = (opciones or {}).get("clave_json")
        clave_elegida: Any = None
        if elegida is not None:
            coincidencias = [clave for clave, texto in candidatas if texto == elegida]
            if not coincidencias:
                raise _error_eleccion_ausente(
                    nombre,
                    f"no trae una lista de filas llamada «{elegida}»"
                    + (
                        f"; las que trae son: {', '.join('«' + c + '»' for c in textos)}."
                        if textos
                        else "."
                    )
                    + " No se ha cargado nada.",
                )
            if len(coincidencias) > 1:
                raise _error_eleccion_ausente(
                    nombre,
                    f"trae dos listas de filas que se llaman igual como "
                    f"texto («{elegida}») y no se sabe cuál cargar. "
                    "Renombra una en el archivo y vuelve a subirlo. "
                    "No se ha cargado nada.",
                )
            clave_elegida = coincidencias[0]
            avisos.append(f"Se ha cargado la lista «{elegida}» del archivo {que}.")
        elif len(candidatas) == 1:
            clave_elegida, texto_elegida = candidatas[0]
            avisos.append(
                f"El archivo {que} traía las filas dentro de «{texto_elegida}» "
                "y se ha cargado esa lista."
            )
        elif len(candidatas) > 1:
            raise EleccionNecesariaError(
                f"No se ha podido leer el archivo «{nombre}»: trae varias "
                f"listas de filas ({', '.join('«' + c + '»' for c in textos)}) "
                "y hay que elegir cuál cargar. No se ha cargado nada.",
                {
                    "tipo": "clave_json",
                    "titulo": "El archivo trae varias listas: elige cuál cargar",
                    "opciones": textos,
                },
            )
        if clave_elegida is not None or candidatas:
            # Por identidad, no por igualdad: en YAML «true» y «1» son
            # claves distintas aunque True == 1, y una no debe tapar a
            # la otra en el aviso del resto.
            resto = [_texto_clave(clave) for clave in datos if clave is not clave_elegida]
            if resto:
                avisos.append(
                    "El resto de claves de la raíz ("
                    + ", ".join(f"«{clave}»" for clave in resto)
                    + ") no se ha cargado: solo se carga la lista de filas."
                )
            return datos[clave_elegida], avisos, clave_elegida
    raise _error_lectura(
        nombre,
        'debe ser una lista de objetos, por ejemplo [{"nombre": "Ana", '
        '"importe": 10}], o un objeto con una lista de objetos dentro.',
    )


class ClaveJsonDuplicadaError(ValueError):
    """Clave repetida en un objeto JSON: una taparía a la otra."""

    def __init__(self, clave: str) -> None:
        super().__init__(clave)
        self.clave = clave


def _objeto_json_sin_duplicadas(pares: list) -> dict:
    """Objeto JSON rechazando claves repetidas en vez de perder una."""
    objeto: dict = {}
    for clave, valor in pares:
        if clave in objeto:
            raise ClaveJsonDuplicadaError(clave)
        objeto[clave] = valor
    return objeto


def _float_json(texto: str, contador: dict | None = None, rechazar: bool = False) -> Any:
    """Decimal JSON sin desbordar a infinito ni hundirse a cero en silencio.

    ``1e400`` es JSON válido pero no cabe en un número usable: con
    ``json.loads`` a secas llegaba ``inf`` y, anidado, se reescribía
    como ``Infinity``, que ya no es JSON válido; ``1e-400`` llegaba
    ``0.0`` y el valor se perdía. En la llegada se conserva el literal
    tal cual como texto y se cuenta para avisar; en el JSON de control
    (opciones, manifiestos) se rechaza, porque ahí un número fuera de
    rango no es un dato en bruto que conservar.
    """
    valor = float(texto)
    mantisa = texto.lower().split("e")[0]
    fuera = math.isinf(valor) or (valor == 0.0 and any(digito in "123456789" for digito in mantisa))
    if not fuera:
        if Decimal(texto) != Decimal(repr(valor)):
            # 1.123456789012345678 no cabe en un float: llegaba
            # redondeado a …457 sin decir nada. Llega el literal
            # tal cual como texto, avisado, como el fuera de rango.
            # El contador se suma al cargar, no al parsear: lo de una
            # lista no elegida no ha llegado y no se cuenta.
            return _NumeroTexto(texto, "precision")
        return valor
    if rechazar:
        raise ValueError(texto)
    return _NumeroTexto(texto, "fuera_rango")


def cargar_json_sin_duplicadas(texto: str) -> Any:
    """Lee un JSON de entrada externa sin perder claves repetidas.

    Es el mismo control de la llegada (0.11.13) para el resto de JSON
    que entra de fuera: importar un proyecto ``.etlmaster``, el
    manifiesto de una copia de cuenta, las opciones de lectura de una
    subida y los parámetros estructurados de un nodo. Con
    ``json.loads`` a secas, ``{"a": 1, "a": 2}`` se quedaba con el
    último valor y el otro se perdía sin aviso. Las constantes
    ``NaN``/``Infinity`` tampoco son JSON y se rechazan igual, y un
    decimal fuera de rango (``1e400``) también: llegaría infinito.
    Y todo su texto, claves incluidas, debe ser sano: un surrogate
    suelto escapado (``"Datos\ud800"``), un nulo o un control no se
    pueden guardar y antes caían al persistir con el error crudo
    del códec; aquí se rechaza entero, antes de tocar nada y sin
    sanear en silencio ningún nombre ni elección (un par surrogate
    válido ya llega combinado en su carácter y pasa).

    Args:
        texto: JSON tal cual llegó.

    Returns:
        El valor leído (dict, list, texto, número, bool o None).

    Raises:
        ClaveJsonDuplicadaError: con la clave repetida en ``.clave``,
            para que quien llama lo diga en llano sin crear nada.
        TextoNoSanoError: con la ruta del campo cuyo texto no se
            puede guardar, para el aviso en llano de quien llama.
        ValueError: si no es JSON válido.
    """

    def _constante_no_valida(constante: str) -> None:
        raise ValueError(constante)

    datos = json.loads(
        texto,
        parse_constant=_constante_no_valida,
        parse_float=lambda literal: _float_json(literal, rechazar=True),
        object_pairs_hook=_objeto_json_sin_duplicadas,
    )
    return validar_texto_sano_profundo(datos)


def _error_clave_duplicada(nombre: str, clave: str, que: str) -> ValueError:
    return _error_lectura(
        nombre,
        f"trae la clave «{clave}» repetida en un objeto {que} y un "
        "valor taparía al otro. Deja una sola en el archivo y vuelve "
        "a subirlo. No se ha cargado nada.",
    )


def _leer_json(
    nombre: str, contenido: bytes, opciones: dict | None = None
) -> tuple[list[str], list[dict], list[str]]:
    """Lee un JSON en bruto: lista de objetos u objeto con la lista dentro.

    Args:
        nombre: nombre del archivo, para los mensajes de error.
        contenido: bytes del archivo.
        opciones: puede llevar ``clave_json`` si el objeto raíz trae
            varias listas de objetos.

    Returns:
        Terna (columnas, filas, avisos); las columnas son la unión de
        claves en orden de aparición y cada fila lleva todas las
        columnas (None si falta). Anidados como texto JSON, avisado.

    Raises:
        ValueError: si no es JSON válido o no trae filas que cargar.
        EleccionNecesariaError: si trae varias listas y hay que elegir.
    """

    def _constante_no_valida(constante: str) -> None:
        raise ValueError(constante)

    contador: dict = {}
    try:
        datos = json.loads(
            _decodificar_texto(nombre, contenido, "JSON"),
            parse_constant=_constante_no_valida,
            parse_float=lambda literal: _float_json(literal, contador),
            object_pairs_hook=_objeto_json_sin_duplicadas,
        )
    except ClaveJsonDuplicadaError as fallo:
        raise _error_clave_duplicada(nombre, fallo.clave, "JSON") from None
    except RecursionError:
        raise _error_lectura(
            nombre,
            "está anidado demasiado profundo para leerlo. "
            "Simplifica el archivo y vuelve a subirlo.",
        ) from None
    except ValueError:
        raise _error_lectura(
            nombre, "no es un JSON válido. Revisa el archivo y vuelve a subirlo."
        ) from None
    # Caracteres que no se pueden guardar como texto (surrogates sueltos):
    # error llano de fuente, no el mensaje técnico de la codificación.
    if not _texto_guardable(datos):
        raise _error_lectura(
            nombre,
            "lleva caracteres que no se pueden guardar como texto. "
            "Revisa el archivo y vuelve a subirlo.",
        )
    crudas, avisos, _clave = _lista_de_objetos_elegida(nombre, datos, opciones, "JSON")
    columnas, filas = _filas_desde_objetos(crudas, contador)
    _avisos_contador(contador, avisos)
    return columnas, filas, avisos


def _leer_jsonl(nombre: str, contenido: bytes) -> tuple[list[str], list[dict], list[str]]:
    """Lee JSONL/NDJSON en bruto: un objeto JSON por línea.

    Las líneas en blanco se saltan (son formato); una línea que no sea un
    objeto JSON válido es error con su número, sin descartar nada en
    silencio.
    """

    def _constante_no_valida(constante: str) -> None:
        raise ValueError(constante)

    texto = _decodificar_texto(nombre, contenido, "JSONL")
    contador: dict = {}
    crudas: list[dict] = []
    blancas = 0
    for numero, linea in enumerate(_lineas_solo_salto(texto), start=1):
        if not linea.strip():
            blancas += 1
            continue
        try:
            fila = json.loads(
                linea,
                parse_constant=_constante_no_valida,
                parse_float=lambda literal: _float_json(literal, contador),
                object_pairs_hook=_objeto_json_sin_duplicadas,
            )
        except ClaveJsonDuplicadaError as fallo:
            raise _error_clave_duplicada(nombre, fallo.clave, "JSONL") from None
        except (ValueError, RecursionError):
            raise _error_lectura(
                nombre,
                f"la línea {numero} no es un objeto JSON válido. "
                "Revisa esa línea y vuelve a subirlo. No se ha cargado nada.",
            ) from None
        if not isinstance(fila, dict):
            raise _error_lectura(
                nombre,
                f"la línea {numero} no es un objeto JSON válido. "
                "Revisa esa línea y vuelve a subirlo. No se ha cargado nada.",
            )
        try:
            validar_texto_sano_profundo(fila)
        except TextoNoSanoError as fallo:
            raise _error_lectura(
                nombre,
                f"la línea {numero} trae en «{fallo.ruta}» un texto con "
                "caracteres que no se pueden guardar (un carácter "
                "suelto o de control). Revisa esa línea y vuelve a "
                "subirlo. No se ha cargado nada.",
            ) from None
        crudas.append(fila)
        if len(crudas) > MAX_FILAS:
            raise _error_lectura(
                nombre,
                "tiene más de 2.000.000 de filas, el máximo. No se ha cargado nada.",
            )
    if not crudas:
        raise _error_lectura(nombre, "está vacío: no trae ninguna línea con datos.")
    columnas, filas = _filas_desde_objetos(crudas, contador)
    avisos: list[str] = []
    if blancas:
        avisos.append(
            f"Había {blancas} {'línea en blanco' if blancas == 1 else 'líneas en blanco'} "
            "entre los objetos JSON: no son filas y no se han cargado."
        )
    _avisos_contador(contador, avisos)
    return columnas, filas, avisos


def _hoja_elegida(nombre: str, hojas: list[str], opciones: dict | None) -> tuple[int, list[str]]:
    """Índice de hoja a cargar; varias hojas piden elegir, como promete la ayuda."""
    elegida = (opciones or {}).get("hoja_excel")
    if elegida is not None:
        if elegida not in hojas:
            raise _error_eleccion_ausente(
                nombre,
                f"el libro no trae una hoja llamada «{elegida}»; las que "
                f"trae son: {', '.join('«' + h + '»' for h in hojas)}. "
                "No se ha cargado nada.",
            )
        return hojas.index(elegida), [f"Se ha cargado la hoja «{elegida}» del libro."]
    if len(hojas) > 1:
        raise EleccionNecesariaError(
            f"No se ha podido leer el archivo «{nombre}»: el libro trae "
            f"{len(hojas)} hojas ({', '.join('«' + h + '»' for h in hojas)}) "
            "y hay que elegir cuál cargar. No se ha cargado nada.",
            {
                "tipo": "hoja",
                "titulo": "El libro trae varias hojas: elige cuál cargar",
                "opciones": hojas,
            },
        )
    return 0, []


def _xml_primera_hoja_xlsx(contenido: bytes, indice: int = 0) -> bytes | None:
    """XML de la primera hoja dentro del zip, o ``None`` si no se sabe.

    Se lee el XML directamente en vez de reabrir el libro entero con
    openpyxl: en un libro de 50.000 filas la segunda pasada costaba
    casi tanto como la lectura, y en modo solo-lectura openpyxl no
    expone las celdas fusionadas.
    """
    ruta = _ruta_hoja_xlsx(contenido, indice)
    if ruta is None:
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as paquete:
            return paquete.read(ruta)
    except Exception:
        return None


def _ruta_hoja_xlsx(contenido: bytes, indice: int = 0) -> str | None:
    """Ruta de la hoja elegida dentro del zip XLSX, o None si no se sabe."""
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as paquete:
            libro = ET.fromstring(paquete.read("xl/workbook.xml"))
            espacio = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            hojas_xml = libro.findall(".//m:sheets/m:sheet", espacio)
            hoja = hojas_xml[indice] if indice < len(hojas_xml) else None
            if hoja is None:
                return None
            relacion = hoja.get(
                "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
            )
            relaciones = ET.fromstring(paquete.read("xl/_rels/workbook.xml.rels"))
            destino = None
            for entrada in relaciones:
                if entrada.get("Id") == relacion:
                    destino = entrada.get("Target") or ""
                    break
            if not destino:
                return None
            ruta = destino.lstrip("/")
            if not ruta.startswith("xl/"):
                ruta = "xl/" + ruta
            return ruta
    except Exception:
        return None


def _posicion_ref_xlsx(ref: str) -> list[tuple[int, int]]:
    """Posiciones (fila, columna) de una referencia «B3» o rango «B3:C4»."""
    posiciones = []
    partes = ref.replace("$", "").split(":")
    celdas = []
    for parte in partes[:2]:
        coincidencia = re.fullmatch(r"([A-Z]+)(\d+)", parte.strip().upper())
        if not coincidencia:
            return []
        columna = 0
        for letra in coincidencia.group(1):
            columna = columna * 26 + (ord(letra) - ord("A") + 1)
        celdas.append((int(coincidencia.group(2)) - 1, columna - 1))
    if len(celdas) == 1:
        return celdas
    (fila_desde, col_desde), (fila_hasta, col_hasta) = celdas
    if fila_hasta < fila_desde or col_hasta < col_desde:
        return []
    if (fila_hasta - fila_desde + 1) * (col_hasta - col_desde + 1) > 10_000:
        return [celdas[0]]
    for fila in range(fila_desde, fila_hasta + 1):
        for columna in range(col_desde, col_hasta + 1):
            posiciones.append((fila, columna))
    return posiciones


def _extras_xlsx(contenido: bytes, indice: int = 0) -> dict[tuple[int, int], dict]:
    """Enlaces y comentarios por celda de la hoja elegida de un XLSX.

    openpyxl en solo lectura no expone ni el hipervínculo ni el
    comentario, y sin esto se perdían en silencio: «Ver factura»
    llegaba sin su dirección y la nota de la celda desaparecía. Se
    leen del XML de la hoja, sus relaciones y la parte de comentarios
    (clásicos y de hilo), sin ejecutar nada.
    """
    extras: dict[tuple[int, int], dict] = {}

    def anotar(ref: str, clave: str, valor: str) -> None:
        if not valor.strip():
            return
        for posicion in _posicion_ref_xlsx(ref):
            entrada = extras.setdefault(posicion, {"enlaces": [], "comentarios": []})
            if valor not in entrada[clave]:
                entrada[clave].append(valor)

    ruta = _ruta_hoja_xlsx(contenido, indice)
    if ruta is None:
        return extras
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as paquete:
            nombres = set(paquete.namelist())
            hoja_xml = ET.fromstring(paquete.read(ruta))
            carpeta = ruta.rsplit("/", 1)[0] if "/" in ruta else ""
            nombre = ruta.rsplit("/", 1)[-1]
            ruta_rels = f"{carpeta}/_rels/{nombre}.rels"
            relaciones: dict[str, tuple[str, str]] = {}
            if ruta_rels in nombres:
                for entrada in ET.fromstring(paquete.read(ruta_rels)):
                    relaciones[entrada.get("Id") or ""] = (
                        entrada.get("Target") or "",
                        entrada.get("Type") or "",
                    )

            def resolver(destino: str) -> str:
                if destino.startswith("/"):
                    return destino.lstrip("/")
                partes: list[str] = []
                for parte in f"{carpeta}/{destino}".split("/"):
                    if parte in ("", "."):
                        continue
                    if parte == "..":
                        if partes:
                            partes.pop()
                    else:
                        partes.append(parte)
                return "/".join(partes)

            for elemento in hoja_xml.iter():
                etiqueta = _nombre_local(elemento.tag)
                if etiqueta == "hyperlink":
                    relacion = elemento.get(
                        "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
                    )
                    destino = relaciones.get(relacion or "", ("", ""))[0]
                    if not destino and elemento.get("location"):
                        destino = "#" + (elemento.get("location") or "")
                    anotar(elemento.get("ref") or "", "enlaces", destino)
                elif etiqueta == "c":
                    for hijo in elemento:
                        if _nombre_local(hijo.tag) != "f":
                            continue
                        formula = hijo.text or ""
                        coincidencia = re.match(
                            r'\s*(?:_xlfn\.)?HYPERLINK\s*\(\s*"((?:[^"]|"")*)"',
                            formula,
                            re.IGNORECASE,
                        )
                        if coincidencia:
                            anotar(
                                elemento.get("r") or "",
                                "enlaces",
                                coincidencia.group(1).replace('""', '"'),
                            )
            for destino, tipo in relaciones.values():
                ruta_parte = resolver(destino)
                if ruta_parte not in nombres:
                    continue
                if tipo.endswith("/comments"):
                    raiz = ET.fromstring(paquete.read(ruta_parte))
                    autores = [
                        "".join(autor.itertext())
                        for autor in raiz.iter()
                        if _nombre_local(autor.tag) == "author"
                    ]
                    for comentario in raiz.iter():
                        if _nombre_local(comentario.tag) != "comment":
                            continue
                        texto = "".join(
                            "".join(nodo.itertext())
                            for nodo in comentario.iter()
                            if _nombre_local(nodo.tag) == "t"
                        ).strip()
                        try:
                            autor = autores[int(comentario.get("authorId") or 0)]
                        except (ValueError, IndexError):
                            autor = ""
                        anotar(
                            comentario.get("ref") or "",
                            "comentarios",
                            f"{autor}: {texto}" if autor and texto else texto,
                        )
                elif tipo.endswith("/threadedComments"):
                    raiz = ET.fromstring(paquete.read(ruta_parte))
                    for comentario in raiz.iter():
                        if _nombre_local(comentario.tag) != "threadedComment":
                            continue
                        texto = "".join(
                            "".join(nodo.itertext())
                            for nodo in comentario.iter()
                            if _nombre_local(nodo.tag) == "t"
                        ).strip()
                        anotar(comentario.get("ref") or "", "comentarios", texto)
    except Exception:
        return extras
    return extras


def _contar_formulas_xlsx(contenido: bytes, indice: int = 0) -> int:
    """Cuenta las celdas con fórmula de la primera hoja de un XLSX.

    Ante cualquier duda devuelve 0 (sin aviso), como hacía la pasada
    anterior si fallaba.

    Args:
        contenido: bytes del XLSX tal cual se subió.

    Returns:
        Número de celdas con fórmula en la primera hoja.
    """
    xml_hoja = _xml_primera_hoja_xlsx(contenido, indice)
    if xml_hoja is None:
        return 0
    return len(re.findall(rb"<(?:[\w.-]+:)?f(?:>|\s)", xml_hoja))


def _repetir_fusionadas_xlsx(
    contenido: bytes, filas_crudas: list[list], indice: int = 0
) -> tuple[bool, list[tuple[int, int]]]:
    """Repite el valor de cada celda fusionada en las que cubre.

    Como en el HTML con colspan/rowspan: el valor solo viene en la
    esquina superior izquierda y las cubiertas llegan vacías, así que
    sin esto «Sevilla» fusionada sobre dos filas dejaba la segunda sin
    ciudad en silencio. Solo se rellenan celdas vacías dentro de la
    rejilla ya leída; un valor artesanal en una cubierta no se pisa.

    Returns:
        Si había fusión y el origen de cada celda rellenada, para que
        las cuentas (moneda, enlace, comentario) cuenten lo que de
        verdad llega repetido en la salida, no solo la esquina.
    """
    xml_hoja = _xml_primera_hoja_xlsx(contenido, indice)
    if xml_hoja is None or not filas_crudas:
        return False, []
    ancho = max(len(fila) for fila in filas_crudas)
    abarca = False
    rellenos: list[tuple[int, int]] = []
    for coincidencia in re.finditer(
        rb'<(?:[\w.-]+:)?mergeCell[^>]*\bref="([A-Z]+)(\d+):([A-Z]+)(\d+)"', xml_hoja
    ):
        letras_desde, fila_desde, letras_hasta, fila_hasta = coincidencia.groups()

        def columna(letras: bytes) -> int:
            indice = 0
            for letra in letras:
                indice = indice * 26 + (letra - ord("A") + 1)
            return indice - 1

        col_desde, col_hasta = columna(letras_desde), columna(letras_hasta)
        fil_desde, fil_hasta = int(fila_desde) - 1, int(fila_hasta) - 1
        if col_hasta < col_desde or fil_hasta < fil_desde:
            continue
        if col_hasta == col_desde and fil_hasta == fil_desde:
            continue
        abarca = True
        if fil_desde >= len(filas_crudas) or col_desde >= ancho:
            continue
        origen = filas_crudas[fil_desde]
        valor = origen[col_desde] if col_desde < len(origen) else None
        if valor is None:
            continue
        for indice_fila in range(fil_desde, min(fil_hasta, len(filas_crudas) - 1) + 1):
            fila = filas_crudas[indice_fila]
            if len(fila) < min(col_hasta, ancho - 1) + 1:
                fila.extend([None] * (min(col_hasta, ancho - 1) + 1 - len(fila)))
            for indice_columna in range(col_desde, min(col_hasta, ancho - 1) + 1):
                if fila[indice_columna] is None:
                    fila[indice_columna] = valor
                    rellenos.append((fil_desde, col_desde))
    return abarca, rellenos


def _extension_real_xlsx(contenido: bytes, indice: int = 0) -> tuple[int, int, int, int] | None:
    """Filas/columnas reales según celdas y extensión declarada, o None.

    La etiqueta ``dimension`` del XML miente a veces (generadores que
    escriben A1:A1 con datos detrás, o el rango entero de Excel con
    tres filas): openpyxl en solo lectura se fía de ella y recortaba
    la hoja o la rechazaba por enorme. La extensión se mide sobre las
    referencias de celda y de fusión que de verdad vienen.
    """
    xml_hoja = _xml_primera_hoja_xlsx(contenido, indice)
    if xml_hoja is None:
        return None
    max_fila = max_columna = 0
    fila_declarada = 0
    columna_declarada = 0

    def anotar(letras: bytes, fila: bytes) -> None:
        nonlocal max_fila, max_columna
        columna = 0
        for letra in letras:
            columna = columna * 26 + (letra - ord("A") + 1)
        max_columna = max(max_columna, columna)
        max_fila = max(max_fila, int(fila))

    for letras, fila in re.findall(rb'<(?:[\w.-]+:)?c\s[^>]*\br="([A-Z]+)(\d+)"', xml_hoja):
        anotar(letras, fila)
    for _l1, _f1, letras, fila in re.findall(
        rb'<(?:[\w.-]+:)?mergeCell[^>]*\bref="([A-Z]+)(\d+):([A-Z]+)(\d+)"', xml_hoja
    ):
        anotar(letras, fila)
    # Filas finales vacías que solo existen como <row> sin celdas o en
    # la dimensión declarada: desaparecían mudas. Se anota hasta dónde
    # declara la hoja para avisar de las que no se cargan, sin cargar
    # una dimensión mentirosa enorme.
    for fila in re.findall(rb'<(?:[\w.-]+:)?row\s[^>]*\br="(\d+)"', xml_hoja):
        fila_declarada = max(fila_declarada, int(fila))
    dimension = re.search(
        rb'<(?:[\w.-]+:)?dimension[^>]*\bref="(?:[A-Z]+\d+:)?([A-Z]+)(\d+)"', xml_hoja
    )
    if dimension:
        fila_declarada = max(fila_declarada, int(dimension.group(2)))
        columna = 0
        for letra in dimension.group(1):
            columna = columna * 26 + (letra - ord("A") + 1)
        columna_declarada = max(columna_declarada, columna)
    if not max_fila or not max_columna:
        return None
    return max_fila, max_columna, fila_declarada, columna_declarada


def _ocultas_xlsx(
    contenido: bytes, indice: int, filas_cargadas: int, columnas_cargadas: int
) -> tuple[int, int, bool]:
    """Filas/columnas/hoja ocultas de la hoja elegida, dentro de lo cargado.

    openpyxl en solo lectura no lo dice y lo oculto llegaba como si
    fuera visible: una fila de ajuste escondida entraba en las sumas
    sin señal. Solo cuentan las que de verdad han llegado (dentro de
    la rejilla cargada).
    """
    filas_ocultas = columnas_ocultas = 0
    hoja_oculta = False
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as paquete:
            libro = ET.fromstring(paquete.read("xl/workbook.xml"))
            espacio = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            hojas_xml = libro.findall(".//m:sheets/m:sheet", espacio)
            if indice < len(hojas_xml):
                hoja_oculta = (hojas_xml[indice].get("state") or "visible") != "visible"
    except Exception:
        pass
    xml_hoja = _xml_primera_hoja_xlsx(contenido, indice)
    if xml_hoja is None:
        return filas_ocultas, columnas_ocultas, hoja_oculta
    try:
        raiz = ET.fromstring(xml_hoja)
    except Exception:
        return filas_ocultas, columnas_ocultas, hoja_oculta
    for elemento in raiz.iter():
        etiqueta = _nombre_local(elemento.tag)
        if etiqueta == "row" and elemento.get("hidden") in ("1", "true"):
            try:
                numero = int(elemento.get("r") or 0)
            except ValueError:
                continue
            if 1 <= numero <= filas_cargadas:
                filas_ocultas += 1
        elif etiqueta == "col" and elemento.get("hidden") in ("1", "true"):
            try:
                desde = int(elemento.get("min") or 0)
                hasta = int(elemento.get("max") or desde)
            except ValueError:
                continue
            columnas_ocultas += max(0, min(hasta, columnas_cargadas) - max(desde, 1) + 1)
    return filas_ocultas, columnas_ocultas, hoja_oculta


def _leer_xlsx(
    nombre: str,
    contenido: bytes,
    con_macros: bool = False,
    opciones: dict | None = None,
) -> tuple[list[str], list[dict], list[str]]:
    """Lee la primera hoja de un XLSX/XLSM en bruto, valores tal cual.

    Args:
        nombre: nombre del archivo, para los mensajes de error.
        contenido: bytes del archivo.
        con_macros: True si es .xlsm; las macros nunca se ejecutan ni se
            cargan, y se avisa de ello.

    Returns:
        Terna (columnas, filas, avisos); la primera fila es la cabecera y
        las fechas llegan como texto ISO.

    Raises:
        ValueError: si el archivo no es legible o la hoja está vacía.
    """
    from openpyxl import load_workbook

    # Topes del contenedor zip antes de que openpyxl descomprima nada.
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as paquete:
            _comprobar_paquete_zip(nombre, paquete)
    except zipfile.BadZipFile:
        raise _error_lectura(
            nombre,
            "no parece un Excel (.xlsx) válido. Ábrelo en tu hoja de cálculo, "
            "guárdalo de nuevo como .xlsx y vuelve a subirlo.",
        ) from None
    avisos: list[str] = []
    if con_macros:
        avisos.append(
            "Es un Excel con macros (.xlsm): se han leído los datos de la "
            "primera hoja, pero las macros no se han ejecutado ni cargado."
        )
    try:
        libro = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        indice_hoja, avisos_hoja = _hoja_elegida(
            nombre, [hoja.title for hoja in libro.worksheets], opciones
        )
        avisos.extend(avisos_hoja)
        hoja = libro.worksheets[indice_hoja]
        # La dimensión declarada puede mentir en los dos sentidos:
        # manda la extensión real de las celdas y se resetea la de
        # openpyxl, que si no recortaba la hoja a A1:A1 o la
        # rechazaba por llegar a XFD1048576 con tres filas de datos.
        # Una celda de verdad en la esquina sí se rechaza en llano.
        extension = _extension_real_xlsx(contenido, indice_hoja)
        fila_declarada = 0
        columna_declarada = 0
        max_fila_celdas = 0
        max_columna_celdas = 0
        if extension is not None:
            max_fila, max_columna, fila_declarada, columna_declarada = extension
            max_fila_celdas = max_fila
            max_columna_celdas = max_columna
            if max_fila > 2_000_001 or max_columna > 1000:
                libro.close()
                raise _error_lectura(
                    nombre,
                    f"la hoja llega hasta la fila {max_fila} y la "
                    f"columna {max_columna}, más allá del máximo "
                    "(2.000.000 de filas y 1000 columnas). Suele ser una celda "
                    "perdida muy lejos: bórrala, guarda y vuelve a subirlo.",
                )
            hoja.reset_dimensions()
            iterador = hoja.iter_rows(min_row=1, max_row=max_fila, min_col=1, max_col=max_columna)
        elif (hoja.max_row or 0) > 2_000_001 or (hoja.max_column or 0) > 1000:
            libro.close()
            raise _error_lectura(
                nombre,
                f"la hoja llega hasta la fila {hoja.max_row} y la "
                f"columna {hoja.max_column}, más allá del máximo "
                "(2.000.000 de filas y 1000 columnas). Suele ser una celda "
                "perdida muy lejos: bórrala, guarda y vuelve a subirlo.",
            )
        else:
            iterador = hoja.iter_rows()
        filas_crudas = []
        monedas: dict[str, int] = {}
        monedas_pos: dict[tuple[int, int], str] = {}
        for indice_fila, fila in enumerate(iterador):
            valores = []
            for indice_columna, celda in enumerate(fila):
                if isinstance(celda.value, int | float | datetime | time) and not isinstance(
                    celda.value, bool
                ):
                    moneda = _moneda_de_formato(
                        celda.number_format or "",
                        celda.value if isinstance(celda.value, int | float) else None,
                    )
                    if moneda is not None:
                        clave = _clave_moneda(moneda[0])
                        monedas[clave] = monedas.get(clave, 0) + 1
                        monedas_pos[(indice_fila, indice_columna)] = clave
                valores.append(_valor_xlsx(celda.value, celda.number_format))
            filas_crudas.append(valores)
        libro.close()
    except ValueError:
        raise
    except Exception:
        raise _error_lectura(
            nombre,
            "no parece un Excel (.xlsx) válido. Ábrelo en tu hoja de cálculo, "
            "guárdalo de nuevo como .xlsx y vuelve a subirlo.",
        ) from None
    extras = _extras_xlsx(contenido, indice_hoja)
    enlaces = comentarios = 0
    enlaces_fuera = comentarios_fuera = 0
    for (indice_fila, indice_columna), extra in extras.items():
        if indice_fila >= len(filas_crudas) or indice_columna >= MAX_COLUMNAS:
            # Enlace/comentario apuntando fuera de la rejilla de
            # celdas: no hay celda que lo reciba y desaparecía.
            enlaces_fuera += len(extra["enlaces"])
            comentarios_fuera += len(extra["comentarios"])
            continue
        fila = filas_crudas[indice_fila]
        if indice_columna >= len(fila):
            fila.extend([None] * (indice_columna + 1 - len(fila)))
        fila[indice_columna] = _con_enlace_y_comentario(
            fila[indice_columna], extra["enlaces"], extra["comentarios"]
        )
        enlaces += len(extra["enlaces"])
        comentarios += len(extra["comentarios"])
    abarca_fusion, rellenos = _repetir_fusionadas_xlsx(contenido, filas_crudas, indice_hoja)
    for origen in rellenos:
        # Lo repetido por la fusión también llega: cuenta igual.
        if origen in monedas_pos:
            clave = monedas_pos[origen]
            monedas[clave] = monedas.get(clave, 0) + 1
        extra_origen = extras.get(origen)
        if extra_origen:
            enlaces += len(extra_origen["enlaces"])
            comentarios += len(extra_origen["comentarios"])
    _avisos_enlace_comentario_moneda(avisos, enlaces, comentarios, monedas)
    if enlaces_fuera or comentarios_fuera:
        partes_fuera = []
        if enlaces_fuera:
            partes_fuera.append(f"{enlaces_fuera} {'enlace' if enlaces_fuera == 1 else 'enlaces'}")
        if comentarios_fuera:
            partes_fuera.append(
                f"{comentarios_fuera} {'comentario' if comentarios_fuera == 1 else 'comentarios'}"
            )
        avisos.append(
            f"Hay {' y '.join(partes_fuera)} fuera de la tabla de celdas "
            "de la hoja: no se han cargado porque no hay celda que los "
            "reciba. Muévelos a una celda de la tabla y vuelve a subirlo "
            "si los necesitas."
        )
    if abarca_fusion:
        avisos.append(
            "Hay celdas que abarcan varias columnas o filas: su valor se "
            "ha repetido en las celdas que cubren."
        )
    # Las filas vacías del final son formato de la hoja, no datos, y se
    # avisa; una fila vacía entre datos se conserva tal cual.
    vacias_finales = 0
    while filas_crudas and all(valor is None for valor in filas_crudas[-1]):
        filas_crudas.pop()
        vacias_finales += 1
    # Vacías finales declaradas más allá de la última celda (solo en
    # <row> sin celdas o en la dimensión): cuentan igual en el aviso.
    # Una dimensión desbocada (XFD1048576 con dos filas) no se carga
    # ni se rechaza, pero se declara en el aviso, no se calla.
    declaradas_extra = max(0, fila_declarada - max_fila_celdas)
    if declaradas_extra > 10_000:
        hasta = f"{fila_declarada:,}".replace(",", ".")
        avisos.append(
            f"La hoja declara una dimensión hasta la fila {hasta}, muy "
            "más allá de sus celdas con contenido: se han cargado las "
            "celdas reales y las filas vacías declaradas no se han "
            "cargado. Si alguna importaba, ponle un valor en alguna "
            "columna y vuelve a subirlo."
        )
        declaradas_extra = 0
    vacias_finales += declaradas_extra
    if vacias_finales and filas_crudas:
        # También si solo queda la cabecera: la fila vacía existía.
        avisos.append(_aviso_filas_vacias_finales(vacias_finales))
    if not filas_crudas:
        raise _error_lectura(nombre, "la hoja está vacía, no tiene ni cabecera.")
    # Columnas vacías finales: las que solo traen formato (celda con
    # estilo sin valor) no se inventan como «columna N», y las que
    # solo existen en la dimensión declarada cuentan igual en el
    # aviso. Una dimensión desbocada en columnas se declara sin
    # cargarla, como en filas.
    columnas_vacias = _recortar_columnas_vacias_finales(filas_crudas)
    declaradas_extra_columna = max(0, columna_declarada - max_columna_celdas)
    if declaradas_extra_columna > 10_000:
        hasta = f"{columna_declarada:,}".replace(",", ".")
        avisos.append(
            f"La hoja declara una dimensión hasta la columna {hasta}, "
            "muy más allá de sus celdas con contenido: se han cargado "
            "las celdas reales y las columnas vacías declaradas no se "
            "han cargado. Si alguna importaba, ponle un nombre o un "
            "valor y vuelve a subirlo."
        )
        declaradas_extra_columna = 0
    columnas_vacias += declaradas_extra_columna
    if columnas_vacias:
        avisos.append(_aviso_columnas_vacias_finales(columnas_vacias))
    columnas = _nombres_unicos(filas_crudas[0], avisos)
    filas = [
        {
            columna: campos[indice] if indice < len(campos) else None
            for indice, columna in enumerate(columnas)
        }
        for campos in filas_crudas[1:]
    ]
    ocultas = _ocultas_xlsx(
        contenido,
        indice_hoja,
        len(filas_crudas),
        max((len(fila) for fila in filas_crudas), default=0),
    )
    aviso_ocultas = _aviso_ocultas(ocultas[0], ocultas[1], hoja=ocultas[2])
    if aviso_ocultas:
        avisos.append(aviso_ocultas)
    # Celdas con fórmula: llega su último valor calculado o vacío si el
    # archivo nunca se calculó. Se avisa para que nada se pierda en silencio.
    formulas = _contar_formulas_xlsx(contenido, indice_hoja)
    if formulas:
        avisos.append(
            f"Hay {formulas} {'celda' if formulas == 1 else 'celdas'} con "
            "fórmula: ha llegado su último valor calculado, o vacío si el "
            "archivo no se había calculado. La fórmula en sí no se carga."
        )
    return columnas, filas, avisos


def _nombre_local(etiqueta: str) -> str:
    """Nombre de etiqueta XML sin su espacio de nombres."""
    return etiqueta.rsplit("}", 1)[-1] if isinstance(etiqueta, str) else ""


def _clave_libre(datos: dict, base: str) -> str:
    """Primera clave libre para ``base``: ella, «base (2)», «base (3)»…

    Sin esto, un hijo «texto» y el texto mixto del padre (o dos
    atributos de namespaces distintos con el mismo nombre local) se
    sobrescribían y uno de los valores se perdía en silencio.
    """
    if base not in datos:
        return base
    numero = 2
    while f"{base} ({numero})" in datos:
        numero += 1
    return f"{base} ({numero})"


def _clave_atributo(datos: dict, base: str, reservadas: frozenset = frozenset()) -> str:
    """Clave libre para un atributo XML sin tapar hijos ni otros atributos.

    El nombre tal cual si está libre; si choca con un hijo o con otro
    atributo del mismo nombre local (namespaces distintos), «nombre
    (atributo)», «nombre (atributo 2)»… hasta encontrar hueco.
    """
    if base not in datos and base not in reservadas:
        return base
    candidata = f"{base} (atributo)"
    numero = 2
    while candidata in datos or candidata in reservadas:
        candidata = f"{base} (atributo {numero})"
        numero += 1
    return candidata


def _poner_lista(datos: dict, clave: str, valor: Any) -> None:
    """Guarda ``valor`` en ``clave`` acumulando en lista si ya había algo."""
    if clave not in datos:
        datos[clave] = list(valor) if isinstance(valor, list) else valor
        return
    anterior = datos[clave]
    acumulado = list(anterior) if isinstance(anterior, list) else [anterior]
    acumulado.extend(valor if isinstance(valor, list) else [valor])
    datos[clave] = acumulado


def _raiz_xml(nombre: str, contenido: bytes, mensaje_invalido: str) -> Any:
    """Parsea XML con defusedxml y errores en llano, codificación incluida.

    Una declaración ``encoding="inventado"`` hacía explotar un
    ``LookupError`` sin traducir (un 500); ahora es el mismo error
    llano de lectura que un XML mal formado.
    """
    from defusedxml.common import DefusedXmlException
    from defusedxml.ElementTree import fromstring as _desde_texto

    try:
        return _desde_texto(contenido)
    except DefusedXmlException:
        raise _error_lectura(
            nombre,
            "lleva definiciones de entidades que no se aceptan por "
            "seguridad (podrían leer archivos del equipo o expandirse sin "
            "fin). Quítalas y vuelve a subirlo. No se ha cargado nada.",
        ) from None
    except LookupError:
        raise _error_lectura(
            nombre,
            "declara una codificación de texto que no se reconoce en la "
            "cabecera XML (el atributo encoding). Corrígela —lo habitual "
            "es UTF-8— o pide que regeneren el archivo. No se ha cargado nada.",
        ) from None
    except ET.ParseError:
        raise _error_lectura(nombre, mensaje_invalido) from None


def _texto_xml(elemento: ET.Element) -> str:
    """Texto de un elemento XML hoja, tal cual salvo sangría de formato.

    Si el texto lleva saltos de línea es sangría del archivo bonito y se
    recorta; sin saltos se conserva tal cual, espacios incluidos.
    """
    texto = elemento.text or ""
    return texto.strip() if "\n" in texto or "\r" in texto else texto


def _claves_hijos_xml(elemento: ET.Element) -> dict[str, str]:
    """Clave por etiqueta completa: mismo nombre local en namespaces
    distintos son datos distintos y no se funden en una lista. El
    primero conserva el nombre local; los demás llevan su namespace."""
    claves: dict[str, str] = {}
    usadas: set[str] = set()
    for hijo in elemento:
        etiqueta = hijo.tag if isinstance(hijo.tag, str) else ""
        if etiqueta in claves:
            continue
        local = _nombre_local(etiqueta)
        if local not in usadas:
            claves[etiqueta] = local
            usadas.add(local)
            continue
        namespace = etiqueta[1:].split("}", 1)[0] if etiqueta.startswith("{") else ""
        base = f"{local} ({namespace or 'sin espacio de nombres'})"
        clave = _clave_libre(dict.fromkeys(usadas), base)
        claves[etiqueta] = clave
        usadas.add(clave)
    return claves


def _dict_xml(elemento: ET.Element, contador: dict) -> Any:
    """Elemento XML anidado como dict/texto para conservarlo en una celda."""
    hijos = list(elemento)
    if not hijos and not elemento.attrib:
        return _texto_xml(elemento)
    datos: dict[str, Any] = {}
    # Los nombres de los hijos están reservados: un atributo que se
    # llama igual que un hijo (o que otro atributo de otro namespace)
    # sale con nombre propio en vez de tapar o fundirse con él.
    claves_hijos = _claves_hijos_xml(elemento)
    reservadas = frozenset(claves_hijos.values())
    for clave, valor in elemento.attrib.items():
        datos[_clave_atributo(datos, _nombre_local(clave), reservadas)] = valor
    colas: list[str] = []
    for hijo in hijos:
        clave = claves_hijos[hijo.tag]
        valor = _dict_xml(hijo, contador)
        if clave in datos:
            anterior = datos[clave]
            datos[clave] = anterior + [valor] if isinstance(anterior, list) else [anterior, valor]
        else:
            datos[clave] = valor
        # Contenido mixto: lo que sigue a un hijo («<a>1</a>cola») es
        # dato y se perdía en silencio; va con el texto del elemento.
        if hijo.tail and hijo.tail.strip():
            colas.append(hijo.tail.strip())
    texto = _texto_xml(elemento)
    if colas:
        texto = " ".join([texto.strip(), *colas]).strip()
    if texto.strip():
        # Un hijo <texto> o un atributo texto=… ya ocupan «texto»: el
        # texto mixto va a la siguiente clave libre, no lo sobrescribe.
        datos[_clave_libre(datos, "texto")] = texto
    return datos


def _leer_xml(nombre: str, contenido: bytes) -> tuple[list[str], list[dict], list[str]]:
    """Lee un XML en bruto con defusedxml: repetidos = filas.

    Mapeo: los elementos repetidos bajo la raíz son las filas (se carga
    la colección mayor y se avisa de las demás, que no se cargan); sin
    repetidos, la raíz es una sola fila. En cada fila, los hijos hoja y
    los atributos son columnas (un atributo que choca con un hijo sale
    como «nombre (atributo)»); un hijo repetido o con hijos dentro llega
    como texto JSON en su celda, avisado. El formato propio de salida
    ``<tabla><fila><columna nombre="…">`` se lee de vuelta con los
    nombres exactos (celda vacía llega como texto vacío).

    Entidades externas (XXE) y entidades que se expanden («billion
    laughs») se rechazan en llano: defusedxml no las resuelve nunca.
    """
    raiz = _raiz_xml(
        nombre, contenido, "no es un XML válido. Revisa el archivo y vuelve a subirlo."
    )
    # Un SEPA bancario llega casi siempre como .xml: se reconoce por su
    # cuerpo ISO 20022 y se lee como operaciones, no como XML genérico.
    if _tipo_sepa(raiz) is not None:
        return _leer_sepa(nombre, contenido)
    avisos: list[str] = []
    hijos_raiz = list(raiz)
    # Formato propio: ida y vuelta exacta de nombres de columna.
    # Solo es el formato propio si cada celda es «columna» con nombre;
    # un XML ajeno <tabla><fila><ciudad>… también se llama así y debe
    # leerse como XML genérico, no quedarse sin columnas.
    if (
        _nombre_local(raiz.tag) == "tabla"
        and hijos_raiz
        and all(_nombre_local(hijo.tag) == "fila" for hijo in hijos_raiz)
        and all(
            _nombre_local(celda.tag) == "columna" and "nombre" in celda.attrib
            for fila in hijos_raiz
            for celda in fila
        )
        and any(len(fila) for fila in hijos_raiz)
    ):
        # Extras fuera del formato propio (atributos o textos sueltos en
        # tabla/fila/columna, elementos dentro de una celda): se cargan
        # las celdas y se avisa de lo que no entra, nunca en silencio.
        extras: list[str] = []

        def _extra(descripcion: str) -> None:
            if descripcion not in extras:
                extras.append(descripcion)

        if raiz.attrib:
            _extra("atributos en la raíz «tabla»")
        if (raiz.text or "").strip():
            _extra("texto suelto en la raíz «tabla»")
        crudas: list[dict] = []
        for fila in hijos_raiz:
            if fila.attrib:
                _extra("atributos en elementos «fila»")
            if (fila.text or "").strip():
                _extra("texto suelto dentro de «fila»")
            if fila.tail and fila.tail.strip():
                _extra("texto suelto entre filas")
            registro: dict[str, Valor] = {}
            for celda in fila:
                if _nombre_local(celda.tag) == "columna" and "nombre" in celda.attrib:
                    if set(celda.attrib) - {"nombre"}:
                        _extra("atributos extra en «columna» además de nombre")
                    if len(celda):
                        _extra("elementos dentro de una celda «columna»")
                    if celda.tail and celda.tail.strip():
                        _extra("texto suelto tras una celda «columna»")
                    if celda.attrib["nombre"] in registro:
                        raise _error_lectura(
                            nombre,
                            f"una fila trae la columna "
                            f"«{celda.attrib['nombre']}» repetida y una "
                            "taparía a la otra. Renombra una y vuelve a "
                            "subirlo. No se ha cargado nada.",
                        )
                    registro[celda.attrib["nombre"]] = celda.text or ""
            crudas.append(registro)
        if not crudas:
            raise _error_lectura(nombre, "la tabla XML viene sin filas.")
        if extras:
            avisos.append(
                "El XML tiene la forma de una tabla exportada, pero trae "
                f"extras que no se han cargado: {', '.join(extras)}. "
                "Solo han entrado las celdas «columna» con su nombre."
            )
        contador: dict = {}
        columnas, filas = _filas_desde_objetos(crudas, contador)
        _avisos_contador(contador, avisos)
        return columnas, filas, avisos
    if not hijos_raiz and not raiz.attrib:
        raise _error_lectura(nombre, "el XML viene vacío: no trae ninguna fila.")
    # Colección repetida mayor = filas; el resto se avisa, no se carga.
    grupos: dict[str, list[ET.Element]] = {}
    for hijo in hijos_raiz:
        grupos.setdefault(hijo.tag, []).append(hijo)
    repetidos = {tag: grupo for tag, grupo in grupos.items() if len(grupo) > 1}
    if repetidos:
        tag_filas = max(repetidos, key=lambda tag: len(repetidos[tag]))
        elementos_fila = repetidos[tag_filas]
        no_cargados = [
            f"«{_nombre_local(tag)}» ({len(grupo)})"
            for tag, grupo in grupos.items()
            if tag != tag_filas
        ]
        if no_cargados:
            avisos.append(
                f"Se han cargado los {len(elementos_fila)} elementos "
                f"«{_nombre_local(tag_filas)}» como filas. Lo demás que trae el XML "
                f"({', '.join(no_cargados)}) no se ha cargado."
            )
    elif (
        len(hijos_raiz) == 1
        and (list(hijos_raiz[0]) or hijos_raiz[0].attrib)
        and not _texto_xml(raiz).strip()
        and not (hijos_raiz[0].tail and hijos_raiz[0].tail.strip())
        and not any(hijo.tail and hijo.tail.strip() for hijo in hijos_raiz[0])
    ):
        # Un solo registro envuelto («<datos><fila><nombre>…» o con
        # los datos en atributos «<datos><fila id="1" nombre="Ana"/>»):
        # la fila es el hijo y sus atributos son columnas; sin esto
        # llegaba una columna «fila» con JSON. Los atributos de la
        # raíz se repiten como contexto, igual que en la colección.
        elementos_fila = hijos_raiz
    else:
        elementos_fila = [raiz]
    contador: dict = {}
    crudas = []
    for elemento in elementos_fila:
        registro: dict[str, Any] = {}
        claves_hijos = _claves_hijos_xml(elemento)
        for hijo in elemento:
            clave = claves_hijos[hijo.tag]
            valor: Any = (
                _dict_xml(hijo, contador) if list(hijo) or hijo.attrib else _texto_xml(hijo)
            )
            if clave in registro:
                anterior = registro[clave]
                registro[clave] = (
                    anterior + [valor] if isinstance(anterior, list) else [anterior, valor]
                )
            else:
                registro[clave] = valor
            # El aviso de anidados lo cuenta _valor_celda al pasar la
            # celda a texto JSON; contarlo aquí también lo duplicaba
            # («Hay 2 valores…» por una sola celda).
        for clave_cruda, valor in elemento.attrib.items():
            # Tres atributos de namespaces distintos con el mismo nombre
            # local contra un hijo homónimo: cada uno con su columna.
            registro[_clave_atributo(registro, _nombre_local(clave_cruda))] = valor
        texto = _texto_xml(elemento)
        colas = [hijo.tail.strip() for hijo in elemento if hijo.tail and hijo.tail.strip()]
        if colas:
            texto = " ".join([texto.strip(), *colas]).strip()
        if texto.strip() and (list(elemento) or registro):
            # Fila hoja con atributos («<item id=\"1\">Ana</item>»): el
            # texto es el dato principal. Si un hijo ya se llama
            # «texto», va a la siguiente clave libre, no se pierde.
            registro[_clave_libre(registro, "texto")] = texto
        elif not registro:
            registro["valor"] = texto
        crudas.append(registro)
        if len(crudas) > MAX_FILAS:
            raise _error_lectura(
                nombre, "tiene más de 2.000.000 de filas, el máximo. No se ha cargado nada."
            )
    if repetidos or elementos_fila is hijos_raiz:
        # La raíz que envuelve la colección también trae datos: sus
        # atributos y su texto se repiten como columnas de cabecera y
        # el texto tras cada fila va en su fila. Antes se perdía todo
        # en silencio al cargar solo los elementos repetidos.
        claves_usadas = {clave for registro in crudas for clave in registro}
        nombre_raiz = _nombre_local(raiz.tag)
        contexto: dict[str, str] = {}
        for clave_cruda, valor in raiz.attrib.items():
            base = f"{nombre_raiz}@{_nombre_local(clave_cruda)}"
            contexto[_clave_libre({**dict.fromkeys(claves_usadas), **contexto}, base)] = valor
        if _texto_xml(raiz).strip():
            base = f"{nombre_raiz}.texto"
            contexto[_clave_libre({**dict.fromkeys(claves_usadas), **contexto}, base)] = _texto_xml(
                raiz
            ).strip()
        for registro in crudas:
            registro.update(contexto)
        if any(elemento.tail and elemento.tail.strip() for elemento in elementos_fila):
            clave_cola = _clave_libre(
                {clave for registro in crudas for clave in registro}, "texto tras la fila"
            )
            for registro, elemento in zip(crudas, elementos_fila, strict=True):
                if elemento.tail and elemento.tail.strip():
                    registro[clave_cola] = elemento.tail.strip()
    columnas, filas = _filas_desde_objetos(crudas, contador)
    _avisos_contador(contador, avisos)
    return columnas, filas, avisos


# Espacios de nombres OpenDocument que usa el lector ODS.
_NS_ODS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "number": "urn:oasis:names:tc:opendocument:xmlns:datastyle:1.0",
    "xlink": "http://www.w3.org/1999/xlink",
    "dc": "http://purl.org/dc/elements/1.1/",
}


def _texto_celda_ods(celda: ET.Element) -> str:
    """Texto visible de una celda ODS: párrafos unidos con salto de línea.

    Los párrafos de una lista (``text:list``) no son hijos directos de
    la celda y se perdían enteros; se recogen en orden, también los
    de listas anidadas y títulos. La anotación no es texto de la
    celda (va como comentario) y una tabla anidada no se aplana aquí.
    """
    parrafos: list[str] = []
    es_anotacion = _nombre_local(celda.tag) == "annotation"

    def _texto_parrafo(parrafo: ET.Element) -> str:
        partes: list[str] = []

        def _recoger(elemento: ET.Element) -> None:
            if elemento.text:
                partes.append(elemento.text)
            for hijo in elemento:
                etiqueta = _nombre_local(hijo.tag)
                if etiqueta == "s":
                    try:
                        espacios = int(hijo.get(f"{{{_NS_ODS['text']}}}c", "1"))
                    except ValueError:
                        espacios = 1
                    partes.append(" " * min(max(espacios, 0), 10_000))
                elif etiqueta == "tab":
                    partes.append("\t")
                elif etiqueta == "line-break":
                    partes.append("\n")
                else:
                    _recoger(hijo)
                if hijo.tail:
                    partes.append(hijo.tail)

        _recoger(parrafo)
        return "".join(partes)

    def _visitar(elemento: ET.Element) -> None:
        for hijo in elemento:
            etiqueta = _nombre_local(hijo.tag)
            if etiqueta in ("p", "h"):
                parrafos.append(_texto_parrafo(hijo))
            elif (etiqueta == "annotation" and not es_anotacion) or etiqueta == "table":
                continue
            else:
                _visitar(hijo)

    _visitar(celda)
    return "\n".join(parrafos)


_TIEMPO_ODS_RE = re.compile(r"^(-)?P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?$")


def _minutos_tiempo_ods(crudo: str) -> int | float | None:
    """Minutos de un ``office:time-value`` («PT07H30M00S»), o None.

    Entero exacto aunque las horas sean enormes: sumar por float
    cambiaba las últimas cifras o desbordaba al volver a leer una
    duración que la propia app escribió.
    """
    coincidencia = _TIEMPO_ODS_RE.match(crudo.strip())
    if not coincidencia or not any(coincidencia.groups()[1:]):
        return None
    signo, dias, horas, minutos, segundos = coincidencia.groups()
    segundos = segundos or "0"
    if "." not in segundos:
        segundos_total = (
            int(dias or 0) * 86400 + int(horas or 0) * 3600 + int(minutos or 0) * 60 + int(segundos)
        )
        if segundos_total % 60 == 0:
            total = segundos_total // 60
            return -total if signo else total
        if segundos_total > 2**53:
            return None
        total = segundos_total / 60
        return -total if signo else total
    if len((dias or "") + (horas or "")) > 15:
        return None
    total = int(dias or 0) * 1440 + int(horas or 0) * 60 + int(minutos or 0) + float(segundos) / 60
    return -total if signo else total


def _valor_celda_ods(celda: ET.Element, es_duracion: bool = False) -> Valor:
    """Valor en bruto de una celda ODS según su tipo declarado.

    Número como número, fecha como texto ISO, sí/no como booleano y
    texto tal cual (un «NO ES NUMERO» en celda de texto llega intacto).
    Una celda de tiempo llega como hora («7:30») o como duración
    («7h 30min») si su estilo es de duración o si no puede ser hora
    del día (30 h, negativa): antes llegaba el «PT07H30M00S» crudo y
    se detectaba como texto.
    """
    oficina = f"{{{_NS_ODS['office']}}}"
    tipo = celda.get(f"{oficina}value-type", "")
    if tipo in ("float", "percentage", "currency"):
        crudo = celda.get(f"{oficina}value", "")
        limpio = crudo.strip()
        if limpio.casefold() in ("inf", "+inf", "-inf", "infinity", "-infinity", "nan"):
            # Infinito/no-número como texto avisado, no como cifra.
            return _NumeroTexto(limpio, "no_finito")
        try:
            numero = float(crudo)
        except ValueError:
            return _texto_celda_ods(celda)
        if not math.isfinite(numero) or (numero == 0.0 and any(d in "123456789" for d in limpio)):
            return _NumeroTexto(limpio, "fuera_rango")
        if tipo == "float" and not re.fullmatch(r"[+-]?\d+", limpio):
            try:
                if Decimal(limpio) != Decimal(repr(numero)):
                    return _NumeroTexto(limpio, "precision")
            except Exception:
                pass
        if tipo == "percentage":
            # Calc guarda la fracción (0,285) y enseña 28,5 %: llega
            # como texto «28,5 %», igual que desde Excel.
            puntos = _numero_limpio(numero * 100)
            if isinstance(puntos, float) and puntos.is_integer():
                puntos = int(puntos)
            return repr(puntos).replace(".", ",") + " %"
        if tipo == "currency":
            # La moneda va en office:currency y se perdía: un importe
            # en dólares llegaba como número a secas. Llega escrita.
            codigo = (celda.get(f"{oficina}currency", "") or "").strip().upper()
            etiqueta = "€" if codigo == "EUR" else codigo
            if etiqueta:
                return _texto_importe_moneda(Decimal(crudo.strip()), etiqueta)
        if re.fullmatch(r"[+-]?\d+", crudo.strip()):
            # Entero tal cual viene en el XML: pasarlo por float
            # cambiaba la última cifra de los de más de 15 dígitos
            # (9007199254740993 llegaba …992) sin decir nada.
            return int(crudo)
        return numero
    if tipo == "date":
        return celda.get(f"{oficina}date-value", "") or _texto_celda_ods(celda)
    if tipo == "time":
        crudo = celda.get(f"{oficina}time-value", "")
        minutos = _minutos_tiempo_ods(crudo) if crudo else None
        if minutos is None:
            return _texto_celda_ods(celda) or crudo
        if es_duracion or minutos < 0 or minutos >= 24 * 60:
            return _texto_duracion(minutos)
        segundos_totales = minutos * 60
        horas = int(segundos_totales // 3600)
        resto = segundos_totales - horas * 3600
        minutos_resto = int(resto // 60)
        segundos = resto - minutos_resto * 60
        base = f"{horas}:{minutos_resto:02d}"
        if segundos:
            texto_seg = (
                f"{int(segundos):02d}"
                if float(segundos).is_integer()
                else f"{segundos:09.6f}".rstrip("0").rstrip(".")
            )
            base += f":{texto_seg}"
        return base
    if tipo == "boolean":
        return celda.get(f"{oficina}boolean-value", "") == "true"
    texto = _texto_celda_ods(celda)
    return texto if texto != "" or tipo == "string" else None


def _extras_celda_ods(celda: ET.Element) -> tuple[list[str], list[str]]:
    """Enlaces y comentarios de una celda ODS, sin perderlos.

    El enlace (``text:a``) llegaba solo con su texto visible y la
    anotación (``office:annotation``) desaparecía en silencio.
    """
    anotaciones = [elemento for elemento in celda.iter(f"{{{_NS_ODS['office']}}}annotation")]
    dentro_anotacion = {id(nodo) for anotacion in anotaciones for nodo in anotacion.iter()}
    enlaces = []
    for elemento in celda.iter(f"{{{_NS_ODS['text']}}}a"):
        if id(elemento) in dentro_anotacion:
            continue
        destino = elemento.get(f"{{{_NS_ODS['xlink']}}}href", "") or ""
        if destino and destino not in enlaces:
            enlaces.append(destino)
    comentarios = []
    for anotacion in anotaciones:
        texto = _texto_celda_ods(anotacion).strip()
        creador = ""
        for elemento in anotacion.iter(f"{{{_NS_ODS['dc']}}}creator"):
            creador = "".join(elemento.itertext()).strip()
            break
        comentario = f"{creador}: {texto}" if creador and texto else texto
        if comentario and comentario not in comentarios:
            comentarios.append(comentario)
    return enlaces, comentarios


def _leer_ods(
    nombre: str, contenido: bytes, opciones: dict | None = None
) -> tuple[list[str], list[dict], list[str]]:
    """Lee la primera hoja de un ODS en bruto, como el XLSX.

    Lector propio sobre zip + XML con defusedxml (el escritor ODS ya era
    manual por rendimiento): primera hoja, aviso de hojas extra y de
    celdas con fórmula (llega su último valor calculado), topes de
    contenedor antes de descomprimir y de filas/columnas al leer.
    """
    from defusedxml.common import DefusedXmlException
    from defusedxml.ElementTree import fromstring as _desde_texto

    try:
        paquete = zipfile.ZipFile(io.BytesIO(contenido))
    except zipfile.BadZipFile:
        raise _error_lectura(
            nombre,
            "no parece un ODS válido. Ábrelo en LibreOffice Calc, guárdalo "
            "de nuevo como .ods y vuelve a subirlo.",
        ) from None
    with paquete:
        _comprobar_paquete_zip(nombre, paquete)
        try:
            entrada = paquete.getinfo("content.xml")
        except KeyError:
            raise _error_lectura(
                nombre,
                "no parece un ODS válido (le falta el contenido). Ábrelo en "
                "LibreOffice Calc, guárdalo de nuevo como .ods y vuelve a subirlo.",
            ) from None
        xml = _leer_entrada_zip(nombre, paquete, entrada)
    try:
        raiz = _desde_texto(xml)
    except (DefusedXmlException, ET.ParseError):
        raise _error_lectura(
            nombre,
            "no parece un ODS válido o lleva definiciones no aceptadas por "
            "seguridad. Guárdalo de nuevo como .ods y vuelve a subirlo.",
        ) from None
    tablas = raiz.findall(".//table:table", _NS_ODS)
    if not tablas:
        raise _error_lectura(nombre, "el ODS no trae ninguna hoja con datos.")
    avisos: list[str] = []
    tabla_ns = f"{{{_NS_ODS['table']}}}"
    indice_hoja, avisos_hoja = _hoja_elegida(
        nombre,
        [tabla.get(f"{tabla_ns}name", "sin nombre") for tabla in tablas],
        opciones,
    )
    avisos.extend(avisos_hoja)
    # Estilos de celda cuyo formato de tiempo es duración (sin recortar
    # a 24 h): distinguen «7h 30min» de la hora del día «7:30».
    estilo_ns = f"{{{_NS_ODS['style']}}}"
    numero_ns = f"{{{_NS_ODS['number']}}}"
    formatos_duracion = {
        elemento.get(f"{estilo_ns}name")
        for elemento in raiz.iter(f"{numero_ns}time-style")
        if elemento.get(f"{numero_ns}truncate-on-overflow") == "false"
    }
    estilos_duracion = {
        elemento.get(f"{estilo_ns}name")
        for elemento in raiz.iter(f"{estilo_ns}style")
        if elemento.get(f"{estilo_ns}data-style-name") in formatos_duracion
    }
    formulas = 0
    filas_ocultas_ods = 0
    columnas_ocultas_ods = 0
    hoja_oculta_ods = tablas[indice_hoja].get(f"{tabla_ns}visibility") == "collapse"
    for columna_xml in tablas[indice_hoja].iter(f"{tabla_ns}table-column"):
        if columna_xml.get(f"{tabla_ns}visibility") == "collapse":
            try:
                columnas_ocultas_ods += max(
                    1, int(columna_xml.get(f"{tabla_ns}number-columns-repeated", "1"))
                )
            except ValueError:
                columnas_ocultas_ods += 1
    enlaces_ods = comentarios_ods = 0
    monedas_ods: dict[str, int] = {}
    contador_ods: dict = {}
    filas_crudas: list[list] = []
    vacias_pendientes = 0
    # Ancho declarado (con celdas repetidas) frente a ancho con algo:
    # la diferencia son columnas vacías finales, que desaparecían
    # mudas al recortar cada fila por la derecha.
    ancho_declarado_ods = 0
    ancho_con_datos_ods = 0
    # Celdas cubiertas por una fusión: posición lógica -> valor que se
    # repite, como en XLSX y en el HTML con colspan/rowspan.
    pendientes_fusion: dict[tuple[int, int], Valor] = {}
    abarca_fusion = False
    fila_logica = 0
    for fila_xml in tablas[indice_hoja].iter(f"{tabla_ns}table-row"):
        # iter() también entra en tablas anidadas; las filas directas e
        # indirectas de la primera hoja se tratan igual, sin perder datos.
        try:
            repeticiones = max(1, int(fila_xml.get(f"{tabla_ns}number-rows-repeated", "1")))
        except ValueError:
            raise _error_lectura(
                nombre,
                "la primera hoja trae repeticiones de filas que no se "
                "entienden. Ábrelo en tu hoja de cálculo, guárdalo de nuevo "
                "y vuelve a subirlo. No se ha cargado nada.",
            ) from None
        fila_actual = fila_logica
        fila_logica += repeticiones
        celdas: list[Valor] = []
        posicion_declarada = 0
        # Cuentas de esta fila: solo se suman si la fila se carga, y
        # multiplicadas por repeticiones/columnas repetidas/fusión,
        # que es lo que de verdad llega a la salida.
        fila_formulas = fila_enlaces = fila_comentarios = 0
        fila_monedas: dict[str, int] = {}
        fila_contador: dict = {}
        for celda in fila_xml:
            if _nombre_local(celda.tag) not in ("table-cell", "covered-table-cell"):
                continue
            con_formula = bool(celda.get(f"{tabla_ns}formula"))
            try:
                repite = max(1, int(celda.get(f"{tabla_ns}number-columns-repeated", "1")))
                abarca_filas = max(1, int(celda.get(f"{tabla_ns}number-rows-spanned", "1")))
                abarca_columnas = max(1, int(celda.get(f"{tabla_ns}number-columns-spanned", "1")))
            except ValueError:
                raise _error_lectura(
                    nombre,
                    "la primera hoja trae repeticiones de columnas que "
                    "no se entienden. Ábrelo en tu hoja de cálculo, guárdalo "
                    "de nuevo y vuelve a subirlo. No se ha cargado nada.",
                ) from None
            posicion_declarada += repite
            valor = _valor_celda_ods(celda, celda.get(f"{tabla_ns}style-name") in estilos_duracion)
            enlaces_celda, comentarios_celda = _extras_celda_ods(celda)
            if enlaces_celda or comentarios_celda:
                valor = _con_enlace_y_comentario(valor, enlaces_celda, comentarios_celda)
            if len(celdas) + repite > MAX_COLUMNAS + 1:
                # Una celda perdida muy lejos no debe materializar la hoja.
                if valor is not None:
                    raise _error_lectura(
                        nombre,
                        "la primera hoja llega más allá de la columna 1000, "
                        "el máximo. Suele ser una celda perdida muy lejos: "
                        "bórrala, guarda y vuelve a subirlo.",
                    )
                repite = max(0, MAX_COLUMNAS + 1 - len(celdas))
            cubierta = _nombre_local(celda.tag) == "covered-table-cell"
            if not cubierta and repite:
                factor = repite * repeticiones
                if abarca_filas > 1 or abarca_columnas > 1:
                    factor *= abarca_filas * abarca_columnas
                if con_formula:
                    fila_formulas += factor
                fila_enlaces += len(enlaces_celda) * factor
                fila_comentarios += len(comentarios_celda) * factor
                if isinstance(valor, _NumeroTexto):
                    fila_contador[valor.motivo] = fila_contador.get(valor.motivo, 0) + factor
                    valor = str(valor)
                if celda.get(f"{{{_NS_ODS['office']}}}value-type") == "currency":
                    codigo_moneda = (
                        (celda.get(f"{{{_NS_ODS['office']}}}currency", "") or "").strip().upper()
                    )
                    if codigo_moneda:
                        fila_monedas[codigo_moneda] = fila_monedas.get(codigo_moneda, 0) + factor
            for _desplazamiento in range(repite):
                columna_actual = len(celdas)
                if cubierta:
                    # La cubierta llega vacía: vale lo que la fusión
                    # repite sobre ella, si lo hay.
                    celdas.append(pendientes_fusion.pop((fila_actual, columna_actual), valor))
                else:
                    celdas.append(valor)
                    if abarca_filas > 1 or abarca_columnas > 1:
                        abarca_fusion = True
                        for abajo in range(abarca_filas):
                            for derecha in range(abarca_columnas):
                                if abajo or derecha:
                                    pendientes_fusion[
                                        (fila_actual + abajo, columna_actual + derecha)
                                    ] = valor
        ancho_declarado_ods = max(ancho_declarado_ods, posicion_declarada)
        con_algo = len(celdas)
        while con_algo and _es_celda_vacia(celdas[con_algo - 1]):
            con_algo -= 1
        ancho_con_datos_ods = max(ancho_con_datos_ods, con_algo)
        while celdas and celdas[-1] is None:
            celdas.pop()
        if not celdas:
            if repeticiones == 1:
                # Fila vacía escrita tal cual: entra y, si queda al
                # final, se avisa de que no se carga.
                if vacias_pendientes:
                    filas_crudas.extend([[]] * vacias_pendientes)
                    vacias_pendientes = 0
                filas_crudas.append([])
                continue
            # Vacías repetidas (LibreOffice repite el resto de la hoja):
            # solo cuentan si después viene una fila con datos.
            vacias_pendientes += repeticiones
            continue
        if fila_xml.get(f"{tabla_ns}visibility") == "collapse":
            filas_ocultas_ods += repeticiones
        formulas += fila_formulas
        enlaces_ods += fila_enlaces
        comentarios_ods += fila_comentarios
        for clave_moneda, cuenta_moneda in fila_monedas.items():
            monedas_ods[clave_moneda] = monedas_ods.get(clave_moneda, 0) + cuenta_moneda
        for clave_contador, cuenta_contador in fila_contador.items():
            contador_ods[clave_contador] = contador_ods.get(clave_contador, 0) + cuenta_contador
        if vacias_pendientes:
            if len(filas_crudas) + vacias_pendientes > MAX_FILAS + 1:
                raise _error_lectura(
                    nombre,
                    "tiene más de 2.000.000 de filas, el máximo. No se ha cargado nada.",
                )
            filas_crudas.extend([[]] * vacias_pendientes)
            vacias_pendientes = 0
        if len(filas_crudas) + repeticiones > MAX_FILAS + 1:
            raise _error_lectura(
                nombre,
                "tiene más de 2.000.000 de filas, el máximo. No se ha cargado nada.",
            )
        filas_crudas.extend([list(celdas) for _ in range(repeticiones)])
    if formulas:
        avisos.append(
            f"Hay {formulas} {'celda' if formulas == 1 else 'celdas'} con "
            "fórmula: ha llegado su último valor calculado, o vacío si el "
            "archivo no se había calculado. La fórmula en sí no se carga."
        )
    if abarca_fusion:
        avisos.append(
            "Hay celdas que abarcan varias columnas o filas: su valor se "
            "ha repetido en las celdas que cubren."
        )
    _avisos_enlace_comentario_moneda(avisos, enlaces_ods, comentarios_ods, monedas_ods)
    aviso_ocultas = _aviso_ocultas(
        filas_ocultas_ods,
        min(columnas_ocultas_ods, max((len(f) for f in filas_crudas), default=0)),
        hoja=hoja_oculta_ods,
    )
    if aviso_ocultas:
        avisos.append(aviso_ocultas)
    _avisos_contador(contador_ods, avisos)
    # Filas y columnas vacías finales repetidas: cuentan en el aviso
    # como las escritas tal cual. El resto de la hoja que LibreOffice
    # repite siempre (un millón de filas, miles de columnas) es el
    # formato del ODS, no un aviso en cada archivo: por encima de
    # 10.000 se entiende resto de hoja y no se avisa.
    if 0 < vacias_pendientes <= 10_000 and filas_crudas:
        avisos.append(_aviso_filas_vacias_finales(vacias_pendientes))
    columnas_vacias_ods = ancho_declarado_ods - ancho_con_datos_ods
    if 0 < columnas_vacias_ods <= 10_000 and filas_crudas:
        avisos.append(_aviso_columnas_vacias_finales(columnas_vacias_ods))
    columnas, filas, avisos_tabla = _tabla_desde_filas_crudas(nombre, filas_crudas, "la hoja")
    return columnas, filas, avisos + avisos_tabla


def _leer_xls(
    nombre: str, contenido: bytes, opciones: dict | None = None
) -> tuple[list[str], list[dict], list[str]]:
    """Lee la primera hoja de un Excel antiguo (.xls) en bruto con xlrd.

    Fechas como texto ISO, hora del día como hora, duración («[h]:mm»)
    como «7h 30min», porcentaje como «28,5 %» y sí/no como booleano,
    igual que en XLSX; una celda de error llega como su texto
    («#DIV/0!») y las celdas fusionadas repiten su valor en las que
    cubren, avisado. Sin leer los formatos, la duración llegaba como
    fecha de 1900, la hora como «1899-12-31T07:30:00», el porcentaje
    como la fracción 0,285 y la fusionada dejaba huecos en silencio.
    Nunca se escribe .xls: es formato heredado, solo entrada.
    """
    import xlrd

    avisos = [
        "Es un Excel antiguo (.xls): se ha leído la primera hoja y las "
        "fórmulas, si las hay, llegan con su último valor calculado."
    ]
    try:
        # formatting_info: sin él xlrd no expone ni el formato de cada
        # celda ni las celdas fusionadas.
        libro = xlrd.open_workbook(file_contents=contenido, formatting_info=True)
    except Exception:
        try:
            libro = xlrd.open_workbook(file_contents=contenido)
        except Exception:
            raise _error_lectura(
                nombre,
                "no parece un Excel antiguo (.xls) válido. Ábrelo en tu hoja de "
                "cálculo, guárdalo como .xlsx y vuelve a subirlo.",
            ) from None
        avisos.append(
            "No se han podido leer los formatos ni las celdas fusionadas de "
            "este .xls: los valores llegan, pero una duración, un porcentaje "
            "o una celda que abarca varias puede venir sin su forma. Si algo "
            "sale raro, guárdalo como .xlsx y vuelve a subirlo."
        )
    indice_hoja, avisos_hoja = _hoja_elegida(
        nombre, [libro.sheet_by_index(i).name for i in range(libro.nsheets)], opciones
    )
    avisos.extend(avisos_hoja)
    hoja = libro.sheet_by_index(indice_hoja)
    fusionadas = list(getattr(hoja, "merged_cells", []) or [])
    nfilas = max([hoja.nrows] + [rhi for _rlo, rhi, _clo, _chi in fusionadas])
    ncolumnas = max([hoja.ncols] + [chi for _rlo, _rhi, _clo, chi in fusionadas])
    if nfilas > MAX_FILAS + 1 or ncolumnas > MAX_COLUMNAS:
        raise _error_lectura(
            nombre,
            "la primera hoja pasa del máximo (2.000.000 de filas y 1000 "
            "columnas). No se ha cargado nada.",
        )

    def formato_de(fila: int, columna: int) -> str:
        try:
            xf = libro.xf_list[hoja.cell_xf_index(fila, columna)]
            formato = libro.format_map.get(xf.format_key)
            return formato.format_str if formato is not None else ""
        except Exception:
            return ""

    filas_crudas: list[list] = []
    monedas_xls: dict[str, int] = {}
    for indice_fila in range(nfilas):
        celdas: list[Valor] = []
        for indice_columna in range(ncolumnas):
            if indice_fila >= hoja.nrows or indice_columna >= hoja.ncols:
                celdas.append(None)
                continue
            tipo = hoja.cell_type(indice_fila, indice_columna)
            valor = hoja.cell_value(indice_fila, indice_columna)
            formato = formato_de(indice_fila, indice_columna)
            if tipo == xlrd.XL_CELL_EMPTY or tipo == xlrd.XL_CELL_BLANK:
                celdas.append(None)
            elif tipo == xlrd.XL_CELL_DATE and isinstance(valor, int | float):
                if (moneda := _moneda_de_formato(formato, valor)) is not None:
                    # Código de moneda sin comillas: xlrd también lo
                    # clasifica fecha por las letras del código.
                    clave_moneda = _clave_moneda(moneda[0])
                    monedas_xls[clave_moneda] = monedas_xls.get(clave_moneda, 0) + 1
                    celdas.append(_valor_xlsx(valor, formato))
                elif re.search(r"\[[hms]\]", formato.lower()):
                    # Duración transcurrida: fracción de día, también
                    # más de 24 h o negativa; no es una fecha de 1900.
                    celdas.append(_texto_duracion(float(valor) * 1440))
                elif 0 <= float(valor) < 1:
                    # Solo hora del día: xldate lo da como 1899-12-31
                    # con esa hora y se detectaba fecha-hora.
                    segundos = round(float(valor) * 86400)
                    horas, resto = divmod(segundos, 3600)
                    minutos, segundos_resto = divmod(resto, 60)
                    base = f"{horas}:{minutos:02d}"
                    celdas.append(base + (f":{segundos_resto:02d}" if segundos_resto else ""))
                else:
                    try:
                        momento = xlrd.xldate_as_datetime(valor, libro.datemode)
                    except Exception:
                        celdas.append(str(valor))
                    else:
                        celdas.append(_valor_xlsx(momento, formato))
            elif tipo == xlrd.XL_CELL_BOOLEAN:
                celdas.append(bool(valor))
            elif tipo == xlrd.XL_CELL_ERROR:
                celdas.append(xlrd.error_text_from_code.get(valor, "#ERROR"))
            elif isinstance(valor, float) and "%" in formato:
                # Porcentaje de Excel: guarda la fracción (0,285).
                celdas.append(_valor_xlsx(valor, formato))
            elif (
                isinstance(valor, float)
                and (moneda := _moneda_de_formato(formato, valor)) is not None
            ):
                # Moneda del .xls: como en XLSX, llega escrita y
                # avisada; antes era un número a secas que se sumaba
                # con cualquier moneda sin señal.
                clave_moneda = _clave_moneda(moneda[0])
                monedas_xls[clave_moneda] = monedas_xls.get(clave_moneda, 0) + 1
                celdas.append(_valor_xlsx(valor, formato))
            elif isinstance(valor, float) and valor.is_integer():
                celdas.append(int(valor))
            else:
                celdas.append(valor)
        filas_crudas.append(celdas)
    abarca_fusion = False
    for rlo, rhi, clo, chi in fusionadas:
        if rhi - rlo <= 1 and chi - clo <= 1:
            continue
        abarca_fusion = True
        valor = filas_crudas[rlo][clo]
        for fila in range(rlo, rhi):
            for columna in range(clo, chi):
                if filas_crudas[fila][columna] is None:
                    filas_crudas[fila][columna] = valor
    if abarca_fusion:
        avisos.append(
            "Hay celdas que abarcan varias columnas o filas: su valor se "
            "ha repetido en las celdas que cubren."
        )
    _avisos_enlace_comentario_moneda(avisos, 0, 0, monedas_xls)
    columnas, filas, avisos_tabla = _tabla_desde_filas_crudas(
        nombre, filas_crudas, "la primera hoja"
    )
    return columnas, filas, avisos + avisos_tabla


def _leer_yaml(
    nombre: str, contenido: bytes, opciones: dict | None = None
) -> tuple[list[str], list[dict], list[str]]:
    """Lee un YAML en bruto con ``safe_load`` (nunca código del archivo).

    Lista de objetos, o mapa con una lista de objetos dentro (avisando
    la clave; varias listas, elección ``clave_json``). YAML convierte
    algunos escalares al leer (``yes/no/on/off`` a sí/no, fechas a fecha,
    ``0123`` a número octal): llegan ya convertidos y se avisa en llano
    para que nada se transforme en silencio. Una etiqueta de Python
    (``!!python/object`` y similares) se rechaza: ejecutaría código.
    """
    import yaml

    texto = _decodificar_texto(nombre, contenido, "YAML")
    if not texto.strip():
        raise _error_lectura(nombre, "está vacío: no trae ninguna fila.")
    # Bomba de alias: el tamaño expandido se calcula sobre el grafo de
    # nodos (con memoria por nodo) antes de construir los objetos.
    try:
        nodo = yaml.compose(texto)
    except yaml.YAMLError:
        raise _error_lectura(
            nombre, "no es un YAML válido. Revisa el archivo y vuelve a subirlo."
        ) from None
    if nodo is None:
        raise _error_lectura(nombre, "está vacío: no trae ninguna fila.")
    tamanos: dict[int, int] = {}

    def _expandido(actual: Any, profundidad: int = 0) -> int:
        if profundidad > 200:
            raise _error_lectura(
                nombre,
                "está anidado demasiado profundo para leerlo. "
                "Simplifica el archivo y vuelve a subirlo.",
            )
        if id(actual) in tamanos:
            return tamanos[id(actual)]
        total = 1
        if isinstance(actual, yaml.MappingNode):
            for clave, valor in actual.value:
                total += _expandido(clave, profundidad + 1) + _expandido(valor, profundidad + 1)
                if total > 10_000_000:
                    break
        elif isinstance(actual, yaml.SequenceNode):
            for valor in actual.value:
                total += _expandido(valor, profundidad + 1)
                if total > 10_000_000:
                    break
        tamanos[id(actual)] = total
        return total

    # Claves repetidas en un mapa YAML: safe_load se quedaría con la
    # última y la otra se perdería en silencio. Se rechaza en llano.
    # La comparación es sobre la clave ya convertida, no sobre su
    # escritura: «yes» y «true» son la misma clave, y «true» y «1»
    # también (en Python True == 1), igual que «1» y «1.0».
    visitados: set[int] = set()
    constructor = yaml.SafeLoader("")
    constructores = {
        "tag:yaml.org,2002:bool": constructor.construct_yaml_bool,
        "tag:yaml.org,2002:int": constructor.construct_yaml_int,
        "tag:yaml.org,2002:float": constructor.construct_yaml_float,
        "tag:yaml.org,2002:null": constructor.construct_yaml_null,
        "tag:yaml.org,2002:str": constructor.construct_yaml_str,
        "tag:yaml.org,2002:timestamp": constructor.construct_yaml_timestamp,
    }

    def _marca_clave(clave: Any) -> tuple[str, Any]:
        construir = constructores.get(clave.tag)
        if construir is None:
            return (clave.tag, clave.value)
        try:
            convertida = construir(clave)
        except Exception:
            return (clave.tag, clave.value)
        if isinstance(convertida, bool | int | float):
            if isinstance(convertida, float) and math.isnan(convertida):
                return ("numero", "nan")
            return (
                "numero",
                Decimal(int(convertida))
                if isinstance(convertida, bool)
                else Decimal(str(convertida)),
            )
        return (type(convertida).__name__, convertida)

    def _sin_claves_repetidas(actual: Any) -> None:
        if id(actual) in visitados:
            return
        visitados.add(id(actual))
        if isinstance(actual, yaml.MappingNode):
            vistas: dict[tuple[str, Any], str] = {}
            for clave, valor in actual.value:
                if isinstance(clave, yaml.ScalarNode):
                    marca = _marca_clave(clave)
                    if marca in vistas:
                        antes = vistas[marca]
                        como = (
                            f"«{clave.value}» repetida"
                            if antes == clave.value
                            else f"las claves «{antes}» y «{clave.value}», "
                            "que al leerlas son la misma clave"
                        )
                        raise _error_lectura(
                            nombre,
                            f"trae {como} en un objeto YAML y un valor "
                            "taparía al otro. Deja una sola en el archivo "
                            "y vuelve a subirlo. No se ha cargado nada.",
                        )
                    vistas[marca] = clave.value
                _sin_claves_repetidas(clave)
                _sin_claves_repetidas(valor)
        elif isinstance(actual, yaml.SequenceNode):
            for valor in actual.value:
                _sin_claves_repetidas(valor)

    _sin_claves_repetidas(nodo)
    if _expandido(nodo) > 10_000_000:
        raise _error_lectura(
            nombre,
            "al expandir sus referencias internas crece demasiado y se ha "
            "rechazado por seguridad. No se ha cargado nada.",
        )

    class _CargadorYaml(yaml.SafeLoader):
        """SafeLoader que no redondea ni convierte .inf/.nan en silencio."""

    def _flotante_yaml(cargador, nodo):
        literal = nodo.value.replace("_", "")
        limpio = literal.strip().lower()
        if limpio in (".inf", "+.inf", "-.inf", ".nan"):
            return _NumeroTexto(nodo.value, "no_finito")
        if ":" in literal:  # sexagesimal (1:30.0): lo de siempre, avisado
            return yaml.SafeLoader.construct_yaml_float(cargador, nodo)
        try:
            numero = float(literal)
        except ValueError:
            return yaml.SafeLoader.construct_yaml_float(cargador, nodo)
        if not math.isfinite(numero) or (numero == 0.0 and any(d in "123456789" for d in literal)):
            return _NumeroTexto(nodo.value, "fuera_rango")
        try:
            if Decimal(literal) != Decimal(repr(numero)):
                return _NumeroTexto(nodo.value, "precision")
        except Exception:
            pass
        return numero

    _CargadorYaml.add_constructor("tag:yaml.org,2002:float", _flotante_yaml)
    try:
        datos = yaml.load(texto, Loader=_CargadorYaml)
    except yaml.constructor.ConstructorError as fallo:
        if "unhashable" in str(fallo):
            raise _error_lectura(
                nombre,
                "trae una clave que no se puede usar como nombre de "
                "columna (por ejemplo un conjunto «!!set» como clave). "
                "Cámbiala por un texto y vuelve a subirlo. "
                "No se ha cargado nada.",
            ) from None
        raise _error_lectura(
            nombre,
            "lleva etiquetas especiales que podrían ejecutar código y se "
            "ha rechazado por seguridad. Quítalas y vuelve a subirlo. "
            "No se ha cargado nada.",
        ) from None
    except (yaml.YAMLError, RecursionError):
        raise _error_lectura(
            nombre, "no es un YAML válido. Revisa el archivo y vuelve a subirlo."
        ) from None
    if not _texto_guardable(datos):
        raise _error_lectura(
            nombre,
            "lleva caracteres que no se pueden guardar como texto. "
            "Revisa el archivo y vuelve a subirlo.",
        )
    crudas, avisos, clave_elegida = _lista_de_objetos_elegida(nombre, datos, opciones, "YAML")
    # Conversiones propias de YAML: se avisan, no se esconden. Se miran
    # los nodos de lo cargado (claves incluidas, también en formato
    # «flow» {a: yes} y dentro de valores anidados), no el texto con
    # expresiones regulares: la regex solo veía «clave: valor» al final
    # de línea y se le escapaban flow, claves y anidados.
    subarbol = nodo
    clave_raiz_nodo = None
    if clave_elegida is not None and isinstance(nodo, yaml.MappingNode):
        if isinstance(clave_elegida, bool | int | float):
            marca_elegida: tuple[str, Any] = (
                "numero",
                Decimal(int(clave_elegida))
                if isinstance(clave_elegida, bool)
                else Decimal(str(clave_elegida)),
            )
        else:
            marca_elegida = (type(clave_elegida).__name__, clave_elegida)
        for clave_nodo, valor_nodo in nodo.value:
            if (
                isinstance(clave_nodo, yaml.ScalarNode)
                and _marca_clave(clave_nodo) == marca_elegida
            ):
                subarbol = valor_nodo
                clave_raiz_nodo = clave_nodo
                break

    def _convierte(actual: Any, vistos: set[int]) -> bool:
        if id(actual) in vistos:
            return False
        vistos.add(id(actual))
        if isinstance(actual, yaml.MappingNode):
            return any(
                (isinstance(clave, yaml.ScalarNode) and clave.tag.endswith(":merge"))
                or _convierte(clave, vistos)
                or _convierte(valor, vistos)
                for clave, valor in actual.value
            )
        if isinstance(actual, yaml.SequenceNode):
            return any(_convierte(valor, vistos) for valor in actual.value)
        if not isinstance(actual, yaml.ScalarNode):
            return False
        valor = actual.value
        if actual.tag == "tag:yaml.org,2002:bool":
            return valor.lower() in ("yes", "no", "on", "off")
        if actual.tag == "tag:yaml.org,2002:int":
            return bool(
                re.fullmatch(r"[-+]?0[0-7]+", valor)
                or re.fullmatch(r"[-+]?0[xX][0-9a-fA-F_]+", valor)
                or re.fullmatch(r"[-+]?0[bB][01_]+", valor)
                or re.fullmatch(r"[-+]?[0-9][0-9_]*(:[0-5]?[0-9])+", valor)
                or "_" in valor
            )
        if actual.tag == "tag:yaml.org,2002:float":
            if re.fullmatch(r"[-+]?\.(inf|Inf|INF|nan|NaN|NAN)", valor) or "_" in valor:
                return True
            if re.fullmatch(r"[-+]?[0-9][0-9_]*(:[0-5]?[0-9])+\.[0-9_]*", valor):
                return True
            try:
                numero = float(valor.replace("_", ""))
            except ValueError:
                return False
            # 1.0e+400 desborda a infinito y 1.0e-400 se hunde a cero:
            # el literal no llega tal cual y hay que decirlo.
            return math.isinf(numero) or (
                numero == 0.0 and any(digito in "123456789" for digito in valor)
            )
        if actual.tag == "tag:yaml.org,2002:timestamp":
            return True
        if actual.tag == "tag:yaml.org,2002:null":
            return valor == "~"
        return False

    convierte = _convierte(subarbol, set()) or (
        clave_raiz_nodo is not None and _convierte(clave_raiz_nodo, set())
    )
    if convierte:
        avisos.append(
            "YAML convierte algunos valores al leerlos (yes/no/on/off pasan "
            "a sí/no, también como clave; las fechas llegan como fecha; "
            "un número como 0123 se lee en octal y 0x10/0b101 en "
            "hexadecimal/binario; una hora como 7:30 llega como 450 "
            "minutos; .inf/.nan llegan como texto; un número fuera "
            "de rango como 1.0e+400 llega infinito; «~» llega vacío y "
            "«<<» mezcla las claves de otro objeto): han llegado ya "
            "convertidos. Si en el archivo eran texto, ponlos entre "
            "comillas y vuelve a subirlo."
        )
    contador: dict = {}
    columnas, filas = _filas_desde_objetos(crudas, contador)
    _avisos_contador(contador, avisos)
    return columnas, filas, avisos


class _AnalizadorTablasHtml(HTMLParser):
    """Recoge las tablas de un HTML sin ejecutar nada (scripts fuera).

    Cada tabla lleva su contexto en una pila (fila, celda, pie, título),
    así una tabla dentro de una celda no rompe la fila que la contiene:
    su contenido llega como texto en esa celda (filas separadas por
    saltos de línea y celdas por « | ») y se cuenta para avisar. Los
    bloques (párrafos, divisiones, elementos de lista…) se separan con
    un salto de línea en vez de pegarse («uno» y «dos» no son
    «unodos»); un ``select`` llega con su opción elegida, un ``input``
    con su valor y una imagen con su texto alternativo, contados para
    avisar de que eran controles, no texto de la celda.
    """

    _BLOQUES = frozenset(
        {
            "p",
            "div",
            "li",
            "ul",
            "ol",
            "dl",
            "dt",
            "dd",
            "blockquote",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "section",
            "article",
            "header",
            "footer",
            "main",
            "aside",
            "nav",
            "figure",
            "figcaption",
            "fieldset",
            "form",
            "address",
            "pre",
            "details",
            "summary",
        }
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        # Tablas de primer nivel: {filas, pie, titulo}. Las anidadas en
        # una celda no entran aquí: su texto va a la celda que las lleva.
        self.tablas: list[dict] = []
        self._pila: list[dict] = []
        self._ignorando = 0
        self._select: dict | None = None
        self._enlaces: list[dict] = []

    def _contexto(self) -> dict | None:
        return self._pila[-1] if self._pila else None

    def _celda(self) -> list | None:
        contexto = self._contexto()
        return contexto["celda"] if contexto else None

    def _escribir(self, celda: list, texto: str) -> None:
        """Añade texto a una celda, con el salto de bloque pendiente."""
        if celda[4] and texto.strip():
            celda[0].append("\n")
            celda[4] = False
        elif celda[4] and not texto.strip():
            return  # sangría entre bloques: es formato, no dato
        celda[0].append(texto)

    def _separar_bloque(self) -> None:
        celda = self._celda()
        if celda is not None and any(parte.strip() for parte in celda[0]):
            celda[4] = True

    def _contar(self, contexto: dict, clave: str) -> None:
        """Cuenta solo lo que llega a la salida: el pie (tfoot) no se carga."""
        if not contexto.get("en_pie"):
            contexto["contadores"][clave] = contexto["contadores"].get(clave, 0) + 1

    def _cerrar_opcion(self) -> None:
        if self._select is not None and self._select["opcion"] is not None:
            self._select["opciones"].append(self._select["opcion"])
            self._select["opcion"] = None

    def _cerrar_celda_titulo(self, contexto: dict) -> None:
        """Añade el título (tooltip) de la celda como comentario visible."""
        celda = contexto.get("celda")
        if celda is not None and len(celda) > 5 and celda[5]:
            visible = "".join(celda[0]).strip()
            if celda[5] != visible:
                self._contar(contexto, "comentarios")
                self._escribir(celda, f" [Comentario: {celda[5]}]")
            celda[5] = ""

    def handle_comment(self, data: str) -> None:
        """Un comentario HTML en una celda llega escrito, no se pierde."""
        if self._ignorando:
            return
        contexto = self._contexto()
        celda = self._celda()
        texto = data.strip()
        if contexto is not None and celda is not None and texto:
            self._contar(contexto, "comentarios")
            self._escribir(celda, f" [Comentario: {texto}]")

    def cerrar(self) -> None:
        """Cierra tablas sin cerrar al final del archivo, sin perderlas."""
        while self._pila:
            self.handle_endtag("table")

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in ("script", "style"):
            self._ignorando += 1
            return
        if self._ignorando:
            return
        atributos = dict(attrs)
        contexto = self._contexto()
        estilo_oculto = (atributos.get("style") or "").replace(" ", "").lower()
        oculto = (
            "hidden" in atributos
            or "display:none" in estilo_oculto
            or "visibility:hidden" in estilo_oculto
        )
        if tag == "table":
            celda_padre = self._celda()
            # Los contadores van a la tabla de primer nivel que la
            # contiene: avisar de controles de una tabla no cargada
            # sería decir que llegaron cuando no llegaron.
            contadores = (
                self._pila[-1]["contadores"]
                if celda_padre is not None
                else {
                    "anidadas": 0,
                    "controles": 0,
                    "imagenes_alt": 0,
                    "imagenes_sin_alt": 0,
                    "enlaces": 0,
                    "comentarios": 0,
                    "filas_ocultas": 0,
                    "celdas_ocultas": 0,
                    "columnas_ocultas": 0,
                    "filas_pie_ocultas": 0,
                    "tabla_oculta": 0,
                }
            )
            nuevo = {
                "filas": [],
                "grupos_fila": [],
                "grupo_actual": 0,
                "filas_pie": [],
                "titulo": "",
                "fila": None,
                "celda": None,
                "en_pie": 1
                if celda_padre is not None and len(celda_padre) > 6 and celda_padre[6]
                else 0,
                "en_titulo": False,
                "titulo_partes": [],
                "celda_padre": celda_padre,
                "contadores": contadores,
                "grupos_ocultos": [],
                "colgroup_oculto": 0,
            }
            if celda_padre is not None:
                if not self._pila[-1].get("en_pie"):
                    contadores["anidadas"] += 1
            else:
                if oculto:
                    contadores["tabla_oculta"] = 1
                self.tablas.append(nuevo)
            self._pila.append(nuevo)
        elif contexto is None:
            return
        elif tag == "caption":
            contexto["en_titulo"] = True
            contexto["titulo_partes"] = []
        elif tag == "colgroup":
            if oculto:
                contexto["colgroup_oculto"] += 1
        elif tag == "col":
            if oculto or contexto.get("colgroup_oculto"):
                try:
                    span = max(1, min(1000, int(atributos.get("span") or 1)))
                except ValueError:
                    span = 1
                contexto["contadores"]["columnas_ocultas"] = (
                    contexto["contadores"].get("columnas_ocultas", 0) + span
                )
        elif tag == "tfoot":
            contexto["en_pie"] += 1
            contexto["grupo_actual"] += 1
            contexto["grupos_ocultos"].append(oculto)
        elif tag in ("thead", "tbody"):
            # Cada grupo de filas es suyo: un rowspan="0" abarca
            # hasta el final de SU grupo, no de la tabla entera.
            contexto["grupo_actual"] += 1
            contexto["grupos_ocultos"].append(oculto)
        elif tag == "tr":
            # Fila oculta ella o por su grupo (thead/tbody/tfoot
            # hidden): llega igual, pero contada.
            if oculto or any(contexto.get("grupos_ocultos") or []):
                if contexto["en_pie"]:
                    contexto["contadores"]["filas_pie_ocultas"] = (
                        contexto["contadores"].get("filas_pie_ocultas", 0) + 1
                    )
                else:
                    self._contar(contexto, "filas_ocultas")
            if contexto["en_pie"]:
                # El pie (tfoot) es total/resumen, no una fila de datos:
                # cargarlo duplicaba el total al sumar sin señal. Se
                # guarda aparte para avisarlo y, si la tabla va dentro
                # de una celda, para que su texto llegue a esa celda.
                contexto["fila"] = []
                contexto["filas_pie"].append(contexto["fila"])
                contexto["celda"] = None
            else:
                contexto["fila"] = []
                contexto["filas"].append(contexto["fila"])
                contexto["grupos_fila"].append(contexto["grupo_actual"])
                contexto["celda"] = None
        elif tag in ("td", "th"):
            if oculto:
                self._contar(contexto, "celdas_ocultas")

            def _entero(clave: str) -> int:
                try:
                    return max(1, min(1000, int(atributos.get(clave) or 1)))
                except ValueError:
                    return 1

            def _rowspan() -> int:
                # rowspan="0" en HTML no es «ninguna fila»: abarca
                # hasta el final de su grupo (thead/tbody/tfoot).
                try:
                    valor = int(atributos.get("rowspan") or 1)
                except ValueError:
                    return 1
                return 0 if valor == 0 else max(1, min(1000, valor))

            if contexto["fila"] is None:
                # Celda sin fila explícita: el navegador la pondría en
                # una fila implícita; perderla sería perder el dato.
                contexto["fila"] = []
                destino = contexto["filas_pie"] if contexto["en_pie"] else contexto["filas"]
                destino.append(contexto["fila"])
                if not contexto["en_pie"]:
                    contexto["grupos_fila"].append(contexto["grupo_actual"])
            estilo = (atributos.get("style") or "").replace(" ", "").lower()
            conserva = "white-space:pre" in estilo
            contexto["celda"] = [
                [],
                _entero("colspan"),
                _rowspan(),
                conserva,
                False,
                (atributos.get("title") or "").strip(),
                bool(contexto["en_pie"]),
            ]
            contexto["fila"].append(contexto["celda"])
        elif tag == "a":
            celda = self._celda()
            if celda is not None:
                self._enlaces.append(
                    {
                        "celda": celda,
                        "desde": len(celda[0]),
                        "href": (atributos.get("href") or "").strip(),
                        "titulo": (atributos.get("title") or "").strip(),
                    }
                )
        elif tag == "br":
            celda = self._celda()
            if celda is not None:
                celda[4] = False
                celda[0].append("\n")
        elif tag == "hr":
            self._separar_bloque()
        elif tag == "select":
            if self._celda() is not None and self._select is None:
                self._contar(contexto, "controles")
                self._select = {
                    "opciones": [],
                    "opcion": None,
                    "multiple": "multiple" in atributos,
                }
        elif tag == "option":
            if self._select is not None:
                self._cerrar_opcion()
                self._select["opcion"] = {
                    "partes": [],
                    "elegida": "selected" in atributos,
                    "valor": atributos.get("value"),
                }
        elif tag == "input":
            celda = self._celda()
            if celda is not None:
                self._contar(contexto, "controles")
                tipo = (atributos.get("type") or "text").lower()
                if tipo in ("checkbox", "radio"):
                    if "checked" in atributos:
                        self._escribir(celda, atributos.get("value") or "sí")
                elif atributos.get("value"):
                    self._escribir(celda, atributos["value"])
        elif tag == "img":
            celda = self._celda()
            alternativo = (atributos.get("alt") or "").strip()
            if celda is not None and alternativo:
                self._contar(contexto, "imagenes_alt")
                self._escribir(celda, alternativo)
            elif celda is not None:
                self._contar(contexto, "imagenes_sin_alt")
        elif tag == "textarea":
            if self._celda() is not None:
                self._contar(contexto, "controles")
            self._separar_bloque()
        elif tag in self._BLOQUES:
            if tag == "pre":
                celda = self._celda()
                if celda is not None:
                    celda[3] = True
            self._separar_bloque()

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._ignorando = max(0, self._ignorando - 1)
            return
        if self._ignorando:
            return
        contexto = self._contexto()
        if tag == "table":
            if not self._pila:
                return
            cerrado = self._pila.pop()
            padre = cerrado["celda_padre"]
            if padre is not None:
                lineas = []
                if cerrado["titulo"]:
                    lineas.append(cerrado["titulo"])
                for fila in cerrado["filas"] + cerrado["filas_pie"]:
                    lineas.append(" | ".join("".join(celda[0]).strip() for celda in fila))
                texto = "\n".join(linea for linea in lineas if linea.strip())
                if texto:
                    if any(parte.strip() for parte in padre[0]):
                        padre[4] = True
                    self._escribir(padre, texto)
                    padre[4] = True
            return
        if contexto is None:
            return
        if tag == "caption":
            contexto["titulo"] = "".join(contexto["titulo_partes"]).strip()
            contexto["en_titulo"] = False
        elif tag == "colgroup":
            contexto["colgroup_oculto"] = max(0, contexto.get("colgroup_oculto", 0) - 1)
        elif tag == "tfoot":
            contexto["en_pie"] = max(0, contexto["en_pie"] - 1)
            if contexto.get("grupos_ocultos"):
                contexto["grupos_ocultos"].pop()
        elif tag in ("thead", "tbody"):
            if contexto.get("grupos_ocultos"):
                contexto["grupos_ocultos"].pop()
        elif tag == "tr":
            self._cerrar_celda_titulo(contexto)
            contexto["fila"] = None
            contexto["celda"] = None
        elif tag in ("td", "th"):
            self._cerrar_celda_titulo(contexto)
            contexto["celda"] = None
        elif tag == "a":
            if self._enlaces:
                enlace = self._enlaces.pop()
                celda = enlace["celda"]
                visible = "".join(celda[0][enlace["desde"] :]).strip()
                href = enlace["href"]
                if href:
                    self._contar(contexto, "enlaces")
                    if href != visible and href not in visible:
                        self._escribir(celda, f" ({href})" if visible else href)
                if enlace["titulo"] and enlace["titulo"] != visible:
                    self._contar(contexto, "comentarios")
                    self._escribir(celda, f" [Comentario: {enlace['titulo']}]")
        elif tag == "option":
            self._cerrar_opcion()
        elif tag == "select":
            if self._select is not None:
                self._cerrar_opcion()
                opciones = self._select["opciones"]
                elegidas = [opcion for opcion in opciones if opcion["elegida"]]
                if not elegidas and opciones and not self._select["multiple"]:
                    # Sin opción marcada, el navegador enseña la primera.
                    elegidas = opciones[:1]
                textos = [
                    "".join(opcion["partes"]).strip() or (opcion["valor"] or "")
                    for opcion in elegidas
                ]
                celda = self._celda()
                if celda is not None and any(textos):
                    self._escribir(celda, ", ".join(texto for texto in textos if texto))
                self._select = None
        elif tag == "textarea" or tag in self._BLOQUES:
            self._separar_bloque()

    def handle_data(self, data: str) -> None:
        if self._ignorando:
            return
        if self._select is not None:
            if self._select["opcion"] is not None:
                self._select["opcion"]["partes"].append(data)
            return
        contexto = self._contexto()
        if contexto is not None and contexto["en_titulo"]:
            contexto["titulo_partes"].append(data)
            return
        celda = self._celda()
        if celda is not None:
            self._escribir(celda, data)


def _leer_html(nombre: str, contenido: bytes) -> tuple[list[str], list[dict], list[str]]:
    """Lee la tabla mayor de un HTML en bruto, sin ejecutar scripts.

    Si hay varias tablas se carga la mayor (más filas) y se avisa de las
    demás. Una tabla dentro de una celda llega como texto en esa celda,
    avisado, sin romper la fila. Una celda que abarca varias columnas o
    filas (colspan/rowspan) repite su valor en las celdas que cubre,
    avisado. El texto de cada celda se recorta por los extremos salvo
    que la celda pida conservar espacios (``white-space: pre-wrap``,
    como escribe ETLMaster al descargar), y el recorte se avisa también
    en celdas de varias líneas; el interior llega tal cual, con los
    bloques separados por saltos de línea.
    """
    texto, aviso_codificacion = _decodificar_texto_heredado(nombre, contenido, "HTML")
    analizador = _AnalizadorTablasHtml()
    try:
        analizador.feed(texto)
        analizador.close()
        analizador.cerrar()
    except Exception:
        raise _error_lectura(
            nombre, "no se ha podido leer como HTML. Revisa el archivo y vuelve a subirlo."
        ) from None
    tablas = [tabla for tabla in analizador.tablas if tabla["filas"]]
    if not tablas:
        raise _error_lectura(
            nombre,
            "no lleva ninguna tabla que cargar. Si es una página web, "
            "exporta los datos a CSV o Excel y sube ese archivo.",
        )
    avisos: list[str] = [aviso_codificacion] if aviso_codificacion else []
    elegida = max(
        tablas,
        key=lambda tabla: (len(tabla["filas"]), sum(len(f) for f in tabla["filas"])),
    )
    filas_elegida = elegida["filas"]
    if elegida["titulo"]:
        avisos.append(
            f"La tabla trae el título «{elegida['titulo']}» (caption), "
            "que no es una fila y no se ha cargado como dato."
        )
    if elegida["filas_pie"]:
        pie = len(elegida["filas_pie"])
        pie_ocultas = elegida["contadores"].get("filas_pie_ocultas", 0)
        detalle_oculta = ""
        if pie_ocultas:
            detalle_oculta = (
                f" ({pie_ocultas} de " + ("ella oculta" if pie == 1 else "ellas ocultas") + ")"
                if pie_ocultas == pie
                else f" ({pie_ocultas} oculta{'s' if pie_ocultas != 1 else ''})"
            )
        avisos.append(
            f"La tabla trae {pie} {'fila' if pie == 1 else 'filas'} de "
            f"pie (tfoot, normalmente el total){detalle_oculta} que "
            + ("no se ha cargado" if pie == 1 else "no se han cargado")
            + " como datos, para no duplicar el total al sumar."
        )
    if len(tablas) > 1:
        datos_mayor = max(0, len(filas_elegida) - 1)
        avisos.append(
            f"El HTML trae {len(tablas)} tablas y se ha cargado la mayor "
            f"({datos_mayor} {'fila' if datos_mayor == 1 else 'filas'} de datos). "
            "Las demás no se han cargado."
        )
    aviso_ocultas = _aviso_ocultas(
        elegida["contadores"].get("filas_ocultas", 0),
        columnas=elegida["contadores"].get("columnas_ocultas", 0),
        celdas=elegida["contadores"].get("celdas_ocultas", 0),
        hoja=bool(elegida["contadores"].get("tabla_oculta")),
    )
    if aviso_ocultas:
        avisos.append(aviso_ocultas)
    if elegida["contadores"]["anidadas"]:
        cantidad = elegida["contadores"]["anidadas"]
        avisos.append(
            f"Hay {cantidad} "
            f"{'tabla dentro de una celda' if cantidad == 1 else 'tablas dentro de celdas'}: "
            "su contenido ha llegado como texto en la celda que la "
            "contiene (filas separadas por saltos de línea y celdas "
            "por « | »), sin romper la fila."
            if cantidad == 1
            else f"Hay {cantidad} tablas dentro de celdas: su contenido "
            "ha llegado como texto en la celda que las contiene (filas "
            "separadas por saltos de línea y celdas por « | »), sin "
            "romper las filas."
        )
    if elegida["contadores"]["controles"]:
        cantidad = elegida["contadores"]["controles"]
        avisos.append(
            f"Hay {cantidad} "
            f"{'control de formulario' if cantidad == 1 else 'controles de formulario'} "
            "(lista desplegable, campo de texto o área de texto) en las "
            "celdas: ha llegado el valor elegido o escrito como texto "
            "de la celda."
            if cantidad == 1
            else f"Hay {cantidad} controles de formulario (listas "
            "desplegables, campos de texto o áreas de texto) en las "
            "celdas: han llegado los valores elegidos o escritos como "
            "texto de la celda."
        )
    if elegida["contadores"]["imagenes_alt"]:
        cantidad = elegida["contadores"]["imagenes_alt"]
        avisos.append(
            "Hay 1 imagen con texto alternativo en las celdas: ha llegado ese texto en la celda."
            if cantidad == 1
            else f"Hay {cantidad} imágenes con texto alternativo en "
            "las celdas: ha llegado ese texto en la celda."
        )
    if elegida["contadores"].get("imagenes_sin_alt"):
        cantidad = elegida["contadores"]["imagenes_sin_alt"]
        avisos.append(
            "Hay 1 imagen sin texto alternativo en las celdas: no ha "
            "llegado nada de ella. Si esa imagen era un dato, ponle texto "
            "alternativo en el HTML o sube los datos en CSV o Excel."
            if cantidad == 1
            else f"Hay {cantidad} imágenes sin texto alternativo en las "
            "celdas: no ha llegado nada de ellas. Si eran un dato, ponles "
            "texto alternativo en el HTML o sube los datos en CSV o Excel."
        )
    _avisos_enlace_comentario_moneda(
        avisos,
        elegida["contadores"].get("enlaces", 0),
        elegida["contadores"].get("comentarios", 0),
        {},
    )
    # Rejilla con colspan/rowspan: el valor se repite en lo que cubre.
    rejilla: list[list[Valor]] = []
    grupos_fila = elegida.get("grupos_fila") or [0] * len(filas_elegida)
    pendientes: dict[tuple[int, int], Valor] = {}
    abarca = False
    recortadas = 0
    for indice_fila, fila in enumerate(filas_elegida):
        if indice_fila > MAX_FILAS:
            raise _error_lectura(
                nombre, "tiene más de 2.000.000 de filas, el máximo. No se ha cargado nada."
            )
        salida: list[Valor] = []
        columna = 0
        for partes, colspan, rowspan, *resto in fila:
            conserva = bool(resto and resto[0])
            while (indice_fila, columna) in pendientes:
                salida.append(pendientes.pop((indice_fila, columna)))
                columna += 1
            if rowspan == 0:
                # Hasta el final de su grupo de filas.
                grupo = grupos_fila[indice_fila] if indice_fila < len(grupos_fila) else 0
                rowspan = 1
                while (
                    indice_fila + rowspan < len(filas_elegida)
                    and indice_fila + rowspan < len(grupos_fila)
                    and grupos_fila[indice_fila + rowspan] == grupo
                ):
                    rowspan += 1
            crudo = "".join(partes)
            valor = crudo if conserva else crudo.strip()
            if not conserva and crudo != valor:
                recortadas += 1
            if colspan > 1 or rowspan > 1:
                abarca = True
            for desplazamiento in range(colspan):
                salida.append(valor)
                for abajo in range(1, rowspan):
                    pendientes[(indice_fila + abajo, columna + desplazamiento)] = valor
            columna += colspan
            if columna > MAX_COLUMNAS:
                raise _error_lectura(
                    nombre,
                    "la tabla pasa de 1000 columnas, el máximo. No se ha cargado nada.",
                )
        while (indice_fila, columna) in pendientes:
            salida.append(pendientes.pop((indice_fila, columna)))
            columna += 1
        rejilla.append(salida)
    if abarca:
        avisos.append(
            "Hay celdas que abarcan varias columnas o filas: su valor se "
            "ha repetido en las celdas que cubren."
        )
    monedas_html: dict[str, int] = {}
    for fila_rejilla in rejilla:
        for valor_rejilla in fila_rejilla:
            if not isinstance(valor_rejilla, str):
                continue
            texto_moneda = valor_rejilla.strip().strip("()").strip()
            etiqueta = None
            if texto_moneda[:1] in _SIMBOLOS_MONEDA_LLEGADA:
                etiqueta = texto_moneda[:1]
            elif texto_moneda[-1:] in _SIMBOLOS_MONEDA_LLEGADA:
                etiqueta = texto_moneda[-1:]
            else:
                codigos = "|".join(sorted(_CODIGOS_MONEDA_LLEGADA))
                coincidencia = re.match(
                    rf"(?:{codigos})(?=[ \t])", texto_moneda, re.IGNORECASE
                ) or re.search(rf"[ \t]({codigos})$", texto_moneda, re.IGNORECASE)
                if coincidencia:
                    etiqueta = coincidencia.group(0).strip().upper()
            if etiqueta and any(c.isdigit() for c in texto_moneda):
                clave = _clave_moneda(etiqueta)
                monedas_html[clave] = monedas_html.get(clave, 0) + 1
    if monedas_html:
        _avisos_enlace_comentario_moneda(avisos, 0, 0, monedas_html)
    if recortadas:
        avisos.append(
            f"Hay {recortadas} {'celda' if recortadas == 1 else 'celdas'} "
            "con espacios o saltos de línea al principio o al final que "
            "se han recortado al leer el HTML. Si esos espacios eran "
            "parte del dato, sube el archivo en CSV o Excel, donde "
            "llegan tal cual."
        )
    columnas, filas, avisos_tabla = _tabla_desde_filas_crudas(nombre, rejilla, "la tabla HTML")
    return columnas, filas, avisos + avisos_tabla


def _eleccion_ancho_fijo(nombre: str, texto: str) -> EleccionNecesariaError:
    """Pide definir las columnas de ancho fijo enseñando las primeras líneas."""
    return EleccionNecesariaError(
        f"No se ha podido leer el archivo «{nombre}»: no se ve un separador "
        "claro entre columnas, así que parece de ancho fijo. Define qué "
        "columnas hay (nombre y posiciones desde/hasta) y vuelve a "
        "intentarlo. No se ha cargado nada.",
        {
            "tipo": "ancho_fijo",
            "titulo": "Define las columnas del archivo de ancho fijo",
            "opciones": [],
            "lineas": _lineas_solo_salto(texto)[:10],
        },
    )


def _leer_ancho_fijo(
    nombre: str, contenido: bytes, opciones: dict | None
) -> tuple[list[str], list[dict], list[str]]:
    """Lee un archivo de ancho fijo cortando por posiciones definidas.

    Sin ``opciones["columnas_ancho_fijo"]`` pide definirlas
    (``EleccionNecesariaError`` con las primeras líneas). Cada columna es
    ``{"nombre", "desde", "hasta"}`` con posiciones desde 1 e inclusivas;
    se validan nombres únicos, rangos y que no se solapen. El valor es
    el trozo tal cual, SIN recortar espacios: en ancho fijo los espacios
    son relleno del formato pero también pueden ser dato, y recortarlos
    es trabajo del lienzo. Todas las líneas con contenido son datos (no
    hay cabecera: los nombres los pone quien define las columnas); una
    línea más corta deja el trozo corto o vacío.
    """
    texto, aviso_codificacion = _decodificar_texto_heredado(nombre, contenido, "texto")
    definicion = (opciones or {}).get("columnas_ancho_fijo")
    if not definicion:
        raise _eleccion_ancho_fijo(nombre, texto)
    if not isinstance(definicion, list) or len(definicion) > MAX_COLUMNAS:
        raise _error_lectura(
            nombre,
            "la definición de columnas de ancho fijo no vale: debe ser una "
            "lista de columnas con nombre, desde y hasta. No se ha cargado nada.",
        )
    columnas_def: list[tuple[str, int, int]] = []
    nombres_vistos: set[str] = set()
    for posicion, columna in enumerate(definicion, start=1):
        if not isinstance(columna, dict):
            raise _error_lectura(
                nombre,
                f"la columna {posicion} de ancho fijo no vale: debe llevar "
                "nombre, desde y hasta. No se ha cargado nada.",
            )
        nombre_columna = columna.get("nombre")
        desde, hasta = columna.get("desde"), columna.get("hasta")
        if not isinstance(nombre_columna, str) or not nombre_columna.strip():
            raise _error_lectura(
                nombre,
                f"la columna {posicion} de ancho fijo necesita un nombre. No se ha cargado nada.",
            )
        if nombre_columna in nombres_vistos:
            raise _error_lectura(
                nombre,
                f"hay dos columnas de ancho fijo llamadas «{nombre_columna}»: "
                "cada una necesita su nombre. No se ha cargado nada.",
            )
        if (
            isinstance(desde, bool)
            or isinstance(hasta, bool)
            or not isinstance(desde, int)
            or not isinstance(hasta, int)
            or desde < 1
            or hasta < desde
            or hasta > 100_000
        ):
            raise _error_lectura(
                nombre,
                f"las posiciones de «{nombre_columna}» no valen: «desde» y "
                "«hasta» deben ser números enteros con 1 ≤ desde ≤ hasta. "
                "No se ha cargado nada.",
            )
        nombres_vistos.add(nombre_columna)
        columnas_def.append((nombre_columna, desde, hasta))
    ordenadas = sorted(columnas_def, key=lambda c: c[1])
    for anterior, siguiente in zip(ordenadas, ordenadas[1:], strict=False):
        if siguiente[1] <= anterior[2]:
            raise _error_lectura(
                nombre,
                f"las columnas «{anterior[0]}» y «{siguiente[0]}» se solapan "
                f"({anterior[1]}–{anterior[2]} y {siguiente[1]}–{siguiente[2]}): "
                "ajusta las posiciones. No se ha cargado nada.",
            )
    filas: list[dict] = []
    # Texto fuera de la definición (antes de la primera columna, en un
    # hueco entre columnas o tras la última) no se carga: si lleva algo
    # más que espacios se cuenta y se avisa con un ejemplo, porque
    # podía ser una columna que la definición no cubre.
    huecos: list[tuple[int, int]] = []
    cursor = 1
    for _nombre_c, desde, hasta in ordenadas:
        if desde > cursor:
            huecos.append((cursor, desde - 1))
        cursor = max(cursor, hasta + 1)
    lineas_fuera = 0
    ejemplo_fuera = ""
    for numero_linea, linea in enumerate(_lineas_solo_salto(texto), start=1):
        if not linea.strip():
            continue
        fuera = [linea[desde - 1 : hasta] for desde, hasta in huecos]
        fuera.append(linea[cursor - 1 :])
        texto_fuera = " ".join(trozo.strip() for trozo in fuera if trozo.strip())
        if texto_fuera:
            lineas_fuera += 1
            if not ejemplo_fuera:
                ejemplo_fuera = f"«{texto_fuera[:40]}» en la línea {numero_linea}"
        filas.append(
            {nombre_c: linea[desde - 1 : hasta] for nombre_c, desde, hasta in columnas_def}
        )
        if len(filas) > MAX_FILAS:
            raise _error_lectura(
                nombre, "tiene más de 2.000.000 de filas, el máximo. No se ha cargado nada."
            )
    if not filas:
        raise _error_lectura(nombre, "está vacío: no trae ninguna línea con datos.")
    avisos: list[str] = [aviso_codificacion] if aviso_codificacion else []
    if lineas_fuera:
        avisos.append(
            f"Hay texto fuera de las columnas definidas en {lineas_fuera} "
            f"{'línea' if lineas_fuera == 1 else 'líneas'} "
            f"(por ejemplo {ejemplo_fuera}) que no se ha cargado. Si era "
            "un dato, amplía la definición de columnas para cubrirlo."
        )
    return [c[0] for c in columnas_def], filas, avisos


def bytes_para_cuota(nombre: str, contenido: bytes) -> int:
    """Bytes que una subida ocupará de verdad, para la cuota de cuenta.

    Un ``.csv.gz`` de pocos KB puede guardar megas de filas: contar
    solo el comprimido dejaba burlar la cuota. Se cuenta el tamaño
    descomprimido en flujo, sin guardarlo, hasta el tope de lectura;
    si el .gz no vale, manda su tamaño tal cual y la lectura dará su
    error llano después (nada se guarda de un archivo inválido).

    Args:
        nombre: nombre del archivo subido.
        contenido: bytes tal cual llegaron.

    Returns:
        Tamaño descomprimido si es .gz válido; si no, ``len(contenido)``.
    """
    if nombre.lower().endswith((".zip", ".xlsx", ".xlsm", ".ods")):
        try:
            with zipfile.ZipFile(io.BytesIO(contenido)) as z:
                return min(
                    sum(max(0, i.file_size) for i in z.infolist()),
                    MAX_BYTES_DESCOMPRIMIDOS + 1,
                )
        except Exception:
            return len(contenido)
    if not nombre.lower().endswith(".gz"):
        return len(contenido)
    total = 0
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(contenido)) as flujo:
            while True:
                trozo = flujo.read(1024 * 1024)
                if not trozo:
                    break
                total += len(trozo)
                if total > MAX_BYTES_DESCOMPRIMIDOS:
                    return total
    except Exception:
        return len(contenido)
    return total


def _descomprimir_gz(nombre: str, contenido: bytes) -> bytes:
    """Descomprime un .gz en memoria con tope de bytes descomprimidos."""
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(contenido)) as flujo:
            datos = flujo.read(MAX_BYTES_DESCOMPRIMIDOS + 1)
    except Exception:
        raise _error_lectura(
            nombre,
            "no es un .gz válido o está truncado. Vuelve a comprimirlo y "
            "súbelo de nuevo. No se ha cargado nada.",
        ) from None
    if len(datos) > MAX_BYTES_DESCOMPRIMIDOS:
        raise _error_lectura(
            nombre,
            "al descomprimirlo pasa de 200 MB, el máximo. "
            "Divídelo en partes y vuelve a subirlo. No se ha cargado nada.",
        )
    return datos


def _leer_gz(
    nombre: str, contenido: bytes, opciones: dict | None
) -> tuple[list[str], list[dict], list[str]]:
    """Lee un .gz sobre un formato de texto admitido, en bruto.

    Con extensión compuesta (``ventas.csv.gz``) manda la interior. Un
    ``.gz`` a secas se detecta por contenido solo si es inequívoco:
    JSONL (cada línea un objeto) o texto delimitado con separador claro
    en la cabecera; si no, error llano pidiendo el nombre compuesto.
    """
    datos = _descomprimir_gz(nombre, contenido)
    interior = Path(nombre[:-3]).name if nombre.lower().endswith(".gz") else nombre
    extension_interior = Path(interior).suffix.lower()
    if extension_interior in _EXTENSIONES_TEXTO_GZ:
        columnas, filas, avisos = leer_archivo_con_avisos(interior, datos, opciones)
        return (
            columnas,
            filas,
            [
                f"Venía comprimido en .gz y se ha leído como «{interior}».",
                *avisos,
            ],
        )
    if extension_interior:
        raise _error_lectura(
            nombre,
            f"el .gz solo se admite sobre formatos de texto (CSV, TSV, "
            f"texto, JSON, JSONL, XML, YAML o HTML), no sobre "
            f"«{extension_interior}». Descomprímelo y sube el archivo de "
            "dentro. No se ha cargado nada.",
        )
    texto, _aviso = _decodificar_texto_heredado(nombre, datos, "texto")
    primera = next((linea for linea in texto.splitlines() if linea.strip()), "")
    if primera.lstrip().startswith("{"):
        columnas, filas, avisos = _leer_jsonl(nombre, datos)
        return (
            columnas,
            filas,
            [
                "Venía comprimido en .gz sin decir el formato y se ha detectado "
                "como JSONL (un objeto por línea).",
                *avisos,
            ],
        )
    if _delimitador_claro(texto):
        columnas, filas, avisos = _leer_delimitado(nombre, datos, que="texto", opciones=opciones)
        return (
            columnas,
            filas,
            [
                "Venía comprimido en .gz sin decir el formato y se ha detectado "
                "como texto delimitado.",
                *avisos,
            ],
        )
    raise _error_lectura(
        nombre,
        "venía comprimido en .gz sin decir qué formato lleva dentro y no "
        "se ha podido detectar con seguridad. Renómbralo con la extensión "
        "compuesta (por ejemplo «ventas.csv.gz») y vuelve a subirlo. "
        "No se ha cargado nada.",
    )


def _leer_zip(
    nombre: str, contenido: bytes, opciones: dict | None
) -> tuple[list[str], list[dict], list[str]]:
    """Lee un ZIP con archivos de datos, en memoria y nunca a disco.

    Solo cuentan como datos las entradas con extensión admitida (un ZIP
    dentro de otro no cuenta). Con un archivo de datos se carga; con
    varios se pide elegir (``EleccionNecesariaError`` tipo ``zip``; la
    respuesta llega en ``opciones["archivo_zip"]``). Rutas que salen del
    ZIP (``../`` o absolutas) se ignoran con aviso. Topes de entradas,
    tamaño descomprimido y ratio anti bomba antes de leer nada.
    """
    try:
        paquete = zipfile.ZipFile(io.BytesIO(contenido))
    except zipfile.BadZipFile:
        raise _error_lectura(
            nombre, "no es un ZIP válido o está dañado. No se ha cargado nada."
        ) from None
    with paquete:
        entradas = _comprobar_paquete_zip(nombre, paquete, MAX_ENTRADAS_ZIP)
        datos_entradas: list[zipfile.ZipInfo] = []
        ignoradas_ruta = 0
        ignoradas_otras = 0
        for entrada in entradas:
            ruta = entrada.filename.replace("\\", "/")
            if entrada.is_dir() or ruta.startswith("__MACOSX/"):
                continue
            if ruta.startswith("/") or ".." in ruta.split("/"):
                ignoradas_ruta += 1
                continue
            if Path(ruta).suffix.lower() in EXTENSIONES_DATOS:
                datos_entradas.append(entrada)
            else:
                ignoradas_otras += 1
        if not datos_entradas:
            raise _error_lectura(
                nombre,
                "el ZIP no trae ningún archivo de datos admitido "
                f"({_FORMATOS_ADMITIDOS}). No se ha cargado nada.",
            )
        rutas_vistas: dict[str, int] = {}
        for entrada in datos_entradas:
            ruta = entrada.filename.replace("\\", "/")
            rutas_vistas[ruta] = rutas_vistas.get(ruta, 0) + 1
        repetidas = sorted(ruta for ruta, cuenta in rutas_vistas.items() if cuenta > 1)
        if repetidas:
            # Dos entradas con el mismo nombre: elegir entre ellas
            # era indistinguible y siempre salía la primera, con la
            # otra perdida en silencio. Se rechaza en llano.
            raise _error_lectura(
                nombre,
                "el ZIP trae archivos de datos repetidos con el mismo "
                f"nombre ({', '.join('«' + r + '»' for r in repetidas)}) y no "
                "se puede saber cuál vale. Deja uno solo de cada nombre, "
                "vuelve a comprimirlo y súbelo de nuevo. No se ha cargado nada.",
            )
        elegida_ruta = (opciones or {}).get("archivo_zip")
        if elegida_ruta is not None:
            elegida = next(
                (e for e in datos_entradas if e.filename.replace("\\", "/") == elegida_ruta),
                None,
            )
            if elegida is None:
                raise _error_eleccion_ausente(
                    nombre,
                    f"el ZIP no trae un archivo de datos llamado "
                    f"«{elegida_ruta}». No se ha cargado nada.",
                )
        elif len(datos_entradas) > 1:
            rutas = [e.filename.replace("\\", "/") for e in datos_entradas]
            raise EleccionNecesariaError(
                f"No se ha podido leer el archivo «{nombre}»: el ZIP trae "
                f"{len(rutas)} archivos de datos y hay que elegir cuál "
                "cargar. No se ha cargado nada.",
                {
                    "tipo": "zip",
                    "titulo": "El ZIP trae varios archivos: elige cuál cargar",
                    "opciones": rutas,
                },
            )
        else:
            elegida = datos_entradas[0]
        ruta_elegida = elegida.filename.replace("\\", "/")
        datos = _leer_entrada_zip(nombre, paquete, elegida)
    columnas, filas, avisos = leer_archivo_con_avisos(Path(ruta_elegida).name, datos, opciones)
    avisos_zip = [f"Se ha cargado «{ruta_elegida}» de dentro del ZIP."]
    if ignoradas_ruta:
        avisos_zip.append(
            f"Se han ignorado {ignoradas_ruta} rutas del ZIP que apuntaban "
            "fuera de él, por seguridad."
        )
    if ignoradas_otras:
        avisos_zip.append(
            f"El ZIP traía {ignoradas_otras} archivos que no son datos "
            "admitidos y no se han cargado."
        )
    return columnas, filas, [*avisos_zip, *avisos]


def _leer_sqlite(
    nombre: str, contenido: bytes, opciones: dict | None
) -> tuple[list[str], list[dict], list[str]]:
    """Lee una tabla de un archivo SQLite arrastrado, en solo lectura.

    Se deserializa en memoria (``sqlite3`` de la stdlib): no se toca el
    archivo del usuario ni se ejecuta SQL que venga dentro (solo se
    listan tablas y se lee la elegida con consultas propias). Con varias
    tablas se pide elegir (tipo ``sqlite``; respuesta en
    ``opciones["tabla_sqlite"]``); las vistas no se cargan y se avisa.
    Un BLOB llega como texto si es UTF-8 y si no en hexadecimal «0x…»,
    avisado.
    """
    if not contenido.startswith(b"SQLite format 3\x00"):
        raise _error_lectura(
            nombre,
            "no es un archivo SQLite válido. Comprueba que es un .sqlite, "
            ".db o .sqlite3 y vuelve a subirlo.",
        )
    conexion = sqlite3.connect(":memory:")
    try:
        conexion.deserialize(contenido)
        conexion.execute("PRAGMA query_only = ON")
        # Una columna generada con zeroblob() no debe expandir una
        # celda sin tope: límite de longitud y de columnas de SQLite.
        if hasattr(conexion, "setlimit"):
            conexion.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 10_000_000)
            conexion.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, MAX_COLUMNAS)
        conexion.text_factory = bytes
        tablas = [
            fila[0].decode("utf-8", errors="replace")
            for fila in conexion.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        vistas = conexion.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'view'"
        ).fetchone()[0]
        if not tablas:
            raise _error_lectura(nombre, "la base de datos SQLite no trae ninguna tabla.")
        elegida = (opciones or {}).get("tabla_sqlite")
        if elegida is not None and elegida not in tablas:
            raise _error_eleccion_ausente(
                nombre,
                f"la base de datos no trae una tabla llamada «{elegida}»; "
                f"las que trae son: {', '.join('«' + t + '»' for t in tablas)}. "
                "No se ha cargado nada.",
            )
        if elegida is None and len(tablas) > 1:
            raise EleccionNecesariaError(
                f"No se ha podido leer el archivo «{nombre}»: la base de "
                f"datos trae {len(tablas)} tablas y hay que elegir cuál "
                "cargar. No se ha cargado nada.",
                {
                    "tipo": "sqlite",
                    "titulo": "La base de datos trae varias tablas: elige cuál cargar",
                    "opciones": tablas,
                },
            )
        tabla = elegida or tablas[0]
        citada = '"' + tabla.replace('"', '""') + '"'
        total = conexion.execute(f"SELECT COUNT(*) FROM {citada}").fetchone()[0]
        if total > MAX_FILAS:
            raise _error_lectura(
                nombre,
                f"la tabla «{tabla}» tiene más de 2.000.000 de filas, el "
                "máximo. No se ha cargado nada.",
            )
        # typeof() por columna: con text_factory=bytes el texto y el
        # BLOB llegan los dos como bytes y todo el texto se contaba
        # como «valor binario que era texto» (aviso falso). Solo el
        # BLOB de verdad se cuenta como binario.
        nombres_crudos = [
            fila_pragma[1]
            for fila_pragma in conexion.execute(f"PRAGMA table_xinfo({citada})")
            if len(fila_pragma) < 7 or fila_pragma[6] != 1
        ]
        nombres: list[str] = []
        nombres_validos = bool(nombres_crudos)
        for nombre_crudo in nombres_crudos:
            if isinstance(nombre_crudo, bytes):
                try:
                    nombres.append(nombre_crudo.decode("utf-8"))
                except UnicodeDecodeError:
                    nombres_validos = False
                    nombres.append(nombre_crudo.decode("utf-8", errors="replace"))
            else:
                nombres.append(str(nombre_crudo))
        contador: dict = {}
        crudas: list[dict] = []
        if nombres_validos:
            seleccion = ", ".join(
                f'"{nombre.replace(chr(34), chr(34) * 2)}", '
                f'typeof("{nombre.replace(chr(34), chr(34) * 2)}")'
                for nombre in nombres
            )
            cursor = conexion.execute(f"SELECT {seleccion} FROM {citada}")
            for fila in cursor:
                registro: dict[str, Valor] = {}
                for indice, clave in enumerate(nombres):
                    valor = fila[indice * 2]
                    tipo_valor = fila[indice * 2 + 1]
                    if isinstance(tipo_valor, bytes):
                        tipo_valor = tipo_valor.decode("ascii", errors="replace")
                    if isinstance(valor, bytes) and tipo_valor == "text":
                        try:
                            registro[clave] = valor.decode("utf-8")
                        except UnicodeDecodeError:
                            _contar(contador, "texto_no_utf8")
                            registro[clave] = "0x" + valor.hex()
                    elif isinstance(valor, bytes):
                        registro[clave] = _valor_celda(valor, contador)
                    elif isinstance(valor, float) and not math.isfinite(valor):
                        # Infinito REAL: como texto «inf» y avisado,
                        # igual que en el resto de llegadas; como
                        # float se fundía con un número calculable.
                        _contar(contador, "no_finito")
                        registro[clave] = str(valor)
                    else:
                        registro[clave] = valor
                crudas.append(registro)
        else:
            cursor = conexion.execute(f"SELECT * FROM {citada}")
            for fila in cursor:
                registro = {}
                for clave, valor in zip(nombres, fila, strict=True):
                    if isinstance(valor, bytes):
                        registro[clave] = _valor_celda(valor, contador)
                    elif isinstance(valor, float) and not math.isfinite(valor):
                        _contar(contador, "no_finito")
                        registro[clave] = str(valor)
                    else:
                        registro[clave] = valor
                crudas.append(registro)
    except EleccionNecesariaError:
        raise
    except ValueError:
        raise
    except sqlite3.Error:
        raise _error_lectura(
            nombre,
            "la base de datos SQLite está dañada o no se ha podido leer. No se ha cargado nada.",
        ) from None
    finally:
        conexion.close()
    avisos = [f"Se ha cargado la tabla «{tabla}» de la base de datos SQLite."]
    if vistas:
        avisos.append(
            f"La base de datos trae {vistas} "
            + ("vista que no se ha cargado" if vistas == 1 else "vistas que no se han cargado")
            + ": solo se cargan tablas."
        )
    _avisos_contador(contador, avisos)
    columnas = _nombres_unicos(nombres, avisos)
    renombre = dict(zip(nombres, columnas, strict=True))
    filas = [{renombre[clave]: fila[clave] for clave in nombres} for fila in crudas]
    return columnas, filas, avisos


def _decimal_bc3(texto: str) -> Decimal | None:
    """Decimal de un campo BC3 (punto decimal) o None si no es número."""
    texto = texto.strip()
    if not texto:
        return None
    if len(texto) > 40:
        return None
    try:
        valor = Decimal(texto)
    except Exception:
        return None
    if not valor.is_finite() or abs(valor.adjusted()) > 18:
        return None
    return valor


def _texto_decimal(valor: Decimal) -> str:
    """Decimal sin ceros de relleno, con punto, tal como viaja en BC3."""
    texto = format(valor.normalize(), "f")
    return "0" if texto in ("-0", "") else texto


def _leer_bc3(nombre: str, contenido: bytes) -> tuple[list[str], list[dict], list[str]]:
    """Lee un BC3 (FIEBDC-3) de presupuestos y bases de precios.

    Una fila por aparición de cada concepto en una descomposición
    (``~D``/``~Y``) y una por concepto que no cuelga de ninguno: obra
    (código ``##``), capítulos (``#``), partidas y componentes, con
    código, padre, nivel, tipo, unidad, resumen, descripción larga
    (``~T``), cantidad (factor × rendimiento), precio (``~C``),
    importe (cantidad × precio, exacto con Decimal), medición total
    (``~M``/``~N``) y fecha del precio tal cual (DDMMAA).

    Límites declarados en los avisos: los coeficientes ``~K`` (costes
    indirectos, gastos generales, beneficio, IVA) no se aplican, así
    que el importe es cantidad × precio sin recargos; de varios
    precios alternativos se carga el primero; pliegos, gráficos,
    paramétricos y demás registros no se cargan y se cuentan. No se
    suman niveles: filtrar por «nivel» antes de totalizar.
    """
    # Codificación: UTF-8 si lo es; si no, la declarada en ~V (ANSI =
    # Windows cp1252, 850/437 = MS-DOS), con cp1252 por defecto.
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        cabecera = contenido[:4000].decode("latin-1", "ignore").upper()
        codificacion = (
            "cp850" if "|850" in cabecera else "cp437" if "|437" in cabecera else "cp1252"
        )
        texto = contenido.decode(codificacion, "replace")
    if "~C" not in texto:
        raise _error_lectura(
            nombre,
            "no parece un BC3 de construcción válido: no trae conceptos "
            "(registros ~C). Revisa el archivo o expórtalo otra vez desde "
            "tu programa de presupuestos. No se ha cargado nada.",
        )
    conceptos: dict[str, dict] = {}
    alias: dict[str, str] = {}
    hijos: dict[str, list[tuple[str, str, str]]] = {}
    mediciones: dict[tuple[str, str], str] = {}
    ignorados: dict[str, int] = {}
    avisos: list[str] = []
    precios_alternativos = 0
    hay_coeficientes = False
    # Registros repetidos: nada se pisa en silencio. Las
    # descomposiciones ~D del mismo padre se acumulan (antes la
    # segunda borraba las partidas de la primera); en conceptos,
    # textos y mediciones repetidos manda el último valor y se avisa.
    conceptos_vistos: set[str] = set()
    repetidos: dict[str, int] = {}
    codigos_repetidos: list[str] = []
    incompletos: list[str] = []
    no_numericos: list[str] = []
    codigos_con_texto: list[str] = []

    def _repetido(que: str, codigo: str) -> None:
        repetidos[que] = repetidos.get(que, 0) + 1
        if codigo and codigo not in codigos_repetidos:
            codigos_repetidos.append(codigo)

    def clave(codigo: str) -> str:
        return codigo.strip().rstrip("#")

    for registro in texto.split("~")[1:]:
        registro = registro.strip("\r\n\x1a")
        if not registro:
            continue
        campos = registro.split("|")
        tipo_registro = campos[0].strip()[:1].upper()
        campos = [campo.strip() for campo in campos[1:]]
        while campos and campos[-1] == "":
            campos.pop()
        if tipo_registro == "V":
            version = campos[1].split("\\")[0] if len(campos) > 1 else ""
            programa = campos[2] if len(campos) > 2 else ""
            detalle = " · ".join(parte for parte in (version, programa) if parte)
            if detalle:
                avisos.append(f"Archivo BC3: {detalle}.")
        elif tipo_registro == "K":
            hay_coeficientes = True
        elif tipo_registro == "C" and campos:
            codigos = [c.strip() for c in campos[0].split("\\") if c.strip()]
            if not codigos:
                continue
            codigo = codigos[0]
            if clave(codigo) in conceptos_vistos:
                _repetido("conceptos", codigo)
            conceptos_vistos.add(clave(codigo))
            concepto = conceptos.setdefault(clave(codigo), {"codigo": codigo})
            concepto["codigo"] = codigo
            for sinonimo in codigos:
                if alias.get(clave(sinonimo), clave(codigo)) != clave(codigo):
                    _repetido("alias", sinonimo)
                alias[clave(sinonimo)] = clave(codigo)
            if len(campos) > 1 and campos[1]:
                concepto["unidad"] = campos[1]
            if len(campos) > 2 and campos[2]:
                concepto["resumen"] = campos[2]
            if len(campos) < 4:
                incompletos.append(f"~C {codigo}")
            if len(campos) > 3 and campos[3]:
                precios = [p.strip() for p in campos[3].split("\\") if p.strip()]
                if precios:
                    concepto["precio"] = precios[0]
                    if _decimal_bc3(precios[0]) is None:
                        no_numericos.append(f"precio de {codigo} («{precios[0]}»)")
                    precios_alternativos += max(0, len(precios) - 1)
            if len(campos) > 4 and campos[4]:
                concepto["fecha_precio"] = campos[4].split("\\")[0].strip()
            if len(campos) > 5 and campos[5]:
                concepto["tipo_codigo"] = campos[5].split("\\")[0].strip()
        elif tipo_registro == "T":
            if len(campos) <= 1 or not "|".join(campos[1:]).strip():
                incompletos.append(f"~T {campos[0] if campos else ''}".strip())
                continue
            codigos_con_texto.append(campos[0])
            destino = conceptos.setdefault(clave(campos[0]), {"codigo": campos[0]})
            descripcion = "|".join(campos[1:]).strip()
            if destino.get("descripcion") and destino["descripcion"] != descripcion:
                _repetido("textos", campos[0])
            destino["descripcion"] = descripcion
        elif tipo_registro in ("D", "Y"):
            if len(campos) <= 1 or not campos[1]:
                incompletos.append(f"~{tipo_registro} {campos[0] if campos else ''}".strip())
                continue
            padre = clave(campos[0])
            partes = [parte.strip() for parte in campos[1].split("\\")]
            while partes and partes[-1] == "":
                partes.pop()
            lineas = []
            for i in range(0, len(partes), 3):
                trozo = partes[i : i + 3]
                if not trozo or not trozo[0]:
                    continue
                if len(trozo) < 3 or not trozo[2]:
                    incompletos.append(f"~{tipo_registro} {campos[0]}→{trozo[0]}")
                    trozo = [*trozo, "", ""][:3]
                lineas.append((trozo[0], trozo[1], trozo[2]))
            if tipo_registro == "D" and padre in hijos:
                _repetido("descomposiciones", campos[0])
            hijos.setdefault(padre, []).extend(lineas)
        elif tipo_registro in ("M", "N"):
            if len(campos) <= 2 or not campos[2]:
                incompletos.append(f"~{tipo_registro} {campos[0] if campos else ''}".strip())
                continue
            if _decimal_bc3(campos[2]) is None:
                no_numericos.append(f"medición de {campos[0]} («{campos[2]}»)")
            codigos = [c.strip() for c in campos[0].split("\\") if c.strip()]
            if len(codigos) >= 2:
                clave_medicion = (clave(codigos[0]), clave(codigos[1]))
            elif codigos:
                clave_medicion = ("", clave(codigos[0]))
            else:
                clave_medicion = None
            if clave_medicion is not None:
                if clave_medicion in mediciones and mediciones[clave_medicion] != campos[2]:
                    _repetido("mediciones", codigos[-1])
                mediciones[clave_medicion] = campos[2]
        elif tipo_registro in ("C", "V", "K"):
            incompletos.append(f"~{tipo_registro}")
        elif tipo_registro:
            ignorados[tipo_registro] = ignorados.get(tipo_registro, 0) + 1
    if not conceptos:
        raise _error_lectura(
            nombre, "el BC3 viene sin conceptos que cargar. No se ha cargado nada."
        )
    tipos = {"1": "mano de obra", "2": "maquinaria y medios auxiliares", "3": "material"}

    def fila(clave_concepto: str, padre: str, factor: str, rendimiento: str) -> dict:
        concepto = conceptos.get(clave_concepto, {"codigo": clave_concepto})
        codigo = concepto.get("codigo", clave_concepto)
        if codigo.endswith("##"):
            nivel = "obra"
        elif codigo.endswith("#"):
            nivel = "capítulo"
        elif concepto.get("tipo_codigo") in tipos:
            nivel = "componente"
        elif padre and conceptos.get(padre, {}).get("codigo", "").endswith("#"):
            nivel = "partida"
        elif padre:
            nivel = "componente"
        else:
            nivel = "concepto"
        cantidad = None
        if rendimiento:
            factor_decimal = _decimal_bc3(factor) if factor else Decimal(1)
            rendimiento_decimal = _decimal_bc3(rendimiento)
            if factor and factor_decimal is None:
                factores_invalidos.append(factor)
            elif rendimiento_decimal is None:
                no_numericos.append(f"rendimiento de {codigo} («{rendimiento}»)")
            else:
                cantidad = factor_decimal * rendimiento_decimal
        precio = _decimal_bc3(concepto.get("precio", ""))
        importe = ""
        if cantidad is not None and precio is not None and "%" not in codigo and "&" not in codigo:
            try:
                importe = format(
                    (cantidad * precio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                    "f",
                )
            except Exception:
                no_numericos.append(f"importe de {codigo} (demasiado grande)")
        return {
            "codigo": codigo,
            "codigo_padre": conceptos.get(padre, {}).get("codigo", padre),
            "padre": conceptos.get(padre, {}).get("resumen", ""),
            "nivel": nivel,
            "tipo": tipos.get(concepto.get("tipo_codigo", ""), "sin clasificar"),
            "unidad": concepto.get("unidad", ""),
            "resumen": concepto.get("resumen", ""),
            "descripcion": concepto.get("descripcion", ""),
            "cantidad": _texto_decimal(cantidad) if cantidad is not None else "",
            "precio": concepto.get("precio", ""),
            "importe": importe,
            "medicion_total": mediciones.get((padre, clave_concepto), ""),
            "fecha_precio": concepto.get("fecha_precio", ""),
        }

    # Alias también en padre y medición: referenciar por el sinónimo
    # dejaba la medición sin casa y el padre como fantasma.
    mediciones = {
        (alias.get(padre_m, padre_m), alias.get(hijo_m, hijo_m)): valor_m
        for (padre_m, hijo_m), valor_m in mediciones.items()
    }
    filas: list[dict] = []
    factores_invalidos: list[str] = []
    con_padre: set[str] = set()
    casas_medicion: set[tuple[str, str]] = set()
    fantasmas: list[str] = []

    def _fantasma(codigo: str) -> None:
        if codigo and codigo not in fantasmas:
            fantasmas.append(codigo)

    for padre_crudo, lineas in hijos.items():
        padre = alias.get(padre_crudo, padre_crudo)
        if padre not in conceptos_vistos:
            _fantasma(conceptos.get(padre, {}).get("codigo", padre_crudo))
        for codigo_hijo, factor, rendimiento in lineas:
            clave_hijo = alias.get(clave(codigo_hijo), clave(codigo_hijo))
            if clave_hijo not in conceptos_vistos:
                _fantasma(codigo_hijo)
            con_padre.add(clave_hijo)
            casas_medicion.add((padre, clave_hijo))
            filas.append(fila(clave_hijo, padre, factor, rendimiento))
    for clave_concepto in conceptos:
        if clave_concepto not in con_padre:
            casas_medicion.add(("", clave_concepto))
            filas.append(fila(clave_concepto, "", "", ""))
    for codigo_texto in codigos_con_texto:
        if alias.get(clave(codigo_texto), clave(codigo_texto)) not in conceptos_vistos:
            _fantasma(codigo_texto)
    mediciones_sin_casa = [clave_m for clave_m in mediciones if clave_m not in casas_medicion]
    # Ciclos en la descomposición (A contiene a B y B contiene a A, o
    # un concepto que se contiene a sí mismo): las filas llegan, pero
    # el presupuesto no tiene fondo y cualquier total por niveles se
    # muerde la cola; se declara con sus códigos, no se calla.
    grafo_bc3: dict[str, list[str]] = {}
    for padre_crudo, lineas in hijos.items():
        padre_grafo = alias.get(padre_crudo, padre_crudo)
        for codigo_hijo, _factor, _rendimiento in lineas:
            grafo_bc3.setdefault(padre_grafo, []).append(
                alias.get(clave(codigo_hijo), clave(codigo_hijo))
            )
    ciclos_bc3: list[list[str]] = []
    estado_bc3: dict[str, int] = {}
    pila_bc3: list[str] = []

    def _visitar_bc3(nodo: str) -> None:
        estado_bc3[nodo] = 1
        pila_bc3.append(nodo)
        for siguiente in grafo_bc3.get(nodo, []):
            if estado_bc3.get(siguiente, 0) == 1:
                ciclo = pila_bc3[pila_bc3.index(siguiente) :]
                if ciclo not in ciclos_bc3:
                    ciclos_bc3.append(ciclo)
            elif estado_bc3.get(siguiente, 0) == 0:
                _visitar_bc3(siguiente)
        pila_bc3.pop()
        estado_bc3[nodo] = 2

    for nodo_bc3 in list(grafo_bc3):
        if estado_bc3.get(nodo_bc3, 0) == 0:
            _visitar_bc3(nodo_bc3)
    if len(filas) > MAX_FILAS:
        raise _error_lectura(
            nombre, "tiene más de 2.000.000 de filas, el máximo. No se ha cargado nada."
        )
    avisos.append(
        "BC3 cargado por niveles (obra, capítulo, partida, componente): "
        "no sumes el importe de todos los niveles a la vez, porque los "
        "capítulos ya incluyen sus partidas; filtra por «nivel»."
    )
    if hay_coeficientes:
        avisos.append(
            "El importe es cantidad × precio, sin aplicar los coeficientes "
            "del archivo (costes indirectos, gastos generales, beneficio "
            "ni IVA)."
        )
    if incompletos:
        avisos.append(
            f"Hay {len(incompletos)} registros BC3 incompletos "
            f"({', '.join(incompletos[:10])}): les faltan campos y lo que "
            "falta queda en blanco, sin inventarlo. Revisa el archivo en "
            "tu programa de presupuestos."
        )
    if no_numericos:
        avisos.append(
            f"Hay {len(no_numericos)} valores BC3 que no son un número "
            f"({'; '.join(no_numericos[:10])}): su cantidad, medición o "
            "importe queda en blanco o tal cual venía, sin convertirlo a cero."
        )
    if factores_invalidos:
        avisos.append(
            f"Hay {len(factores_invalidos)} factores de descomposición BC3 "
            "que no son un número: su cantidad e importe quedan en blanco, "
            "no se ha inventado un factor 1."
        )
    if precios_alternativos:
        avisos.append(
            f"Hay {precios_alternativos} precios alternativos (otras épocas "
            "o ámbitos) que no se han cargado: se ha cargado el primer "
            "precio de cada concepto."
        )
    if repetidos:
        detalle_repetidos = ", ".join(
            f"{que} ({cuenta})" for que, cuenta in sorted(repetidos.items())
        )
        codigos_texto = (
            f" Códigos afectados: {', '.join(codigos_repetidos[:10])}." if codigos_repetidos else ""
        )
        avisos.append(
            f"Hay registros BC3 repetidos ({detalle_repetidos}): las "
            "descomposiciones repetidas del mismo padre se han acumulado "
            "sin perder partidas, y en conceptos, textos, alias y "
            "mediciones repetidos se ha cargado el último valor de cada "
            f"campo.{codigos_texto} Revisa el archivo si no esperabas "
            "repetidos."
        )
    if fantasmas:
        avisos.append(
            f"Hay {len(fantasmas)} referencias BC3 a conceptos que el "
            f"archivo no define con ~C ({', '.join(fantasmas[:10])}): "
            "llegan como filas con lo que se sabe de ellas (código y "
            "cantidad o descripción) y el resto en blanco, sin "
            "inventar precio ni resumen. Revisa el archivo en tu "
            "programa de presupuestos."
        )
    if mediciones_sin_casa:
        detalle_mediciones = ", ".join(
            "\\".join(parte for parte in clave_m if parte) or "sin código"
            for clave_m in mediciones_sin_casa[:10]
        )
        avisos.append(
            f"Hay {len(mediciones_sin_casa)} mediciones BC3 que no "
            f"encajan en ninguna fila cargada ({detalle_mediciones}): "
            "no se han cargado, porque su concepto no cuelga de ese "
            "padre en la descomposición. Revisa el archivo en tu "
            "programa de presupuestos."
        )
    if ciclos_bc3:
        detalle_ciclos = "; ".join(
            " → ".join(
                conceptos.get(clave_ciclo, {}).get("codigo", clave_ciclo)
                for clave_ciclo in [*ciclo, ciclo[0]]
            )
            for ciclo in ciclos_bc3[:5]
        )
        avisos.append(
            "Hay un ciclo en las descomposiciones BC3 "
            f"({detalle_ciclos}): un concepto se contiene a sí mismo "
            "directa o indirectamente, así que el presupuesto no "
            "tiene fondo y un total por niveles se mordería la cola. "
            "Las filas han llegado tal cual; revisa el archivo en tu "
            "programa de presupuestos."
        )
    if ignorados:
        detalle = ", ".join(f"~{letra} ({cuenta})" for letra, cuenta in sorted(ignorados.items()))
        avisos.append(
            f"Registros BC3 no cargados (pliegos, gráficos, paramétricos u otros): {detalle}."
        )
    columnas = list(filas[0])
    return columnas, filas, avisos


def _aplanar_xml(elemento: Any, prefijo: str, salida: dict, contador: dict) -> None:
    """Aplana un elemento XML a columnas de ruta con puntos (EIAC).

    Todo lo repetido en la misma ruta —textos, atributos y textos
    mixtos de elementos repetidos— se acumula como lista (llega como
    texto JSON en la celda), nunca sobrescribe al anterior. Las colas
    («<Num>1</Num>cola») y el texto propio del registro también entran.
    """
    for clave_cruda, valor in elemento.attrib.items():
        _poner_lista(
            salida,
            f"{prefijo}@{_nombre_local(clave_cruda)}"
            if prefijo
            else f"@{_nombre_local(clave_cruda)}",
            valor,
        )
    hijos = list(elemento)
    if not hijos:
        texto = _texto_xml(elemento).strip()
        if prefijo:
            _poner_lista(salida, prefijo, texto)
        elif texto:
            _poner_lista(salida, "#texto", texto)
        return
    # Texto mixto («URGENTE<Detalle>x</Detalle>») y texto del propio
    # registro (prefijo vacío): no perderlos.
    texto_propio = (elemento.text or "").strip()
    if texto_propio:
        _poner_lista(salida, f"{prefijo}.#texto" if prefijo else "#texto", texto_propio)
    claves_hijos = _claves_hijos_xml(elemento)
    for hijo in hijos:
        nombre_hijo = claves_hijos[hijo.tag]
        ruta_hijo = f"{prefijo}.{nombre_hijo}" if prefijo else nombre_hijo
        _aplanar_xml(hijo, ruta_hijo, salida, contador)
        if hijo.tail and hijo.tail.strip():
            _poner_lista(salida, f"{ruta_hijo}.#cola", hijo.tail.strip())


def _leer_eiac(nombre: str, contenido: bytes) -> tuple[list[str], list[dict], list[str]]:
    """Lee un fichero EIAC de seguros (XML) aplanando sus registros.

    EIAC es el estándar XML de intercambio entre aseguradoras y
    mediadores (pólizas, recibos, siniestros, liquidaciones); no es un
    formato de texto delimitado. Se cargan como filas los elementos
    repetidos más numerosos (cada recibo, póliza…) con sus datos
    aplanados a columnas de ruta («DatosRecibo.PrimaTotal»); los datos
    de cabecera que rodean a los registros se repiten como columnas
    «cabecera.…». Límite declarado: no se valida el esquema EIAC ni
    se interpretan los códigos de proceso o de ramo; los valores
    llegan tal cual y los grupos repetidos dentro de un registro como
    texto JSON, avisado.
    """
    raiz = _raiz_xml(
        nombre,
        contenido,
        "no es un EIAC válido: los ficheros EIAC son XML y este no se "
        "puede leer como XML. Revisa el archivo o pide a la compañía "
        "que lo vuelva a generar. No se ha cargado nada.",
    )
    # Registros = grupo repetido más superficial que no sea un simple
    # envoltorio. Con pocos recibos y muchas coberturas por recibo, el
    # grupo más numeroso sería «Cobertura» y cada fila perdería su
    # recibo; el registro de verdad es el repetido de arriba.
    padres: dict[int, Any] = {}
    profundidad: dict[int, int] = {id(raiz): 0}
    candidatos: list[tuple[int, int, str, list[Any]]] = []
    for padre in raiz.iter():
        grupos: dict[str, list[Any]] = {}
        for hijo in padre:
            padres[id(hijo)] = padre
            profundidad[id(hijo)] = profundidad[id(padre)] + 1
            grupos.setdefault(hijo.tag, []).append(hijo)
        for etiqueta, grupo in grupos.items():
            if len(grupo) < 2:
                continue
            # Envoltorio: sin atributos ni texto y con varios hijos de
            # la misma etiqueta repetida (p. ej. «Seccion» de recibos).
            # Con un solo hijo es un registro de un solo campo
            # («<Recibo><Num>1</Num></Recibo>»), no un envoltorio: si
            # se descartaba, todo el fichero caía a una fila con JSON.
            envoltorio = all(
                not elemento.attrib
                and not (elemento.text or "").strip()
                and len(elemento) > 1
                and len({hijo.tag for hijo in elemento}) == 1
                for elemento in grupo
            )
            if not envoltorio:
                candidatos.append((profundidad[id(grupo[0])], -len(grupo), etiqueta, grupo))
    candidatos.sort(key=lambda candidato: (candidato[0], candidato[1]))
    mejor: list[Any] = candidatos[0][3] if candidatos else []
    mejor_tag = candidatos[0][2] if candidatos else ""
    mejor_etiqueta = _nombre_local(mejor_tag) if mejor_tag else ""
    ids_registros = {id(elemento) for elemento in mejor}
    # Precalcular qué nodos contienen un registro (los registros y sus
    # ancestros): preguntarlo recorriendo cada hermano por cada fila
    # era cuadrático con miles de registros.
    ids_contienen_registro = set(ids_registros)
    for elemento in mejor:
        ancestro = padres.get(id(elemento))
        while ancestro is not None and id(ancestro) not in ids_contienen_registro:
            ids_contienen_registro.add(id(ancestro))
            ancestro = padres.get(id(ancestro))
    contador: dict = {}
    crudas: list[dict] = []
    if len(mejor) > 1:
        # La cabecera es la misma para casi todas las filas: aplanar
        # cada hermano una sola vez y reutilizarlo, y precalcular por
        # ancestro qué hermanos son cabecera (barrer los miles de
        # registros hermanos por cada fila era el otro cuadrático).
        cache_contexto: dict[int, dict] = {}
        cache_hermanos: dict[int, list[Any]] = {}
        for elemento in mejor:
            registro: dict = {}
            _aplanar_xml(elemento, "", registro, contador)
            if elemento.tail and elemento.tail.strip():
                _poner_lista(registro, "#cola", elemento.tail.strip())
            # Cabecera: lo que rodea a los registros en sus ancestros.
            cadena = {id(elemento)}
            ancestro = padres.get(id(elemento))
            while ancestro is not None:
                cadena.add(id(ancestro))
                ancestro = padres.get(id(ancestro))
            ancestro = padres.get(id(elemento))
            while ancestro is not None:
                # Atributos y texto del propio ancestro (raíz y
                # envoltorios): también son cabecera, no se pierden.
                nombre_ancestro = _nombre_local(ancestro.tag)
                for clave_cruda, valor in ancestro.attrib.items():
                    _poner_lista(
                        registro,
                        f"cabecera.{nombre_ancestro}@{_nombre_local(clave_cruda)}",
                        valor,
                    )
                if (ancestro.text or "").strip():
                    _poner_lista(
                        registro,
                        f"cabecera.{nombre_ancestro}.#texto",
                        ancestro.text.strip(),
                    )
                if ancestro.tail and ancestro.tail.strip():
                    _poner_lista(
                        registro,
                        f"cabecera.{nombre_ancestro}.#cola",
                        ancestro.tail.strip(),
                    )
                hermanos = cache_hermanos.get(id(ancestro))
                if hermanos is None:
                    # Fuera otros registros: su contenido no es cabecera.
                    # Lo que contiene un registro (envoltorios) tampoco;
                    # eso ya excluye a los ancestros de la cadena.
                    hermanos = [
                        hermano
                        for hermano in ancestro
                        if hermano.tag != mejor_tag and id(hermano) not in ids_contienen_registro
                    ]
                    cache_hermanos[id(ancestro)] = hermanos
                for hermano in hermanos:
                    if id(hermano) not in cadena:
                        contexto = cache_contexto.get(id(hermano))
                        if contexto is None:
                            contexto = {}
                            _aplanar_xml(
                                hermano,
                                f"cabecera.{_nombre_local(hermano.tag)}",
                                contexto,
                                contador,
                            )
                            if hermano.tail and hermano.tail.strip():
                                _poner_lista(
                                    contexto,
                                    f"cabecera.{_nombre_local(hermano.tag)}.#cola",
                                    hermano.tail.strip(),
                                )
                            cache_contexto[id(hermano)] = contexto
                        for clave_ctx, valor_ctx in contexto.items():
                            _poner_lista(registro, clave_ctx, valor_ctx)
                ancestro = padres.get(id(ancestro))
            crudas.append(
                {clave: _valor_celda(valor, contador) for clave, valor in registro.items()}
            )
            if len(crudas) > MAX_FILAS:
                raise _error_lectura(
                    nombre,
                    "tiene más de 2.000.000 de filas, el máximo. No se ha cargado nada.",
                )
        avisos = [
            f"EIAC cargado: {len(crudas)} elementos «{mejor_etiqueta}» como "
            "filas, con sus datos aplanados por ruta y la cabecera repetida "
            "en columnas «cabecera.…». No se ha validado el esquema EIAC "
            "ni se han interpretado los códigos de proceso o de ramo."
        ]
        if any(
            clave.startswith("cabecera.") and "total" in clave.lower()
            for registro_crudo in crudas
            for clave in registro_crudo
        ):
            avisos.append(
                "Los totales del pie del fichero llegan repetidos en "
                "columnas «cabecera.…» en cada fila: no los sumes, ya "
                "son el total del fichero."
            )
        # Otros grupos repetidos fuera de los registros (p. ej. recibos
        # y siniestros en el mismo fichero): no son filas; llegan como
        # cabecera repetida y hay que decirlo, no esconderlo.
        otros: list[str] = []
        for _prof, _neg, etiqueta, grupo in candidatos:
            if grupo is mejor:
                continue
            if any(id(elemento) in ids_contienen_registro for elemento in grupo):
                continue
            # Dentro de un registro ya viaja en su fila; fuera, no.
            dentro_de_registro = False
            for elemento in grupo:
                ancestro = padres.get(id(elemento))
                while ancestro is not None:
                    if id(ancestro) in ids_registros:
                        dentro_de_registro = True
                        break
                    ancestro = padres.get(id(ancestro))
                if dentro_de_registro:
                    break
            if not dentro_de_registro:
                otros.append(f"«{etiqueta}» ({len(grupo)})")
        if otros:
            avisos.append(
                "Ojo: el fichero trae otros grupos repetidos "
                f"({', '.join(otros)}) que no se han cargado como filas; "
                f"solo «{mejor_etiqueta}» son filas y lo demás llega en "
                "columnas «cabecera.…» repetidas en cada fila."
            )
    else:
        registro = {}
        _aplanar_xml(raiz, "", registro, contador)
        if not registro:
            raise _error_lectura(nombre, "el EIAC viene vacío: no trae ningún dato.")
        crudas = [{clave: _valor_celda(valor, contador) for clave, valor in registro.items()}]
        avisos = [
            "EIAC cargado como una sola fila aplanada por ruta: el fichero "
            "no trae registros repetidos. No se ha validado el esquema EIAC."
        ]
    columnas, filas = _filas_desde_objetos(crudas, contador)
    _avisos_contador(contador, avisos)
    return columnas, filas, avisos


# Columnas comunes de una operación SEPA, sea adeudo, transferencia o
# apunte de extracto: una fila por operación y nombres en llano para
# poder conciliar sin conocer las etiquetas ISO 20022.
_COLUMNAS_SEPA = [
    "tipo",
    "mensaje",
    "fecha_creacion",
    "lote",
    "fecha",
    "deudor",
    "iban_deudor",
    "acreedor",
    "iban_acreedor",
    "cuenta_extracto",
    "importe",
    "moneda",
    "sentido",
    "estado",
    "reversion",
    "mandato",
    "fecha_mandato",
    "tipo_adeudo",
    "identificador_acreedor",
    "referencia",
    "referencia_interna",
    "concepto",
    "referencia_estructurada",
]


def _hijos_xml(elemento: Any, nombre: str) -> list[Any]:
    """Hijos directos con ese nombre local, sin importar el espacio."""
    if elemento is None:
        return []
    return [hijo for hijo in elemento if _nombre_local(hijo.tag) == nombre]


def _hijo_xml(elemento: Any, nombre: str) -> Any | None:
    """Primer hijo directo con ese nombre local, o None."""
    hijos = _hijos_xml(elemento, nombre)
    return hijos[0] if hijos else None


def _texto_ruta_xml(elemento: Any | None, *nombres: str) -> str:
    """Texto siguiendo hijos directos por nombre local; vacío si falta."""
    actual = elemento
    for nombre in nombres:
        if actual is None:
            return ""
        actual = _hijo_xml(actual, nombre)
    return _texto_xml(actual).strip() if actual is not None else ""


def _primer_texto_xml(elemento: Any | None, rutas: tuple[tuple[str, ...], ...]) -> str:
    """Primer texto no vacío entre varias rutas posibles del estándar."""
    for ruta in rutas:
        texto = _texto_ruta_xml(elemento, *ruta)
        if texto:
            return texto
    return ""


def _importe_sepa(elemento: Any | None) -> tuple[str, str]:
    """Importe y moneda de un elemento Amt/InstdAmt tal cual vienen."""
    if elemento is None:
        return "", ""
    return _texto_xml(elemento).strip(), elemento.attrib.get("Ccy", "").strip()


def _concepto_sepa(elemento: Any | None) -> tuple[str, str]:
    """Concepto libre y referencia estructurada de RmtInf, sin perder nada.

    Puede haber varios «Strd», cada uno con su referencia y varios
    «AddtlRmtInf»: todas las referencias van a la columna estructurada
    y los textos adicionales al concepto, unidos con « | ».
    """
    if elemento is None:
        return "", ""
    libres = [_texto_xml(u).strip() for u in _hijos_xml(elemento, "Ustrd")]
    referencias: list[str] = []
    adicionales: list[str] = []
    for estructurado in _hijos_xml(elemento, "Strd"):
        for referencia in _hijos_xml(_hijo_xml(estructurado, "CdtrRefInf"), "Ref"):
            texto = _texto_xml(referencia).strip()
            if texto:
                referencias.append(texto)
        for adicional in _hijos_xml(estructurado, "AddtlRmtInf"):
            texto = _texto_xml(adicional).strip()
            if texto:
                adicionales.append(texto)
    concepto = " | ".join([t for t in libres if t] + adicionales)
    return concepto, " | ".join(referencias)


def _fila_sepa(**valores: str) -> dict:
    """Fila SEPA con todas las columnas comunes, vacías si no aplican."""
    return {columna: valores.get(columna, "") for columna in _COLUMNAS_SEPA}


def _contraste_sepa(
    avisos: list[str],
    donde: str,
    declarado_numero: str,
    declarado_total: str,
    numero: int,
    total: Decimal,
    importes_malos: int,
    monedas: set[str] | None = None,
) -> None:
    """Contrasta NbOfTxs/CtrlSum declarados con lo leído, en el aviso.

    Nunca corrige ni esconde: si no cuadra, se dice cuánto declara la
    cabecera y cuánto suman las operaciones leídas. Con varias monedas
    no se suman entre sí: el total no se contrasta y se dice por qué
    (el número de operaciones sí se sigue contrastando).
    """
    varias_monedas = bool(monedas and len(monedas) > 1)
    problemas: list[str] = []
    if declarado_numero:
        try:
            declarado_n = int(declarado_numero)
        except ValueError:
            problemas.append(f"declara un número de operaciones no válido («{declarado_numero}»)")
        else:
            if declarado_n != numero:
                problemas.append(f"declara {declarado_n} operaciones y se han leído {numero}")
    total_declarado = _decimal_bc3(declarado_total) if declarado_total else None
    if varias_monedas:
        problemas.append(
            "trae operaciones en monedas distintas "
            f"({', '.join(sorted(monedas or []))}) y no se suman entre sí, "
            "así que el total no se ha contrastado"
        )
    elif declarado_total and total_declarado is None:
        problemas.append(f"declara un total no válido («{declarado_total}»)")
    elif total_declarado is not None and not importes_malos and total_declarado != total:
        problemas.append(
            f"declara un total de {format(total_declarado, 'f')} y las "
            f"operaciones leídas suman {format(total, 'f')} "
            f"(diferencia {format(total - total_declarado, 'f')})"
        )
    if importes_malos:
        problemas.append(
            f"{importes_malos} importes no son números y no han entrado en la suma de contraste"
        )
    if problemas:
        avisos.append(f"Ojo con {donde}: " + "; ".join(problemas) + ".")
    elif declarado_numero or declarado_total:
        avisos.append(
            f"Totales de {donde} contrastados: {numero} operaciones "
            f"que suman {format(total, 'f')}, como declara el archivo."
        )


def _aviso_esenciales_sepa(avisos: list[str], filas: list[dict], campos: tuple[str, ...]) -> None:
    """Avisa de datos esenciales ausentes en las filas SEPA cargadas.

    Las filas entran igual (llegada en bruto), pero una operación sin
    importe, moneda, fecha o partes no debe pasar por buena en silencio.
    """
    faltas = []
    for campo in campos:
        cantidad = sum(1 for fila in filas if not str(fila.get(campo, "")).strip())
        if cantidad:
            faltas.append(f"{campo} en {cantidad}")
    if faltas:
        avisos.append(
            "Ojo: faltan datos esenciales en operaciones cargadas "
            f"({', '.join(faltas)} de {len(filas)} filas). Han entrado "
            "tal cual, con esos huecos vacíos; revisa el archivo o pide "
            "al banco que lo regenere antes de conciliar."
        )


def _leer_sepa_pain(
    nombre: str, cuerpo: Any, adeudo: bool, version: str
) -> tuple[list[str], list[dict], list[str]]:
    """Operaciones de un pain.008 (adeudos) o pain.001 (transferencias)."""
    cabecera = _hijo_xml(cuerpo, "GrpHdr")
    mensaje = _texto_ruta_xml(cabecera, "MsgId")
    creacion = _texto_ruta_xml(cabecera, "CreDtTm")
    tipo = "adeudo SEPA" if adeudo else "transferencia SEPA"
    filas: list[dict] = []
    avisos: list[str] = []
    total = Decimal(0)
    importes_malos = 0
    monedas: set[str] = set()
    for lote in _hijos_xml(cuerpo, "PmtInf"):
        referencia_lote = _texto_ruta_xml(lote, "PmtInfId")
        fecha = _primer_texto_xml(
            lote,
            (
                ("ReqdColltnDt",),
                ("ReqdColltnDt", "Dt"),
                ("ReqdColltnDt", "DtTm"),
                ("ReqdExctnDt",),
                ("ReqdExctnDt", "Dt"),
                ("ReqdExctnDt", "DtTm"),
            ),
        )
        # La parte que ordena el lote: acreedor en adeudos, deudor en
        # transferencias. La otra parte va en cada operación.
        if adeudo:
            nombre_lote = _texto_ruta_xml(lote, "Cdtr", "Nm")
            iban_lote = _texto_ruta_xml(lote, "CdtrAcct", "Id", "IBAN")
            identificador_acreedor = _primer_texto_xml(
                lote,
                (
                    ("CdtrSchmeId", "Id", "PrvtId", "Othr", "Id"),
                    ("CdtrSchmeId", "Id", "OrgId", "Othr", "Id"),
                ),
            )
            tipo_adeudo = _texto_ruta_xml(lote, "PmtTpInf", "SeqTp")
            operaciones = _hijos_xml(lote, "DrctDbtTxInf")
        else:
            nombre_lote = _texto_ruta_xml(lote, "Dbtr", "Nm")
            iban_lote = _texto_ruta_xml(lote, "DbtrAcct", "Id", "IBAN")
            identificador_acreedor = ""
            tipo_adeudo = ""
            operaciones = _hijos_xml(lote, "CdtTrfTxInf")
        total_lote = Decimal(0)
        malos_lote = 0
        monedas_lote: set[str] = set()
        for operacion in operaciones:
            if adeudo:
                importe, moneda = _importe_sepa(_hijo_xml(operacion, "InstdAmt"))
                deudor = _texto_ruta_xml(operacion, "Dbtr", "Nm")
                iban_deudor = _texto_ruta_xml(operacion, "DbtrAcct", "Id", "IBAN")
                acreedor, iban_acreedor = nombre_lote, iban_lote
                mandato = _texto_ruta_xml(operacion, "DrctDbtTx", "MndtRltdInf", "MndtId")
                fecha_mandato = _texto_ruta_xml(operacion, "DrctDbtTx", "MndtRltdInf", "DtOfSgntr")
                tipo_adeudo_op = _texto_ruta_xml(operacion, "PmtTpInf", "SeqTp") or tipo_adeudo
                # El identificador de acreedor de la operación manda
                # sobre el del lote cuando trae el suyo.
                identificador_op = _primer_texto_xml(
                    operacion,
                    (
                        ("DrctDbtTx", "CdtrSchmeId", "Id", "PrvtId", "Othr", "Id"),
                        ("DrctDbtTx", "CdtrSchmeId", "Id", "OrgId", "Othr", "Id"),
                        ("CdtrSchmeId", "Id", "PrvtId", "Othr", "Id"),
                        ("CdtrSchmeId", "Id", "OrgId", "Othr", "Id"),
                    ),
                )
            else:
                importe, moneda = _importe_sepa(
                    _hijo_xml(_hijo_xml(operacion, "Amt"), "InstdAmt")
                    if _hijo_xml(operacion, "Amt") is not None
                    else None
                )
                if not importe:
                    importe, moneda = _importe_sepa(
                        _hijo_xml(_hijo_xml(_hijo_xml(operacion, "Amt"), "EqvtAmt"), "Amt")
                        if _hijo_xml(operacion, "Amt") is not None
                        else None
                    )
                deudor, iban_deudor = nombre_lote, iban_lote
                acreedor = _texto_ruta_xml(operacion, "Cdtr", "Nm")
                iban_acreedor = _texto_ruta_xml(operacion, "CdtrAcct", "Id", "IBAN")
                mandato = ""
                fecha_mandato = ""
                tipo_adeudo_op = ""
                identificador_op = ""
            concepto, estructurada = _concepto_sepa(_hijo_xml(operacion, "RmtInf"))
            filas.append(
                _fila_sepa(
                    tipo=tipo,
                    mensaje=mensaje,
                    fecha_creacion=creacion,
                    lote=referencia_lote,
                    fecha=fecha,
                    deudor=deudor,
                    iban_deudor=iban_deudor,
                    acreedor=acreedor,
                    iban_acreedor=iban_acreedor,
                    importe=importe,
                    moneda=moneda,
                    mandato=mandato,
                    fecha_mandato=fecha_mandato,
                    tipo_adeudo=tipo_adeudo_op,
                    identificador_acreedor=identificador_op or identificador_acreedor,
                    referencia=_texto_ruta_xml(operacion, "PmtId", "EndToEndId"),
                    referencia_interna=_texto_ruta_xml(operacion, "PmtId", "InstrId"),
                    concepto=concepto,
                    referencia_estructurada=estructurada,
                )
            )
            if moneda:
                monedas_lote.add(moneda)
                monedas.add(moneda)
            valor = _decimal_bc3(importe) if importe else None
            if valor is None:
                malos_lote += 1
            else:
                total_lote += valor
            if len(filas) > MAX_FILAS:
                raise _error_lectura(
                    nombre,
                    "tiene más de 2.000.000 de operaciones, el máximo. No se ha cargado nada.",
                )
        _contraste_sepa(
            avisos,
            f"el lote «{referencia_lote or 'sin referencia'}»",
            _texto_ruta_xml(lote, "NbOfTxs"),
            _texto_ruta_xml(lote, "CtrlSum"),
            len(operaciones),
            total_lote,
            malos_lote,
            monedas_lote,
        )
        total += total_lote
        importes_malos += malos_lote
    if not filas:
        raise _error_lectura(
            nombre,
            f"es un archivo SEPA {version or ''} pero no trae ninguna "
            "operación que cargar. No se ha cargado nada.".replace("  ", " "),
        )
    _contraste_sepa(
        avisos,
        "la cabecera del mensaje",
        _texto_ruta_xml(cabecera, "NbOfTxs"),
        _texto_ruta_xml(cabecera, "CtrlSum"),
        len(filas),
        total,
        importes_malos,
        monedas,
    )
    _aviso_esenciales_sepa(
        avisos,
        filas,
        (
            "importe",
            "moneda",
            "fecha",
            "deudor",
            "iban_deudor",
            "acreedor",
            "iban_acreedor",
            *(("mandato", "identificador_acreedor") if adeudo else ()),
        ),
    )
    avisos.insert(
        0,
        f"SEPA {version} cargado: {len(filas)} operaciones de "
        f"{'adeudo (cobros por domiciliación)' if adeudo else 'transferencia'} "
        "como filas. Solo se ha leído el archivo: no se ha validado el "
        "esquema oficial SEPA ni se ha enviado nada al banco. Importes, "
        "fechas e IBAN llegan tal cual; comprueba los IBAN con «Comprobar "
        "calidad» si lo necesitas.",
    )
    return list(_COLUMNAS_SEPA), filas, avisos


def _saldo_camt(extracto: Any, codigo: str) -> tuple[Decimal, str] | None:
    """Saldo OPBD/CLBD con signo (DBIT negativo) y su moneda."""
    for saldo in _hijos_xml(extracto, "Bal"):
        if _texto_ruta_xml(saldo, "Tp", "CdOrPrtry", "Cd") != codigo:
            continue
        importe, moneda = _importe_sepa(_hijo_xml(saldo, "Amt"))
        valor = _decimal_bc3(importe) if importe else None
        if valor is None:
            return None
        if _texto_ruta_xml(saldo, "CdtDbtInd") == "DBIT":
            return -abs(valor), moneda
        return abs(valor), moneda
    return None


def _importe_detalle_camt(detalle: Any) -> tuple[str, str]:
    """Importe y moneda propios de un TxDtls, vacío si no trae."""
    for ruta in (("AmtDtls", "TxAmt", "Amt"), ("AmtDtls", "InstdAmt", "Amt"), ("Amt",)):
        elemento = detalle
        for paso in ruta:
            elemento = _hijo_xml(elemento, paso) if elemento is not None else None
        if elemento is not None and _texto_xml(elemento).strip():
            return _importe_sepa(elemento)
    return "", ""


def _leer_sepa_camt(
    nombre: str, cuerpo: Any, version: str
) -> tuple[list[str], list[dict], list[str]]:
    """Apuntes de un camt.053 (extracto de cuenta), una fila por apunte.

    Importe con signo desde la cuenta: abono positivo, cargo negativo,
    para conciliar igual que un extracto CSV. Si un apunte agrupa
    varios detalles, sale una fila por detalle —también el que no trae
    importe, vacío y avisado— con el signo propio de cada detalle si lo
    declara; la suma de detalles se contrasta con el apunte. Los
    totales se contrastan sobre los apuntes, nunca sumando monedas
    distintas. Estado «Sts» plano o «Sts/Cd» y reversión «RvslInd»
    visible en su columna.
    """
    cabecera = _hijo_xml(cuerpo, "GrpHdr")
    mensaje = _texto_ruta_xml(cabecera, "MsgId")
    creacion = _texto_ruta_xml(cabecera, "CreDtTm")
    filas: list[dict] = []
    avisos: list[str] = []
    reversiones = 0
    detalles_sin_importe = 0
    for extracto in _hijos_xml(cuerpo, "Stmt"):
        cuenta = _texto_ruta_xml(extracto, "Acct", "Id", "IBAN")
        titular = _texto_ruta_xml(extracto, "Acct", "Ownr", "Nm")
        apuntes = _hijos_xml(extracto, "Ntry")
        creditos = Decimal(0)
        debitos = Decimal(0)
        num_creditos = 0
        num_debitos = 0
        importes_malos = 0
        detalles_expandidos = 0
        monedas: set[str] = set()
        monedas_creditos: set[str] = set()
        monedas_debitos: set[str] = set()
        for apunte in apuntes:
            importe_txt, moneda = _importe_sepa(_hijo_xml(apunte, "Amt"))
            valor = _decimal_bc3(importe_txt) if importe_txt else None
            sentido_codigo = _texto_ruta_xml(apunte, "CdtDbtInd")
            if moneda:
                monedas.add(moneda)
                if sentido_codigo == "CRDT":
                    monedas_creditos.add(moneda)
                elif sentido_codigo == "DBIT":
                    monedas_debitos.add(moneda)
            if valor is None:
                importes_malos += 1
            elif sentido_codigo == "CRDT":
                creditos += abs(valor)
                num_creditos += 1
            elif sentido_codigo == "DBIT":
                debitos += abs(valor)
                num_debitos += 1
            fecha = _primer_texto_xml(
                apunte,
                (
                    ("BookgDt", "Dt"),
                    ("BookgDt", "DtTm"),
                    ("ValDt", "Dt"),
                    ("ValDt", "DtTm"),
                ),
            )
            estado = _primer_texto_xml(apunte, (("Sts",), ("Sts", "Cd"), ("Sts", "Prtry")))
            reversion_txt = _texto_ruta_xml(apunte, "RvslInd").lower()
            reversion = (
                "sí"
                if reversion_txt in ("true", "1")
                else "no"
                if reversion_txt in ("false", "0")
                else reversion_txt
            )
            if reversion == "sí":
                reversiones += 1
            detalles: list[Any] = []
            for grupo in _hijos_xml(apunte, "NtryDtls"):
                detalles.extend(_hijos_xml(grupo, "TxDtls"))
            # Varios detalles = una fila por detalle, traiga importe o
            # no: el que no lo trae no desaparece ni hereda el del
            # apunte (duplicaría el dinero), sale vacío y avisado.
            unidades: list[Any] = (
                detalles if len(detalles) > 1 else [detalles[0] if detalles else None]
            )
            if len(unidades) > 1:
                detalles_expandidos += len(unidades)
            # Contraste suma de detalles contra el apunte, con el signo
            # propio de cada detalle y sin mezclar monedas.
            if len(detalles) > 1 and valor is not None:
                suma_detalles = Decimal(0)
                monedas_detalle: set[str] = set()
                contrastable = True
                for detalle_suma in detalles:
                    importe_det, moneda_det = _importe_detalle_camt(detalle_suma)
                    valor_det = _decimal_bc3(importe_det) if importe_det else None
                    if valor_det is None:
                        contrastable = False
                        continue
                    if moneda_det:
                        monedas_detalle.add(moneda_det)
                    codigo_det = _texto_ruta_xml(detalle_suma, "CdtDbtInd") or sentido_codigo
                    if codigo_det == "DBIT":
                        suma_detalles -= abs(valor_det)
                    elif codigo_det == "CRDT":
                        suma_detalles += abs(valor_det)
                    else:
                        contrastable = False
                if monedas_detalle and moneda and monedas_detalle != {moneda}:
                    avisos.append(
                        "Ojo con un apunte agrupado: sus detalles vienen en "
                        f"moneda distinta ({', '.join(sorted(monedas_detalle))}) "
                        f"que el apunte ({moneda}); no se ha contrastado la "
                        "suma de detalles."
                    )
                elif contrastable:
                    apunte_con_signo = -abs(valor) if sentido_codigo == "DBIT" else abs(valor)
                    if suma_detalles != apunte_con_signo:
                        avisos.append(
                            "Ojo con un apunte agrupado: la suma de sus "
                            f"detalles es {format(suma_detalles, 'f')} y el "
                            f"apunte declara {format(apunte_con_signo, 'f')} "
                            "(descuadre de "
                            f"{format(suma_detalles - apunte_con_signo, 'f')}). "
                            "Han entrado los detalles tal cual."
                        )
            for detalle in unidades:
                # El signo propio del detalle manda sobre el del apunte.
                codigo_fila = (
                    _texto_ruta_xml(detalle, "CdtDbtInd") if detalle is not None else ""
                ) or sentido_codigo
                sentido = (
                    "abono"
                    if codigo_fila == "CRDT"
                    else "cargo"
                    if codigo_fila == "DBIT"
                    else codigo_fila
                )
                if detalle is not None and len(unidades) > 1:
                    importe_fila, moneda_fila = _importe_detalle_camt(detalle)
                    if not importe_fila:
                        detalles_sin_importe += 1
                        moneda_fila = moneda_fila or moneda
                else:
                    importe_fila, moneda_fila = importe_txt, moneda
                valor_fila = _decimal_bc3(importe_fila) if importe_fila else None
                if valor_fila is not None and codigo_fila == "DBIT":
                    importe_fila = format(-abs(valor_fila), "f")
                elif valor_fila is not None and codigo_fila == "CRDT":
                    importe_fila = format(abs(valor_fila), "f")
                concepto, estructurada = _concepto_sepa(
                    _hijo_xml(detalle, "RmtInf") if detalle is not None else None
                )
                if not concepto:
                    concepto = _texto_ruta_xml(apunte, "AddtlNtryInf")
                deudor = (
                    _texto_ruta_xml(detalle, "RltdPties", "Dbtr", "Nm")
                    if detalle is not None
                    else ""
                )
                acreedor = (
                    _texto_ruta_xml(detalle, "RltdPties", "Cdtr", "Nm")
                    if detalle is not None
                    else ""
                )
                # En un cargo el deudor es el titular y en un abono el
                # acreedor, si el detalle no lo repite.
                if codigo_fila == "DBIT" and not deudor:
                    deudor = titular
                if codigo_fila == "CRDT" and not acreedor:
                    acreedor = titular
                filas.append(
                    _fila_sepa(
                        tipo="apunte de extracto SEPA",
                        mensaje=mensaje,
                        fecha_creacion=creacion,
                        lote=_texto_ruta_xml(extracto, "Id"),
                        fecha=fecha,
                        deudor=deudor,
                        iban_deudor=(
                            _texto_ruta_xml(detalle, "RltdPties", "DbtrAcct", "Id", "IBAN")
                            if detalle is not None
                            else ""
                        )
                        or (cuenta if codigo_fila == "DBIT" else ""),
                        acreedor=acreedor,
                        iban_acreedor=(
                            _texto_ruta_xml(detalle, "RltdPties", "CdtrAcct", "Id", "IBAN")
                            if detalle is not None
                            else ""
                        )
                        or (cuenta if codigo_fila == "CRDT" else ""),
                        cuenta_extracto=cuenta,
                        importe=importe_fila,
                        moneda=moneda_fila,
                        sentido=sentido,
                        estado=estado,
                        reversion=reversion,
                        mandato=(
                            _texto_ruta_xml(detalle, "Refs", "MndtId")
                            if detalle is not None
                            else ""
                        ),
                        referencia=(
                            _primer_texto_xml(
                                detalle,
                                (("Refs", "EndToEndId"), ("Refs", "TxId")),
                            )
                            if detalle is not None
                            else ""
                        ),
                        referencia_interna=_texto_ruta_xml(apunte, "AcctSvcrRef"),
                        concepto=concepto,
                        referencia_estructurada=estructurada,
                    )
                )
                if len(filas) > MAX_FILAS:
                    raise _error_lectura(
                        nombre,
                        "tiene más de 2.000.000 de apuntes, el máximo. No se ha cargado nada.",
                    )
        resumen = _hijo_xml(extracto, "TxsSummry")
        _contraste_sepa(
            avisos,
            "el resumen del extracto",
            _texto_ruta_xml(resumen, "TotalEntries", "NbOfNtries"),
            _texto_ruta_xml(resumen, "TotalEntries", "Sum"),
            len(apuntes),
            creditos + debitos,
            importes_malos,
            monedas,
        )
        _contraste_sepa(
            avisos,
            "los abonos del resumen",
            _texto_ruta_xml(resumen, "TotalCdtNtries", "NbOfNtries"),
            _texto_ruta_xml(resumen, "TotalCdtNtries", "Sum"),
            num_creditos,
            creditos,
            0,
            monedas_creditos,
        )
        _contraste_sepa(
            avisos,
            "los cargos del resumen",
            _texto_ruta_xml(resumen, "TotalDbtNtries", "NbOfNtries"),
            _texto_ruta_xml(resumen, "TotalDbtNtries", "Sum"),
            num_debitos,
            debitos,
            0,
            monedas_debitos,
        )
        saldo_apertura = _saldo_camt(extracto, "OPBD")
        saldo_cierre = _saldo_camt(extracto, "CLBD")
        if saldo_apertura is not None and saldo_cierre is not None and not importes_malos:
            apertura, moneda_apertura = saldo_apertura
            cierre, moneda_cierre = saldo_cierre
            monedas_saldo = {m for m in (moneda_apertura, moneda_cierre) if m}
            if len(monedas) > 1 or (monedas_saldo and monedas and monedas_saldo != monedas):
                avisos.append(
                    "Ojo con los saldos: vienen en moneda distinta que los "
                    "apuntes o entre sí (saldos: "
                    f"{', '.join(sorted(monedas_saldo)) or 'sin moneda'}; "
                    f"apuntes: {', '.join(sorted(monedas)) or 'sin moneda'}) "
                    "y no se han contrastado, porque no se suman monedas "
                    "distintas."
                )
                calculado = cierre
            else:
                calculado = apertura + creditos - debitos
                if calculado == cierre:
                    avisos.append(
                        f"Saldos contrastados: apertura {format(apertura, 'f')} "
                        f"+ abonos {format(creditos, 'f')} − cargos "
                        f"{format(debitos, 'f')} = cierre {format(cierre, 'f')}."
                    )
                else:
                    avisos.append(
                        f"Ojo con los saldos: apertura {format(apertura, 'f')} "
                        f"+ abonos {format(creditos, 'f')} − cargos "
                        f"{format(debitos, 'f')} da {format(calculado, 'f')} y "
                        f"el cierre declarado es {format(cierre, 'f')} "
                        f"(diferencia {format(calculado - cierre, 'f')})."
                    )
        if detalles_expandidos:
            avisos.append(
                f"Hay apuntes agrupados que se han abierto en "
                f"{detalles_expandidos} filas de detalle; "
                "los totales se han contrastado sobre los apuntes."
            )
    if detalles_sin_importe:
        avisos.append(
            f"Ojo: {detalles_sin_importe} "
            f"{'detalle' if detalles_sin_importe == 1 else 'detalles'} de "
            "apuntes agrupados venían sin importe: han entrado como filas "
            "con el importe vacío para no desaparecer ni duplicar el del "
            "apunte."
        )
    if reversiones:
        avisos.append(
            f"Ojo: hay {reversiones} "
            f"{'apunte marcado' if reversiones == 1 else 'apuntes marcados'} "
            "como reversión (columna «reversion» = sí): anulan un apunte "
            "anterior, tenlo en cuenta al conciliar para no contar dos veces."
        )
    if not filas:
        raise _error_lectura(
            nombre,
            "es un extracto SEPA pero no trae ningún apunte que cargar. No se ha cargado nada.",
        )
    _aviso_esenciales_sepa(
        avisos, filas, ("importe", "moneda", "fecha", "sentido", "cuenta_extracto")
    )
    avisos.insert(
        0,
        f"SEPA {version} cargado: {len(filas)} apuntes de extracto como "
        "filas, importe con signo (abono positivo, cargo negativo). Solo "
        "se ha leído el archivo: no se ha validado el esquema oficial "
        "SEPA ni se ha enviado nada al banco.",
    )
    return list(_COLUMNAS_SEPA), filas, avisos


def _tipo_sepa(raiz: Any) -> tuple[str, Any, str] | None:
    """Tipo SEPA de un XML por su cuerpo ISO 20022, o None si no lo es.

    Devuelve (clase, cuerpo, versión): clase «adeudo», «transferencia»
    o «extracto». La versión sale del espacio de nombres
    (``pain.008.001.02``…); sin espacio, se reconoce por las etiquetas
    y la versión queda como el nombre genérico.
    """
    cuerpos = {
        "CstmrDrctDbtInitn": ("adeudo", "pain.008"),
        "CstmrCdtTrfInitn": ("transferencia", "pain.001"),
        "BkToCstmrStmt": ("extracto", "camt.053"),
    }
    for hijo in raiz:
        encontrado = cuerpos.get(_nombre_local(hijo.tag))
        if encontrado:
            clase, generica = encontrado
            espacio = hijo.tag[1:].split("}", 1)[0] if hijo.tag.startswith("{") else ""
            coincidencia = re.search(r"(pain|camt)\.\d{3}\.\d{3}\.\d{2}", espacio)
            return clase, hijo, coincidencia.group(0) if coincidencia else generica
    return None


def _leer_sepa(nombre: str, contenido: bytes) -> tuple[list[str], list[dict], list[str]]:
    """Lee un archivo SEPA bancario (XML ISO 20022) como operaciones.

    Adeudos pain.008, transferencias pain.001 y extractos camt.053,
    con una fila por operación: deudor y acreedor con su IBAN, importe
    y moneda, fecha de cobro/ejecución/apunte, mandato y tipo de
    adeudo, referencias y concepto. Los totales declarados en
    cabecera, lotes y resumen/saldos del extracto se contrastan con
    lo leído y cualquier descuadre se avisa, nunca se corrige en
    silencio. Límites declarados: solo lectura, no se valida el
    esquema oficial SEPA ni se envía nada al banco; valores tal cual.
    """
    raiz = _raiz_xml(
        nombre,
        contenido,
        "no es un SEPA válido: los ficheros SEPA son XML "
        "(pain.001, pain.008 o camt.053) y este no se puede leer "
        "como XML. Revisa el archivo o pide al banco que lo vuelva "
        "a generar. No se ha cargado nada.",
    )
    detectado = _tipo_sepa(raiz)
    if detectado is None:
        raise _error_lectura(
            nombre,
            "es XML pero no parece un SEPA de adeudos (pain.008), "
            "transferencias (pain.001) ni extracto (camt.053). Si es "
            "otro XML, súbelo con extensión .xml. No se ha cargado nada.",
        )
    clase, cuerpo, version = detectado
    if clase == "extracto":
        columnas, filas, avisos = _leer_sepa_camt(nombre, cuerpo, version)
    else:
        columnas, filas, avisos = _leer_sepa_pain(
            nombre, cuerpo, adeudo=clase == "adeudo", version=version
        )
    # Un segundo cuerpo ISO 20022 en el mismo Document no se carga:
    # se avisa con su nombre en vez de desaparecer en silencio.
    cuerpos = [
        _nombre_local(hijo.tag)
        for hijo in raiz
        if _nombre_local(hijo.tag) in ("CstmrDrctDbtInitn", "CstmrCdtTrfInitn", "BkToCstmrStmt")
    ]
    if len(cuerpos) > 1:
        avisos.append(
            "Ojo: el archivo trae más de un cuerpo SEPA "
            f"({', '.join(cuerpos)}); solo se ha cargado el primero "
            f"(«{cuerpos[0]}») y el resto no se ha cargado. Divide el "
            "archivo si necesitas también lo demás."
        )
    return columnas, filas, avisos


def _leer_avro(nombre: str, contenido: bytes) -> tuple[list[str], list[dict], list[str]]:
    """Lee un Avro en bruto con fastavro: esquema incrustado, filas tal cual.

    Registros anidados y listas llegan como texto JSON en su celda
    (avisado), binario como texto UTF-8 o hexadecimal «0x…» (avisado
    en los dos casos), fechas y decimales como texto ISO/sin perder
    precisión. Si el archivo lo escribió ETLMaster, los nombres de
    columna originales se restauran desde la documentación del campo
    (Avro no admite espacios ni acentos en nombres de campo). Las
    columnas se construyen por posición del campo, no por nombre en un
    diccionario: si el nombre original de un campo coincide con el de
    otro («a» restaurado a «b» junto a un campo «b»), renombrar con
    «(2)» y avisar, como en el resto de formatos, en vez de que una
    columna tape a la otra y se pierda.
    """
    import fastavro

    avisos: list[str] = []
    contador: dict = {}
    try:
        lector = fastavro.reader(io.BytesIO(contenido))
        esquema = lector.writer_schema or {}
        campos = esquema.get("fields", []) if isinstance(esquema, dict) else []
        nombres_campos: list[str] = []
        nombres_columnas: list[str] = []
        documentos_invalidos = 0
        for campo in campos:
            if not isinstance(campo, dict) or not isinstance(campo.get("name"), str):
                continue
            nombre_campo = campo["name"]
            nombres_campos.append(nombre_campo)
            original = nombre_campo
            doc = campo.get("doc", "")
            if isinstance(doc, str) and doc.startswith("etlmaster:nombre-original:"):
                try:
                    restaurado = json.loads(doc.split(":", 2)[2])
                except ValueError:
                    restaurado = None
                if isinstance(restaurado, str):
                    original = restaurado
                else:
                    # Doc ajeno o dañado (no es un texto): se usa el
                    # nombre del campo y se avisa, no se inventa.
                    documentos_invalidos += 1
            nombres_columnas.append(original)
        if documentos_invalidos:
            avisos.append(
                "La documentación de nombre original de "
                f"{documentos_invalidos} "
                f"{'campo' if documentos_invalidos == 1 else 'campos'} "
                "no era un texto válido: se ha usado el nombre del "
                "campo tal cual viene en el Avro."
            )
        columnas = _nombres_unicos(nombres_columnas, avisos)
        filas: list[dict] = []
        for registro in lector:
            if not isinstance(registro, dict):
                raise _error_lectura(nombre, "el Avro no trae registros que cargar como filas.")
            if nombres_campos:
                filas.append(
                    {
                        columna: _valor_celda(registro.get(campo), contador)
                        for columna, campo in zip(columnas, nombres_campos, strict=True)
                    }
                )
            else:
                filas.append(
                    {
                        _texto_clave(clave, contador): _valor_celda(valor, contador)
                        for clave, valor in registro.items()
                    }
                )
            if len(filas) > MAX_FILAS:
                raise _error_lectura(
                    nombre,
                    "tiene más de 2.000.000 de filas, el máximo. No se ha cargado nada.",
                )
    except ValueError as fallo:
        if str(fallo).startswith("No se ha podido leer"):
            raise
        raise _error_lectura(
            nombre, "no es un Avro válido o está dañado. No se ha cargado nada."
        ) from None
    except Exception:
        raise _error_lectura(
            nombre, "no es un Avro válido o está dañado. No se ha cargado nada."
        ) from None
    if not nombres_campos:
        # Esquema sin campos (no es un registro): columnas desde las
        # filas, si las hay, con el mismo criterio que el resto.
        if not filas:
            raise _error_lectura(nombre, "el Avro viene sin filas ni columnas.")
        columnas, filas = _filas_desde_objetos(filas, contador)
    elif not columnas:
        raise _error_lectura(nombre, "el Avro viene sin filas ni columnas.")
    _avisos_contador(contador, avisos)
    return columnas, filas, avisos


def _error_sin_pyarrow(nombre: str) -> ValueError:
    """Error llano exacto cuando falta el extra opcional «parquet»."""
    return _error_lectura(
        nombre,
        "Parquet, Feather y ORC necesitan el extra opcional «parquet», que "
        "no está instalado. Instálalo desde Ajustes y ayuda con "
        "«Instalar el extra Parquet» (gratis, sin permisos de "
        "administrador) y vuelve a intentarlo. No se ha cargado nada.",
    )


def _pyarrow(nombre: str) -> Any:
    """Importa pyarrow (extra opcional) o error llano de activación.

    Un pyarrow parcial o roto (sin versión o sin sus submódulos)
    cuenta como no instalado: error en llano, nunca una traza.
    """
    try:
        import pyarrow
        import pyarrow.feather  # noqa: F401
        import pyarrow.orc  # noqa: F401
        import pyarrow.parquet  # noqa: F401
    except ImportError:
        raise _error_sin_pyarrow(nombre) from None
    if not getattr(pyarrow, "__version__", None):
        raise _error_sin_pyarrow(nombre)
    return pyarrow


_NOMBRE_FORMATO_PYARROW = {"parquet": "Parquet", "feather": "Feather", "orc": "ORC"}


def _feather_v1(feather: Any, contenido: bytes) -> Any:
    """Lee un Feather V1 antiguo sin el aviso de deprecación de pyarrow."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        return feather.read_table(io.BytesIO(contenido))


def _leer_pyarrow(
    nombre: str, contenido: bytes, formato: str
) -> tuple[list[str], list[dict], list[str]]:
    """Lee Parquet/Feather/ORC con pyarrow (extra «parquet»), en bruto.

    Mapeo de tipos: entero y decimal con precisión tal cual (el decimal
    exacto llega como texto sin perder dígitos), fecha/hora/timestamp
    como texto ISO, sí/no como booleano, binario como texto UTF-8 o
    hexadecimal «0x…» (avisado en los dos casos), y listas/objetos
    anidados como texto JSON válido en su celda, avisado. Nulos como
    vacío (None). Las columnas se construyen por posición, no por
    nombre en un diccionario: dos columnas con el mismo nombre llegan
    las dos, renombrada la repetida con «(2)» y avisado, como en el
    resto de formatos. Todo fallo de pyarrow —al leer o al convertir
    valores fuera de rango— sale en lenguaje llano, nunca como traza.
    """
    _pyarrow(nombre)
    nombre_formato = _NOMBRE_FORMATO_PYARROW[formato]

    def _error_formato() -> ValueError:
        return _error_lectura(
            nombre,
            f"no es un {nombre_formato} válido o está dañado. No se ha cargado nada.",
        )

    def _error_topes() -> ValueError:
        return _error_lectura(
            nombre,
            "supera el máximo de 2.000.000 de filas o 1000 columnas. "
            "Divídelo en partes y vuelve a subirlo. No se ha cargado nada.",
        )

    try:
        if formato == "parquet":
            import pyarrow.parquet as pq

            # Metadatos antes de materializar: un Parquet hostil no debe
            # desplegarse entero para descubrir que supera los topes.
            archivo_pq = pq.ParquetFile(io.BytesIO(contenido))
            if (
                archivo_pq.metadata.num_rows > MAX_FILAS
                or len(archivo_pq.schema_arrow.names) > MAX_COLUMNAS
            ):
                raise _error_topes()
            tabla = archivo_pq.read()
        elif formato == "feather":
            import pyarrow.feather as feather
            import pyarrow.ipc as ipc

            try:
                lector_ipc = ipc.open_file(io.BytesIO(contenido))
            except Exception:
                lector_ipc = None
            if lector_ipc is not None:
                if (
                    len(lector_ipc.schema.names) > MAX_COLUMNAS
                    or sum(
                        lector_ipc.get_batch(i).num_rows
                        for i in range(lector_ipc.num_record_batches)
                    )
                    > MAX_FILAS
                ):
                    raise _error_topes()
                tabla = lector_ipc.read_all()
            else:
                # Feather en flujo (IPC stream) o Feather V1 antiguo:
                # son Feather válidos y rechazarlos como dañados era
                # mentir. El flujo se cuenta por lotes antes de juntar.
                try:
                    lector_flujo = ipc.open_stream(io.BytesIO(contenido))
                    if len(lector_flujo.schema.names) > MAX_COLUMNAS:
                        raise _error_topes()
                    lotes = []
                    total_filas = 0
                    for lote in lector_flujo:
                        total_filas += lote.num_rows
                        if total_filas > MAX_FILAS:
                            raise _error_topes()
                        lotes.append(lote)
                    import pyarrow as pa

                    tabla = pa.Table.from_batches(lotes, schema=lector_flujo.schema)
                except ValueError as fallo:
                    if str(fallo).startswith("No se ha podido leer"):
                        raise
                    tabla = _feather_v1(feather, contenido)
                except Exception:
                    tabla = _feather_v1(feather, contenido)
        else:
            import pyarrow.orc as orc

            archivo_orc = orc.ORCFile(io.BytesIO(contenido))
            if archivo_orc.nrows > MAX_FILAS or len(archivo_orc.schema.names) > MAX_COLUMNAS:
                raise _error_topes()
            tabla = archivo_orc.read()
    except ValueError as fallo:
        if str(fallo).startswith("No se ha podido leer"):
            raise
        raise _error_formato() from None
    except Exception:
        raise _error_formato() from None
    if tabla.num_rows > MAX_FILAS or tabla.num_columns > MAX_COLUMNAS:
        raise _error_topes()
    avisos: list[str] = []
    columnas = _nombres_unicos(list(tabla.column_names), avisos)
    contador: dict = {}
    try:
        # Por posición: tabla.to_pylist() es una lista de diccionarios
        # y dos columnas homónimas se tapaban la una a la otra.
        valores_por_columna = [columna.to_pylist() for columna in tabla.columns]
    except Exception:
        raise _error_lectura(
            nombre,
            "trae valores que no se pueden convertir a datos legibles "
            "(por ejemplo, fechas fuera del rango que se puede "
            "representar o campos repetidos dentro de un objeto). "
            "Revisa el archivo y vuelve a subirlo. No se ha cargado nada.",
        ) from None
    filas = [
        {
            columna: _valor_celda(valores[indice], contador)
            for columna, valores in zip(columnas, valores_por_columna, strict=True)
        }
        for indice in range(tabla.num_rows)
    ]
    _avisos_contador(contador, avisos)
    return columnas, filas, avisos


def leer_archivo(
    nombre: str, contenido: bytes, opciones: dict | None = None
) -> tuple[list[str], list[dict]]:
    """Lee un archivo de datos en bruto, sin limpiar nada.

    Args:
        nombre: nombre del archivo; su extensión decide el formato.
        contenido: bytes del archivo tal cual se subió.
        opciones: elección previa si el archivo trae varias tablas
            posibles (``archivo_zip``, ``tabla_sqlite``, ``clave_json``,
            ``separador_csv`` o ``columnas_ancho_fijo``).

    Returns:
        Par (columnas, filas): nombres de columna únicos y filas como
        dicts con todas las columnas y los valores tal cual llegaron.

    Raises:
        ValueError: con texto llano si la extensión no se admite o el
            archivo está corrupto (error de fuente).
        EleccionNecesariaError: si hay que elegir tabla/archivo/columnas.
    """
    columnas, filas, _avisos = leer_archivo_con_avisos(nombre, contenido, opciones)
    return columnas, filas


def _leer_archivo_con_avisos_sin_red(
    nombre: str, contenido: bytes, opciones: dict | None = None
) -> tuple[list[str], list[dict], list[str]]:
    """Como ``leer_archivo`` y además avisos de lo que no se ha cargado.

    Formatos de entrada: CSV, TSV, texto delimitado (.txt; sin separador
    claro pide definir ancho fijo), ancho fijo (.dat), JSON, JSONL/
    NDJSON, XML, Excel (.xlsx/.xlsm/.xls), ODS, YAML, HTML con tablas,
    Avro, BC3, EIAC, SEPA (pain.001/pain.008/camt.053), SQLite, ZIP
    con datos, Parquet/Feather/ORC con el extra «parquet» y texto
    comprimido en .gz. Llegada siempre en bruto.

    Args:
        nombre: nombre del archivo; su extensión decide el formato.
        contenido: bytes del archivo tal cual se subió.
        opciones: dict opcional con la elección ya hecha:
            ``{"archivo_zip": "ruta/dentro.zip"}``,
            ``{"tabla_sqlite": "ventas"}``, ``{"clave_json": "datos"}``,
            ``{"separador_csv": "punto y coma (;)"}`` o
            ``{"columnas_ancho_fijo": [{"nombre", "desde", "hasta"}]}``
            con posiciones desde 1 e inclusivas.

    Returns:
        Tupla (columnas, filas, avisos en lenguaje llano): por ejemplo,
        hojas extra que no se han leído o macros no ejecutadas.

    Raises:
        ValueError: con texto llano si la extensión no se admite o el
            archivo está corrupto (error de fuente).
        EleccionNecesariaError: si hay que elegir tabla/archivo/columnas;
            lleva el contrato ``eleccion`` para la interfaz.
    """
    if opciones is not None and not isinstance(opciones, dict):
        raise _error_lectura(
            nombre,
            "las opciones de lectura no tienen la forma esperada. "
            "Vuelve a intentarlo. No se ha cargado nada.",
        )
    # Todas las elecciones presentes se validan contra el dominio
    # del lector antes de leer, también las que no tocan a este
    # formato: una opción inválida en carga manual es error llano
    # en el acto, y en la pasada una elección guardada que no vale
    # no se descarta en silencio para adivinar otra cosa.
    try:
        opciones = validar_opciones_lectura(opciones) or None
    except EleccionInvalidaError as error:
        raise EleccionInvalidaError(
            f"No se ha podido leer el archivo «{nombre}»: {error} "
            "Elige de nuevo y vuelve a subirlo. No se ha cargado nada."
        ) from None
    extension = Path(nombre).suffix.lower()
    if extension == ".csv":
        columnas, filas, avisos = _leer_delimitado(nombre, contenido, opciones=opciones)
    elif extension == ".tsv":
        columnas, filas, avisos = _leer_delimitado(nombre, contenido, "\t", "TSV")
    elif extension == ".txt":
        if (opciones or {}).get("columnas_ancho_fijo"):
            columnas, filas, avisos = _leer_ancho_fijo(nombre, contenido, opciones)
        else:
            texto, _aviso = _decodificar_texto_heredado(nombre, contenido, "texto")
            if _delimitador_claro(texto) is None and not (opciones or {}).get("separador_csv"):
                raise _eleccion_ancho_fijo(nombre, texto)
            # Sin separador fijo: si dos candidatos empatan se pide
            # elegir, igual que en CSV.
            columnas, filas, avisos = _leer_delimitado(
                nombre, contenido, que="texto", opciones=opciones
            )
    elif extension == ".dat":
        columnas, filas, avisos = _leer_ancho_fijo(nombre, contenido, opciones)
    elif extension == ".json":
        columnas, filas, avisos = _leer_json(nombre, contenido, opciones)
    elif extension in (".jsonl", ".ndjson"):
        columnas, filas, avisos = _leer_jsonl(nombre, contenido)
    elif extension == ".xml":
        columnas, filas, avisos = _leer_xml(nombre, contenido)
    elif extension == ".xlsx":
        columnas, filas, avisos = _leer_xlsx(nombre, contenido, opciones=opciones)
    elif extension == ".xlsm":
        columnas, filas, avisos = _leer_xlsx(nombre, contenido, con_macros=True, opciones=opciones)
    elif extension == ".xls":
        columnas, filas, avisos = _leer_xls(nombre, contenido, opciones)
    elif extension == ".ods":
        columnas, filas, avisos = _leer_ods(nombre, contenido, opciones)
    elif extension in (".yaml", ".yml"):
        columnas, filas, avisos = _leer_yaml(nombre, contenido, opciones)
    elif extension in (".html", ".htm"):
        columnas, filas, avisos = _leer_html(nombre, contenido)
    elif extension == ".gz":
        columnas, filas, avisos = _leer_gz(nombre, contenido, opciones)
    elif extension == ".zip":
        columnas, filas, avisos = _leer_zip(nombre, contenido, opciones)
    elif extension in (".sqlite", ".db", ".sqlite3"):
        columnas, filas, avisos = _leer_sqlite(nombre, contenido, opciones)
    elif extension == ".avro":
        columnas, filas, avisos = _leer_avro(nombre, contenido)
    elif extension == ".bc3":
        columnas, filas, avisos = _leer_bc3(nombre, contenido)
    elif extension == ".eiac":
        columnas, filas, avisos = _leer_eiac(nombre, contenido)
    elif extension == ".sepa":
        columnas, filas, avisos = _leer_sepa(nombre, contenido)
    elif extension == ".parquet":
        columnas, filas, avisos = _leer_pyarrow(nombre, contenido, "parquet")
    elif extension in (".feather", ".arrow"):
        columnas, filas, avisos = _leer_pyarrow(nombre, contenido, "feather")
    elif extension == ".orc":
        columnas, filas, avisos = _leer_pyarrow(nombre, contenido, "orc")
    else:
        raise _error_lectura(
            nombre,
            f"solo se admiten archivos {_FORMATOS_ADMITIDOS}. "
            "Sube uno de esos formatos. No se ha cargado nada.",
        )
    if not columnas:
        raise _error_lectura(nombre, "no trae ninguna columna que cargar. No se ha cargado nada.")
    _comprobar_topes(nombre, columnas, filas)
    return columnas, filas, avisos


def leer_archivo_con_avisos(
    nombre: str, contenido: bytes, opciones: dict | None = None
) -> tuple[list[str], list[dict], list[str]]:
    """Lee un archivo con red ante entradas hostiles que agotan la pila.

    Un JSON/XML/YAML anidado miles de niveles (o una expansión que
    agota la memoria) debe salir como error llano, nunca como 500.
    """
    try:
        return _leer_archivo_con_avisos_sin_red(nombre, contenido, opciones)
    except RecursionError:
        raise _error_lectura(
            nombre,
            "trae datos anidados demasiados niveles y no se puede leer "
            "con seguridad. Aplánalo o divídelo y vuelve a subirlo. "
            "No se ha cargado nada.",
        ) from None
    except MemoryError:
        raise _error_lectura(
            nombre,
            "es demasiado grande al desplegarlo y no cabe en memoria. "
            "Divídelo en partes y vuelve a subirlo. No se ha cargado nada.",
        ) from None


def _nombres_tabla(tabla: "Tabla") -> list[str]:
    """Devuelve los nombres de columna de una tabla del dominio.

    Args:
        tabla: tabla a exportar.

    Returns:
        Nombres de columna en orden.
    """
    nombres = getattr(tabla, "nombres", None)
    if callable(nombres):
        return list(nombres())
    return [columna.nombre for columna in tabla.columnas]


def _numero_limpio(valor: int | float) -> int | float:
    """Quita el ruido binario de un float al presentarlo (0.9.9).

    Sumar importes en binario deja colas como 89719.660000000000406 en
    la descarga. La presentación redondea a 10 decimales —la misma
    regla que informes y estadística—, conservando el tipo float
    (20.0 sigue saliendo 20.0). El valor guardado no se toca; una
    precisión legítima de más de 10 decimales se presenta redondeada
    a 10.
    """
    if isinstance(valor, float) and math.isfinite(valor):
        redondeado = round(valor, 10)
        # Un valor diminuto legítimo no se convierte en cero ni pierde
        # sus cifras significativas por la presentación.
        if redondeado == 0 or abs(redondeado - valor) > abs(valor) * 1e-12:
            return valor
        return redondeado
    return valor


def _valor_texto(valor: Valor) -> str:
    """Convierte un valor de celda a texto para CSV, TSV y XML.

    Args:
        valor: valor de la celda.

    Returns:
        Texto tal cual; None como vacío y booleanos como «sí»/«no».
    """
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, float):
        return str(_numero_limpio(valor))
    return str(valor)


def _es_control_no_guardable(caracter: str, modo: str) -> bool:
    """True si ``caracter`` no cabe tal cual en el formato de salida.

    ``xml``: lo que XML 1.0 no admite (controles salvo tabulador y
    saltos, surrogados sueltos, U+FFFE y U+FFFF). ``html``: eso más
    DEL y los controles C1, que el navegador descarta o cambia.
    ``surrogado``: solo surrogados sueltos, que ningún archivo de
    texto UTF-8 puede guardar. ``pdf``: controles salvo saltos.
    ``delimitado`` (CSV/TSV): controles salvo tabulador y saltos,
    que al releer se rechazan o rompen el campo.
    """
    codigo = ord(caracter)
    if modo == "surrogado":
        return 0xD800 <= codigo <= 0xDFFF
    if modo == "delimitado":
        return caracter not in "\t\n\r" and (
            codigo < 0x20 or codigo == 0x7F or 0xD800 <= codigo <= 0xDFFF
        )
    if caracter in "\t\n\r":
        return False
    if modo == "pdf":
        return codigo < 0x20 or 0x7F <= codigo <= 0x9F or 0xD800 <= codigo <= 0xDFFF
    if codigo < 0x20 or 0xD800 <= codigo <= 0xDFFF or codigo in (0xFFFE, 0xFFFF):
        return True
    return modo == "html" and 0x7F <= codigo <= 0x9F


def _exigir_sin_controles(
    tabla: "Tabla", formato: str, modo: str, textos_extra: tuple[str, ...] = ()
) -> None:
    """Rechaza en llano una salida con controles que el formato no guarda.

    Antes se sustituían por «�» en XML/ODS/XLSX (pérdida silenciosa),
    el navegador los cambiaba en HTML, SQLite/Avro reventaban con un
    error técnico ante un surrogado y el PDF los pintaba «?». Ahora
    no se descarga nada a medias y se dice dónde sí llega entero.
    """
    columnas = _nombres_tabla(tabla)
    candidatos: list[tuple[str, str]] = [(columna, columna) for columna in columnas]
    candidatos.extend(("el título o el origen", texto) for texto in textos_extra)
    for fila in tabla.filas:
        for columna in columnas:
            valor = fila.get(columna)
            if isinstance(valor, str):
                candidatos.append((columna, valor))
    for columna, texto in candidatos:
        for caracter in texto:
            if _es_control_no_guardable(caracter, modo):
                if modo == "surrogado" or 0xD800 <= ord(caracter) <= 0xDFFF:
                    consejo = (
                        "Corrige ese valor en el lienzo: ningún archivo "
                        "de texto puede guardarlo tal cual."
                    )
                elif formato in ("CSV", "TSV", "JSON", "JSONL", "YAML"):
                    consejo = "Corrige ese valor en el lienzo."
                else:
                    consejo = (
                        "Descarga la salida en JSON, donde llega escapado "
                        "y entero, o corrige ese valor en el lienzo."
                    )
                raise ValueError(
                    f"La columna «{columna}» trae un carácter de control "
                    f"(U+{ord(caracter):04X}) que {formato} no puede guardar "
                    f"tal cual: descargarlo lo cambiaría o lo perdería. "
                    f"{consejo} No se ha descargado nada a medias."
                )


def _texto_xml_valido(texto: str) -> str:
    """Texto tal cual si XML 1.0 lo admite; si no, error en llano.

    Red de seguridad de los escritores XML/ODS/XLSX, que ya revisan
    la tabla entera con ``_exigir_sin_controles`` para decir la
    columna: aquí nunca se sustituye por «�» en silencio.
    """
    for caracter in texto:
        if _es_control_no_guardable(caracter, "xml"):
            raise ValueError(
                f"Hay un carácter de control (U+{ord(caracter):04X}) que "
                "este formato no puede guardar tal cual: descargarlo lo "
                "cambiaría o lo perdería. Descarga la salida en JSON, "
                "donde llega escapado y entero, o corrige ese valor en "
                "el lienzo. No se ha descargado nada a medias."
            )
    return texto


def _escape_texto_xml(texto: str) -> str:
    """Escapa texto para XML conservando el retorno de carro.

    Un ``\\r`` literal (solo o en ``\\r\\n``) lo normaliza cualquier
    lector XML a ``\\n``: el dato volvía cambiado. Como referencia
    ``&#xD;`` sí se conserva tal cual al releer.
    """
    return (
        texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\r", "&#xD;")
    )


_DESPOJO_TEXTO_SEGURO = (
    " \t\r\n\v\f\u00a0\ufeff"
    + "".join(chr(c) for c in range(0x20))
    + "".join(chr(c) for c in range(0x7F, 0xA0))
    + "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
)
_INICIOS_FORMULA_O_DESPOJO = frozenset(
    _DESPOJO_TEXTO_SEGURO + "=+-@|%")


def _texto_seguro_hoja(texto: str) -> str:
    """Neutraliza un texto que Excel/LibreOffice ejecutarían como fórmula.

    Una celda de texto que empieza por =, +, - o @ (o por tabulador o
    retorno) se ejecuta al abrir el CSV/TSV en una hoja de cálculo; con
    HYPERLINK o comandos externos es la inyección clásica al compartir el
    archivo. Se antepone un apóstrofo, que la hoja muestra como texto.

    Args:
        texto: valor de celda ya convertido a texto.

    Returns:
        El texto tal cual, o con apóstrofo inicial si parecía fórmula.
    """
    # Corrección 2 F8 G1: la cadena de despojo es constante (no
    # se reconstruye por celda) y un texto cuyo primer carácter
    # no es de fórmula ni despojable sale tal cual sin regex:
    # el despojado empezaría por ese mismo carácter.
    if texto and texto[0] not in _INICIOS_FORMULA_O_DESPOJO:
        return texto
    despojado = texto.lstrip(_DESPOJO_TEXTO_SEGURO)
    # Un número negativo legítimo («-123,45») no es una fórmula: sale
    # sin apóstrofo, que era el artefacto visto en los entornos. El
    # texto que sí puede ejecutarse («-2+3», «=HYPERLINK…») se sigue
    # neutralizando igual.
    if re.fullmatch(r"-?\d+([.,]\d+)?(\s*%)?", despojado):
        return texto
    # Una duración negativa («-1h 30min», «-1:30») tampoco es una
    # fórmula: con apóstrofo dejaba de encajar como duración al releer.
    if re.fullmatch(r"-\d+h \d+min( \d+s)?|-\d+:\d{2}(:\d{2})?", despojado):
        return texto
    if despojado[:1] in ("=", "+", "-", "@", "|", "%"):
        return "'" + texto
    return texto


def _valor_visible_tipo(valor: Valor, tipo: str = "") -> str:
    """Texto visible según el tipo: porcentaje lleva su signo.

    Una columna porcentaje guarda puntos porcentuales (28,5) y en
    pantalla, CSV, HTML, XML y PDF se lee «28,5 %», con coma decimal
    y el valor exacto guardado. El resto sale fiel como siempre.
    """
    if tipo == "porcentaje" and isinstance(valor, int | float) and not isinstance(valor, bool):
        if isinstance(valor, float) and not math.isfinite(valor):
            return _valor_texto(valor)
        return repr(_numero_limpio(valor)).replace(".", ",") + " %"
    if tipo == "duracion" and isinstance(valor, int | float) and not isinstance(valor, bool):
        if isinstance(valor, float) and not math.isfinite(valor):
            return _valor_texto(valor)
        # «7h 30min», no «7:30»: en CSV/TSV/XML/HTML no hay tipo de
        # celda y «7:30» se redetectaba como hora del día al volver a
        # subir el archivo (igual que pasaba en XLSX/ODS en 0.11.18).
        return _texto_duracion(valor)
    return _valor_texto(valor)


def _valor_csv_espanol(valor: Valor, tipo: str = "") -> str:
    """Valor de celda para el CSV español: decimal con coma.

    Los números salen con coma decimal (140.75 → «140,75»), también
    cuando el resultado los guarda como texto «100.25» en una columna
    de tipo número o entero: con separador punto y coma, Excel en
    español los lee como números. Un texto en columna de texto sale
    tal cual, porque no se limpia nada al escribir.

    Args:
        valor: valor de la celda.
        tipo: tipo de la columna en el esquema guardado.

    Returns:
        Texto listo para el CSV con separador punto y coma.
    """
    if tipo in ("porcentaje", "duracion"):
        return _valor_visible_tipo(valor, tipo)
    if isinstance(valor, float) and math.isfinite(valor):
        return repr(_numero_limpio(valor)).replace(".", ",")
    if (
        isinstance(valor, str)
        and tipo in ("entero", "numero")
        and re.fullmatch(r"-?\d+\.\d+", valor.strip())
    ):
        # También si el artefacto quedó guardado como texto en una
        # columna número: se presenta sin la cola binaria. Con 10
        # decimales o menos se conserva tal cual («20.00» → «20,00»).
        texto = valor.strip()
        if len(texto.split(".")[1]) > 10:
            return repr(_numero_limpio(float(texto))).replace(".", ",")
        return texto.replace(".", ",")
    return _valor_texto(valor)


def _escritor_delimitado(salida: io.StringIO, delimitador: str):
    """Escritor CSV/TSV que entrecomilla campos con espacio inicial.

    Al leer, un espacio tras el separador se toma como formato y se
    quita; si el dato empieza de verdad por espacio y sale sin
    comillas, al volver a subir el archivo se pierde ese espacio.
    Entrecomillar solo las filas afectadas conserva el dato y deja
    el resto del archivo como siempre.

    La cabecera, si la línea entera es «sep=;» (o «sep=,», «sep=|»,
    «sep=<tabulador>»), también va entrecomillada: sin comillas, al
    releerla se tomaría por la directiva de Excel que fija el
    separador y la columna desaparecería. Con más columnas la línea
    ya no es la directiva y no se entrecomilla de más.
    """
    normal = csv.writer(salida, delimiter=delimitador, lineterminator="\r\n")
    todo = csv.writer(salida, delimiter=delimitador, lineterminator="\r\n", quoting=csv.QUOTE_ALL)
    primera = True

    def escribir_fila(campos: list[str]) -> None:
        nonlocal primera
        es_cabecera_sep = primera and bool(
            re.fullmatch(r"sep=[,;|\t]", delimitador.join(campos), re.IGNORECASE)
        )
        primera = False
        if es_cabecera_sep or any(campo.startswith(" ") for campo in campos[1:]):
            todo.writerow(campos)
        else:
            normal.writerow(campos)

    return escribir_fila


def escribir_csv(tabla: "Tabla") -> bytes:
    """Escribe una tabla como CSV español UTF-8 con BOM, listo para Excel.

    Separador punto y coma y coma decimal, como guarda Excel en
    español: así el archivo se abre en columnas sin asistente y los
    importes se leen como números. La lectura de ETLMaster detecta el
    separador, así que el archivo se puede volver a subir tal cual.

    Args:
        tabla: tabla a exportar.

    Returns:
        Bytes del CSV con cabecera y una fila por registro.
    """
    _exigir_sin_controles(tabla, "CSV", "delimitado")
    columnas = _nombres_tabla(tabla)
    tipos = {columna.nombre: columna.tipo for columna in tabla.columnas}
    salida = io.StringIO(newline="")
    escribir_fila = _escritor_delimitado(salida, ";")
    escribir_fila([_texto_seguro_hoja(columna) for columna in columnas])
    for fila in tabla.filas:
        escribir_fila(
            [
                _texto_seguro_hoja(_valor_csv_espanol(fila.get(columna), tipos.get(columna, "")))
                for columna in columnas
            ]
        )
    return salida.getvalue().encode("utf-8-sig")


def _exigir_filas_para_descargar(tabla: "Tabla", formato: str) -> None:
    """Rechaza descargar sin filas en formatos que perderían columnas.

    JSON/JSONL/YAML/XML sin filas salen ``[]``/vacíos: las columnas se
    pierden y al releer el archivo se rechaza por no traer filas. Mejor
    decirlo en llano al descargar y ofrecer formatos que sí conservan
    la cabecera (CSV, HTML, Excel).
    """
    if not tabla.filas:
        raise ValueError(
            f"La tabla está sin filas y en {formato} se perderían las "
            "columnas: el archivo saldría vacío y no se podría volver "
            "a cargar. Descárgala en CSV, HTML o Excel, que conservan "
            "la cabecera aunque no haya filas."
        )


def escribir_json(tabla: "Tabla") -> bytes:
    """Escribe una tabla como JSON: lista de objetos, valores tal cual.

    Un importe guardado como texto «20.00» sale como texto «20.00»; si el
    valor ya es un número (20.0), sale como número JSON (20.0) y los ceros
    finales no existen que conservar: no se convierte texto a número ni al
    revés.

    Args:
        tabla: tabla a exportar.

    Returns:
        Bytes del JSON en UTF-8, con sangría de 2 espacios.
    """
    _exigir_filas_para_descargar(tabla, "JSON")
    _exigir_sin_controles(tabla, "JSON", "surrogado")
    columnas = _nombres_tabla(tabla)

    def _valor_json_salida(valor: Valor) -> Valor:
        if isinstance(valor, float) and not math.isfinite(valor):
            return str(valor)
        if isinstance(valor, float):
            return _numero_limpio(valor)
        return valor

    datos = [
        {columna: _valor_json_salida(fila.get(columna)) for columna in columnas}
        for fila in tabla.filas
    ]
    return json.dumps(datos, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")


def _numero_tipado(valor: Valor, tipo: str) -> int | float | None:
    """Número de un valor según el tipo declarado, o None si no encaja.

    En una columna tipada «1.234,56», «28,5 %» o «7:30» (duración)
    son el valor, no texto: al salir a XLSX/ODS van como celda
    operable. En columna texto no se toca nada (fiel tal cual).
    """
    if tipo not in ("entero", "numero", "porcentaje", "duracion"):
        return None
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, int | float):
        # Un entero enorme es finito tal cual: math.isfinite lo pasaba
        # por float y desbordaba con un error técnico en inglés.
        return valor if isinstance(valor, int) or math.isfinite(valor) else None
    if isinstance(valor, str):
        # Solo el texto con marca española («1.234,56», «28,5 %»,
        # «7:30») se vuelve celda operable: un «20.00» guardado como
        # texto se conserva tal cual, con sus ceros, como siempre.
        texto = valor.strip()
        if tipo == "duracion":
            marcado = ":" in texto
        elif tipo == "porcentaje":
            marcado = "," in texto or "%" in texto
        elif tipo == "entero":
            marcado = texto.lstrip("+-").isdigit() and not (
                len(texto.lstrip("+-")) > 1 and texto.lstrip("+-").startswith("0")
            )
        else:  # numero
            marcado = "," in texto or texto.count(".") > 1
        if not marcado:
            return None
    from .tipos import convertir

    try:
        convertido = convertir(valor, tipo)
    except ValueError:
        return None
    return convertido if isinstance(convertido, int | float) else None


def _exigir_entero_cabe_en_doble(tabla: "Tabla", formato: str) -> None:
    """Rechaza un entero >2^53 en numero/porcentaje/duracion.

    Esas columnas salen como número de doble precisión (double en
    Avro, celda numérica en ODS): 9007199254740993 se guardaría
    cambiado en la última cifra (…992) sin decir nada. En columna
    entero sí cabe exacto (long en Avro, entero escrito en ODS).
    """
    for columna in tabla.columnas:
        if columna.tipo not in ("numero", "porcentaje", "duracion"):
            continue
        for fila in tabla.filas:
            valor = fila.get(columna.nombre)
            numero = _numero_tipado(valor, columna.tipo)
            if isinstance(numero, int) and abs(numero) > 2**53:
                raise ValueError(
                    f"La columna «{columna.nombre}» trae un número entero "
                    f"demasiado grande para {formato} (más de 15 dígitos): "
                    "en una columna de número, porcentaje o duración se "
                    "guardaría cambiado en la última cifra sin avisar. "
                    "Descarga la salida en CSV o JSON, donde sale entero, "
                    "o pasa la columna a entero si es un conteo o un "
                    "código; no se ha descargado nada a medias."
                )


def _fecha_excel(valor: Valor, tipo: str) -> tuple[Any, str] | None:
    """Valor fecha/hora real para Excel/Calc según tipo, o None si no encaja."""
    if isinstance(valor, str) and tipo in ("fecha", "fecha_hora", "hora"):
        # «05/02/2026» o «7:30» en columna tipada son la fecha/hora,
        # no texto: se interpretan como en el resto de la app.
        from .tipos import convertir

        try:
            valor = convertir(valor, tipo)  # type: ignore[assignment]
        except ValueError:
            return None
    try:
        if tipo == "fecha":
            fecha = (
                valor
                if isinstance(valor, date) and not isinstance(valor, datetime)
                else date.fromisoformat(str(valor))
            )
            return fecha, "yyyy-mm-dd"
        if tipo == "fecha_hora":
            momento = (
                valor
                if isinstance(valor, datetime)
                else datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
            )
            if momento.tzinfo is not None:
                # Excel/Calc no guardan zona en la celda: quitarla
                # cambiaba el instante en silencio. Sale como texto
                # ISO entero, con su zona, y al releerlo se reconoce.
                return None
            return momento, "yyyy-mm-dd hh:mm:ss"
        if tipo == "hora":
            hora = valor if isinstance(valor, time) else time.fromisoformat(str(valor))
            if hora.tzinfo is not None:
                return None
            return hora, "hh:mm:ss"
    except (ValueError, TypeError):
        return None
    return None


def _xlsx_con_cr_preservado(datos: bytes) -> bytes:
    """Reescribe el XLSX escapando ``\\r`` como ``&#xD;`` en su XML.

    openpyxl deja el retorno de carro literal en el texto de la
    celda y cualquier lector XML lo normaliza a ``\\n``: el dato
    volvía cambiado. Como referencia de carácter se conserva.
    Sin ningún ``\\r`` en el XML, el libro sale tal cual lo generó
    openpyxl, sin reempaquetar.
    """
    with zipfile.ZipFile(io.BytesIO(datos)) as libro:
        entradas = [(info, libro.read(info.filename)) for info in libro.infolist()]
    if not any(
        info.filename.endswith((".xml", ".rels")) and b"\r" in contenido
        for info, contenido in entradas
    ):
        return datos
    destino = io.BytesIO()
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as libro:
        for info, contenido in entradas:
            if info.filename.endswith((".xml", ".rels")):
                contenido = contenido.replace(b"\r", b"&#xD;")
            nueva = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            nueva.compress_type = info.compress_type
            nueva.external_attr = info.external_attr
            nueva.internal_attr = info.internal_attr
            nueva.create_system = info.create_system
            libro.writestr(nueva, contenido)
    return destino.getvalue()


def escribir_xlsx(
    tabla: "Tabla", lineas_procedencia: list[str] | None = None
) -> bytes:
    """Escribe una tabla como XLSX con la cabecera en negrita.

    Args:
        tabla: tabla a exportar.
        lineas_procedencia: declaración opcional (F5 G5) que va en
            una segunda hoja «Procedencia», una línea por fila;
            sin ella el libro sale como siempre, solo «Datos».

    Returns:
        Bytes del libro XLSX con una hoja «Datos».

    Raises:
        ValueError: en llano si la tabla pasa un límite de Excel
            (1.048.576 filas con la cabecera, 16.384 columnas o
            32.767 caracteres por celda): openpyxl recortaba la celda
            larga a 32.767 sin decir nada y el resto producía un
            libro que Excel no abre entero. No se descarga nada a
            medias; el mensaje ofrece CSV, que no tiene ese límite.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    _exigir_sin_controles(tabla, "XLSX", "xml")

    columnas = _nombres_tabla(tabla)
    # Miles con punto, como se leen en español («1.048.576»).
    filas_texto = f"{len(tabla.filas):,}".replace(",", ".")
    columnas_texto = f"{len(columnas):,}".replace(",", ".")
    if len(tabla.filas) + 1 > 1_048_576:
        raise ValueError(
            f"Esta salida tiene {filas_texto} filas y Excel admite "
            "como máximo 1.048.576 filas en una hoja, cabecera incluida. "
            "Descárgala en CSV, que no tiene ese límite; no se ha "
            "descargado nada a medias."
        )
    if len(columnas) > 16_384:
        raise ValueError(
            f"Esta salida tiene {columnas_texto} columnas y Excel admite "
            "como máximo 16.384 columnas en una hoja. Descárgala en CSV, "
            "que no tiene ese límite; no se ha descargado nada a medias."
        )
    largas = [
        columna
        for columna in columnas
        if len(columna) > 32_767
        or any(
            isinstance(fila.get(columna), str) and len(fila.get(columna)) > 32_767  # type: ignore[arg-type]
            for fila in tabla.filas
        )
    ]
    if largas:
        raise ValueError(
            f"La columna «{largas[0]}» trae un texto de más de 32.767 "
            "caracteres y una celda de Excel no admite más: al "
            "descargarlo en XLSX se recortaría y se perdería el resto. "
            "Descarga la salida en CSV, donde el texto sale entero; no "
            "se ha descargado nada a medias."
        )
    tipos = {columna.nombre: columna.tipo for columna in tabla.columnas}
    grandes = [
        columna
        for columna in columnas
        if any(
            (
                isinstance(fila.get(columna), int)
                and not isinstance(fila.get(columna), bool)
                and abs(fila.get(columna)) > 2**53 - 1  # type: ignore[arg-type]
            )
            or (
                isinstance(fila.get(columna), str)
                and isinstance(
                    numero := _numero_tipado(fila.get(columna), tipos.get(columna, "")), int
                )
                and abs(numero) > 2**53 - 1
            )
            for fila in tabla.filas
        )
    ]
    if grandes:
        # Excel guarda los números en doble precisión: un entero de
        # más de 15-16 dígitos (9007199254740993) se abre cambiado
        # (…992) sin decir nada. Mejor decirlo y ofrecer CSV/ODS,
        # donde sale entero, que descargar una cifra distinta.
        raise ValueError(
            f"La columna «{grandes[0]}» trae un número entero de más de "
            "15 dígitos y Excel lo guardaría cambiado en la última cifra "
            "sin avisar. Descarga la salida en CSV u ODS, donde sale "
            "entero; no se ha descargado nada a medias."
        )
    for columna in columnas:
        if tipos.get(columna) in ("fecha", "fecha_hora"):
            for fila in tabla.filas:
                fecha_excel = _fecha_excel(fila.get(columna), tipos[columna])
                if fecha_excel is not None and fecha_excel[0].year < 1900:
                    raise ValueError(
                        f"La columna «{columna}» trae una fecha anterior a "
                        "1900 y Excel no puede guardarla como fecha (su "
                        "calendario empieza en 1900): saldría cambiada o "
                        "el libro no abriría. Descarga la salida en CSV "
                        "u ODS, donde la fecha sale entera; no se ha "
                        "descargado nada a medias."
                    )
    # Duración fuera del calendario de Excel: el serial de una
    # duración es minutos/1440 y el último día que Excel guarda es
    # el 31/12/9999 (serial 2958465). Más allá (o el simétrico en
    # negativo) la celda salía con una cifra que Excel no enseña
    # como esa duración, o desbordaba al convertirla.
    # Solo si algún texto trae \r hace falta reempaquetar el libro
    # escapándolo (ver ``_xlsx_con_cr_preservado``); si no, el XLSX
    # de openpyxl sale tal cual, sin escanearlo entero.
    hay_cr = any("\r" in columna for columna in columnas) or any(
        isinstance(valor, str) and "\r" in valor for fila in tabla.filas for valor in fila.values()
    )
    limite_minutos_excel = 2958466 * 1440
    for columna in columnas:
        if tipos.get(columna) != "duracion":
            continue
        for fila in tabla.filas:
            valor = fila.get(columna)
            numero = (
                valor
                if isinstance(valor, int | float) and not isinstance(valor, bool)
                else _numero_tipado(valor, "duracion")
            )
            if (
                numero is not None
                and (isinstance(numero, int) or math.isfinite(numero))
                and abs(numero) >= limite_minutos_excel
            ):
                raise ValueError(
                    f"La columna «{columna}» trae una duración fuera "
                    "del rango de Excel (pasa del 31 de diciembre de "
                    "9999, el último día de su calendario): en XLSX "
                    "saldría cambiada o no se vería. Descarga la "
                    "salida en CSV u ODS, donde la duración sale "
                    "entera; no se ha descargado nada a medias."
                )
    if len(tabla.filas) > 5000:
        # Modo solo-escritura: la mitad de tiempo y memoria con tablas
        # grandes, a cambio de perder negrita y anchos de columna.
        from openpyxl.cell import WriteOnlyCell

        libro_grande = Workbook(write_only=True)
        hoja_grande = libro_grande.create_sheet("Datos")
        cabecera: list[Any] = []
        for columna in columnas:
            nombre_columna = _texto_xml_valido(columna)
            if nombre_columna.startswith("="):
                # Igual que en el camino pequeño: una cabecera que
                # empieza por «=» es texto, no fórmula ejecutable.
                celda_cabecera = WriteOnlyCell(hoja_grande, value=nombre_columna)
                celda_cabecera.data_type = "s"
                cabecera.append(celda_cabecera)
            else:
                cabecera.append(nombre_columna)
        hoja_grande.append(cabecera)
        for fila in tabla.filas:
            celdas = []
            for columna in columnas:
                valor = fila.get(columna)
                if isinstance(valor, float) and not math.isfinite(valor):
                    valor = str(valor)  # inf/nan: texto fiel, no celda vacía
                elif isinstance(valor, float):
                    valor = _numero_limpio(valor)
                if isinstance(valor, str):
                    valor = _texto_xml_valido(valor)
                if isinstance(valor, bool):
                    valor = "sí" if valor else "no"
                numero_tipado = _numero_tipado(valor, tipos.get(columna, ""))
                if numero_tipado is not None:
                    valor = numero_tipado
                # Corrección 2 F8 G1: _fecha_excel solo puede
                # dar fecha en columnas fecha/hora; en el resto
                # devolvía None tras intentarlo por celda.
                fecha_excel = (
                    _fecha_excel(valor, tipos.get(columna, ""))
                    if tipos.get(columna)
                    in ("fecha", "fecha_hora", "hora") else None)
                if fecha_excel is not None:
                    celda = WriteOnlyCell(hoja_grande, value=fecha_excel[0])
                    celda.number_format = fecha_excel[1]
                    celdas.append(celda)
                elif (
                    tipos.get(columna) == "duracion"
                    and isinstance(valor, int | float)
                    and not isinstance(valor, bool)
                ):
                    celda = WriteOnlyCell(hoja_grande, value=float(valor) / 1440)
                    celda.number_format = "[h]:mm"
                    celdas.append(celda)
                elif (
                    tipos.get(columna) == "porcentaje"
                    and isinstance(valor, int | float)
                    and not isinstance(valor, bool)
                ):
                    # Porcentaje de verdad en Excel: fracción guardada
                    # (0,285) con formato %, se lee 28,50 %.
                    celda = WriteOnlyCell(hoja_grande, value=float(valor) / 100)
                    celda.number_format = "0.00%"
                    celdas.append(celda)
                elif isinstance(valor, str) and valor.startswith("="):
                    celda = WriteOnlyCell(hoja_grande, value=valor)
                    celda.data_type = "s"  # texto, no fórmula ejecutable
                    celdas.append(celda)
                else:
                    celdas.append(valor)
            hoja_grande.append(celdas)
        if lineas_procedencia:
            hoja_proc = libro_grande.create_sheet("Procedencia")
            for linea in lineas_procedencia:
                texto = _texto_xml_valido(str(linea))
                if texto.startswith("="):
                    celda_proc = WriteOnlyCell(
                        hoja_proc, value=texto)
                    celda_proc.data_type = "s"
                    hoja_proc.append([celda_proc])
                else:
                    hoja_proc.append([texto])
        destino_grande = io.BytesIO()
        libro_grande.save(destino_grande)
        datos_grande = destino_grande.getvalue()
        return _xlsx_con_cr_preservado(datos_grande) if hay_cr else datos_grande
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Datos"
    hoja.append([_texto_xml_valido(columna) for columna in columnas])
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    hoja.freeze_panes = "A2"
    for fila in tabla.filas:
        hoja.append(
            [
                ("sí" if valor else "no")
                if isinstance(valor, bool)
                else str(valor)
                if isinstance(valor, float) and not math.isfinite(valor)
                else _texto_xml_valido(valor)
                if isinstance(valor, str)
                else float(valor) / 1440
                if tipos.get(columna) == "duracion" and isinstance(valor, int | float)
                else float(valor) / 100
                if tipos.get(columna) == "porcentaje" and isinstance(valor, int | float)
                else _numero_limpio(valor)
                if isinstance(valor, float)
                else valor
                for columna, valor in ((c, fila.get(c)) for c in columnas)
            ]
        )
    # Fecha/fecha-hora/hora como celda real, no texto: en Excel se
    # puede filtrar y operar con ellas; el texto ISO no lo permite.
    for indice, columna in enumerate(columnas, start=1):
        if tipos.get(columna) in ("fecha", "fecha_hora", "hora"):
            for fila_hoja in hoja.iter_rows(min_row=2, min_col=indice, max_col=indice):
                for celda in fila_hoja:
                    fecha_excel = _fecha_excel(celda.value, tipos[columna])
                    if fecha_excel is not None:
                        celda.value, celda.number_format = fecha_excel
    # Número/porcentaje/duración escritos en español en columna
    # tipada: celda numérica operable, no texto.
    for indice, columna in enumerate(columnas, start=1):
        if tipos.get(columna) in ("entero", "numero", "porcentaje", "duracion"):
            for fila_hoja in hoja.iter_rows(min_row=2, min_col=indice, max_col=indice):
                for celda in fila_hoja:
                    numero_tipado = _numero_tipado(celda.value, tipos[columna])
                    if numero_tipado is not None and isinstance(celda.value, str):
                        celda.value = (
                            float(numero_tipado) / 1440
                            if tipos[columna] == "duracion"
                            else float(numero_tipado) / 100
                            if tipos[columna] == "porcentaje"
                            else _numero_limpio(numero_tipado)
                            if isinstance(numero_tipado, float)
                            else numero_tipado
                        )
    # Formato porcentaje en las celdas de columnas porcentaje.
    for indice, columna in enumerate(columnas, start=1):
        if tipos.get(columna) in ("porcentaje", "duracion"):
            for fila_hoja in hoja.iter_rows(min_row=2, min_col=indice, max_col=indice):
                for celda in fila_hoja:
                    if isinstance(celda.value, int | float):
                        celda.number_format = (
                            "[h]:mm" if tipos.get(columna) == "duracion" else "0.00%"
                        )
    # Un texto que empieza por «=» es dato, no fórmula: openpyxl lo marcaría
    # como fórmula ejecutable al abrirlo en Excel.
    for fila_hoja in hoja.iter_rows(min_row=1):
        for celda in fila_hoja:
            if isinstance(celda.value, str) and celda.value.startswith("="):
                celda.data_type = "s"
    for indice, columna in enumerate(columnas, start=1):
        hoja.column_dimensions[hoja.cell(row=1, column=indice).column_letter].width = min(
            max(len(columna) + 2, 12), 40
        )
    if lineas_procedencia:
        hoja_proc = libro.create_sheet("Procedencia")
        for linea in lineas_procedencia:
            hoja_proc.append([_texto_xml_valido(str(linea))])
        for fila_proc in hoja_proc.iter_rows(min_row=1):
            for celda_proc in fila_proc:
                if isinstance(celda_proc.value, str) \
                        and celda_proc.value.startswith("="):
                    celda_proc.data_type = "s"
        hoja_proc.column_dimensions["A"].width = 92
        for fila_proc in hoja_proc.iter_rows(min_row=1):
            for celda_proc in fila_proc:
                celda_proc.alignment = Alignment(
                    wrap_text=True, vertical="top")
    destino = io.BytesIO()
    libro.save(destino)
    datos = destino.getvalue()
    return _xlsx_con_cr_preservado(datos) if hay_cr else datos


def escribir_ods(tabla: "Tabla") -> bytes:
    """Escribe una tabla como ODS (OpenDocument, para LibreOffice Calc).

    Los valores salen fieles: el texto tal cual (un importe guardado como
    texto «20.00» sale como texto «20.00», sin convertirlo a número), los
    números como número, los booleanos como «sí»/«no» y None como celda
    vacía. El XML se genera directamente y se comprime con zipfile:
    construir el documento con odfpy tardaba ~33 s con 100.000 filas.

    Args:
        tabla: tabla a exportar.

    Returns:
        Bytes del libro ODS con una hoja «Datos» y la cabecera en la
        primera fila.
    """
    _exigir_sin_controles(tabla, "ODS", "xml")
    _exigir_entero_cabe_en_doble(tabla, "ODS")

    columnas = _nombres_tabla(tabla)
    tipos = {columna.nombre: columna.tipo for columna in tabla.columnas}
    partes = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<office:document-content"
        ' xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"'
        ' xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
        ' xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"'
        ' xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"'
        ' xmlns:number="urn:oasis:names:tc:opendocument:xmlns:datastyle:1.0"'
        ' office:version="1.2">'
        # Estilo de duración: sin recortar a 24 h, para que Calc la
        # sume como tiempo y al releerla siga siendo duración y no
        # hora del día ni texto.
        "<office:automatic-styles>"
        '<number:time-style style:name="duracion-etlmaster"'
        ' number:truncate-on-overflow="false">'
        '<number:hours number:style="long"/><number:text>:</number:text>'
        '<number:minutes number:style="long"/></number:time-style>'
        '<style:style style:name="celda-duracion-etlmaster"'
        ' style:family="table-cell" style:data-style-name="duracion-etlmaster"/>'
        '<number:date-style style:name="fecha-etlmaster">'
        '<number:year number:style="long"/><number:text>-</number:text>'
        '<number:month number:style="long"/><number:text>-</number:text>'
        '<number:day number:style="long"/></number:date-style>'
        '<style:style style:name="celda-fecha-etlmaster"'
        ' style:family="table-cell" style:data-style-name="fecha-etlmaster"/>'
        '<number:date-style style:name="fecha-hora-etlmaster">'
        '<number:year number:style="long"/><number:text>-</number:text>'
        '<number:month number:style="long"/><number:text>-</number:text>'
        '<number:day number:style="long"/><number:text> </number:text>'
        '<number:hours number:style="long"/><number:text>:</number:text>'
        '<number:minutes number:style="long"/><number:text>:</number:text>'
        '<number:seconds number:style="long"/></number:date-style>'
        '<style:style style:name="celda-fecha-hora-etlmaster"'
        ' style:family="table-cell" style:data-style-name="fecha-hora-etlmaster"/>'
        '<number:time-style style:name="hora-etlmaster">'
        '<number:hours number:style="long"/><number:text>:</number:text>'
        '<number:minutes number:style="long"/><number:text>:</number:text>'
        '<number:seconds number:style="long"/></number:time-style>'
        '<style:style style:name="celda-hora-etlmaster"'
        ' style:family="table-cell" style:data-style-name="hora-etlmaster"/>'
        "</office:automatic-styles>"
        "<office:body><office:spreadsheet>"
        '<table:table table:name="Datos">',
        "<table:table-row>",
    ]
    for columna in columnas:
        partes.append(
            '<table:table-cell office:value-type="string"><text:p>'
            + _escape_texto_xml(_texto_xml_valido(columna))
            + "</text:p></table:table-cell>"
        )
    partes.append("</table:table-row>")
    for fila in tabla.filas:
        partes.append("<table:table-row>")
        for columna in columnas:
            valor = fila.get(columna)
            numero_tipado = _numero_tipado(valor, tipos.get(columna, ""))
            if numero_tipado is not None and isinstance(valor, str):
                valor = numero_tipado
            if valor is None:
                partes.append("<table:table-cell/>")
            elif isinstance(valor, bool):
                partes.append(
                    '<table:table-cell office:value-type="string"><text:p>'
                    + ("sí" if valor else "no")
                    + "</text:p></table:table-cell>"
                )
            elif isinstance(valor, int) or (isinstance(valor, float) and math.isfinite(valor)):
                # Número de verdad: Calc puede sumar y ordenar por él. Un
                # float no finito (inf/nan) no es un número ODS válido y
                # sale como texto fiel, sin inventar un valor. El
                # porcentaje guarda la fracción (0,285) como porcentaje
                # de Calc y se lee «28,5 %».
                limpio = _numero_limpio(valor)
                if tipos.get(columna) == "duracion":
                    # Tiempo de Calc de verdad (sumable), no texto:
                    # «PT7H30M00S» con el estilo de duración de arriba.
                    visible = _valor_visible_tipo(valor, "duracion")
                    # Exacto también con duraciones enormes: por
                    # float se inventaban cifras o desbordaba.
                    from .tipos import partes_duracion

                    signo, horas, minutos_resto, segundos = partes_duracion(valor)
                    if segundos == int(segundos):
                        texto_segundos = f"{int(segundos):02d}"
                    else:
                        texto_segundos = f"{segundos:09.6f}".rstrip("0").rstrip(".")
                    tiempo = f"{signo}PT{horas}H{minutos_resto:02d}M{texto_segundos}S"
                    partes.append(
                        '<table:table-cell table:style-name="celda-duracion-etlmaster"'
                        f' office:value-type="time" office:time-value="{tiempo}">'
                        f"<text:p>{visible}</text:p></table:table-cell>"
                    )
                elif tipos.get(columna) == "porcentaje":
                    fraccion = repr(float(limpio) / 100)
                    visible = _valor_visible_tipo(valor, "porcentaje")
                    partes.append(
                        '<table:table-cell office:value-type="percentage" '
                        f'office:value="{fraccion}">'
                        f"<text:p>{visible}</text:p></table:table-cell>"
                    )
                else:
                    partes.append(
                        f'<table:table-cell office:value-type="float" office:value="{limpio}">'
                        f"<text:p>{limpio}</text:p></table:table-cell>"
                    )
            elif (fecha_excel := _fecha_excel(valor, tipos.get(columna, ""))) is not None:
                objeto, _formato = fecha_excel
                if tipos[columna] == "hora":
                    tiempo = f"PT{objeto.hour}H{objeto.minute:02d}M{objeto.second:02d}S"
                    partes.append(
                        '<table:table-cell table:style-name="celda-hora-etlmaster"'
                        f' office:value-type="time" office:time-value="{tiempo}">'
                        f"<text:p>{objeto.isoformat()}</text:p></table:table-cell>"
                    )
                else:
                    estilo = (
                        "celda-fecha-etlmaster"
                        if tipos[columna] == "fecha"
                        else "celda-fecha-hora-etlmaster"
                    )
                    partes.append(
                        f'<table:table-cell table:style-name="{estilo}"'
                        f' office:value-type="date" office:date-value="{objeto.isoformat()}">'
                        f"<text:p>{objeto.isoformat()}</text:p></table:table-cell>"
                    )
            else:
                partes.append(
                    '<table:table-cell office:value-type="string"><text:p>'
                    + _escape_texto_xml(_texto_xml_valido(_valor_texto(valor)))
                    + "</text:p></table:table-cell>"
                )
        partes.append("</table:table-row>")
    partes.append("</table:table></office:spreadsheet></office:body></office:document-content>")
    contenido = "".join(partes).encode("utf-8")
    manifiesto = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b"<manifest:manifest"
        b' xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
        b'<manifest:file-entry manifest:full-path="/"'
        b' manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>'
        b'<manifest:file-entry manifest:full-path="content.xml"'
        b' manifest:media-type="text/xml"/>'
        b"</manifest:manifest>"
    )
    destino = io.BytesIO()
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as libro:
        # El mimetype va primero y sin comprimir, como manda el formato.
        libro.writestr(
            zipfile.ZipInfo("mimetype"),
            "application/vnd.oasis.opendocument.spreadsheet",
            compress_type=zipfile.ZIP_STORED,
        )
        libro.writestr("content.xml", contenido)
        libro.writestr("META-INF/manifest.xml", manifiesto)
    return destino.getvalue()


def escribir_xml(tabla: "Tabla") -> bytes:
    """Escribe una tabla como XML UTF-8 con los nombres de columna exactos.

    Cada fila es un elemento ``fila`` y cada celda un elemento ``columna``
    con el nombre exacto en el atributo ``nombre`` (con espacios, acentos o
    lo que lleve, sin convertirlo en nombre de etiqueta). Los valores salen
    como texto fiel: un importe guardado como texto «20.00» sale «20.00»,
    los booleanos como «sí»/«no» y None como celda vacía. Los caracteres
    especiales (&, <, >, comillas) se escapan como manda XML.

    Args:
        tabla: tabla a exportar.

    Returns:
        Bytes del XML en UTF-8, con declaración y sangría de 2 espacios:
        ``<tabla><fila><columna nombre="...">valor</columna>…</fila></tabla>``.
    """
    _exigir_filas_para_descargar(tabla, "XML")
    _exigir_sin_controles(tabla, "XML", "xml")
    columnas = _nombres_tabla(tabla)
    tipos = {columna.nombre: columna.tipo for columna in tabla.columnas}
    raiz = ET.Element("tabla")
    for fila in tabla.filas:
        elemento_fila = ET.SubElement(raiz, "fila")
        for columna in columnas:
            celda = ET.SubElement(elemento_fila, "columna", {"nombre": _texto_xml_valido(columna)})
            # None (y el texto vacío) salen como celda vacía, sin texto.
            celda.text = (
                _texto_xml_valido(_valor_visible_tipo(fila.get(columna), tipos.get(columna, "")))
                or None
            )
    ET.indent(raiz, space="  ")
    # Un \r literal en el texto lo normaliza el lector XML a \n; como
    # referencia &#xD; se conserva (en atributos ElementTree ya lo
    # escapa). Solo puede venir del dato: la sangría usa \n.
    return ET.tostring(raiz, encoding="utf-8", xml_declaration=True).replace(b"\r", b"&#xD;")


def escribir_tsv(tabla: "Tabla") -> bytes:
    """Escribe una tabla como TSV UTF-8: tabulador como separador.

    Los valores salen fieles: un importe guardado como texto «20.00» sale
    «20.00», los booleanos como «sí»/«no» y None como campo vacío. Solo se
    entrecomilla el campo que lo necesita (comillas mínimas de ``csv``):
    por ejemplo, un valor que lleva un tabulador dentro va entre comillas
    para no partirse en dos columnas.

    Args:
        tabla: tabla a exportar.

    Returns:
        Bytes del TSV en UTF-8 (sin BOM), con cabecera y una fila por
        registro.
    """
    columnas = _nombres_tabla(tabla)
    tipos = {columna.nombre: columna.tipo for columna in tabla.columnas}
    _exigir_sin_controles(tabla, "TSV", "delimitado")
    salida = io.StringIO(newline="")
    escribir_fila = _escritor_delimitado(salida, "\t")
    escribir_fila([_texto_seguro_hoja(columna) for columna in columnas])
    for fila in tabla.filas:
        escribir_fila(
            [
                _texto_seguro_hoja(_valor_visible_tipo(fila.get(columna), tipos.get(columna, "")))
                for columna in columnas
            ]
        )
    return salida.getvalue().encode("utf-8")


def _valor_salida_maquina(valor: Valor) -> Valor:
    """Valor para JSON/JSONL/YAML: tal cual; no finito como texto fiel.

    Los float se presentan sin ruido binario (ver ``_numero_limpio``).
    """
    if isinstance(valor, float) and not math.isfinite(valor):
        return str(valor)
    if isinstance(valor, float):
        return _numero_limpio(valor)
    return valor


def escribir_jsonl(tabla: "Tabla") -> bytes:
    """Escribe una tabla como JSONL: un objeto JSON por línea, tal cual.

    Mismo criterio que JSON: un importe guardado como texto «20.00» sale
    como texto y un número sale como número; None sale ``null``.
    """
    _exigir_filas_para_descargar(tabla, "JSONL")
    _exigir_sin_controles(tabla, "JSONL", "surrogado")
    columnas = _nombres_tabla(tabla)
    lineas = [
        json.dumps(
            {columna: _valor_salida_maquina(fila.get(columna)) for columna in columnas},
            ensure_ascii=False,
            allow_nan=False,
        )
        for fila in tabla.filas
    ]
    return ("\n".join(lineas) + ("\n" if lineas else "")).encode("utf-8")


def escribir_yaml(tabla: "Tabla") -> bytes:
    """Escribe una tabla como YAML con ``safe_dump``: lista de objetos.

    Valores tal cual (texto como texto, número como número, None como
    ``null``); al releerlo con ETLMaster llega igual.
    """
    import yaml

    _exigir_filas_para_descargar(tabla, "YAML")
    _exigir_sin_controles(tabla, "YAML", "surrogado")
    columnas = _nombres_tabla(tabla)
    datos = [
        {columna: _valor_salida_maquina(fila.get(columna)) for columna in columnas}
        for fila in tabla.filas
    ]

    class _VolcadorYaml(yaml.SafeDumper):
        """SafeDumper que escapa los saltos Unicode en doble comilla.

        U+0085 (NEL), U+2028 y U+2029 son saltos de línea para YAML:
        escritos literales, al releer el NEL se pliega a un espacio
        y el dato cambia. En doble comilla salen escapados
        (``\\N``, ``\\L``, ``\\P``) y vuelven exactos. El resto de
        textos sale con el estilo de siempre.
        """

        def represent_str(self, data: str):  # type: ignore[override]
            if any(caracter in data for caracter in "\x85\u2028\u2029"):
                return self.represent_scalar("tag:yaml.org,2002:str", data, style='"')
            return super().represent_str(data)

    # La tabla de representers de PyYAML guarda la función, no el
    # método: sin registrarla, el override no se usa.
    _VolcadorYaml.add_representer(str, _VolcadorYaml.represent_str)

    return yaml.dump(
        datos,
        Dumper=_VolcadorYaml,
        allow_unicode=True,
        sort_keys=False,
    ).encode("utf-8")


def escribir_html(
        tabla: "Tabla", titulo: str | None = None,
        procedencia: tuple[str, ...] | list[str] = ()) -> bytes:
    """Escribe una tabla como página HTML con una tabla, todo escapado.

    Los valores salen como texto fiel (booleanos «sí»/«no», None vacío)
    y cualquier ``<``, ``&`` o comilla del dato se escapa: el archivo se
    puede compartir y abrir en el navegador sin ejecutar nada del dato.

    Corrección G2.2 0.11.244: con ``titulo`` y ``procedencia`` el
    archivo dice dentro qué salida es, cuándo se dejó y de qué
    fuentes viene (HTML congelado de la carpeta destino, según F5:
    foto fija autónoma, sin JavaScript ni red). Sin ellos sale como
    siempre la tabla genérica «Datos» de la descarga de una salida.
    Título y procedencia se escapan igual que los datos y sin
    caracteres de control.
    """
    _exigir_sin_controles(tabla, "HTML", "html")
    columnas = _nombres_tabla(tabla)
    tipos = {columna.nombre: columna.tipo for columna in tabla.columnas}

    def _texto(valor: object) -> str:
        limpio = "".join(
            caracter for caracter in str(valor or "")
            if caracter in "\n\t" or ord(caracter) >= 0x20
            and ord(caracter) != 0x7F)
        return html_modulo.escape(limpio.strip(), quote=True)

    titulo_limpio = _texto(titulo) if titulo else ""
    lineas = [_texto(linea) for linea in procedencia if str(linea).strip()]
    partes = [
        "<!DOCTYPE html>",
        '<html lang="es">',
        "<head>",
        '<meta charset="utf-8">',
        f"<title>{titulo_limpio or 'Datos'}</title>",
        "<style>body{font-family:sans-serif;color:#1c2b33}"
        "table{border-collapse:collapse}"
        "th,td{border:1px solid #999;padding:4px 8px;text-align:left;white-space:pre-wrap}</style>",
        "</head>",
        "<body>",
    ]
    if titulo_limpio:
        partes.append(f"<h1>{titulo_limpio}</h1>")
    if lineas:
        partes.append(
            '<section aria-label="Procedencia"><h2>Procedencia</h2><ul>'
            + "".join(f"<li>{linea}</li>" for linea in lineas)
            + "</ul></section>")
    partes.extend([
        "<table>",
        "<thead><tr>"
        + "".join(
            f'<th scope="col" style="white-space:pre-wrap">{html_modulo.escape(columna)}</th>'
            for columna in columnas
        )
        + "</tr></thead>",
        "<tbody>",
    ])
    for fila in tabla.filas:
        partes.append(
            "<tr>"
            + "".join(
                '<td style="white-space:pre-wrap">'
                + html_modulo.escape(_valor_visible_tipo(fila.get(columna), tipos.get(columna, "")))
                + "</td>"
                for columna in columnas
            )
            + "</tr>"
        )
    partes.extend(["</tbody>", "</table>", "</body>", "</html>"])
    return ("\n".join(partes) + "\n").encode("utf-8")


def _columna_encaja(tipo: str, valores: list[Valor]) -> bool:
    """True si todos los valores no vacíos encajan en el tipo de columna.

    Decide el tipo físico al escribir formatos con esquema (SQLite,
    Avro, Parquet): si algún valor no encaja («NO ES NUMERO» en una
    columna número, un texto «20.00» donde se espera número), la columna
    sale como texto con los valores tal cual, sin convertir en silencio.
    """
    for valor in valores:
        if valor is None:
            continue
        if tipo == "entero":
            if isinstance(valor, bool) or not isinstance(valor, int):
                return False
            if not -(2**63) <= valor < 2**63:  # long de Avro / int64 de Arrow
                return False
        elif tipo in ("numero", "porcentaje", "duracion"):
            if isinstance(valor, bool) or not isinstance(valor, (int, float)):
                return False
            if isinstance(valor, int) and abs(valor) > 2**63:
                return False
            if isinstance(valor, float) and not math.isfinite(valor):
                return False
        elif tipo == "si_no":
            if not isinstance(valor, bool):
                return False
        elif not isinstance(valor, str):
            return False
    return True


def _tipos_salida(tabla: "Tabla") -> list[tuple[str, str, bool]]:
    """Por columna: (nombre, tipo del esquema, encaja todo en ese tipo)."""
    return [
        (
            columna.nombre,
            columna.tipo,
            _columna_encaja(columna.tipo, [fila.get(columna.nombre) for fila in tabla.filas]),
        )
        for columna in tabla.columnas
    ]


def escribir_sqlite(tabla: "Tabla") -> bytes:
    """Escribe una tabla como archivo SQLite con una tabla «Datos».

    Tipos según el esquema de la salida: entero → INTEGER, número →
    REAL, sí/no → INTEGER (1/0), el resto (texto, fecha, correo…) →
    TEXT. Coherente con exportar a base de datos (0.9.1) y aprovechando
    que en un archivo SQLite propio cabe texto en una columna tipada: un
    valor que no encaja en el tipo de su columna («NO ES NUMERO» en una
    columna número) se guarda como su texto original en esa misma
    columna, sin convertirlo ni perderlo, y los que encajan salen con
    su tipo. None sale NULL. Ojo: por la afinidad de tipos de SQLite,
    un texto que parece número («20.00») guardado en columna REAL se
    lee de vuelta como el número 20.0 (mismo valor, sin los ceros).
    Los nombres de columna van entrecomillados tal cual.
    """
    _exigir_sin_controles(tabla, "SQLite", "surrogado")
    vistas_ascii: dict[str, str] = {}
    for columna in _nombres_tabla(tabla):
        # SQLite no distingue mayúsculas ASCII en nombres de columna:
        # «A» y «a» chocan al crear la tabla (error técnico crudo).
        clave_ascii = "".join(
            chr(ord(letra) + 32) if "A" <= letra <= "Z" else letra for letra in columna
        )
        if clave_ascii in vistas_ascii:
            raise ValueError(
                f"Las columnas «{vistas_ascii[clave_ascii]}» y «{columna}» se "
                "distinguen solo por mayúsculas y SQLite las considera la "
                "misma columna: no puede guardar las dos. Renombra una en "
                "el lienzo o descarga la salida en CSV o JSON, donde sí "
                "caben. No se ha descargado nada a medias."
            )
        vistas_ascii[clave_ascii] = columna
    for columna in _nombres_tabla(tabla):
        if "\x00" in columna:
            raise ValueError(
                f"La columna «{columna}» trae un carácter de control "
                "(U+0000) en su nombre y SQLite no puede guardar un "
                "nombre así. Renombra esa columna en el lienzo o "
                "descarga la salida en JSON, donde llega escapado y "
                "entero. No se ha descargado nada a medias."
            )
    conexion = sqlite3.connect(":memory:")
    try:
        tipos = {columna.nombre: columna.tipo for columna in tabla.columnas}
        definiciones = []
        for nombre, tipo in tipos.items():
            if tipo == "entero" and any(
                isinstance(fila.get(nombre), int)
                and not isinstance(fila.get(nombre), bool)
                and not -(2**63) <= fila.get(nombre) < 2**63  # type: ignore[operator]
                for fila in tabla.filas
            ):
                # Un entero que no cabe en INTEGER: la columna sale
                # TEXT o la afinidad lo convertiría en REAL aproximado.
                definiciones.append(f'"{nombre.replace(chr(34), chr(34) * 2)}" TEXT')
                continue
            valores_columna = [fila.get(nombre) for fila in tabla.filas]
            if tipo in ("entero", "numero", "porcentaje", "duracion") and any(
                isinstance(v, str)
                or (
                    tipo != "entero"
                    and isinstance(v, int)
                    and not isinstance(v, bool)
                    and abs(v) > 2**53
                )
                for v in valores_columna
            ):
                # Sin tipo declarado (afinidad BLOB): cada valor conserva
                # su clase de almacenamiento, número o texto fiel.
                definiciones.append(f'"{nombre.replace(chr(34), chr(34) * 2)}"')
                continue
            fisico = {
                "entero": "INTEGER",
                "numero": "REAL",
                "porcentaje": "REAL",
                "duracion": "REAL",
                "si_no": "INTEGER",
            }.get(tipo, "TEXT")
            definiciones.append(f'"{nombre.replace(chr(34), chr(34) * 2)}" {fisico}')
        conexion.execute(f'CREATE TABLE "Datos" ({", ".join(definiciones)})')
        columnas = _nombres_tabla(tabla)
        for fila in tabla.filas:
            valores: list[Any] = []
            for columna in columnas:
                valor = fila.get(columna)
                tipo = tipos[columna]
                if valor is None:
                    valores.append(None)
                elif tipo == "si_no" and isinstance(valor, bool):
                    valores.append(1 if valor else 0)
                elif isinstance(valor, bool):
                    valores.append("sí" if valor else "no")
                elif isinstance(valor, int) and not -(2**63) <= valor < 2**63:
                    # Fuera del INTEGER de SQLite: texto fiel en la
                    # misma columna, sin OverflowError ni perderlo.
                    valores.append(str(valor))
                elif isinstance(valor, float) and not math.isfinite(valor):
                    # SQLite guarda NaN como NULL: el valor se fundía
                    # con el vacío en silencio. Como texto fiel
                    # («nan»/«inf»), igual que en JSON o XLSX.
                    valores.append(str(valor))
                else:
                    # Encaje o no: tal cual (float sin ruido binario).
                    # SQLite guarda el texto que no encaja en la columna
                    # tipada sin convertirlo.
                    valores.append(_numero_limpio(valor) if isinstance(valor, float) else valor)
            marcas = ", ".join("?" for _ in columnas)
            conexion.execute(f'INSERT INTO "Datos" VALUES ({marcas})', valores)
        conexion.commit()
        return conexion.serialize()
    finally:
        conexion.close()


def _nombre_campo_avro(nombre: str, usados: set[str]) -> str:
    """Nombre de campo Avro válido desde un nombre de columna cualquiera."""
    limpio = re.sub(r"[^A-Za-z0-9_]", "_", nombre)
    if not limpio or limpio[0].isdigit():
        limpio = "c_" + limpio
    base, sufijo = limpio, 2
    while limpio in usados:
        limpio = f"{base}_{sufijo}"
        sufijo += 1
    usados.add(limpio)
    return limpio


def escribir_avro(tabla: "Tabla") -> bytes:
    """Escribe una tabla como Avro con fastavro y esquema desde la salida.

    Mapeo: entero → ``long``, número → ``double``, sí/no → ``boolean``
    y el resto → ``string``; todo admite nulos (None). Si algún valor no
    encaja en el tipo de su columna, esa columna entera sale como
    ``string`` con los valores tal cual (sin convertir en silencio).
    Avro no admite espacios ni acentos en nombres de campo: se
    sustituyen por «_» y el nombre original queda en la documentación
    del campo, desde donde ETLMaster lo restaura al releer.
    """
    import fastavro

    _exigir_sin_controles(tabla, "Avro", "surrogado")
    _exigir_entero_cabe_en_doble(tabla, "Avro")
    usados: set[str] = set()
    campos = []
    plan: list[tuple[str, str, str, bool]] = []
    for nombre, tipo, encaja in _tipos_salida(tabla):
        campo = _nombre_campo_avro(nombre, usados)
        tipo_avro = (
            {
                "entero": "long",
                "numero": "double",
                "porcentaje": "double",
                "duracion": "double",
                "si_no": "boolean",
            }.get(tipo, "string")
            if encaja
            else "string"
        )
        campos.append(
            {
                "name": campo,
                "type": ["null", tipo_avro],
                "default": None,
                "doc": "etlmaster:nombre-original:" + json.dumps(nombre, ensure_ascii=False),
            }
        )
        plan.append((nombre, campo, tipo_avro, encaja))
    for nombre, _campo, _tipo_avro, _encaja in plan:
        # Aunque la columna saldría como texto por no encajar, un
        # entero declarado que no cabe en el long de Avro se rechaza
        # en llano: cambiarle el tipo en silencio es perder el dato.
        if (tabla.columna(nombre) and tabla.columna(nombre).tipo == "entero") and any(
            isinstance(fila.get(nombre), int)
            and not isinstance(fila.get(nombre), bool)
            and not (-(2**63) <= fila.get(nombre) <= 2**63 - 1)  # type: ignore[operator]
            for fila in tabla.filas
        ):
            raise ValueError(
                f"La columna «{nombre}» trae un entero demasiado grande "
                "para Avro (su entero llega hasta 9.223.372.036.854.775.807) "
                "y no se puede guardar sin cambiarlo. Descarga la salida "
                "en CSV o JSON, donde sale entero, o pasa la columna a "
                "texto si es un código; no se ha descargado nada a medias."
            )
    esquema = {"type": "record", "name": "Datos", "fields": campos}
    registros = []
    for fila in tabla.filas:
        registro: dict[str, Any] = {}
        for nombre, campo, tipo_avro, _encaja in plan:
            valor = fila.get(nombre)
            if valor is None:
                registro[campo] = None
            elif tipo_avro == "string":
                registro[campo] = _valor_texto(valor)
            elif tipo_avro == "double":
                registro[campo] = float(_numero_limpio(float(valor)))  # type: ignore[arg-type]
            else:
                registro[campo] = valor
        registros.append(registro)
    destino = io.BytesIO()
    fastavro.writer(destino, esquema, registros)
    return destino.getvalue()


def _tabla_pyarrow(tabla: "Tabla", formato: str) -> Any:
    """Tabla Arrow desde la salida, o error llano si falta el extra.

    Mapeo: entero → int64, número → float64, sí/no → bool y el resto
    (texto, fecha, correo…) → string con el valor tal cual; None es
    nulo. Si algún valor no encaja en el tipo de su columna, esa columna
    entera sale como string con los valores tal cual.
    """
    pa = _pyarrow(f"salida.{formato}")
    _exigir_sin_controles(tabla, formato.upper(), "surrogado")
    datos: dict[str, list[Any]] = {}
    tipos_arrow: dict[str, Any] = {}
    for nombre, tipo, encaja in _tipos_salida(tabla):
        valores = [fila.get(nombre) for fila in tabla.filas]
        if tipo == "entero":
            if any(
                isinstance(v, int) and not isinstance(v, bool) and not (-(2**63) <= v <= 2**63 - 1)
                for v in valores
            ):
                raise ValueError(
                    f"La columna «{nombre}» trae un entero demasiado grande "
                    f"para {formato.upper()} (su entero llega hasta "
                    "9.223.372.036.854.775.807) y no se puede guardar sin "
                    "cambiarlo. Descarga la salida en CSV o JSON, donde "
                    "sale entero, o pasa la columna a texto si es un "
                    "código; no se ha descargado nada a medias."
                )
            if encaja:
                datos[nombre] = valores
                tipos_arrow[nombre] = pa.int64()
            else:
                datos[nombre] = [None if v is None else _valor_texto(v) for v in valores]
                tipos_arrow[nombre] = pa.string()
        elif encaja and tipo in ("numero", "porcentaje", "duracion"):
            datos[nombre] = [
                None if v is None else float(_numero_limpio(float(v))) for v in valores
            ]  # type: ignore[arg-type]
            tipos_arrow[nombre] = pa.float64()
        elif encaja and tipo == "si_no":
            datos[nombre] = valores
            tipos_arrow[nombre] = pa.bool_()
        else:
            datos[nombre] = [None if v is None else _valor_texto(v) for v in valores]
            tipos_arrow[nombre] = pa.string()
    esquema = pa.schema([(nombre, tipos_arrow[nombre]) for nombre in datos])
    return pa.table(datos, schema=esquema)


def escribir_parquet(tabla: "Tabla") -> bytes:
    """Escribe Parquet con pyarrow (extra «parquet»); ver ``_tabla_pyarrow``."""
    _pyarrow("salida.parquet")
    import pyarrow.parquet as pq

    destino = io.BytesIO()
    pq.write_table(_tabla_pyarrow(tabla, "parquet"), destino)
    return destino.getvalue()


def escribir_feather(tabla: "Tabla") -> bytes:
    """Escribe Feather/Arrow IPC con pyarrow (extra «parquet»)."""
    _pyarrow("salida.feather")
    import pyarrow.feather as feather

    destino = io.BytesIO()
    feather.write_feather(_tabla_pyarrow(tabla, "feather"), destino)
    return destino.getvalue()


def escribir_orc(tabla: "Tabla") -> bytes:
    """Escribe ORC con pyarrow (extra «parquet»); ver ``_tabla_pyarrow``."""
    _pyarrow("salida.orc")
    import pyarrow.orc as orc

    destino = io.BytesIO()
    orc.write_table(_tabla_pyarrow(tabla, "orc"), destino)
    return destino.getvalue()


# ---------------------------------------------------------------------------
# Copia congelada en PDF (rediseño fase 9): escritor propio, sin dependencias.
# PDF 1.4 mínimo y correcto: fuentes base Helvetica (WinAnsi), tabla paginada
# con cabecera repetida y pie con número de página. El texto se codifica en
# cp1252, que cubre el español completo; lo que no quepa sale como «?».
# ---------------------------------------------------------------------------


def _numero_visible(valor: Valor, tipo: str = "") -> str:
    """Número en formato de negocio español para enseñar en papel.

    Miles con punto y decimal con coma; una columna «número» se lee
    como importe con dos decimales (320,50), igual que en el panel de
    datos y en los informes. Los enteros no llevan decimales.

    Args:
        valor: valor de la celda.
        tipo: tipo de la columna (entero, numero…).

    Returns:
        Texto listo para enseñar; vacío si no hay valor.
    """
    if valor is None or valor == "":
        return ""
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, int | float) and (isinstance(valor, int) or math.isfinite(valor)):
        if tipo == "duracion":
            # Minutos guardados, h:mm en papel, igual que en el CSV
            # y en pantalla (2265 se lee 37:45, no 2.265).
            from etlmaster.tipos import formatear_duracion

            return formatear_duracion(valor)
        # Cifras exactas en Decimal: pasar por float con formato de
        # 2/10 decimales cambiaba importes grandes (perdía céntimos),
        # redondeaba porcentajes (28,567 % salía 28,57 %) y un
        # diminuto (1e-12) salía 0,00.
        decimal = Decimal(valor) if isinstance(valor, int) else Decimal(str(valor))
        texto = format(decimal, "f")
        signo = ""
        if texto.startswith("-"):
            signo, texto = "-", texto[1:]
        entero, _, fraccion = texto.partition(".")
        fraccion = fraccion.rstrip("0")
        if tipo == "numero":
            fraccion = fraccion.ljust(2, "0")
        grupos = []
        while len(entero) > 3:
            grupos.append(entero[-3:])
            entero = entero[:-3]
        grupos.append(entero)
        visible = signo + ".".join(reversed(grupos))
        if fraccion:
            visible += "," + fraccion
        return visible + " %" if tipo == "porcentaje" else visible
    return str(valor)


def _texto_pdf(valor: Valor, tipo: str = "") -> str:
    """Texto de una celda para el PDF, con decimales en coma.

    Args:
        valor: valor de la celda.
        tipo: tipo de la columna.

    Returns:
        Texto visible; vacío para None.
    """
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        return _numero_visible(valor, tipo)
    return _valor_texto(valor)


def _escapar_pdf(texto: str) -> bytes:
    """Escapa un texto para una cadena literal PDF en WinAnsi.

    Args:
        texto: texto visible.

    Returns:
        Bytes cp1252 con paréntesis y barra escapados.
    """
    limpio = "".join(
        caracter if caracter in "\t" or ord(caracter) >= 0x20 else "�" for caracter in texto
    )
    return (
        limpio.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .encode("cp1252", errors="replace")
    )


def _partir_linea(texto: str, maximo: int) -> list[str]:
    """Parte un texto largo en líneas de como mucho ``maximo`` caracteres.

    Args:
        texto: texto a partir, por palabras si se puede.
        maximo: caracteres por línea.

    Returns:
        Líneas en orden; al menos una, aunque venga vacía.
    """
    palabras = texto.split()
    if not palabras:
        return [""]
    lineas: list[str] = []
    actual = ""
    for palabra in palabras:
        while len(palabra) > maximo:
            if actual:
                lineas.append(actual)
                actual = ""
            lineas.append(palabra[:maximo])
            palabra = palabra[maximo:]
        candidata = f"{actual} {palabra}".strip()
        if len(candidata) > maximo and actual:
            lineas.append(actual)
            actual = palabra
        else:
            actual = candidata
    if actual:
        lineas.append(actual)
    return lineas


def escribir_pdf(
    tabla: "Tabla",
    titulo: str = "Informe",
    origen: tuple[str, ...] = (),
    total: int | float | None = None,
) -> bytes:
    """Escribe una copia congelada de informe como PDF para entregar.

    Título, origen de las cifras (salida, fecha de los datos y fecha
    de la copia, sin rutas ni credenciales: eso lo compone quien
    llama) y la tabla paginada con la cabecera repetida en cada
    página y el total al final si lo hay. Decimales con coma, como
    en pantalla. Sin dependencias: PDF 1.4 con fuentes base.

    Args:
        tabla: tabla del informe ya calculada.
        titulo: nombre del informe.
        origen: líneas de origen de las cifras, en lenguaje llano.
        total: total general si la medida lo tiene; None si no.

    Returns:
        Bytes del PDF (empieza por ``%PDF-``).

    Raises:
        TypeError: si el título no es texto.
        ValueError: si el título viene vacío.
    """
    if not isinstance(titulo, str):
        raise TypeError(
            f"El título del PDF debe ser texto; se ha recibido {type(titulo).__name__}."
        )
    if not titulo.strip():
        raise ValueError("Pon un título a la copia en PDF.")
    _exigir_sin_controles(tabla, "PDF", "pdf", (titulo, *origen))

    # La fuente base del PDF es WinAnsi (cp1252): un carácter fuera
    # (chino, emoji…) salía «?» en silencio. Mejor rechazar en llano
    # nombrando dónde está y ofrecer un formato UTF-8.
    def _no_cabe(texto: str) -> str | None:
        for caracter in texto:
            try:
                caracter.encode("cp1252")
            except UnicodeEncodeError:
                return caracter
        return None

    for texto, donde in [(titulo, "el título")] + [
        (str(linea), "el origen de las cifras") for linea in origen
    ]:
        caracter = _no_cabe(texto)
        if caracter is not None:
            raise ValueError(
                f"En {donde} hay un carácter («{caracter}») que la "
                "fuente del PDF no puede escribir y saldría como «?»: "
                "no se genera una copia cambiada. Descarga la copia "
                "en CSV o JSON, que guardan todo el texto, o cambia "
                "ese carácter y vuelve a intentarlo."
            )
    for columna in tabla.columnas:
        caracter = _no_cabe(columna.nombre)
        if caracter is None:
            for fila in tabla.filas:
                caracter = _no_cabe(_texto_pdf(fila.get(columna.nombre), columna.tipo))
                if caracter is not None:
                    break
        if caracter is not None:
            raise ValueError(
                f"La columna «{columna.nombre}» trae un carácter "
                f"(«{caracter}») que la fuente del PDF no puede "
                "escribir y saldría como «?»: no se genera una copia "
                "cambiada. Descarga la copia en CSV o JSON, que "
                "guardan todo el texto, o cambia ese carácter y "
                "vuelve a intentarlo."
            )
    columnas = list(tabla.columnas)
    nombres = [columna.nombre for columna in columnas]
    tipos = {columna.nombre: columna.tipo for columna in columnas}
    filas_texto = [
        [_texto_pdf(fila.get(nombre), tipos[nombre]) for nombre in nombres] for fila in tabla.filas
    ]

    # Geometría A4: vertical con pocas columnas y apaisada con
    # muchas, para que las cabeceras y los valores se lean enteros
    # con salto de línea en vez de recortarse con «…» en silencio.
    apaisado = len(nombres) >= 7
    ancho_pagina, alto_pagina = (841.89, 595.28) if apaisado else (595.28, 841.89)
    margen = 42.0
    ancho_util = ancho_pagina - 2 * margen
    tamano_tabla = 9.0 if len(nombres) <= 6 else 8.0 if len(nombres) <= 10 else 7.5
    alto_linea = tamano_tabla + 3.5
    if nombres:
        pesos = []
        for indice, nombre in enumerate(nombres):
            mayor = max([len(nombre)] + [len(fila[indice]) for fila in filas_texto])
            pesos.append(min(max(mayor, 6), 42))
        suma_pesos = sum(pesos)
        anchos = [ancho_util * peso / suma_pesos for peso in pesos]
    else:
        anchos = []

    def envolver(texto: str, ancho: float) -> list[str]:
        """Parte un texto en las líneas que caben en su columna."""
        maximo = max(3, int((ancho - 6) / (tamano_tabla * 0.52)))
        return _partir_linea(texto, maximo)

    # Páginas como listas de operaciones de dibujo (texto y líneas).
    paginas: list[bytes] = []
    operaciones: list[bytes] = []
    y = alto_pagina - margen

    def texto_en(x: float, yy: float, texto: str, fuente: str, tamano: float) -> None:
        operaciones.append(
            b"BT /"
            + fuente.encode()
            + b" "
            + f"{tamano:.1f}".encode()
            + b" Tf "
            + f"{x:.1f} {yy:.1f}".encode()
            + b" Td ("
            + _escapar_pdf(texto)
            + b") Tj ET"
        )

    def linea(x1: float, x2: float, yy: float, grosor: float = 0.6) -> None:
        operaciones.append(f"{grosor:.1f} w {x1:.1f} {yy:.1f} m {x2:.1f} {yy:.1f} l S".encode())

    def nueva_pagina() -> None:
        nonlocal operaciones, y
        paginas.append(b"\n".join(operaciones))
        operaciones = []
        y = alto_pagina - margen

    def cabecera_tabla() -> None:
        nonlocal y
        celdas = [envolver(nombre, anchos[indice]) for indice, nombre in enumerate(nombres)]
        for numero_linea in range(max((len(celda) for celda in celdas), default=1)):
            if y < margen + 10:
                # Cabecera más alta que la página (nombres larguísimos):
                # se parte entre páginas en vez de salirse por abajo.
                nueva_pagina()
            x = margen
            for indice, celda in enumerate(celdas):
                if numero_linea < len(celda):
                    texto_en(x + 3, y, celda[numero_linea], "F2", tamano_tabla)
                x += anchos[indice]
            y -= alto_linea
        y -= 2
        linea(margen, margen + ancho_util, y, 1.0)
        y -= alto_linea

    for linea_titulo in _partir_linea(titulo.strip(), 82 if apaisado else 58):
        if y < margen + 10:
            nueva_pagina()
        texto_en(margen, y, linea_titulo, "F2", 16)
        y -= 21
    y -= 2
    for texto_origen in origen:
        for parte in _partir_linea(str(texto_origen), 148 if apaisado else 104):
            if y < margen + 10:
                nueva_pagina()
            texto_en(margen, y, parte, "F1", 9)
            y -= 12.5
    y -= 8
    if nombres:
        cabecera_tabla()
        for fila in filas_texto:
            celdas = [envolver(valor, anchos[indice]) for indice, valor in enumerate(fila)]
            lineas_fila = max((len(celda) for celda in celdas), default=1)
            # Una fila que cabe en una página no se parte: pasa entera a
            # la siguiente. Una más alta que la página (una celda de
            # miles de caracteres) se parte línea a línea entre páginas
            # con la cabecera repetida; antes se dibujaba por debajo
            # del margen y ese texto no se veía en ninguna página.
            cabe_en_pagina = lineas_fila * alto_linea <= alto_pagina - 2 * margen - 60
            if cabe_en_pagina and y - lineas_fila * alto_linea < margen + 10:
                nueva_pagina()
                cabecera_tabla()
            for numero_linea in range(lineas_fila):
                if y < margen + 10:
                    nueva_pagina()
                    cabecera_tabla()
                x = margen
                for indice, celda in enumerate(celdas):
                    if numero_linea < len(celda):
                        texto_en(x + 3, y, celda[numero_linea], "F1", tamano_tabla)
                    x += anchos[indice]
                y -= alto_linea
            y -= 2
            linea(margen, margen + ancho_util, y, 0.3)
            y -= alto_linea - 3.5
        if total is not None:
            tipo_total = tipos[nombres[-1]] if nombres else "numero"
            texto_total = _numero_visible(total, tipo_total)
            lineas_total = envolver(texto_total, anchos[-1]) if anchos else [texto_total]
            if y - len(lineas_total) * alto_linea < margen + 10:
                nueva_pagina()
                cabecera_tabla()
            texto_en(margen + 3, y, "Total", "F2", tamano_tabla)
            x_total = margen + sum(anchos[:-1]) + 3 if len(anchos) > 1 else margen + 60
            for parte in lineas_total:
                texto_en(x_total, y, parte, "F2", tamano_tabla)
                y -= alto_linea
            y -= 2
            linea(margen, margen + ancho_util, y, 1.0)
            y -= alto_linea
    else:
        texto_en(margen, y, "Este informe no tiene filas que enseñar.", "F1", 10)
        y -= 16
    paginas.append(b"\n".join(operaciones))

    # Objetos: catálogo, páginas, dos fuentes y, por página, página+contenido.
    objetos: list[bytes] = []
    total_paginas = len(paginas)
    ids_pagina = [5 + 2 * indice for indice in range(total_paginas)]
    objetos.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    hijos = " ".join(f"{id_pagina} 0 R" for id_pagina in ids_pagina)
    objetos.append(f"<< /Type /Pages /Kids [{hijos}] /Count {total_paginas} >>".encode())
    objetos.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    objetos.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )
    for indice, contenido in enumerate(paginas):
        pie = (
            b"BT /F1 8 Tf "
            + f"{margen:.1f} {margen - 18:.1f}".encode()
            + b" Td ("
            + _escapar_pdf(f"Página {indice + 1} de {total_paginas}")
            + b") Tj ET"
        )
        flujo = contenido + b"\n" + pie
        objetos.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {ancho_pagina:.2f} {alto_pagina:.2f}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {ids_pagina[indice] + 1} 0 R >>".encode()
        )
        objetos.append(
            b"<< /Length " + str(len(flujo)).encode() + b" >>\nstream\n" + flujo + b"\nendstream"
        )

    salida = bytearray(b"%PDF-1.4\n")
    desplazamientos: list[int] = []
    for numero, objeto in enumerate(objetos, start=1):
        desplazamientos.append(len(salida))
        salida += f"{numero} 0 obj\n".encode() + objeto + b"\nendobj\n"
    inicio_xref = len(salida)
    salida += f"xref\n0 {len(objetos) + 1}\n".encode()
    salida += b"0000000000 65535 f \n"
    for desplazamiento in desplazamientos:
        salida += f"{desplazamiento:010d} 00000 n \n".encode()
    salida += (
        f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{inicio_xref}\n%%EOF\n"
    ).encode()
    return bytes(salida)
