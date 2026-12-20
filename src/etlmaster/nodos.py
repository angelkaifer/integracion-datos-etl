"""Catálogo de acciones del lienzo y ejecución de cada acción.

Semántica de partición: la salida correcta lleva las filas buenas y la de
error las filas con valores que no encajan con los tipos de las columnas de
salida (con las columnas malas marcadas), más los fallos propios de la acción.
Los descartes avisados van en ``descartadas`` con su aviso en lenguaje llano.
"""

import ast
import bisect
import calendar
import copy
import hashlib
import math
import re
import unicodedata
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext
from zoneinfo import ZoneInfo

from .asistencia import aplicar_deduccion, deducir_desde_ejemplos
from .calendarios import (
    DIAS_SEMANA,
    FRANJA_POR_HORA,
    PERIODO_FESTIVO,
    PERIODO_TARIFARIO,
    TEMPORADA_POR_MES,
    TRIMESTRE_ESCOLAR_POR_MES,
    estructura_por_clave,
)
from .codigo_python import PLANTILLA_CODIGO_PYTHON, ejecutar_codigo_python
from .formatos import ClaveJsonDuplicadaError, cargar_json_sin_duplicadas
from .informes import PERCENTILES, media_ponderada, percentil
from .jerarquias import (
    Articulo,
    ErrorJerarquia,
    MotorCoste,
    Relacion,
    camino_en_llano,
    detectar_ciclos,
    explotar,
    hijos_por_padre,
    nodos_en_ciclo,
)
from .tipos import (
    TIPOS,
    Columna,
    Tabla,
    Valor,
    clave_canonica,
    convertir,
    encaja,
    error_valores_que_no_encajan,
    es_correo_valido,
    es_vacio,
    formatear_duracion,
    nombre_visible_tipo,
)
from .validaciones import (
    TextoNoSanoError,
    validar_diccionario,
    validar_en_opciones,
    validar_tupla,
)

GRUPOS = ("Limpiar", "Unir tablas", "Operaciones")

# Fecha de negocio de «hoy»: la de España, no la del servidor (UTC), para
# que una factura no pase a vencida a la una de la madrugada.
ZONA_NEGOCIO = ZoneInfo("Europe/Madrid")


class FilaError:
    """Fila que va a la salida de error, con sus columnas malas y el motivo."""

    def __init__(self, fila: dict, columnas_malas: tuple[str, ...], motivo: str) -> None:
        """Crea la fila de error.

        Args:
            fila: la fila tal cual, nombre→valor (se guarda una copia).
            columnas_malas: columnas con el valor que no encaja.
            motivo: explicación en lenguaje llano.

        Raises:
            TypeError: si la fila no es un diccionario.
            ValueError: si el motivo está vacío.
        """
        if not isinstance(fila, dict):
            raise TypeError("La fila de error debe ser un diccionario nombre→valor.")
        if not isinstance(motivo, str) or not motivo.strip():
            raise ValueError("La fila de error necesita un motivo.")
        self._fila = dict(fila)
        self._columnas_malas = tuple(columnas_malas)
        self._motivo = motivo

    @property
    def fila(self) -> dict:
        """La fila (copia: mutarla no afecta a la fila de error)."""
        return dict(self._fila)

    @property
    def columnas_malas(self) -> tuple[str, ...]:
        """Columnas con el valor que no encaja."""
        return self._columnas_malas

    @property
    def motivo(self) -> str:
        """Explicación en lenguaje llano."""
        return self._motivo

    def __eq__(self, otro: object) -> bool:
        return (
            isinstance(otro, FilaError)
            and self._fila == otro._fila
            and self._columnas_malas == otro._columnas_malas
            and self._motivo == otro._motivo
        )

    def __repr__(self) -> str:
        return f"FilaError(fila={self._fila!r}, columnas_malas={self._columnas_malas!r})"


class ResultadoAccion:
    """Resultado de ejecutar una acción o un nodo."""

    def __init__(
        self,
        tabla: Tabla,
        filas_error: tuple[FilaError, ...] = (),
        avisos: tuple[str, ...] = (),
        descartadas: int = 0,
    ) -> None:
        """Crea el resultado.

        Args:
            tabla: tabla de la salida correcta (filas buenas).
            filas_error: filas de la salida de error.
            avisos: avisos en lenguaje llano.
            descartadas: filas descartadas a propósito (duplicadas, vacías…).

        Raises:
            TypeError: si la tabla no es una ``Tabla``.
            ValueError: si las descartadas son negativas.
        """
        if not isinstance(tabla, Tabla):
            raise TypeError("El resultado necesita una Tabla.")
        if isinstance(descartadas, bool) or not isinstance(descartadas, int):
            raise TypeError("«descartadas» debe ser un número entero.")
        if descartadas < 0:
            raise ValueError("«descartadas» no puede ser negativo.")
        self._tabla = tabla
        self._filas_error = tuple(filas_error)
        self._avisos = tuple(avisos)
        self._descartadas = descartadas

    @property
    def tabla(self) -> Tabla:
        """Tabla de la salida correcta."""
        return self._tabla

    @property
    def filas_error(self) -> tuple[FilaError, ...]:
        """Filas de la salida de error."""
        return self._filas_error

    @property
    def avisos(self) -> tuple[str, ...]:
        """Avisos en lenguaje llano."""
        return self._avisos

    @property
    def descartadas(self) -> int:
        """Filas descartadas a propósito."""
        return self._descartadas

    @property
    def columnas(self) -> tuple[Columna, ...]:
        """Columnas de la tabla resultante."""
        return self._tabla.columnas

    def __repr__(self) -> str:
        return (
            f"ResultadoAccion(filas={len(self._tabla.filas)}, "
            f"filas_error={len(self._filas_error)}, descartadas={self._descartadas})"
        )


def _parametro(
    clave: str,
    etiqueta: str,
    tipo: str,
    *,
    opciones: list | None = None,
    por_defecto: object = None,
    ayuda: str | None = None,
    tipos_columna: list[str] | None = None,
    opcional: bool = False,
    etiqueta_vacia: str | None = None,
) -> dict:
    """Esquema de un parámetro para el formulario de la interfaz."""
    parametro: dict = {"clave": clave, "etiqueta": etiqueta, "tipo": tipo}
    if opcional:
        parametro["opcional"] = True
    if etiqueta_vacia is not None:
        parametro["etiqueta_vacia"] = etiqueta_vacia
    if opciones is not None:
        parametro["opciones"] = opciones
    if por_defecto is not None:
        parametro["por_defecto"] = por_defecto
    if ayuda is not None:
        parametro["ayuda"] = ayuda
    if tipos_columna is not None:
        parametro["tipos_columna"] = tipos_columna
    return parametro


def _accion(
    id_: str,
    grupo: str,
    nombre: str,
    descripcion: str,
    ejemplo: str,
    icono: str,
    num_entradas: int,
    parametros: list[dict],
    *,
    retirada: bool = False,
    max_entradas: int | None = None,
    avanzado: bool = False,
) -> dict:
    """Entrada del catálogo de acciones.

    Una acción retirada ya no sale en el menú, pero sigue ejecutándose
    para que los flujos guardados que la usan den el mismo resultado.
    """
    return {
        "id": id_,
        "grupo": grupo,
        "nombre": nombre,
        "descripcion": descripcion,
        "ejemplo": ejemplo,
        "icono": icono,
        "num_entradas": num_entradas,
        "max_entradas": max_entradas or num_entradas,
        "parametros": parametros,
        "retirada": retirada,
        "avanzado": avanzado,
    }


def _opciones(*pares: tuple[str, str]) -> list[dict]:
    """Opciones de un desplegable con valor interno y etiqueta llana."""
    return [{"valor": valor, "etiqueta": etiqueta} for valor, etiqueta in pares]


_OPCIONES_OPERADOR = _opciones(
    ("igual", "es igual a"),
    ("distinto", "es distinto de"),
    ("contiene", "contiene"),
    ("no_contiene", "no contiene"),
    ("empieza", "empieza por"),
    ("termina", "termina en"),
    ("mayor", "es mayor que"),
    ("menor", "es menor que"),
    ("mayor_igual", "es mayor o igual que"),
    ("menor_igual", "es menor o igual que"),
    ("vacio", "está vacío"),
    ("no_vacio", "no está vacío"),
)

# Unidades de «Convertir unidades»: clave -> (etiqueta corta, familia,
# cuántas unidades base vale una). Factores exactos en Decimal: la
# conversión es cantidad × factor origen ÷ factor destino, sin
# redondear por el camino. Solo se convierte dentro de la misma
# familia; para lo demás (cajas a unidades, docenas…) está el factor
# propio que declara la persona.
_UNIDADES: dict[str, tuple[str, str, Decimal]] = {
    # Masa, base gramo
    "mg": ("mg", "masa", Decimal("0.001")),
    "g": ("g", "masa", Decimal(1)),
    "kg": ("kg", "masa", Decimal(1000)),
    "t": ("t", "masa", Decimal(1000000)),
    # Volumen, base mililitro
    "ml": ("ml", "volumen", Decimal(1)),
    "cl": ("cl", "volumen", Decimal(10)),
    "l": ("l", "volumen", Decimal(1000)),
    "m3": ("m³", "volumen", Decimal(1000000)),
    # Longitud, base milímetro
    "mm": ("mm", "longitud", Decimal(1)),
    "cm": ("cm", "longitud", Decimal(10)),
    "m": ("m", "longitud", Decimal(1000)),
    "km": ("km", "longitud", Decimal(1000000)),
    # Superficie, base metro cuadrado
    "cm2": ("cm²", "superficie", Decimal("0.0001")),
    "m2": ("m²", "superficie", Decimal(1)),
    "ha": ("ha", "superficie", Decimal(10000)),
    "km2": ("km²", "superficie", Decimal(1000000)),
    # Energía, base vatio hora
    "wh": ("Wh", "energía", Decimal(1)),
    "kwh": ("kWh", "energía", Decimal(1000)),
    "mwh": ("MWh", "energía", Decimal(1000000)),
    # Tiempo, base segundo (cantidad numérica; la duración «7:30»
    # es otro tipo y se convierte con «Cambiar el tipo»)
    "s": ("s", "tiempo", Decimal(1)),
    "min": ("min", "tiempo", Decimal(60)),
    "h": ("h", "tiempo", Decimal(3600)),
    "dia": ("días", "tiempo", Decimal(86400)),
    "semana": ("semanas", "tiempo", Decimal(604800)),
}

# Cómo puede venir escrita la unidad en una columna de la tabla.
_ALIAS_UNIDAD: dict[str, str] = {
    "miligramo": "mg",
    "miligramos": "mg",
    "gramo": "g",
    "gramos": "g",
    "gr": "g",
    "kilo": "kg",
    "kilos": "kg",
    "kilogramo": "kg",
    "kilogramos": "kg",
    "tonelada": "t",
    "toneladas": "t",
    "tn": "t",
    "mililitro": "ml",
    "mililitros": "ml",
    "centilitro": "cl",
    "centilitros": "cl",
    "litro": "l",
    "litros": "l",
    "lt": "l",
    "metrocubico": "m3",
    "metroscubicos": "m3",
    "milimetro": "mm",
    "milimetros": "mm",
    "centimetro": "cm",
    "centimetros": "cm",
    "metro": "m",
    "metros": "m",
    "mt": "m",
    "kilometro": "km",
    "kilometros": "km",
    "centimetrocuadrado": "cm2",
    "centimetroscuadrados": "cm2",
    "metrocuadrado": "m2",
    "metroscuadrados": "m2",
    "hectarea": "ha",
    "hectareas": "ha",
    "kilometrocuadrado": "km2",
    "kilometroscuadrados": "km2",
    "vatiohora": "wh",
    "vatioshora": "wh",
    "kilovatiohora": "kwh",
    "kilovatioshora": "kwh",
    "megavatiohora": "mwh",
    "megavatioshora": "mwh",
    "segundo": "s",
    "segundos": "s",
    "seg": "s",
    "minuto": "min",
    "minutos": "min",
    "hora": "h",
    "horas": "h",
    "hr": "h",
    "dias": "dia",
    "semanas": "semana",
}

_OPCIONES_UNIDAD = _opciones(
    ("mg", "miligramos (mg)"),
    ("g", "gramos (g)"),
    ("kg", "kilos (kg)"),
    ("t", "toneladas (t)"),
    ("ml", "mililitros (ml)"),
    ("cl", "centilitros (cl)"),
    ("l", "litros (l)"),
    ("m3", "metros cúbicos (m³)"),
    ("mm", "milímetros (mm)"),
    ("cm", "centímetros (cm)"),
    ("m", "metros (m)"),
    ("km", "kilómetros (km)"),
    ("cm2", "centímetros cuadrados (cm²)"),
    ("m2", "metros cuadrados (m²)"),
    ("ha", "hectáreas (ha)"),
    ("km2", "kilómetros cuadrados (km²)"),
    ("wh", "vatios hora (Wh)"),
    ("kwh", "kilovatios hora (kWh)"),
    ("mwh", "megavatios hora (MWh)"),
    ("s", "segundos (s)"),
    ("min", "minutos (min)"),
    ("h", "horas (h)"),
    ("dia", "días"),
    ("semana", "semanas"),
    ("propia", "otra unidad, con mi factor (cajas, docenas…)"),
)


_CATALOGO: tuple[dict, ...] = (
    # --- Limpiar (14) ---
    _accion(
        "filtrar",
        "Limpiar",
        "Filtrar filas",
        "Se queda solo con las filas que cumplen las condiciones que digas. "
        "Cada condición puede comparar contra un valor escrito, contra otra "
        "columna, contra hoy o contra vacío; «es distinto de» nunca se queda "
        "con las filas vacías.",
        "Facturas con vencimiento antes de hoy y sin fecha de cobro.",
        "⏷",
        1,
        [
            _parametro(
                "condiciones",
                "Condiciones",
                "condiciones",
                ayuda="Una o varias condiciones: columna, condición y valor "
                "escrito, otra columna, hoy o vacío.",
            ),
            _parametro(
                "conjuncion",
                "Deben cumplirse",
                "seleccion",
                opciones=_opciones(("todas", "todas las condiciones"), ("alguna", "alguna")),
                por_defecto="todas",
            ),
            _parametro("columna", "Columna (una sola condición)", "columna"),
            _parametro(
                "operador",
                "Condición",
                "seleccion",
                opciones=_OPCIONES_OPERADOR,
                por_defecto="igual",
            ),
            _parametro(
                "valor",
                "Valor",
                "texto",
                por_defecto="",
                ayuda="No hace falta si la condición es «está vacío» o «no está vacío».",
            ),
        ],
    ),
    _accion(
        "quitar_duplicados",
        "Limpiar",
        "Quitar repetidos",
        "Deja una sola fila de cada grupo de filas repetidas. Las filas con "
        "la clave vacía no se consideran repetidas entre sí: dos clientes "
        "sin NIF no son el mismo cliente.",
        "La misma compra repetida dos veces queda una sola vez.",
        "⧉",
        1,
        [
            _parametro(
                "columnas",
                "Columnas que definen el duplicado",
                "columnas",
                ayuda="Vacío: se comparan todas las columnas.",
            )
        ],
    ),
    _accion(
        "quitar_filas_vacias",
        "Limpiar",
        "Quitar filas vacías",
        "Quita las filas que no tienen ningún dato.",
        "La fila «,,,,,,» desaparece.",
        "∅",
        1,
        [],
    ),
    _accion(
        "quitar_filas_con_celdas_vacias",
        "Limpiar",
        "Quitar filas incompletas",
        "Quita las filas que tienen alguna celda vacía en las columnas que "
        "marques. Una celda está vacía si no tiene valor o solo tiene "
        "espacios. Si no marcas ninguna columna no se quita nada: nunca se "
        "borra por defecto.",
        "Si marcas «telefono», la fila de Ana, sin teléfono, desaparece; "
        "la de Lucía, completa, se queda.",
        "⌫",
        1,
        [
            _parametro(
                "columnas",
                "Columnas que no pueden estar vacías",
                "columnas",
                ayuda="Marca las columnas obligatorias. Sin marcar ninguna, "
                "no se quita ninguna fila.",
            )
        ],
    ),
    _accion(
        "cambiar_tipo",
        "Limpiar",
        "Cambiar el tipo",
        "Convierte los valores de una o varias columnas a otro tipo. Las "
        "filas que no se puedan convertir van a la salida de error, y las "
        "que el paso anterior apartó por esas columnas vuelven con las "
        "buenas si con el tipo nuevo ya encajan.",
        "«05/02/2026» y «05/02» (sin año vale el año en curso) pasan a la "
        "fecha «2026-02-05»; «1.234,56» y «1,234.56» al número 1234,56; "
        "«7:30» a duración, a 7,5 horas decimales o a 450 minutos. "
        "Fechas: día/mes siempre (05/02 es 5 de febrero), con guiones, "
        "puntos, año de dos cifras o mes en texto («5 feb 2026»). "
        "Números: decimal con coma o con punto, miles con el otro "
        "signo o con espacio («1 234,56»); «1.234» a secas es decimal.",
        "⇄",
        1,
        [
            _parametro("columnas", "Columnas", "columnas", ayuda="Puedes marcar varias."),
            _parametro("columna", "Columna", "columna"),
            _parametro(
                "tipo_nuevo",
                "Tipo nuevo",
                "seleccion",
                opciones=[*TIPOS, "horas_decimales", "minutos"],
                por_defecto="texto",
                ayuda="A fecha valen 05/02/2026, 05/02 (sin año, el año "
                "en curso), 2026-02-05 y 5 de febrero de 2026. A número "
                "valen 45,99, 45.99, 1.234,56, 1,234.56 y 1 234,56.",
            ),
        ],
    ),
    _accion(
        "recortar_espacios",
        "Limpiar",
        "Limpiar espacios",
        "Quita los espacios de los extremos, deja un solo espacio entre "
        "palabras, o las dos cosas, en las columnas que marques.",
        "«  Lucía  Fernández » pasa a «Lucía Fernández».",
        "✂",
        1,
        [
            _parametro(
                "columnas",
                "Columnas",
                "columnas",
                ayuda="Puedes marcar varias. Sin marcar ninguna se limpian todas.",
            ),
            _parametro(
                "columna",
                "Columna",
                "columna",
                por_defecto="todas",
                ayuda="Elige «todas» para limpiar todas las columnas.",
            ),
            _parametro(
                "modo",
                "Qué espacios limpiar",
                "seleccion",
                opciones=_opciones(
                    ("extremos", "los de los extremos"),
                    ("dobles", "los dobles entre palabras"),
                    ("ambos", "los dos"),
                ),
                por_defecto="extremos",
            ),
        ],
    ),
    _accion(
        "buscar_reemplazar",
        "Limpiar",
        "Buscar y reemplazar",
        "Cambia cada aparición de un texto por otro en una columna.",
        "Buscar «S.A.» y poner «SL»: «Acme S.A.» pasa a «Acme SL».",
        "⌕",
        1,
        [
            _parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"]),
            _parametro("buscar", "Buscar", "texto"),
            _parametro("reemplazo", "Reemplazar por", "texto", por_defecto=""),
        ],
    ),
    _accion(
        "modificar_unico_valor",
        "Limpiar",
        "Cambiar valores",
        "Cambia celdas concretas viendo la tabla: pulsa la celda que "
        "quieres corregir (o elige su columna de la lista y su fila) y "
        "escribe el valor nuevo. Puedes juntar varios cambios en el "
        "mismo paso. Cada cambio se guarda con la fila elegida y el "
        "valor que tenía al elegirla: si al ejecutar esa fila ya no "
        "existe o ya no tiene ese valor, o el valor nuevo no encaja "
        "con el tipo de la columna, el paso da un error en llano con "
        "las cifras y no cambia ni una celda, ni siquiera las de los "
        "cambios que sí encajaban. Los pasos guardados del antiguo "
        "«Modificar un único valor» siguen ejecutando igual: localizan "
        "su fila por la columna y el valor de referencia, y al "
        "editarlos ese cambio se ve ya en la lista nueva. Para cambiar "
        "el mismo texto en muchas filas sigue estando «Buscar y "
        "reemplazar».",
        "En la tabla que llega, pulsa el precio de la fila de «A-123» "
        "y pon 45,99; añade otro cambio para el nombre de otra fila.",
        "✎",
        1,
        [
            _parametro(
                "cambios",
                "Cambios",
                "cambios",
                ayuda="Pulsa una celda de la tabla de abajo para rellenar "
                "el cambio que estás editando, o elige columna y fila "
                "en las listas. La columna siempre se elige de la "
                "lista, nunca se escribe a mano.",
            ),
            _parametro(
                "columna",
                "Columna que quieres modificar",
                "columna",
                ayuda="Parámetro del antiguo «Modificar un único valor»; "
                "los cambios nuevos van en la lista de arriba.",
            ),
            _parametro(
                "columna_referencia",
                "Columna que identifica la fila",
                "columna",
                opcional=True,
                etiqueta_vacia="la misma columna que se modifica",
            ),
            _parametro("valor_referencia", "Valor que identifica la fila", "texto", por_defecto=""),
            _parametro("valor_nuevo", "Valor nuevo", "texto", por_defecto=""),
        ],
    ),
    _accion(
        "rellenar_vacios",
        "Limpiar",
        "Rellenar vacíos",
        "Rellena las celdas vacías de una o varias columnas con un valor "
        "fijo o con el valor anterior o siguiente de cada columna.",
        "El teléfono vacío se rellena con «sin teléfono».",
        "✎",
        1,
        [
            _parametro("columnas", "Columnas", "columnas", ayuda="Puedes marcar varias."),
            _parametro("columna", "Columna", "columna"),
            _parametro(
                "modo",
                "Cómo rellenar",
                "seleccion",
                opciones=_opciones(
                    ("valor_fijo", "con un valor fijo"),
                    ("anterior", "con el valor de arriba"),
                    ("siguiente", "con el valor de abajo"),
                ),
                por_defecto="valor_fijo",
            ),
            _parametro(
                "valor",
                "Valor fijo",
                "texto",
                por_defecto="",
                ayuda="Solo si rellenas con un valor fijo.",
            ),
        ],
    ),
    _accion(
        "mayusculas",
        "Limpiar",
        "Poner mayúsculas o minúsculas",
        "Pasa los textos de una o varias columnas a mayúsculas, a "
        "minúsculas o con la primera letra de cada palabra en mayúscula "
        "(las partículas «de», «la», «y»… quedan en minúscula y «S.L.» o "
        "«S.A.» se respetan).",
        "«LUCÍA DE LA CRUZ S.L.» capitalizado pasa a «Lucía de la Cruz S.L.».",
        "Aa",
        1,
        [
            _parametro(
                "columnas",
                "Columnas",
                "columnas",
                tipos_columna=["texto", "email", "url"],
                ayuda="Puedes marcar varias.",
            ),
            _parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"]),
            _parametro(
                "modo",
                "Cómo ponerlas",
                "seleccion",
                opciones=_opciones(
                    ("mayusculas", "TODO EN MAYÚSCULAS"),
                    ("minusculas", "todo en minúsculas"),
                    ("capitalizar", "Primera Letra De Cada Palabra"),
                ),
                por_defecto="mayusculas",
            ),
        ],
    ),
    _accion(
        "quitar_acentos",
        "Limpiar",
        "Quitar acentos",
        "Quita acentos y diéresis de una o varias columnas. La ñ se "
        "conserva. Úsalo para cruzar datos, no para el nombre legal.",
        "«José» pasa a «Jose» y «niño» se queda «niño».",
        "á",
        1,
        [
            _parametro(
                "columnas",
                "Columnas",
                "columnas",
                tipos_columna=["texto", "email", "url"],
                ayuda="Puedes marcar varias.",
            ),
            _parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"]),
        ],
    ),
    _accion(
        "quitar_filas_con_errores",
        "Limpiar",
        "Quitar filas con errores",
        "Descarta las filas con valores que no encajan con el tipo de su "
        "columna, en vez de mandarlas a la salida de error.",
        "La fila con el importe «NO ES UN NÚMERO» se descarta y se cuenta.",
        "⚠",
        1,
        [],
    ),
    _accion(
        "ver_filas_con_errores",
        "Limpiar",
        "Ver filas con errores",
        "Recoge las filas con errores que tú dirijas aquí y las enseña "
        "tal cual, con una columna final «motivo del error» que dice "
        "por qué apartó cada fila el paso de origen. No transforma "
        "nada: es el paso para mirar las filas apartadas y, si "
        "quieres, conectarlas a una Salida y exportarlas como "
        "cualquier tabla, con su motivo visible. Para dirigirle los "
        "errores de un paso, clic derecho sobre ese paso y «Dirigir "
        "errores a…», o arrastra su flecha hasta aquí y elige "
        "«Error». Puedes dirigir aquí los errores de varios pasos: "
        "se juntan uno debajo de otro uniendo sus columnas. Esto es "
        "una elección tuya en el lienzo: si nadie recoge los errores, "
        "todo sigue como hasta ahora, y las filas que no encajan en "
        "una salida tipada se siguen rechazando sin dejar rastro tras "
        "el aviso.",
        "El importe «NO ES UN NÚMERO» sale aquí con su motivo, listo "
        "para exportarlo y corregirlo en origen.",
        "✕",
        1,
        [],
        max_entradas=12,
    ),
    _accion(
        "comprobar_datos",
        "Limpiar",
        "Comprobar datos",
        "Comprueba que cada valor sea del tipo o del formato que "
        "eliges. Puedes definir una o más comprobaciones, cada una "
        "sobre una columna: por ejemplo el DNI en una columna y el "
        "correo en otra, o dos comprobaciones sobre la misma columna. "
        "Cada comprobación elige entre un tipo (texto, entero, número, "
        "fecha, hora o sí/no), un formato exacto de ese tipo (fecha "
        "día/mes/año como 31/12/2026, número español como 1.234,56, "
        "texto en mayúsculas, hora con segundos como 09:30:05 o true "
        "o false), un documento con su forma visible (DNI: 8 cifras y "
        "letra de control, como 12345678Z; correo: nombre@dominio.es; "
        "teléfono español: 9 cifras empezando por 6, 7, 8 o 9, como "
        "612 345 678; teléfono: con prefijo de país, como "
        "+34 612 345 678) o tu propio formato libre, escrito como "
        "expresión regular (por ejemplo \\d{5} para cinco cifras; la "
        "guía completa está en Ajustes y ayuda). Las opciones cambian "
        "según el tipo de la columna elegida en cada comprobación: a "
        "un número no se le pide forma de correo y a un texto no se le "
        "piden decimales. Nunca borra nada: marca cada comprobación "
        "en su columna nueva o manda a la salida de error las filas "
        "que no pasen alguna, con el motivo de cada una. Una celda "
        "vacía no es un error: al marcar queda vacía y al mandar a "
        "error no aparta la fila por esa comprobación. Se comprueba "
        "la forma y el control, sin consultar ningún registro oficial.",
        "El DNI «12345678Z» es válido y «12345678A» queda marcado como "
        "no, y a la vez el correo de otra columna se comprueba en su "
        "propia marca.",
        "✓",
        1,
        [
            _parametro(
                "comprobaciones",
                "Comprobaciones (una o más, cada una en su columna)",
                "comprobaciones_datos",
                opciones=_opciones(
                    ("texto", "texto (cualquier texto)"),
                    (
                        "texto_mayusculas",
                        "texto en mayúsculas (todo, como «SEVILLA»)",
                    ),
                    (
                        "texto_minusculas",
                        "texto en minúsculas (todo, como «sevilla»)",
                    ),
                    (
                        "texto_titulo",
                        "texto con mayúscula inicial (cada palabra, como «Sevilla Norte»)",
                    ),
                    ("entero", "entero (sin decimales, como 1234)"),
                    ("numero", "número (con decimales, como 1.234,56)"),
                    (
                        "numero_es",
                        "número español (exacto, como 1.234,56)",
                    ),
                    (
                        "numero_en",
                        "número inglés (exacto, como 1,234.56)",
                    ),
                    ("porcentaje", "porcentaje (como 12,5 %)"),
                    (
                        "numero_porcentaje",
                        "porcentaje con signo % (exacto, como 28,5 %)",
                    ),
                    (
                        "numero_moneda",
                        "moneda en euros (exacta, como 1.234,56 €)",
                    ),
                    ("fecha", "fecha (como 31/12/2026)"),
                    (
                        "fecha_dd_mm_aaaa",
                        "fecha día/mes/año (exacta, como 31/12/2026)",
                    ),
                    (
                        "fecha_aaaa_mm_dd",
                        "fecha año-mes-día ISO (exacta, como 2026-12-31)",
                    ),
                    ("fecha_hora", "fecha y hora (como 31/12/2026 09:30)"),
                    (
                        "fecha_con_hora",
                        "fecha y hora día/mes/año (exacta, como 31/12/2026 09:30)",
                    ),
                    ("hora", "hora (como 09:30)"),
                    (
                        "hora_hh_mm",
                        "hora con dos cifras (exacta, como 09:30)",
                    ),
                    (
                        "hora_hh_mm_ss",
                        "hora con segundos (exacta, como 09:30:05)",
                    ),
                    ("duracion", "duración (horas:minutos, como 02:30)"),
                    ("si_no", "sí o no (como sí)"),
                    (
                        "bool_si_no",
                        "sí o no (solo esas dos palabras, como «sí»)",
                    ),
                    (
                        "bool_true_false",
                        "true o false (solo esas dos palabras, como «true»)",
                    ),
                    ("bool_1_0", "1 o 0 (solo esas dos cifras, como «1»)"),
                    ("dni", "DNI (8 cifras y letra, como 12345678Z)"),
                    ("nif", "NIF (DNI o de empresa, como 12345678Z)"),
                    ("nie", "NIE (X, Y o Z, 7 cifras y letra, como X1234567L)"),
                    ("cif", "CIF de empresa (letra, 7 cifras y control, como B12345678)"),
                    ("iban", "IBAN (como ES91 2100 0418 4502 0005 1332)"),
                    ("correo", "correo (nombre@dominio.es)"),
                    ("telefono", "teléfono (con prefijo de país, como +34 612 345 678)"),
                    (
                        "telefono_es",
                        "teléfono español (9 cifras desde 6, 7, 8 o 9, como 612 345 678)",
                    ),
                    ("codigo_postal", "código postal (5 cifras, como 41001)"),
                    ("matricula", "matrícula española (4 cifras y 3 letras, como 1234BCD)"),
                    ("ean13", "código de barras EAN-13 (13 cifras con control)"),
                    ("isbn13", "ISBN-13 de libro (978 o 979 y 10 cifras más)"),
                    ("uuid", "UUID (como 123e4567-e89b-12d3-a456-426614174000)"),
                    ("url", "dirección web (https://ejemplo.es)"),
                    ("ip", "dirección IP (como 192.168.0.15)"),
                    (
                        "formato_libre",
                        "formato libre (tu propio patrón, escrito como "
                        "expresión regular: \\d es una cifra y {5} "
                        "repite cinco veces, como \\d{5} para «41001»)",
                    ),
                ),
                ayuda="Añade una comprobación por cada dato que quieras "
                "juzgar: columna y qué debe ser cada valor. Las opciones "
                "se ajustan al tipo de la columna de cada comprobación y "
                "cada una enseña la forma que se exige, con un ejemplo. "
                "El formato libre se escribe como expresión regular "
                "(\\d{5} son cinco cifras); en Ajustes y ayuda tienes "
                "la guía completa de cómo se anota un formato.",
            ),
            _parametro(
                "modo",
                "Qué hacer con los que no valen",
                "seleccion",
                opciones=_opciones(
                    ("marcar", "marcarlos en una columna nueva por comprobación"),
                    ("error", "mandarlos a la salida de error"),
                ),
                por_defecto="marcar",
            ),
        ],
    ),
    _accion(
        "comprobar_calidad",
        "Limpiar",
        "Comprobar calidad",
        "Comprueba que los datos sirvan para tu trabajo con reglas de "
        "negocio que tú defines: varias reglas a la vez, cada una en su "
        "columna, y las opciones cambian según el tipo de la columna. "
        "Obligatoria, rango, valores permitidos, patrón, "
        "longitud, decimales, que no se repita, signo, comparada con "
        "otra columna (la fecha de fin no antes que la de inicio, el "
        "importe no mayor que el presupuesto) u obligatoria solo cuando "
        "otra columna vale algo (si el estado es «pagada», la fecha de "
        "pago no puede faltar). Cada regla puede apartar la fila o solo "
        "avisar. Nunca borra en silencio: "
        "las filas buenas siguen y las que incumplen van a la salida de "
        "error con el motivo de cada regla, o quedan marcadas con su "
        "motivo en una columna nueva. Una celda vacía solo incumple la "
        "regla de obligatoria; las demás no la juzgan.",
        "El importe está entre 0 y 10.000, el estado es «pendiente» o "
        "«pagada» y la fecha de pago viene si el estado es «pagada»: "
        "lo que no, a la salida de error con su motivo.",
        "☑",
        1,
        [
            _parametro(
                "reglas_calidad",
                "Reglas de calidad",
                "reglas_calidad",
                ayuda="Una regla por fila: columna, qué debe cumplir y, "
                "cuando toca, el valor. En la lista de valores sepáralos "
                "con «;».",
            ),
            _parametro(
                "modo",
                "Qué hacer con las filas que incumplen",
                "seleccion",
                opciones=_opciones(
                    ("error", "mandarlas a la salida de error con su motivo"),
                    ("marcar", "marcarlas con su motivo en una columna nueva"),
                ),
                por_defecto="error",
            ),
            _parametro(
                "nueva_columna",
                "Nombre de la columna de motivo",
                "texto",
                por_defecto="",
                ayuda="Solo al marcar. Vacío: «motivo de calidad».",
            ),
        ],
    ),
    # --- Unir tablas (6) ---
    _accion(
        "unir_tablas",
        "Unir tablas",
        "Unir dos tablas",
        "Sirve para completar una tabla con datos que ya tienes en otra, "
        "sin teclearlos ni copiarlos a mano fila a fila. Ejemplo de una "
        "pyme: tu tabla de pedidos tiene pedido, cliente e importe —sabes "
        "cuánto es cada pedido, pero no cómo se llama el cliente ni su "
        "teléfono— y tu tabla de clientes tiene cliente, nombre y "
        "teléfono. Como cada pedido comparte una clave con tu tabla de "
        "clientes, el cliente (los mismos clientes, pedidos o fechas), "
        "la unión busca el cliente "
        "de cada pedido en la tabla de clientes y le añade su nombre y "
        "su teléfono a esa fila; si un teléfono cambia, lo cambias una "
        "vez en clientes y sale bien en todos sus pedidos. Es la unión "
        "que en SQL se llama JOIN, pero no necesitas saber SQL: solo "
        "decir qué columna coincide en las dos tablas y qué columnas de "
        "la otra quieres traer. Si un pedido no empareja con ningún "
        "cliente, depende de «Qué filas se quedan»: con «todas las de la "
        "principal» (la de partida) el pedido se queda y el nombre y el "
        "teléfono salen vacíos, para que veas que ese cliente falta en "
        "tu lista; con «solo las que coinciden en las dos» ese pedido no "
        "sale; con «todas las de las dos» se quedan también los clientes "
        "sin pedidos, con el pedido y el importe vacíos; y las opciones "
        "«solo las… sin coincidencia» dejan justo las filas que no "
        "emparejan, para cazarlas. Junta dos tablas por una o "
        "varias condiciones entre columnas: a cada fila de la principal "
        "le añade solo las columnas de la otra tabla que marques "
        "(puedes no marcar ninguna: el resultado es la principal con "
        "las filas emparejadas según la clave y el tipo de unión, sin "
        "columnas añadidas) de las filas "
        "que cumplan todas las condiciones, por ejemplo que la zona sea "
        "igual, el precio sea menor o igual que el presupuesto y las "
        "habitaciones sean mayor o igual que las pedidas. Cada pareja "
        "que cumple crea una fila. Los valores vacíos nunca emparejan. "
        "No sirve para juntar dos tablas totalmente distintas poniendo "
        "sus filas una debajo de otra: para eso está «Apilar tablas». "
        "En modo conciliar "
        "empareja uno a uno importes iguales, con el signo contrario o "
        "con el mismo signo según cómo vengan en cada tabla (o según un "
        "valor de la principal, por ejemplo «emitida» frente a "
        "«recibida»), con tolerancia de días y de céntimos, y añade la "
        "columna «está en». "
        "Si eliges una columna de grupo (por ejemplo el cliente), cada "
        "valor se concilia por separado y un importe nunca se cruza con "
        "otro grupo. "
        "Con «un cobro puede pagar varias facturas» el importe se "
        "reparte: una fila por asignación, con el estado del cobro, lo "
        "asignado y lo pendiente, también si el pago es parcial.",
        "Pedidos (pedido, cliente, importe) completados con el nombre y "
        "el teléfono de clientes (cliente, nombre, teléfono), uniendo "
        "por el cliente que comparten; o el banco contra la "
        "contabilidad en modo conciliar.",
        "⇋",
        2,
        [
            _parametro(
                "claves",
                "Condiciones que deben cumplirse todas",
                "claves",
                ayuda="Cada condición compara una columna de esta tabla "
                "con una de la otra: es igual a, es menor o igual que, "
                "es mayor o igual que, contiene… Deben cumplirse todas. "
                "Por ejemplo, para cruzar cartera y demanda: zona es "
                "igual a zona, precio es menor o igual que presupuesto "
                "y habitaciones es mayor o igual que habitaciones "
                "pedidas. Los valores vacíos nunca emparejan.",
            ),
            _parametro("clave_principal", "Clave en la tabla principal", "columna"),
            _parametro("clave_secundaria", "Clave en la otra tabla", "columna"),
            _parametro(
                "columnas_secundaria_a_anadir",
                "Columnas de la otra tabla que se añaden a la principal",
                "columnas",
                opcional=True,
                ayuda="Marca solo las que quieres añadir; las que no "
                "marques no salen. Si una marcada se llama igual que una "
                "de la principal, se añade con sufijo, por ejemplo "
                "«nombre (2)», para no pisarla. La columna de la otra "
                "tabla que compares por igualdad no se duplica aunque "
                "la marques: ya está representada por la columna de la "
                "principal con la que se compara. En modo conciliar no "
                "aplica: conciliar trae sus columnas como siempre.",
            ),
            _parametro(
                "modo",
                "Qué filas se quedan",
                "seleccion",
                opciones=_opciones(
                    ("conservar_todas_principal", "todas las de la principal"),
                    ("conservar_todas_secundaria", "todas las de la secundaria"),
                    ("conservar_todas_ambas", "todas las de las dos"),
                    ("solo_coinciden", "solo las que coinciden en las dos"),
                    (
                        "solo_sin_coincidencia_principal",
                        "solo las de la principal sin coincidencia",
                    ),
                    (
                        "solo_sin_coincidencia_secundaria",
                        "solo las de la secundaria sin coincidencia",
                    ),
                    ("conciliar", "conciliar (uno a uno por importe)"),
                ),
                por_defecto="conservar_todas_principal",
                ayuda="Qué pasa con las filas que no emparejan. Ejemplo: "
                "un pedido cuyo cliente no está en tu tabla de clientes. "
                "Con «todas las de la principal» el pedido se queda y el "
                "nombre y el teléfono salen vacíos; con «solo las que "
                "coinciden en las dos» ese pedido no sale; con «todas las "
                "de las dos» se quedan también los clientes sin pedidos. "
                "Las opciones «solo las… sin coincidencia» dejan justo "
                "las que no emparejan, para cazarlas.",
            ),
            _parametro(
                "conciliar",
                "Modo conciliar",
                "si_no",
                por_defecto=False,
                ayuda="Empareja por importe. Sin reparto, uno a uno: un "
                "cobro que paga varias facturas queda fuera.",
            ),
            _parametro(
                "reparto",
                "Un cobro puede pagar varias facturas y una factura "
                "puede pagarse en partes (conciliar)",
                "si_no",
                por_defecto=False,
                ayuda="Reparte el importe entre varias filas: un cobro "
                "de 620,00 puede pagar dos facturas de 500,00 y 120,00, "
                "y un cobro de 400,00 deja una factura de 500,00 pagada "
                "en parte, con 100,00 pendientes. Sale una fila por "
                "asignación, con «estado del cobro», «importe asignado» "
                "e «importe pendiente». Primero cuadran las parejas "
                "exactas y después se reparte por orden de fecha; si "
                "había varias formas de repartir, el aviso lo dice.",
            ),
            _parametro(
                "signo_importes",
                "Cómo vienen los importes (conciliar)",
                "seleccion",
                opciones=_opciones(
                    (
                        "contrario",
                        "con el signo contrario en la otra tabla (factura 500,00 y banco -500,00)",
                    ),
                    (
                        "mismo",
                        "con el mismo signo en las dos tablas (factura 500,00 y banco 500,00)",
                    ),
                    (
                        "segun_valor",
                        "según un valor de la principal (emitidas y recibidas en la misma tabla)",
                    ),
                ),
                por_defecto="contrario",
                ayuda="Cómo se comparan los importes. Banco contra "
                "contabilidad suele venir con el signo contrario; si en "
                "las dos tablas un cobro es positivo, elige el mismo "
                "signo. Si la principal mezcla facturas emitidas y "
                "recibidas con el total siempre positivo, elige según "
                "un valor y di qué valor va con el signo cambiado: no "
                "hacen falta columnas de signo ni calculadora.",
            ),
            _parametro(
                "columna_signo_principal",
                "Columna que dice el tipo (conciliar)",
                "columna",
                opcional=True,
                ayuda="Solo con «según un valor»: la columna de la "
                "principal que distingue, por ejemplo «tipo».",
            ),
            _parametro(
                "valor_signo_cambiado",
                "Valor que va con el signo cambiado (conciliar)",
                "texto",
                por_defecto="",
                ayuda="Solo con «según un valor»: el valor de esa "
                "columna cuyos importes se comparan con el signo "
                "cambiado, por ejemplo «emitida» (su total positivo "
                "cuadra con el cobro positivo del banco). Varios "
                "valores, separados por comas.",
            ),
            _parametro(
                "columna_importe_principal",
                "Importe en la principal (conciliar)",
                "columna",
            ),
            _parametro(
                "columna_importe_secundaria",
                "Importe en la secundaria (conciliar)",
                "columna",
            ),
            _parametro(
                "columna_fecha_principal",
                "Fecha en la principal (conciliar)",
                "columna",
            ),
            _parametro(
                "columna_fecha_secundaria",
                "Fecha en la secundaria (conciliar)",
                "columna",
            ),
            _parametro(
                "columna_grupo_principal",
                "Conciliar por separado para cada valor de… (principal)",
                "columna",
                opcional=True,
                ayuda="Opcional. Por ejemplo el cliente: cada cliente se "
                "concilia por separado y un importe de un cliente nunca "
                "se cruza con otro. Vacío: todas las filas juntas. Si lo "
                "eliges aquí, elige también la columna equivalente en la "
                "otra tabla.",
            ),
            _parametro(
                "columna_grupo_secundaria",
                "…y en la otra tabla (conciliar)",
                "columna",
                opcional=True,
                ayuda="La columna equivalente en la otra tabla, por "
                "ejemplo el cliente en el extracto del banco.",
            ),
            _parametro(
                "tolerancia_dias",
                "Tolerancia de días (conciliar)",
                "numero",
                por_defecto=0,
            ),
            _parametro(
                "tolerancia_centimos",
                "Tolerancia de céntimos (conciliar)",
                "numero",
                por_defecto=0,
            ),
            _parametro(
                "etiqueta_principal",
                "Etiqueta «está en» solo principal",
                "texto",
                por_defecto="principal",
            ),
            _parametro(
                "etiqueta_secundaria",
                "Etiqueta «está en» solo secundaria",
                "texto",
                por_defecto="secundaria",
            ),
            _parametro(
                "etiqueta_ambas",
                "Etiqueta «está en» en las dos",
                "texto",
                por_defecto="las dos",
            ),
        ],
    ),
    _accion(
        "buscar_en_otra",
        "Unir tablas",
        "Buscar en otra tabla",
        "Busca cada fila en otra tabla por una clave y trae las columnas "
        "que elijas de la primera fila que coincida, como BUSCARV: no "
        "multiplica filas.",
        "Traer el teléfono del cliente a cada pedido.",
        "⌕",
        2,
        [
            _parametro("clave_principal", "Clave en la tabla principal", "columna"),
            _parametro("clave_secundaria", "Clave en la otra tabla", "columna"),
            _parametro("columnas_a_traer", "Columnas a traer", "columnas"),
            _parametro(
                "si_no_encuentra",
                "Si no encuentra",
                "seleccion",
                opciones=_opciones(
                    ("vacio", "dejar vacío"),
                    ("cero", "poner 0 en las columnas de número"),
                    ("error", "mandar la fila a la salida de error"),
                ),
                por_defecto="vacio",
            ),
        ],
    ),
    _accion(
        "buscar_parecidos",
        "Unir tablas",
        "Buscar parecidos en otra tabla",
        "Propone la pareja más parecida de cada nombre o texto en la "
        "otra tabla, aunque venga con acentos, mayúsculas, abreviaturas "
        "o alguna letra cambiada: añade el candidato propuesto, su "
        "parecido en % y un estado («seguro», «revisar» o «sin "
        "pareja»). Nunca fusiona ni asigna en silencio: las columnas a "
        "traer solo se rellenan cuando el estado es «seguro»; si hay "
        "otro candidato casi igual de parecido, sale también para que "
        "decidas tú y las columnas traídas quedan vacías.",
        "Cruzar «J. GARCÍA LÓPEZ» del banco con «Juan García López» de clientes.",
        "≈",
        2,
        [
            _parametro(
                "columna_principal",
                "Nombre o texto en la tabla principal",
                "columna",
                tipos_columna=["texto", "email", "url"],
                ayuda="Por ejemplo el nombre tal como viene en el banco.",
            ),
            _parametro(
                "columna_secundaria",
                "Nombre o texto en la otra tabla",
                "columna",
                tipos_columna=["texto", "email", "url"],
                ayuda="Por ejemplo el nombre en tu tabla de clientes.",
            ),
            _parametro(
                "columnas_a_traer",
                "Columnas a traer solo si es seguro",
                "columnas",
                opcional=True,
                ayuda="Opcional. Solo se rellenan con estado «seguro»; "
                "en «revisar» y «sin pareja» quedan vacías para que "
                "nadie dé por buena una pareja dudosa.",
            ),
            _parametro(
                "umbral",
                "Parecido mínimo para proponer (%)",
                "numero",
                por_defecto=85,
                ayuda="85 es un buen punto de partida. Súbelo si "
                "propone parejas que no son; bájalo si se le escapan "
                "nombres muy abreviados. «Seguro» exige además 90 % o "
                "más y que ningún otro candidato quede cerca del mejor "
                "(a menos de 5 puntos, o por encima del 90 % a 10 "
                "puntos o menos).",
            ),
        ],
    ),
    _accion(
        "valor_vigente_fecha",
        "Unir tablas",
        "Valor vigente en la fecha",
        "Trae de la otra tabla el valor que valía en la fecha de "
        "cada fila: por ejemplo, el precio que tenía un producto el "
        "día de cada pedido, aunque el precio cambiara a mitad de "
        "mes. Conecta primero la tabla de los hechos (pedidos, con "
        "su fecha y su clave) y después la de los valores con su "
        "vigencia: desde cuándo vale cada uno y, si la tienes, hasta "
        "cuándo (la salida de «Histórico de cambios» encaja tal "
        "cual, con su «válido desde» y su «válido hasta»). Sin fecha "
        "de fin, vale el último cambio anterior o del mismo día. "
        "Añade las columnas que elijas, «valor vigente desde» y un "
        "«estado vigencia» en llano. Si en esa fecha no valía "
        "ninguno, las columnas traídas quedan vacías y el aviso lo "
        "cuenta; si dos valores distintos valían a la vez, es un "
        "conflicto y no se elige ninguno en silencio. Puedes poner "
        "una antigüedad máxima: un valor que empezó a valer hace "
        "más días de los que digas no se trae, por si es un dato "
        "viejo que ya no debería aplicar.",
        "Cada pedido con el precio que valía el día del pedido.",
        "⧗",
        2,
        [
            _parametro(
                "claves_principal",
                "Clave en la tabla principal",
                "columnas",
                ayuda="Lo que identifica a cada uno en los hechos, "
                "por ejemplo el código de producto del pedido. "
                "Marca las mismas, en el mismo orden, en las dos "
                "tablas.",
            ),
            _parametro(
                "fecha_principal",
                "Fecha de cada fila",
                "columna",
                tipos_columna=["fecha", "fecha_hora"],
                ayuda="La fecha en la que quieres saber qué valía: "
                "por ejemplo la fecha del pedido.",
            ),
            _parametro(
                "claves_secundaria",
                "Clave en la tabla de vigencias",
                "columnas",
                ayuda="La misma clave en la otra tabla, en el mismo orden que en la principal.",
            ),
            _parametro(
                "vigencia_desde_secundaria",
                "Desde cuándo vale cada valor",
                "columna",
                tipos_columna=["fecha", "fecha_hora"],
                ayuda="Por ejemplo «válido desde» del histórico, o "
                "la fecha en la que cambió el precio.",
            ),
            _parametro(
                "vigencia_hasta_secundaria",
                "Hasta cuándo vale (si la tienes)",
                "columna",
                tipos_columna=["fecha", "fecha_hora"],
                opcional=True,
                etiqueta_vacia="Sin fecha de fin: vale hasta el siguiente cambio",
                ayuda="Opcional. Si la marcas, un valor solo vale "
                "entre su desde y su hasta (vacío = sigue "
                "vigente), como «válido hasta» del histórico. Si "
                "no la marcas, vale el último cambio anterior o "
                "del mismo día.",
            ),
            _parametro(
                "columnas_a_traer",
                "Columnas a traer",
                "columnas",
                ayuda="Lo que quieres traer del valor vigente, por ejemplo el precio o la tarifa.",
            ),
            _parametro(
                "antiguedad_maxima_dias",
                "Antigüedad máxima en días (opcional)",
                "numero",
                opcional=True,
                ayuda="Opcional. Vacío = sin límite. Si escribes "
                "90, un valor que empezó a valer más de 90 días "
                "antes de la fecha de la fila no se trae y el "
                "aviso lo cuenta como demasiado antiguo.",
            ),
        ],
    ),
    _accion(
        "filas_sin_pareja",
        "Unir tablas",
        "Filas sin pareja en la otra tabla",
        "Se queda solo con las filas que no tienen pareja en la otra "
        "tabla según las condiciones que elijas (por ejemplo, los "
        "clientes que no han pagado este mes o las facturas sin cobro "
        "en el banco). Es el «lo esperado que falta»: conecta primero "
        "la tabla de lo que esperas y después la de lo que ha llegado, "
        "y salen solo los que faltan, con sus columnas tal cual. Una "
        "clave vacía nunca tiene pareja, así que esas filas salen "
        "también y el aviso lo dice. Los espacios al principio y al "
        "final de la clave no cuentan; las mayúsculas sí.",
        "Clientes sin pago este mes, o pedidos sin factura.",
        "∅",
        2,
        [
            _parametro(
                "claves",
                "Condiciones para tener pareja (deben cumplirse todas)",
                "claves",
                ayuda="Una fila tiene pareja si alguna fila de la otra "
                "tabla cumple todas las condiciones con ella. Por "
                "ejemplo, cliente es igual a cliente y mes es igual a "
                "mes. Los valores vacíos nunca emparejan.",
            ),
            _parametro("clave_principal", "Clave en la tabla principal", "columna"),
            _parametro("clave_secundaria", "Clave en la otra tabla", "columna"),
            _parametro(
                "lado",
                "Qué filas quieres ver",
                "seleccion",
                opciones=_opciones(
                    (
                        "principal",
                        "las de la principal sin pareja en la otra tabla",
                    ),
                    (
                        "secundaria",
                        "las de la otra tabla sin pareja en la principal",
                    ),
                ),
                por_defecto="principal",
                ayuda="La principal es la primera tabla conectada. "
                "Para «lo esperado que falta», conecta primero lo "
                "esperado (clientes, o las combinaciones esperadas) y "
                "después lo que ha llegado (pagos).",
            ),
        ],
    ),
    _accion(
        "generar_esperadas",
        "Unir tablas",
        "Generar combinaciones esperadas",
        "Combina cada valor distinto de la primera tabla con cada "
        "valor distinto de la segunda: por ejemplo, cada cliente con "
        "cada mes, para saber qué pagos deberían llegar. Después "
        "cruza el resultado con lo que ha llegado usando «Filas sin "
        "pareja en la otra tabla» y salen los que faltan. Los valores "
        "repetidos cuentan una sola vez y las filas con la columna "
        "elegida vacía no generan combinación.",
        "Cada cliente × cada mes del trimestre, para ver quién no ha pagado qué mes.",
        "▦",
        2,
        [
            _parametro(
                "columnas_principal",
                "Columnas de la primera tabla",
                "columnas",
                ayuda="Por ejemplo el cliente. Cada combinación "
                "distinta de estas columnas entra una sola vez.",
            ),
            _parametro(
                "columnas_secundaria",
                "Columnas de la segunda tabla",
                "columnas",
                ayuda="Por ejemplo el mes. Se combina cada valor de "
                "la primera tabla con cada valor de esta.",
            ),
        ],
    ),
    _accion(
        "apilar",
        "Unir tablas",
        "Apilar tablas",
        "Pone las filas de dos o más tablas una debajo de otra, uniendo "
        "las columnas de todas: lo que una tabla no tenga queda vacío. "
        "Puede añadir una columna de origen que diga de qué tabla viene "
        "cada fila. Si la misma limpieza se repite por fuente (los leads "
        "de cada portal, por ejemplo), apila primero con columna de "
        "origen y limpia una sola vez sobre la tabla junta.",
        "Las ventas de enero, febrero y marzo en una sola tabla; o los "
        "leads de tres portales con su origen.",
        "☰",
        2,
        [
            _parametro(
                "columna_origen",
                "Añadir columna de origen",
                "si_no",
                por_defecto=False,
                ayuda="Dice de qué tabla viene cada fila.",
            ),
            _parametro(
                "origenes",
                "Nombres de origen",
                "origenes",
                ayuda="Un nombre por tabla, en orden: enero, febrero…",
            ),
            _parametro(
                "nombre_columna_origen",
                "Nombre de la columna de origen",
                "texto",
                por_defecto="origen",
            ),
        ],
        max_entradas=12,
    ),
    _accion(
        "mapear",
        "Unir tablas",
        "Volcar en otra tabla",
        "Vuelca una tabla en otra: la tabla de destino (segunda "
        "entrada) conserva sus filas tal cual y recibe debajo las "
        "filas volcadas de la tabla de origen (primera entrada), "
        "colocadas en las columnas de destino según el mapeo de "
        "columnas de este paso: eliges de qué columna de origen "
        "sale cada columna de destino (o un valor fijo, o vacío). "
        "El mapeo es una función dentro de este paso, no un paso "
        "«mapear» suelto. Las "
        "columnas de origen que no especifiques se descartan y no "
        "salen; las de destino sin asignación quedan vacías en las "
        "filas importadas. El formato que manda es el de destino, con "
        "sus columnas y sus tipos: una fila importada cuyo valor no "
        "encaje en el tipo de destino no pasa, va apartada y, al "
        "conectar a Salida o al ejecutar, el aviso pequeño ofrece "
        "Deshacer u Omitir; tras Omitir o cerrarse el aviso no queda "
        "rastro de ella en la salida. El resultado es la tabla de "
        "destino con sus filas más las volcadas. No confundir con "
        "«Unir dos tablas», que es el JOIN de SQL: añade valores de "
        "otra tabla que comparte clave con la principal.",
        "Pedidos nuevos volcados debajo de la tabla de pedidos de "
        "siempre, descartando las columnas que no se especifican.",
        "→",
        2,
        [
            _parametro(
                "asignaciones",
                "Mapeo de columnas: dónde va cada columna en las filas volcadas",
                "asignaciones",
                ayuda="Por cada columna de destino: de qué columna de "
                "origen sale en las filas importadas, un valor fijo o "
                "vacío. Las columnas de origen que no especifiques se "
                "descartan y las de destino sin asignación quedan "
                "vacías en las filas importadas. Las filas que ya "
                "tenía la tabla de destino se conservan tal cual.",
            )
        ],
    ),
    # --- Operaciones: Crear columnas (11) ---
    _accion(
        "calculadora",
        "Operaciones",
        "Calculadora",
        "Crea una columna nueva calculada con otras columnas entre "
        "corchetes. Admite + - * / % **, paréntesis y abs(…) para quitar "
        "el signo.",
        "«[importe] * 1.21» crea el importe con IVA; «abs([importe])» le quita el signo.",
        "ƒx",
        1,
        [
            _parametro(
                "nombre_nueva", "Nombre de la columna nueva", "texto", por_defecto="resultado"
            ),
            _parametro(
                "expresion",
                "Expresión",
                "texto",
                ayuda="Columnas entre corchetes: [importe] * 1.21. "
                "Admite + - * / % **, paréntesis y abs(…).",
            ),
        ],
    ),
    _accion(
        "columna_segun_condicion",
        "Operaciones",
        "Columna según condición",
        "Crea una columna nueva con reglas «si… entonces…»: se aplica la "
        "primera regla que se cumple y, si ninguna se cumple, el valor por "
        "defecto. Cada regla compara contra un valor escrito, otra "
        "columna, hoy o vacío.",
        "«vencida» si el vencimiento es antes de hoy, «por vencer» si es "
        "esta semana y «al día» en caso contrario.",
        "SI",
        1,
        [
            _parametro("nueva_columna", "Nombre de la columna nueva", "texto"),
            _parametro(
                "reglas",
                "Reglas",
                "reglas",
                ayuda="En orden: si la columna cumple la condición, el "
                "resultado. Manda la primera que se cumple.",
            ),
            _parametro(
                "valor_defecto",
                "Si ninguna regla se cumple",
                "texto",
                por_defecto="",
                ayuda="Vacío: la celda queda vacía.",
            ),
        ],
    ),
    _accion(
        "columna_valor_fijo",
        "Operaciones",
        "Añadir columna con valor fijo",
        "Añade una columna nueva con el mismo valor en todas las filas, "
        "como texto, número, fecha o sí/no. En una fecha puedes escribir "
        "«hoy».",
        "Añadir «mes» igual a «enero» antes de apilar los doce meses.",
        "＋",
        1,
        [
            _parametro("nueva_columna", "Nombre de la columna nueva", "texto"),
            _parametro("valor", "Valor fijo", "texto", por_defecto=""),
            _parametro(
                "tipo",
                "Tipo del valor",
                "seleccion",
                opciones=_opciones(
                    ("texto", "texto"),
                    ("numero", "número"),
                    ("fecha", "fecha"),
                    ("si_no", "sí o no"),
                ),
                por_defecto="texto",
            ),
        ],
    ),
    _accion(
        "unir_columnas",
        "Operaciones",
        "Unir columnas",
        "Junta dos o más columnas en una nueva, con un separador entre "
        "medias. Las originales se quedan.",
        "«Ana» + « » + «Torres» crea «nombre completo».",
        "A+B",
        1,
        [
            _parametro("columnas", "Columnas a unir", "columnas", ayuda="Dos o más, en orden."),
            _parametro("separador", "Separador", "texto", por_defecto=" "),
            _parametro(
                "ignorar_vacios",
                "Ignorar las celdas vacías",
                "si_no",
                por_defecto=False,
                ayuda="Si no, una celda vacía deja su hueco con el separador.",
            ),
            _parametro("nueva_columna", "Columna nueva", "texto", por_defecto="unidas"),
        ],
    ),
    _accion(
        "dividir_columna",
        "Operaciones",
        "Dividir una columna",
        "Parte una columna por un separador en dos columnas nuevas. La columna original se queda.",
        "«Ana Torres» por un espacio se parte en «Ana» y «Torres».",
        "A|B",
        1,
        [
            _parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"]),
            _parametro("separador", "Separador", "texto", por_defecto=" "),
            _parametro("nueva_columna_1", "Primera columna nueva", "texto", por_defecto="parte_1"),
            _parametro("nueva_columna_2", "Segunda columna nueva", "texto", por_defecto="parte_2"),
        ],
    ),
    _accion(
        "parte_texto",
        "Operaciones",
        "Quedarse con una parte del texto",
        "Crea una columna nueva con una parte de un texto: lo de antes o "
        "después de un separador, las primeras o últimas letras, o lo que "
        "hay entre dos separadores. Si el separador no aparece, la celda "
        "queda vacía y se avisa de cuántas; no es un error.",
        "De «F-2026/001» quedarse con la serie «F» (antes de «-»), o del "
        "correo quedarse con el dominio (después de «@»).",
        "✂",
        1,
        [
            _parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"]),
            _parametro(
                "modo",
                "Qué parte",
                "seleccion",
                opciones=_opciones(
                    ("antes_de", "lo de antes de un separador"),
                    ("despues_de", "lo de después de un separador"),
                    ("primeros", "las primeras letras"),
                    ("ultimos", "las últimas letras"),
                    ("entre", "lo que hay entre dos separadores"),
                ),
                por_defecto="antes_de",
            ),
            _parametro("separador", "Separador", "texto", por_defecto=""),
            _parametro(
                "separador2",
                "Segundo separador",
                "texto",
                por_defecto="",
                ayuda="Solo para «entre dos separadores».",
            ),
            _parametro(
                "cantidad",
                "Cuántas letras",
                "numero",
                por_defecto=1,
                ayuda="Solo para las primeras o últimas letras.",
            ),
            _parametro(
                "nueva_columna",
                "Nombre de la columna nueva",
                "texto",
                por_defecto="",
                ayuda="Vacío: «parte de <columna>».",
            ),
        ],
    ),
    _accion(
        "sacar_parte_fecha",
        "Operaciones",
        "Sacar parte de la fecha",
        "Crea una columna nueva con el año, el mes, el día, el trimestre, "
        "el mes y año o el trimestre y año de una fecha. La fecha "
        "original se queda tal cual.",
        "Del vencimiento «2026-02-05» sacar el trimestre para el modelo 303.",
        "🗓",
        1,
        [
            _parametro(
                "columna", "Columna de fecha", "columna", tipos_columna=["fecha", "fecha_hora"]
            ),
            _parametro(
                "parte",
                "Qué parte sacar",
                "seleccion",
                opciones=_opciones(
                    ("anno", "el año"),
                    ("mes", "el mes"),
                    ("dia", "el día"),
                    ("trimestre", "el trimestre"),
                    ("mes_anno", "el mes y el año"),
                    ("trimestre_anno", "el trimestre y el año"),
                ),
                por_defecto="anno",
            ),
            _parametro(
                "nueva_columna",
                "Nombre de la columna nueva",
                "texto",
                por_defecto="",
                ayuda="Vacío: «año de <columna>», «mes de <columna>»…",
            ),
        ],
    ),
    _accion(
        "calcular_fechas",
        "Operaciones",
        "Calcular con fechas",
        "Crea una columna nueva sumando o restando días a una fecha, con "
        "los días entre dos fechas, los días desde una fecha hasta hoy o "
        "el último día del mes. Una fecha que no vale va a la salida de "
        "error con el motivo; una vacía queda vacía.",
        "La fecha de vencimiento es la de la factura más 30 días; los "
        "días hasta hoy dicen cuánto lleva vencida.",
        "📅",
        1,
        [
            _parametro(
                "columna", "Columna de fecha", "columna", tipos_columna=["fecha", "fecha_hora"]
            ),
            _parametro(
                "operacion",
                "Qué calcular",
                "seleccion",
                opciones=_opciones(
                    ("sumar_dias", "sumar días"),
                    ("restar_dias", "restar días"),
                    ("dias_entre", "días entre dos fechas"),
                    ("dias_hasta_hoy", "días desde la fecha hasta hoy"),
                    ("fin_de_mes", "último día del mes"),
                ),
                por_defecto="sumar_dias",
            ),
            _parametro(
                "cantidad",
                "Cuántos días",
                "numero",
                por_defecto=30,
                ayuda="Solo para sumar o restar días.",
            ),
            _parametro(
                "columna_hasta",
                "Fecha hasta (días entre)",
                "columna",
                tipos_columna=["fecha", "fecha_hora"],
            ),
            _parametro(
                "nueva_columna",
                "Nombre de la columna nueva",
                "texto",
                por_defecto="",
                ayuda="Vacío: un nombre según el cálculo.",
            ),
        ],
    ),
    _accion(
        "modificar_valor",
        "Operaciones",
        "Modificar valor",
        "Elige dos o más valores concretos de la tabla por una clave "
        "estable —la columna clave, el valor de esa clave en su fila y "
        "la columna del valor, nunca por el número de fila, para que el "
        "mes siguiente siga valiendo aunque las filas vengan en otro "
        "orden—, opera con ellos según sus tipos y rellena la celda "
        "destino elegida también por su clave, o una columna nueva. "
        "Números: sumar, restar, multiplicar, dividir, porcentaje de "
        "cambio del primero al segundo, media, mínimo y máximo. Fechas: "
        "días entre dos fechas (la segunda menos la primera) o sumar "
        "días a una fecha con el segundo valor. Texto: unir con un "
        "separador. Sí/no: y (todas sí) u o (alguna sí). Todo o nada: "
        "si una clave no aparece o aparece más de una vez, los tipos no "
        "encajan con la operación, se divide entre cero, el destino "
        "está repetido o el destino es una de las celdas elegidas, da "
        "un error en llano y no cambia ni una celda.",
        "Sumar el importe de «A-123» y el de «B-200» y poner el total "
        "en el importe de la fila «TOTAL».",
        "✎±",
        1,
        [
            _parametro(
                "columna_clave",
                "Columna clave que identifica cada fila",
                "columna",
                ayuda="La columna estable que identifica la fila cada "
                "mes, por ejemplo «codigo». Nunca el número de fila.",
            ),
            _parametro(
                "operandos",
                "Valores elegidos (dos o más)",
                "operandos",
                ayuda="Cada valor se elige por el valor de la clave "
                "de su fila y su columna, nunca por el número de fila.",
            ),
            _parametro(
                "operacion",
                "Operación",
                "seleccion",
                opciones=_opciones(
                    ("sumar", "sumar (números)"),
                    ("restar", "restar, en orden (números)"),
                    ("multiplicar", "multiplicar (números)"),
                    ("dividir", "dividir, en orden (números)"),
                    ("porcentaje_cambio", "porcentaje de cambio del primero al segundo"),
                    ("media", "media (números)"),
                    ("minimo", "mínimo (números)"),
                    ("maximo", "máximo (números)"),
                    ("dias_entre", "días entre dos fechas (segunda menos primera)"),
                    ("sumar_dias", "sumar días: fecha más el segundo valor"),
                    ("unir", "unir textos con el separador"),
                    ("y", "y: sí solo si todas son sí"),
                    ("o", "o: sí si alguna es sí"),
                ),
                por_defecto="sumar",
            ),
            _parametro(
                "separador",
                "Separador al unir textos",
                "texto",
                por_defecto=" ",
                ayuda="Solo para unir textos. Puede quedar vacío.",
            ),
            _parametro(
                "destino",
                "Celda destino",
                "celda_destino",
                opcional=True,
                ayuda="La fila destino por su clave y su columna "
                "existente. Sin columna y con columna nueva, el "
                "resultado va solo a esa fila en la columna nueva.",
            ),
            _parametro(
                "columna_destino",
                "Columna nueva de destino (opcional)",
                "texto",
                por_defecto="",
                opcional=True,
                ayuda="Nombre de una columna que aún no existe. Con "
                "celda destino sin columna, solo esa fila lleva el "
                "resultado y las demás quedan vacías; sin celda "
                "destino, todas las filas llevan el mismo resultado. "
                "No vale a la vez que una columna destino existente.",
            ),
        ],
    ),
    _accion(
        "redondear",
        "Operaciones",
        "Redondear",
        "Redondea los números de una o varias columnas a tantos decimales como digas.",
        "«25.418» con 2 decimales pasa a 25.42.",
        "≈",
        1,
        [
            _parametro(
                "columnas",
                "Columnas",
                "columnas",
                tipos_columna=["entero", "numero", "porcentaje", "duracion"],
                ayuda="Puedes marcar varias.",
            ),
            _parametro(
                "columna",
                "Columna",
                "columna",
                tipos_columna=["entero", "numero", "porcentaje", "duracion"],
            ),
            _parametro("decimales", "Decimales", "numero", por_defecto=2),
        ],
    ),
    _accion(
        "numerar_filas",
        "Operaciones",
        "Numerar filas",
        "Añade 1, 2, 3… como primera columna (identificador) o como "
        "última (número de fila). El número depende del orden actual: "
        "ordena antes si el orden importa.",
        "Cada fila con su número único empezando en 1.",
        "#",
        1,
        [
            _parametro(
                "modo",
                "Dónde va el número",
                "seleccion",
                opciones=_opciones(
                    ("id", "al principio, como identificador"),
                    ("numero", "al final, como número de fila"),
                ),
                por_defecto="id",
            ),
            _parametro(
                "nombre",
                "Nombre de la columna",
                "texto",
                por_defecto="",
                ayuda="Vacío: «id» al principio y «nº de fila» al final.",
            ),
            _parametro("empezar_en", "Empezar en", "numero", por_defecto=1),
        ],
    ),
    _accion(
        "convertir_unidades",
        "Operaciones",
        "Convertir unidades",
        "Pasa una cantidad de una unidad a otra de la misma familia: "
        "gramos a kilos, litros a metros cúbicos, metros a "
        "kilómetros, metros cuadrados a hectáreas, vatios hora a "
        "kilovatios hora o minutos a horas. La unidad de origen "
        "puede ser la misma para todas las filas o venir en una "
        "columna, fila a fila («g», «kg», «litros»…), para cuando "
        "cada proveedor manda en su unidad. Para lo que no está en "
        "la lista (cajas a unidades, docenas) declaras tu factor: "
        "por cuánto se multiplica. Añade una columna nueva con la "
        "cantidad convertida; la original se conserva si quieres. "
        "Unidad desconocida o de otra familia va a la salida de "
        "error con su motivo, nunca se adivina.",
        "Pesos mezclados en gramos y kilos: todo a kilos para sumar.",
        "⇄",
        1,
        [
            _parametro(
                "columna",
                "Columna con la cantidad",
                "columna",
                tipos_columna=["entero", "numero"],
                ayuda="La cantidad a convertir, tal como viene.",
            ),
            _parametro(
                "modo_origen",
                "La unidad de origen",
                "seleccion",
                opciones=_opciones(
                    ("fija", "es la misma en todas las filas"),
                    ("columna", "viene en una columna, fila a fila"),
                ),
                por_defecto="fija",
            ),
            _parametro(
                "unidad_origen",
                "Unidad de origen (todas las filas)",
                "seleccion",
                opciones=_OPCIONES_UNIDAD,
                por_defecto="g",
            ),
            _parametro(
                "columna_unidad",
                "Columna con la unidad de cada fila",
                "columna",
                tipos_columna=["texto"],
                opcional=True,
                etiqueta_vacia="(sin columna de unidad)",
                ayuda="Solo si la unidad viene fila a fila: «g», "
                "«kg», «litros», «m³»… Lo que no se reconozca va a "
                "la salida de error con su motivo.",
            ),
            _parametro(
                "unidad_destino",
                "Convertir a",
                "seleccion",
                opciones=_OPCIONES_UNIDAD,
                por_defecto="kg",
            ),
            _parametro(
                "factor_propio",
                "Mi factor (solo con «otra unidad»)",
                "numero",
                por_defecto=0,
                ayuda="Si eliges «otra unidad» en el origen o en "
                "el destino, escribe por cuánto se multiplica la "
                "cantidad: cajas de 12 a unidades, factor 12; "
                "unidades a docenas, factor 0,0833333. Sin factor "
                "no se inventa la conversión.",
            ),
            _parametro(
                "nombre_unidad_propia",
                "Nombre de mi unidad",
                "texto",
                por_defecto="",
                ayuda="Para el nombre de la columna nueva si el "
                "destino es tu unidad: «unidades», «docenas»…",
            ),
            _parametro(
                "conservar_original",
                "Conservar la columna original",
                "si_no",
                por_defecto=True,
                ayuda="La convertida sale en una columna nueva, "
                "por ejemplo «peso (kg)». Si no conservas la "
                "original, esa columna desaparece de la salida.",
            ),
        ],
    ),
    # --- Operaciones: Dar forma (7) ---
    _accion(
        "seleccionar_renombrar",
        "Operaciones",
        "Seleccionar y renombrar columnas",
        "Elige qué columnas se quedan, en qué orden y con qué nombre.",
        "nombre|edad|correo pasa a Años|Email|Nombre.",
        "☑",
        1,
        [_parametro("columnas", "Columnas que se quedan", "seleccion_columnas")],
    ),
    _accion(
        "eliminar_columna",
        "Operaciones",
        "Eliminar columnas",
        "Elimina las columnas que marques, una o varias. Las demás "
        "columnas y todas las filas se quedan igual: no se quita "
        "ninguna fila por eliminar columnas. Si alguna columna "
        "marcada ya no existe, el paso da un error en llano y no "
        "cambia nada. Para renombrar o reordenar, «Seleccionar y "
        "renombrar columnas».",
        "Eliminar las columnas «telefono» y «notas» y quedarse con el resto tal cual.",
        "⌫",
        1,
        [
            _parametro(
                "columnas",
                "Columnas que se eliminan",
                "columnas",
                ayuda="Marca una o varias; solo esas desaparecen y las filas no se tocan.",
            ),
            # Compatibilidad: pasos guardados con la columna única.
            _parametro("columna", "Columna que se elimina", "columna"),
        ],
    ),
    _accion(
        "ordenar",
        "Operaciones",
        "Ordenar",
        "Ordena las filas por una o varias columnas, cada una en su "
        "dirección; los vacíos van siempre al final.",
        "Ventas de la más reciente a la más antigua y, a igual fecha, por importe.",
        "⇅",
        1,
        [
            _parametro(
                "orden",
                "Orden",
                "orden",
                ayuda="Columnas en orden de importancia, cada una ascendente o descendente.",
            ),
            _parametro("columna", "Columna", "columna"),
            _parametro(
                "direccion",
                "Dirección",
                "seleccion",
                opciones=_opciones(("ascendente", "ascendente"), ("descendente", "descendente")),
                por_defecto="ascendente",
            ),
        ],
    ),
    _accion(
        "columnas_a_filas",
        "Operaciones",
        "Columnas a filas",
        "Convierte varias columnas en filas: las columnas que no marques "
        "se quedan como datos fijos de cada fila y cada columna marcada "
        "se vuelve una fila con su nombre y su valor. Las celdas vacías "
        "no crean fila.",
        "Las columnas «ene»…«dic» de cada cliente se vuelven 12 filas con «mes» e «importe».",
        "⇵",
        1,
        [
            _parametro(
                "columnas",
                "Columnas que pasan a filas",
                "columnas",
                ayuda="Por ejemplo los meses. Las demás se quedan como datos fijos.",
            ),
            _parametro(
                "nombre_concepto",
                "Nombre de la columna del concepto",
                "texto",
                por_defecto="concepto",
                ayuda="Ahí irá el nombre de cada columna convertida, por ejemplo «mes».",
            ),
            _parametro(
                "nombre_valor",
                "Nombre de la columna del valor",
                "texto",
                por_defecto="valor",
                ayuda="Por ejemplo «importe».",
            ),
        ],
    ),
    _accion(
        "filas_a_columnas",
        "Operaciones",
        "Filas a columnas",
        "Convierte los valores de una columna en columnas nuevas, como una "
        "tabla dinámica: agrupa por unas columnas y cada valor distinto "
        "de la columna clave se vuelve una columna con su importe "
        "sumado, contado o el primero. Como mucho salen 200 columnas "
        "nuevas.",
        "Importe por mes (filas) y canal de venta (columnas).",
        "⇄",
        1,
        [
            _parametro(
                "agrupar",
                "Agrupar por",
                "columnas",
                ayuda="Las filas del resultado, por ejemplo el mes.",
            ),
            _parametro(
                "columna_clave",
                "Columna cuyos valores se vuelven columnas",
                "columna",
                ayuda="Por ejemplo el canal: web, tienda…",
            ),
            _parametro("columna_valor", "Columna de los valores", "columna"),
            _parametro(
                "medida",
                "Si un valor se repite",
                "seleccion",
                opciones=_opciones(
                    ("sumar", "sumarlo"),
                    ("contar", "contar las filas"),
                    ("primero", "quedarse con el primero"),
                ),
                por_defecto="primero",
            ),
        ],
    ),
    _accion(
        "tomar_muestra",
        "Operaciones",
        "Quedarse con las primeras filas",
        "Se queda con las primeras filas. Ordena antes si quieres las mayores.",
        "Las primeras 100 filas de un archivo grande.",
        "◐",
        1,
        [_parametro("cantidad", "Cuántas filas", "numero", por_defecto=100)],
    ),
    _accion(
        "duplicar_tabla",
        "Operaciones",
        "Duplicar tabla",
        "Copia la tabla tal cual para seguir por una rama independiente. La original no se toca.",
        "Una rama para exportar y otra para seguir limpiando.",
        "⧉",
        1,
        [],
    ),
    # --- Operaciones: Resumir (1) ---
    _accion(
        "agrupar_resumir",
        "Operaciones",
        "Agrupar y resumir",
        "Agrupa las filas por una o varias columnas y resume cada grupo "
        "contando, sumando, con la media, la mediana, los percentiles "
        "25, 75 y 90, la media ponderada según otra columna (precio "
        "medio según unidades), el mínimo, el máximo, el primero, el "
        "último, cuántos valores distintos hay, juntando los textos o "
        "con el porcentaje de una columna respecto a otra (coste como "
        "% de ventas) o respecto al total. Las filas con la "
        "clave vacía no forman un grupo entre "
        "sí: cada una va por su lado.",
        "Total de importe y pedidos distintos por canal de venta.",
        "Σ",
        1,
        [
            _parametro("agrupar", "Agrupar por", "columnas"),
            _parametro(
                "medidas",
                "Medidas",
                "asignaciones",
                ayuda="Cada medida: campo, qué se calcula y nombre de la columna resultante.",
            ),
        ],
    ),
    _accion(
        "historico_cambios",
        "Operaciones",
        "Histórico de cambios",
        "Convierte fotos repetidas de lo mismo (por ejemplo, los "
        "clientes de enero, febrero y marzo apilados, con la fecha de "
        "cada foto) en una fila por versión: qué valía, «válido "
        "desde», «válido hasta» (el día anterior al cambio; vacío si "
        "sigue vigente), «vigente» sí o no y «cambios» en llano "
        "(«ciudad: Madrid → Valencia»). Si una foto no cambia nada de "
        "lo vigilado no crea versión nueva. Dos valores distintos "
        "para la misma clave el mismo día son un conflicto: van a la "
        "salida de error con su motivo, nunca se elige uno en "
        "silencio. Si una clave desaparece de una foto puedes dejar "
        "su versión vigente (por defecto, puede ser solo un hueco) o "
        "cerrarla como baja en esa fecha; si vuelve a aparecer, abre "
        "versión nueva aunque no haya cambiado.",
        "Clientes mes a mes: qué ciudad y tarifa tenía cada uno y desde cuándo.",
        "◷",
        1,
        [
            _parametro(
                "columnas_clave",
                "Columnas que identifican a cada uno",
                "columnas",
                ayuda="Por ejemplo el código de cliente. Cada "
                "combinación distinta tiene su propio histórico.",
            ),
            _parametro(
                "columnas_vigilar",
                "Columnas que vigilar",
                "columnas",
                opcional=True,
                ayuda="Opcional. Solo un cambio en estas columnas "
                "abre versión nueva. Vacío: todas menos la clave y "
                "la fecha.",
            ),
            _parametro(
                "columna_fecha",
                "Columna con la fecha de cada foto",
                "columna",
                tipos_columna=["fecha", "fecha_hora"],
                ayuda="La fecha en la que valían esos datos: el mes "
                "de la foto apilada o la fecha del cambio.",
            ),
            _parametro(
                "si_desaparece",
                "Si una clave desaparece de una foto",
                "seleccion",
                opciones=_opciones(
                    ("mantener", "dejar su versión vigente (puede ser un hueco)"),
                    ("cerrar", "cerrarla como baja en esa fecha"),
                ),
                por_defecto="mantener",
                ayuda="Solo tiene sentido si cada foto trae a todos: "
                "quien no está en la foto de febrero se da de baja "
                "en febrero. Si tus filas son solo cambios sueltos, "
                "déjalo en mantener.",
            ),
        ],
    ),
    _accion(
        "detectar_solapes",
        "Operaciones",
        "Detectar solapes",
        "Encuentra filas que se pisan en el tiempo dentro del mismo "
        "grupo: turnos de una persona que se solapan, reservas de la "
        "misma sala a la vez o contratos vigentes a la vez para el "
        "mismo cliente. Marca cada fila con cuántas se solapa, con "
        "cuáles y cuánto tiempo se pisan en total; o, si lo prefieres, "
        "saca solo las parejas en conflicto, una fila por pareja, con "
        "desde y hasta cuándo se pisan y el solape en minutos y en "
        "días. Dos filas que se tocan en un extremo no se solapan: un "
        "turno que termina a las 15:00 y otro que empieza a las 15:00 "
        "están bien, y una reserva del 1 al 3 y otra del 3 al 5 "
        "también, porque el fin es el momento en que termina. Si tu "
        "fin es el último día incluido (del 1 al 3 ocupa también el "
        "día 3), dilo en los parámetros. En vez de columna de fin "
        "puedes dar una duración: fin = inicio más duración. Filas "
        "con inicio o fin vacío o inválido, o que terminan antes de "
        "empezar, van a la salida de error con su motivo en llano.",
        "Turnos de Ana 7:00–15:00 y 14:00–22:00: se pisan 60 minutos.",
        "⧉",
        1,
        [
            _parametro(
                "columnas_grupo",
                "Grupo dentro del que comparar",
                "columnas",
                opcional=True,
                ayuda="Opcional. Solo se comparan filas del mismo "
                "grupo: la persona en turnos, la sala en reservas, "
                "el cliente en contratos. Vacío: todas las filas se "
                "comparan entre sí.",
            ),
            _parametro(
                "columna_inicio",
                "Cuándo empieza cada fila",
                "columna",
                tipos_columna=["fecha", "fecha_hora", "hora"],
                ayuda="Fecha, fecha con hora u hora del día del "
                "inicio: por ejemplo la entrada del turno o el "
                "primer día de la reserva.",
            ),
            _parametro(
                "columna_fin",
                "Cuándo termina cada fila",
                "columna",
                tipos_columna=["fecha", "fecha_hora", "hora"],
                opcional=True,
                etiqueta_vacia="Sin columna de fin: uso la duración",
                ayuda="El momento en que termina. Terminar justo "
                "cuando otra empieza no es solape. Con horas del "
                "día, un fin anterior al inicio es del día "
                "siguiente (turno de noche).",
            ),
            _parametro(
                "columna_duracion",
                "O cuánto dura cada fila",
                "columna",
                tipos_columna=["duracion", "numero", "entero"],
                opcional=True,
                etiqueta_vacia="Sin duración: uso la columna de fin",
                ayuda="Alternativa al fin: duración en horas:minutos "
                "(«7:30») o en minutos. El fin se calcula sumándola "
                "al inicio. Elige fin o duración, no las dos.",
            ),
            _parametro(
                "como_termina",
                "Cómo leer la fecha de fin",
                "seleccion",
                opciones=_opciones(
                    ("termina_en_fin", "termina en el fin (el 3 ya está libre)"),
                    ("fin_incluido", "el fin es el último día incluido (el 3 también ocupa)"),
                ),
                por_defecto="termina_en_fin",
                ayuda="Solo para fines que son fechas sin hora. Si "
                "una reserva «del 1 al 3» ocupa también el día 3, "
                "elige la segunda; si el 3 es el día de salida y "
                "ya puede entrar otra, deja la primera.",
            ),
            _parametro(
                "modo",
                "Qué sacar",
                "seleccion",
                opciones=_opciones(
                    ("todas", "todas las filas, marcadas con sus solapes"),
                    ("solo_conflictos", "solo las parejas que se pisan"),
                ),
                por_defecto="todas",
                ayuda="«Todas» conserva tus columnas y añade «nº de "
                "solapes», «solapa con» y el solape total. «Solo "
                "conflictos» saca una fila por pareja que se pisa, "
                "con desde y hasta cuándo y cuánto se pisan.",
            ),
            _parametro(
                "columnas_identificar",
                "Columnas que identifican cada fila (solo en parejas)",
                "columnas",
                opcional=True,
                ayuda="Opcional, para el modo de parejas: por ejemplo "
                "el código de reserva. Salen para las dos filas de "
                "la pareja, además del grupo y los números de fila.",
            ),
        ],
    ),
    _accion(
        "repartir_total",
        "Operaciones",
        "Repartir un total",
        "Reparte un importe total entre las filas según el peso de "
        "cada una (prorrateo): por ejemplo, el coste común del mes "
        "entre centros según sus metros, o un descuento global entre "
        "líneas según su importe. El total puede ser un importe fijo "
        "que escribes, o venir en una columna (el total de cada "
        "grupo, repetido en sus filas: así cada grupo reparte el "
        "suyo; si el total está en otra tabla, tráelo antes con "
        "«Buscar en otra tabla»). Añade «parte del total», su "
        "porcentaje y «cómo se ha repartido» en llano. El reparto "
        "cuadra al céntimo: las partes suman exactamente el total, "
        "con el ajuste de un céntimo en las filas a las que más les "
        "faltaba para redondear, dicho en su explicación. Peso cero "
        "recibe cero; peso vacío, negativo o que no es número va a "
        "la salida de error con su motivo y no entra en el reparto. "
        "Si los pesos de un grupo suman cero y el total no es cero, "
        "no hay forma de repartir: esas filas van a error con el "
        "motivo, nunca se inventa un reparto a partes iguales.",
        "Repartir 100,00 entre tres filas con el mismo peso: 33,34, 33,33 y 33,33.",
        "÷",
        1,
        [
            _parametro(
                "columnas_grupo",
                "Repartir por separado para cada valor de…",
                "columnas",
                opcional=True,
                ayuda="Opcional. Por ejemplo el centro o el mes: "
                "cada grupo reparte su propio total entre sus filas "
                "y un peso de un grupo nunca cuenta en otro. Vacío: "
                "todas las filas reparten el mismo total.",
            ),
            _parametro(
                "columna_peso",
                "Peso de cada fila",
                "columna",
                tipos_columna=["numero", "entero", "porcentaje", "duracion"],
                ayuda="Según qué se reparte: metros, horas, ventas, "
                "importe de la línea… Quien tenga el doble de peso "
                "recibe el doble de parte.",
            ),
            _parametro(
                "origen_total",
                "De dónde sale el total a repartir",
                "seleccion",
                opciones=_opciones(
                    ("fijo", "un importe fijo que escribo"),
                    ("columna", "una columna con el total de cada grupo"),
                ),
                por_defecto="fijo",
                ayuda="Fijo: el mismo total para todas las filas (o "
                "para cada grupo, si agrupas). Columna: cada grupo "
                "reparte el total que traiga en esa columna, "
                "repetido en sus filas; si dentro de un grupo hay "
                "totales distintos, es un conflicto y esas filas van "
                "a error con el motivo.",
            ),
            _parametro(
                "total_fijo",
                "Importe total a repartir",
                "texto",
                opcional=True,
                ayuda="Solo si el total es fijo. Por ejemplo 100, "
                "1.234,56 o -250,00 para repartir un abono. Se "
                "reparte al céntimo: si trae más decimales, se "
                "redondea al céntimo y el aviso lo dice.",
            ),
            _parametro(
                "columna_total",
                "Columna con el total de cada grupo",
                "columna",
                tipos_columna=["numero", "entero"],
                opcional=True,
                etiqueta_vacia="Sin columna de total: uso el importe fijo",
                ayuda="Solo si el total viene en una columna. Debe "
                "traer el mismo total en todas las filas del grupo "
                "(por ejemplo, traído con «Buscar en otra tabla» "
                "desde la tabla de centros).",
            ),
            _parametro(
                "nombre_parte",
                "Nombre de la columna con la parte",
                "texto",
                por_defecto="parte del total",
                ayuda="Por ejemplo «coste repartido». A su lado "
                "salen también su porcentaje y la explicación del "
                "reparto fila a fila.",
            ),
        ],
    ),
    _accion(
        "acumulado_media_movil",
        "Operaciones",
        "Acumulado y media móvil",
        "Para series en el tiempo (ventas por mes, visitas por día): "
        "ordena cada grupo por fecha y añade el acumulado hasta cada "
        "fila, la suma y la media de la ventana reciente (las últimas "
        "filas, los últimos días o los últimos meses calendario, "
        "incluida la fila actual) y la variación desde la fila "
        "anterior del grupo, también en porcentaje. Por ejemplo, con "
        "ventas de enero a abril y ventana de 3 meses, abril lleva el "
        "acumulado del año, la suma y la media de febrero a abril y "
        "cuánto ha cambiado desde marzo. La salida sale ordenada por "
        "grupo y fecha; si dos filas comparten fecha conservan el "
        "orden en que llegaron. Los huecos se declaran y no se "
        "inventan: si falta marzo, no aparece una fila de marzo a "
        "cero y la ventana cuenta solo las filas presentes. Filas "
        "sin grupo, sin fecha válida o sin valor válido van a la "
        "salida de error con su motivo y no entran en los cálculos.",
        "Ventas 100, 120, 90 y 150 por meses: acumulado 460 y media de los últimos 3 meses 120.",
        "∿",
        1,
        [
            _parametro(
                "columnas_grupo",
                "Calcular por separado para cada valor de…",
                "columnas",
                opcional=True,
                ayuda="Opcional. Por ejemplo la tienda o el cliente: "
                "cada grupo tiene su propio acumulado y su ventana, y "
                "una fila de un grupo nunca cuenta en otro. Vacío: "
                "toda la tabla es una sola serie.",
            ),
            _parametro(
                "columna_fecha",
                "Columna con la fecha de cada fila",
                "columna",
                tipos_columna=["fecha", "fecha_hora"],
                ayuda="El orden de la serie: el mes de las ventas o "
                "el día de las visitas. La salida sale ordenada por "
                "esta fecha dentro de cada grupo.",
            ),
            _parametro(
                "columna_valor",
                "Columna con el valor",
                "columna",
                tipos_columna=["numero", "entero", "porcentaje", "duracion"],
                ayuda="Lo que se acumula y se promedia: ventas, "
                "visitas, horas… El acumulado, la suma y la media "
                "conservan su tipo.",
            ),
            _parametro(
                "ventana_tipo",
                "Ventana reciente",
                "seleccion",
                opciones=_opciones(
                    ("filas", "las últimas filas"),
                    ("dias", "los últimos días"),
                    ("meses", "los últimos meses"),
                ),
                por_defecto="filas",
                ayuda="Filas: la fila actual y las anteriores hasta "
                "completar el número, haya huecos o no. Días y meses: "
                "ventana de calendario que incluye el día o el mes "
                "actual; si falta un periodo no se inventa una fila "
                "a cero, cuenta solo lo que hay.",
            ),
            _parametro(
                "ventana_n",
                "Cuántas filas, días o meses",
                "numero",
                por_defecto=3,
                ayuda="Por ejemplo 3 para la media de los últimos 3 "
                "meses o 7 para los últimos 7 días. Al principio de "
                "la serie la ventana lleva las filas que haya.",
            ),
        ],
    ),
    _accion(
        "ultima_fila_grupo",
        "Operaciones",
        "Quedarse con la última fila de cada grupo",
        "Deja una fila por grupo: la de fecha o número más alto "
        "(la última) o más bajo (la primera), según elijas. Por "
        "ejemplo, el último pedido de cada cliente o la foto más "
        "reciente de cada centro. El grupo puede ser una o varias "
        "columnas; vacío, toda la tabla es un solo grupo. Si dos o "
        "más filas empatan en el valor elegido, por defecto se "
        "conservan todas las empatadas y el aviso lo dice: nunca se "
        "elige una en silencio. Si prefieres una sola, puedes decir "
        "que se quede la primera o la última que llegó, y también "
        "quedará dicho en el aviso. Las filas que no se quedan se "
        "cuentan como descartadas; fila sin grupo o sin fecha o "
        "número válido en la columna de orden va a la salida de "
        "error con su motivo y no compite. La salida conserva el "
        "orden en que llegaron las filas que se quedan.",
        "Pedidos de Ana en enero, marzo y febrero: se queda el de marzo.",
        "⤓",
        1,
        [
            _parametro(
                "columnas_grupo",
                "Una fila para cada valor de…",
                "columnas",
                opcional=True,
                ayuda="Por ejemplo el cliente o el centro. Puedes "
                "marcar varias columnas: el grupo es la combinación. "
                "Vacío: toda la tabla es un solo grupo y se queda "
                "una sola fila (o las empatadas).",
            ),
            _parametro(
                "columna_orden",
                "Columna que dice cuál es la última",
                "columna",
                tipos_columna=[
                    "fecha",
                    "fecha_hora",
                    "hora",
                    "entero",
                    "numero",
                    "porcentaje",
                    "duracion",
                ],
                ayuda="La fecha del pedido, el número de versión, "
                "la hora… Se comparan los valores de esta columna "
                "dentro de cada grupo.",
            ),
            _parametro(
                "modo",
                "Qué fila se queda",
                "seleccion",
                opciones=_opciones(
                    ("ultima", "la última (fecha o número más alto)"),
                    ("primera", "la primera (fecha o número más bajo)"),
                ),
                por_defecto="ultima",
            ),
            _parametro(
                "empates",
                "Si varias filas empatan",
                "seleccion",
                opciones=_opciones(
                    ("conservar", "conservar todas las empatadas"),
                    ("primera_llegada", "quedarse con la primera que llegó"),
                    ("ultima_llegada", "quedarse con la última que llegó"),
                ),
                por_defecto="conservar",
                ayuda="Conservar es lo seguro: si dos pedidos del "
                "mismo cliente son del mismo día y nada dice cuál "
                "manda, se quedan los dos y el aviso lo cuenta. "
                "Elegir por llegada solo si en tus datos la llegada "
                "significa algo.",
            ),
        ],
    ),
    _accion(
        "comparar_cantidades",
        "Operaciones",
        "Comparar dos cantidades (arqueo)",
        "Compara lo esperado con lo real de cada fila, por ejemplo "
        "la caja que debería haber con la contada en el arqueo. "
        "Añade la diferencia (real menos esperada), la diferencia "
        "en porcentaje y el estado: «cuadra», «cuadra con "
        "diferencia de redondeo» o «no cuadra». Una diferencia "
        "pequeña solo se da por buena si entra en la tolerancia "
        "que declares, en céntimos o en porcentaje de lo esperado; "
        "la diferencia nunca se esconde: queda en su columna y el "
        "aviso suma las diferencias aceptadas. Si lo esperado es "
        "cero, la tolerancia en porcentaje no perdona nada. Fila "
        "con alguna cantidad vacía o que no sea número va a la "
        "salida de error con su motivo.",
        "Caja esperada 1.250,00 y contada 1.249,99: cuadra con "
        "diferencia de redondeo de -0,01 con tolerancia de 1 céntimo.",
        "≈",
        1,
        [
            _parametro(
                "columna_esperada",
                "Cantidad esperada",
                "columna",
                tipos_columna=["entero", "numero", "porcentaje"],
                ayuda="Lo que debería haber: la caja según el "
                "programa, el importe de la factura, el stock teórico.",
            ),
            _parametro(
                "columna_real",
                "Cantidad real",
                "columna",
                tipos_columna=["entero", "numero", "porcentaje"],
                ayuda="Lo que hay de verdad: la caja contada, lo cobrado, el stock contado.",
            ),
            _parametro(
                "tolerancia_centimos",
                "Tolerancia de redondeo (céntimos)",
                "numero",
                por_defecto=1,
                ayuda="Diferencias de hasta estos céntimos se dan "
                "por buenas como redondeo, pero quedan escritas en "
                "la columna de diferencia y sumadas en el aviso. "
                "0: solo cuadra lo exacto.",
            ),
            _parametro(
                "tolerancia_porcentaje",
                "Tolerancia en porcentaje de lo esperado",
                "numero",
                por_defecto=0,
                ayuda="Opcional, para cantidades grandes: 0,5 "
                "perdona hasta un 0,5 % de lo esperado. Se suma a "
                "la de céntimos: basta que la diferencia entre en "
                "una de las dos. Si lo esperado es cero, esta no "
                "perdona nada.",
            ),
        ],
    ),
    _accion(
        "vencimientos_caducidades",
        "Operaciones",
        "Vencimientos y caducidades",
        "Dice cuánto falta para que caduque cada documento, contrato, "
        "seguro o producto: añade los días que quedan y el estado "
        "(«vencido», «vence hoy», «vence muy pronto», «próximo», "
        "«vigente» o «sin fecha») y ordena la lista por urgencia, "
        "lo más vencido primero, para renovar a tiempo. La fecha de "
        "referencia es hoy en España (Europe/Madrid) salvo que "
        "escribas otra, por ejemplo para preparar el cierre del mes. "
        "«Muy pronto» y «próximo» se declaran en días (7 y 30 por "
        "defecto). Es una lista para mirar y exportar: no envía "
        "correos ni alertas a nadie. Fecha que no vale va a la "
        "salida de error con su motivo; sin fecha queda marcada "
        "«sin fecha», nunca se inventa.",
        "Seguros que vencen: los vencidos y los de esta semana "
        "arriba, para llamar antes de que caduquen.",
        "⏰",
        1,
        [
            _parametro(
                "columna",
                "Columna con la fecha de vencimiento",
                "columna",
                tipos_columna=["fecha", "fecha_hora", "texto"],
                ayuda="La fecha en que caduca o vence cada fila.",
            ),
            _parametro(
                "fecha_referencia",
                "Fecha de referencia (vacío: hoy)",
                "texto",
                por_defecto="",
                ayuda="Vacío: hoy en España. O escribe una fecha, "
                "por ejemplo 31/12/2026, para ver cómo estará la "
                "lista ese día.",
            ),
            _parametro(
                "umbral_urgente",
                "«Vence muy pronto» hasta (días)",
                "numero",
                por_defecto=7,
                ayuda="Vence en estos días o menos: «vence muy pronto».",
            ),
            _parametro(
                "umbral_proximo",
                "«Próximo» hasta (días)",
                "numero",
                por_defecto=30,
                ayuda="Vence en estos días o menos, sin ser muy "
                "pronto: «próximo». Más allá: «vigente».",
            ),
            _parametro(
                "ordenar_urgencia",
                "Ordenar por urgencia",
                "si_no",
                por_defecto=True,
                ayuda="Lo más vencido primero y lo sin fecha al "
                "final. Si no, se respeta el orden que traían.",
            ),
        ],
    ),
    _accion(
        "consumo_entre_lecturas",
        "Operaciones",
        "Consumo entre lecturas",
        "Para contadores que solo dan la lectura acumulada (luz, "
        "agua, gas, horas de máquina): ordena las lecturas de cada "
        "contador por fecha y añade el consumo del periodo (esta "
        "lectura menos la anterior), los días del periodo, el "
        "consumo por día y el estado de la lectura. La primera "
        "lectura de cada contador no tiene consumo: no se inventa "
        "desde cero. Si una lectura baja, por defecto va a la "
        "salida de error con su motivo, porque un contador no baja "
        "solo; si en tus datos baja porque se cambió el contador "
        "(reinicio desde cero) o porque dio la vuelta a sus "
        "dígitos (de 99999 a 00010), dilo en la opción y el "
        "consumo se calcula así, dicho en el estado. Los huecos "
        "no se inventan: un periodo largo queda con sus días y el "
        "aviso cuenta los periodos de más de 45 días. Fila sin "
        "contador, sin fecha válida o sin lectura válida va a la "
        "salida de error con su motivo.",
        "Contador de luz: 1.000 kWh el 1 de enero y 1.310 el 31: "
        "consumo 310 kWh en 30 días, 10,33 por día.",
        "🔌",
        1,
        [
            _parametro(
                "columnas_grupo",
                "Un contador para cada valor de…",
                "columnas",
                opcional=True,
                ayuda="Opcional. Por ejemplo el contador, el punto "
                "de suministro o la máquina: cada uno lleva su "
                "propia serie y una lectura nunca resta de otro. "
                "Vacío: toda la tabla es un solo contador.",
            ),
            _parametro(
                "columna_fecha",
                "Columna con la fecha de la lectura",
                "columna",
                tipos_columna=["fecha", "fecha_hora", "texto"],
                ayuda="Cuándo se tomó cada lectura. La salida sale "
                "ordenada por esta fecha dentro de cada contador.",
            ),
            _parametro(
                "columna_lectura",
                "Columna con la lectura acumulada",
                "columna",
                tipos_columna=["entero", "numero"],
                ayuda="Lo que marca el contador en total: kWh "
                "acumulados, metros cúbicos, horas… El consumo es "
                "la diferencia entre lecturas seguidas.",
            ),
            _parametro(
                "si_baja",
                "Si una lectura es menor que la anterior",
                "seleccion",
                opciones=_opciones(
                    ("error", "es un error: a la salida de error con su motivo"),
                    ("reinicio", "se cambió el contador: empieza de cero"),
                    ("vuelta", "dio la vuelta a sus dígitos (99999 → 00010)"),
                ),
                por_defecto="error",
                ayuda="Un contador no baja solo. Error es lo seguro: "
                "la fila baja no entra y la siguiente resta de la "
                "última buena. Reinicio: el consumo del periodo es "
                "la lectura nueva entera. Vuelta: se suma lo que "
                "faltaba hasta el tope más la lectura nueva.",
            ),
            _parametro(
                "tope_contador",
                "Tope del contador si da la vuelta",
                "numero",
                por_defecto=99999,
                ayuda="Solo con la vuelta de dígitos: lo máximo que "
                "marca antes de volver a cero, por ejemplo 99999 "
                "en un contador de 5 dígitos o 9999,9 si lleva un "
                "decimal.",
            ),
        ],
    ),
    _accion(
        "repetir_por_cada",
        "Operaciones",
        "Repetir pasos por cada…",
        "Monta una caja en el lienzo: los pasos que pongas dentro se "
        "hacen igual para cada cliente, portal u obra, y al final los "
        "resultados se juntan en una sola tabla. Cada tabla que entra "
        "en la caja se declara repartida por la columna (cada valor "
        "recibe solo sus filas) o compartida entera (una tabla de "
        "referencia igual para todos). Si un valor no puede completarse, "
        "los demás terminan y la caja avisa de que quedó parcial: nunca "
        "un resultado a medias disfrazado de bueno.",
        "Conciliar facturas y banco por cada cliente sin copiar los "
        "pasos 24 veces; o limpiar los leads igual por cada portal.",
        "↻",
        1,
        [
            _parametro(
                "columna",
                "Repetir por cada valor de…",
                "columna",
                ayuda="La columna que separa: cliente, portal, obra… "
                "Los pasos de dentro se hacen una vez por cada valor "
                "distinto y los resultados se juntan.",
            ),
            _parametro(
                "entradas",
                "Tablas que entran en la caja",
                "entradas_caja",
                ayuda="Cada tabla conectada a la caja: repartida (cada "
                "valor recibe solo sus filas) o compartida entera "
                "(referencia igual para todos), y a qué paso de dentro "
                "llega.",
            ),
            _parametro(
                "salida_desde",
                "El resultado de la caja sale de…",
                "salida_caja",
                ayuda="El paso de dentro cuyo resultado, juntado valor "
                "a valor, es la salida de la caja.",
            ),
        ],
        max_entradas=4,
    ),
    _accion(
        "crear_calendario",
        "Operaciones",
        "Crear un calendario",
        "Genera una tabla de calendario, una fila por día (por hora "
        "en el tarifario), entre las fechas que digas y con su "
        "procedencia en cada fila: nombre, ámbito, vigencia, fuente "
        "y versión. Tipos: laboral con tus festivos y cierres por "
        "tramo, turnos que se repiten con minutos planificados, "
        "periodos tarifarios P1–P6 como ejemplo ilustrativo no "
        "normativo, escolar por trimestres y ejercicio que no "
        "empieza en enero. No trae festivos de la casa ni fechas "
        "oficiales: los festivos los escribes tú o importas tu "
        "calendario como archivo y lo aplicas con «Aplicar un "
        "calendario». Lo que el calendario no dice no se supone: sin "
        "regla de días laborables declarada, un día queda sin "
        "comprobar, no laborable por defecto. Si dos festivos o "
        "tramos se solapan el mismo día, el aviso lo cuenta y la "
        "fila lleva ambos nombres.",
        "Festivos de tu localidad en 2027 para contar días laborables "
        "y ver qué vencimientos caen en festivo.",
        "📅",
        0,
        [
            _parametro(
                "nombre",
                "Nombre del calendario",
                "texto",
                por_defecto="Mi calendario",
                ayuda="Por ejemplo «Festivos de mi localidad 2027». "
                "Viaja en cada fila para saber qué calendario se aplicó.",
            ),
            _parametro(
                "ambito",
                "Ámbito (localidad, centro, convenio…)",
                "texto",
                por_defecto="",
                ayuda="A quién aplica: tu localidad, un centro, un convenio. Vacío si es general.",
            ),
            _parametro(
                "tipo_calendario",
                "Tipo de calendario",
                "seleccion",
                opciones=_opciones(
                    ("laboral", "laboral con festivos"),
                    ("turnos", "turnos que se repiten"),
                    ("tarifario", "periodos tarifarios P1–P6 (ejemplo ilustrativo)"),
                    ("escolar", "escolar por trimestres"),
                    ("ejercicio", "ejercicio que no empieza en enero"),
                ),
                por_defecto="laboral",
                ayuda="El tarifario y el escolar son estructuras de "
                "ejemplo: ajusta festivos y tramos a tu sitio antes "
                "de usarlos para decidir.",
            ),
            _parametro(
                "desde",
                "Desde (fecha)",
                "texto",
                por_defecto="",
                ayuda="Primera fecha del calendario, por ejemplo "
                "01/01/2027. Es también el inicio de su vigencia.",
            ),
            _parametro(
                "hasta",
                "Hasta (fecha)",
                "texto",
                por_defecto="",
                ayuda="Última fecha, por ejemplo 31/12/2027. Fuera de "
                "la vigencia, aplicar el calendario avisa de que esos "
                "días quedan sin comprobar.",
            ),
            _parametro(
                "dias_laborables",
                "Días laborables de la semana",
                "seleccion",
                opciones=_opciones(
                    ("lunes_viernes", "de lunes a viernes"),
                    ("lunes_sabado", "de lunes a sábado"),
                    ("todos", "todos los días"),
                    ("sin_declarar", "sin declarar (solo cuentan festivos y tramos)"),
                ),
                por_defecto="lunes_viernes",
                ayuda="La regla queda escrita aquí, no supuesta: si "
                "tu convenio trabaja el sábado, dilo. «Sin declarar» "
                "deja cada día sin comprobar salvo festivo o cierre.",
            ),
            _parametro(
                "festivos",
                "Festivos y tramos (uno por línea o separados por ;)",
                "texto",
                por_defecto="",
                ayuda="Por ejemplo: 01/01/2027 Año Nuevo; "
                "06/01/2027 Reyes; 01/08/2027..15/08/2027 Cierre de "
                "agosto. Un tramo se expande a una fila por día.",
            ),
            _parametro(
                "patron_turnos",
                "Patrón de turnos que se repite",
                "texto",
                por_defecto="mañana, mañana, tarde, tarde, noche, noche, descanso, descanso",
                ayuda="Solo en turnos: se repite desde la fecha de "
                "inicio. «Descanso» no es laborable; el resto sí.",
            ),
            _parametro(
                "minutos_turno",
                "Minutos de turno",
                "numero",
                por_defecto=480,
                ayuda="Solo en turnos: duración del turno para los "
                "minutos planificados del día (tiempo de planta).",
            ),
            _parametro(
                "minutos_descanso",
                "Minutos de descanso dentro del turno",
                "numero",
                por_defecto=30,
                ayuda="Se restan del turno: 480 − 30 = 450 minutos planificados por día trabajado.",
            ),
            _parametro(
                "inicio_ejercicio",
                "El ejercicio empieza el (día/mes)",
                "texto",
                por_defecto="01/07",
                ayuda="Solo en ejercicio: por ejemplo 01/07 si tu ejercicio va de julio a junio.",
            ),
            _parametro(
                "fuente",
                "Fuente de las fechas",
                "texto",
                por_defecto="",
                ayuda="De dónde salieron: «boletín de mi comunidad, "
                "consultado en enero» o «hoja de la asesoría». Vacío "
                "queda «sin fuente declarada» a la vista; nunca se "
                "llama oficial a lo que no lo declara.",
            ),
            _parametro(
                "version",
                "Versión del calendario",
                "texto",
                por_defecto="1",
                ayuda="Si corriges festivos, sube la versión: el "
                "flujo guardado dice qué versión aplicó.",
            ),
        ],
    ),
    _accion(
        "aplicar_calendario",
        "Unir tablas",
        "Aplicar un calendario",
        "Cruza tus datos con una tabla de calendario (la de «Crear "
        "un calendario» o la tuya importada en CSV o Excel con una "
        "columna de fecha y, si las trae, nombre, tipo, es "
        "laborable, periodo y ámbito) y marca cada fila: si es "
        "laborable, el nombre y tipo del día y su periodo. Por "
        "defecto marca y no quita nada; excluir los no laborables "
        "es una opción y el aviso dice cuántas filas se excluyeron. "
        "Una fecha fuera del calendario queda «sin comprobar», "
        "nunca laborable por defecto, y el aviso cuenta los huecos "
        "de cobertura. Si el calendario se contradice ese día "
        "(dos capas o dos filas distintas), la fila sale marcada "
        "«conflicto en el calendario» y no se elige en silencio. "
        "Puedes desplazar la fecha al siguiente o anterior día "
        "laborable en una columna nueva, con la original intacta, "
        "y contar los días laborables entre dos fechas de la fila.",
        "Vencimientos que caen en festivo, días laborables de unas "
        "vacaciones o el periodo P1–P6 de cada hora de consumo.",
        "🗓",
        2,
        [
            _parametro(
                "columna",
                "Columna con la fecha en tus datos",
                "columna",
                tipos_columna=["fecha", "fecha_hora", "texto"],
                ayuda="La fecha que se comprueba contra el calendario.",
            ),
            _parametro(
                "fecha_secundaria",
                "Columna de fecha en el calendario",
                "columna",
                tipos_columna=["fecha", "fecha_hora", "texto"],
                opcional=True,
                etiqueta_vacia="La que se llame «fecha»",
                ayuda="Vacío: se usa la columna «fecha» del "
                "calendario. Si tu calendario importado la llama "
                "«día» o «festivo», elígela aquí.",
            ),
            _parametro(
                "ambito",
                "Aplicar solo el ámbito…",
                "texto",
                por_defecto="",
                ayuda="Si el calendario lleva varias localidades o "
                "centros en su columna «ámbito», escribe el tuyo. "
                "Vacío: se aplican todos y una contradicción entre "
                "ámbitos sale como conflicto.",
            ),
            _parametro(
                "modo",
                "Qué hacer con los días no laborables",
                "seleccion",
                opciones=_opciones(
                    ("marcar", "marcarlos y conservar todas las filas"),
                    ("excluir", "excluir las filas de días no laborables"),
                ),
                por_defecto="marcar",
                ayuda="Marcar es lo seguro: excluir esconde "
                "esperados. Lo sin comprobar nunca se excluye.",
            ),
            _parametro(
                "desplazar",
                "Si cae en no laborable, la fecha ajustada va…",
                "seleccion",
                opciones=_opciones(
                    ("no", "sin desplazar"),
                    ("siguiente", "al siguiente día laborable"),
                    ("anterior", "al anterior día laborable"),
                ),
                por_defecto="no",
                ayuda="Añade «fecha ajustada» sin tocar la original. "
                "Si el calendario no llega a un laborable, queda "
                "vacía y el aviso lo cuenta: nunca se inventa.",
            ),
            _parametro(
                "columna_hasta",
                "Contar días laborables hasta esta otra fecha",
                "columna",
                tipos_columna=["fecha", "fecha_hora", "texto"],
                opcional=True,
                etiqueta_vacia="Sin conteo entre fechas",
                ayuda="Por ejemplo vacaciones desde/hasta: añade "
                "los días laborables entre ambas, contando los dos "
                "extremos, y los días sin comprobar del rango.",
            ),
        ],
    ),
    _accion(
        "coste_receta_producto",
        "Operaciones",
        "Coste de una receta o producto",
        "Calcula el coste de un plato o producto sumando todo lo que "
        "cuelga de él: la primera tabla dice qué lleva cada cosa "
        "(padre, hijo y cantidad) y la segunda trae los artículos con "
        "su precio y su unidad. Una sub-receta se valora una vez y se "
        "cuenta en cada uso: si dos platos llevan la misma salsa, su "
        "coste entra en los dos. Si un semielaborado tiene precio de "
        "compra y también receta, eliges cuál manda; nunca se suman "
        "los dos. Ingrediente sin precio: el coste sale parcial y "
        "declarado, nunca como total bueno. Un ciclo («la salsa se "
        "contiene a sí misma») va a la salida de error con su camino.",
        "Coste del plato de pasta con su salsa: 1,86 € de ingredientes.",
        "🍳",
        2,
        [
            _parametro("columna_padre", "Columna del producto o plato", "columna"),
            _parametro("columna_hijo", "Columna del ingrediente o componente", "columna"),
            _parametro(
                "columna_cantidad",
                "Columna de la cantidad por unidad",
                "columna",
                tipos_columna=["entero", "numero", "texto"],
                opcional=True,
                etiqueta_vacia="1 por cada uso",
                ayuda="Cuánto ingrediente lleva una unidad del plato, "
                "por ejemplo 0,12 kg de pasta por plato.",
            ),
            _parametro(
                "columna_unidad",
                "Columna de la unidad de esa cantidad",
                "columna",
                tipos_columna=["texto"],
                opcional=True,
                etiqueta_vacia="Sin unidad declarada",
                ayuda="kg, g, l, ml… Si la receta va en gramos y el "
                "precio en kilos, se convierte; mezclar sin declarar, "
                "a error.",
            ),
            _parametro(
                "columna_merma",
                "Columna de la merma (%)",
                "columna",
                tipos_columna=["entero", "numero", "porcentaje", "texto"],
                opcional=True,
                etiqueta_vacia="Sin merma",
                ayuda="Lo que se pierde al preparar: con 20 % de "
                "merma, para 0,8 kg útiles hay que tener 1 kg. "
                "Declarada, nunca escondida en la cantidad.",
            ),
            _parametro(
                "columna_articulo_secundaria",
                "Columna del artículo en la tabla de precios",
                "columna",
            ),
            _parametro(
                "columna_precio_secundaria",
                "Columna del precio de compra",
                "columna",
                tipos_columna=["entero", "numero", "texto"],
                opcional=True,
                etiqueta_vacia="Sin precios (solo receta)",
                ayuda="Precio por unidad. Vacío en un semielaborado que se fabrica con su receta.",
            ),
            _parametro(
                "columna_unidad_secundaria",
                "Columna de la unidad del artículo",
                "columna",
                tipos_columna=["texto"],
                opcional=True,
                etiqueta_vacia="Sin unidad declarada",
                ayuda="La unidad en la que van el precio y la salida "
                "de la receta: la salsa se hace por litro, el queso "
                "se compra por kilo.",
            ),
            _parametro(
                "columna_coste_propio_secundaria",
                "Columna del coste propio por unidad",
                "columna",
                tipos_columna=["entero", "numero", "texto"],
                opcional=True,
                etiqueta_vacia="Sin coste propio",
                ayuda="Mano de obra o coste añadido de fabricar una "
                "unidad, declarado aparte de los ingredientes.",
            ),
            _parametro(
                "que_manda",
                "Si algo tiene precio y también receta, manda…",
                "seleccion",
                opciones=_opciones(
                    ("calculado", "la receta (coste calculado)"),
                    ("comprado", "el precio de compra"),
                ),
                por_defecto="calculado",
                ayuda="Sumar los dos sería contar dos veces lo mismo.",
            ),
            _parametro(
                "alcance",
                "Calcular el coste de…",
                "seleccion",
                opciones=_opciones(
                    ("productos", "los productos finales"),
                    ("todos", "todo, también las sub-recetas"),
                ),
                por_defecto="productos",
            ),
            _parametro(
                "profundidad_maxima",
                "Profundidad máxima (niveles)",
                "numero",
                por_defecto=20,
            ),
        ],
    ),
    _accion(
        "necesidades_fabricar_comprar",
        "Operaciones",
        "Qué necesito fabricar o comprar",
        "Explota la lista de materiales de un pedido hasta la última "
        "pieza: la primera tabla dice qué lleva cada producto y la "
        "segunda trae los artículos con su almacén. Lo que se repite "
        "se suma por cada uso (50 bicicletas piden 100 ruedas y "
        "3.600 radios), el almacén descuenta en cada nivel —si ya "
        "hay ruedas hechas, sus piezas solo se piden por las que "
        "faltan fabricar— y sale necesidad bruta, en almacén y a "
        "comprar. Es explosión de necesidades, no planificación: sin "
        "plazos de entrega, capacidad ni lote mínimo.",
        "Fabricar 50 bicicletas: a comprar 30 llantas y 38 cuadros.",
        "🏭",
        2,
        [
            _parametro("producto", "Producto del pedido", "texto", por_defecto=""),
            _parametro(
                "cantidad_pedida",
                "Cantidad pedida",
                "numero",
                por_defecto=1,
            ),
            _parametro(
                "unidad_pedida",
                "Unidad del pedido",
                "texto",
                por_defecto="",
                ayuda="Vacío: la unidad del artículo. Escríbela si "
                "pides en otra, por ejemplo docenas.",
            ),
            _parametro("columna_padre", "Columna del producto", "columna"),
            _parametro("columna_hijo", "Columna del componente", "columna"),
            _parametro(
                "columna_cantidad",
                "Columna de la cantidad por unidad",
                "columna",
                tipos_columna=["entero", "numero", "texto"],
                opcional=True,
                etiqueta_vacia="1 por cada uso",
            ),
            _parametro(
                "columna_unidad",
                "Columna de la unidad de esa cantidad",
                "columna",
                tipos_columna=["texto"],
                opcional=True,
                etiqueta_vacia="Sin unidad declarada",
            ),
            _parametro(
                "columna_merma",
                "Columna de la merma o desperdicio (%)",
                "columna",
                tipos_columna=["entero", "numero", "porcentaje", "texto"],
                opcional=True,
                etiqueta_vacia="Sin merma",
            ),
            _parametro(
                "columna_articulo_secundaria",
                "Columna del artículo en la tabla de almacén",
                "columna",
            ),
            _parametro(
                "columna_almacen_secundaria",
                "Columna de existencias en almacén",
                "columna",
                tipos_columna=["entero", "numero", "texto"],
                opcional=True,
                etiqueta_vacia="Sin almacén (todo a comprar)",
            ),
            _parametro(
                "columna_unidad_secundaria",
                "Columna de la unidad del artículo",
                "columna",
                tipos_columna=["texto"],
                opcional=True,
                etiqueta_vacia="Sin unidad declarada",
            ),
            _parametro(
                "columna_precio_secundaria",
                "Columna del precio (para valorar lo que falta)",
                "columna",
                tipos_columna=["entero", "numero", "texto"],
                opcional=True,
                etiqueta_vacia="Sin valorar",
            ),
            _parametro(
                "descontar_almacen",
                "Descontar el almacén en cada nivel",
                "seleccion",
                opciones=_opciones(
                    ("si", "sí: lo que ya hay no se fabrica ni se compra"),
                    ("no", "no: necesidad bruta de todo"),
                ),
                por_defecto="si",
            ),
            _parametro(
                "alcance",
                "Enseñar…",
                "seleccion",
                opciones=_opciones(
                    ("compradas", "solo las piezas a comprar"),
                    ("todo", "todo, también lo que se fabrica"),
                ),
                por_defecto="compradas",
            ),
            _parametro(
                "profundidad_maxima",
                "Profundidad máxima (niveles)",
                "numero",
                por_defecto=20,
            ),
        ],
    ),
    _accion(
        "organigrama_categorias",
        "Operaciones",
        "Organigrama y categorías",
        "De una tabla de personas con su jefe (o categorías con su "
        "categoría madre) saca la ruta completa («Dirección › Ventas "
        "› Comercial 1»), el nivel, cuántos dependen de cada uno "
        "directamente y en total, y la suma de lo que cuelga: el "
        "coste del equipo o las ventas de la categoría con sus "
        "subcategorías. Quien tiene un jefe que no está en la tabla "
        "queda marcado como huérfano, sin inventar una raíz; quien "
        "aparece dos veces con dos jefes va a error, no se elige un "
        "jefe en silencio; un ciclo de jefes va a error con su camino.",
        "Equipo de Ventas: 9.900 €/mes con sus dos comerciales.",
        "🌳",
        1,
        [
            _parametro("columna_nombre", "Columna de la persona o categoría", "columna"),
            _parametro(
                "columna_padre",
                "Columna de quién depende (jefe o categoría madre)",
                "columna",
                ayuda="Vacío en quien no depende de nadie: la raíz.",
            ),
            _parametro(
                "columna_valor",
                "Columna a sumar de lo que cuelga",
                "columna",
                tipos_columna=["entero", "numero", "texto"],
                opcional=True,
                etiqueta_vacia="Sin suma (solo ruta y conteos)",
                ayuda="Coste mensual de cada persona, ventas de cada categoría…",
            ),
            _parametro(
                "suma_incluye_propio",
                "La suma incluye…",
                "seleccion",
                opciones=_opciones(
                    ("si", "a la persona y a todo su equipo"),
                    ("no", "solo a los que cuelgan de ella"),
                ),
                por_defecto="si",
            ),
            _parametro(
                "profundidad_maxima",
                "Profundidad máxima (niveles)",
                "numero",
                por_defecto=20,
            ),
        ],
    ),
    # --- Operaciones: Avanzado (1) ---
    _accion(
        "mi_codigo_python",
        "Operaciones",
        "Mi código Python",
        "Paso avanzado: escribe tu transformación en Python con pandas, "
        "como el script de Spoon/Kettle. Contrato estricto: entra una "
        "tabla en «datos» (un DataFrame, con «pd» y «np» cargados) y "
        "sale una tabla en «resultado» (otro DataFrame). Sin archivos, "
        "sin red y sin sistema operativo: el código corre en un proceso "
        "aislado con límites de tiempo y memoria, y si falla, el error "
        "queda en este paso y el resto del flujo sigue igual. Las "
        "cuentas dicen cuántas filas entraron, cuántas salieron y "
        "cuántas quedaron apartadas.",
        '«resultado = datos[datos["importe"] > 100]» se queda con las '
        "filas de importe mayor que 100.",
        "Py",
        1,
        [
            _parametro(
                "codigo",
                "Tu código Python (con pandas)",
                "codigo",
                por_defecto=PLANTILLA_CODIGO_PYTHON,
                ayuda="Entra «datos» y debe salir «resultado», una tabla. "
                "Sin archivos, red ni sistema; solo pandas, numpy y "
                "módulos seguros. La previa no corre al teclear: pulsa "
                "«Probar mi código con la muestra».",
            )
        ],
        avanzado=True,
    ),
    # --- Retiradas: fuera del menú, ejecutables para flujos guardados ---
    _accion(
        "eliminar_filas",
        "Limpiar",
        "Eliminar filas",
        "Quita las filas que digas por su número, contando desde 1 en el orden actual.",
        "Eliminar «2, 3» quita la segunda y la tercera fila.",
        "✕",
        1,
        [
            _parametro(
                "filas",
                "Filas a eliminar",
                "texto",
                ayuda="Números de fila separados por comas, por ejemplo: 2, 3.",
            )
        ],
        retirada=True,
    ),
    _accion(
        "quitar_espacios_dobles",
        "Limpiar",
        "Quitar espacios dobles",
        "Deja un solo espacio entre palabras en una columna.",
        "«Ana  Torres» pasa a «Ana Torres».",
        "␣",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"])],
        retirada=True,
    ),
    _accion(
        "minusculas",
        "Limpiar",
        "Pasar a minúsculas",
        "Pasa los textos de una columna a minúsculas.",
        "«JUAN@EJEMPLO.COM» pasa a «juan@ejemplo.com».",
        "aa",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"])],
        retirada=True,
    ),
    _accion(
        "extraer_anno",
        "Operaciones",
        "Quedarse con el año",
        "De una fecha saca solo el año y lo deja en la misma columna.",
        "«2026-01-05» pasa a 2026.",
        "🗓",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["fecha", "fecha_hora"])],
        retirada=True,
    ),
    _accion(
        "extraer_mes",
        "Operaciones",
        "Quedarse con el mes",
        "De una fecha saca solo el mes (1 a 12) y lo deja en la misma columna.",
        "«2026-01-05» pasa a 1.",
        "🗓",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["fecha", "fecha_hora"])],
        retirada=True,
    ),
    _accion(
        "extraer_dia",
        "Operaciones",
        "Quedarse con el día",
        "De una fecha saca solo el día (1 a 31) y lo deja en la misma columna.",
        "«2026-01-05» pasa a 5.",
        "🗓",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["fecha", "fecha_hora"])],
        retirada=True,
    ),
    _accion(
        "anadir_id",
        "Operaciones",
        "Añadir Id",
        "Añade una columna de identificador 1, 2, 3… como primera columna.",
        "Cada fila con su número único empezando en 1.",
        "#",
        1,
        [_parametro("nombre", "Nombre de la columna", "texto", por_defecto="id")],
        retirada=True,
    ),
    _accion(
        "anadir_numero_fila",
        "Operaciones",
        "Añadir número de fila",
        "Añade el número de fila 1, 2, 3… como última columna.",
        "Para saber en qué posición venía cada fila.",
        "№",
        1,
        [_parametro("nombre", "Nombre de la columna", "texto", por_defecto="nº de fila")],
        retirada=True,
    ),
    _accion(
        "absoluto",
        "Operaciones",
        "Valor absoluto",
        "Quita el signo a los números de una columna.",
        "«-5» pasa a 5.",
        "|x|",
        1,
        [
            _parametro(
                "columna",
                "Columna",
                "columna",
                tipos_columna=["entero", "numero", "porcentaje", "duracion"],
            )
        ],
        retirada=True,
    ),
    _accion(
        "invertir",
        "Operaciones",
        "Invertir sí/no",
        "Cambia sí por no y no por sí en una columna.",
        "«sí» pasa a «no».",
        "⇄",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["si_no"])],
        retirada=True,
    ),
    _accion(
        "columna_por_ejemplos",
        "Operaciones",
        "Columna por ejemplos",
        "Crea una columna nueva a partir de 2 o 3 ejemplos de cómo la quieres: "
        "la app deduce la transformación y la aplica a todas las filas. "
        "Si no puede deducirla con seguridad, lo dice y no inventa nada.",
        "Escribes «LUCÍA FERNÁNDEZ» para la primera fila y deduce poner «nombre» en mayúsculas.",
        "✎",
        1,
        [
            _parametro("nueva_columna", "Nombre de la columna nueva", "texto", por_defecto="nueva"),
            _parametro(
                "ejemplos",
                "Ejemplos",
                "ejemplos",
                ayuda="Qué quieres ver en las primeras filas.",
            ),
        ],
        retirada=True,
    ),
)

# Subgrupo de cada acción dentro de su grupo, para las columnas del panel
# superior (rediseño fase 5). Solo presentación: no cambia qué hace cada
# acción ni su posición en el catálogo.
_SUBGRUPOS: dict[str, str] = {
    # Limpiar
    "filtrar": "Filas",
    "quitar_duplicados": "Filas",
    "quitar_filas_vacias": "Filas",
    "quitar_filas_con_celdas_vacias": "Filas",
    "quitar_filas_con_errores": "Filas",
    "eliminar_filas": "Filas",
    "cambiar_tipo": "Valores",
    "rellenar_vacios": "Valores",
    "comprobar_datos": "Valores",
    "comprobar_calidad": "Valores",
    "recortar_espacios": "Texto",
    "buscar_reemplazar": "Texto",
    "modificar_unico_valor": "Valores",
    "ver_filas_con_errores": "Filas",
    "mayusculas": "Texto",
    "quitar_acentos": "Texto",
    "quitar_espacios_dobles": "Texto",
    "minusculas": "Texto",
    # Unir tablas
    "unir_tablas": "Tablas",
    "buscar_en_otra": "Tablas",
    "buscar_parecidos": "Tablas",
    "valor_vigente_fecha": "Tablas",
    "filas_sin_pareja": "Tablas",
    "generar_esperadas": "Tablas",
    "apilar": "Tablas",
    "mapear": "Tablas",
    # Operaciones
    "calculadora": "Crear columnas",
    "columna_segun_condicion": "Crear columnas",
    "columna_valor_fijo": "Crear columnas",
    "unir_columnas": "Crear columnas",
    "dividir_columna": "Crear columnas",
    "parte_texto": "Crear columnas",
    "sacar_parte_fecha": "Crear columnas",
    "calcular_fechas": "Crear columnas",
    "modificar_valor": "Crear columnas",
    "redondear": "Crear columnas",
    "numerar_filas": "Crear columnas",
    "extraer_anno": "Crear columnas",
    "extraer_mes": "Crear columnas",
    "extraer_dia": "Crear columnas",
    "anadir_id": "Crear columnas",
    "anadir_numero_fila": "Crear columnas",
    "absoluto": "Crear columnas",
    "invertir": "Crear columnas",
    "columna_por_ejemplos": "Crear columnas",
    "seleccionar_renombrar": "Dar forma",
    "eliminar_columna": "Dar forma",
    "ordenar": "Dar forma",
    "columnas_a_filas": "Dar forma",
    "filas_a_columnas": "Dar forma",
    "tomar_muestra": "Dar forma",
    "duplicar_tabla": "Dar forma",
    "agrupar_resumir": "Resumir",
    "historico_cambios": "Resumir",
    "detectar_solapes": "Resumir",
    "repartir_total": "Resumir",
    "acumulado_media_movil": "Resumir",
    "ultima_fila_grupo": "Resumir",
    "comparar_cantidades": "Resumir",
    "vencimientos_caducidades": "Resumir",
    "consumo_entre_lecturas": "Resumir",
    "repetir_por_cada": "Resumir",
    "convertir_unidades": "Crear columnas",
    "crear_calendario": "Resumir",
    "aplicar_calendario": "Tablas",
    "coste_receta_producto": "Recetas y jerarquías",
    "necesidades_fabricar_comprar": "Recetas y jerarquías",
    "organigrama_categorias": "Recetas y jerarquías",
    "mi_codigo_python": "Avanzado",
}

# Palabras con las que la gente busca cada acción sin saber su nombre
# (rediseño fase 5): lenguaje de tarea, de Excel y nombres antiguos. El
# buscador del panel superior las usa y dice con cuál ha coincidido.
_SINONIMOS: dict[str, tuple[str, ...]] = {
    "repetir_por_cada": (
        "repetir",
        "por cada cliente",
        "por cada portal",
        "por cada obra",
        "caja",
        "repetir pasos",
        "mismo paso para cada",
    ),
    "filtrar": ("quedarme con", "condicion", "solo las que", "filtro", "vencidas"),
    "quitar_duplicados": ("duplicados", "repetidos", "unicos"),
    "quitar_filas_vacias": ("filas vacias", "en blanco"),
    "quitar_filas_con_celdas_vacias": (
        "incompletas",
        "celdas vacias",
        "huecos",
        "quitar filas con celdas vacias",
    ),
    "cambiar_tipo": (
        "convertir",
        "pasar a numero",
        "pasar a fecha",
        "tipo",
        "duracion",
        "horas",
        "minutos",
    ),
    "recortar_espacios": (
        "espacios",
        "limpiar espacios",
        "trim",
        "recortar espacios",
        "espacios dobles",
    ),
    "buscar_reemplazar": ("sustituir", "reemplazar", "cambiar texto"),
    "ver_filas_con_errores": (
        "errores",
        "filas con errores",
        "ver errores",
        "write to log",
        "no hace nada",
        "error handling",
        "dirigir errores",
        "exportar errores",
        "motivo del error",
    ),
    "modificar_unico_valor": (
        "cambiar valores",
        "modificar un unico valor",
        "modificar un valor",
        "cambiar un valor",
        "un unico valor",
        "una sola celda",
        "corregir una celda",
        "editar una celda",
        "corregir un dato",
        "cambiar una fila",
        "modificar",
    ),
    "rellenar_vacios": ("rellenar huecos", "vacios", "completar"),
    "mayusculas": (
        "capitalizar",
        "mayusculas",
        "minusculas",
        "titulo",
        "nompropio",
        "proper",
        "pasar a mayusculas",
        "pasar a minusculas",
    ),
    "quitar_acentos": ("tildes", "acentos", "diacriticos"),
    "quitar_filas_con_errores": ("errores", "apartar errores", "no encajan"),
    "comprobar_calidad": (
        "calidad",
        "reglas de negocio",
        "reglas de calidad",
        "data validator",
        "obligatorio",
        "rango",
        "valores permitidos",
        "patron",
        "motivo",
        "severidad",
    ),
    "unir_tablas": (
        "cruzar",
        "join",
        "relacionar",
        "unir",
        "conciliar",
        "conciliacion",
        "banco",
        "rangos",
        "presupuesto",
        "cartera demanda",
        "elegir columnas de la otra tabla",
        "columnas que se añaden",
    ),
    "buscar_en_otra": ("buscarv", "vlookup", "buscarx", "traer", "buscar", "unir"),
    "buscar_parecidos": (
        "parecidos",
        "nombres parecidos",
        "casi igual",
        "fuzzy",
        "matching",
        "duplicados parecidos",
        "mismo cliente",
        "errores de nombre",
        "abreviaturas",
    ),
    "valor_vigente_fecha": (
        "vigente en la fecha",
        "precio vigente",
        "tarifa vigente",
        "precio de entonces",
        "valor en esa fecha",
        "as of",
        "asof",
        "precio historico",
        "que valia",
    ),
    "filas_sin_pareja": (
        "sin pareja",
        "sin coincidencia",
        "lo que falta",
        "esperado que falta",
        "quien no ha pagado",
        "sin pago",
        "anti join",
        "antijoin",
        "no estan en",
        "faltantes",
    ),
    "generar_esperadas": (
        "esperadas",
        "combinaciones",
        "cada cliente cada mes",
        "cliente por mes",
        "lo que deberia llegar",
        "generar filas",
    ),
    "apilar": (
        "juntar meses",
        "juntar",
        "una debajo de otra",
        "unir",
        "apilar tablas",
        "apilar varias tablas",
    ),
    "mapear": (
        "volcar en otra tabla",
        "volcar",
        "volcar filas",
        "añadir filas a otra tabla",
        "anadir filas",
        "importar filas a otra tabla",
        "mapear tabla",
        "mapear",
        "mapeo de columnas",
        "encajar",
        "adaptar esquema",
        "viajera",
        "receptora",
        "formato destino",
        "descartar columnas no especificadas",
    ),
    "calculadora": ("iva", "calcular", "formula", "porcentaje", "sumar columnas", "abs", "signo"),
    "columna_segun_condicion": (
        "si",
        "condicion",
        "clasificar",
        "vencida",
        "segun",
        "estado",
        "si entonces",
    ),
    "columna_valor_fijo": ("constante", "valor fijo", "fijo", "mes", "columna nueva"),
    "unir_columnas": ("juntar columnas", "concatenar", "pegar columnas", "unir dos columnas"),
    "dividir_columna": ("separar", "partir", "dividir", "dividir una columna en dos"),
    "parte_texto": (
        "trozo",
        "parte del texto",
        "izquierda",
        "derecha",
        "antes de",
        "despues de",
        "dominio",
        "serie",
        "extraer texto",
    ),
    "sacar_parte_fecha": ("año", "mes", "dia", "trimestre", "fecha", "quedarse con el año"),
    "calcular_fechas": (
        "vencimiento",
        "dias",
        "sumar dias",
        "diferencia de fechas",
        "fin de mes",
        "plazo",
        "calcular fechas",
    ),
    "modificar_valor": (
        "modificar valor",
        "operar con dos valores",
        "sumar dos celdas",
        "sumar celdas",
        "valor de una fila",
        "celda destino",
        "porcentaje de cambio",
        "dias entre dos celdas",
        "unir dos textos",
        "total en una fila",
        "rellenar una celda calculando",
    ),
    "redondear": ("decimales", "redondeo"),
    "numerar_filas": ("numerar", "numero de fila", "identificador", "clave", "id", "añadir id"),
    "seleccionar_renombrar": (
        "renombrar",
        "elegir columnas",
        "quedarse con columnas",
        "reordenar",
    ),
    "eliminar_columna": (
        "eliminar columnas",
        "eliminar varias columnas",
        "eliminar una columna",
        "eliminar columna",
        "borrar una columna",
        "borrar columna",
        "quitar una columna",
        "quitar columna",
        "suprimir columna",
        "drop column",
    ),
    "ordenar": ("clasificar", "de mayor a menor", "de menor a mayor", "orden"),
    "columnas_a_filas": ("despivotar", "unpivot", "meses a filas", "columnas a filas"),
    "filas_a_columnas": ("pivotar", "tabla dinamica", "pivot", "filas a columnas"),
    "tomar_muestra": ("muestra", "probar con pocos", "primeras filas", "tomar una muestra"),
    "duplicar_tabla": ("copiar tabla", "rama", "duplicar"),
    "agrupar_resumir": (
        "total por",
        "sumar por",
        "resumen",
        "agrupar",
        "media por",
        "distintos",
        "mediana",
        "percentil",
        "media ponderada",
        "ponderada",
    ),
    "historico_cambios": (
        "historico",
        "scd2",
        "versiones",
        "vigente",
        "valido desde",
        "cambios en el tiempo",
        "fotos mensuales",
        "como era antes",
    ),
    "detectar_solapes": (
        "solapes",
        "solapados",
        "se pisan",
        "doble reserva",
        "turnos solapados",
        "reservas a la vez",
        "conflictos de horario",
        "intervalos",
        "overlap",
    ),
    "repartir_total": (
        "prorrateo",
        "prorratear",
        "repartir",
        "reparto proporcional",
        "repartir un coste",
        "coste comun",
        "segun el peso",
        "proporcional",
        "asignar coste",
    ),
    "acumulado_media_movil": (
        "acumulado",
        "media movil",
        "suma movil",
        "ventana movil",
        "ultimos meses",
        "ultimos dias",
        "tendencia",
        "variacion",
        "serie temporal",
        "rolling",
        "running total",
    ),
    "ultima_fila_grupo": (
        "ultima fila",
        "ultimo registro",
        "ultimo por grupo",
        "ultimo de cada",
        "primera fila",
        "primer registro",
        "mas reciente",
        "foto mas reciente",
        "ultimo pedido",
        "una fila por grupo",
        "una por cliente",
        "quedarse con la ultima",
        "latest per group",
    ),
    "comparar_cantidades": (
        "arqueo",
        "caja diaria",
        "tolerancia redondeo",
        "diferencia de redondeo",
        "cuadra",
        "no cuadra",
        "esperado contra real",
        "comparar cantidades",
        "descuadre",
    ),
    "convertir_unidades": (
        "unidades",
        "gramos a kilos",
        "kilos a gramos",
        "litros",
        "metros cubicos",
        "hectareas",
        "kilovatios",
        "kwh",
        "cajas a unidades",
        "docenas",
        "pasar a kilos",
        "conversion de unidades",
    ),
    "vencimientos_caducidades": (
        "caducidad",
        "caducidades",
        "vencimientos",
        "vence",
        "vencido",
        "caducado",
        "renovacion",
        "renovar",
        "alerta vencimiento",
        "documentos caducados",
        "expiry",
    ),
    "consumo_entre_lecturas": (
        "consumo",
        "contador",
        "lecturas",
        "kwh",
        "consumo entre lecturas",
        "lectura acumulada",
        "reinicio contador",
        "vuelta contador",
    ),
    "crear_calendario": (
        "calendario",
        "festivos",
        "dias laborables",
        "laborables",
        "turnos",
        "tarifario",
        "periodo tarifario",
        "p1",
        "p6",
        "escolar",
        "trimestre escolar",
        "ejercicio",
        "crear calendario",
    ),
    "aplicar_calendario": (
        "calendario",
        "festivos",
        "dias laborables",
        "es laborable",
        "aplicar calendario",
        "periodo",
        "desplazar vencimiento",
    ),
    "coste_receta_producto": (
        "escandallo",
        "food cost",
        "coste plato",
        "coste receta",
        "receta",
        "ingredientes",
        "bom",
        "coste producto",
        "merma",
    ),
    "necesidades_fabricar_comprar": (
        "necesidades",
        "mrp",
        "que compro",
        "explosion",
        "lista de materiales",
        "bom",
        "fabricar",
        "a comprar",
        "almacen",
    ),
    "organigrama_categorias": (
        "organigrama",
        "jefe",
        "categorias",
        "depende de",
        "jerarquia",
        "subordinados",
        "equipo",
        "ruta",
    ),
    "mi_codigo_python": (
        "python",
        "pandas",
        "codigo",
        "script",
        "programar",
        "avanzado",
        "dataframe",
    ),
    "eliminar_filas": ("borrar filas", "quitar filas por numero"),
    "quitar_espacios_dobles": ("espacios dobles", "limpiar espacios"),
    "minusculas": ("capitalizar", "minusculas"),
    "extraer_anno": ("año", "fecha", "trimestre"),
    "extraer_mes": ("mes", "fecha", "trimestre"),
    "extraer_dia": ("dia", "fecha"),
    "anadir_id": ("identificador", "clave", "id"),
    "anadir_numero_fila": ("numerar", "numero de fila"),
    "comprobar_datos": (
        "dni",
        "nif",
        "nie",
        "cif",
        "iban",
        "correo",
        "telefono",
        "formato",
        "tipo de dato",
        "validar documento",
    ),
    "absoluto": ("signo", "positivo", "valor absoluto"),
    "invertir": ("si no", "invertir", "contrario"),
    "columna_por_ejemplos": ("ejemplos", "deducir"),
}

for _accion_catalogo in _CATALOGO:
    _accion_catalogo["subgrupo"] = _SUBGRUPOS.get(_accion_catalogo["id"], "")
    _accion_catalogo["sinonimos"] = list(_SINONIMOS.get(_accion_catalogo["id"], ()))

_POR_ID = {accion["id"]: accion for accion in _CATALOGO}


def catalogo_menu() -> list[dict]:
    """Catálogo agrupado para el menú, en orden de grupos.

    Returns:
        Lista de ``{"grupo": nombre, "acciones": [acción, ...]}`` con los
        grupos Limpiar, Unir tablas y Operaciones y solo las acciones no
        retiradas (copias: mutarlas no afecta al catálogo).
    """
    return [
        {
            "grupo": grupo,
            "acciones": [
                copy.deepcopy(accion)
                for accion in _CATALOGO
                if accion["grupo"] == grupo and not accion["retirada"]
            ],
        }
        for grupo in GRUPOS
    ]


def accion_por_id(id_: str) -> dict:
    """Acción del catálogo por su id.

    Args:
        id_: identificador de la acción.

    Returns:
        Copia del diccionario de la acción.

    Raises:
        ValueError: si la acción no existe, en lenguaje llano.
    """
    accion = _POR_ID.get(id_)
    if accion is None:
        raise ValueError(f"La acción «{id_}» no existe en el menú.")
    return copy.deepcopy(accion)


def existe_accion(id_: object) -> bool:
    """Dice si un id es una acción del catálogo.

    Args:
        id_: identificador a comprobar.

    Returns:
        ``True`` si la acción existe.
    """
    return isinstance(id_, str) and id_ in _POR_ID


# Acciones absorbidas por una fusión: id viejo → (id nuevo, parámetros que
# se añaden, aviso llano). El resultado de ejecutar lo migrado es el mismo
# que el de ejecutar lo viejo.
_FUSIONES: dict[str, tuple[str, dict, str]] = {
    "quitar_espacios_dobles": (
        "recortar_espacios",
        {"modo": "dobles"},
        "«Quitar espacios dobles» ahora es «Limpiar espacios» con el modo "
        "de espacios dobles; el resultado es el mismo.",
    ),
    "minusculas": (
        "mayusculas",
        {"modo": "minusculas"},
        "«Pasar a minúsculas» ahora es «Poner mayúsculas o minúsculas» en "
        "modo minúsculas; el resultado es el mismo.",
    ),
    "extraer_anno": (
        "sacar_parte_fecha",
        {"parte": "anno", "sustituir_original": True},
        "«Quedarse con el año» ahora es «Sacar parte de la fecha». Este "
        "paso guardado conserva su comportamiento de dejar solo el año en "
        "la misma columna; un paso nuevo conserva la fecha y pone el año "
        "en una columna nueva.",
    ),
    "extraer_mes": (
        "sacar_parte_fecha",
        {"parte": "mes", "sustituir_original": True},
        "«Quedarse con el mes» ahora es «Sacar parte de la fecha». Este "
        "paso guardado conserva su comportamiento de dejar solo el mes en "
        "la misma columna; un paso nuevo conserva la fecha y pone el mes "
        "en una columna nueva.",
    ),
    "extraer_dia": (
        "sacar_parte_fecha",
        {"parte": "dia", "sustituir_original": True},
        "«Quedarse con el día» ahora es «Sacar parte de la fecha». Este "
        "paso guardado conserva su comportamiento de dejar solo el día en "
        "la misma columna; un paso nuevo conserva la fecha y pone el día "
        "en una columna nueva.",
    ),
    "anadir_id": (
        "numerar_filas",
        {"modo": "id"},
        "«Añadir Id» ahora es «Numerar filas» al principio; el resultado es el mismo.",
    ),
    "anadir_numero_fila": (
        "numerar_filas",
        {"modo": "numero"},
        "«Añadir número de fila» ahora es «Numerar filas» al final; el resultado es el mismo.",
    ),
}

# Retiradas sin fusión: siguen funcionando tal cual y se recomienda el
# equivalente vigente.
_RETIRADAS_SIN_FUSION: dict[str, str] = {
    "eliminar_filas": (
        "«Eliminar filas» por su número es un paso retirado: sigue "
        "funcionando tal cual, pero el número de fila cambia cada mes. "
        "Lo recomendado es «Filtrar filas» con una condición sobre los datos."
    ),
    "invertir": (
        "«Invertir sí/no» es un paso retirado: sigue funcionando tal "
        "cual. Lo recomendado es «Columna según condición»: si es «sí», "
        "«no», y si no, «sí»."
    ),
    "columna_por_ejemplos": (
        "«Columna por ejemplos» es un paso retirado: sigue funcionando "
        "tal cual. Lo recomendado es el paso simple de cada caso "
        "(«Poner mayúsculas o minúsculas», «Unir columnas», «Sacar parte "
        "de la fecha»…), que se ve y se repite igual cada mes."
    ),
    "absoluto": (
        "«Valor absoluto» es un paso retirado: sigue funcionando tal "
        "cual. Lo recomendado es la «Calculadora» con abs(…), por "
        "ejemplo abs([importe])."
    ),
}


def migrar_accion(accion: str, parametros: dict) -> tuple[str, dict, str | None]:
    """Convierte una acción guardada a su equivalente vigente.

    Args:
        accion: id de la acción guardada.
        parametros: parámetros guardados (no se mutan).

    Returns:
        ``(accion, parametros, aviso)``. Las acciones absorbidas por una
        fusión vuelven como la acción nueva con parámetros equivalentes
        (mismo resultado) y un aviso llano de qué se convirtió. Las
        retiradas sin fusión vuelven tal cual, con aviso de que siguen
        funcionando y cuál es el equivalente recomendado. Las vigentes
        vuelven con aviso ``None``.

    Raises:
        TypeError: si la acción no es texto o los parámetros no son un
            diccionario.
        ValueError: si la acción no existe en el catálogo.
    """
    if not isinstance(accion, str):
        raise TypeError(
            "La acción debe ser un texto; se ha recibido " + type(accion).__name__ + "."
        )
    if not isinstance(parametros, dict):
        raise TypeError("Los parámetros deben ser un diccionario.")
    if accion not in _POR_ID:
        raise ValueError(f"La acción «{accion}» no existe en el menú.")
    copia = copy.deepcopy(parametros)
    fusion = _FUSIONES.get(accion)
    if fusion is not None:
        nueva, anadidos, aviso = fusion
        copia.update(anadidos)
        return nueva, copia, aviso
    aviso_retirada = _RETIRADAS_SIN_FUSION.get(accion)
    if aviso_retirada is not None:
        return accion, copia, aviso_retirada
    return accion, copia, None


# --- Ayudas comunes de ejecución ---


def _columna_existente(tabla: Tabla, nombre: object, papel: str = "columna") -> Columna:
    """Columna pedida en los parámetros, o error llano si no está."""
    if not isinstance(nombre, str) or not nombre.strip():
        raise ValueError(f"Elige la {papel} en los parámetros del nodo.")
    columna = tabla.columna(nombre)
    if columna is None:
        disponibles = ", ".join(f"«{n}»" for n in tabla.nombres()) or "ninguna"
        raise ValueError(
            f"La {papel} «{nombre}» no existe en la tabla. Columnas disponibles: {disponibles}."
        )
    return columna


def _lista_columnas(tabla: Tabla, nombres: object, papel: str) -> list[str]:
    """Lista de nombres de columna validados contra la tabla."""
    if nombres is None:
        return []
    if not isinstance(nombres, list | tuple):
        raise ValueError(f"«{papel}» debe ser una lista de columnas.")
    resultado: list[str] = []
    for nombre in nombres:
        _columna_existente(tabla, nombre, papel)
        if nombre not in resultado:
            resultado.append(nombre)  # type: ignore[arg-type]
    return resultado


def _columnas_malas(tabla: Tabla, fila: dict) -> tuple[str, ...]:
    """Columnas cuyo valor no encaja con el tipo de la columna."""
    return tuple(
        columna.nombre
        for columna in tabla.columnas
        if not encaja(fila.get(columna.nombre), columna.tipo)
    )


def _motivo_tipo(tabla: Tabla, malas: tuple[str, ...]) -> str:
    """Motivo llano para una fila con valores que no encajan."""
    partes = []
    for nombre in malas:
        columna = tabla.columna(nombre)
        tipo = columna.tipo if columna else "texto"
        partes.append(f"«{nombre}» debería ser {nombre_visible_tipo(tipo)}")
    return "Hay valores que no encajan: " + ", ".join(partes) + "."


def particionar(
    tabla: Tabla,
    *,
    errores_previos: tuple[FilaError, ...] = (),
    avisos: tuple[str, ...] = (),
    descartadas: int = 0,
    excluir_columnas: tuple[str, ...] = (),
) -> ResultadoAccion:
    """Reparte las filas entre salida correcta y salida de error por tipo.

    Args:
        tabla: tabla candidata con todas las filas.
        errores_previos: fallos propios de la acción, ya apartados.
        avisos: avisos de la acción.
        descartadas: filas descartadas a propósito por la acción.
        excluir_columnas: columnas que no apartan la fila aunque su valor
            no encaje con su tipo, porque la propia acción ya las ha
            juzgado (por ejemplo «Comprobar datos» marcando un NIF malo:
            marcarlo no debe mandar la fila a error por la puerta de atrás).

    Returns:
        Resultado con las filas buenas en la tabla y las malas en
        ``filas_error`` con sus columnas malas marcadas.
    """
    buenas: list[dict] = []
    errores: list[FilaError] = list(errores_previos)
    # Solo las columnas con tipo distinto de texto pueden apartar una
    # fila; precalcularlas evita juzgar cada celda de texto (0.9.8).
    juzgadas = [
        columna
        for columna in tabla.columnas
        if columna.tipo != "texto" and columna.nombre not in excluir_columnas
    ]
    for fila in tabla.filas:
        malas = tuple(
            columna.nombre
            for columna in juzgadas
            if not encaja(fila.get(columna.nombre), columna.tipo)
        )
        if malas:
            errores.append(FilaError(fila, malas, _motivo_tipo(tabla, malas)))
        else:
            buenas.append(fila)
    avisos_finales = list(avisos)
    por_tipo = len(errores) - len(errores_previos)
    if por_tipo:
        avisos_finales.append(
            f"{por_tipo} fila ha ido a la salida de error porque hay "
            "valores que no encajan con el tipo de su columna."
            if por_tipo == 1
            else f"{por_tipo} filas han ido a la salida de error porque hay "
            "valores que no encajan con el tipo de su columna."
        )
    return ResultadoAccion(
        tabla.con_filas(buenas), tuple(errores), tuple(avisos_finales), descartadas
    )


def _con_aviso_cuentas(resultado: ResultadoAccion, aviso: str) -> ResultadoAccion:
    """Antepone el aviso de cuentas y retira el genérico de partición.

    El aviso de cuentas ya dice cuántas filas van apartadas y por qué;
    el genérico de ``particionar`` repetiría la misma cifra.
    """
    avisos = list(resultado.avisos)
    if resultado.filas_error and avisos and "salida de error porque" in avisos[-1]:
        avisos.pop()
    return ResultadoAccion(
        resultado.tabla,
        resultado.filas_error,
        (aviso, *avisos),
        resultado.descartadas,
    )


def _clave_valor(valor: Valor) -> tuple[str, object]:
    """Clave comparable que distingue 1 de True y de «1»."""
    if isinstance(valor, bool):
        return ("si_no", valor)
    if isinstance(valor, int | float):
        return ("numero", Decimal(str(valor)))
    if valor is None:
        return ("vacio", None)
    return ("texto", valor)


def _clave_union(valor: Valor) -> tuple[str, object] | None:
    """Clave de unión: vacío no coincide con nada; 123 y «123» sí coinciden."""
    if es_vacio(valor):
        return None
    if isinstance(valor, bool):
        return ("si_no", valor)
    if isinstance(valor, int | float):
        return ("numero", Decimal(str(valor)))
    texto = str(valor).strip()
    try:
        numero = convertir(texto, "numero")
    except ValueError:
        return ("texto", texto)
    return ("numero", Decimal(str(numero)))


def _tipo_efectivo_union(tipo_principal: str, tipo_secundaria: str) -> str:
    """Tipo con el que se comparan dos claves de unión.

    Manda el tipo declarado: si un lado es texto y el otro fecha, se
    compara como fecha («05/02/2026» empareja con «2026-02-05»); las
    familias numéricas y de momento se funden en su tipo general.
    """
    if tipo_principal == tipo_secundaria:
        return tipo_principal
    numericos = {"entero", "numero", "porcentaje"}
    if tipo_principal in numericos and tipo_secundaria in numericos:
        # Con porcentaje manda porcentaje: «50 %» no es número para
        # convertir y fundirlo a numero perdía la pareja con 50.
        return "porcentaje" if "porcentaje" in (tipo_principal, tipo_secundaria) else "numero"
    if {tipo_principal, tipo_secundaria} == {"fecha", "fecha_hora"}:
        return "fecha_hora"
    if tipo_principal == "texto":
        return tipo_secundaria
    if tipo_secundaria == "texto":
        return tipo_principal
    # Familias distintas sin texto (sí/no contra entero, fecha contra
    # número): mandar el tipo principal hacía el emparejamiento
    # asimétrico (True encontraba 1, pero 1 no encontraba True).
    # Como texto no emparejan en ningún sentido.
    return "texto"


def _clave_union_tipo(valor: Valor, tipo: str) -> tuple[str, object] | None:
    """Clave de unión según el tipo de la columna; vacío no empareja.

    En texto manda el texto («001» y «1» son códigos distintos, aunque
    123 guardado como número sí empareja con «123»); en el resto manda
    el valor convertido (mismo instante con otra zona, misma fecha en
    otro formato, correo sin importar mayúsculas).
    """
    if es_vacio(valor):
        return None
    if tipo == "texto":
        if isinstance(valor, bool):
            return ("si_no", valor)
        if isinstance(valor, int | float):
            texto_numero = (
                str(int(valor)) if isinstance(valor, float) and valor.is_integer() else str(valor)
            )
            return ("texto", texto_numero)
        return ("texto", str(valor).strip())
    return clave_canonica(valor, tipo)


def clave_grupo_repetir(valor: Valor) -> tuple[str, object]:
    """Clave de reparto de la caja «Repetir por cada…».

    La misma regla que conciliar por grupo (``_clave_union``): vacío no
    empareja con nada —aquí forma su propio grupo visible «(sin valor)»,
    nunca desaparece en silencio—, 123 y «123» son el mismo valor y el
    texto va sin espacios extremos pero sensible a mayúsculas.

    Args:
        valor: valor de la columna de repetición en una fila.

    Returns:
        Clave comparable; ``("sin_valor", None)`` para el vacío.
    """
    clave = _clave_union(valor)
    return clave if clave is not None else ("sin_valor", None)


def _nombre_libre(nombre: str, usados: set[str]) -> str:
    """Nombre sin colisión: añade « (2)», « (3)»… si hace falta."""
    if nombre not in usados:
        return nombre
    contador = 2
    while f"{nombre} ({contador})" in usados:
        contador += 1
    return f"{nombre} ({contador})"


def _columnas_objetivo(tabla: Tabla, parametros: dict) -> list[str]:
    """Columnas sobre las que actúa un diálogo de varias columnas.

    Args:
        tabla: tabla de entrada.
        parametros: ``columnas`` (lista, manda si trae alguna) o la
            ``columna`` única de los diálogos antiguos. Una lista vacía no
            manda: es «ninguna marcada todavía» y se cae a ``columna``.

    Returns:
        Nombres validados contra la tabla.

    Raises:
        ValueError: si no hay ninguna columna elegida o alguna no existe.
    """
    columnas = parametros.get("columnas")
    if isinstance(columnas, list | tuple) and columnas:
        return _lista_columnas(tabla, columnas, "columnas")
    if columnas is not None and not isinstance(columnas, list | tuple):
        return _lista_columnas(tabla, columnas, "columnas")
    return [_columna_existente(tabla, parametros.get("columna")).nombre]


def _es_si(valor: object, papel: str) -> bool:
    """Parámetro sí/no: acepta booleano, «sí»/«no» y 1/0.

    Args:
        valor: valor del parámetro; ``None`` y vacío cuentan como no.
        papel: nombre del parámetro para el mensaje de error.

    Returns:
        ``True`` si es sí.

    Raises:
        ValueError: si el valor no es un sí ni un no, en lenguaje llano.
    """
    if valor is None or valor == "":
        return False
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, int) and valor in (0, 1):
        return bool(valor)
    if isinstance(valor, str):
        texto = valor.strip().casefold()
        if texto in ("sí", "si", "true"):
            return True
        if texto in ("no", "false"):
            return False
    raise ValueError(f"«{papel}» debe ser sí o no.")


def _nombre_derivado(parametros: dict, clave: str, derivado: str) -> str:
    """Nombre pedido para una columna nueva o el derivado por defecto.

    Raises:
        ValueError: si el nombre pedido no es texto.
    """
    crudo = parametros.get(clave)
    if crudo is None or (isinstance(crudo, str) and not crudo.strip()):
        return derivado
    if not isinstance(crudo, str):
        raise ValueError("El nombre de la columna nueva debe ser texto.")
    return crudo.strip()


def _hoy() -> date:
    """Fecha de hoy en la zona de negocio (Europe/Madrid)."""
    return datetime.now(ZONA_NEGOCIO).date()


def _momento_de_valor(valor: Valor) -> tuple[date | datetime, bool]:
    """Fecha o fecha con hora de una celda, y si trae hora.

    Raises:
        ValueError: si el valor no es una fecha válida.
    """
    momento: date | datetime = _fecha_de_valor(valor)
    texto = str(valor).strip()
    if "T" in texto or (" " in texto and ":" in texto):
        convertido = convertir(valor, "fecha_hora")
        return datetime.fromisoformat(str(convertido)), True
    return momento, False


def _momento_comparable(valor: Valor) -> datetime:
    """Instante comparable de una fecha con hora, en UTC sin zona.

    Con zona se pasa a UTC (10:00+02:00 y 08:00Z son el mismo
    instante); sin zona se queda la hora de pared escrita, igual que
    en las uniones y en el panel de datos. Comparar el texto ISO tal
    cual ordenaba por la hora escrita, no por el instante.

    Raises:
        ValueError: si el valor no es una fecha con hora válida.
    """
    convertido = convertir(valor, "fecha_hora")
    momento = datetime.fromisoformat(str(convertido))
    if momento.tzinfo is not None:
        momento = momento.astimezone(UTC).replace(tzinfo=None)
    return momento


def _fecha_de_valor(valor: Valor) -> date:
    """Fecha de un valor de celda, o error llano si no es una fecha.

    Args:
        valor: valor no vacío de la celda.

    Returns:
        La fecha.

    Raises:
        ValueError: si el valor no es una fecha válida, con el motivo.
    """
    convertido = convertir(valor, "fecha")
    assert isinstance(convertido, str)
    return date.fromisoformat(convertido)


# --- Limpieza ---


def _recortar_espacios(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Limpiar espacios»: extremos, dobles o ambos, en varias columnas.

    El modo por defecto es «extremos», el comportamiento de siempre; el
    modo «dobles» reproduce exactamente el paso retirado «Quitar
    espacios dobles» (cada racha de espacios pasa a uno solo).
    """
    tabla = entradas[0]
    modo = parametros.get("modo") or "extremos"
    if modo not in ("extremos", "dobles", "ambos"):
        raise ValueError(
            "Elige qué espacios limpiar: los de los extremos, los dobles entre palabras o los dos."
        )
    columnas = parametros.get("columnas")
    if columnas:
        nombres = _lista_columnas(tabla, columnas, "columnas")
    else:
        pedida = parametros.get("columna", "todas")
        if pedida in (None, "", "todas"):
            nombres = tabla.nombres()
        else:
            nombres = [_columna_existente(tabla, pedida).nombre]
    filas = []
    for fila in tabla.filas:
        nueva = dict(fila)
        for nombre in nombres:
            valor = nueva.get(nombre)
            if isinstance(valor, str):
                if modo in ("dobles", "ambos"):
                    valor = re.sub(r"\s+", " ", valor)
                if modo in ("extremos", "ambos"):
                    valor = valor.strip()
                nueva[nombre] = valor
        filas.append(nueva)
    return particionar(tabla.con_filas(filas))


# Partículas que al capitalizar quedan en minúscula salvo al principio:
# «Lucía de la Cruz», no «Lucía De La Cruz».
_PARTICULAS = {
    "de",
    "del",
    "la",
    "las",
    "el",
    "los",
    "y",
    "e",
    "en",
    "a",
    "al",
    "con",
    "por",
    "para",
    "un",
    "una",
    "unos",
    "unas",
    "o",
    "u",
    "da",
    "das",
    "do",
    "dos",
    "di",
    "van",
    "von",
    "der",
    "den",
    "ten",
}
# Formas societarias que se respetan en mayúsculas: S.L., S.A., S.L.U.…
_SOCIEDAD_RE = re.compile(r"^(?:[a-záéíóúñ]\.)+[a-záéíóúñ]\.?$", re.IGNORECASE)


def _capitalizar(texto: str) -> str:
    """Primera letra de cada palabra en mayúscula, con partículas en minúscula.

    Args:
        texto: texto a capitalizar.

    Returns:
        El texto capitalizado. La primera palabra siempre va en
        mayúscula, «S.L.»/«S.A.» se respetan y los guiones capitalizan
        cada parte («Ana-María»).
    """
    palabras = texto.split(" ")
    resultado: list[str] = []
    primera_con_letra = True
    for palabra in palabras:
        if not palabra:
            resultado.append(palabra)
            continue
        nucleo = palabra.strip('.,;:()«»"')
        if _SOCIEDAD_RE.match(nucleo):
            resultado.append(palabra.upper())
        elif not primera_con_letra and nucleo.casefold() in _PARTICULAS:
            resultado.append(palabra.lower())
        else:
            partes = re.split(r"([-'])", palabra)
            resultado.append(
                "".join(
                    parte if parte in ("-", "'") else parte[:1].upper() + parte[1:].lower()
                    for parte in partes
                )
            )
        if any(c.isalpha() for c in palabra):
            primera_con_letra = False
    return " ".join(resultado)


def _poner_caso(
    parametros: dict, entradas: list[Tabla], *, modo_forzado: str | None = None
) -> ResultadoAccion:
    """«Poner mayúsculas o minúsculas» en varias columnas.

    ``modo_forzado`` es para el paso retirado «Pasar a minúsculas», que
    sigue ejecutándose tal cual.
    """
    tabla = entradas[0]
    modo = modo_forzado or parametros.get("modo") or "mayusculas"
    if modo not in ("mayusculas", "minusculas", "capitalizar"):
        raise ValueError(
            "Elige cómo ponerlas: todo en mayúsculas, todo en minúsculas "
            "o la primera letra de cada palabra en mayúscula."
        )
    nombres = _columnas_objetivo(tabla, parametros)
    transformar = {
        "mayusculas": str.upper,
        "minusculas": str.lower,
        "capitalizar": _capitalizar,
    }[modo]
    filas = []
    for fila in tabla.filas:
        nueva = dict(fila)
        for nombre in nombres:
            valor = nueva.get(nombre)
            if isinstance(valor, str):
                nueva[nombre] = transformar(valor)
        filas.append(nueva)
    return particionar(tabla.con_filas(filas))


def _cambiar_caso(parametros: dict, entradas: list[Tabla], *, mayusculas: bool) -> ResultadoAccion:
    return _poner_caso(
        parametros, entradas, modo_forzado="mayusculas" if mayusculas else "minusculas"
    )


def _quitar_duplicados(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nombres = _lista_columnas(tabla, parametros.get("columnas"), "columnas")
    if not nombres:
        nombres = tabla.nombres()
    vistas: set[tuple] = set()
    filas: list[dict] = []
    descartadas = 0
    for fila in tabla.filas:
        # Vacío no coincide con vacío: una fila con la clave vacía (en
        # alguna de sus columnas) nunca es repetida de otra.
        if any(es_vacio(fila.get(nombre)) for nombre in nombres):
            filas.append(fila)
            continue
        tipos = {c.nombre: c.tipo for c in tabla.columnas}
        clave = tuple(
            _clave_union_tipo(fila.get(nombre), tipos.get(nombre, "texto")) for nombre in nombres
        )
        if clave in vistas:
            descartadas += 1
        else:
            vistas.add(clave)
            filas.append(fila)
    avisos = (
        (
            f"Se han quitado {descartadas} fila repetida."
            if descartadas == 1
            else f"Se han quitado {descartadas} filas repetidas.",
        )
        if descartadas
        else ()
    )
    return particionar(tabla.con_filas(filas), avisos=avisos, descartadas=descartadas)


def _quitar_filas_vacias(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nombres = tabla.nombres()
    filas = [
        fila for fila in tabla.filas if any(not es_vacio(fila.get(nombre)) for nombre in nombres)
    ]
    descartadas = len(tabla.filas) - len(filas)
    avisos = (
        (
            f"Se ha quitado {descartadas} fila vacía."
            if descartadas == 1
            else f"Se han quitado {descartadas} filas vacías.",
        )
        if descartadas
        else ()
    )
    return particionar(tabla.con_filas(filas), avisos=avisos, descartadas=descartadas)


def _quitar_filas_con_celdas_vacias(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """Quita las filas con alguna celda vacía en las columnas marcadas.

    Args:
        parametros: ``columnas`` con las columnas que no pueden estar
            vacías. Sin ninguna marcada no se quita nada y se avisa:
            nunca destructivo por defecto.
        entradas: lista con la única tabla de entrada.

    Returns:
        Resultado con las filas completas particionadas por tipo, sin
        filas de error propias y con las eliminadas contadas en
        ``descartadas`` y avisadas en lenguaje llano.

    Raises:
        ValueError: si alguna columna pedida no existe en la tabla.
    """
    tabla = entradas[0]
    nombres = _lista_columnas(tabla, parametros.get("columnas"), "columnas a comprobar")
    if not nombres:
        return particionar(
            tabla.con_filas(list(tabla.filas)),
            avisos=(
                "No has marcado ninguna columna que no pueda estar vacía, "
                "así que no se ha quitado ninguna fila.",
            ),
        )
    filas = [
        fila for fila in tabla.filas if all(not es_vacio(fila.get(nombre)) for nombre in nombres)
    ]
    descartadas = len(tabla.filas) - len(filas)
    avisos = (
        (
            f"Se ha quitado {descartadas} fila con celdas vacías."
            if descartadas == 1
            else f"Se han quitado {descartadas} filas con celdas vacías.",
        )
        if descartadas
        else ()
    )
    return particionar(tabla.con_filas(filas), avisos=avisos, descartadas=descartadas)


def _quitar_filas_con_errores(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    # Excepción a la partición: las filas malas se descartan y se cuentan.
    tabla = entradas[0]
    filas = [fila for fila in tabla.filas if not _columnas_malas(tabla, fila)]
    descartadas = len(tabla.filas) - len(filas)
    avisos = (
        (
            f"Se han descartado {descartadas} filas con valores que no "
            "encajan con el tipo de su columna.",
        )
        if descartadas
        else ()
    )
    return ResultadoAccion(tabla.con_filas(filas), (), avisos, descartadas)


def _convertir_filas_tipo(
    filas: list[dict],
    nombres: list[str],
    tipo_nuevo: str,
    tabla: Tabla | None = None,
) -> tuple[list[dict], list[FilaError]]:
    """Convierte las columnas objetivo de cada fila al tipo nuevo.

    Args:
        filas: filas tal cual, en orden.
        nombres: columnas a convertir.
        tipo_nuevo: tipo destino, ya validado.

    Returns:
        Par (filas convertidas, filas que no se pudieron convertir con
        sus columnas malas y el motivo), cada lista en orden estable.
    """
    convertidas: list[dict] = []
    errores: list[FilaError] = []
    for fila in filas:
        convertida = dict(fila)
        malas: list[str] = []
        motivos: list[str] = []
        for nombre in nombres:
            try:
                valor = fila.get(nombre)
                columna = tabla.columna(nombre) if tabla is not None else None
                if tipo_nuevo in ("horas_decimales", "minutos"):
                    minutos = convertir(valor, "duracion")
                    if minutos is None:
                        convertida[nombre] = None
                    elif tipo_nuevo == "minutos":
                        convertida[nombre] = minutos
                    else:
                        assert isinstance(minutos, int | float)
                        convertida[nombre] = _normalizar_numero(minutos / 60)
                elif columna is not None and columna.tipo == "duracion" and tipo_nuevo == "texto":
                    minutos = convertir(valor, "duracion")
                    convertida[nombre] = (
                        None if minutos is None else formatear_duracion(minutos)  # type: ignore[arg-type]
                    )
                else:
                    convertida[nombre] = convertir(valor, tipo_nuevo)
            except ValueError as exc:
                malas.append(nombre)
                motivos.append(str(exc))
        if malas:
            errores.append(FilaError(fila, tuple(malas), " ".join(motivos)))
        else:
            convertidas.append(convertida)
    return convertidas, errores


def _columnas_con_tipo(tabla: Tabla, nombres: list[str], tipo_nuevo: str) -> tuple[Columna, ...]:
    """Columnas de la tabla con el tipo nuevo en las objetivo."""
    return tuple(
        Columna(c.nombre, tipo_nuevo if c.nombre in nombres else c.tipo) for c in tabla.columnas
    )


def _cambiar_tipo(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nombres = _columnas_objetivo(tabla, parametros)
    tipo_nuevo = parametros.get("tipo_nuevo")
    if tipo_nuevo not in (*TIPOS, "horas_decimales", "minutos"):
        lista = ", ".join(TIPOS)
        raise ValueError(f"Elige el tipo nuevo entre: {lista}.")
    filas, errores = _convertir_filas_tipo(list(tabla.filas), nombres, tipo_nuevo, tabla)
    tipo_real = "numero" if tipo_nuevo in ("horas_decimales", "minutos") else tipo_nuevo
    return particionar(
        Tabla(_columnas_con_tipo(tabla, nombres, tipo_real), filas),
        errores_previos=tuple(errores),
    )


def cambiar_tipo_con_rescate(
    parametros: dict, tabla: Tabla, apartadas: tuple[FilaError, ...]
) -> ResultadoAccion:
    """«Cambiar el tipo» sobre la rama buena rescatando las apartadas.

    Las filas que el paso anterior apartó solo porque un valor no
    encajaba en una de las columnas que aquí cambian de tipo vuelven a
    la rama buena si con el tipo nuevo ya encajan: seguir el consejo
    «cambia la columna a Texto» nunca pierde filas. Las apartadas por
    otro motivo, o por una columna que aquí no cambia, no se resucitan:
    siguen en la salida de error de este paso con su motivo. Las
    recuperadas van tras las buenas, en el orden en que se apartaron.

    Args:
        parametros: parámetros de «Cambiar el tipo» (columnas y
            ``tipo_nuevo``).
        tabla: tabla buena que entra por la salida correcta anterior.
        apartadas: filas de la salida de error del paso anterior.

    Returns:
        Resultado con buenas y recuperadas en la tabla, las que siguen
        sin encajar en ``filas_error`` y un aviso llano con cuántas se
        han recuperado.

    Raises:
        ValueError: si los parámetros no encajan, en lenguaje llano.
    """
    resultado = _cambiar_tipo(parametros, [tabla])
    if not apartadas:
        return resultado
    nombres = _columnas_objetivo(tabla, parametros)
    tipo_nuevo = parametros["tipo_nuevo"]
    candidatas: list[dict] = []
    quedan: list[FilaError] = []
    for apartada in apartadas:
        malas = _columnas_malas(tabla, apartada.fila)
        # Solo apartadas puras por tipo en las columnas que cambian: una
        # fila apartada por la acción anterior (conciliar, comprobar…)
        # no vuelve por la puerta de atrás aunque sus tipos encajen.
        if malas and set(malas) <= set(apartada.columnas_malas) and set(malas) <= set(nombres):
            candidatas.append(apartada.fila)
        else:
            # Sigue apartada, pero atraviesa el paso: se le convierte la
            # columna objetivo si se puede, para que un «Cambiar el
            # tipo» posterior sobre su otra columna mala la rescate
            # entera y no a medias.
            convertidas, errores_conversion = _convertir_filas_tipo(
                [apartada.fila], nombres, tipo_nuevo, tabla
            )
            if convertidas:
                quedan.append(FilaError(convertidas[0], apartada.columnas_malas, apartada.motivo))
            else:
                fallo = errores_conversion[0]
                quedan.append(
                    FilaError(
                        apartada.fila,
                        tuple(dict.fromkeys(apartada.columnas_malas + fallo.columnas_malas)),
                        f"{apartada.motivo} {fallo.motivo}",
                    )
                )
    convertidas, errores = _convertir_filas_tipo(candidatas, nombres, tipo_nuevo, tabla)
    tipo_real = "numero" if tipo_nuevo in ("horas_decimales", "minutos") else tipo_nuevo
    columnas = _columnas_con_tipo(tabla, nombres, tipo_real)
    tabla_nueva = Tabla(columnas, convertidas)
    recuperadas: list[dict] = []
    for fila in tabla_nueva.filas:
        malas = _columnas_malas(tabla_nueva, fila)
        if malas:
            errores.append(FilaError(fila, malas, _motivo_tipo(tabla_nueva, malas)))
        else:
            recuperadas.append(fila)
    avisos = list(resultado.avisos)
    if recuperadas:
        lista = ", ".join(f"«{nombre}»" for nombre in nombres)
        avisos.append(
            f"Ha recuperado {len(recuperadas)} fila que no encajaba en {lista} "
            "y ahora va con las buenas."
            if len(recuperadas) == 1
            else f"Ha recuperado {len(recuperadas)} filas que no encajaban en "
            f"{lista} y ahora van con las buenas."
        )
    return ResultadoAccion(
        Tabla(columnas, list(resultado.tabla.filas) + recuperadas),
        tuple(resultado.filas_error) + tuple(errores) + tuple(quedan),
        tuple(avisos),
        resultado.descartadas,
    )


def _rellenar_vacios(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nombres = _columnas_objetivo(tabla, parametros)
    modo = parametros.get("modo", "valor_fijo")
    if modo not in ("valor_fijo", "anterior", "siguiente"):
        raise ValueError(
            "Elige cómo rellenar los huecos: con un valor fijo, "
            "con el valor anterior o con el siguiente."
        )
    filas = tabla.filas
    for nombre in nombres:
        columna = tabla.columna(nombre)
        assert columna is not None  # ya validada en _columnas_objetivo
        if modo == "valor_fijo":
            valor_crudo = parametros.get("valor", "")
            try:
                relleno: Valor = convertir(valor_crudo, columna.tipo)
            except ValueError as exc:
                raise ValueError(
                    f"El valor fijo no encaja con la columna «{columna.nombre}»: {exc}"
                ) from exc
            for fila in filas:
                if es_vacio(fila.get(columna.nombre)):
                    fila[columna.nombre] = relleno
        elif modo == "anterior":
            ultimo: Valor = None
            for fila in filas:
                if es_vacio(fila.get(columna.nombre)):
                    if ultimo is not None:
                        fila[columna.nombre] = ultimo
                else:
                    ultimo = fila.get(columna.nombre)
        else:
            siguiente: Valor = None
            for fila in reversed(filas):
                if es_vacio(fila.get(columna.nombre)):
                    if siguiente is not None:
                        fila[columna.nombre] = siguiente
                else:
                    siguiente = fila.get(columna.nombre)
    return particionar(tabla.con_filas(list(filas)))


# --- Unir tablas ---


def _indice_secundaria(
    tabla: Tabla, clave: str, tipo: str | None = None
) -> dict[tuple[str, object], list[dict]]:
    """Índice de la tabla secundaria por su clave de unión.

    Con ``tipo`` la clave se compara según ese tipo (ver
    ``_clave_union_tipo``); sin él, la regla antigua sin tipo.
    """
    indice: dict[tuple[str, object], list[dict]] = {}
    for fila in tabla.filas:
        clave_union = (
            _clave_union_tipo(fila.get(clave), tipo)
            if tipo is not None
            else _clave_union(fila.get(clave))
        )
        if clave_union is not None:
            indice.setdefault(clave_union, []).append(fila)
    return indice


# Modos antiguos de «Unir dos tablas» y su equivalente en palabras.
_MODOS_UNION_ANTIGUOS = {
    "izquierda": "conservar_todas_principal",
    "derecha": "conservar_todas_secundaria",
    "interior": "solo_coinciden",
    "exterior": "conservar_todas_ambas",
    "completa": "conservar_todas_ambas",
}
_MODOS_UNION = (
    "conservar_todas_principal",
    "conservar_todas_secundaria",
    "conservar_todas_ambas",
    "solo_coinciden",
    "solo_sin_coincidencia_principal",
    "solo_sin_coincidencia_secundaria",
)


# Operadores de las condiciones de unión, en palabras en la interfaz.
_OPERADORES_UNION = (
    "igual",
    "distinto",
    "menor",
    "menor_igual",
    "mayor",
    "mayor_igual",
    "contiene",
)
_ETIQUETA_OPERADOR_UNION = {
    "igual": "es igual a",
    "distinto": "es distinto de",
    "menor": "es menor que",
    "menor_igual": "es menor o igual que",
    "mayor": "es mayor que",
    "mayor_igual": "es mayor o igual que",
    "contiene": "contiene",
}
# Tope de parejas que una unión puede crear: cada pareja es una fila.
_MAX_PAREJAS_UNION = 2_000_000
# Sin una igualdad que reparta, comparar cada fila con cada fila se
# para en llano antes de colgar la aplicación.
_MAX_COMPARACIONES_UNION = 20_000_000


def _familia_tipo(tipo: str) -> str:
    """Familia comparable de un tipo de columna."""
    if tipo in ("entero", "numero", "porcentaje"):
        return "numero"
    if tipo in ("fecha", "fecha_hora"):
        return "momento"
    if tipo in ("texto", "email", "url"):
        return "texto"
    return tipo


def _condiciones_union(parametros: dict, principal: Tabla, secundaria: Tabla) -> list[dict]:
    """Condiciones de la unión validadas contra las dos tablas.

    Cada condición es ``{"principal", "operador", "secundaria"}`` con
    las columnas ya resueltas. Sin ``operador`` es «es igual a», como
    las claves de siempre, y también valen los parámetros antiguos
    ``clave_principal``/``clave_secundaria``. Una columna puede salir
    en varias condiciones (precio entre un mínimo y un máximo).

    Raises:
        ValueError: si falta alguna columna, el operador no existe, la
            condición se repite o los tipos no se pueden comparar con
            ese operador, en lenguaje llano.
    """
    crudas = parametros.get("claves")
    lista: list[dict] = []
    if isinstance(crudas, list | tuple) and crudas:
        for cruda in crudas:
            if not isinstance(cruda, dict):
                raise ValueError(
                    "Cada condición debe decir la columna de la tabla "
                    "principal, cómo se compara y la de la secundaria."
                )
            lista.append(
                {
                    "principal": _columna_existente(
                        principal,
                        cruda.get("principal", cruda.get("clave_principal")),
                        "columna principal de la condición",
                    ),
                    "operador": cruda.get("operador") or "igual",
                    "secundaria": _columna_existente(
                        secundaria,
                        cruda.get("secundaria", cruda.get("clave_secundaria")),
                        "columna de la otra tabla de la condición",
                    ),
                }
            )
    elif crudas is not None and not isinstance(crudas, list | tuple):
        raise ValueError("Las condiciones deben ser una lista de comparaciones.")
    else:
        lista.append(
            {
                "principal": _columna_existente(
                    principal, parametros.get("clave_principal"), "clave principal"
                ),
                "operador": "igual",
                "secundaria": _columna_existente(
                    secundaria, parametros.get("clave_secundaria"), "clave de la otra tabla"
                ),
            }
        )
    vistas: set[tuple[str, str, str]] = set()
    for condicion in lista:
        operador = condicion["operador"]
        columna_p: Columna = condicion["principal"]
        columna_s: Columna = condicion["secundaria"]
        if operador not in _OPERADORES_UNION:
            raise ValueError(
                f"Elige cómo comparar «{columna_p.nombre}» con "
                f"«{columna_s.nombre}»: es igual a, es distinto de, es "
                "menor que, es menor o igual que, es mayor que, es "
                "mayor o igual que o contiene."
            )
        triple = (columna_p.nombre, operador, columna_s.nombre)
        if triple in vistas:
            raise ValueError(
                f"La condición «{columna_p.nombre} "
                f"{_ETIQUETA_OPERADOR_UNION[operador]} {columna_s.nombre}» "
                "está repetida: déjala una sola vez."
            )
        vistas.add(triple)
        if operador in ("igual", "distinto"):
            continue
        familia_p = _familia_tipo(columna_p.tipo)
        familia_s = _familia_tipo(columna_s.tipo)
        if operador == "contiene" and (familia_p != "texto" or familia_s != "texto"):
            raise ValueError(
                f"«{columna_p.nombre}» no puede contener a "
                f"«{columna_s.nombre}»: «contiene» solo compara textos y "
                f"«{columna_p.nombre}» es {nombre_visible_tipo(columna_p.tipo)} "
                f"y «{columna_s.nombre}» es {nombre_visible_tipo(columna_s.tipo)}."
            )
        if familia_p != familia_s or familia_p == "si_no":
            raise ValueError(
                f"«{columna_p.nombre}» es {nombre_visible_tipo(columna_p.tipo)} "
                f"y «{columna_s.nombre}» es {nombre_visible_tipo(columna_s.tipo)}: "
                f"no se pueden comparar con «{_ETIQUETA_OPERADOR_UNION[operador]}». "
                "Cambia el tipo de una de las dos columnas para que sean "
                "del mismo tipo."
            )
    return lista


def _valor_comparable_union(valor: Valor, condicion: dict) -> object:
    """Valor listo para comparar en una condición; ``None`` no empareja.

    Vacío nunca empareja, tampoco contra vacío, y un valor que no
    encaja con el tipo de su columna tampoco: esa fila no crea pareja
    por esta condición (si se conserva, la partición la aparta).
    """
    if es_vacio(valor):
        return None
    operador = condicion["operador"]
    if operador in ("igual", "distinto"):
        tipo = _tipo_efectivo_union(condicion["principal"].tipo, condicion["secundaria"].tipo)
        return _clave_union_tipo(valor, tipo)
    familia = _familia_tipo(condicion["principal"].tipo)
    try:
        if familia == "numero":
            return Decimal(str(convertir(valor, "numero")))
        if familia == "momento":
            texto = convertir(valor, "fecha_hora")
            assert isinstance(texto, str)
            momento = datetime.fromisoformat(texto)
            if momento.tzinfo is not None:
                momento = momento.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
            return momento
        if familia == "hora":
            texto = convertir(valor, "hora")
            assert isinstance(texto, str)
            return time.fromisoformat(texto)
        return str(valor).strip().casefold()
    except (ValueError, AssertionError):
        return None


def _cumple_union(operador: str, valor_p: object, valor_s: object) -> bool:
    """Dice si dos valores ya comparables cumplen el operador."""
    if valor_p is None or valor_s is None:
        return False
    if operador == "igual":
        return valor_p == valor_s
    if operador == "distinto":
        return valor_p != valor_s
    if operador == "contiene":
        return str(valor_s) in str(valor_p)
    if operador == "menor":
        return valor_p < valor_s  # type: ignore[operator]
    if operador == "menor_igual":
        return valor_p <= valor_s  # type: ignore[operator]
    if operador == "mayor":
        return valor_p > valor_s  # type: ignore[operator]
    return valor_p >= valor_s  # type: ignore[operator]


def _parejas_union(
    condiciones: list[dict], principal: Tabla, secundaria: Tabla, modo: str
) -> tuple[list[list[int]], set[int], int]:
    """Parejas que cumplen todas las condiciones, sin explotar.

    Las igualdades reparten la secundaria en grupos y solo se comparan
    las filas del mismo grupo; una sola condición de rango se resuelve
    ordenando la secundaria. Sin igualdad que reparta y con demasiadas
    comparaciones, se para en llano antes de colgar. Si las parejas
    pasarían del tope de filas, también se para antes de crearlas.

    Returns:
        Índices de secundaria emparejados por cada fila principal,
        conjunto de índices de secundaria con pareja y total de
        parejas (en «solo sin coincidencia principal» basta saber que
        hay pareja y el total no se usa).
    """
    filas_p = principal.filas
    filas_s = secundaria.filas
    valores_p = [
        [_valor_comparable_union(fila.get(c["principal"].nombre), c) for fila in filas_p]
        for c in condiciones
    ]
    valores_s = [
        [_valor_comparable_union(fila.get(c["secundaria"].nombre), c) for fila in filas_s]
        for c in condiciones
    ]
    iguales = [i for i, c in enumerate(condiciones) if c["operador"] == "igual"]
    candidatos: list[list[int]] | None = None
    if iguales:
        indice: dict[tuple, list[int]] = {}
        for j in range(len(filas_s)):
            clave = tuple(valores_s[i][j] for i in iguales)
            if None not in clave:
                indice.setdefault(clave, []).append(j)
        candidatos = []
        for fila in range(len(filas_p)):
            clave = tuple(valores_p[i][fila] for i in iguales)
            candidatos.append(indice.get(clave, []) if None not in clave else [])
    elif len(condiciones) == 1 and condiciones[0]["operador"] in (
        "menor",
        "menor_igual",
        "mayor",
        "mayor_igual",
    ):
        operador = condiciones[0]["operador"]
        ordenados = sorted(
            (valores_s[0][j], j) for j in range(len(filas_s)) if valores_s[0][j] is not None
        )
        claves_s = [valor for valor, _ in ordenados]
        candidatos = []
        for valor in valores_p[0]:
            if valor is None:
                candidatos.append([])
                continue
            if operador == "menor":
                trozo = ordenados[bisect.bisect_right(claves_s, valor) :]
            elif operador == "menor_igual":
                trozo = ordenados[bisect.bisect_left(claves_s, valor) :]
            elif operador == "mayor":
                trozo = ordenados[: bisect.bisect_left(claves_s, valor)]
            else:
                trozo = ordenados[: bisect.bisect_right(claves_s, valor)]
            candidatos.append(sorted(j for _, j in trozo))
    elif len(filas_p) * len(filas_s) > _MAX_COMPARACIONES_UNION:
        raise ValueError(
            "Esta unión compararía cada fila de una tabla con cada fila "
            f"de la otra ({len(filas_p):,} × {len(filas_s):,} filas) y "
            "tardaría demasiado. Añade una condición de igualdad que "
            "reparta el trabajo (por ejemplo que la zona sea igual) o "
            "filtra antes una de las tablas.".replace(",", ".")
        )
    solo_existir = modo == "solo_sin_coincidencia_principal"
    # Conteo exacto antes de crear parejas cuando los candidatos ya son
    # las parejas (todas las condiciones de igualdad, o una sola de
    # rango resuelta ordenando): una unión explosiva se para contando,
    # sin materializar millones de parejas para descubrirlo (QA
    # 0.10.14: el test de tiempo fallaba bajo carga).
    conteo_exacto = candidatos is not None and (
        len(iguales) == len(condiciones)
        or (
            len(condiciones) == 1
            and condiciones[0]["operador"] in ("menor", "menor_igual", "mayor", "mayor_igual")
        )
    )
    if (
        conteo_exacto
        and not solo_existir
        and modo != "solo_sin_coincidencia_secundaria"
        and candidatos is not None
        and sum(len(candidatas) for candidatas in candidatos) > _MAX_PAREJAS_UNION
    ):
        raise ValueError(
            "Esta unión generaría más de 2.000.000 de filas "
            "porque muchas filas cumplen las condiciones a la "
            "vez y cada pareja crea una fila. Añade una "
            "condición más precisa (por ejemplo que la zona "
            "sea igual) o filtra antes una de las tablas."
        )
    encontradas: list[list[int]] = []
    emparejadas: set[int] = set()
    total_parejas = 0
    for fila in range(len(filas_p)):
        candidatas = candidatos[fila] if candidatos is not None else range(len(filas_s))
        parejas: list[int] = []
        for j in candidatas:
            if all(
                _cumple_union(c["operador"], valores_p[i][fila], valores_s[i][j])
                for i, c in enumerate(condiciones)
            ):
                parejas.append(j)
                emparejadas.add(j)
                total_parejas += 1
                if solo_existir:
                    break
                if (
                    modo != "solo_sin_coincidencia_secundaria"
                    and total_parejas > _MAX_PAREJAS_UNION
                ):
                    raise ValueError(
                        "Esta unión generaría más de 2.000.000 de filas "
                        "porque muchas filas cumplen las condiciones a la "
                        "vez y cada pareja crea una fila. Añade una "
                        "condición más precisa (por ejemplo que la zona "
                        "sea igual) o filtra antes una de las tablas."
                    )
        encontradas.append(parejas)
    return encontradas, emparejadas, total_parejas


def _unir_tablas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Unir dos tablas»: por igualdad de claves o por condiciones.

    Cada condición compara una columna principal con una secundaria
    (igual, distinto, menor/mayor o igual, contiene); deben cumplirse
    todas y cada pareja que cumple crea una fila. De la otra tabla
    solo se añaden las columnas marcadas en
    ``columnas_secundaria_a_anadir``; sin ese parámetro (unión guardada
    antes de poder elegir) se añaden todas como hasta ahora, para no
    romper proyectos existentes. Las columnas de la otra tabla
    comparadas por igualdad no se duplican aunque se marquen: ya están
    representadas por la columna principal de la condición. Una
    marcada con el mismo nombre que una de la principal se añade con
    sufijo («nombre (2)»). Los valores vacíos nunca emparejan.
    """
    principal, secundaria = entradas[0], entradas[1]
    if (
        _es_si(parametros.get("conciliar"), "modo conciliar")
        or parametros.get("modo") == "conciliar"
    ):
        return _conciliar(parametros, principal, secundaria)
    condiciones = _condiciones_union(parametros, principal, secundaria)
    modo_crudo = parametros.get("modo") or "conservar_todas_principal"
    modo = _MODOS_UNION_ANTIGUOS.get(modo_crudo, modo_crudo)
    if modo not in _MODOS_UNION:
        raise ValueError(
            "Elige qué filas se quedan: todas las de la principal, todas "
            "las de la secundaria, todas las de las dos, solo las que "
            "coinciden o solo las que no coinciden en un lado."
        )
    claves_igualdad_s = {c["secundaria"].nombre for c in condiciones if c["operador"] == "igual"}
    elegidas_crudas = parametros.get("columnas_secundaria_a_anadir")
    union_guardada_antigua = elegidas_crudas is None
    if union_guardada_antigua:
        # Compatibilidad: la unión se guardó cuando se añadían todas.
        elegidas = [columna.nombre for columna in secundaria.columnas]
    else:
        elegidas = _lista_columnas(
            secundaria, elegidas_crudas, "columnas de la otra tabla que se añaden"
        )
    elegidas_set = set(elegidas)
    usados = set(principal.nombres())
    traidas: list[tuple[Columna, str]] = []  # (columna secundaria, nombre salida)
    renombradas: list[tuple[str, str]] = []
    for columna in secundaria.columnas:
        if columna.nombre in claves_igualdad_s or columna.nombre not in elegidas_set:
            continue
        nombre_salida = _nombre_libre(columna.nombre, usados)
        usados.add(nombre_salida)
        traidas.append((columna, nombre_salida))
        if nombre_salida != columna.nombre:
            renombradas.append((columna.nombre, nombre_salida))
    columnas = principal.columnas + tuple(
        Columna(nombre_salida, columna.tipo) for columna, nombre_salida in traidas
    )
    encontradas, secundaria_emparejada, total_parejas = _parejas_union(
        condiciones, principal, secundaria, modo
    )
    filas_secundaria = secundaria.filas
    conserva_principal = modo in (
        "conservar_todas_principal",
        "conservar_todas_ambas",
        "solo_sin_coincidencia_principal",
    )
    filas: list[dict] = []
    coincidencias = 0
    for fila, parejas in zip(principal.filas, encontradas, strict=True):
        if parejas:
            coincidencias += 1
            if modo in (
                "solo_sin_coincidencia_principal",
                "solo_sin_coincidencia_secundaria",
            ):
                continue
            for j in parejas:
                otra = filas_secundaria[j]
                nueva = dict(fila)
                for columna, nombre_salida in traidas:
                    nueva[nombre_salida] = otra.get(columna.nombre)
                filas.append(nueva)
        elif conserva_principal:
            nueva = dict(fila)
            for _, nombre_salida in traidas:
                nueva[nombre_salida] = None
            filas.append(nueva)
    if modo in (
        "conservar_todas_secundaria",
        "conservar_todas_ambas",
        "solo_sin_coincidencia_secundaria",
    ):
        for j, otra in enumerate(filas_secundaria):
            if j in secundaria_emparejada:
                continue
            # La fila que solo está en la secundaria enseña su clave de
            # igualdad en la columna principal, para poder reconocerla.
            nueva = {nombre: None for nombre in principal.nombres()}
            for condicion in condiciones:
                if condicion["operador"] == "igual":
                    nueva[condicion["principal"].nombre] = otra.get(condicion["secundaria"].nombre)
            for columna, nombre_salida in traidas:
                nueva[nombre_salida] = otra.get(columna.nombre)
            filas.append(nueva)
    avisos: list[str] = []
    con_condiciones = any(c["operador"] != "igual" for c in condiciones)
    if coincidencias == 0 and principal.filas and modo != "solo_sin_coincidencia_principal":
        primera = condiciones[0]
        avisos.append(
            f"No hemos encontrado coincidencias entre «{primera['principal'].nombre}» y "
            f"«{primera['secundaria'].nombre}» que cumplan las condiciones. "
            "Revisa los valores de las dos tablas (espacios al final o "
            "ceros delante hacen que no coincidan)."
        )
    elif con_condiciones and modo != "solo_sin_coincidencia_principal":
        sin_principal = len(principal.filas) - coincidencias
        sin_secundaria = len(filas_secundaria) - len(secundaria_emparejada)
        avisos.append(
            f"{total_parejas} {'pareja cumple' if total_parejas == 1 else 'parejas cumplen'} "
            f"las condiciones; {sin_principal} "
            f"{'fila' if sin_principal == 1 else 'filas'} de la principal y "
            f"{sin_secundaria} {'fila' if sin_secundaria == 1 else 'filas'} "
            "de la otra tabla quedan sin pareja."
        )
    resultado = particionar(Tabla(columnas, filas), avisos=tuple(avisos))
    no_elegidas = [
        columna.nombre
        for columna in secundaria.columnas
        if columna.nombre not in elegidas_set and columna.nombre not in claves_igualdad_s
    ]
    palabra_anadidas = "añadida" if len(traidas) == 1 else "añadidas"
    palabra_elegidas = "elegida" if len(no_elegidas) == 1 else "elegidas"
    palabra_comparadas = "comparada" if len(claves_igualdad_s) == 1 else "comparadas"
    frase_no_duplica = (
        "que no se duplica porque ya está representada"
        if len(claves_igualdad_s) == 1
        else "que no se duplican porque ya están representadas"
    )
    cuentas = (
        f"Columnas: {len(principal.columnas)} de la principal + "
        f"{len(traidas)} {palabra_anadidas} de la otra tabla = {len(columnas)}. "
        f"De las {len(secundaria.columnas)} columnas de la otra tabla: "
        f"{len(traidas)} {palabra_anadidas}, {len(no_elegidas)} no "
        f"{palabra_elegidas} y {len(claves_igualdad_s)} "
        f"{palabra_comparadas} por igualdad, {frase_no_duplica} "
        "por la columna de la "
        "principal con la que se comparan. "
        f"Filas: {len(principal.filas)} en la principal y "
        f"{len(filas_secundaria)} en la otra tabla; "
        + (
            f"{coincidencias} de la principal "
            f"{'tiene' if coincidencias == 1 else 'tienen'} pareja; salen "
            if modo == "solo_sin_coincidencia_principal"
            else f"{total_parejas} {'pareja' if total_parejas == 1 else 'parejas'}; salen "
        )
        + f"{len(filas)} {'fila' if len(filas) == 1 else 'filas'} en total "
        f"({len(resultado.tabla.filas)} en la salida correcta y "
        f"{len(resultado.filas_error)} apartadas en la de error)."
    )
    if no_elegidas:
        lista = ", ".join(f"«{nombre}»" for nombre in no_elegidas)
        cuentas += f" No se añaden por no estar elegidas: {lista}."
    if renombradas:
        lista = ", ".join(f"«{antes}» sale como «{despues}»" for antes, despues in renombradas)
        cuentas += f" Mismo nombre que en la principal, con sufijo para no pisarla: {lista}."
    if union_guardada_antigua:
        cuentas += (
            " Esta unión se guardó antes de poder elegir columnas, así "
            "que se añaden todas como hasta ahora; edita el paso y "
            "desmarca las que no quieras."
        )
    return _con_aviso_cuentas(resultado, cuentas)


def _filas_sin_pareja(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Filas sin pareja en la otra tabla»: el anti-join en llano.

    Se queda con las filas de un lado que no cumplen las condiciones
    con ninguna fila del otro, con solo las columnas de ese lado. Es
    el «lo esperado que falta» sin montar Buscar + Filtrar vacío.
    Una clave vacía nunca empareja: esas filas salen como sin pareja
    y el aviso las cuenta aparte para que se revisen.
    """
    principal, secundaria = entradas[0], entradas[1]
    lado = parametros.get("lado") or "principal"
    if lado not in ("principal", "secundaria"):
        raise ValueError(
            "Elige qué filas quieres ver: las de la principal sin "
            "pareja en la otra tabla, o las de la otra tabla sin "
            "pareja en la principal."
        )
    condiciones = _condiciones_union(parametros, principal, secundaria)
    modo = (
        "solo_sin_coincidencia_principal"
        if lado == "principal"
        else "solo_sin_coincidencia_secundaria"
    )
    encontradas, secundaria_emparejada, _ = _parejas_union(condiciones, principal, secundaria, modo)
    if lado == "principal":
        tabla_lado, filas_lado = principal, principal.filas
        sin_pareja = [
            fila for fila, parejas in zip(filas_lado, encontradas, strict=True) if not parejas
        ]
        con_pareja = len(filas_lado) - len(sin_pareja)
        nombre_lado, nombre_otro = "la principal", "la otra tabla"
        columnas_clave = [c["principal"].nombre for c in condiciones]
    else:
        tabla_lado, filas_lado = secundaria, secundaria.filas
        sin_pareja = [fila for j, fila in enumerate(filas_lado) if j not in secundaria_emparejada]
        con_pareja = len(filas_lado) - len(sin_pareja)
        nombre_lado, nombre_otro = "la otra tabla", "la principal"
        columnas_clave = [c["secundaria"].nombre for c in condiciones]
    avisos = [
        f"{len(sin_pareja)} de {len(filas_lado)} "
        f"{'fila' if len(filas_lado) == 1 else 'filas'} de {nombre_lado} "
        f"no {'tiene' if len(sin_pareja) == 1 else 'tienen'} pareja en "
        f"{nombre_otro}; {con_pareja} sí "
        f"{'tiene' if con_pareja == 1 else 'tienen'}."
    ]
    con_clave_vacia = sum(
        1 for fila in sin_pareja if any(es_vacio(fila.get(nombre)) for nombre in columnas_clave)
    )
    if con_clave_vacia:
        avisos.append(
            f"{con_clave_vacia} de las que salen "
            f"{'tiene' if con_clave_vacia == 1 else 'tienen'} la clave "
            "vacía: sin clave no pueden tener pareja, revísalas antes "
            "de darlas por faltantes."
        )
    return particionar(
        Tabla(tabla_lado.columnas, [dict(fila) for fila in sin_pareja]),
        avisos=tuple(avisos),
    )


# Tope de combinaciones esperadas: cada combinación es una fila.
_MAX_COMBINACIONES_ESPERADAS = 2_000_000


def _combinaciones_distintas(tabla: Tabla, nombres: list[str]) -> tuple[list[dict], int]:
    """Combinaciones distintas de unas columnas, en orden de llegada.

    Las filas con alguna de esas columnas vacía no generan
    combinación: se cuentan aparte para avisar en llano.
    """
    vistas: set[tuple] = set()
    combinaciones: list[dict] = []
    con_vacio = 0
    for fila in tabla.filas:
        if any(es_vacio(fila.get(nombre)) for nombre in nombres):
            con_vacio += 1
            continue
        clave = tuple(_clave_union(fila.get(nombre)) for nombre in nombres)
        if clave in vistas:
            continue
        vistas.add(clave)
        combinaciones.append({nombre: fila.get(nombre) for nombre in nombres})
    return combinaciones, con_vacio


def _generar_esperadas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Generar combinaciones esperadas»: cada valor con cada valor.

    Combina las combinaciones distintas de las columnas elegidas en
    la primera tabla con las de la segunda (cliente × mes). Cruzado
    después con «Filas sin pareja en la otra tabla» dice lo esperado
    que falta. Sin columnas elegidas en un lado, error en llano.
    """
    principal, secundaria = entradas[0], entradas[1]
    nombres_p = _lista_columnas(
        principal, parametros.get("columnas_principal"), "columnas de la primera tabla"
    )
    nombres_s = _lista_columnas(
        secundaria, parametros.get("columnas_secundaria"), "columnas de la segunda tabla"
    )
    if not nombres_p:
        raise ValueError("Elige al menos una columna de la primera tabla, por ejemplo el cliente.")
    if not nombres_s:
        raise ValueError("Elige al menos una columna de la segunda tabla, por ejemplo el mes.")
    combinaciones_p, vacias_p = _combinaciones_distintas(principal, nombres_p)
    combinaciones_s, vacias_s = _combinaciones_distintas(secundaria, nombres_s)
    total = len(combinaciones_p) * len(combinaciones_s)
    if total > _MAX_COMBINACIONES_ESPERADAS:
        raise ValueError(
            f"Eso generaría {total:,}".replace(",", ".")
            + " combinaciones esperadas y es demasiado. Elige columnas "
            "con menos valores distintos o filtra antes una de las "
            "tablas."
        )
    usados = set(nombres_p)
    columnas = [principal.columna(nombre) for nombre in nombres_p]
    nombres_salida_s: list[tuple[str, str]] = []
    for nombre in nombres_s:
        nombre_salida = _nombre_libre(nombre, usados)
        usados.add(nombre_salida)
        nombres_salida_s.append((nombre, nombre_salida))
        columna = secundaria.columna(nombre)
        assert columna is not None
        columnas.append(Columna(nombre_salida, columna.tipo))
    filas = [
        {**combinacion_p, **{salida: combinacion_s[nombre] for nombre, salida in nombres_salida_s}}
        for combinacion_p in combinaciones_p
        for combinacion_s in combinaciones_s
    ]
    avisos = [
        f"Se han generado {total} "
        f"{'combinación esperada' if total == 1 else 'combinaciones esperadas'} "
        f"({len(combinaciones_p)} × {len(combinaciones_s)}). Crúzalas "
        "con lo que ha llegado usando «Filas sin pareja en la otra "
        "tabla» para ver las que faltan."
    ]
    for vacias, nombre_tabla in ((vacias_p, "la primera"), (vacias_s, "la segunda")):
        if vacias:
            avisos.append(
                f"{vacias} {'fila' if vacias == 1 else 'filas'} de "
                f"{nombre_tabla} tabla "
                f"{'tiene' if vacias == 1 else 'tienen'} la columna "
                "elegida vacía y no "
                f"{'genera' if vacias == 1 else 'generan'} combinación."
            )
    return particionar(
        Tabla(tuple(c for c in columnas if c is not None), filas),
        avisos=tuple(avisos),
    )


def _numero_o_none(valor: Valor, columna: str) -> Decimal | None:
    """Importe como Decimal; vacío es None y lo que no es número, error llano."""
    if es_vacio(valor):
        return None
    try:
        convertido = convertir(valor, "numero")
    except ValueError as exc:
        raise ValueError(f"«{columna}» vale «{valor}» y no es un número.") from exc
    assert isinstance(convertido, int | float)
    return Decimal(str(convertido))


def _dinero_texto(cantidad: Decimal) -> str:
    """Importe en llano con coma decimal: «1.234,50»."""
    texto = f"{abs(cantidad):,.2f}"
    entero, _, decimales = texto.partition(".")
    return f"{'-' if cantidad < 0 else ''}{entero.replace(',', '.')},{decimales}"


def _conciliar_con_reparto(
    *,
    principales: list,
    secundarias: list,
    errores: list,
    principal: Tabla,
    traidas: list,
    columnas_base: tuple,
    nombre_esta_en: str,
    etiquetas: dict,
    grupo_principal: str | None,
    grupo_secundaria: str | None,
    con_fecha: bool,
    tolerancia_dias: Decimal,
    tolerancia_centimos: Decimal,
    clave_grupo: Callable,
    importe_comparable: Callable,
    aviso_signo: str,
) -> ResultadoAccion:
    """Conciliar repartiendo: cobro agrupado y pago parcial.

    Primero cuadran las parejas exactas uno a uno (como sin reparto) y
    después el resto se reparte dentro del mismo grupo y signo, por
    orden de fecha y de llegada, hasta agotar cobro o factura. Sale
    una fila por asignación, con «estado del cobro», «importe
    asignado» (suma el total asignado) e «importe pendiente» (en la
    última asignación de cada factura, para no contarlo dos veces).
    Lo que sobra de un cobro sale en su fila de secundaria. La suma
    asignada es el menor de los totales compatibles, al céntimo salvo
    la tolerancia de céntimos, que se perdona y se dice en el aviso.
    Si en algún reparto había varias candidatas igual de válidas, el
    aviso lo dice: no se inventa la asignación en silencio.
    """
    tolerancia = tolerancia_centimos / Decimal(100)
    usados = {columna.nombre for columna in columnas_base}
    nombre_estado = _nombre_libre("estado del cobro", usados)
    usados.add(nombre_estado)
    nombre_asignado = _nombre_libre("importe asignado", usados)
    usados.add(nombre_asignado)
    nombre_pendiente = _nombre_libre("importe pendiente", usados)
    columnas = columnas_base + (
        Columna(nombre_estado, "texto"),
        Columna(nombre_asignado, "numero"),
        Columna(nombre_pendiente, "numero"),
    )

    necesarios: list[Decimal | None] = []
    for fila, cantidad, _dia in principales:
        comparable = importe_comparable(fila, cantidad)
        necesarios.append(-comparable if comparable is not None else None)
    resto_principal = [
        abs(necesario) if necesario is not None else Decimal(0) for necesario in necesarios
    ]
    resto_secundaria = [
        abs(cantidad) if cantidad is not None else Decimal(0)
        for _fila, cantidad, _dia in secundarias
    ]
    asignaciones: list[list[tuple[int, Decimal]]] = [[] for _ in principales]
    veces_secundaria = [0] * len(secundarias)
    ambigua = False

    def signo(valor: Decimal) -> int:
        return (valor > 0) - (valor < 0)

    def compatible(i: int, j: int) -> bool:
        necesario = necesarios[i]
        cantidad_secundaria = secundarias[j][1]
        if necesario is None or cantidad_secundaria is None:
            return False
        if clave_grupo(principales[i][0], grupo_principal) is None:
            return False
        if clave_grupo(principales[i][0], grupo_principal) != clave_grupo(
            secundarias[j][0], grupo_secundaria
        ):
            return False
        if signo(necesario) != signo(cantidad_secundaria):
            return False
        if con_fecha:
            dia, otro_dia = principales[i][2], secundarias[j][2]
            if dia is None or otro_dia is None:
                return False
            if abs((dia - otro_dia).days) > tolerancia_dias:
                return False
        return True

    def asignar(i: int, j: int, cantidad: Decimal) -> None:
        asignaciones[i].append((j, cantidad))
        veces_secundaria[j] += 1
        resto_principal[i] -= cantidad
        resto_secundaria[j] -= cantidad
        if resto_principal[i] <= tolerancia:
            resto_principal[i] = Decimal(0)
        if resto_secundaria[j] <= tolerancia:
            resto_secundaria[j] = Decimal(0)

    # 1) Parejas exactas primero, como en el uno a uno de siempre.
    for i in range(len(principales)):
        if necesarios[i] is None or resto_principal[i] == 0 and necesarios[i] != 0:
            continue
        candidatas = []
        for j in range(len(secundarias)):
            if veces_secundaria[j] or not compatible(i, j):
                continue
            diferencia = abs(necesarios[i] - secundarias[j][1])  # type: ignore[operator]
            if diferencia <= tolerancia:
                dias = 0
                if con_fecha:
                    dias = abs((principales[i][2] - secundarias[j][2]).days)
                candidatas.append((diferencia, dias, j))
        if not candidatas:
            continue
        candidatas.sort()
        if len(candidatas) > 1 and candidatas[0][:2] == candidatas[1][:2]:
            ambigua = True
        j = candidatas[0][2]
        asignar(i, j, resto_principal[i])
        resto_secundaria[j] = Decimal(0)

    # 2) Reparto del resto por fecha (las sin fecha, al final) y, a
    # igual fecha, por orden de llegada; cobros igual. Así el cobro
    # agrupado paga primero las facturas más antiguas.
    orden_principal = sorted(
        range(len(principales)),
        key=lambda i: (
            principales[i][2] is None,
            principales[i][2] or date.min,
            i,
        ),
    )
    orden_secundaria = sorted(
        range(len(secundarias)),
        key=lambda j: (secundarias[j][2] is None, secundarias[j][2] or date.min, j),
    )
    for i in orden_principal:
        while resto_principal[i] > 0:
            candidatas = [
                j for j in orden_secundaria if resto_secundaria[j] > 0 and compatible(i, j)
            ]
            if not candidatas:
                break
            if len(candidatas) > 1:
                fechas = [secundarias[j][2] for j in candidatas[:2]]
                if not con_fecha or fechas[0] == fechas[1]:
                    ambigua = True
            j = candidatas[0]
            asignar(i, j, min(resto_principal[i], resto_secundaria[j]))

    filas: list[dict] = []
    pagadas = en_parte = sin_pagar = 0
    total_asignado = Decimal(0)
    for i, (fila, _cantidad, _dia) in enumerate(principales):
        asignado_total = sum((cantidad for _j, cantidad in asignaciones[i]), Decimal(0))
        total_asignado += asignado_total
        pendiente = resto_principal[i]
        if necesarios[i] is None:
            estado = "sin importe"
        elif pendiente == 0:
            estado = "pagada del todo"
            pagadas += 1
        elif asignado_total > 0:
            estado = f"pagada en parte: faltan {_dinero_texto(pendiente)}"
            en_parte += 1
        else:
            estado = "sin pagar"
            sin_pagar += 1
        if not asignaciones[i]:
            nueva = dict(fila)
            for _columna, nombre_salida in traidas:
                nueva[nombre_salida] = None
            nueva[nombre_esta_en] = etiquetas["etiqueta_principal"]
            nueva[nombre_estado] = estado
            nueva[nombre_asignado] = 0.0
            nueva[nombre_pendiente] = float(pendiente) if necesarios[i] is not None else None
            filas.append(nueva)
            continue
        for posicion, (j, cantidad) in enumerate(asignaciones[i]):
            nueva = dict(fila)
            otra = secundarias[j][0]
            for columna, nombre_salida in traidas:
                nueva[nombre_salida] = otra.get(columna.nombre)
            nueva[nombre_esta_en] = etiquetas["etiqueta_ambas"]
            texto_estado = estado
            if veces_secundaria[j] > 1:
                texto_estado += f"; el cobro se reparte entre {veces_secundaria[j]} facturas"
            nueva[nombre_estado] = texto_estado
            nueva[nombre_asignado] = float(cantidad)
            # El pendiente va solo en la última asignación: sumarlo en
            # todas las filas lo contaría varias veces.
            nueva[nombre_pendiente] = (
                float(pendiente) if posicion == len(asignaciones[i]) - 1 else None
            )
            filas.append(nueva)
    sobra_total = Decimal(0)
    cobros_repartidos = sum(1 for veces in veces_secundaria if veces > 1)
    for j, (otra, cantidad, _dia) in enumerate(secundarias):
        sobra = resto_secundaria[j]
        if veces_secundaria[j] and sobra == 0:
            continue
        sobra_total += sobra
        nueva = {nombre: None for nombre in principal.nombres()}
        if grupo_principal is not None and grupo_secundaria is not None:
            nueva[grupo_principal] = otra.get(grupo_secundaria)
        for columna, nombre_salida in traidas:
            nueva[nombre_salida] = otra.get(columna.nombre)
        nueva[nombre_esta_en] = etiquetas["etiqueta_secundaria"]
        if cantidad is None:
            nueva[nombre_estado] = "sin importe"
        elif veces_secundaria[j]:
            nueva[nombre_estado] = f"sobran {_dinero_texto(sobra)} sin asignar"
        else:
            nueva[nombre_estado] = "sin asignar"
        nueva[nombre_asignado] = 0.0
        nueva[nombre_pendiente] = float(sobra) if cantidad is not None else None
        filas.append(nueva)
    aviso = (
        f"Reparto hecho: asignados {_dinero_texto(total_asignado)} en "
        f"{sum(len(a) for a in asignaciones)} asignaciones; {pagadas} "
        f"pagadas del todo, {en_parte} en parte y {sin_pagar} sin pagar; "
        f"{cobros_repartidos} cobros repartidos entre varias facturas; "
        f"sobran {_dinero_texto(sobra_total)} sin asignar. Primero han "
        "cuadrado las parejas exactas y después se ha repartido por "
        "orden de fecha dentro de cada grupo."
    )
    if tolerancia > 0:
        aviso += (
            f" Las diferencias de hasta {_dinero_texto(tolerancia)} se "
            "han dado por pagadas (tolerancia de céntimos)."
        )
    if ambigua:
        aviso += (
            " Ojo: había varias formas de repartir igual de válidas y se "
            "ha seguido el orden de fecha y de llegada; revísalo antes "
            "de darlo por bueno."
        )
    if grupo_principal is not None:
        aviso += (
            f" Cada valor de «{grupo_principal}» se ha repartido por "
            "separado: ningún importe se ha cruzado entre grupos."
        )
    aviso += aviso_signo
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores), avisos=(aviso,))


def _conciliar(parametros: dict, principal: Tabla, secundaria: Tabla) -> ResultadoAccion:
    """Modo conciliar de «Unir dos tablas»: uno a uno por importe.

    Empareja cada fila principal con como mucho una secundaria cuyo
    importe sea el mismo (dentro de la tolerancia de céntimos) y cuya
    fecha diste como mucho la tolerancia de días, si se dan las
    columnas de fecha. El signo se compara según ``signo_importes``:
    ``contrario`` (defecto, banco contra contabilidad), ``mismo`` (un
    cobro positivo en las dos tablas) o ``segun_valor`` (las filas de
    la principal cuyo valor en ``columna_signo_principal`` está en
    ``valor_signo_cambiado`` se comparan con el signo cambiado; así
    emitidas y recibidas con el total siempre positivo cuadran contra
    el banco sin columnas técnicas de signo). Añade la columna «está
    en» con la etiqueta de cada lado o la de las dos. Un cobro que
    paga varias facturas no se empareja: queda sin pareja en su lado.
    Con columna de grupo, cada valor se concilia por separado (un
    importe de un cliente nunca se cruza con otro) y el grupo vacío no
    empareja con nada, como las claves vacías de la unión.
    """
    importe_principal = _columna_existente(
        principal, parametros.get("columna_importe_principal"), "columna de importe principal"
    ).nombre
    importe_secundaria = _columna_existente(
        secundaria, parametros.get("columna_importe_secundaria"), "columna de importe secundaria"
    ).nombre
    fecha_principal_cruda = parametros.get("columna_fecha_principal")
    fecha_secundaria_cruda = parametros.get("columna_fecha_secundaria")
    if bool(fecha_principal_cruda) != bool(fecha_secundaria_cruda):
        raise ValueError(
            "Para conciliar por fecha elige la columna de fecha en las dos tablas, o en ninguna."
        )
    grupo_principal_crudo = parametros.get("columna_grupo_principal")
    grupo_secundaria_crudo = parametros.get("columna_grupo_secundaria")
    if bool(grupo_principal_crudo) != bool(grupo_secundaria_crudo):
        raise ValueError(
            "Para conciliar por grupo elige la columna de grupo en las dos "
            "tablas (por ejemplo el cliente en las dos), o en ninguna."
        )
    grupo_principal = (
        _columna_existente(principal, grupo_principal_crudo, "columna de grupo principal").nombre
        if grupo_principal_crudo
        else None
    )
    grupo_secundaria = (
        _columna_existente(
            secundaria, grupo_secundaria_crudo, "columna de grupo de la otra tabla"
        ).nombre
        if grupo_secundaria_crudo
        else None
    )
    fecha_principal = (
        _columna_existente(principal, fecha_principal_cruda, "columna de fecha principal").nombre
        if fecha_principal_cruda
        else None
    )
    fecha_secundaria = (
        _columna_existente(secundaria, fecha_secundaria_cruda, "columna de fecha secundaria").nombre
        if fecha_secundaria_cruda
        else None
    )
    signo_importes = parametros.get("signo_importes") or "contrario"
    if signo_importes not in ("contrario", "mismo", "segun_valor"):
        raise ValueError(
            "Elige cómo vienen los importes: con el signo contrario, "
            "con el mismo signo o según un valor de la principal."
        )
    columna_signo = None
    valores_signo_cambiado: set[str] = set()
    if signo_importes == "segun_valor":
        if not parametros.get("columna_signo_principal"):
            raise ValueError(
                "Para conciliar según un valor elige la columna que "
                "dice el tipo en la principal (por ejemplo «tipo»)."
            )
        columna_signo = _columna_existente(
            principal, parametros.get("columna_signo_principal"), "columna del tipo"
        ).nombre
        crudo_valores = parametros.get("valor_signo_cambiado")
        if isinstance(crudo_valores, str):
            valores_signo_cambiado = {
                parte.strip().casefold()
                for parte in crudo_valores.replace(";", ",").split(",")
                if parte.strip()
            }
        if not valores_signo_cambiado:
            raise ValueError(
                "Di qué valor va con el signo cambiado (por ejemplo "
                "«emitida»), o elige otra forma de comparar el signo."
            )
    tolerancia_dias = _numero_parametro(parametros, "tolerancia_dias", 0)
    tolerancia_centimos = _numero_parametro(parametros, "tolerancia_centimos", 0)
    if tolerancia_dias < 0 or tolerancia_centimos < 0:
        raise ValueError("Las tolerancias de conciliar no pueden ser negativas.")
    etiquetas = {}
    for clave, por_defecto in (
        ("etiqueta_principal", "principal"),
        ("etiqueta_secundaria", "secundaria"),
        ("etiqueta_ambas", "las dos"),
    ):
        cruda = parametros.get(clave)
        etiquetas[clave] = (
            cruda.strip() if isinstance(cruda, str) and cruda.strip() else por_defecto
        )
    nombre_esta_en_crudo = parametros.get("columna_esta_en") or "está en"
    if not isinstance(nombre_esta_en_crudo, str) or not nombre_esta_en_crudo.strip():
        raise ValueError("Pon un nombre a la columna «está en».")
    nombre_esta_en = nombre_esta_en_crudo.strip()
    usados = set(principal.nombres()) | {nombre_esta_en}
    if nombre_esta_en in principal.nombres():
        raise ValueError(
            f"Ya hay una columna llamada «{nombre_esta_en}». Elige otro nombre "
            "para la columna «está en»."
        )
    traidas: list[tuple[Columna, str]] = []
    for columna in secundaria.columnas:
        nombre_salida = _nombre_libre(columna.nombre, usados)
        usados.add(nombre_salida)
        traidas.append((columna, nombre_salida))
    columnas = (
        principal.columnas
        + tuple(Columna(nombre_salida, columna.tipo) for columna, nombre_salida in traidas)
        + (Columna(nombre_esta_en, "texto"),)
    )

    def datos(fila: dict, importe: str, fecha: str | None) -> tuple[Decimal | None, date | None]:
        cantidad = _numero_o_none(fila.get(importe), importe)
        dia = None
        if fecha is not None and not es_vacio(fila.get(fecha)):
            try:
                dia = _fecha_de_valor(fila.get(fecha))
            except ValueError as exc:
                raise ValueError(f"«{fecha}» vale «{fila.get(fecha)}» y no es una fecha.") from exc
        return cantidad, dia

    # Las filas con importe o fecha que no valen van a error con su
    # motivo; las de importe vacío no emparejan (vacío no es 0) y quedan
    # en su lado.
    errores: list[FilaError] = []
    principales: list[tuple[dict, Decimal | None, date | None]] = []
    for fila in principal.filas:
        try:
            cantidad, dia = datos(fila, importe_principal, fecha_principal)
        except ValueError as exc:
            errores.append(FilaError(fila, (importe_principal,), str(exc)))
        else:
            principales.append((fila, cantidad, dia))
    secundarias: list[tuple[dict, Decimal | None, date | None]] = []
    for fila in secundaria.filas:
        try:
            cantidad, dia = datos(fila, importe_secundaria, fecha_secundaria)
        except ValueError as exc:
            errores.append(FilaError(fila, (importe_secundaria,), str(exc)))
        else:
            secundarias.append((fila, cantidad, dia))

    # Con grupo, las secundarias libres se reparten por valor de grupo:
    # una principal solo mira las de su mismo grupo. Sin grupo, un solo
    # saco (clave None) y el comportamiento es el de siempre.
    def clave_grupo(fila: dict, columna: str | None) -> tuple | None:
        if columna is None:
            return ("todas",)
        return _clave_union(fila.get(columna))

    libres_por_grupo: dict[tuple, set[int]] = {}
    for indice, (fila_secundaria, _, _) in enumerate(secundarias):
        clave = clave_grupo(fila_secundaria, grupo_secundaria)
        if clave is not None:
            libres_por_grupo.setdefault(clave, set()).add(indice)
    libres = set(range(len(secundarias)))

    def importe_comparable(fila: dict, cantidad: Decimal | None) -> Decimal | None:
        """Importe principal listo para sumar contra la secundaria.

        Con signo contrario se suma tal cual (500 + -500 = 0); con el
        mismo signo se cambia antes (-500 + 500 = 0); según valor, solo
        se cambia en las filas del valor indicado («emitida»).
        """
        if cantidad is None:
            return None
        if signo_importes == "mismo":
            return -cantidad
        if signo_importes == "segun_valor" and columna_signo is not None:
            valor = fila.get(columna_signo)
            if isinstance(valor, str) and valor.strip().casefold() in valores_signo_cambiado:
                return -cantidad
        return cantidad

    if _es_si(parametros.get("reparto"), "reparto en conciliar"):
        aviso_signo = ""
        if signo_importes == "mismo":
            aviso_signo = " Importes comparados con el mismo signo en las dos tablas."
        elif signo_importes == "segun_valor":
            aviso_signo = (
                f" Importes comparados según «{columna_signo}»: "
                f"«{'», «'.join(sorted(valores_signo_cambiado))}» con el "
                "signo cambiado."
            )
        return _conciliar_con_reparto(
            principales=principales,
            secundarias=secundarias,
            errores=errores,
            principal=principal,
            traidas=traidas,
            columnas_base=columnas,
            nombre_esta_en=nombre_esta_en,
            etiquetas=etiquetas,
            grupo_principal=grupo_principal,
            grupo_secundaria=grupo_secundaria,
            con_fecha=fecha_principal is not None,
            tolerancia_dias=Decimal(str(tolerancia_dias)),
            tolerancia_centimos=Decimal(str(tolerancia_centimos)),
            clave_grupo=clave_grupo,
            importe_comparable=importe_comparable,
            aviso_signo=aviso_signo,
        )

    filas: list[dict] = []
    emparejadas = 0
    sin_pareja: list[tuple[dict, Decimal | None, date | None]] = []
    # Resumen por grupo para el aviso: valor visible → [parejas, solo
    # principal, solo secundaria], en orden de primera aparición.
    resumen_grupos: dict[tuple, list] = {}

    def anotar_grupo(clave: tuple | None, valor: object, posicion: int) -> None:
        if grupo_principal is None:
            return
        entrada = resumen_grupos.setdefault(clave or ("vacio",), [valor, 0, 0, 0])
        entrada[posicion] += 1

    for fila, cantidad, dia in principales:
        clave_fila = clave_grupo(fila, grupo_principal)
        mejor: int | None = None
        mejor_clave: tuple[Decimal, int, int] | None = None
        comparable = importe_comparable(fila, cantidad)
        if comparable is not None and clave_fila is not None:
            for indice in sorted(libres_por_grupo.get(clave_fila, ())):
                _, otra_cantidad, otro_dia = secundarias[indice]
                if otra_cantidad is None:
                    continue
                diferencia_centimos = abs(comparable + otra_cantidad) * 100
                if diferencia_centimos > tolerancia_centimos:
                    continue
                diferencia_dias = 0
                if fecha_principal is not None:
                    if dia is None or otro_dia is None:
                        continue
                    diferencia_dias = abs((dia - otro_dia).days)
                    if diferencia_dias > tolerancia_dias:
                        continue
                clave = (diferencia_centimos, diferencia_dias, indice)
                if mejor_clave is None or clave < mejor_clave:
                    mejor, mejor_clave = indice, clave
        nueva = dict(fila)
        if mejor is not None:
            libres.discard(mejor)
            if clave_fila is not None:
                libres_por_grupo[clave_fila].discard(mejor)
            emparejadas += 1
            otra = secundarias[mejor][0]
            for columna, nombre_salida in traidas:
                nueva[nombre_salida] = otra.get(columna.nombre)
            nueva[nombre_esta_en] = etiquetas["etiqueta_ambas"]
            anotar_grupo(clave_fila, fila.get(grupo_principal or ""), 1)
        else:
            sin_pareja.append((fila, cantidad, dia))
            for _, nombre_salida in traidas:
                nueva[nombre_salida] = None
            nueva[nombre_esta_en] = etiquetas["etiqueta_principal"]
            anotar_grupo(clave_fila, fila.get(grupo_principal or ""), 2)
        filas.append(nueva)
    for indice in sorted(libres):
        otra = secundarias[indice][0]
        nueva = {nombre: None for nombre in principal.nombres()}
        if grupo_principal is not None and grupo_secundaria is not None:
            # La fila que solo está en la secundaria enseña su grupo en
            # la columna de grupo de la principal, para reconocerla.
            nueva[grupo_principal] = otra.get(grupo_secundaria)
            anotar_grupo(clave_grupo(otra, grupo_secundaria), otra.get(grupo_secundaria), 3)
        for columna, nombre_salida in traidas:
            nueva[nombre_salida] = otra.get(columna.nombre)
        nueva[nombre_esta_en] = etiquetas["etiqueta_secundaria"]
        filas.append(nueva)
    aviso = (
        f"Conciliadas {emparejadas} parejas uno a uno; quedan "
        f"{len(principales) - emparejadas} solo en la principal y "
        f"{len(libres)} solo en la secundaria. Un cobro que paga varias "
        "facturas no se empareja solo."
    )
    if grupo_principal is not None:
        partes = []
        for valor, parejas, solo_principal, solo_secundaria in list(resumen_grupos.values())[:8]:
            nombre = "sin grupo" if es_vacio(valor) else f"«{valor}»"
            partes.append(
                f"{nombre}: {parejas} conciliadas, {solo_principal} solo "
                f"en la principal, {solo_secundaria} solo en la secundaria"
            )
        resto = len(resumen_grupos) - len(partes)
        if resto > 0:
            partes.append(f"y {resto} grupos más")
        aviso = (
            f"Conciliado por separado para cada valor de «{grupo_principal}» "
            f"({len(resumen_grupos)} grupos; ningún importe se ha cruzado "
            f"entre grupos). " + aviso + " Por grupo: " + "; ".join(partes) + "."
        )
    if signo_importes == "mismo":
        aviso += " Importes comparados con el mismo signo en las dos tablas."
    elif signo_importes == "segun_valor":
        aviso += (
            f" Importes comparados según «{columna_signo}»: "
            f"«{'», «'.join(sorted(valores_signo_cambiado))}» con el signo cambiado."
        )
    if signo_importes in ("contrario", "mismo"):
        # Sugerencia sin ruido: si con el otro signo cuadrarían más
        # parejas de las que han cuadrado, se dice; no se cambia nada.
        libres_alternativos = set(libres)
        potenciales = 0
        for fila, cantidad, dia in sin_pareja:
            if cantidad is None:
                continue
            clave_fila = clave_grupo(fila, grupo_principal)
            if clave_fila is None:
                continue
            for indice in sorted(libres_alternativos):
                fila_secundaria, otra_cantidad, otro_dia = secundarias[indice]
                if (
                    otra_cantidad is None
                    or clave_grupo(fila_secundaria, grupo_secundaria) != clave_fila
                ):
                    continue
                alternativo = cantidad if signo_importes == "mismo" else -cantidad
                if abs(alternativo + otra_cantidad) * 100 > tolerancia_centimos:
                    continue
                if fecha_principal is not None and (
                    dia is None or otro_dia is None or abs((dia - otro_dia).days) > tolerancia_dias
                ):
                    continue
                potenciales += 1
                libres_alternativos.discard(indice)
                break
        if potenciales >= 2 and potenciales > emparejadas:
            otro = (
                "el mismo signo en las dos tablas"
                if signo_importes == "contrario"
                else ("el signo contrario en la otra tabla")
            )
            aviso += (
                f" Parece que los importes vienen con {otro}: "
                f"{potenciales} parejas más cuadrarían cambiando "
                "«Cómo vienen los importes» en este paso."
            )
    avisos = (aviso,)
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores), avisos=avisos)


def _tipo_apilado(tipo_a: str, tipo_b: str) -> str:
    """Tipo resultante al apilar dos columnas con el mismo nombre."""
    if tipo_a == tipo_b:
        return tipo_a
    if {tipo_a, tipo_b} == {"entero", "numero"}:
        return "numero"
    if "porcentaje" in (tipo_a, tipo_b) and {tipo_a, tipo_b} <= {
        "entero",
        "numero",
        "porcentaje",
    }:
        return "porcentaje"
    if tipo_a == "texto":
        return tipo_b
    if tipo_b == "texto":
        return tipo_a
    return "texto"


def _apilar(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """Apila dos o más tablas uniendo las columnas de todas.

    Con ``columna_origen`` añade una columna que dice de qué tabla viene
    cada fila, con los nombres de ``origenes`` si llegan (uno por tabla)
    o «tabla 1», «tabla 2»…
    """
    if len(entradas) < 2:
        raise ValueError("«Apilar tablas» necesita al menos dos tablas de entrada.")
    columnas: list[Columna] = []
    tipos_por_columna: dict[str, list[str]] = {}
    for tabla in entradas:
        for columna in tabla.columnas:
            tipos = tipos_por_columna.setdefault(columna.nombre, [])
            if columna.tipo not in tipos:
                tipos.append(columna.tipo)
            existente = next((c for c in columnas if c.nombre == columna.nombre), None)
            if existente is None:
                columnas.append(columna)
            else:
                fusionada = Columna(columna.nombre, _tipo_apilado(existente.tipo, columna.tipo))
                columnas[columnas.index(existente)] = fusionada
    avisos: list[str] = []
    for columna in columnas:
        tipos = tipos_por_columna[columna.nombre]
        if len(tipos) < 2 or set(tipos) <= {"entero", "numero", "porcentaje"}:
            continue
        nombres = " y ".join(nombre_visible_tipo(tipo) for tipo in tipos)
        if columna.tipo == "texto":
            avisos.append(
                f"«{columna.nombre}» viene como {nombres} según la tabla: "
                "al apilar queda como texto, sin perder ningún valor."
            )
        else:
            avisos.append(
                f"«{columna.nombre}» viene como {nombres} según la tabla: "
                f"al apilar queda como {nombre_visible_tipo(columna.tipo)} y "
                "los valores que no encajan van a la salida de error de "
                "este paso. Pon «Cambiar el tipo» justo después y cámbiala "
                "a Texto para recuperarlos todos."
            )
    con_origen = _es_si(parametros.get("columna_origen"), "columna de origen")
    nombre_origen = None
    origenes: list[str] = []
    if con_origen:
        crudo = parametros.get("nombre_columna_origen") or "origen"
        if not isinstance(crudo, str) or not crudo.strip():
            raise ValueError("Pon un nombre a la columna de origen.")
        nombre_origen = crudo.strip()
        if any(c.nombre == nombre_origen for c in columnas):
            raise ValueError(
                f"Ya hay una columna llamada «{nombre_origen}». Elige otro "
                "nombre para la columna de origen."
            )
        crudos = parametros.get("origenes")
        if crudos is not None:
            if not isinstance(crudos, list | tuple):
                raise ValueError("Escribe un nombre de origen por tabla.")
            for origen in crudos:
                if not isinstance(origen, str) or not origen.strip():
                    raise ValueError("Cada nombre de origen debe ser un texto no vacío.")
                origenes.append(origen.strip())
            # Añadir o quitar una tabla no debe romper el paso: los
            # nombres que faltan se completan y los que sobran se dejan
            # fuera (el editor del lienzo mantiene la lista al día).
            origenes = origenes[: len(entradas)] + [
                f"tabla {i}" for i in range(len(origenes) + 1, len(entradas) + 1)
            ]
        else:
            origenes = [f"tabla {i}" for i in range(1, len(entradas) + 1)]
        columnas.append(Columna(nombre_origen, "texto"))
    filas: list[dict] = []
    for indice, tabla in enumerate(entradas):
        for fila in tabla.filas:
            nueva = dict(fila)
            if nombre_origen is not None:
                nueva[nombre_origen] = origenes[indice]
            filas.append(nueva)
    return particionar(Tabla(tuple(columnas), filas), avisos=tuple(avisos))


def apilar_con_apartadas(
    parametros: dict,
    entradas: list[Tabla],
    apartadas_por_entrada: list[tuple[FilaError, ...]],
) -> ResultadoAccion:
    """Apila llevando también las apartadas de cada tabla de entrada.

    Las filas que cada fuente o paso anterior apartó en su salida de
    error atraviesan el apilado en la salida de error de este paso, ya
    con las columnas de la tabla junta y su origen: así un «Cambiar el
    tipo» justo después rescata las de todas las tablas de una vez, en
    vez de perderlas al apilar primero y limpiar después.

    Args:
        parametros: parámetros de «Apilar tablas».
        entradas: tablas buenas de entrada, en orden de puerto.
        apartadas_por_entrada: filas de error de cada entrada, en el
            mismo orden (vacío si esa entrada viene de la salida de
            error, que ya viaja como tabla buena).

    Returns:
        Resultado del apilado con las apartadas en ``filas_error``.
    """
    resultado = _apilar(parametros, entradas)
    apartadas: list[FilaError] = []
    con_origen = _es_si(parametros.get("columna_origen"), "columna de origen")
    nombre_origen = None
    origenes: list[str] = []
    if con_origen:
        nombre_origen = str(parametros.get("nombre_columna_origen") or "origen").strip()
        crudos = parametros.get("origenes")
        if isinstance(crudos, list | tuple):
            origenes = [str(origen).strip() for origen in crudos]
        origenes = origenes[: len(entradas)] + [
            f"tabla {i}" for i in range(len(origenes) + 1, len(entradas) + 1)
        ]
    for indice, errores in enumerate(apartadas_por_entrada):
        for error in errores:
            fila = dict(error.fila)
            if nombre_origen is not None:
                fila[nombre_origen] = origenes[indice]
            apartadas.append(FilaError(fila, error.columnas_malas, error.motivo))
    if not apartadas:
        return resultado
    avisos = list(resultado.avisos)
    avisos.append(
        f"{len(apartadas)} fila viene apartada de las tablas de entrada "
        "y queda en la salida de error de este paso."
        if len(apartadas) == 1
        else f"{len(apartadas)} filas vienen apartadas de las tablas de "
        "entrada y quedan en la salida de error de este paso."
    )
    return ResultadoAccion(
        resultado.tabla,
        tuple(resultado.filas_error) + tuple(apartadas),
        tuple(avisos),
        resultado.descartadas,
    )


def _buscar_en_otra(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    principal, secundaria = entradas[0], entradas[1]
    columna_principal = _columna_existente(
        principal, parametros.get("clave_principal"), "clave principal"
    )
    columna_secundaria = _columna_existente(
        secundaria, parametros.get("clave_secundaria"), "clave de la otra tabla"
    )
    clave_principal = columna_principal.nombre
    clave_secundaria = columna_secundaria.nombre
    tipo_clave = _tipo_efectivo_union(columna_principal.tipo, columna_secundaria.tipo)
    a_traer = _lista_columnas(secundaria, parametros.get("columnas_a_traer"), "columnas a traer")
    if not a_traer:
        raise ValueError("Elige al menos una columna a traer de la otra tabla.")
    si_no_encuentra = parametros.get("si_no_encuentra") or "vacio"
    if si_no_encuentra not in ("vacio", "cero", "error"):
        raise ValueError(
            "Elige qué hacer si no encuentra: dejar vacío, poner 0 en las "
            "columnas de número o mandar la fila a la salida de error."
        )
    usados = set(principal.nombres())
    traidas: list[tuple[Columna, str]] = []
    for nombre in a_traer:
        columna = secundaria.columna(nombre)
        assert columna is not None  # ya validada en _lista_columnas
        nombre_salida = _nombre_libre(nombre, usados)
        usados.add(nombre_salida)
        traidas.append((columna, nombre_salida))
    columnas = principal.columnas + tuple(
        Columna(nombre_salida, columna.tipo) for columna, nombre_salida in traidas
    )
    indice = _indice_secundaria(secundaria, clave_secundaria, tipo_clave)
    buscadas: set[tuple[str, object]] = set()
    filas: list[dict] = []
    errores: list[FilaError] = []
    sin_coincidencia = 0
    for fila in principal.filas:
        clave_union = _clave_union_tipo(fila.get(clave_principal), tipo_clave)
        if clave_union:
            buscadas.add(clave_union)
        encontradas = indice.get(clave_union, []) if clave_union else []
        nueva = dict(fila)
        if encontradas:
            otra = encontradas[0]  # buscar trae la primera que coincida
            for columna, nombre_salida in traidas:
                nueva[nombre_salida] = otra.get(columna.nombre)
            filas.append(nueva)
        else:
            sin_coincidencia += 1
            if si_no_encuentra == "error":
                for _, nombre_salida in traidas:
                    nueva[nombre_salida] = None
                errores.append(
                    FilaError(
                        nueva,
                        (clave_principal,),
                        f"«{clave_principal}» vale «{fila.get(clave_principal)}» y no "
                        "está en la otra tabla.",
                    )
                )
                continue
            for columna, nombre_salida in traidas:
                # El 0 solo tiene sentido en columnas de número; en las
                # demás, vacío sigue siendo vacío.
                nueva[nombre_salida] = (
                    0
                    if si_no_encuentra == "cero"
                    and columna.tipo in ("entero", "numero", "porcentaje")
                    else None
                )
            filas.append(nueva)
    lista_avisos: list[str] = []
    # Cuentas de la otra tabla que cuadran con su total: usadas (la
    # primera de cada clave buscada), repetidas no traídas y sin
    # pareja (incluida la clave vacía). Antes las sin pareja
    # desaparecían en silencio y el aviso de repetidas contaba
    # también claves que nadie había buscado.
    usadas = sum(1 for clave in buscadas if clave in indice)
    repetidas_no_traidas = sum(len(indice[clave]) - 1 for clave in buscadas if clave in indice)
    sin_pareja_secundaria = len(secundaria.filas) - usadas - repetidas_no_traidas
    vacias_secundaria = sum(1 for fila in secundaria.filas if es_vacio(fila.get(clave_secundaria)))
    if repetidas_no_traidas or sin_pareja_secundaria:
        partes = [f"{usadas} se ha usado" if usadas == 1 else f"{usadas} se han usado"]
        if repetidas_no_traidas:
            partes.append(
                f"{repetidas_no_traidas} no se ha traído por clave repetida "
                f"en «{clave_secundaria}» (se trae la primera)"
                if repetidas_no_traidas == 1
                else f"{repetidas_no_traidas} no se han traído por clave "
                f"repetida en «{clave_secundaria}» (se trae la primera)"
            )
        if sin_pareja_secundaria:
            detalle_vacias = (
                f" ({vacias_secundaria} con la clave vacía)" if vacias_secundaria else ""
            )
            partes.append(
                f"{sin_pareja_secundaria} no tiene pareja en la principal{detalle_vacias}"
                if sin_pareja_secundaria == 1
                else f"{sin_pareja_secundaria} no tienen pareja en la principal{detalle_vacias}"
            )
        total_secundaria = len(secundaria.filas)
        lista_avisos.append(
            f"De {'la fila' if total_secundaria == 1 else f'las {total_secundaria} filas'} "
            f"de la otra tabla: {', '.join(partes)}."
        )
    if sin_coincidencia and si_no_encuentra != "error":
        que = (
            "las columnas traídas de número quedan a 0 y las demás vacías"
            if si_no_encuentra == "cero"
            else "las columnas traídas quedan vacías"
        )
        lista_avisos.append(
            f"{sin_coincidencia} fila no ha encontrado coincidencia en la otra tabla; {que}."
            if sin_coincidencia == 1
            else f"{sin_coincidencia} filas no han encontrado coincidencia en la otra tabla; {que}."
        )
    return particionar(
        Tabla(columnas, filas), errores_previos=tuple(errores), avisos=tuple(lista_avisos)
    )


# Abreviaturas comunes que no deben bajar el parecido: se expanden a la
# misma palabra en los dos lados. Las formas jurídicas se quitan: «Talleres
# Pérez S.L.» y «Talleres Pérez» son el mismo nombre a estos efectos.
_ABREVIATURAS_PARECIDO = {
    "cia": "compania",
    "hnos": "hermanos",
    "hno": "hermano",
    "fco": "francisco",
    "fca": "francisca",
    "ma": "maria",
    "compañia": "compania",
    "sta": "santa",
    "sto": "santo",
    "sra": "senora",
    "sr": "senor",
    "dra": "doctora",
    "dr": "doctor",
    "avda": "avenida",
    "av": "avenida",
    "pza": "plaza",
    "ntra": "nuestra",
    "nta": "nuestra",
    "gral": "general",
    "adm": "administracion",
    "dist": "distribuciones",
    "serv": "servicios",
    "com": "comercial",
    "ind": "industrial",
}
_FORMAS_JURIDICAS = {"sa", "sl", "slu", "sc", "scoop", "cb", "sau", "sll"}
_PALABRAS_VACIAS_PARECIDO = {"de", "la", "el", "los", "las", "y", "e", "en", "del", "al"}
# Comparaciones texto a texto que se hacen como máximo en un paso: por
# encima, se para en llano en vez de colgar la aplicación.
_MAX_COMPARACIONES_PARECIDOS = 2_000_000
# Por debajo de este producto se compara todo con todo (exacto); por
# encima se bloquea por palabras compartidas o que empiezan igual.
_UMBRAL_BLOQUEO_PARECIDOS = 200_000


def _tokens_parecido(valor: object) -> tuple[str, ...]:
    """Texto normalizado en palabras para comparar parecidos.

    Sin acentos (la ñ se conserva), en minúsculas, sin puntuación,
    abreviaturas expandidas y sin formas jurídicas ni palabras vacías.
    «J. GARCÍA LÓPEZ» → («j», «garcia», «lopez»).
    """
    if es_vacio(valor):
        return ()
    texto = _sin_acentos(str(valor).casefold()).replace("mª", "maria")
    # Formas jurídicas con puntos («s.l.», «s. a.») antes de quitarlos.
    texto = re.sub(r"\bs\.?\s?[al]\.?\s?u?\.?\b", " ", texto)
    texto = re.sub(r"[^a-zñ0-9]+", " ", texto)
    tokens: list[str] = []
    for token in texto.split():
        if token in _FORMAS_JURIDICAS or token in _PALABRAS_VACIAS_PARECIDO:
            continue
        tokens.append(_ABREVIATURAS_PARECIDO.get(token, token))
    return tuple(tokens)


def _distancia_edicion(a: str, b: str) -> int:
    """Distancia de Levenshtein entre dos textos cortos."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    anterior = list(range(len(b) + 1))
    for i, letra_a in enumerate(a, start=1):
        actual = [i]
        for j, letra_b in enumerate(b, start=1):
            actual.append(
                min(
                    anterior[j] + 1,
                    actual[j - 1] + 1,
                    anterior[j - 1] + (0 if letra_a == letra_b else 1),
                )
            )
        anterior = actual
    return anterior[-1]


def _parecido_palabra(a: str, b: str) -> float:
    """Parecido 0–1 entre dos palabras: igual, inicial o letras cambiadas."""
    if a == b:
        return 1.0
    # Una inicial vale por la palabra que empieza por esa letra
    # («j» por «juan»), pero no del todo: también podría ser «jose».
    if len(a) == 1 and b.startswith(a):
        return 0.9
    if len(b) == 1 and a.startswith(b):
        return 0.9
    return 1.0 - _distancia_edicion(a, b) / max(len(a), len(b))


def _parecido_textos(tokens_a: tuple[str, ...], tokens_b: tuple[str, ...]) -> float:
    """Parecido 0–1 explicable entre dos textos ya normalizados.

    Combina el parecido palabra a palabra (cada palabra busca su mejor
    pareja en el otro lado, así el orden no importa: «García López,
    Juan» casa con «Juan García López») con el parecido de letras del
    texto entero, y se queda con el mayor de los dos.
    """
    if not tokens_a or not tokens_b:
        return 0.0
    if tokens_a == tokens_b:
        return 1.0
    # Emparejado voraz por mejor parecido de palabra.
    pares = sorted(
        (
            (_parecido_palabra(a, b), i, j)
            for i, a in enumerate(tokens_a)
            for j, b in enumerate(tokens_b)
        ),
        reverse=True,
    )
    usados_a: set[int] = set()
    usados_b: set[int] = set()
    suma = 0.0
    for parecido, i, j in pares:
        if i in usados_a or j in usados_b:
            continue
        usados_a.add(i)
        usados_b.add(j)
        suma += parecido
    por_palabras = 2.0 * suma / (len(tokens_a) + len(tokens_b))
    texto_a = " ".join(tokens_a)
    texto_b = " ".join(tokens_b)
    por_letras = 1.0 - _distancia_edicion(texto_a, texto_b) / max(len(texto_a), len(texto_b))
    return max(por_palabras, por_letras)


def _buscar_parecidos(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Buscar parecidos en otra tabla»: propone, nunca asigna en silencio.

    Cada fila de la principal sale con el candidato más parecido de la
    otra tabla, su parecido en %, el estado («seguro», «revisar» o
    «sin pareja») y el segundo candidato cuando queda cerca del mejor.
    Las columnas a traer solo se rellenan en «seguro» (90 % o más, o el
    umbral si es mayor, y ningún otro candidato cerca: a menos
    de 5 puntos, o por encima del 90 % a 10 puntos o menos);
    un candidato repetido en la otra tabla con datos distintos a traer
    también baja a «revisar», porque no se sabe cuál de los dos es.
    """
    principal, secundaria = entradas[0], entradas[1]
    columna_principal = _columna_existente(
        principal, parametros.get("columna_principal"), "columna de la principal"
    ).nombre
    columna_secundaria = _columna_existente(
        secundaria, parametros.get("columna_secundaria"), "columna de la otra tabla"
    ).nombre
    a_traer = _lista_columnas(secundaria, parametros.get("columnas_a_traer"), "columnas a traer")
    umbral_crudo = parametros.get("umbral", 85)
    if isinstance(umbral_crudo, bool) or not isinstance(umbral_crudo, int | float | str):
        raise ValueError("El parecido mínimo debe ser un número entre 50 y 100.")
    try:
        umbral = float(convertir(umbral_crudo, "numero"))  # type: ignore[arg-type]
    except ValueError as exc:
        raise ValueError("El parecido mínimo debe ser un número entre 50 y 100.") from exc
    if not 50 <= umbral <= 100:
        raise ValueError(
            f"El parecido mínimo debe estar entre 50 y 100; has puesto {umbral:g}. "
            "85 es un buen punto de partida."
        )
    # Candidatos distintos por texto normalizado: el mismo nombre
    # repetido es un solo candidato, pero si las columnas a traer
    # difieren entre las repeticiones no se puede asignar sin mirar.
    candidatos: list[dict] = []
    por_tokens: dict[tuple[str, ...], dict] = {}
    for fila in secundaria.filas:
        tokens = _tokens_parecido(fila.get(columna_secundaria))
        if not tokens:
            continue
        candidato = por_tokens.get(tokens)
        if candidato is None:
            candidato = {
                "texto": fila.get(columna_secundaria),
                "tokens": tokens,
                "fila": fila,
                "repetido_distinto": False,
            }
            por_tokens[tokens] = candidato
            candidatos.append(candidato)
        elif a_traer and any(
            _clave_valor(fila.get(nombre)) != _clave_valor(candidato["fila"].get(nombre))
            for nombre in a_traer
        ):
            candidato["repetido_distinto"] = True
    # Bloqueo por palabra o comienzo de palabra cuando comparar todo
    # con todo sería demasiado; en tablas pequeñas, todo con todo.
    bloquear = len(principal.filas) * len(candidatos) > _UMBRAL_BLOQUEO_PARECIDOS
    indice_bloqueo: dict[str, list[int]] = {}
    if bloquear:
        for indice, candidato in enumerate(candidatos):
            claves = set()
            for token in candidato["tokens"]:
                claves.add(token)
                claves.add(token[:3])
                claves.add(token[:1])
            for clave in claves:
                indice_bloqueo.setdefault(clave, []).append(indice)
    usados = set(principal.nombres())
    nombre_candidato = _nombre_libre("candidato propuesto", usados)
    usados.add(nombre_candidato)
    nombre_parecido = _nombre_libre("parecido", usados)
    usados.add(nombre_parecido)
    nombre_estado = _nombre_libre("estado del parecido", usados)
    usados.add(nombre_estado)
    nombre_otro = _nombre_libre("otro candidato", usados)
    usados.add(nombre_otro)
    nombre_parecido_otro = _nombre_libre("parecido del otro", usados)
    usados.add(nombre_parecido_otro)
    traidas: list[tuple[Columna, str]] = []
    for nombre in a_traer:
        columna = secundaria.columna(nombre)
        assert columna is not None  # ya validada en _lista_columnas
        nombre_salida = _nombre_libre(nombre, usados)
        usados.add(nombre_salida)
        traidas.append((columna, nombre_salida))
    columnas = (
        principal.columnas
        + (
            Columna(nombre_candidato, "texto"),
            Columna(nombre_parecido, "porcentaje"),
            Columna(nombre_estado, "texto"),
            Columna(nombre_otro, "texto"),
            Columna(nombre_parecido_otro, "porcentaje"),
        )
        + tuple(Columna(nombre_salida, columna.tipo) for columna, nombre_salida in traidas)
    )
    # Primera pasada barata: qué candidatos toca comparar por fila. Si
    # son demasiados se para aquí, antes de puntuar ni uno.
    planes: list[tuple[tuple[str, ...], list[int]]] = []
    comparaciones = 0
    for fila in principal.filas:
        tokens = _tokens_parecido(fila.get(columna_principal))
        if not tokens or not candidatos:
            planes.append((tokens, []))
            continue
        if bloquear:
            indices: set[int] = set()
            for token in tokens:
                for clave in (token, token[:3], token[:1]):
                    indices.update(indice_bloqueo.get(clave, ()))
            a_comparar = sorted(indices)
        else:
            a_comparar = list(range(len(candidatos)))
        comparaciones += len(a_comparar)
        if comparaciones > _MAX_COMPARACIONES_PARECIDOS:
            raise ValueError(
                "Hay demasiados nombres que comparar entre las dos tablas y "
                "el paso se ha parado antes de colgar la aplicación. Filtra "
                "antes una de las tablas (por ejemplo, por ciudad o por "
                "letra inicial) o divide el trabajo en tandas."
            )
        planes.append((tokens, a_comparar))
    filas: list[dict] = []
    conteos = {"seguro": 0, "revisar": 0, "sin pareja": 0}
    vacios = 0
    for fila, (tokens, a_comparar) in zip(principal.filas, planes, strict=True):
        nueva = dict(fila)
        if not tokens:
            vacios += 1
            nueva[nombre_candidato] = None
            nueva[nombre_parecido] = None
            nueva[nombre_estado] = "sin pareja"
            nueva[nombre_otro] = None
            nueva[nombre_parecido_otro] = None
            for _, nombre_salida in traidas:
                nueva[nombre_salida] = None
            conteos["sin pareja"] += 1
            filas.append(nueva)
            continue
        puntuados = sorted(
            ((_parecido_textos(tokens, candidatos[i]["tokens"]) * 100.0, i) for i in a_comparar),
            key=lambda par: (-par[0], par[1]),
        )
        mejor = puntuados[0] if puntuados else None
        segundo = puntuados[1] if len(puntuados) > 1 else None
        # Duda real: otro candidato que también propone y queda cerca
        # del mejor, o muy parecido (90 % o más) aunque el mejor sea
        # exacto: «Ana López» frente a «Ana Lopes» pueden ser dos
        # personas distintas.
        dudoso = (
            mejor is not None
            and segundo is not None
            and segundo[0] >= umbral
            and (
                mejor[0] - segundo[0] < 5.0
                or (segundo[0] >= 90.0 and mejor[0] - segundo[0] <= 10.0)
            )
        )
        if mejor is None or mejor[0] < umbral:
            estado = "sin pareja"
        elif (
            mejor[0] >= max(umbral, 90.0)
            and not dudoso
            and not candidatos[mejor[1]]["repetido_distinto"]
        ):
            estado = "seguro"
        else:
            estado = "revisar"
        conteos[estado] += 1
        nueva[nombre_candidato] = candidatos[mejor[1]]["texto"] if mejor else None
        nueva[nombre_parecido] = round(mejor[0], 1) if mejor else None
        nueva[nombre_estado] = estado
        # El segundo candidato solo se enseña cuando crea duda.
        if dudoso and segundo is not None:
            nueva[nombre_otro] = candidatos[segundo[1]]["texto"]
            nueva[nombre_parecido_otro] = round(segundo[0], 1)
        else:
            nueva[nombre_otro] = None
            nueva[nombre_parecido_otro] = None
        for columna, nombre_salida in traidas:
            nueva[nombre_salida] = (
                candidatos[mejor[1]]["fila"].get(columna.nombre)
                if estado == "seguro" and mejor is not None
                else None
            )
        filas.append(nueva)
    total = len(principal.filas)
    avisos = [
        f"Parecidos: {conteos['seguro']} seguro, {conteos['revisar']} a revisar "
        f"y {conteos['sin pareja']} sin pareja, de {total} filas. "
        "Solo «seguro» trae columnas de la otra tabla; «revisar» es una "
        "propuesta para que decidas tú, no una asignación."
    ]
    if vacios:
        avisos.append(
            f"{vacios} fila tiene «{columna_principal}» vacío y no puede tener pareja."
            if vacios == 1
            else f"{vacios} filas tienen «{columna_principal}» vacío y no pueden tener pareja."
        )
    return particionar(Tabla(columnas, filas), avisos=tuple(avisos))


# --- Operaciones ---


def _mapear(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Volcar en otra tabla»: destino conserva y recibe las volcadas.

    La tabla de destino (segunda entrada) conserva sus filas tal cual
    y debajo se le añaden las filas importadas de la de origen
    (primera entrada), colocadas según la asignación de columnas:
    cada columna de destino sale de una de origen, de un valor fijo o
    queda vacía; las columnas de origen no especificadas se descartan
    y las de destino sin asignación quedan vacías en las filas
    importadas. El tipo de destino manda en las importadas: una cuyo
    valor no encaje va apartada a la salida de error y no pasa. Las
    filas que ya tenía el destino no se vuelven a juzgar: se
    conservan, aunque un valor suyo no encajara con su propio tipo
    (llegó así en bruto y no es este paso quien lo aparta).

    Compatibilidad: el id interno sigue siendo «mapear» y las
    asignaciones guardadas se leen igual; lo que cambia es la
    semántica declarada (antes solo salían las importadas, ahora
    también las que ya tenía el destino), sin migración destructiva.
    """
    origen, destino = entradas
    asignaciones = parametros.get("asignaciones") or []
    if not isinstance(asignaciones, list | tuple):
        raise ValueError("Revisa dónde va cada columna y vuelve a guardarlo.")
    por_destino: dict[str, dict] = {}
    usados_origen: set[str] = set()
    for asignacion in asignaciones:
        if not isinstance(asignacion, dict):
            raise ValueError("Revisa dónde va cada columna y vuelve a guardarlo.")
        campo_destino = asignacion.get("campo_receptor")
        if not isinstance(campo_destino, str) or destino.columna(campo_destino) is None:
            raise ValueError(
                f"La columna «{campo_destino}» ya no está en la tabla de destino. "
                "Elige otra; no se ha añadido nada."
            )
        if campo_destino in por_destino:
            raise ValueError(
                f"La columna de destino «{campo_destino}» está rellena dos veces. "
                "Deja una sola; no se ha añadido nada."
            )
        de_donde = asignacion.get("origen", "vacio")
        if de_donde not in ("campo", "fijo", "vacio"):
            raise ValueError(
                f"Elige de dónde sale «{campo_destino}»: de una columna de "
                "origen, un valor fijo o vacío."
            )
        if de_donde == "campo":
            campo_origen = asignacion.get("valor")
            if not isinstance(campo_origen, str) or origen.columna(campo_origen) is None:
                raise ValueError(
                    f"La columna «{campo_origen}» ya no está en la tabla de origen. "
                    "Elige otra; no se ha añadido nada."
                )
            usados_origen.add(campo_origen)
        por_destino[campo_destino] = asignacion
    importadas: list[dict] = []
    for fila in origen.filas:
        nueva: dict = {}
        for columna in destino.columnas:
            asignacion = por_destino.get(columna.nombre)
            if asignacion is None or asignacion.get("origen", "vacio") == "vacio":
                nueva[columna.nombre] = None
            elif asignacion["origen"] == "campo":
                nueva[columna.nombre] = fila.get(asignacion["valor"])
            else:
                nueva[columna.nombre] = asignacion.get("valor")
        importadas.append(nueva)
    # Solo las importadas se juzgan contra el tipo de destino; las que
    # ya tenía el destino se conservan tal cual, sin re-juzgarlas.
    juzgadas = particionar(Tabla(destino.columnas, importadas))
    resultado = ResultadoAccion(
        tabla=Tabla(
            destino.columnas,
            [dict(fila) for fila in destino.filas] + list(juzgadas.tabla.filas),
        ),
        filas_error=juzgadas.filas_error,
        avisos=juzgadas.avisos,
        descartadas=juzgadas.descartadas,
    )
    descartadas = [n for n in origen.nombres() if n not in usados_origen]
    desde_origen = sum(1 for a in por_destino.values() if a.get("origen", "vacio") == "campo")
    con_fijo = sum(1 for a in por_destino.values() if a.get("origen") == "fijo")
    vacias = len(destino.columnas) - desde_origen - con_fijo
    palabra_apartadas = "apartada" if len(resultado.filas_error) == 1 else "apartadas"
    palabra_usadas = "usada" if len(usados_origen) == 1 else "usadas"
    palabra_descartadas = "descartada" if len(descartadas) == 1 else "descartadas"
    palabra_vacias = "vacía" if vacias == 1 else "vacías"
    cuentas = (
        f"Filas: la tabla de destino tenía {len(destino.filas)} "
        f"{'fila' if len(destino.filas) == 1 else 'filas'}, que se "
        f"{'conserva' if len(destino.filas) == 1 else 'conservan'} "
        f"tal cual, y se le importan {len(origen.filas)} "
        f"{'fila' if len(origen.filas) == 1 else 'filas'} de origen: "
        f"{len(destino.filas)} + {len(origen.filas)} = "
        f"{len(destino.filas) + len(origen.filas)} en total, de las que "
        f"{len(resultado.tabla.filas)} salen en la salida correcta y "
        f"{len(resultado.filas_error)} {palabra_apartadas} por no encajar "
        "en el tipo de destino, que no pasan a la salida. "
        f"Columnas de origen: {len(usados_origen)} {palabra_usadas} y "
        f"{len(descartadas)} {palabra_descartadas} por no especificadas, de "
        f"{len(origen.columnas)}. Columnas de destino en las filas "
        f"importadas: {desde_origen} desde origen, {con_fijo} con valor "
        f"fijo y {vacias} {palabra_vacias}, de {len(destino.columnas)}."
    )
    if descartadas:
        lista = ", ".join(f"«{nombre}»" for nombre in descartadas)
        cuentas += f" Se descartan: {lista}."
    return _con_aviso_cuentas(resultado, cuentas)


def _eliminar_columna(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Eliminar columnas»: quita las marcadas (una o varias), filas intactas.

    Compatibilidad: un paso guardado con el parámetro antiguo de una
    sola columna («columna») sigue ejecutando igual; si viene la
    lista nueva («columnas»), manda la lista, aunque el parámetro
    antiguo siga guardado. Si alguna marcada no existe o se marcaran
    todas, error en llano antes de tocar nada.
    """
    tabla = entradas[0]
    if isinstance(parametros.get("columnas"), list | tuple):
        nombres = _lista_columnas(tabla, parametros.get("columnas"), "columnas que se eliminan")
    elif parametros.get("columna"):
        nombres = [
            _columna_existente(tabla, parametros.get("columna"), "columna que se elimina").nombre
        ]
    else:
        nombres = []
    if not nombres:
        raise ValueError("Marca al menos una columna para eliminar; no se ha cambiado nada.")
    if len(nombres) >= len(tabla.columnas):
        raise ValueError(
            "No se pueden eliminar todas las columnas: la tabla se "
            "quedaría sin columnas. Deja al menos una; no se ha "
            "cambiado nada."
        )
    eliminar = set(nombres)
    columnas = tuple(c for c in tabla.columnas if c.nombre not in eliminar)
    filas = [
        {nombre: fila.get(nombre) for nombre in (c.nombre for c in columnas)}
        for fila in tabla.filas
    ]
    resultado = particionar(Tabla(columnas, filas))
    lista = ", ".join(f"«{nombre}»" for nombre in nombres)
    cuentas = (
        f"Se {'ha eliminado la columna' if len(nombres) == 1 else 'han eliminado las columnas'} "
        f"{lista}. Columnas: {len(tabla.columnas)} - {len(nombres)} = "
        f"{len(columnas)}. Filas: {len(tabla.filas)} entraron y "
        f"{len(tabla.filas)} salen en total "
        f"({len(resultado.tabla.filas)} en la salida correcta y "
        f"{len(resultado.filas_error)} apartadas en la de error); eliminar "
        "columnas no quita ninguna fila."
    )
    return _con_aviso_cuentas(resultado, cuentas)


def _seleccionar_renombrar(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    pedidas = parametros.get("columnas") or []
    if not isinstance(pedidas, list | tuple) or not pedidas:
        raise ValueError("Elige al menos una columna que se quede.")
    columnas: list[Columna] = []
    pares: list[tuple[str, str]] = []
    destinos: set[str] = set()
    for pedida in pedidas:
        if not isinstance(pedida, dict):
            raise ValueError("Cada columna elegida debe decir origen y destino.")
        origen = _columna_existente(tabla, pedida.get("origen"), "columna de origen")
        destino_crudo = pedida.get("destino")
        if not isinstance(destino_crudo, str) or not destino_crudo.strip():
            raise ValueError(f"La columna «{origen.nombre}» necesita un nombre nuevo no vacío.")
        destino = destino_crudo.strip()
        if destino in destinos:
            raise ValueError(f"El nombre nuevo «{destino}» está repetido.")
        destinos.add(destino)
        columnas.append(Columna(destino, origen.tipo))
        pares.append((origen.nombre, destino))
    filas = [{destino: fila.get(origen) for origen, destino in pares} for fila in tabla.filas]
    perdidas = [n for n in tabla.nombres() if n not in {o for o, _ in pares}]
    avisos: tuple[str, ...] = ()
    if perdidas:
        lista = ", ".join(f"«{nombre}»" for nombre in perdidas)
        avisos = (f"Estas columnas no se quedan y se perderán: {lista}.",)
    return particionar(Tabla(tuple(columnas), filas), avisos=avisos)


_COLUMNA_EN_EXPRESION_RE = re.compile(r"\[([^\]]+)\]")
_OPERADORES = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow)


def _validar_expresion(nodo: ast.AST, variables: set[str]) -> None:
    """Solo números, columnas, + - * / % **, paréntesis y signo."""
    if isinstance(nodo, ast.Expression):
        _validar_expresion(nodo.body, variables)
    elif isinstance(nodo, ast.BinOp) and isinstance(nodo.op, _OPERADORES):
        _validar_expresion(nodo.left, variables)
        _validar_expresion(nodo.right, variables)
    elif isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, ast.UAdd | ast.USub):
        _validar_expresion(nodo.operand, variables)
    elif (
        isinstance(nodo, ast.Call)
        and isinstance(nodo.func, ast.Name)
        and nodo.func.id == "abs"
        and len(nodo.args) == 1
        and not nodo.keywords
    ):
        _validar_expresion(nodo.args[0], variables)
    elif (
        isinstance(nodo, ast.Name)
        and nodo.id in variables
        or (
            isinstance(nodo, ast.Constant)
            and isinstance(nodo.value, int | float)
            and not isinstance(nodo.value, bool)
        )
    ):
        return
    else:
        raise ValueError(
            "La expresión solo admite números, columnas entre corchetes, "
            "+ - * / % **, paréntesis y abs(…)."
        )


def _resultado_acotado(resultado: int | float) -> int | float:
    """Rechaza resultados que no caben en un número normal.

    Args:
        resultado: valor calculado de una operación.

    Returns:
        El mismo valor si es finito y de magnitud razonable.

    Raises:
        OverflowError: si es infinito o supera 10**308 en valor absoluto.
    """
    if isinstance(resultado, float) and not math.isfinite(resultado):
        raise OverflowError("el resultado es demasiado grande")
    if abs(resultado) > 10**308:
        raise OverflowError("el resultado es demasiado grande")
    return resultado


def _evaluar(nodo: ast.AST, valores: dict[str, int | float]) -> int | float:
    """Evalúa la expresión ya validada con los valores de una fila."""
    if isinstance(nodo, ast.Expression):
        return _evaluar(nodo.body, valores)
    if isinstance(nodo, ast.Constant):
        return nodo.value  # type: ignore[return-value]
    if isinstance(nodo, ast.Name):
        return valores[nodo.id]
    if isinstance(nodo, ast.UnaryOp):
        operando = _evaluar(nodo.operand, valores)
        return operando if isinstance(nodo.op, ast.UAdd) else -operando
    if isinstance(nodo, ast.Call):  # solo abs(…), validado antes
        return abs(_evaluar(nodo.args[0], valores))
    if isinstance(nodo, ast.BinOp):
        izquierda = _evaluar(nodo.left, valores)
        derecha = _evaluar(nodo.right, valores)
        if isinstance(nodo.op, ast.Add):
            return _resultado_acotado(izquierda + derecha)
        if isinstance(nodo.op, ast.Sub):
            return _resultado_acotado(izquierda - derecha)
        if isinstance(nodo.op, ast.Mult):
            return _resultado_acotado(izquierda * derecha)
        if isinstance(nodo.op, ast.Div):
            if derecha == 0:
                raise ZeroDivisionError("división por cero")
            return izquierda / derecha
        if isinstance(nodo.op, ast.Mod):
            if derecha == 0:
                raise ZeroDivisionError("resto de dividir por cero")
            return izquierda % derecha
        if isinstance(nodo.op, ast.Pow):
            if abs(derecha) > 1000:
                raise OverflowError("exponente demasiado grande")
            # Potencias anidadas ((10**1000)**1000) crearían enteros con
            # millones de dígitos y colgarían la aplicación: se estima el
            # tamaño antes de calcular y se rechaza lo que no cabe en un
            # número normal.
            if abs(izquierda) > 1 and derecha > 0:
                digitos = derecha * math.log10(abs(izquierda))
                if digitos > 308:
                    raise OverflowError("el resultado es demasiado grande")
            resultado = izquierda**derecha
            if isinstance(resultado, complex):
                raise ValueError("el resultado no es un número real")
            return _resultado_acotado(resultado)
    raise ValueError("Expresión no admitida.")


def _normalizar_numero(numero: int | float) -> int | float:
    """Sin ruido binario y entero si no hay fracción (5.0 → 5).

    Sumar importes en binario dejaba artefactos tipo
    89719.660000000000406 en la salida (entornos tienda/restaurante):
    se redondea a 10 decimales, la misma regla que informes, sin
    tocar una precisión legítima de hasta 10 decimales.
    """
    if isinstance(numero, float) and math.isfinite(numero):
        redondeado = round(numero, 10)
        return int(redondeado) if redondeado.is_integer() else redondeado
    return numero


def _calculadora(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nombre_crudo = parametros.get("nombre_nueva") or "resultado"
    if not isinstance(nombre_crudo, str) or not nombre_crudo.strip():
        raise ValueError("Pon un nombre a la columna nueva.")
    nombre_nueva = nombre_crudo.strip()
    if tabla.columna(nombre_nueva) is not None:
        raise ValueError(
            f"Ya hay una columna llamada «{nombre_nueva}». Elige otro nombre "
            "para la columna calculada."
        )
    expresion = parametros.get("expresion")
    if not isinstance(expresion, str) or not expresion.strip():
        raise ValueError(
            "Escribe la expresión, con las columnas entre corchetes: [importe] * 1.21."
        )
    columnas_usadas: list[str] = []
    variables: dict[str, str] = {}

    def _sustituir(coincidencia: re.Match) -> str:
        nombre = coincidencia.group(1).strip()
        _columna_existente(tabla, nombre, "columna de la expresión")
        if nombre not in columnas_usadas:
            columnas_usadas.append(nombre)
            variables[f"col{len(columnas_usadas)}"] = nombre
        variable = next(v for v, n in variables.items() if n == nombre)
        return variable

    texto_python = _COLUMNA_EN_EXPRESION_RE.sub(_sustituir, expresion)
    # Coma decimal española: «[importe] * 1,21» vale igual que 1.21.
    texto_python = re.sub(r"(\d),(\d)", r"\1.\2", texto_python)
    if "[" in texto_python or "]" in texto_python:
        raise ValueError("Revisa los corchetes de la expresión: [columna].")
    try:
        arbol = ast.parse(texto_python, mode="eval")
    except SyntaxError as exc:
        raise ValueError("La expresión no se entiende. Ejemplo: [importe] * 1.21.") from exc
    _validar_expresion(arbol, set(variables))
    columnas = tabla.columnas + (Columna(nombre_nueva, "numero"),)
    filas: list[dict] = []
    errores: list[FilaError] = []
    for fila in tabla.filas:
        nueva = dict(fila)
        valores: dict[str, int | float] = {}
        vacio = False
        fallo: str | None = None
        columna_mala: str | None = None
        for variable, nombre in variables.items():
            valor = fila.get(nombre)
            if es_vacio(valor):
                vacio = True
                break
            try:
                convertido = convertir(valor, "numero")
            except ValueError:
                fallo = f"«{nombre}» vale «{valor}» y no es un número."
                columna_mala = nombre
                break
            assert isinstance(convertido, int | float)
            valores[variable] = convertido
        if fallo is not None:
            nueva[nombre_nueva] = None
            errores.append(FilaError(nueva, (columna_mala or nombre_nueva,), fallo))
            continue
        if vacio:
            # Vacío no es error: el resultado queda vacío.
            nueva[nombre_nueva] = None
            filas.append(nueva)
            continue
        try:
            resultado = _evaluar(arbol, valores)
        except (ZeroDivisionError, OverflowError, ValueError) as exc:
            nueva[nombre_nueva] = None
            errores.append(
                FilaError(
                    nueva,
                    (nombre_nueva,),
                    f"No se ha podido calcular «{nombre_nueva}»: {exc}.",
                )
            )
            continue
        nueva[nombre_nueva] = _normalizar_numero(resultado)
        filas.append(nueva)
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores))


_MEDIDAS = (
    "contar",
    "sumar",
    "media",
    "minimo",
    "maximo",
    "distintos",
    "juntar_textos",
    "primero",
    "ultimo",
    "mediana",
    "percentil_25",
    "percentil_75",
    "percentil_90",
    "media_ponderada",
    "porcentaje",
    "porcentaje_total",
)
_NOMBRE_MEDIDA = {
    "contar": "filas",
    "sumar": "total de {campo}",
    "media": "media de {campo}",
    "minimo": "mínimo de {campo}",
    "maximo": "máximo de {campo}",
    "distintos": "distintos de {campo}",
    "juntar_textos": "textos de {campo}",
    "primero": "primero de {campo}",
    "ultimo": "último de {campo}",
    "porcentaje": "{campo} como % de {base}",
    "porcentaje_total": "{campo} (% del total)",
}


def _agrupar_resumir(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    # Excepción a la partición: agrega. Si un valor no vacío no encaja en
    # el tipo medido, el paso se bloquea con error en llano y sin cifra:
    # ningún resumen obvia valores presentando un total que no es el total.
    tabla = entradas[0]
    agrupar = _lista_columnas(tabla, parametros.get("agrupar"), "columnas de agrupación")
    medidas_crudas = parametros.get("medidas") or []
    if not isinstance(medidas_crudas, list | tuple) or not medidas_crudas:
        raise ValueError("Elige al menos una medida: contar, sumar, media…")
    medidas: list[dict] = []
    nombres_salida = list(agrupar)
    for cruda in medidas_crudas:
        if not isinstance(cruda, dict):
            raise ValueError("Cada medida debe decir campo, medida y nombre.")
        medida = cruda.get("medida")
        if medida not in _MEDIDAS:
            lista = ", ".join(_MEDIDAS)
            raise ValueError(f"La medida debe ser una de estas: {lista}.")
        campo = cruda.get("campo")
        if campo in (None, ""):
            if medida != "contar":
                raise ValueError(f"Para «{medida}» hay que elegir un campo.")
            campo = None
        else:
            _columna_existente(tabla, campo, "campo de la medida")
        campo_base = cruda.get("campo_base") or None
        if medida in ("porcentaje", "media_ponderada"):
            if not campo_base:
                raise ValueError(
                    "Para el porcentaje hay que elegir la columna "
                    "respecto a la que se calcula: por ejemplo, coste "
                    "como % de ventas."
                    if medida == "porcentaje"
                    else "Para la media ponderada hay que elegir la "
                    "columna que hace de peso: por ejemplo, precio "
                    "medio según las unidades vendidas."
                )
            _columna_existente(
                tabla,
                campo_base,
                "columna respecto a la que se calcula"
                if medida == "porcentaje"
                else "columna que hace de peso",
            )
        else:
            campo_base = None
        nombre_crudo = cruda.get("nombre")
        if isinstance(nombre_crudo, str) and nombre_crudo.strip():
            nombre = nombre_crudo.strip()
        else:
            nombre = _NOMBRE_MEDIDA[medida].format(campo=campo, base=campo_base)
        if nombre in nombres_salida:
            raise ValueError(f"El nombre de columna «{nombre}» está repetido.")
        nombres_salida.append(nombre)
        medidas.append(
            {"campo": campo, "medida": medida, "nombre": nombre, "campo_base": campo_base}
        )
    grupos: dict[tuple, list[dict]] = {}
    orden: list[tuple] = []
    sin_clave = 0
    for indice, fila in enumerate(tabla.filas):
        # Vacío no coincide con vacío: una fila con la clave vacía (en
        # alguna columna de agrupación) forma su propio grupo, para que
        # los clientes sin NIF no se conviertan en un falso tercero
        # gigante. Sin columnas de agrupación sí hay un solo grupo total.
        if agrupar and any(es_vacio(fila.get(nombre)) for nombre in agrupar):
            sin_clave += 1
            clave = (("sin_clave", indice),)
        else:
            # Grupo según el tipo de cada columna: en número «1» y
            # «1.0» son el mismo grupo; en texto «001» y «1» no.
            clave = tuple(
                clave_canonica(
                    fila.get(nombre),
                    (tabla.columna(nombre).tipo if tabla.columna(nombre) else "texto"),
                )
                or ("vacio", None)
                for nombre in agrupar
            )
        if clave not in grupos:
            grupos[clave] = []
            orden.append(clave)
        grupos[clave].append(fila)
    if not agrupar and not orden:
        orden = [()]
        grupos[()] = []
    if agrupar and any(
        (tabla.columna(nombre).tipo if tabla.columna(nombre) else "texto") != "texto"
        for nombre in agrupar
    ):
        # Grupos en orden según el tipo de cada columna (duración
        # «7:30» antes que «10:00», fechas por día), como en informes
        # y el banco; las filas sin clave quedan al final en su orden.
        # Agrupando solo por texto se conserva el orden de llegada,
        # que es el que la persona ve en su tabla.
        def _orden_grupo(clave: tuple) -> tuple:
            if clave and isinstance(clave[0], tuple) and clave[0][:1] == ("sin_clave",):
                return (1, ())
            primera = grupos[clave][0] if grupos[clave] else {}
            return (
                0,
                tuple(
                    _clave_orden(
                        primera.get(nombre),
                        tabla.columna(nombre).tipo if tabla.columna(nombre) else "texto",
                    )
                    for nombre in agrupar
                ),
            )

        orden.sort(key=_orden_grupo)
    for medida in medidas:
        _validar_medida_resumir(medida, tabla, [grupos[clave] for clave in orden])
    filas: list[dict] = []
    for clave in orden:
        filas_grupo = grupos[clave]
        nueva: dict = {}
        if filas_grupo:
            for nombre in agrupar:
                nueva[nombre] = filas_grupo[0].get(nombre)
        for medida in medidas:
            nueva[medida["nombre"]] = _calcular_medida(medida, filas_grupo, tabla)
        filas.append(nueva)
    columnas = tuple(
        tabla.columna(nombre) or Columna(nombre, "texto") for nombre in agrupar
    ) + tuple(
        Columna(
            medida["nombre"],
            _tipo_medida(tabla, medida),
        )
        for medida in medidas
    )
    lista_avisos: list[str] = []
    for medida in medidas:
        if (
            medida["medida"]
            not in (
                "contar",
                "distintos",
                "porcentaje",
                "porcentaje_total",
                "media_ponderada",
            )
            and medida["campo"]
        ):
            # Grupo sin valores: la medida queda vacía (nunca un cero
            # inventado) y se avisa, como en los informes; un grupo
            # que suma cero de verdad trae valores y no avisa. Contar
            # y distintos dan su cifra real (0) y porcentaje/ponderada
            # ya avisan abajo por su denominador/peso.
            sin_valores = sum(
                1
                for clave in orden
                if all(es_vacio(fila.get(medida["campo"])) for fila in grupos[clave])
            )
            if sin_valores:
                lista_avisos.append(
                    f"En {sin_valores} "
                    f"{'grupo' if sin_valores == 1 else 'grupos'} "
                    f"«{medida['campo']}» no tiene valores, así que "
                    f"«{medida['nombre']}» queda vacío en vez de enseñar "
                    "un cero que no es un resultado."
                )
        if medida["medida"] == "media_ponderada":
            vacios = sum(1 for fila in filas if fila.get(medida["nombre"]) is None)
            if vacios:
                lista_avisos.append(
                    f"En {vacios} {'grupo' if vacios == 1 else 'grupos'} "
                    f"«{medida.get('campo_base')}» suma cero o no tiene "
                    "valores, así que la media ponderada no se puede "
                    "calcular y queda vacía."
                )
        if medida["medida"] == "sumar":
            vacios = sum(
                1
                for clave, fila in zip(orden, filas, strict=True)
                if fila.get(medida["nombre"]) is None
                and any(not es_vacio(f.get(medida["campo"])) for f in grupos[clave])
            )
            if vacios:
                lista_avisos.append(
                    f"En {vacios} {'grupo' if vacios == 1 else 'grupos'} "
                    "la suma es demasiado grande para representarla y "
                    f"«{medida['nombre']}» queda vacío, no infinito."
                )
        if medida["medida"] in ("porcentaje", "porcentaje_total"):
            # Cada grupo vacío avisa por su motivo real: antes todo
            # era «la base suma cero» aunque faltara el numerador o
            # no hubiera ninguna fila con los dos valores.
            motivos: dict[str, int] = {}
            for clave, fila in zip(orden, filas, strict=True):
                if fila.get(medida["nombre"]) is not None:
                    continue
                filas_grupo = grupos[clave]
                con_campo = any(not es_vacio(f.get(medida["campo"])) for f in filas_grupo)
                if medida["medida"] == "porcentaje_total":
                    motivo = "sin_campo" if not con_campo else "total_cero"
                else:
                    base = medida["campo_base"]
                    con_base = any(not es_vacio(f.get(base)) for f in filas_grupo)
                    completas = [
                        f
                        for f in filas_grupo
                        if not es_vacio(f.get(medida["campo"])) and not es_vacio(f.get(base))
                    ]
                    if not completas:
                        if con_campo and con_base:
                            motivo = "sin_completas"
                        elif con_campo:
                            motivo = "sin_base"
                        else:
                            motivo = "sin_campo"
                    else:
                        motivo = "base_cero"
                motivos[motivo] = motivos.get(motivo, 0) + 1
            for motivo, vacios in motivos.items():
                grupos_texto = f"En {vacios} {'grupo' if vacios == 1 else 'grupos'}"
                if motivo == "sin_campo":
                    texto = (
                        f"{grupos_texto} «{medida['campo']}» no tiene valores, "
                        "así que el porcentaje no se puede calcular y queda vacío."
                    )
                elif motivo == "sin_base":
                    texto = (
                        f"{grupos_texto} «{medida['campo_base']}» no tiene valores, "
                        "así que el porcentaje no se puede calcular y queda vacío."
                    )
                elif motivo == "sin_completas":
                    texto = (
                        f"{grupos_texto} ninguna fila completa trae "
                        f"«{medida['campo']}» y «{medida['campo_base']}» a la vez, "
                        "así que el porcentaje no se puede calcular y queda vacío."
                    )
                elif motivo == "total_cero":
                    texto = (
                        f"{grupos_texto} «{medida['campo']}» suma cero en el "
                        "total, así que el porcentaje no se puede calcular "
                        "y queda vacío."
                    )
                else:
                    texto = (
                        f"{grupos_texto} «{medida['campo_base']}» suma cero "
                        "en las filas completas, así que el porcentaje no "
                        "se puede calcular y queda vacío."
                    )
                lista_avisos.append(texto)
            if medida["medida"] == "porcentaje":
                incompletas = sum(
                    1
                    for fila in tabla.filas
                    if es_vacio(fila.get(medida["campo"]))
                    != es_vacio(fila.get(medida["campo_base"]))
                )
                if incompletas:
                    entran = (
                        "fila incompleta no entra"
                        if incompletas == 1
                        else "filas incompletas no entran"
                    )
                    lista_avisos.append(
                        f"{incompletas} {entran} "
                        f"en el porcentaje «{medida['nombre']}»: solo cuentan "
                        "las filas con los dos valores, para que numerador "
                        "y denominador sean de las mismas filas."
                    )
            else:
                sin_valor = sum(1 for fila in tabla.filas if es_vacio(fila.get(medida["campo"])))
                if sin_valor:
                    lista_avisos.append(
                        f"{sin_valor} "
                        f"{'fila sin' if sin_valor == 1 else 'filas sin'} "
                        f"«{medida['campo']}» no "
                        f"{'entra' if sin_valor == 1 else 'entran'} en el "
                        "total del porcentaje: el reparto es sobre las "
                        "filas que sí traen valor."
                    )
    if sin_clave:
        lista_avisos.append(
            f"{sin_clave} fila sin valor en la clave de agrupación no se ha "
            "agrupado con ninguna otra: cada una va por su lado."
            if sin_clave == 1
            else f"{sin_clave} filas sin valor en la clave de agrupación no se "
            "han agrupado entre sí: cada una va por su lado."
        )
    return ResultadoAccion(Tabla(columnas, filas), (), tuple(lista_avisos), 0)


def _tipo_medido_resumir(medida: dict, tabla: Tabla) -> str | None:
    """Tipo que una medida exige a sus valores, o ``None`` si no bloquea.

    Sumar y media miden número; mínimo/máximo y primero/último, el tipo
    declarado de la columna (en texto, correo y dirección web el
    mínimo/máximo ordena como texto y no bloquea). Contar, distintos y
    juntar textos no bloquean.
    """
    tipo_medida = medida["medida"]
    campo = medida["campo"]
    if tipo_medida in ("contar", "distintos", "juntar_textos") or not campo:
        return None
    if tipo_medida in ("sumar", "media", "mediana", "media_ponderada") or (
        tipo_medida in PERCENTILES
    ):
        columna = tabla.columna(campo)
        if columna is not None and columna.tipo == "duracion":
            return "duracion"
    if (
        tipo_medida
        in (
            "sumar",
            "media",
            "mediana",
            "media_ponderada",
            "porcentaje",
            "porcentaje_total",
        )
        or tipo_medida in PERCENTILES
    ):
        return "numero"
    columna = tabla.columna(campo)
    tipo_campo = columna.tipo if columna is not None else "texto"
    if tipo_medida in ("minimo", "maximo") and tipo_campo in ("texto", "email", "url"):
        return None
    return tipo_campo


def _validar_medida_resumir(medida: dict, tabla: Tabla, grupos: list[list[dict]]) -> None:
    """Bloquea el resumen si algún valor medido no encaja en su tipo.

    Primero/último solo miran el valor elegido de cada grupo; el resto
    de medidas, todos los valores no vacíos de la columna. Los vacíos
    quedan fuera: vacío no es un valor que no encaja.

    Raises:
        ValorQueNoEncajaError: con columna, cuántos y un ejemplo.
    """
    tipo = _tipo_medido_resumir(medida, tabla)
    if tipo is None:
        return
    campo = medida["campo"]
    if medida["medida"] in ("primero", "ultimo"):
        candidatos: list[Valor] = []
        for filas_grupo in grupos:
            valores = [fila.get(campo) for fila in filas_grupo if not es_vacio(fila.get(campo))]
            if valores:
                candidatos.append(valores[0] if medida["medida"] == "primero" else valores[-1])
    else:
        candidatos = [fila.get(campo) for fila in tabla.filas if not es_vacio(fila.get(campo))]
    malos: list[Valor] = []
    for valor in candidatos:
        try:
            # «28,5 %» vale sus puntos porcentuales al medir números.
            convertir(valor, "porcentaje" if tipo == "numero" else tipo)
        except ValueError:
            malos.append(valor)
    if malos:
        raise error_valores_que_no_encajan(campo, malos, tipo)
    if medida["medida"] in ("porcentaje", "media_ponderada") and medida.get("campo_base"):
        base = medida["campo_base"]
        malos_base: list[Valor] = []
        for valor in [f.get(base) for f in tabla.filas if not es_vacio(f.get(base))]:
            try:
                convertir(valor, "porcentaje")
            except ValueError:
                malos_base.append(valor)
        if malos_base:
            raise error_valores_que_no_encajan(base, malos_base, "numero")
        if medida["medida"] == "media_ponderada":
            # Peso negativo: error en llano antes de calcular nada.
            media_ponderada(_pares_ponderados_resumir(medida, list(tabla.filas), tabla))


def _tipo_medida(tabla: Tabla, medida: dict) -> str:
    """Tipo de la columna resultante de una medida."""
    if medida["medida"] in ("contar", "distintos"):
        return "entero"
    if medida["medida"] == "juntar_textos":
        return "texto"
    if medida["medida"] in ("porcentaje", "porcentaje_total"):
        return "porcentaje"
    if medida["campo"]:
        columna = tabla.columna(medida["campo"])
        if (
            columna is not None
            and columna.tipo == "duracion"
            and medida["medida"]
            in (
                "sumar",
                "media",
                "mediana",
                "percentil_25",
                "percentil_75",
                "percentil_90",
                "media_ponderada",
                "minimo",
                "maximo",
                "primero",
                "ultimo",
            )
        ):
            return "duracion"
    if medida["campo"] and medida["medida"] in (
        "media",
        "mediana",
        "percentil_25",
        "percentil_75",
        "percentil_90",
        "media_ponderada",
    ):
        columna = tabla.columna(medida["campo"])
        if columna is not None and columna.tipo == "porcentaje":
            return "porcentaje"
    if medida["medida"] in ("minimo", "maximo", "primero", "ultimo") and medida["campo"]:
        columna = tabla.columna(medida["campo"])
        if columna is not None and columna.tipo not in ("entero", "numero"):
            return columna.tipo
    return "numero"


def _pares_ponderados_resumir(
    medida: dict, filas: list[dict], tabla: Tabla
) -> list[tuple[int | float, int | float]]:
    """Pares (valor, peso) con ambos presentes; vacío no entra."""
    campo = medida["campo"]
    base = medida["campo_base"]
    columna = tabla.columna(campo) if campo else None
    pares: list[tuple[int | float, int | float]] = []
    for fila in filas:
        if es_vacio(fila.get(campo)) or es_vacio(fila.get(base)):
            continue
        valor = convertir(
            fila.get(campo),
            "duracion" if columna is not None and columna.tipo == "duracion" else "porcentaje",
        )
        peso = convertir(fila.get(base), "porcentaje")
        assert isinstance(valor, int | float) and isinstance(peso, int | float)
        pares.append((valor, peso))
    return pares


def _calcular_medida(medida: dict, filas: list[dict], tabla: Tabla) -> Valor:
    """Valor de una medida en un grupo; lo que no encaja bloqueó antes."""
    campo = medida["campo"]
    tipo_medida = medida["medida"]
    if tipo_medida == "contar":
        if campo is None:
            return len(filas)
        return sum(1 for fila in filas if not es_vacio(fila.get(campo)))
    valores = [fila.get(campo) for fila in filas if not es_vacio(fila.get(campo))]
    if tipo_medida == "distintos":
        columna_distintos = tabla.columna(campo) if campo else None
        tipo_distintos = columna_distintos.tipo if columna_distintos else "texto"
        return len({clave_canonica(valor, tipo_distintos) for valor in valores})
    if tipo_medida == "juntar_textos":
        # Todos los textos en orden, separados por coma; los vacíos no
        # dejan huecos en la lista.
        return ", ".join(_texto_resultado(valor) or "" for valor in valores) or None
    if tipo_medida in ("primero", "ultimo"):
        if not valores:
            return None
        return valores[0] if tipo_medida == "primero" else valores[-1]
    if tipo_medida in ("minimo", "maximo"):
        if not valores:
            return None
        columna = tabla.columna(campo) if campo else None
        tipo_campo = columna.tipo if columna is not None else "texto"
        if tipo_campo in ("entero", "numero", "porcentaje", "duracion"):
            numeros: list[int | float] = []
            for valor in valores:
                convertido = convertir(valor, tipo_campo)
                assert isinstance(convertido, int | float)
                numeros.append(convertido)
            elegido = min(numeros) if tipo_medida == "minimo" else max(numeros)
            return _normalizar_numero(elegido)
        if tipo_campo in ("fecha", "fecha_hora", "hora", "si_no"):
            # Se ordena por el valor convertido (fecha ISO, sí/no), pero
            # sale el valor original elegido, como hasta ahora.
            convertidos = [convertir(valor, tipo_campo) for valor in valores]
            claves = [str(convertido) for convertido in convertidos]
            if tipo_campo == "si_no":
                claves = ["1" if convertido else "0" for convertido in convertidos]
            elegida = min(claves) if tipo_medida == "minimo" else max(claves)
            return valores[claves.index(elegida)]
        # Textos, correos y direcciones web se ordenan como texto.
        textos = [str(valor) for valor in valores]
        elegido_texto = min(textos) if tipo_medida == "minimo" else max(textos)
        return valores[textos.index(elegido_texto)]

    # sumar, media y porcentaje («28,5 %» vale sus puntos)
    def _suma(filas_suma: list[dict], campo_suma: str) -> Decimal | None:
        numeros: list[int | float] = []
        for fila_suma in filas_suma:
            valor_suma = fila_suma.get(campo_suma)
            if es_vacio(valor_suma):
                continue
            columna_suma = tabla.columna(campo_suma)
            convertido_suma = convertir(
                valor_suma,
                "duracion"
                if columna_suma is not None and columna_suma.tipo == "duracion"
                else "porcentaje",
            )
            assert isinstance(convertido_suma, int | float)
            numeros.append(convertido_suma)
        if not numeros:
            return None
        decimales = [Decimal(str(n)) for n in numeros]
        with localcontext() as contexto:
            contexto.prec = max(
                50,
                sum(len(d.as_tuple().digits) + abs(d.as_tuple().exponent) for d in decimales) + 20,
            )
            return sum(decimales, Decimal(0))

    if tipo_medida == "media_ponderada":
        return media_ponderada(_pares_ponderados_resumir(medida, filas, tabla))
    if tipo_medida == "mediana" or tipo_medida in PERCENTILES:
        columna = tabla.columna(campo) if campo else None
        numeros: list[int | float] = []
        for valor in valores:
            convertido = convertir(
                valor,
                "duracion" if columna is not None and columna.tipo == "duracion" else "porcentaje",
            )
            assert isinstance(convertido, int | float)
            numeros.append(convertido)
        if tipo_medida == "mediana":
            return percentil(numeros, 50)
        return percentil(numeros, PERCENTILES[tipo_medida])
    total = _suma(filas, campo)
    if total is None:
        return None
    if tipo_medida == "porcentaje":
        # Numerador y denominador de las mismas filas: sumar cada
        # columna por su lado daba un 50 % con coste en una fila y
        # ventas en otra, sin ninguna fila completa que lo sostenga.
        completas = [
            fila
            for fila in filas
            if not es_vacio(fila.get(campo)) and not es_vacio(fila.get(medida["campo_base"]))
        ]
        total_pares = _suma(completas, campo)
        denominador = _suma(completas, medida["campo_base"])
        if total_pares is None or not denominador:
            return None
        try:
            with localcontext() as contexto:
                contexto.prec = 80
                return _normalizar_numero(float(total_pares / denominador * 100))
        except OverflowError:
            return None
    if tipo_medida == "porcentaje_total":
        denominador_total = _suma(list(tabla.filas), campo)
        if not denominador_total:
            return None
        try:
            with localcontext() as contexto:
                contexto.prec = 80
                return _normalizar_numero(float(total / denominador_total * 100))
        except OverflowError:
            return None
    if tipo_medida == "sumar":
        if total == total.to_integral_value() and all(
            isinstance(v, int) and not isinstance(v, bool) for v in valores
        ):
            return int(total)
        if abs(total) > Decimal("1.7976931348623157e308"):
            return None
        return _normalizar_numero(float(total))
    with localcontext() as contexto:
        contexto.prec = max(50, len(total.as_tuple().digits) + 20)
        media = total / len(valores)
    return int(media) if media == media.to_integral_value() else _normalizar_numero(float(media))


def _clave_orden(valor: Valor, tipo: str) -> tuple[int, Decimal, str]:
    """Clave de ordenación comparable según el tipo de la columna."""
    cero = Decimal(0)
    if tipo in ("entero", "numero", "porcentaje", "duracion"):
        try:
            convertido = convertir(valor, "duracion" if tipo == "duracion" else "porcentaje")
        except ValueError:
            return (1, cero, str(valor).casefold())
        assert isinstance(convertido, int | float)
        return (0, Decimal(str(convertido)), "")
    if tipo in ("fecha", "fecha_hora", "hora"):
        try:
            if tipo == "fecha_hora":
                # Por instante en UTC, no por la hora escrita con su zona.
                return (0, cero, _momento_comparable(valor).isoformat(timespec="microseconds"))
            if tipo == "hora":
                # Forma completa: «09:30:01» va antes que «09:31» también
                # como texto, y la fracción de segundo no se pierde.
                hora = time.fromisoformat(str(convertir(valor, "hora")))
                return (0, cero, hora.isoformat(timespec="microseconds"))
            convertido_texto = convertir(valor, tipo)
        except ValueError:
            return (1, cero, str(valor).casefold())
        return (0, cero, str(convertido_texto))
    if isinstance(valor, bool):
        return (0, Decimal(int(valor)), "")
    if isinstance(valor, int | float):
        try:
            return (0, Decimal(str(valor)), "")
        except Exception:
            return (1, cero, str(valor).casefold())
    return (1, cero, str(valor).casefold())


def _ordenar(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """Ordena por una o varias columnas; los vacíos siempre al final.

    ``orden`` es la lista nueva de ``{"columna", "direccion"}`` en orden
    de importancia; sin ella vale la ``columna``/``direccion`` de siempre.
    """
    tabla = entradas[0]
    crudo = parametros.get("orden")
    claves: list[tuple[Columna, bool]] = []  # (columna, descendente)
    if isinstance(crudo, list | tuple) and crudo:
        for entrada in crudo:
            if not isinstance(entrada, dict):
                raise ValueError("Cada criterio de orden debe decir columna y dirección.")
            columna = _columna_existente(tabla, entrada.get("columna"), "columna de orden")
            direccion = entrada.get("direccion") or "ascendente"
            if direccion not in ("ascendente", "descendente", "asc", "desc"):
                raise ValueError(
                    f"Elige la dirección de «{columna.nombre}»: «ascendente» o «descendente»."
                )
            claves.append((columna, direccion in ("descendente", "desc")))
    elif crudo is not None and not isinstance(crudo, list | tuple):
        raise ValueError("El orden debe ser una lista de columnas con su dirección.")
    else:
        columna = _columna_existente(tabla, parametros.get("columna"))
        direccion = parametros.get("direccion", "ascendente")
        if direccion not in ("ascendente", "descendente"):
            raise ValueError("Elige la dirección: «ascendente» o «descendente».")
        claves.append((columna, direccion == "descendente"))
    # Ordenación estable de la clave menos importante a la más importante:
    # dentro de cada grupo de la clave principal queda el orden de las
    # secundarias, con sus vacíos al final del grupo.
    filas = list(tabla.filas)
    for columna, descendente in reversed(claves):
        con_valor = [f for f in filas if not es_vacio(f.get(columna.nombre))]
        vacias = [f for f in filas if es_vacio(f.get(columna.nombre))]
        # Claves heterogéneas (número frente a texto) se comparan por categoría.
        ordenadas = sorted(
            con_valor,
            key=lambda fila, c=columna: _clave_orden(fila.get(c.nombre), c.tipo),
            reverse=descendente,
        )
        filas = ordenadas + vacias
    return particionar(tabla.con_filas(filas))


def _duplicar_tabla(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    return particionar(entradas[0].con_filas(list(entradas[0].filas)))


def _anadir_columna_numerada(
    parametros: dict,
    entradas: list[Tabla],
    *,
    por_defecto: str,
    primera: bool,
    papel: str,
) -> ResultadoAccion:
    tabla = entradas[0]
    nombre_crudo = parametros.get("nombre") or por_defecto
    if not isinstance(nombre_crudo, str) or not nombre_crudo.strip():
        raise ValueError(f"Pon un nombre a la columna de {papel}.")
    nombre = nombre_crudo.strip()
    if tabla.columna(nombre) is not None:
        raise ValueError(
            f"Ya hay una columna llamada «{nombre}». Elige otro nombre para la columna de {papel}."
        )
    columna_nueva = Columna(nombre, "entero")
    columnas = (columna_nueva,) + tabla.columnas if primera else tabla.columnas + (columna_nueva,)
    empezar = parametros.get("empezar_en", 1)
    try:
        inicio = convertir(empezar, "entero")
    except ValueError as exc:
        raise ValueError("«Empezar en» debe ser un número entero.") from exc
    assert isinstance(inicio, int)
    filas = []
    for indice, fila in enumerate(tabla.filas, start=inicio):
        nueva = dict(fila)
        nueva[nombre] = indice
        filas.append(nueva)
    return particionar(Tabla(columnas, filas))


def _numerar_filas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Numerar filas»: identificador al principio o número al final.

    Sin nombre, el modo «id» usa «id» y el modo «numero» usa «nº de
    fila», como los pasos retirados que fusiona.
    """
    modo = parametros.get("modo") or "id"
    if modo not in ("id", "numero"):
        raise ValueError(
            "Elige dónde va el número: al principio como identificador "
            "o al final como número de fila."
        )
    if modo == "id":
        return _anadir_columna_numerada(
            parametros, entradas, por_defecto="id", primera=True, papel="identificador"
        )
    return _anadir_columna_numerada(
        parametros, entradas, por_defecto="nº de fila", primera=False, papel="número de fila"
    )


def _tomar_muestra(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    cantidad_cruda = parametros.get("cantidad", 100)
    if isinstance(cantidad_cruda, bool) or not isinstance(cantidad_cruda, int | float | str):
        raise ValueError("La cantidad de la muestra debe ser un número entero.")
    try:
        cantidad = convertir(cantidad_cruda, "entero")
    except ValueError as exc:
        raise ValueError("La cantidad de la muestra debe ser un número entero.") from exc
    assert isinstance(cantidad, int)
    if cantidad < 0:
        raise ValueError("La cantidad de la muestra no puede ser negativa.")
    filas = list(tabla.filas[:cantidad])
    descartadas = len(tabla.filas) - len(filas)
    avisos: tuple[str, ...] = ()
    if descartadas:
        avisos = (
            f"Se han quedado fuera {descartadas} filas; la muestra son las primeras {len(filas)}.",
        )
    return particionar(tabla.con_filas(filas), avisos=avisos, descartadas=descartadas)


def _transformar_columnas(
    nombres: list[str], entradas: list[Tabla], funcion, *, tipo_resultado=None
) -> ResultadoAccion:
    """Aplica una función valor→valor a varias columnas y particiona.

    Si en una fila falla alguna columna, la fila entera va a la salida de
    error con las columnas malas marcadas y sin tocar: nada a medias.
    """
    tabla = entradas[0]
    columnas = tuple(
        Columna(c.nombre, tipo_resultado or c.tipo) if c.nombre in nombres else c
        for c in tabla.columnas
    )
    filas = []
    errores: list[FilaError] = []
    for fila in tabla.filas:
        nueva = dict(fila)
        malas: list[str] = []
        motivos: list[str] = []
        for nombre in nombres:
            valor = fila.get(nombre)
            if es_vacio(valor):
                continue
            try:
                nueva[nombre] = funcion(valor)
            except ValueError as exc:
                malas.append(nombre)
                motivos.append(str(exc))
        if malas:
            errores.append(FilaError(fila, tuple(malas), " ".join(motivos)))
        else:
            filas.append(nueva)
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores))


def _transformar_columna(parametros, entradas, funcion, *, tipo_resultado=None):
    """Aplica una función valor→valor a una columna y particiona por tipo."""
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"))
    return _transformar_columnas([columna.nombre], entradas, funcion, tipo_resultado=tipo_resultado)


def _quitar_espacios_dobles(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    return _transformar_columna(
        parametros,
        entradas,
        lambda v: re.sub(r"\s+", " ", v) if isinstance(v, str) else v,
    )


def _sin_acentos(texto: str) -> str:
    """Quita acentos y diéresis conservando la ñ como letra distinta."""
    protegido = texto.replace("ñ", "\ue000").replace("Ñ", "\ue001")
    descompuesto = unicodedata.normalize("NFD", protegido)
    limpio = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return limpio.replace("\ue000", "ñ").replace("\ue001", "Ñ")


def _quitar_acentos(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    return _transformar_columnas(
        _columnas_objetivo(entradas[0], parametros),
        entradas,
        lambda v: _sin_acentos(v) if isinstance(v, str) else v,
        tipo_resultado="texto",
    )


def _buscar_reemplazar(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    buscar = parametros.get("buscar")
    if not isinstance(buscar, str) or buscar == "":
        raise ValueError("Escribe el texto que quieres buscar.")
    reemplazo = parametros.get("reemplazo") or ""
    if not isinstance(reemplazo, str):
        raise ValueError("El texto de reemplazo debe ser texto.")
    return _transformar_columna(
        parametros,
        entradas,
        lambda v: v.replace(buscar, reemplazo) if isinstance(v, str) else v,
    )


def _coincide_referencia(
    valor_celda: Valor, columna_referencia: Columna, valor_buscado: Valor
) -> bool:
    """Dice si una celda es exactamente el valor que identifica la fila.

    Vacío buscado solo coincide con celda vacía. En texto la igualdad es
    exacta (salvo espacios de los extremos): «A-123» y «a-123» son
    códigos distintos y no deben fundirse. En los demás tipos se compara
    ya convertido, para que «45,99» y «45.99» (o «05/02/2026» y
    «2026-02-05») sean el mismo valor; una celda que no encaja con su
    tipo no coincide con un valor válido.
    """
    if es_vacio(valor_buscado):
        return es_vacio(valor_celda)
    if es_vacio(valor_celda):
        return False
    tipo = columna_referencia.tipo
    if tipo in ("texto", "email", "url"):
        return str(valor_celda).strip() == str(valor_buscado).strip()
    try:
        if tipo == "duracion":
            return convertir(valor_celda, tipo) == convertir(valor_buscado, tipo)
        return _comparable(valor_celda, tipo) == _comparable(valor_buscado, tipo)
    except ValueError:
        return False


def tabla_errores_con_motivo(
    columnas: tuple[Columna, ...], filas_error: tuple[FilaError, ...]
) -> Tabla:
    """Tabla de las filas apartadas con su motivo en una columna final.

    Es lo que recibe «Ver filas con errores» por una conexión de
    error: las filas tal cual, sin juzgarlas otra vez, y el motivo
    visible y exportable. Si la tabla ya trae una columna llamada
    «motivo del error», la nueva se numera para no pisarla.
    """
    usados = {columna.nombre for columna in columnas}
    nombre_motivo = _nombre_libre("motivo del error", usados)
    filas = []
    for error in filas_error:
        fila = {columna.nombre: error.fila.get(columna.nombre) for columna in columnas}
        # Columnas que la fila trae y la tabla no declara (p. ej. la de
        # repetición repuesta en una caja) no se pierden en silencio.
        for nombre, valor in error.fila.items():
            fila.setdefault(nombre, valor)
        fila[nombre_motivo] = error.motivo
        filas.append(fila)
    extras = [
        Columna(nombre, "texto")
        for fila in filas
        for nombre in fila
        if nombre not in usados and nombre != nombre_motivo
    ]
    columnas_finales = list(columnas)
    for extra in extras:
        if extra.nombre not in {c.nombre for c in columnas_finales}:
            columnas_finales.append(extra)
    columnas_finales.append(Columna(nombre_motivo, "texto"))
    return Tabla(tuple(columnas_finales), filas)


def _ver_filas_con_errores(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Ver filas con errores»: pasa las apartadas tal cual, sin juzgar.

    Como el Write-To-Log / «No hace nada» de Spoon: no transforma ni
    particiona otra vez (las filas ya vienen apartadas con su motivo
    en la última columna, puesta al dirigir la conexión de error
    aquí). Con varios pasos dirigidos aquí se juntan uno debajo de
    otro uniendo columnas; una columna que llega con tipos distintos
    pasa a texto y se dice en el aviso. Cuentas: entraron = salen.
    """
    columnas: list[Columna] = []
    tipos_en_conflicto: list[str] = []
    for entrada in entradas:
        for columna in entrada.columnas:
            previa = next((c for c in columnas if c.nombre == columna.nombre), None)
            if previa is None:
                columnas.append(columna)
            elif previa.tipo != columna.tipo and columna.nombre not in tipos_en_conflicto:
                tipos_en_conflicto.append(columna.nombre)
                columnas[columnas.index(previa)] = Columna(columna.nombre, "texto")
    filas: list[dict] = []
    for entrada in entradas:
        for fila in entrada.filas:
            filas.append({columna.nombre: fila.get(columna.nombre) for columna in columnas})
    total = len(filas)
    pasos = len(entradas)
    if total == 0:
        aviso = (
            "No ha llegado ninguna fila con errores: salen 0 filas. "
            "Si esperabas alguna, revisa que la conexión que llega "
            "aquí sea la de error del paso de origen."
        )
    else:
        aviso = (
            f"Filas con errores recogidas: entraron {total} "
            f"{'fila' if total == 1 else 'filas'} de {pasos} "
            f"{'paso' if pasos == 1 else 'pasos'} y salen {total} tal "
            "cual, con su motivo en la última columna; no se ha "
            "descartado ninguna."
        )
    avisos = [aviso]
    if tipos_en_conflicto:
        lista = ", ".join(f"«{nombre}»" for nombre in tipos_en_conflicto)
        avisos.append(
            f"La columna {lista} llega con tipos distintos según el "
            "paso de origen: sale como texto para no perder ningún valor."
        )
    return ResultadoAccion(Tabla(tuple(columnas), filas), (), tuple(avisos), 0)


def _celda_es_lo_visto(celda: Valor, columna: Columna, visto: object) -> bool:
    """Dice si la celda sigue siendo el valor que se vio al elegirla.

    El valor visto puede no encajar con el tipo (una fila apartada
    corregida desde la rama de error): entonces se compara tal cual,
    como texto exacto, nunca se inventa una conversión.
    """
    if es_vacio(visto):
        return es_vacio(celda)
    if es_vacio(celda):
        return False
    try:
        buscado = convertir(visto, columna.tipo)  # type: ignore[arg-type]
    except ValueError:
        return str(celda).strip() == str(visto).strip()
    return _coincide_referencia(celda, columna, buscado)


def _cambiar_valores(cambios: list, tabla: Tabla) -> ResultadoAccion:
    """«Cambiar valores»: varios cambios de celda, o ninguno.

    Cada cambio elige columna (de la lista real) y fila concreta
    viendo los datos, con el valor que la celda tenía al elegirla
    como guarda; los cambios guardados del antiguo paso localizan su
    fila por columna y valor de referencia y deben encontrar
    exactamente una. Primero se recolecta y se valida todo —fila que
    ya no existe, celda que ya no tiene el valor visto, valor nuevo
    que no encaja, misma celda dos veces— y solo entonces se muta:
    si algo no encaja, error en llano con las cifras y ni una celda
    cambiada.
    """
    total_cambios = len(cambios)
    recolectados: list[tuple[int, str, Valor]] = []
    celdas_vistas: set[tuple[int, str]] = set()
    for numero, cambio in enumerate(cambios, start=1):
        if not isinstance(cambio, dict):
            raise ValueError(
                f"No se ha cambiado nada: el cambio {numero} de "
                f"{total_cambios} no está completo. Elige su columna y "
                "su fila viendo la tabla."
            )
        columna = _columna_existente(tabla, cambio.get("columna"), f"columna del cambio {numero}")
        valor_nuevo_crudo = cambio.get("valor_nuevo", "")
        if valor_nuevo_crudo is not None and not isinstance(
            valor_nuevo_crudo, str | int | float | bool
        ):
            raise ValueError(
                f"No se ha cambiado nada: el valor nuevo del cambio "
                f"{numero} debe ser un valor escrito."
            )
        if es_vacio(valor_nuevo_crudo):
            valor_nuevo: Valor = None
        else:
            try:
                valor_nuevo = convertir(valor_nuevo_crudo, columna.tipo)
            except ValueError as exc:
                raise ValueError(
                    f"No se ha cambiado nada (de {total_cambios} "
                    f"{'cambio' if total_cambios == 1 else 'cambios'} en la lista): "
                    f"el valor nuevo del cambio {numero}, "
                    f"«{valor_nuevo_crudo}», no encaja con el tipo "
                    f"«{nombre_visible_tipo(columna.tipo)}» de la "
                    f"columna «{columna.nombre}»: {exc}"
                ) from exc
        fila_cruda = cambio.get("fila")
        if fila_cruda is not None and fila_cruda != "":
            if isinstance(fila_cruda, bool) or not isinstance(fila_cruda, int | float | str):
                raise ValueError(
                    f"No se ha cambiado nada: la fila del cambio {numero} no es un número de fila."
                )
            try:
                fila_numero = int(fila_cruda)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                raise ValueError(
                    f"No se ha cambiado nada: la fila del cambio {numero} "
                    f"«{fila_cruda}» no es un número de fila."
                ) from None
            if isinstance(fila_cruda, float) and not fila_cruda.is_integer():
                raise ValueError(
                    f"No se ha cambiado nada: la fila del cambio {numero} "
                    "no es un número entero de fila."
                )
            if fila_numero < 1 or fila_numero > len(tabla.filas):
                raise ValueError(
                    f"No se ha cambiado nada (de {total_cambios} "
                    f"{'cambio' if total_cambios == 1 else 'cambios'} en la lista): "
                    f"el cambio {numero} apunta a la fila {fila_numero} y la tabla que llega tiene "
                    f"{len(tabla.filas)} filas. Esa fila ya no existe: "
                    "vuelve a elegir la celda viendo los datos."
                )
            indice = fila_numero - 1
            if "valor_actual" in cambio and not _celda_es_lo_visto(
                tabla.filas[indice].get(columna.nombre), columna, cambio.get("valor_actual")
            ):
                ahora = tabla.filas[indice].get(columna.nombre)
                raise ValueError(
                    f"No se ha cambiado nada (de {total_cambios} "
                    f"{'cambio' if total_cambios == 1 else 'cambios'} en la lista): "
                    f"en la fila {fila_numero}, «{columna.nombre}» ya no vale "
                    f"«{cambio.get('valor_actual')}» como cuando "
                    f"se eligió la celda; ahora vale «{ahora}». Vuelve a "
                    "elegir la celda viendo los datos."
                )
        elif cambio.get("columna_referencia") or "valor_referencia" in cambio:
            referencia_cruda = cambio.get("columna_referencia")
            referencia = (
                columna
                if not (isinstance(referencia_cruda, str) and referencia_cruda.strip())
                else _columna_existente(
                    tabla, referencia_cruda, f"columna que identifica la fila del cambio {numero}"
                )
            )
            valor_referencia = cambio.get("valor_referencia", "")
            if es_vacio(valor_referencia):
                buscado: Valor = None
                donde = f"«{referencia.nombre}» está vacía"
            else:
                try:
                    buscado = convertir(valor_referencia, referencia.tipo)
                except ValueError as exc:
                    raise ValueError(
                        f"No se ha cambiado nada (de {total_cambios} "
                        f"{'cambio' if total_cambios == 1 else 'cambios'} en la lista): "
                        f"el valor que identifica la fila del "
                        f"cambio {numero}, «{valor_referencia}», no encaja "
                        f"con el tipo «{nombre_visible_tipo(referencia.tipo)}» "
                        f"de la columna «{referencia.nombre}»: {exc}"
                    ) from exc
                donde = f"«{referencia.nombre}» es «{valor_referencia}»"
            encontradas = [
                i
                for i, fila in enumerate(tabla.filas)
                if _coincide_referencia(fila.get(referencia.nombre), referencia, buscado)
            ]
            if len(encontradas) != 1:
                raise ValueError(
                    f"No se ha cambiado nada (de {total_cambios} "
                    f"{'cambio' if total_cambios == 1 else 'cambios'} en la lista): "
                    f"el cambio {numero} ha encontrado {len(encontradas)} filas "
                    f"donde {donde} y solo puede "
                    "cambiar una celda cuando encuentra exactamente una."
                )
            indice = encontradas[0]
        else:
            raise ValueError(
                f"No se ha cambiado nada: el cambio {numero} de "
                f"{total_cambios} no dice qué fila cambiar. Pulsa la "
                "celda en la tabla o elige su fila en la lista."
            )
        celda = (indice, columna.nombre)
        if celda in celdas_vistas:
            raise ValueError(
                f"No se ha cambiado nada (de {total_cambios} "
                f"{'cambio' if total_cambios == 1 else 'cambios'} en la lista): "
                f"la celda «{columna.nombre}» de la fila {indice + 1} "
                "aparece dos veces en la lista. Deja un solo cambio "
                "para esa celda."
            )
        celdas_vistas.add(celda)
        recolectados.append((indice, columna.nombre, valor_nuevo))
    filas = list(tabla.filas)
    for indice, nombre, valor_nuevo in recolectados:
        filas[indice][nombre] = valor_nuevo
    resultado = particionar(tabla.con_filas(filas))
    buenas = len(resultado.tabla.filas)
    apartadas = len(resultado.filas_error)
    filas_tocadas = len({indice for indice, _nombre, _valor in recolectados})
    aviso = (
        f"Se han cambiado {total_cambios} "
        f"{'celda' if total_cambios == 1 else 'celdas'} en {filas_tocadas} "
        f"{'fila' if filas_tocadas == 1 else 'filas'}: entraron "
        f"{len(tabla.filas)} filas y salen {buenas + apartadas} "
        f"({buenas} en la salida correcta y {apartadas} en la de error)."
    )
    return _con_aviso_cuentas(resultado, aviso)


def _modificar_unico_valor(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Cambiar valores» (antes «Modificar un único valor»): celdas concretas, o nada.

    La fila se localiza por una columna de referencia y su valor exacto
    (sin columna de referencia, por el valor actual de la propia
    columna que se modifica). Primero se recolectan todas las filas que
    coinciden y solo se muta si hay exactamente una: con 0 o con más de
    1 se levanta el error con la cifra real de encontradas y la tabla
    queda tal cual, sin cambio parcial. El valor nuevo se convierte al
    tipo de la columna; vacío deja la celda vacía.
    """
    tabla = entradas[0]
    cambios = parametros.get("cambios")
    if isinstance(cambios, list) and cambios:
        return _cambiar_valores(cambios, tabla)
    if isinstance(cambios, list):
        # Lista vacía explícita: paso recién creado (p. ej. desde una
        # plantilla) al que aún no se le ha elegido ninguna celda. No
        # es un error ni cambia nada; se avisa en llano.
        return particionar(
            tabla,
            avisos=(
                "Todavía no has elegido ningún valor concreto que "
                "cambiar: abre el paso y elige las celdas viendo la "
                "tabla. De momento no se ha cambiado nada.",
            ),
        )
    if cambios is not None and not isinstance(cambios, list):
        raise ValueError("Los cambios deben ser una lista de celdas elegidas en la tabla.")
    columna = _columna_existente(tabla, parametros.get("columna"), "columna que quieres modificar")
    referencia_cruda = parametros.get("columna_referencia")
    if referencia_cruda is None or (
        isinstance(referencia_cruda, str) and not referencia_cruda.strip()
    ):
        referencia = columna
    else:
        referencia = _columna_existente(tabla, referencia_cruda, "columna que identifica la fila")
    valor_referencia = parametros.get("valor_referencia", "")
    if valor_referencia is not None and not isinstance(valor_referencia, str | int | float | bool):
        raise ValueError("El valor que identifica la fila debe ser un valor escrito.")
    valor_nuevo_crudo = parametros.get("valor_nuevo", "")
    if valor_nuevo_crudo is not None and not isinstance(
        valor_nuevo_crudo, str | int | float | bool
    ):
        raise ValueError("El valor nuevo debe ser un valor escrito.")
    # Validar los dos valores antes de buscar: un valor que no encaja es
    # error de parámetro, nunca un «0 filas encontradas» disfrazado.
    if es_vacio(valor_referencia):
        buscado: Valor = None
        donde = f"«{referencia.nombre}» está vacía"
    else:
        try:
            buscado = convertir(valor_referencia, referencia.tipo)
        except ValueError as exc:
            raise ValueError(
                f"El valor que identifica la fila, «{valor_referencia}», no encaja "
                f"con el tipo «{nombre_visible_tipo(referencia.tipo)}» de la "
                f"columna «{referencia.nombre}»: {exc}"
            ) from exc
        donde = f"«{referencia.nombre}» es «{valor_referencia}»"
    if es_vacio(valor_nuevo_crudo):
        valor_nuevo: Valor = None
    else:
        try:
            valor_nuevo = convertir(valor_nuevo_crudo, columna.tipo)
        except ValueError as exc:
            raise ValueError(
                f"El valor nuevo, «{valor_nuevo_crudo}», no encaja con el tipo "
                f"«{nombre_visible_tipo(columna.tipo)}» de la columna "
                f"«{columna.nombre}»: {exc}"
            ) from exc
    # Recolectar primero, mutar después: la garantía atómica del nodo.
    encontradas = [
        indice
        for indice, fila in enumerate(tabla.filas)
        if _coincide_referencia(fila.get(referencia.nombre), referencia, buscado)
    ]
    if len(encontradas) != 1:
        raise ValueError(
            f"No se ha cambiado nada: se han encontrado {len(encontradas)} "
            f"filas donde {donde}. Este paso solo cambia una celda cuando "
            "encuentra exactamente una fila; revisa el valor que "
            "identifica la fila o elige otra columna que la identifique."
        )
    filas = list(tabla.filas)
    filas[encontradas[0]][columna.nombre] = valor_nuevo
    avisos = (f"Se ha modificado una sola celda: «{columna.nombre}» de la fila donde {donde}.",)
    return particionar(tabla.con_filas(filas), avisos=avisos)


# Operaciones de «Modificar valor»: id -> etiqueta llana para avisos y
# errores. La compatibilidad se juzga por el tipo de la columna de cada
# valor elegido, no por la pinta de la celda: un «10,00» en una columna
# de número es un número, y un «10» en una de texto es un texto.
_OPERACIONES_MODIFICAR_VALOR: dict[str, str] = {
    "sumar": "sumar",
    "restar": "restar, en orden",
    "multiplicar": "multiplicar",
    "dividir": "dividir, en orden",
    "porcentaje_cambio": "porcentaje de cambio del primero al segundo",
    "media": "media",
    "minimo": "mínimo",
    "maximo": "máximo",
    "dias_entre": "días entre dos fechas (segunda menos primera)",
    "sumar_dias": "sumar días a una fecha",
    "unir": "unir textos",
    "y": "y (sí solo si todas son sí)",
    "o": "o (sí si alguna es sí)",
}
_OPERACIONES_NUMERICAS_MODIFICAR = frozenset(
    {"sumar", "restar", "multiplicar", "dividir", "porcentaje_cambio", "media", "minimo", "maximo"}
)
_TIPOS_NUMERICOS_MODIFICAR = frozenset({"entero", "numero", "porcentaje"})


def _fallo_modificar_valor(mensaje: str) -> ValueError:
    """Error llano de «Modificar valor»: siempre sin cambiar nada."""
    return ValueError(f"No se ha cambiado nada: {mensaje}")


def _json_o_valor_modificar(crudo: object, papel: str, ejemplo: str) -> object:
    """Parámetro estructurado o su texto JSON del formulario genérico.

    La interfaz específica enviará la lista/el diccionario tal cual; el
    formulario genérico, que solo sabe de texto, envía el mismo
    contenido como texto JSON. Las dos formas ejecutan igual.
    """
    if not isinstance(crudo, str):
        return crudo
    if not crudo.strip():
        return None
    try:
        # Sin claves repetidas: dos «columna» en un operando se
        # quedaban con la última y el cálculo usaba otra columna.
        return cargar_json_sin_duplicadas(crudo)
    except ClaveJsonDuplicadaError as exc:
        raise _fallo_modificar_valor(
            f"«{papel}» trae la clave «{exc.clave}» repetida y un valor "
            f"taparía al otro. Ejemplo: {ejemplo}."
        ) from exc
    except TextoNoSanoError as exc:
        raise _fallo_modificar_valor(
            f"«{papel}» trae en «{exc.ruta}» un texto con caracteres "
            "que no se pueden guardar (un carácter suelto o de "
            f"control). Corrígelo y vuelve a intentarlo. Ejemplo: {ejemplo}."
        ) from exc
    except (ValueError, RecursionError) as exc:
        raise _fallo_modificar_valor(
            f"«{papel}» no se entiende como texto JSON. Ejemplo: {ejemplo}."
        ) from exc


def _columna_modificar_valor(tabla: Tabla, nombre: object, papel: str) -> Columna:
    """Columna pedida, con el error llano y la garantía atómica."""
    try:
        return _columna_existente(tabla, nombre, papel)
    except ValueError as exc:
        raise _fallo_modificar_valor(str(exc)) from exc


def _clave_buscada_modificar_valor(crudo: object, papel: str, columna_clave: Columna) -> Valor:
    """Valor de clave validado y convertido al tipo de la columna clave.

    Una clave vacía no identifica ninguna fila de forma estable, y una
    que no encaja con el tipo de la columna clave es un error de
    parámetro, nunca un «0 filas encontradas» disfrazado.
    """
    if not isinstance(crudo, str | int | float | bool) or es_vacio(crudo):
        raise _fallo_modificar_valor(
            f"{papel} debe ser un valor de la columna clave "
            f"«{columna_clave.nombre}», escrito y no vacío; una clave "
            "vacía no identifica la fila el mes siguiente."
        )
    if isinstance(crudo, float) and not math.isfinite(crudo):
        raise _fallo_modificar_valor(f"{papel}, «{crudo}», no es una clave usable.")
    try:
        return convertir(crudo, columna_clave.tipo)
    except ValueError as exc:
        raise _fallo_modificar_valor(
            f"{papel}, «{crudo}», no encaja con el tipo "
            f"«{nombre_visible_tipo(columna_clave.tipo)}» de la columna "
            f"clave «{columna_clave.nombre}»: {exc}"
        ) from exc


def _fila_por_clave_modificar_valor(
    filas: list[dict],
    columna_clave: Columna,
    buscado: Valor,
    papel: str,
    valor_crudo: object,
) -> int:
    """Índice de la única fila con esa clave, o error atómico con la cifra.

    La fila se localiza por la clave estable, nunca por su posición:
    si el mes siguiente las filas vienen reordenadas, se encuentra la
    misma fila; si la clave falta o está repetida, no se toca nada.
    """
    encontradas = [
        indice
        for indice, fila in enumerate(filas)
        if _coincide_referencia(fila.get(columna_clave.nombre), columna_clave, buscado)
    ]
    if len(encontradas) != 1:
        raise _fallo_modificar_valor(
            f"{papel} ha encontrado {len(encontradas)} filas donde "
            f"«{columna_clave.nombre}» es «{valor_crudo}» y solo puede "
            "usar una celda cuando encuentra exactamente una fila. "
            "Revisa que esa clave exista una sola vez en la tabla que llega."
        )
    return encontradas[0]


def _texto_valor_modificar_valor(valor: Valor) -> str:
    """Valor para el aviso, en llano: sí/no y decimal con coma."""
    if valor is None:
        return "(vacío)"
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, float):
        if valor.is_integer() and abs(valor) < 1e16:
            return str(int(valor))
        return str(valor).replace(".", ",")
    if isinstance(valor, int) and abs(valor) >= 10**16:
        # Un entero de 300 cifras en el aviso no se lee: notación
        # científica, como el número guardado del que viene.
        return f"{float(valor):.6g}".replace(".", ",")
    return str(valor)


def _numero_desde_decimal_modificar_valor(cantidad: Decimal) -> int | float:
    """Decimal calculado a valor de celda, sin ruido binario."""
    if cantidad == cantidad.to_integral_value():
        return int(cantidad)
    return _normalizar_numero(float(cantidad))


def _calcular_modificar_valor(
    operacion: str, operandos: list[dict], separador: str, _preciso: bool = False
) -> tuple[Valor, str]:
    """Resultado y tipo del resultado, validando tipos y operación.

    Raises:
        ValueError: en llano y sin cambiar nada si la operación no
            encaja con los tipos de las columnas elegidas, si el
            número de valores no es el que la operación necesita o si
            se divide entre cero.
    """
    etiqueta = _OPERACIONES_MODIFICAR_VALOR[operacion]
    if operacion in ("porcentaje_cambio", "dias_entre", "sumar_dias") and len(operandos) != 2:
        raise _fallo_modificar_valor(
            f"«{etiqueta}» necesita exactamente dos valores y has "
            f"elegido {len(operandos)}. Deja dos valores elegidos."
        )
    if operacion in _OPERACIONES_NUMERICAS_MODIFICAR:
        for operando in operandos:
            if operando["columna"].tipo not in _TIPOS_NUMERICOS_MODIFICAR:
                raise _fallo_modificar_valor(
                    f"«{etiqueta}» es para números y el valor elegido "
                    f"{operando['numero']} («{operando['valor_clave']}»·"
                    f"«{operando['columna'].nombre}») es de tipo "
                    f"«{nombre_visible_tipo(operando['columna'].tipo)}». "
                    "Elige valores de columnas de número o cambia la operación."
                )
        tipos_elegidos = {operando["columna"].tipo for operando in operandos}
        if (
            operacion in ("sumar", "restar", "media", "minimo", "maximo", "porcentaje_cambio")
            and "porcentaje" in tipos_elegidos
            and tipos_elegidos != {"porcentaje"}
        ):
            raise _fallo_modificar_valor(
                f"«{etiqueta}» mezclando un porcentaje con un número "
                "es ambiguo: no se sabe si el porcentaje vale sus "
                "puntos o su fracción. Elige valores todos en "
                "porcentaje o todos en número; para aplicar un "
                "porcentaje a una cantidad usa «multiplicar»."
            )
        cantidades = [Decimal(str(operando["convertido"])) for operando in operandos]
        if not _preciso:
            # Enteros de más de 28 dígitos: la precisión por defecto
            # de Decimal los redondeaba en silencio al operar.
            digitos = sum(len(c.as_tuple().digits) + abs(c.as_tuple().exponent) for c in cantidades)
            if digitos > 100_000:
                raise _fallo_modificar_valor(
                    f"«{etiqueta}» da un resultado demasiado grande para "
                    "guardarlo como número. Revisa los valores elegidos."
                )
            with localcontext() as contexto:
                contexto.prec = max(50, digitos * 2 + 20)
                return _calcular_modificar_valor(operacion, operandos, separador, True)
        # Un porcentaje guarda puntos (28,5 = 28,5 %): al sumar o
        # promediar manda el punto, pero al multiplicar o dividir es
        # una fracción (10 % de 200 son 20, no 2.000).
        resultado_porcentaje = False
        if operacion in ("multiplicar", "dividir"):
            tipos_operandos = [operando["columna"].tipo for operando in operandos]
            # 10 % × 20 % = 2 % y 10 % ÷ 2 = 5 % salen en porcentaje;
            # 10 % × 200 = 20 y 20 % ÷ 10 % = 2 salen en número.
            resultado_porcentaje = (
                all(tipo == "porcentaje" for tipo in tipos_operandos)
                if operacion == "multiplicar"
                else tipos_operandos[0] == "porcentaje"
                and all(tipo != "porcentaje" for tipo in tipos_operandos[1:])
            )
            cantidades = [
                cantidad / 100 if operando["columna"].tipo == "porcentaje" else cantidad
                for cantidad, operando in zip(cantidades, operandos, strict=True)
            ]
        if operacion == "sumar":
            cantidad = sum(cantidades, Decimal(0))
        elif operacion == "restar":
            cantidad = cantidades[0] - sum(cantidades[1:], Decimal(0))
        elif operacion == "multiplicar":
            cantidad = Decimal(1)
            for otra in cantidades:
                cantidad *= otra
        elif operacion == "dividir":
            for operando, divisor in zip(operandos[1:], cantidades[1:], strict=True):
                if divisor == 0:
                    raise _fallo_modificar_valor(
                        "no se puede dividir entre cero: el valor "
                        f"elegido {operando['numero']} "
                        f"(«{operando['valor_clave']}»·"
                        f"«{operando['columna'].nombre}») vale 0."
                    )
            cantidad = cantidades[0]
            for divisor in cantidades[1:]:
                cantidad /= divisor
        elif operacion == "porcentaje_cambio":
            if cantidades[0] == 0:
                raise _fallo_modificar_valor(
                    "no se puede calcular el porcentaje de cambio "
                    "desde cero: el primer valor elegido "
                    f"(«{operandos[0]['valor_clave']}»·"
                    f"«{operandos[0]['columna'].nombre}») vale 0 y "
                    "sería dividir entre cero."
                )
            cantidad = (cantidades[1] - cantidades[0]) / cantidades[0] * 100
        elif operacion == "media":
            cantidad = sum(cantidades, Decimal(0)) / len(cantidades)
        elif operacion == "minimo":
            cantidad = min(cantidades)
        else:  # maximo
            cantidad = max(cantidades)
        tipos = {operando["columna"].tipo for operando in operandos}
        # Un resultado que no cabe en un número finito (1e308 x 1e308)
        # no se guarda como entero de 616 cifras en una columna de
        # número: error llano y atómico, como dividir entre cero. En
        # porcentaje el resultado vuelve a puntos (x100), así que el
        # tope se mira sobre el valor ya en puntos.
        valor_final = (
            cantidad * 100
            if operacion in ("multiplicar", "dividir") and resultado_porcentaje
            else cantidad
        )
        if tipos != {"entero"} and abs(valor_final) > Decimal("1.7976931348623157e308"):
            raise _fallo_modificar_valor(
                f"«{etiqueta}» da un resultado demasiado grande para "
                "guardarlo como número. Revisa los valores elegidos; "
                "para cantidades así trabaja en otra unidad (miles, "
                "millones) antes de operar."
            )
        if operacion in ("multiplicar", "dividir") and resultado_porcentaje:
            # 10 % × 20 % = 2 % y 10 % ÷ 2 = 5 %: vuelve a puntos.
            return _numero_desde_decimal_modificar_valor(cantidad * 100), "porcentaje"
        if operacion == "porcentaje_cambio" or (
            tipos == {"porcentaje"}
            and operacion in ("sumar", "restar", "media", "minimo", "maximo")
        ):
            tipo_resultado = "porcentaje"
        elif tipos == {"entero"} and operacion in (
            "sumar",
            "restar",
            "multiplicar",
            "minimo",
            "maximo",
        ):
            tipo_resultado = "entero"
        else:
            tipo_resultado = "numero"
        return _numero_desde_decimal_modificar_valor(cantidad), tipo_resultado
    if operacion == "dias_entre":
        for operando in operandos:
            if operando["columna"].tipo not in ("fecha", "fecha_hora"):
                raise _fallo_modificar_valor(
                    f"«{etiqueta}» es para fechas y el valor elegido "
                    f"{operando['numero']} («{operando['valor_clave']}»·"
                    f"«{operando['columna'].nombre}») es de tipo "
                    f"«{nombre_visible_tipo(operando['columna'].tipo)}». "
                    "Elige dos valores de columnas de fecha."
                )
        primera = _fecha_de_valor(operandos[0]["convertido"])
        segunda = _fecha_de_valor(operandos[1]["convertido"])
        return (segunda - primera).days, "entero"
    if operacion == "sumar_dias":
        fecha_elegida, dias_elegidos = operandos
        if fecha_elegida["columna"].tipo not in ("fecha", "fecha_hora"):
            raise _fallo_modificar_valor(
                "«sumar días a una fecha» necesita que el primer "
                f"valor sea una fecha y el elegido 1 "
                f"(«{fecha_elegida['valor_clave']}»·"
                f"«{fecha_elegida['columna'].nombre}») es de tipo "
                f"«{nombre_visible_tipo(fecha_elegida['columna'].tipo)}». "
                "Elige primero la fecha y después los días."
            )
        if dias_elegidos["columna"].tipo not in ("entero", "numero"):
            raise _fallo_modificar_valor(
                "«sumar días a una fecha» necesita que el segundo "
                f"valor sea el número de días y el elegido 2 "
                f"(«{dias_elegidos['valor_clave']}»·"
                f"«{dias_elegidos['columna'].nombre}») es de tipo "
                f"«{nombre_visible_tipo(dias_elegidos['columna'].tipo)}». "
                "Elige primero la fecha y después los días."
            )
        dias = dias_elegidos["convertido"]
        if isinstance(dias, float) and not dias.is_integer():
            raise _fallo_modificar_valor(
                f"los días a sumar deben ser un número entero y el "
                f"segundo valor elegido vale "
                f"«{_texto_valor_modificar_valor(dias)}»."
            )
        try:
            if fecha_elegida["columna"].tipo == "fecha":
                resultado_fecha = _fecha_de_valor(fecha_elegida["convertido"]) + timedelta(
                    days=int(dias)
                )
                return resultado_fecha.isoformat(), "fecha"
            momento = datetime.fromisoformat(str(fecha_elegida["convertido"]))
            return (momento + timedelta(days=int(dias))).isoformat(), "fecha_hora"
        except OverflowError as exc:
            raise _fallo_modificar_valor(
                "la fecha resultante queda fuera del calendario al "
                f"sumar {_texto_valor_modificar_valor(dias)} días."
            ) from exc
    if operacion == "unir":
        for operando in operandos:
            if operando["columna"].tipo not in ("texto", "email", "url"):
                raise _fallo_modificar_valor(
                    f"«{etiqueta}» es para textos y el valor elegido "
                    f"{operando['numero']} («{operando['valor_clave']}»·"
                    f"«{operando['columna'].nombre}») es de tipo "
                    f"«{nombre_visible_tipo(operando['columna'].tipo)}». "
                    "Elige valores de columnas de texto o cambia la operación."
                )
        return separador.join(str(operando["convertido"]) for operando in operandos), "texto"
    # y / o: solo sí/no.
    for operando in operandos:
        if operando["columna"].tipo != "si_no":
            raise _fallo_modificar_valor(
                f"«{etiqueta}» es para valores de sí o no y el valor "
                f"elegido {operando['numero']} "
                f"(«{operando['valor_clave']}»·"
                f"«{operando['columna'].nombre}») es de tipo "
                f"«{nombre_visible_tipo(operando['columna'].tipo)}». "
                "Elige valores de columnas de sí o no o cambia la operación."
            )
    valores = [bool(operando["convertido"]) for operando in operandos]
    return (all(valores) if operacion == "y" else any(valores)), "si_no"


def _cabe_en_destino_modificar_valor(tipo_resultado: str, tipo_destino: str) -> bool:
    """Dice si el resultado puede rellenar una celda de ese tipo.

    Sin conversiones silenciosas entre familias: un número no se
    vuelve texto ni una fecha con hora pierde su hora por el camino.
    Dentro de los números manda además la conversión: un resultado
    con decimales no cabe en una columna sin decimales.
    """
    if tipo_resultado in _TIPOS_NUMERICOS_MODIFICAR:
        return tipo_destino in _TIPOS_NUMERICOS_MODIFICAR
    if tipo_resultado == "fecha":
        return tipo_destino in ("fecha", "fecha_hora")
    if tipo_resultado == "fecha_hora":
        return tipo_destino == "fecha_hora"
    if tipo_resultado == "texto":
        return tipo_destino in ("texto", "email", "url")
    return tipo_resultado == tipo_destino


def _modificar_valor(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Modificar valor»: operar con celdas elegidas por clave, o nada.

    Parámetros exactos (la interfaz específica los envía estructurados;
    el formulario genérico envía ``operandos`` y ``destino`` como texto
    JSON con el mismo contenido, porque sus tipos de parámetro son
    texto/seleccion/columna):

    - ``columna_clave``: columna estable que identifica cada fila.
    - ``operandos``: lista de dos o más
      ``{"valor_clave": ..., "columna": ...}``, en orden. Cada uno es
      la celda de esa columna en la única fila cuya columna clave vale
      ``valor_clave``; nunca se usa el número de fila.
    - ``operacion``: ``sumar``, ``restar``, ``multiplicar``,
      ``dividir``, ``porcentaje_cambio``, ``media``, ``minimo`` o
      ``maximo`` (números); ``dias_entre`` o ``sumar_dias`` (fechas,
      exactamente dos valores); ``unir`` (textos); ``y`` u ``o``
      (sí/no). Restar y dividir van en orden, valor a valor.
    - ``separador``: solo para ``unir``; por defecto un espacio y
      puede ser vacío.
    - ``destino``: ``{"valor_clave": ..., "columna": ...}`` para
      rellenar esa celda existente, o ``{"valor_clave": ...}`` junto
      con ``columna_destino`` para rellenar solo esa fila en la
      columna nueva.
    - ``columna_destino``: nombre de una columna nueva. Sin
      ``destino``, todas las filas llevan el mismo resultado en ella;
      con ``destino`` sin columna, solo la fila destino y las demás
      quedan vacías. No vale a la vez que una columna destino
      existente, ni si el nombre ya existe.

    Primero se recolecta y se valida todo —cada clave exactamente una
    fila, celdas no vacías que encajan con su tipo, operación según
    los tipos conectados, división entre cero, destino único y no
    circular (el destino no puede ser una de las celdas elegidas ni
    la propia columna clave de su fila)— y solo entonces se muta una
    copia: cualquier fallo es un error en llano y la tabla queda tal
    cual. El aviso enseña los operandos elegidos con su valor, el
    resultado, el destino y las cuentas de filas reconciliadas.
    """
    tabla = entradas[0]
    filas_entrada = list(tabla.filas)
    columna_clave = _columna_modificar_valor(
        tabla,
        parametros.get("columna_clave"),
        "columna clave que identifica cada fila",
    )
    operacion_cruda = parametros.get("operacion")
    if operacion_cruda is None or operacion_cruda == "":
        operacion_cruda = "sumar"
    try:
        operacion = validar_en_opciones(
            operacion_cruda, "operación", tuple(_OPERACIONES_MODIFICAR_VALOR)
        )
    except (TypeError, ValueError) as exc:
        lista = ", ".join(f"«{etiqueta}»" for etiqueta in _OPERACIONES_MODIFICAR_VALOR.values())
        raise _fallo_modificar_valor(f"elige una operación de estas: {lista}.") from exc
    separador = parametros.get("separador", " ")
    if separador is None:
        separador = " "
    if not isinstance(separador, str):
        raise _fallo_modificar_valor("el separador al unir textos debe ser texto.")
    operandos_crudos = _json_o_valor_modificar(
        parametros.get("operandos"),
        "operandos",
        '[{"valor_clave": "A-123", "columna": "importe"}, '
        '{"valor_clave": "B-200", "columna": "importe"}]',
    )
    try:
        operandos_lista = validar_tupla(operandos_crudos, "operandos", minimo=2)
    except (TypeError, ValueError) as exc:
        raise _fallo_modificar_valor(
            "elige al menos dos valores, cada uno con el valor de la "
            f"columna clave «{columna_clave.nombre}» de su fila y su "
            "columna, por ejemplo "
            '[{"valor_clave": "A-123", "columna": "importe"}, '
            '{"valor_clave": "B-200", "columna": "importe"}].'
        ) from exc
    # Recolectar primero, mutar después: la garantía atómica del nodo.
    operandos: list[dict] = []
    for numero, crudo in enumerate(operandos_lista, start=1):
        try:
            operando_crudo = validar_diccionario(crudo, f"valor elegido {numero}")
        except TypeError as exc:
            raise _fallo_modificar_valor(
                f"el valor elegido {numero} no está completo: debe "
                "decir el valor de la clave de su fila y su columna."
            ) from exc
        if "valor_clave" not in operando_crudo or "columna" not in operando_crudo:
            raise _fallo_modificar_valor(
                f"el valor elegido {numero} no está completo: debe "
                "decir el valor de la clave de su fila («valor_clave») "
                "y su columna («columna»)."
            )
        columna = _columna_modificar_valor(
            tabla, operando_crudo.get("columna"), f"columna del valor elegido {numero}"
        )
        valor_clave = operando_crudo.get("valor_clave")
        buscado = _clave_buscada_modificar_valor(
            valor_clave, f"la clave del valor elegido {numero}", columna_clave
        )
        indice = _fila_por_clave_modificar_valor(
            filas_entrada,
            columna_clave,
            buscado,
            f"el valor elegido {numero}",
            valor_clave,
        )
        celda = filas_entrada[indice].get(columna.nombre)
        if es_vacio(celda):
            raise _fallo_modificar_valor(
                f"el valor elegido {numero} («{valor_clave}»·"
                f"«{columna.nombre}») está vacío y no se puede operar "
                "con un hueco. Elige otra celda o rellena ese valor antes."
            )
        try:
            convertido = convertir(celda, columna.tipo)
        except ValueError as exc:
            raise _fallo_modificar_valor(
                f"el valor elegido {numero} («{valor_clave}»·"
                f"«{columna.nombre}») vale «{celda}» y no encaja con "
                f"el tipo «{nombre_visible_tipo(columna.tipo)}» de su "
                f"columna: {exc}"
            ) from exc
        operandos.append(
            {
                "numero": numero,
                "valor_clave": valor_clave,
                "columna": columna,
                "indice": indice,
                "convertido": convertido,
            }
        )
    destino_crudo = _json_o_valor_modificar(
        parametros.get("destino"),
        "destino",
        '{"valor_clave": "TOTAL", "columna": "importe"}',
    )
    columna_destino_cruda = parametros.get("columna_destino")
    if columna_destino_cruda is not None and not isinstance(columna_destino_cruda, str):
        raise _fallo_modificar_valor("el nombre de la columna nueva de destino debe ser texto.")
    columna_destino_nombre = (
        columna_destino_cruda.strip() if isinstance(columna_destino_cruda, str) else ""
    )
    destino: dict | None = None
    destino_columna: Columna | None = None
    if destino_crudo is not None:
        try:
            destino_dict = validar_diccionario(destino_crudo, "destino")
        except TypeError as exc:
            raise _fallo_modificar_valor(
                "la celda destino debe decir el valor de la clave de "
                'su fila y su columna, por ejemplo {"valor_clave": '
                '"TOTAL", "columna": "importe"}.'
            ) from exc
        if "valor_clave" not in destino_dict:
            raise _fallo_modificar_valor(
                "la celda destino no dice qué fila rellenar: debe "
                "llevar el valor de la clave de su fila («valor_clave»)."
            )
        valor_clave_destino = destino_dict.get("valor_clave")
        buscado_destino = _clave_buscada_modificar_valor(
            valor_clave_destino, "la clave de la celda destino", columna_clave
        )
        indice_destino = _fila_por_clave_modificar_valor(
            filas_entrada,
            columna_clave,
            buscado_destino,
            "la celda destino",
            valor_clave_destino,
        )
        columna_destino_existente = destino_dict.get("columna")
        if columna_destino_existente is not None and columna_destino_existente != "":
            destino_columna = _columna_modificar_valor(
                tabla, columna_destino_existente, "columna de la celda destino"
            )
        destino = {"valor_clave": valor_clave_destino, "indice": indice_destino}
    if destino_columna is not None and columna_destino_nombre:
        raise _fallo_modificar_valor(
            f"has elegido dos destinos a la vez: la celda existente "
            f"«{destino_columna.nombre}» y la columna nueva "
            f"«{columna_destino_nombre}». Deja solo uno de los dos."
        )
    if destino is None and not columna_destino_nombre:
        raise _fallo_modificar_valor(
            "elige dónde va el resultado: una celda destino por su "
            "clave y su columna, o el nombre de una columna nueva."
        )
    if destino is not None and destino_columna is None and not columna_destino_nombre:
        raise _fallo_modificar_valor(
            "la celda destino dice qué fila rellenar pero no qué "
            "columna: añade su columna existente o el nombre de una "
            "columna nueva."
        )
    nombre_columna_nueva: str | None = None
    if columna_destino_nombre:
        try:
            nombre_columna_nueva = _nombre_nueva_columna(
                tabla, columna_destino_nombre, "columna nueva de destino"
            )
        except ValueError as exc:
            raise _fallo_modificar_valor(str(exc)) from exc
    if destino_columna is not None and destino is not None:
        if destino_columna.nombre == columna_clave.nombre:
            raise _fallo_modificar_valor(
                f"la celda destino no puede ser la propia columna "
                f"clave «{columna_clave.nombre}»: esa fila dejaría de "
                "identificarse por «"
                f"{destino['valor_clave']}» y el mes siguiente ya no "
                "se encontraría. Elige otra columna destino."
            )
        for operando in operandos:
            if (
                operando["indice"] == destino["indice"]
                and operando["columna"].nombre == destino_columna.nombre
            ):
                raise _fallo_modificar_valor(
                    f"la celda destino («{destino['valor_clave']}»·"
                    f"«{destino_columna.nombre}») es la misma celda "
                    f"que el valor elegido {operando['numero']}: el "
                    "resultado se pisaría a sí mismo. Elige otra "
                    "celda destino o una columna nueva."
                )
    resultado, tipo_resultado = _calcular_modificar_valor(operacion, operandos, separador)
    valor_destino: Valor = resultado
    if destino_columna is not None:
        if not _cabe_en_destino_modificar_valor(tipo_resultado, destino_columna.tipo):
            raise _fallo_modificar_valor(
                f"el resultado es de tipo "
                f"«{nombre_visible_tipo(tipo_resultado)}» y no cabe en "
                f"la columna destino «{destino_columna.nombre}», de "
                f"tipo «{nombre_visible_tipo(destino_columna.tipo)}». "
                "Elige otra celda destino o una columna nueva."
            )
        try:
            valor_destino = convertir(resultado, destino_columna.tipo)
        except ValueError as exc:
            raise _fallo_modificar_valor(
                f"el resultado, «{_texto_valor_modificar_valor(resultado)}», "
                f"no cabe en la columna destino "
                f"«{destino_columna.nombre}», de tipo "
                f"«{nombre_visible_tipo(destino_columna.tipo)}»: {exc} "
                "Elige otra celda destino o una columna nueva."
            ) from exc
    # Todo validado: ahora sí, mutar una copia.
    filas = [dict(fila) for fila in filas_entrada]
    if destino_columna is not None and destino is not None:
        filas[destino["indice"]][destino_columna.nombre] = valor_destino
        tabla_salida = tabla.con_filas(filas)
        destino_texto = f"en «{destino['valor_clave']}»·«{destino_columna.nombre}»"
        cambio_texto = "se ha cambiado 1 celda y las demás quedan igual"
    elif nombre_columna_nueva is not None and destino is not None:
        for indice, fila in enumerate(filas):
            fila[nombre_columna_nueva] = resultado if indice == destino["indice"] else None
        tabla_salida = Tabla(
            tabla.columnas + (Columna(nombre_columna_nueva, tipo_resultado),), filas
        )
        demas = len(filas) - 1
        destino_texto = (
            f"en la columna nueva «{nombre_columna_nueva}» de la fila "
            f"«{destino['valor_clave']}», vacía en "
            + ("la otra fila" if demas == 1 else f"las demás {demas} filas")
        )
        cambio_texto = (
            "se ha añadido 1 columna y se ha rellenado 1 celda; ninguna celda existente ha cambiado"
        )
    else:
        assert nombre_columna_nueva is not None
        for fila in filas:
            fila[nombre_columna_nueva] = resultado
        tabla_salida = Tabla(
            tabla.columnas + (Columna(nombre_columna_nueva, tipo_resultado),), filas
        )
        destino_texto = f"en la columna nueva «{nombre_columna_nueva}» en " + (
            "la única fila" if len(filas) == 1 else f"las {len(filas)} filas"
        )
        cambio_texto = (
            "se ha añadido 1 columna con el mismo resultado en todas "
            "las filas; ninguna celda existente ha cambiado"
        )
    resultado_accion = particionar(tabla_salida)
    buenas = len(resultado_accion.tabla.filas)
    apartadas = len(resultado_accion.filas_error)
    partes = [
        f"«{operando['valor_clave']}»·«{operando['columna'].nombre}» = "
        f"{_texto_valor_modificar_valor(operando['convertido'])}"
        for operando in operandos
    ]
    conector = {
        "sumar": " + ",
        "restar": " − ",
        "multiplicar": " × ",
        "dividir": " ÷ ",
        "sumar_dias": " + ",
        "y": " y ",
        "o": " o ",
    }.get(operacion, "; ")
    if operacion == "unir":
        conector = f" «{separador}» " if separador else " + "
    aviso = (
        f"«Modificar valor» ({_OPERACIONES_MODIFICAR_VALOR[operacion]}): "
        f"{conector.join(partes)} → "
        f"{_texto_valor_modificar_valor(valor_destino)} {destino_texto}. "
        f"Entraron {len(filas_entrada)} "
        f"{'fila' if len(filas_entrada) == 1 else 'filas'} y salen "
        f"{buenas + apartadas} ({buenas} en la salida correcta y "
        f"{apartadas} en la de error); {cambio_texto}."
    )
    return _con_aviso_cuentas(resultado_accion, aviso)


def _eliminar_filas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    crudas = parametros.get("filas")
    numeros: list[int] = []
    if isinstance(crudas, str):
        partes = [parte.strip() for parte in crudas.split(",") if parte.strip()]
    elif isinstance(crudas, list | tuple):
        partes = list(crudas)
    else:
        partes = []
    for parte in partes:
        try:
            numero = convertir(parte, "entero")
        except ValueError as exc:
            raise ValueError(
                f"«{parte}» no es un número de fila. Escribe números separados por comas."
            ) from exc
        assert isinstance(numero, int)
        if numero < 1 or numero > len(tabla.filas):
            raise ValueError(
                f"La fila {numero} no existe: la tabla tiene {len(tabla.filas)} filas."
            )
        if numero not in numeros:
            numeros.append(numero)
    if not numeros:
        raise ValueError("Escribe al menos un número de fila para eliminar.")
    quitar = set(numeros)
    filas = [fila for i, fila in enumerate(tabla.filas, 1) if i not in quitar]
    avisos = (f"Se han eliminado {len(numeros)} filas marcadas.",)
    return particionar(tabla.con_filas(filas), avisos=avisos, descartadas=len(numeros))


def _comparable(valor: Valor, tipo: str) -> object:
    """Valor comparable según el tipo de columna, o ValueError llano."""
    if tipo in ("entero", "numero", "porcentaje"):
        return convertir(valor, "porcentaje")
    if tipo == "fecha_hora":
        return _momento_comparable(valor)
    if tipo == "fecha":
        return _fecha_de_valor(valor)
    if tipo == "hora":
        return time.fromisoformat(str(convertir(valor, "hora")))
    if tipo == "si_no":
        return convertir(valor, "si_no")
    return str(valor).strip().casefold()


_OPERADORES_CONDICION = {
    "igual",
    "distinto",
    "contiene",
    "no_contiene",
    "empieza",
    "termina",
    "mayor",
    "menor",
    "mayor_igual",
    "menor_igual",
    "vacio",
    "no_vacio",
}


class _ErrorCondicion(Exception):
    """La fila no se puede juzgar: valor que no encaja con el tipo."""

    def __init__(self, columna: str, motivo: str) -> None:
        super().__init__(motivo)
        self.columna = columna
        self.motivo = motivo


def _validar_condicion(tabla: Tabla, cruda: object, papel: str = "condición") -> dict:
    """Condición de filtrar/regla validada contra la tabla.

    Args:
        tabla: tabla de entrada.
        cruda: ``{"columna", "operador", "valor", "comparar_con",
            "columna_comparar"}``. ``comparar_con`` es ``valor`` (lo de
            siempre), ``columna`` (otra columna), ``hoy`` o ``vacio``.
        papel: cómo llamar a la condición en los errores.

    Returns:
        La condición normalizada, con el valor esperado ya convertido al
        tipo de la columna cuando se compara contra un valor escrito.

    Raises:
        ValueError: si la condición está incompleta o el valor escrito no
            encaja con el tipo de la columna, en lenguaje llano.
    """
    if not isinstance(cruda, dict):
        raise ValueError(f"Cada {papel} debe decir columna, condición y con qué comparar.")
    columna = _columna_existente(tabla, cruda.get("columna"), f"columna de la {papel}")
    operador = cruda.get("operador") or "igual"
    if operador not in _OPERADORES_CONDICION:
        raise ValueError(f"Elige una {papel} válida para «{columna.nombre}».")
    comparar_con = cruda.get("comparar_con") or "valor"
    if comparar_con not in ("valor", "columna", "hoy", "vacio"):
        raise ValueError(
            f"Elige con qué comparar «{columna.nombre}»: un valor escrito, "
            "otra columna, hoy o vacío."
        )
    condicion: dict = {
        "columna": columna,
        "operador": operador,
        "comparar_con": comparar_con,
        "valor": cruda.get("valor"),
        "columna_comparar": None,
        "esperado": None,
    }
    if operador in ("vacio", "no_vacio") or comparar_con == "vacio":
        return condicion
    if comparar_con == "columna":
        condicion["columna_comparar"] = _columna_existente(
            tabla, cruda.get("columna_comparar"), "columna con la que comparar"
        )
        return condicion
    if comparar_con == "hoy":
        if operador in ("contiene", "no_contiene", "empieza", "termina"):
            raise ValueError(
                f"«{columna.nombre}» no se puede buscar dentro de la fecha "
                "de hoy: compara si es antes, después o el mismo día."
            )
        return condicion
    valor_crudo = cruda.get("valor")
    if es_vacio(valor_crudo):
        raise ValueError(
            f"Escribe el valor con el que comparar «{columna.nombre}», "
            "o elige comparar contra otra columna, hoy o vacío."
        )
    if operador not in ("contiene", "no_contiene", "empieza", "termina"):
        try:
            condicion["esperado"] = _comparable(valor_crudo, columna.tipo)
        except ValueError as exc:
            raise ValueError(
                f"El valor «{valor_crudo}» no encaja con el tipo "
                f"«{nombre_visible_tipo(columna.tipo)}» de la columna «{columna.nombre}»."
            ) from exc
    return condicion


def _cumple_condicion(condicion: dict, fila: dict) -> bool:
    """Dice si una fila cumple una condición ya validada.

    Vacío nunca cumple salvo «está vacío» o comparar contra vacío con
    «es igual a»: en particular «es distinto de» excluye los vacíos, y
    dos vacíos no son iguales entre sí.

    Raises:
        _ErrorCondicion: si el valor de la fila (o el de la columna con
            la que se compara) no encaja con el tipo esperado: la fila va
            a la salida de error, no se inventa un resultado.
    """
    columna: Columna = condicion["columna"]
    operador = condicion["operador"]
    valor = fila.get(columna.nombre)
    if operador == "vacio":
        return es_vacio(valor)
    if operador == "no_vacio":
        return not es_vacio(valor)
    if condicion["comparar_con"] == "vacio":
        if operador == "igual":
            return es_vacio(valor)
        if operador == "distinto":
            return not es_vacio(valor)
        return False
    if es_vacio(valor):
        return False
    if not encaja(valor, columna.tipo):
        raise _ErrorCondicion(
            columna.nombre,
            f"«{columna.nombre}» vale «{valor}» y debería ser "
            f"{nombre_visible_tipo(columna.tipo)}: no se puede comparar.",
        )
    # El otro lado de la comparación, en crudo y ya comparable.
    if condicion["comparar_con"] == "columna":
        otra: Columna = condicion["columna_comparar"]
        otro_valor = fila.get(otra.nombre)
        if es_vacio(otro_valor):
            return False
        if operador in ("contiene", "no_contiene", "empieza", "termina"):
            buscado = str(otro_valor).strip().casefold()
            esperado = None
        else:
            try:
                esperado = _comparable(otro_valor, columna.tipo)
            except ValueError as exc:
                raise _ErrorCondicion(
                    otra.nombre,
                    f"«{otra.nombre}» vale «{otro_valor}» y no se puede "
                    f"comparar con «{columna.nombre}».",
                ) from exc
            buscado = ""
    elif condicion["comparar_con"] == "hoy":
        if operador in ("contiene", "no_contiene", "empieza", "termina"):
            raise _ErrorCondicion(
                columna.nombre,
                f"«{columna.nombre}» no se puede buscar dentro de la fecha de hoy.",
            )
        esperado = _hoy().isoformat()
        buscado = ""
        # Contra hoy se compara como fecha aunque la columna sea texto:
        # «05/02/2026» y «2026-02-05» son el mismo día.
        try:
            actual_hoy: object = _fecha_de_valor(valor).isoformat()
        except ValueError as exc:
            raise _ErrorCondicion(
                columna.nombre,
                f"«{columna.nombre}» vale «{valor}» y no es una fecha: "
                "no se puede comparar con hoy.",
            ) from exc
        return {
            "igual": actual_hoy == esperado,
            "distinto": actual_hoy != esperado,
            "mayor": actual_hoy > esperado,
            "menor": actual_hoy < esperado,
            "mayor_igual": actual_hoy >= esperado,
            "menor_igual": actual_hoy <= esperado,
        }[operador]
    else:
        esperado = condicion["esperado"]
        buscado = str(condicion["valor"]).strip().casefold()
    if operador in ("contiene", "no_contiene", "empieza", "termina"):
        texto = str(valor).casefold()
        return {
            "contiene": buscado in texto,
            "no_contiene": buscado not in texto,
            "empieza": texto.startswith(buscado),
            "termina": texto.endswith(buscado),
        }[operador]
    actual = _comparable(valor, columna.tipo)
    return {
        "igual": actual == esperado,
        "distinto": actual != esperado,
        "mayor": actual > esperado,  # type: ignore[operator]
        "menor": actual < esperado,  # type: ignore[operator]
        "mayor_igual": actual >= esperado,  # type: ignore[operator]
        "menor_igual": actual <= esperado,  # type: ignore[operator]
    }[operador]


def _filtrar(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Filtrar filas»: una condición de siempre o varias con y/o.

    Sin ``condiciones`` el comportamiento es exactamente el de antes
    (``columna``/``operador``/``valor``). Con ``condiciones`` manda la
    lista y ``conjuncion`` dice si deben cumplirse todas o alguna.
    """
    tabla = entradas[0]
    crudas = parametros.get("condiciones")
    if isinstance(crudas, list | tuple) and crudas:
        condiciones = [_validar_condicion(tabla, cruda) for cruda in crudas]
        conjuncion = parametros.get("conjuncion") or "todas"
        if conjuncion not in ("todas", "alguna"):
            raise ValueError("Elige si deben cumplirse todas las condiciones o alguna.")
    elif crudas is not None and not isinstance(crudas, list | tuple):
        raise ValueError("Las condiciones deben ser una lista de condiciones.")
    else:
        condiciones = [_validar_condicion(tabla, parametros)]
        conjuncion = "todas"
    filas: list[dict] = []
    errores: list[FilaError] = []
    descartadas = 0
    for fila in tabla.filas:
        try:
            resultados = [_cumple_condicion(condicion, fila) for condicion in condiciones]
        except _ErrorCondicion as exc:
            errores.append(FilaError(fila, (exc.columna,), exc.motivo))
            continue
        cumple = all(resultados) if conjuncion == "todas" else any(resultados)
        if cumple:
            filas.append(fila)
        else:
            descartadas += 1
    avisos = (f"El filtro ha dejado fuera {descartadas} filas.",) if descartadas else ()
    return particionar(
        tabla.con_filas(filas),
        errores_previos=tuple(errores),
        avisos=avisos,
        descartadas=descartadas,
    )


def _extraer_parte_fecha(parametros: dict, entradas: list[Tabla], parte: str) -> ResultadoAccion:
    def extraer(valor: Valor) -> int:
        convertido = convertir(valor, "fecha")
        assert isinstance(convertido, str)
        anio, mes, dia = (int(trozo) for trozo in convertido.split("-"))
        return {"anno": anio, "mes": mes, "dia": dia}[parte]

    return _transformar_columna(parametros, entradas, extraer, tipo_resultado="entero")


def _numero_parametro(parametros: dict, clave: str, por_defecto: int) -> int:
    """Entero de un parámetro numérico, con error llano si no encaja."""
    crudo = parametros.get(clave, por_defecto)
    try:
        numero = convertir(crudo, "entero")
    except ValueError as exc:
        raise ValueError(f"«{clave}» debe ser un número entero.") from exc
    assert isinstance(numero, int)
    return numero


def _redondear(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    decimales = _numero_parametro(parametros, "decimales", 2)
    if decimales < 0 or decimales > 10:
        raise ValueError("Los decimales deben estar entre 0 y 10.")

    def redondear(valor: Valor) -> int | float:
        numero = convertir(valor, "numero")
        assert isinstance(numero, int | float)
        # Redondeo comercial, como en el reparto: la mitad sube
        # (2,675 con 2 decimales es 2,68 y 2,5 sin decimales es 3),
        # no el redondeo bancario de round() sobre el binario.
        if isinstance(numero, int):
            return numero
        cantidad = Decimal(str(numero))
        with localcontext() as contexto:
            contexto.prec = (
                max(28, len(cantidad.as_tuple().digits), cantidad.adjusted() + 1) + decimales + 2
            )
            redondeado = cantidad.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
        return _normalizar_numero(float(redondeado))

    return _transformar_columnas(
        _columnas_objetivo(entradas[0], parametros),
        entradas,
        redondear,
        tipo_resultado="numero",
    )


def _absoluto(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    def absoluto(valor: Valor) -> int | float:
        numero = convertir(valor, "numero")
        assert isinstance(numero, int | float)
        return _normalizar_numero(abs(numero))

    return _transformar_columna(parametros, entradas, absoluto, tipo_resultado="numero")


def _invertir(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    def invertir(valor: Valor) -> bool:
        convertido = convertir(valor, "si_no")
        assert isinstance(convertido, bool)
        return not convertido

    return _transformar_columna(parametros, entradas, invertir, tipo_resultado="si_no")


def _nombre_nueva_columna(tabla: Tabla, crudo: object, papel: str) -> str:
    """Nombre válido y libre para una columna nueva."""
    if not isinstance(crudo, str) or not crudo.strip():
        raise ValueError(f"Pon un nombre a la {papel}.")
    nombre = crudo.strip()
    if tabla.columna(nombre) is not None:
        raise ValueError(f"Ya hay una columna llamada «{nombre}». Elige otro nombre.")
    return nombre


def _dividir_columna(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"))
    separador = parametros.get("separador")
    if separador is None:
        separador = " "
    if not isinstance(separador, str) or separador == "":
        raise ValueError("Escribe el separador por el que partir la columna.")
    primera = _nombre_nueva_columna(
        tabla, parametros.get("nueva_columna_1"), "primera columna nueva"
    )
    segunda = _nombre_nueva_columna(
        tabla, parametros.get("nueva_columna_2"), "segunda columna nueva"
    )
    if primera == segunda:
        raise ValueError("Las dos columnas nuevas deben llamarse distinto.")
    columnas = tabla.columnas + (Columna(primera, "texto"), Columna(segunda, "texto"))
    filas = []
    for fila in tabla.filas:
        nueva = dict(fila)
        valor = fila.get(columna.nombre)
        if es_vacio(valor):
            nueva[primera] = None
            nueva[segunda] = None
        else:
            texto = str(valor)
            if separador in texto:
                parte1, parte2 = texto.split(separador, 1)
            else:
                parte1, parte2 = texto, None
            nueva[primera] = parte1
            nueva[segunda] = parte2
        filas.append(nueva)
    return particionar(Tabla(columnas, filas))


def _unir_columnas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nombres = _lista_columnas(tabla, parametros.get("columnas"), "columnas a unir")
    if len(nombres) < 2:
        raise ValueError("Elige al menos dos columnas para unir.")
    separador = parametros.get("separador")
    if separador is None:
        separador = " "
    if not isinstance(separador, str):
        raise ValueError("El separador debe ser texto.")
    ignorar_vacios = _es_si(parametros.get("ignorar_vacios"), "ignorar las celdas vacías")
    nueva_nombre = _nombre_nueva_columna(tabla, parametros.get("nueva_columna"), "columna nueva")
    columnas = tabla.columnas + (Columna(nueva_nombre, "texto"),)

    def parte_en_llano(nombre: str, fila: dict) -> str:
        valor = fila.get(nombre)
        if es_vacio(valor):
            return ""
        columna = tabla.columna(nombre)
        if columna is not None and columna.tipo == "duracion":
            try:
                minutos = convertir(valor, "duracion")
            except ValueError:
                return str(valor)
            assert isinstance(minutos, int | float)
            return formatear_duracion(minutos)
        # Como se lee en la tabla: «sí», no «True»; 45, no «45.0».
        texto = convertir(valor, "texto")
        return "" if texto is None else str(texto)

    filas = []
    for fila in tabla.filas:
        nueva = dict(fila)
        partes = [parte_en_llano(nombre, fila) for nombre in nombres]
        if ignorar_vacios:
            partes = [parte for parte in partes if parte != ""]
        nueva[nueva_nombre] = separador.join(partes) if any(partes) else None
        filas.append(nueva)
    return particionar(Tabla(columnas, filas))


def _columna_por_ejemplos(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nueva_nombre = _nombre_nueva_columna(tabla, parametros.get("nueva_columna"), "columna nueva")
    ejemplos = parametros.get("ejemplos") or []
    if not isinstance(ejemplos, list | tuple) or not ejemplos:
        raise ValueError("Escribe 2 o 3 ejemplos de cómo quieres la columna nueva.")
    deduccion = deducir_desde_ejemplos(tabla.nombres(), list(tabla.filas), list(ejemplos))
    if deduccion is None:
        raise ValueError(
            "Con esos ejemplos no he podido deducir la transformación: prueba con "
            "otros ejemplos, por ejemplo escribiendo el valor completo de otra columna."
        )
    tipo = "entero" if deduccion["accion"] in ("anno", "mes", "dia") else "texto"
    columnas = tabla.columnas + (Columna(nueva_nombre, tipo),)
    filas = []
    for fila in tabla.filas:
        nueva = dict(fila)
        nueva[nueva_nombre] = aplicar_deduccion(deduccion, fila)
        filas.append(nueva)
    avisos = (f"Columna deducida de los ejemplos: {deduccion['descripcion']}.",)
    return particionar(Tabla(columnas, filas), avisos=avisos)


# --- Nodos nuevos del rediseño (fase 6) ---

_LETRAS_DNI = "TRWAGMYFPDXBNJZSQVHLCKE"


def _es_cif(texto: str) -> bool:
    """CIF válido: letra de entidad, 7 cifras y carácter de control."""
    limpio = re.sub(r"[\s-]", "", texto).upper()
    if re.fullmatch(r"[ABCDEFGHJKLMNPQRSUVW]\d{7}[0-9A-Z]", limpio):
        digitos = limpio[1:8]
        suma = sum(int(digitos[i]) for i in (1, 3, 5))
        for i in (0, 2, 4, 6):
            doble = int(digitos[i]) * 2
            suma += doble // 10 + doble % 10
        control = (10 - suma % 10) % 10
        letra_control = "JABCDEFGHI"[control]
        inicial = limpio[0]
        if inicial in "KPQRSW":
            return limpio[8] == letra_control
        if inicial in "ABEH":
            return limpio[8] == str(control)
        return limpio[8] in (str(control), letra_control)
    return False


def _es_nif(texto: str) -> bool:
    """NIF válido: DNI (8 cifras y letra) o de empresa (el CIF)."""
    limpio = re.sub(r"[\s-]", "", texto).upper()
    if re.fullmatch(r"\d{8}[A-Z]", limpio):
        return limpio[8] == _LETRAS_DNI[int(limpio[:8]) % 23]
    return _es_cif(texto)


def _es_nie(texto: str) -> bool:
    """NIE válido: X, Y o Z, 7 cifras y la letra de control."""
    limpio = re.sub(r"[\s-]", "", texto).upper()
    if not re.fullmatch(r"[XYZ]\d{7}[A-Z]", limpio):
        return False
    numero = int(str("XYZ".index(limpio[0])) + limpio[1:8])
    return limpio[8] == _LETRAS_DNI[numero % 23]


def _es_iban(texto: str) -> bool:
    """IBAN válido por su dígito de control (módulo 97); el español, 24 caracteres."""
    limpio = re.sub(r"\s", "", texto).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", limpio):
        return False
    if limpio.startswith("ES") and len(limpio) != 24:
        return False
    reordenado = limpio[4:] + limpio[:4]
    numero = "".join(str(int(c, 36)) if c.isalpha() else c for c in reordenado)
    return int(numero) % 97 == 1


def _es_telefono(texto: str) -> bool:
    """Teléfono español: 9 cifras empezando por 6, 7, 8 o 9, con +34 opcional."""
    limpio = re.sub(r"[\s.-]", "", texto)
    if limpio.startswith("+34"):
        limpio = limpio[3:]
    elif limpio.startswith("0034"):
        limpio = limpio[4:]
    return re.fullmatch(r"[6789]\d{8}", limpio) is not None


def _es_codigo_postal(texto: str) -> bool:
    """Código postal español: 5 cifras con provincia del 01 al 52."""
    limpio = texto.strip()
    return re.fullmatch(r"\d{5}", limpio) is not None and 1 <= int(limpio[:2]) <= 52


def _es_matricula(texto: str) -> bool:
    """Matrícula española actual: 4 cifras y 3 letras sin vocales ni Ñ/Q."""
    limpio = re.sub(r"[\s-]", "", texto).upper()
    return re.fullmatch(r"\d{4}[BCDFGHJKLMNPRSTVWXYZ]{3}", limpio) is not None


def _es_ean13(texto: str) -> bool:
    """Código de barras EAN-13 con su dígito de control."""
    limpio = re.sub(r"\s", "", texto)
    if not re.fullmatch(r"\d{13}", limpio):
        return False
    suma = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(limpio[:12]))
    return (10 - suma % 10) % 10 == int(limpio[12])


def _es_isbn13(texto: str) -> bool:
    """ISBN-13 (prefijo 978/979) con su dígito de control."""
    limpio = re.sub(r"[\s-]", "", texto)
    return limpio[:3] in ("978", "979") and _es_ean13(limpio)


def _es_uuid(texto: str) -> bool:
    """Identificador UUID en su forma habitual con guiones."""
    return (
        re.fullmatch(
            r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
            texto.strip(),
        )
        is not None
    )


def _es_ip(texto: str) -> bool:
    """Dirección IP (IPv4 o IPv6) bien formada."""
    import ipaddress

    try:
        ipaddress.ip_address(texto.strip())
    except ValueError:
        return False
    return True


def _es_url(texto: str) -> bool:
    """Dirección web http/https bien formada."""
    return re.fullmatch(r"https?://[^\s/$.?#][^\s]*", texto.strip(), re.I) is not None


def _es_dni(texto: str) -> bool:
    """DNI: 8 cifras y su letra de control, como 12345678Z."""
    limpio = re.sub(r"[\s-]", "", texto).upper()
    return (
        re.fullmatch(r"\d{8}[A-Z]", limpio) is not None
        and limpio[8] == _LETRAS_DNI[int(limpio[:8]) % 23]
    )


def _es_tipo(tipo: str):
    """Validador de tipo: el valor encaja con el tipo elegido."""

    def validar(texto: str) -> bool:
        return encaja(texto.strip(), tipo)

    return validar


_COMPROBACIONES = {
    "texto": ("un texto", _es_tipo("texto")),
    "entero": ("un entero, como 1234", _es_tipo("entero")),
    "numero": ("un número, como 1.234,56", _es_tipo("numero")),
    "porcentaje": ("un porcentaje, como 12,5 %", _es_tipo("porcentaje")),
    "fecha": ("una fecha, como 31/12/2026", _es_tipo("fecha")),
    "fecha_hora": ("una fecha y hora, como 31/12/2026 09:30", _es_tipo("fecha_hora")),
    "hora": ("una hora, como 09:30", _es_tipo("hora")),
    "duracion": ("una duración, como 02:30", _es_tipo("duracion")),
    "si_no": ("un sí o un no", _es_tipo("si_no")),
    "dni": ("un DNI válido (8 cifras y letra, como 12345678Z)", _es_dni),
    "nif": ("un NIF válido", _es_nif),
    "nie": ("un NIE válido", _es_nie),
    "cif": ("un CIF válido", _es_cif),
    "iban": ("un IBAN válido", _es_iban),
    "correo": (
        "un correo válido (nombre@dominio.es)",
        lambda texto: es_correo_valido(texto.strip()),
    ),
    "telefono": (
        "un teléfono válido con prefijo de país, como +34 612 345 678",
        None,  # se resuelve abajo: _es_telefono_amplio nace después
    ),
    "telefono_es": (
        "un teléfono español válido (9 cifras desde 6, 7, 8 o 9, como 612 345 678)",
        _es_telefono,
    ),
    "codigo_postal": ("un código postal válido (5 cifras, como 41001)", _es_codigo_postal),
    "matricula": ("una matrícula válida (como 1234BCD)", _es_matricula),
    "ean13": ("un código de barras EAN-13 válido", _es_ean13),
    "isbn13": ("un ISBN-13 válido", _es_isbn13),
    "uuid": ("un UUID válido", _es_uuid),
    "url": ("una dirección web válida (https://ejemplo.es)", _es_url),
    "ip": ("una dirección IP válida (como 192.168.0.15)", _es_ip),
}


# Formatos exactos de «Comprobar datos»: cada uno vive en el cajón de
# su tipo, junto a la opción general de ese tipo (la general acepta
# varias formas; la exacta, solo la suya). Valor interno →
# (regla de formato, formato, descripción llana para motivos y avisos).
_FORMATOS_EXACTOS_DATOS = {
    "texto_mayusculas": (
        "formato_texto",
        "mayusculas",
        "un texto todo en mayúsculas, como «SEVILLA»",
    ),
    "texto_minusculas": (
        "formato_texto",
        "minusculas",
        "un texto todo en minúsculas, como «sevilla»",
    ),
    "texto_titulo": (
        "formato_texto",
        "titulo",
        "un texto con mayúscula inicial en cada palabra, como «Sevilla Norte»",
    ),
    "numero_es": (
        "formato_numero",
        "es",
        "un número español exacto, como 1.234,56",
    ),
    "numero_en": (
        "formato_numero",
        "en",
        "un número inglés exacto, como 1,234.56",
    ),
    "numero_porcentaje": (
        "formato_numero",
        "porcentaje",
        "un porcentaje exacto con signo %, como 28,5 %",
    ),
    "numero_moneda": (
        "formato_numero",
        "moneda",
        "una moneda exacta en euros, como 1.234,56 €",
    ),
    "fecha_dd_mm_aaaa": (
        "formato_fecha",
        "dd/mm/aaaa",
        "una fecha exacta día/mes/año, como 31/12/2026",
    ),
    "fecha_aaaa_mm_dd": (
        "formato_fecha",
        "aaaa-mm-dd",
        "una fecha exacta año-mes-día ISO, como 2026-12-31",
    ),
    "fecha_con_hora": (
        "formato_fecha",
        "con_hora",
        "una fecha y hora exacta día/mes/año, como 31/12/2026 09:30",
    ),
    "hora_hh_mm": (
        "formato_hora",
        "hh:mm",
        "una hora exacta con dos cifras, como 09:30",
    ),
    "hora_hh_mm_ss": (
        "formato_hora",
        "hh:mm:ss",
        "una hora exacta con segundos, como 09:30:05",
    ),
    "bool_si_no": (
        "formato_bool",
        "si_no",
        "un sí o un no exacto (solo esas dos palabras)",
    ),
    "bool_true_false": (
        "formato_bool",
        "true_false",
        "un true o un false exacto (solo esas dos palabras)",
    ),
    "bool_1_0": ("formato_bool", "1_0", "un 1 o un 0 exacto (solo esas dos cifras)"),
}

# Guardados con la antigua casilla «elegir formato concreto»: cada
# valor de «formato_elegido» pasa a su comprobación exacta, que juzga
# con la misma vara que juzgaba la casilla.
_MIGRACION_FORMATO_ELEGIDO = {
    "fecha_dd/mm/aaaa": "fecha_dd_mm_aaaa",
    "fecha_aaaa-mm-dd": "fecha_aaaa_mm_dd",
    "fecha_con_hora": "fecha_con_hora",
    "numero_es": "numero_es",
    "numero_en": "numero_en",
    "numero_porcentaje": "numero_porcentaje",
    "numero_moneda": "numero_moneda",
    "texto_mayusculas": "texto_mayusculas",
    "texto_minusculas": "texto_minusculas",
    "texto_titulo": "texto_titulo",
    "hora_hh:mm": "hora_hh_mm",
    "hora_hh:mm:ss": "hora_hh_mm_ss",
    "bool_si_no": "bool_si_no",
    "bool_true_false": "bool_true_false",
    "bool_1_0": "bool_1_0",
}


def _comprobaciones_datos_crudas(parametros: dict) -> list:
    """Lista de comprobaciones pedidas, migrando el guardado singular.

    Forma actual: ``comprobaciones=[{columna, comprobacion,
    patron_libre, nueva_columna}, …]``. Un proyecto guardado con una
    sola comprobación (``columna``/``comprobacion``/``patron_libre``/
    ``formato_elegido``/``nueva_columna``) se lee como una lista de
    una, con la antigua casilla de formato concreto convertida a su
    comprobación exacta. Si vienen las dos formas, manda la lista.
    """
    crudas = parametros.get("comprobaciones")
    if crudas is not None:
        if not isinstance(crudas, list | tuple) or not crudas:
            raise ValueError(
                "Añade al menos una comprobación: elige una columna y qué debe ser cada valor."
            )
        return list(crudas)
    comprobacion = parametros.get("comprobacion") or "dni"
    patron = parametros.get("patron_libre") or ""
    if comprobacion == "formato_concreto":
        elegido = str(parametros.get("formato_elegido") or "fecha_dd/mm/aaaa")
        comprobacion = _MIGRACION_FORMATO_ELEGIDO.get(elegido, "")
        if not comprobacion:
            raise ValueError(
                f"El formato concreto guardado «{elegido}» ya no existe: "
                "abre el paso y elige el formato exacto en su tipo."
            )
    return [
        {
            "columna": parametros.get("columna"),
            "comprobacion": comprobacion,
            "patron_libre": patron,
            "nueva_columna": parametros.get("nueva_columna") or "",
        }
    ]


def _preparar_comprobacion_datos(tabla: Tabla, cruda: object, indice: int) -> dict:
    """Una comprobación validada y lista para juzgar, o error llano."""
    papel = f"comprobación {indice + 1}"
    if not isinstance(cruda, dict):
        raise ValueError(
            f"La {papel} debe decir su columna y qué comprobar; ábrela en el paso y complétala."
        )
    columna = _columna_existente(tabla, cruda.get("columna"), f"columna de la {papel}")
    comprobacion = cruda.get("comprobacion") or "dni"
    if comprobacion == "formato_concreto":
        # Lista escrita a mano con la antigua casilla: se migra igual
        # que el guardado singular.
        elegido = str(cruda.get("formato_elegido") or "fecha_dd/mm/aaaa")
        comprobacion = _MIGRACION_FORMATO_ELEGIDO.get(elegido, "")
        if not comprobacion:
            raise ValueError(
                f"En la {papel} el formato concreto «{elegido}» ya no "
                "existe: elige el formato exacto en su tipo."
            )
    patron = cruda.get("patron_libre") or ""
    if comprobacion == "formato_libre":
        if not isinstance(patron, str) or not patron.strip():
            raise ValueError(
                f"En la {papel} («{columna.nombre}») escribe el patrón "
                "de tu formato libre como expresión regular, por "
                "ejemplo \\d{5} para cinco cifras. La guía completa "
                "está en Ajustes y ayuda."
            )
        patron = patron.strip()
        if len(patron) > 200:
            raise ValueError(
                f"El patrón de la {papel} («{columna.nombre}») es "
                "demasiado largo: déjalo en 200 caracteres o menos."
            )
        if _patron_peligroso(patron):
            raise ValueError(
                f"El patrón de la {papel} («{columna.nombre}») puede "
                "tardar demasiado con algunos valores (repeticiones "
                "dentro de repeticiones o seguidas que pueden "
                "repartirse los mismos caracteres). Simplifícalo, por "
                "ejemplo «\\d{5}» para cinco cifras."
            )
        try:
            compilado = re.compile(patron)
        except re.error:
            # Sin el mensaje técnico de Python (en inglés): todo en
            # llano, con qué revisar y remisión a la guía.
            raise ValueError(
                f"El patrón «{patron}» de la {papel} («{columna.nombre}») "
                "no se entiende como expresión regular: revisa que los "
                "corchetes [ ], las llaves { } y los paréntesis ( ) "
                "estén cerrados y que cada símbolo vaya en su sitio. "
                "Escríbelo como patrón completo del valor, por ejemplo "
                "\\d{5} para cinco cifras; en Ajustes y ayuda, «Cómo se "
                "anota un formato libre», tienes la guía completa."
            ) from None
        descripcion = f"el formato libre «{patron}»"

        def es_valido(texto: str) -> bool:
            return compilado.fullmatch(texto.strip()) is not None
    elif comprobacion in _FORMATOS_EXACTOS_DATOS:
        regla, formato, descripcion = _FORMATOS_EXACTOS_DATOS[comprobacion]
        regla_falsa = {"columna": columna, "regla": regla, "formato": formato}

        def es_valido(texto: str) -> bool:
            return _incumple_calidad(regla_falsa, texto) is None
    elif comprobacion in _COMPROBACIONES:
        descripcion, es_valido = _COMPROBACIONES[comprobacion]
        if es_valido is None:  # teléfono con prefijo de país
            es_valido = _es_telefono_amplio
    else:
        raise ValueError(
            f"Elige qué comprobar en la {papel} («{columna.nombre}»): "
            "un tipo (texto, entero, número, fecha, hora o sí/no), un "
            "formato exacto de ese tipo, un documento o formato (DNI, "
            "NIF, NIE, CIF, IBAN, correo, teléfono, teléfono español, "
            "código postal, matrícula, EAN-13, ISBN-13, UUID, "
            "dirección web o IP) o tu formato libre."
        )
    return {
        "columna": columna,
        "comprobacion": comprobacion,
        "patron_libre": patron if comprobacion == "formato_libre" else "",
        "descripcion": descripcion,
        "es_valido": es_valido,
        "nueva_columna": cruda.get("nueva_columna") or "",
    }


def _comprobar_datos(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Comprobar datos»: una o más comprobaciones, nunca borra.

    Cada comprobación juzga su columna: al marcar, cada una deja su
    columna de marca (sí/no, vacía si la celda estaba vacía); al
    mandar a error, la fila apartada lleva el motivo de cada
    comprobación que no pasa. Una celda vacía no es un error en
    ninguna comprobación. Los avisos dan, por comprobación, cuántos
    valores valen, cuántos no y cuántos están vacíos, sobre el total
    de filas que llegan: las tres cifras suman ese total.
    """
    tabla = entradas[0]
    modo = parametros.get("modo") or "marcar"
    if modo not in ("marcar", "error"):
        raise ValueError(
            "Elige qué hacer con los que no valen: marcarlos en una "
            "columna nueva por comprobación o mandarlos a la salida "
            "de error."
        )
    crudas = _comprobaciones_datos_crudas(parametros)
    preparadas = [
        _preparar_comprobacion_datos(tabla, cruda, indice) for indice, cruda in enumerate(crudas)
    ]
    vistas: set[tuple] = set()
    for indice, preparada in enumerate(preparadas):
        clave = (
            preparada["columna"].nombre,
            preparada["comprobacion"],
            preparada["patron_libre"],
        )
        if clave in vistas:
            raise ValueError(
                f"La comprobación {indice + 1} repite otra igual sobre "
                f"«{preparada['columna'].nombre}»: quita la repetida."
            )
        vistas.add(clave)
    columnas = tabla.columnas
    if modo == "marcar":
        # Nombre global antiguo: solo tiene sentido con una sola
        # comprobación; con varias, cada una lleva el suyo.
        global_marca = parametros.get("nueva_columna")
        if (
            isinstance(global_marca, str)
            and global_marca.strip()
            and len(preparadas) > 1
            and "comprobaciones" in parametros
        ):
            raise ValueError(
                "Con varias comprobaciones pon el nombre de la columna "
                "de marca en cada comprobación, no uno solo para todas."
            )
        ocupados = set(tabla.nombres())
        nuevas: list[Columna] = []
        for preparada in preparadas:
            pedida = preparada["nueva_columna"]
            if not (isinstance(pedida, str) and pedida.strip()):
                pedida = global_marca if len(preparadas) == 1 else ""
            if isinstance(pedida, str) and pedida.strip():
                nombre_marca = _nombre_nueva_columna(tabla, pedida.strip(), "columna de marca")
                if nombre_marca in ocupados:
                    raise ValueError(
                        f"Dos comprobaciones piden la misma columna de "
                        f"marca «{nombre_marca}»: ponle un nombre "
                        "distinto a cada una."
                    )
            else:
                base = f"{preparada['columna'].nombre} es válido"
                nombre_marca = _nombre_nueva_columna(tabla, base, "columna de marca")
                contador = 2
                while nombre_marca in ocupados:
                    nombre_marca = f"{base} ({contador})"
                    contador += 1
            ocupados.add(nombre_marca)
            preparada["nombre_marca"] = nombre_marca
            nuevas.append(Columna(nombre_marca, "si_no"))
        columnas = tabla.columnas + tuple(nuevas)
    cuentas = [{"buenos": 0, "malos": 0, "vacios": 0} for _ in preparadas]
    filas: list[dict] = []
    errores: list[FilaError] = []
    for fila in tabla.filas:
        nueva = dict(fila)
        motivos: list[str] = []
        malas: list[str] = []
        for preparada, cuenta in zip(preparadas, cuentas, strict=True):
            columna = preparada["columna"]
            valor = fila.get(columna.nombre)
            if es_vacio(valor):
                cuenta["vacios"] += 1
                if modo == "marcar":
                    nueva[preparada["nombre_marca"]] = None
            elif preparada["es_valido"](str(valor)):
                cuenta["buenos"] += 1
                if modo == "marcar":
                    nueva[preparada["nombre_marca"]] = True
            else:
                cuenta["malos"] += 1
                if modo == "marcar":
                    nueva[preparada["nombre_marca"]] = False
                else:
                    motivos.append(
                        f"«{columna.nombre}» vale «{valor}» y no es {preparada['descripcion']}."
                    )
                    if columna.nombre not in malas:
                        malas.append(columna.nombre)
        if motivos:
            errores.append(FilaError(nueva, tuple(malas), " ".join(motivos)))
        else:
            filas.append(nueva)
    total = len(tabla.filas)
    avisos: list[str] = []
    for indice, (preparada, cuenta) in enumerate(zip(preparadas, cuentas, strict=True)):
        if not cuenta["malos"] and not cuenta["vacios"]:
            continue
        avisos.append(
            f"Comprobación {indice + 1}, «{preparada['columna'].nombre}» "
            f"como {preparada['descripcion']}: de {total} "
            f"{'fila' if total == 1 else 'filas'}, {cuenta['buenos']} "
            f"{'vale' if cuenta['buenos'] == 1 else 'valen'}, "
            f"{cuenta['malos']} no "
            f"{'vale' if cuenta['malos'] == 1 else 'valen'} y "
            f"{cuenta['vacios']} "
            f"{'está vacía' if cuenta['vacios'] == 1 else 'están vacías'} "
            "(las vacías no cuentan como error)."
        )
    if modo == "error" and errores:
        avisos.append(
            f"{len(errores)} de {total} "
            f"{'fila' if total == 1 else 'filas'} "
            f"{'ha ido' if len(errores) == 1 else 'han ido'} "
            "a la salida de error por estas comprobaciones."
        )
    # Las columnas comprobadas no apartan la fila por su tipo: ya las
    # ha juzgado esta acción (marcar un correo malo no es mandarlo a
    # error por la puerta de atrás).
    return particionar(
        Tabla(columnas, filas),
        errores_previos=tuple(errores),
        avisos=tuple(avisos),
        excluir_columnas=tuple(dict.fromkeys(p["columna"].nombre for p in preparadas)),
    )


def _es_telefono_amplio(texto: str) -> bool:
    """Teléfono español o internacional con prefijo de país.

    Sin prefijo manda la regla española (9 cifras
    empezando por 6, 7, 8 o 9). Con «+» o «00» se acepta la forma
    internacional habitual: prefijo de país y número, de 7 a 15 cifras
    en total y sin empezar por cero. Es una comprobación de forma, no
    de que el número exista.
    """
    limpio = re.sub(r"[\s.()-]", "", texto.strip())
    if limpio.startswith("+"):
        return re.fullmatch(r"\+[1-9]\d{6,14}", limpio) is not None
    if limpio.startswith("00"):
        return re.fullmatch(r"00[1-9]\d{6,14}", limpio) is not None
    return _es_telefono(texto)


# Formatos de «Comprobar calidad»: etiqueta llana y comprobación real.
_FORMATOS_CALIDAD = {
    "dni": ("un DNI válido (8 cifras y letra, como 12345678Z)", _es_dni),
    "nif": ("un NIF válido", _es_nif),
    "nie": ("un NIE válido", _es_nie),
    "cif": ("un CIF válido", _es_cif),
    "iban": ("un IBAN válido", _es_iban),
    "correo": ("un correo válido", lambda texto: es_correo_valido(texto.strip())),
    "telefono": ("un teléfono válido con prefijo, como +34 612 345 678", _es_telefono_amplio),
    "telefono_es": ("un teléfono español válido, como 612 345 678", _es_telefono),
    "codigo_postal": ("un código postal válido", _es_codigo_postal),
    "matricula": ("una matrícula válida", _es_matricula),
    "ean13": ("un código de barras EAN-13 válido", _es_ean13),
    "isbn13": ("un ISBN-13 válido", _es_isbn13),
    "uuid": ("un UUID válido", _es_uuid),
    "url": ("una dirección web válida", _es_url),
    "ip": ("una dirección IP válida", _es_ip),
}

# Reglas por tipo/naturaleza (estilo Data Validator): el editor ofrece
# solo las que encajan con el tipo de la columna elegida, y aquí se
# comprueban de verdad. «valor» guarda el formato elegido en las
# reglas de formato y el mínimo en longitud; «valor2», el máximo.
_REGLAS_CALIDAD = (
    "obligatorio",
    "rango",
    "lista",
    "patron",
    "longitud",
    "decimales",
    "unico",
    "positivo",
    "no_negativo",
    "distinto_cero",
    "comparar_columna",
    "obligatorio_si",
)
# Reglas de la antigua fusión: ya no se aceptan en calidad; el tipo,
# el formato y los documentos viven en «Comprobar datos».
_REGLAS_FUSIONADAS = (
    "tipo_correcto",
    "formato_fecha",
    "formato_numero",
    "formato_texto",
    "formato_bool",
    "formato_hora",
    *_FORMATOS_CALIDAD,
)

_FORMATOS_FECHA = {
    "dd/mm/aaaa": ("%d/%m/%Y", "día/mes/año, como 31/12/2026"),
    "dd-mm-aaaa": ("%d-%m-%Y", "día-mes-año, como 31-12-2026"),
    "aaaa-mm-dd": ("%Y-%m-%d", "año-mes-día, como 2026-12-31"),
    "dd.mm.aaaa": ("%d.%m.%Y", "día.mes.año, como 31.12.2026"),
    "dd/mm/aa": ("%d/%m/%y", "día/mes/año corto, como 31/12/26"),
    "con_hora": ("%d/%m/%Y %H:%M", "fecha y hora, como 31/12/2026 09:30"),
    "iso_hora": ("%Y-%m-%dT%H:%M:%S", "fecha y hora ISO, como 2026-12-31T09:30:00"),
}
_FORMATOS_NUMERO = {
    "es": "español, como 1.234,56",
    "en": "inglés, como 1,234.56",
    "entero": "sin decimales, como 1234",
    "porcentaje": "con signo %, como 28,5 %",
    "moneda": "con euro, como 1.234,56 €",
}
_FORMATOS_TEXTO = {
    "mayusculas": "todo en mayúsculas",
    "minusculas": "todo en minúsculas",
    "titulo": "cada palabra con mayúscula inicial",
    "sin_espacios_extremos": "sin espacios al principio ni al final",
    "solo_letras": "solo letras y espacios",
    "alfanumerico": "solo letras, cifras y espacios",
}
_FORMATOS_HORA = {
    "hh:mm": "hora con dos cifras, como 09:30",
    "h:mm": "hora como 9:30",
    "hh:mm:ss": "hora con segundos, como 09:30:05",
}
_FORMATOS_BOOL = {
    "si_no": "sí o no",
    "true_false": "true o false",
    "1_0": "1 o 0",
    "s_n": "S o N",
}


def _valor_rango(columna: Columna, crudo: object, papel: str) -> object:
    """Límite de rango convertido al tipo de la columna, o error llano."""
    if crudo is None or (isinstance(crudo, str) and not crudo.strip()):
        return None
    try:
        convertido = convertir(crudo, columna.tipo)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        raise ValueError(
            f"El {papel} del rango de «{columna.nombre}» no es "
            f"{nombre_visible_tipo(columna.tipo)}: escribe un valor de ese tipo."
        ) from None
    if isinstance(convertido, int | float) and not isinstance(convertido, bool):
        return Decimal(str(convertido))
    return convertido


def _comparable_rango(columna: Columna, valor: object) -> object:
    """Valor de la fila comparable con los límites, o ``None`` si no encaja."""
    try:
        convertido = convertir(valor, columna.tipo)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        return None
    if isinstance(convertido, int | float) and not isinstance(convertido, bool):
        return Decimal(str(convertido))
    return convertido


# Descriptor de un átomo de un carácter para el análisis ReDoS:
# (negado, rangos, categorías, ignorar_caso, solo_ascii). «negado» es
# [^...], [^a] o el punto sin DOTALL (todo menos el salto de línea).
_Descriptor = tuple[bool, tuple, tuple, bool, bool]

# Representantes de cada combinación de propiedades que distingue
# ``re`` (cifra/palabra/espacio/salto, ASCII o no): con ellos se decide
# si dos categorías se solapan y si una cubre a otra.
_REPRESENTANTES = tuple(ord(caracter) for caracter in "05aAzZ_éÉ \t\n\r\xa0!€٥")


def _categoria_coincide(nombre: str, codigo: int, solo_ascii: bool) -> bool:
    """Si un carácter cae en una categoría de ``re`` (``\\d``, ``\\W``…)."""
    negada = nombre.startswith("NOT_")
    base = nombre[4:] if negada else nombre
    caracter = chr(codigo)
    if base == "DIGIT":
        dentro = 48 <= codigo <= 57 if solo_ascii else caracter.isdecimal()
    elif base == "WORD":
        dentro = (
            codigo < 128 and (caracter.isalnum() or caracter == "_")
            if solo_ascii
            else caracter == "_" or caracter.isalnum()
        )
    elif base == "SPACE":
        dentro = caracter in " \t\n\r\f\v" if solo_ascii else caracter.isspace()
    else:  # LINEBREAK
        dentro = codigo == 10
    return not dentro if negada else dentro


# Equivalencias especiales de IGNORECASE que lower/upper no dan.
_VARIANTES_CASO = {
    0x130: (0x69, 0x49, 0x131),
    0x131: (0x69, 0x49, 0x130),
    0x69: (0x130, 0x131),
    0x49: (0x130, 0x131),
    0x17F: (0x73, 0x53),
    0x73: (0x17F,),
    0x53: (0x17F,),
    0x212A: (0x6B, 0x4B),
    0x6B: (0x212A,),
    0x4B: (0x212A,),
}


def _descriptor_coincide(descriptor: _Descriptor, codigo: int) -> bool:
    """Si el átomo descrito acepta ese carácter."""
    negado, rangos, categorias, ignorar_caso, solo_ascii = descriptor
    variantes = {codigo}
    if ignorar_caso:
        caracter = chr(codigo)
        for variante in (caracter.lower(), caracter.upper(), caracter.casefold()):
            if len(variante) == 1:
                variantes.add(ord(variante))
        variantes.update(_VARIANTES_CASO.get(codigo, ()))
    dentro = any(
        any(inicio <= variante <= fin for inicio, fin in rangos)
        or any(_categoria_coincide(nombre, variante, solo_ascii) for nombre in categorias)
        for variante in variantes
    )
    return not dentro if negado else dentro


def _solapan_descriptores(uno: _Descriptor, otro: _Descriptor) -> bool:
    """Si dos átomos de un carácter pueden aceptar el mismo carácter.

    Ante la duda se dice que sí (se rechaza el patrón): solo se afirma
    que no se solapan cuando queda demostrado, para no romper patrones
    legítimos como ``[A-Z]+[a-z]+``, ``\\w+\\s+`` o ``[^a]+a+``.
    """
    candidatos = set(_REPRESENTANTES)
    for descriptor in (uno, otro):
        for inicio, fin in descriptor[1]:
            for codigo in (inicio - 1, inicio, inicio + 1, fin - 1, fin, fin + 1):
                if 0 <= codigo <= 0x10FFFF:
                    candidatos.add(codigo)
            # Fronteras ASCII dentro del rango (cifras, letras, espacio).
            for codigo in (9, 10, 32, 48, 57, 65, 90, 95, 97, 122):
                if inicio <= codigo <= fin:
                    candidatos.add(codigo)
    if any(
        _descriptor_coincide(uno, codigo) and _descriptor_coincide(otro, codigo)
        for codigo in candidatos
    ):
        return True
    # Sin candidato común: demostrar que no puede haberlo.
    if not uno[0] and not otro[0]:
        # Se recorren los rangos de cada uno contra el otro (las
        # categorías entre sí ya las decidieron los representantes).
        # Un rango enorme no se recorre entero: ante la duda, solapan.
        recorridos = 0
        for descriptor, contrario in ((uno, otro), (otro, uno)):
            for inicio, fin in descriptor[1]:
                recorridos += fin - inicio + 1
                if recorridos > 60_000:
                    return True
                if any(
                    _descriptor_coincide(contrario, codigo) for codigo in range(inicio, fin + 1)
                ):
                    return True
        return False
    if uno[0] and otro[0]:
        # [^A] y [^B] solo son disjuntos si A ∪ B es todo carácter.
        # Las categorías se deciden con los representantes; los rangos
        # solo pueden tapar el hueco del salto de línea (un carácter).
        positivo_uno = (False, (), uno[2], uno[3], uno[4])
        positivo_otro = (False, (), otro[2], otro[3], otro[4])
        for codigo in _REPRESENTANTES:
            if _descriptor_coincide(positivo_uno, codigo) or _descriptor_coincide(
                positivo_otro, codigo
            ):
                continue
            if codigo == 10 and (
                _descriptor_coincide((False, uno[1], (), uno[3], uno[4]), codigo)
                or _descriptor_coincide((False, otro[1], (), otro[3], otro[4]), codigo)
            ):
                continue
            return True
        return False
    # Uno negado y otro no: disjuntos solo si el positivo entero cabe
    # en lo que el negado excluye.
    negado, positivo = (uno, otro) if uno[0] else (otro, uno)
    excluido = (False, negado[1], negado[2], negado[3], negado[4])
    recorridos = 0
    for inicio, fin in positivo[1]:
        if any(
            inicio_negado <= inicio and fin <= fin_negado for inicio_negado, fin_negado in negado[1]
        ):
            continue
        recorridos += fin - inicio + 1
        if recorridos > 60_000:
            return True
        if any(not _descriptor_coincide(excluido, codigo) for codigo in range(inicio, fin + 1)):
            return True
    solo_categorias = (False, (), negado[2], negado[3], negado[4])
    for nombre in positivo[2]:
        if positivo[4] and not nombre.startswith("NOT_"):
            # Categoría ASCII positiva: conjunto finito, se enumera.
            if any(
                _categoria_coincide(nombre, codigo, True)
                and not _descriptor_coincide(excluido, codigo)
                for codigo in range(128)
            ):
                return True
            continue
        # La categoría entera debe caber en las categorías excluidas
        # (los rangos finitos no tapan una categoría infinita).
        if any(
            _categoria_coincide(nombre, codigo, positivo[4])
            and not _descriptor_coincide(solo_categorias, codigo)
            for codigo in _REPRESENTANTES
        ):
            return True
    return False


def _nombre_op(op: object) -> str:
    return getattr(op, "name", "") or ""


def _descriptor_atomo(op: object, arg: object, flags: int) -> _Descriptor | None:
    """Descriptor de un átomo de un carácter, o None si no lo es."""
    ignorar_caso = bool(flags & re.IGNORECASE)
    solo_ascii = bool(flags & re.ASCII)
    nombre = _nombre_op(op)
    if nombre == "LITERAL":
        return (False, ((arg, arg),), (), ignorar_caso, solo_ascii)  # type: ignore[arg-type]
    if nombre == "NOT_LITERAL":
        return (True, ((arg, arg),), (), ignorar_caso, solo_ascii)  # type: ignore[arg-type]
    if nombre in ("ANY", "ANY_ALL"):
        if nombre == "ANY_ALL" or flags & re.DOTALL:
            return (True, (), (), ignorar_caso, solo_ascii)
        return (True, ((10, 10),), (), ignorar_caso, solo_ascii)
    if nombre == "IN":
        negado = False
        rangos: list[tuple[int, int]] = []
        categorias: list[str] = []
        for op_item, arg_item in arg:  # type: ignore[union-attr]
            item = _nombre_op(op_item)
            if item == "NEGATE":
                negado = True
            elif item == "LITERAL":
                rangos.append((arg_item, arg_item))
            elif item in ("RANGE", "RANGE_UNI_IGNORE"):
                rangos.append((arg_item[0], arg_item[1]))
            elif item == "CATEGORY":
                categoria = _nombre_op(arg_item).removeprefix("CATEGORY_")
                categoria = categoria.removeprefix("UNI_").removeprefix("LOC_")
                categorias.append(categoria)
            else:  # átomo que no se sabe describir: alfabeto universal
                return (True, (), (), ignorar_caso, solo_ascii)
        return (negado, tuple(rangos), tuple(categorias), ignorar_caso, solo_ascii)
    return None


def _flags_subpatron(flags: int, arg: tuple) -> int:
    return (flags | (arg[1] or 0)) & ~(arg[2] or 0)


def _puede_vacio(elementos: object, flags: int) -> bool:
    """Si la secuencia puede casar sin consumir ningún carácter."""
    return all(_elemento_puede_vacio(op, arg, flags) for op, arg in elementos)  # type: ignore[union-attr]


def _elemento_puede_vacio(op: object, arg: object, flags: int) -> bool:
    nombre = _nombre_op(op)
    if nombre in ("AT", "ASSERT", "ASSERT_NOT"):
        return True
    if nombre in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
        return arg[0] == 0 or _puede_vacio(arg[2], flags)  # type: ignore[index]
    if nombre == "SUBPATTERN":
        return _puede_vacio(arg[3], _flags_subpatron(flags, arg))  # type: ignore[index,arg-type]
    if nombre == "BRANCH":
        return any(_puede_vacio(alternativa, flags) for alternativa in arg[1])  # type: ignore[index]
    if nombre == "ATOMIC_GROUP":
        return _puede_vacio(arg, flags)
    return False


def _alfabetos_primero(elementos: object, flags: int) -> list:
    """Alfabetos del primer carácter que la secuencia puede consumir.

    ``None`` en la lista es alfabeto desconocido: se trata como si
    solapara con todo. Una secuencia que no consume nada da ``[None]``.
    """
    alfabetos: list = []
    for op, arg in elementos:  # type: ignore[union-attr]
        nombre = _nombre_op(op)
        descriptor = _descriptor_atomo(op, arg, flags)
        if descriptor is not None:
            alfabetos.append(descriptor)
        elif nombre in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            alfabetos.extend(_alfabetos_primero(arg[2], flags))  # type: ignore[index]
        elif nombre == "SUBPATTERN":
            alfabetos.extend(_alfabetos_primero(arg[3], _flags_subpatron(flags, arg)))  # type: ignore[index,arg-type]
        elif nombre == "BRANCH":
            for alternativa in arg[1]:  # type: ignore[index]
                alfabetos.extend(_alfabetos_primero(alternativa, flags))
        elif nombre == "ATOMIC_GROUP":
            alfabetos.extend(_alfabetos_primero(arg, flags))
        elif nombre in ("AT", "ASSERT", "ASSERT_NOT"):
            pass
        else:
            alfabetos.append(None)
        if not _elemento_puede_vacio(op, arg, flags):
            break
    return alfabetos or [None]


# Información de una repetición en un borde de secuencia:
# (variable, comprometida, alfabetos). Variable es que puede consumir
# distinto número de caracteres (``a+``, ``a?``, ``a{2,3}``); la exacta
# (``a{3}``) fija la frontera y no crea ambigüedad. Comprometida es la
# posesiva o la de un grupo atómico: no devuelve caracteres.
_InfoRepeticion = tuple[bool, bool, tuple]


def _info_repeticion(op: object, arg: tuple, flags: int) -> _InfoRepeticion:
    minimo, maximo, hijo = arg
    return (
        maximo != minimo,
        _nombre_op(op) == "POSSESSIVE_REPEAT",
        tuple(_alfabetos_primero(hijo, flags)),
    )


def _repeticiones_borde_secuencia(elementos: object, flags: int, desde_final: bool) -> list:
    """Repeticiones que pueden quedar pegadas al borde de la secuencia."""
    infos: list = []
    orden = list(reversed(list(elementos))) if desde_final else list(elementos)  # type: ignore[arg-type]
    for op, arg in orden:
        infos.extend(_repeticiones_borde(op, arg, flags, desde_final))
        if not _elemento_puede_vacio(op, arg, flags):
            break
    return infos


def _repeticiones_borde(op: object, arg: object, flags: int, desde_final: bool) -> list:
    nombre = _nombre_op(op)
    if nombre in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
        return [_info_repeticion(op, arg, flags)]  # type: ignore[arg-type]
    if nombre == "SUBPATTERN":
        return _repeticiones_borde_secuencia(
            arg[3],
            _flags_subpatron(flags, arg),
            desde_final,  # type: ignore[index,arg-type]
        )
    if nombre == "BRANCH":
        infos: list = []
        for alternativa in arg[1]:  # type: ignore[index]
            infos.extend(_repeticiones_borde_secuencia(alternativa, flags, desde_final))
        return infos
    if nombre == "ATOMIC_GROUP":
        infos = _repeticiones_borde_secuencia(arg, flags, desde_final)
        if desde_final:
            # El grupo atómico entero se compromete: su repetición del
            # final no devuelve caracteres a la siguiente.
            infos = [(variable, True, alfabetos) for variable, _c, alfabetos in infos]
        return infos
    return []


def _adyacentes_ambiguas(elementos: object, flags: int) -> bool:
    """Repeticiones seguidas que pueden repartirse los mismos caracteres.

    ``a+a+``, ``.*.*``, ``\\d+\\d+``, ``(a+)(a+)`` o ``\\w+\\s*\\w+``
    (con un separador que puede faltar en medio) hacen que un valor
    que no casa pruebe todos los repartos: con tres o más seguidas el
    tiempo se dispara. La primera posesiva o atómica no devuelve
    caracteres y rompe el reparto, y dos alfabetos que no se tocan
    (``[A-Z]+[a-z]+``) tampoco se reparten nada.
    """
    lista = list(elementos)  # type: ignore[arg-type]
    for op, arg in lista:
        nombre = _nombre_op(op)
        if nombre in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            if _adyacentes_ambiguas(arg[2], flags):  # type: ignore[index]
                return True
        elif nombre == "SUBPATTERN":
            if _adyacentes_ambiguas(arg[3], _flags_subpatron(flags, arg)):  # type: ignore[index,arg-type]
                return True
        elif nombre == "BRANCH":
            if any(_adyacentes_ambiguas(alternativa, flags) for alternativa in arg[1]):  # type: ignore[index]
                return True
        elif nombre == "ATOMIC_GROUP":
            if _adyacentes_ambiguas(arg, flags):
                return True
        elif nombre in ("ASSERT", "ASSERT_NOT") and _adyacentes_ambiguas(arg[1], flags):  # type: ignore[index]
            return True
    for indice, (op, arg) in enumerate(lista):
        primeras = _repeticiones_borde(op, arg, flags, desde_final=True)
        if not primeras:
            continue
        for op_siguiente, arg_siguiente in lista[indice + 1 :]:
            segundas = _repeticiones_borde(op_siguiente, arg_siguiente, flags, desde_final=False)
            for variable, comprometida, alfabetos in primeras:
                if not variable or comprometida:
                    continue
                for variable2, _comprometida2, alfabetos2 in segundas:
                    if not variable2:
                        continue
                    if any(
                        uno is None or otro is None or _solapan_descriptores(uno, otro)
                        for uno in alfabetos
                        for otro in alfabetos2
                    ):
                        return True
            if not _elemento_puede_vacio(op_siguiente, arg_siguiente, flags):
                break
    return False


def _patron_peligroso(patron: str) -> bool:
    """Si un patrón puede tardar una eternidad con un valor hostil.

    El motor ``re`` no tiene límite de tiempo: ``(a+)+`` con 34 letras
    y una distinta cuelga la ejecución, y ``a+a+a+`` con un valor que
    no casa prueba todos los repartos entre repeticiones seguidas. Se
    rechazan cuantificadores anidados, alternancias dentro de una
    repetición, retro-referencias y repeticiones adyacentes ambiguas;
    los patrones de formato habituales (``\\d{5}``, ``[A-Z]{3}-\\d+``)
    no se ven afectados.
    """
    try:
        from re import _parser as analizador
    except ImportError:  # pragma: no cover - Python sin re._parser
        import sre_parse as analizador  # type: ignore[no-redef]

    def _ops(nodo: object):
        if isinstance(nodo, list | tuple) or type(nodo).__name__ == "SubPattern":
            if len(nodo) == 2 and hasattr(nodo[0], "name") and isinstance(nodo[0].name, str):
                yield nodo
            for parte in nodo:
                yield from _ops(parte)

    def _es_repeticion(op: object, arg: object) -> bool:
        return getattr(op, "name", "") in ("MAX_REPEAT", "MIN_REPEAT") and isinstance(arg, tuple)

    try:
        arbol = analizador.parse(patron)
    except Exception:
        return False  # re.compile dará el error llano de patrón
    for op, arg in _ops(arbol):
        if getattr(op, "name", "") in ("GROUPREF", "GROUPREF_EXISTS"):
            return True
        if _es_repeticion(op, arg) or (
            getattr(op, "name", "") == "POSSESSIVE_REPEAT" and isinstance(arg, tuple)
        ):
            minimo, maximo, hijo = arg  # type: ignore[misc]
            if maximo == 1:
                continue
            for op_hijo, arg_hijo in _ops(hijo):
                if getattr(op_hijo, "name", "") == "BRANCH":
                    return True
                if _es_repeticion(op_hijo, arg_hijo) and arg_hijo[1] != 1:  # type: ignore[index]
                    return True
    flags = getattr(getattr(arbol, "state", None), "flags", 0) or 0
    return _adyacentes_ambiguas(arbol, flags)


def _limite_decimales(cruda: dict, columna: Columna) -> int:
    """Máximo de decimales de la regla, o error llano."""
    crudo = cruda.get("valor")
    if crudo is None or (isinstance(crudo, str) and not crudo.strip()):
        raise ValueError(
            f"En los decimales de «{columna.nombre}» escribe cuántos "
            "decimales se admiten como máximo."
        )
    if isinstance(crudo, bool) or not re.fullmatch(r"[+-]?\d+", str(crudo).strip()):
        raise ValueError(
            f"El máximo de decimales de «{columna.nombre}» debe ser un "
            "número sin decimales, como 2."
        )
    numero = int(str(crudo).strip())
    if numero < 0:
        raise ValueError(f"El máximo de decimales de «{columna.nombre}» no puede ser negativo.")
    return numero


def _clave_calidad(columna: Columna, valor: object) -> str:
    """Clave de igualdad según el tipo: 1, 1.0 y «01» son el mismo número."""
    try:
        convertido = convertir(valor, columna.tipo)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        return "texto:" + str(valor).strip().casefold()
    if isinstance(convertido, bool):
        return "si_no:" + ("sí" if convertido else "no")
    if isinstance(convertido, int | float):
        # -0 y 0 son el mismo número: normalize() conserva el signo.
        numero = Decimal(str(convertido))
        if numero == 0:
            numero = abs(numero)
        return "numero:" + format(numero.normalize(), "f")
    return "valor:" + str(convertido).strip().casefold()


def _preparar_regla_calidad(tabla: Tabla, cruda: object, indice: int) -> dict:
    """Valida una regla de calidad antes de tocar ninguna fila (lote atómico)."""
    if not isinstance(cruda, dict):
        raise ValueError(f"La regla de calidad {indice + 1} no está bien escrita.")
    columna = _columna_existente(tabla, cruda.get("columna"), "columna de la regla")
    regla = cruda.get("regla") or ""
    if regla in _REGLAS_FUSIONADAS or regla not in _REGLAS_CALIDAD:
        raise ValueError(
            f"En la regla de «{columna.nombre}» elige una regla de "
            "negocio: que no esté vacía, un rango, uno de los valores "
            "permitidos, un patrón, una longitud, unos decimales, que "
            "no se repita, que sea positiva o compararla con otra "
            "columna. El tipo, el formato y los documentos se "
            "comprueban en el paso «Comprobar datos»."
        )
    severidad = str(cruda.get("severidad") or "error").strip()
    if severidad not in ("error", "aviso"):
        raise ValueError(
            f"En la regla de «{columna.nombre}» la severidad debe ser "
            "«error» (aparta la fila) o «aviso» (solo avisa)."
        )
    preparada: dict = {
        "columna": columna,
        "regla": regla,
        "motivo": str(cruda.get("motivo") or "").strip(),
        "severidad": severidad,
    }
    if regla == "rango":
        if columna.tipo not in (
            "entero",
            "numero",
            "porcentaje",
            "fecha",
            "fecha_hora",
            "hora",
            "duracion",
        ):
            raise ValueError(
                f"El rango de «{columna.nombre}» solo vale en columnas de "
                "número, fecha, hora o duración; para texto usa la lista de "
                "valores o "
                "el patrón."
            )
        minimo = _valor_rango(columna, cruda.get("valor"), "mínimo")
        maximo = _valor_rango(columna, cruda.get("valor2"), "máximo")
        if minimo is None and maximo is None:
            raise ValueError(
                f"En el rango de «{columna.nombre}» escribe el mínimo, el máximo o los dos."
            )
        if minimo is not None and maximo is not None and minimo > maximo:  # type: ignore[operator]
            raise ValueError(
                f"En el rango de «{columna.nombre}» el mínimo es mayor que el máximo: revísalos."
            )
        preparada.update(minimo=minimo, maximo=maximo)
    elif regla == "lista":
        crudo = cruda.get("valor")
        if isinstance(crudo, list | tuple):
            valores = [str(v).strip() for v in crudo if str(v).strip()]
        else:
            valores = [
                parte.strip() for parte in re.split(r"[;\n]", str(crudo or "")) if parte.strip()
            ]
        if not valores:
            raise ValueError(
                f"En la lista de «{columna.nombre}» escribe los valores "
                "permitidos separados con «;»."
            )
        if columna.tipo != "texto":
            # Un permitido que no encaja con el tipo («uno» en una
            # columna de número) hacía la regla imposible en silencio:
            # ninguna fila podía cumplirla y nadie decía por qué.
            for permitido in valores:
                try:
                    convertir(permitido, columna.tipo)
                except (ValueError, TypeError):
                    raise ValueError(
                        f"En la lista de «{columna.nombre}» el valor "
                        f"permitido «{permitido}» no encaja con el tipo "
                        f"«{nombre_visible_tipo(columna.tipo)}» de la "
                        "columna: ninguna fila podría cumplir la regla. "
                        "Escríbelo como un valor de ese tipo."
                    ) from None
        preparada["valores"] = valores
    elif regla == "patron":
        patron = str(cruda.get("valor") or "").strip()
        if not patron:
            raise ValueError(f"En el patrón de «{columna.nombre}» escribe el patrón.")
        if len(patron) > 200:
            raise ValueError(
                f"El patrón de «{columna.nombre}» es demasiado largo: "
                "déjalo en 200 caracteres o menos."
            )
        if _patron_peligroso(patron):
            raise ValueError(
                f"El patrón de «{columna.nombre}» puede tardar demasiado "
                "con algunos valores (repeticiones dentro de repeticiones "
                "o seguidas que pueden repartirse los mismos caracteres). "
                "Simplifícalo, por ejemplo «\\d{5}» para cinco cifras."
            )
        try:
            preparada["patron"] = re.compile(patron)
        except re.error:
            raise ValueError(
                f"El patrón de «{columna.nombre}» no se entiende: revísalo, "
                "por ejemplo «\\d{5}» para cinco cifras."
            ) from None
        preparada["patron_texto"] = patron
    elif regla in (
        "formato_fecha",
        "formato_numero",
        "formato_texto",
        "formato_bool",
        "formato_hora",
    ):
        formatos = {
            "formato_fecha": _FORMATOS_FECHA,
            "formato_numero": _FORMATOS_NUMERO,
            "formato_texto": _FORMATOS_TEXTO,
            "formato_bool": _FORMATOS_BOOL,
            "formato_hora": _FORMATOS_HORA,
        }[regla]
        elegido = str(cruda.get("valor") or "").strip()
        if elegido not in formatos:
            lista = ", ".join(f"«{clave}»" for clave in formatos)
            raise ValueError(f"En el formato de «{columna.nombre}» elige uno de estos: {lista}.")
        preparada["formato"] = elegido
    elif regla == "longitud":

        def _limite(clave: str, papel: str) -> int | None:
            crudo = cruda.get(clave)
            if crudo is None or (isinstance(crudo, str) and not crudo.strip()):
                return None
            if isinstance(crudo, bool) or not re.fullmatch(r"[+-]?\d+", str(crudo).strip()):
                raise ValueError(
                    f"El {papel} de «{columna.nombre}» debe ser un número sin decimales, como 3."
                )
            numero = int(str(crudo).strip())
            if numero < 0:
                raise ValueError(f"El {papel} de «{columna.nombre}» no puede ser negativo.")
            return numero

        if regla == "longitud":
            minimo = _limite("valor", "mínimo de caracteres")
            maximo = _limite("valor2", "máximo de caracteres")
            if minimo is None and maximo is None:
                raise ValueError(
                    f"En la longitud de «{columna.nombre}» escribe el mínimo, el máximo o los dos."
                )
            if minimo is not None and maximo is not None and minimo > maximo:
                raise ValueError(
                    f"En la longitud de «{columna.nombre}» el mínimo es mayor "
                    "que el máximo: revísalos."
                )
            preparada.update(minimo=minimo, maximo=maximo)
        else:
            maximo = _limite("valor", "máximo de decimales")
            if maximo is None:
                raise ValueError(
                    f"En los decimales de «{columna.nombre}» escribe cuántos "
                    "decimales se admiten como máximo."
                )
            preparada["maximo"] = maximo
    elif regla in ("positivo", "no_negativo", "distinto_cero", "decimales"):
        if columna.tipo not in ("entero", "numero", "porcentaje", "duracion"):
            raise ValueError(
                f"La regla de «{columna.nombre}» solo vale en columnas de "
                f"número o duración y esa columna es de tipo "
                f"«{nombre_visible_tipo(columna.tipo)}»: elige otra regla "
                "para esa columna."
            )
        if regla == "decimales":
            maximo_dec = _limite_decimales(cruda, columna)
            preparada["maximo"] = maximo_dec
    elif regla in ("comparar_columna", "obligatorio_si"):
        otra = _columna_existente(tabla, cruda.get("valor"), "otra columna de la regla")
        if otra.nombre == columna.nombre:
            raise ValueError(
                f"En la regla de «{columna.nombre}» elige otra columna distinta para comparar."
            )
        preparada["otra_columna"] = otra
        if regla == "comparar_columna":
            operador = str(cruda.get("valor2") or "menor_igual").strip()
            if operador not in (
                "menor",
                "menor_igual",
                "igual",
                "distinto",
                "mayor_igual",
                "mayor",
            ):
                raise ValueError(
                    f"En la comparación de «{columna.nombre}» elige cómo "
                    "debe quedar frente a la otra columna: menor, menor o "
                    "igual, igual, distinto, mayor o igual o mayor."
                )
            preparada["operador"] = operador
        else:
            preparada["valor_disparador"] = str(cruda.get("valor2") or "").strip()
    elif regla == "unico":
        conteos: dict[str, int] = {}
        for fila in tabla.filas:
            valor = fila.get(columna.nombre)
            if es_vacio(valor):
                continue
            clave = _clave_calidad(columna, valor)
            conteos[clave] = conteos.get(clave, 0) + 1
        preparada["conteos"] = conteos
    return preparada


def _decimales_de_texto(texto: str) -> int:
    """Decimales escritos, con miles español o inglés: 1.234,56 son 2.

    La notación científica cuenta lo que vale: 1e-05 tiene 5
    decimales (antes contaba 0 y pasaba cualquier máximo) y 1,5e3
    ninguno.
    """
    limpio = texto.replace(" ", "").lstrip("+-")
    cientifico = re.fullmatch(r"(.+)[eE]([+-]?\d+)", limpio)
    if cientifico:
        return max(0, _decimales_de_texto(cientifico.group(1)) - int(cientifico.group(2)))
    if "," in limpio and "." in limpio:
        separador = "," if limpio.rfind(",") > limpio.rfind(".") else "."
        parte = limpio.rsplit(separador, 1)[1]
        return len(parte) if parte.isdigit() else 0
    if "," in limpio:
        parte = limpio.rsplit(",", 1)[1]
        return len(parte) if parte.isdigit() else 0
    if "." in limpio:
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", limpio):
            return 0  # miles español: 1.234 es mil doscientos…
        parte = limpio.rsplit(".", 1)[1]
        return len(parte) if parte.isdigit() else 0
    return 0


def _incumple_calidad(regla: dict, valor: object, fila: dict | None = None) -> str | None:
    """Motivo llano si el valor incumple la regla; ``None`` si cumple.

    Una celda vacía solo incumple «obligatorio»: las demás reglas no la
    juzgan, para que «si viene, que venga bien» se pueda decir sin
    obligar a que venga.
    """
    columna: Columna = regla["columna"]
    nombre = columna.nombre
    if regla["regla"] == "obligatorio_si":
        otra: Columna = regla["otra_columna"]
        disparador = (fila or {}).get(otra.nombre)
        esperado = regla.get("valor_disparador") or ""
        activa = (
            not es_vacio(disparador)
            if not esperado
            else _clave_calidad(otra, disparador) == _clave_calidad(otra, esperado)
        )
        if activa and es_vacio(valor):
            condicion = (
                f"«{otra.nombre}» vale «{esperado}»"
                if esperado
                else f"«{otra.nombre}» viene rellena"
            )
            return f"«{nombre}» está vacía y es obligatoria cuando {condicion}."
        return None
    if regla["regla"] == "comparar_columna":
        otra = regla["otra_columna"]
        otro_valor = (fila or {}).get(otra.nombre)
        if es_vacio(valor) or es_vacio(otro_valor):
            return None
        operador = regla["operador"]
        llanos = {
            "menor": "menor que",
            "menor_igual": "menor o igual que",
            "igual": "igual que",
            "distinto": "distinto de",
            "mayor_igual": "mayor o igual que",
            "mayor": "mayor que",
        }
        izq = _comparable_rango(columna, valor)
        der = _comparable_rango(otra, otro_valor)
        if izq is None or der is None:
            if operador in ("igual", "distinto"):
                iguales = _clave_calidad(columna, valor) == _clave_calidad(otra, otro_valor)
                if (operador == "igual") == iguales:
                    return None
            return (
                f"«{nombre}» vale «{valor}» y debe ser {llanos[operador]} "
                f"«{otra.nombre}» (vale «{otro_valor}»)."
            )
        cumple = {
            "menor": izq < der,
            "menor_igual": izq <= der,
            "igual": izq == der,
            "distinto": izq != der,
            "mayor_igual": izq >= der,
            "mayor": izq > der,
        }[operador]
        if cumple:
            return None
        return (
            f"«{nombre}» vale «{valor}» y debe ser {llanos[operador]} "
            f"«{otra.nombre}» (vale «{otro_valor}»)."
        )
    if es_vacio(valor):
        if regla["regla"] == "obligatorio":
            return f"«{nombre}» está vacía y es obligatoria."
        return None
    if regla["regla"] == "obligatorio":
        return None
    if regla["regla"] in _FORMATOS_CALIDAD:
        descripcion, es_valido = _FORMATOS_CALIDAD[regla["regla"]]
        if es_valido(str(valor)):
            return None
        return f"«{nombre}» vale «{valor}» y no es {descripcion}."
    if regla["regla"] == "lista":
        if any(
            _clave_calidad(columna, valor) == _clave_calidad(columna, permitido)
            for permitido in regla["valores"]
        ):
            return None
        permitidos = ", ".join(f"«{v}»" for v in regla["valores"])
        return f"«{nombre}» vale «{valor}» y debe ser uno de estos valores: {permitidos}."
    if regla["regla"] == "patron":
        if regla["patron"].fullmatch(str(valor).strip()):
            return None
        return f"«{nombre}» vale «{valor}» y no cumple el patrón «{regla['patron_texto']}»."
    if regla["regla"] == "tipo_correcto":
        # «Encaja» es encaja(), la misma vara que particiona la
        # salida: convertir() aceptaba una fecha-hora en una columna
        # de fecha (la recortaba) y rechazaba los minutos 450 en una
        # duración, así que la regla decía lo contrario que la salida.
        if encaja(valor, columna.tipo):  # type: ignore[arg-type]
            return None
        return (
            f"«{nombre}» vale «{valor}» y no encaja con el tipo de su "
            f"columna ({nombre_visible_tipo(columna.tipo)})."
        )
    if regla["regla"] == "unico":
        if regla["conteos"].get(_clave_calidad(columna, valor), 0) > 1:
            return f"«{nombre}» vale «{valor}» y se repite: debe ser único."
        return None
    if regla["regla"] in ("positivo", "no_negativo", "distinto_cero"):
        comparable = _comparable_rango(columna, valor)
        if comparable is None:
            return (
                f"«{nombre}» vale «{valor}» y no es un número, así que no "
                "puede cumplir la regla de signo."
            )
        if regla["regla"] == "positivo" and not comparable > 0:  # type: ignore[operator]
            return f"«{nombre}» vale «{valor}» y debe ser mayor que cero."
        if regla["regla"] == "no_negativo" and comparable < 0:  # type: ignore[operator]
            return f"«{nombre}» vale «{valor}» y no puede ser negativo."
        if regla["regla"] == "distinto_cero" and comparable == 0:
            return f"«{nombre}» vale cero y debe ser distinto de cero."
        return None
    if regla["regla"] == "formato_fecha":
        patron_fecha, descripcion = _FORMATOS_FECHA[regla["formato"]]
        try:
            datetime.strptime(str(valor).strip(), patron_fecha)
        except ValueError:
            return f"«{nombre}» vale «{valor}» y no es una fecha en formato {descripcion}."
        return None
    if regla["regla"] == "formato_numero":
        texto = str(valor).strip()
        patrones = {
            "es": r"[+-]?(\d{1,3}(\.\d{3})*|\d+)(,\d+)?",
            "en": r"[+-]?(\d{1,3}(,\d{3})*|\d+)(\.\d+)?",
            "entero": r"[+-]?\d+",
            "porcentaje": r"[+-]?(\d{1,3}(\.\d{3})*|\d+)(,\d+)?\s*%",
            "moneda": r"[+-]?(\d{1,3}(\.\d{3})*|\d+)(,\d{1,2})?\s*€",
        }
        if re.fullmatch(patrones[regla["formato"]], texto) is None:
            return (
                f"«{nombre}» vale «{valor}» y no es un número en formato "
                f"{_FORMATOS_NUMERO[regla['formato']]}."
            )
        return None
    if regla["regla"] == "formato_texto":
        texto = str(valor)
        cumple = {
            "mayusculas": texto == texto.upper() and any(c.isalpha() for c in texto),
            "minusculas": texto == texto.lower() and any(c.isalpha() for c in texto),
            "titulo": texto.strip() == texto.strip().title(),
            "sin_espacios_extremos": texto == texto.strip(),
            "solo_letras": re.fullmatch(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]+", texto.strip()) is not None,
            "alfanumerico": re.fullmatch(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9 ]+", texto.strip()) is not None,
        }[regla["formato"]]
        if not cumple:
            return f"«{nombre}» vale «{valor}» y debe estar {_FORMATOS_TEXTO[regla['formato']]}."
        return None
    if regla["regla"] == "formato_bool":
        texto = str(valor).strip().casefold()
        conjuntos = {
            "si_no": {"sí", "si", "no"},
            "true_false": {"true", "false"},
            "1_0": {"1", "0"},
            "s_n": {"s", "n"},
        }
        if isinstance(valor, bool):
            texto = "true" if valor else "false"
            if regla["formato"] == "si_no":
                texto = "sí" if valor else "no"
            elif regla["formato"] == "1_0":
                texto = "1" if valor else "0"
            elif regla["formato"] == "s_n":
                texto = "s" if valor else "n"
        if texto not in conjuntos[regla["formato"]]:
            return f"«{nombre}» vale «{valor}» y debe ser {_FORMATOS_BOOL[regla['formato']]}."
        return None
    if regla["regla"] == "longitud":
        # Lo que se ve: sí/no (2 caracteres), no True/False.
        if isinstance(valor, bool) or columna.tipo == "si_no":
            texto_visible = "sí" if valor in (True, "sí", "si", "s", 1) else "no"
            if isinstance(valor, str) and valor.strip().casefold() not in (
                "sí",
                "si",
                "no",
                "s",
                "n",
                "true",
                "false",
                "1",
                "0",
            ):
                texto_visible = valor
        else:
            texto_visible = str(valor)
        largo = len(texto_visible)
        if regla["minimo"] is not None and largo < regla["minimo"]:
            return (
                f"«{nombre}» vale «{texto_visible}» ({largo} caracteres) y debe "
                f"tener al menos {regla['minimo']}."
            )
        if regla["maximo"] is not None and largo > regla["maximo"]:
            return (
                f"«{nombre}» vale «{texto_visible}» ({largo} caracteres) y debe "
                f"tener como máximo {regla['maximo']}."
            )
        return None
    if regla["regla"] == "decimales":
        texto = str(valor).strip().replace("%", "").replace("€", "").strip()
        decimales = _decimales_de_texto(texto)
        if decimales > regla["maximo"]:
            return (
                f"«{nombre}» vale «{valor}» y tiene {decimales} decimales; "
                f"se admiten como máximo {regla['maximo']}."
            )
        return None
    if regla["regla"] == "formato_hora":
        texto = str(valor).strip()
        patrones_hora = {
            "hh:mm": r"([01]\d|2[0-3]):[0-5]\d",
            "h:mm": r"([0-9]|1\d|2[0-3]):[0-5]\d",
            "hh:mm:ss": r"([01]\d|2[0-3]):[0-5]\d:[0-5]\d",
        }
        if re.fullmatch(patrones_hora[regla["formato"]], texto) is None:
            return (
                f"«{nombre}» vale «{valor}» y no es una hora en formato "
                f"{_FORMATOS_HORA[regla['formato']]}."
            )
        return None
    # Rango: un valor que ni siquiera es del tipo no puede estar dentro.
    comparable = _comparable_rango(columna, valor)
    minimo, maximo = regla["minimo"], regla["maximo"]
    if comparable is None:
        return (
            f"«{nombre}» vale «{valor}» y no es "
            f"{nombre_visible_tipo(columna.tipo)}, así que no puede estar "
            "en el rango."
        )
    if minimo is not None and comparable < minimo:  # type: ignore[operator]
        return f"«{nombre}» vale «{valor}» y debe ser como mínimo {minimo}."
    if maximo is not None and comparable > maximo:  # type: ignore[operator]
        return f"«{nombre}» vale «{valor}» y debe ser como máximo {maximo}."
    return None


def _etiqueta_regla_calidad(regla: dict) -> str:
    """Nombre llano de una regla para el resumen de conteos."""
    nombre = regla["columna"].nombre
    if regla["regla"] == "obligatorio":
        return f"«{nombre}» obligatoria"
    if regla["regla"] == "rango":
        return f"«{nombre}» en rango"
    if regla["regla"] == "lista":
        return f"«{nombre}» en la lista"
    if regla["regla"] == "patron":
        return f"«{nombre}» con patrón"
    llanas = {
        "tipo_correcto": "con el tipo correcto",
        "longitud": "con la longitud pedida",
        "decimales": "con los decimales pedidos",
        "unico": "sin repetidos",
        "positivo": "en positivo",
        "no_negativo": "sin negativos",
        "distinto_cero": "distinta de cero",
        "formato_fecha": "con formato de fecha",
        "formato_numero": "con formato de número",
        "formato_texto": "con formato de texto",
        "formato_bool": "con formato de sí/no",
        "formato_hora": "con formato de hora",
        "comparar_columna": "comparada con otra columna",
        "obligatorio_si": "obligatoria según otra columna",
    }
    if regla["regla"] in llanas:
        return f"«{nombre}» {llanas[regla['regla']]}"
    if regla["regla"] not in _FORMATOS_CALIDAD:
        return f"«{nombre}» ({regla['regla'].replace('_', ' ')})"
    return f"«{nombre}» {_FORMATOS_CALIDAD[regla['regla']][0]}"


def _comprobar_calidad(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Comprobar calidad»: varias reglas, motivo por fila y por regla.

    Las filas que incumplen van a la salida de error con todos sus
    motivos juntos (o quedan marcadas con ellos, según el modo); las
    buenas siguen. Nada se borra en silencio y el aviso resume cuántas
    filas incumplen cada regla.
    """
    tabla = entradas[0]
    crudas = parametros.get("reglas_calidad")
    if not isinstance(crudas, list | tuple) or not crudas:
        raise ValueError("Añade al menos una regla de calidad.")
    # Lote atómico: todas las reglas validadas antes de juzgar filas.
    reglas = [_preparar_regla_calidad(tabla, cruda, i) for i, cruda in enumerate(crudas)]
    modo = parametros.get("modo") or "error"
    if modo not in ("error", "marcar"):
        raise ValueError(
            "Elige qué hacer con las filas que incumplen: mandarlas a la "
            "salida de error con su motivo o marcarlas con su motivo."
        )
    nombre_motivo = None
    columnas = tabla.columnas
    if modo == "marcar":
        crudo = parametros.get("nueva_columna")
        nombre_motivo = _nombre_nueva_columna(
            tabla,
            crudo.strip() if isinstance(crudo, str) and crudo.strip() else "motivo de calidad",
            "columna de motivo",
        )
        columnas = tabla.columnas + (Columna(nombre_motivo, "texto"),)
    filas: list[dict] = []
    errores: list[FilaError] = []
    conteos = [0] * len(reglas)
    con_problemas = 0
    filas_con_aviso = 0
    for fila in tabla.filas:
        motivos: list[str] = []
        motivos_aviso: list[str] = []
        malas: list[str] = []
        for indice, regla in enumerate(reglas):
            motivo = _incumple_calidad(regla, fila.get(regla["columna"].nombre), fila)
            if motivo is None:
                continue
            conteos[indice] += 1
            if regla["motivo"]:
                motivo = f"{regla['motivo']} ({motivo})"
            if regla.get("severidad") == "aviso":
                motivos_aviso.append(motivo)
                continue
            motivos.append(motivo)
            if regla["columna"].nombre not in malas:
                malas.append(regla["columna"].nombre)
        nueva = dict(fila)
        if motivos_aviso and not motivos:
            filas_con_aviso += 1
            if nombre_motivo is not None:
                nueva[nombre_motivo] = " ".join(motivos_aviso)
            filas.append(nueva)
            continue
        if motivos:
            con_problemas += 1
            if nombre_motivo is not None:
                nueva[nombre_motivo] = " ".join(motivos)
                filas.append(nueva)
            else:
                errores.append(FilaError(nueva, tuple(malas), " ".join(motivos)))
        else:
            if nombre_motivo is not None:
                nueva[nombre_motivo] = None
            filas.append(nueva)
    total = len(tabla.filas)
    buenas = total - con_problemas
    avisos = [
        f"Calidad: {buenas} {'fila buena' if buenas == 1 else 'filas buenas'} "
        f"y {con_problemas} con problemas de {total}."
    ]
    detalle = [
        f"{_etiqueta_regla_calidad(regla)}: {conteos[indice]}"
        for indice, regla in enumerate(reglas)
        if conteos[indice]
    ]
    if detalle:
        avisos.append("Por regla: " + "; ".join(detalle) + ".")
    if filas_con_aviso:
        avisos.append(
            f"{filas_con_aviso} "
            f"{'fila incumple' if filas_con_aviso == 1 else 'filas incumplen'} "
            "solo reglas de aviso: se quedan, no se apartan."
        )
    # Las columnas juzgadas no apartan por su tipo por la puerta de
    # atrás: ya las ha juzgado este paso, con su motivo.
    juzgadas = tuple(
        {regla["columna"].nombre for regla in reglas}
        | {regla["otra_columna"].nombre for regla in reglas if "otra_columna" in regla}
    )
    resultado = particionar(
        Tabla(columnas, filas),
        errores_previos=tuple(errores),
        avisos=tuple(avisos),
        excluir_columnas=juzgadas,
    )
    # El aviso de cuentas manda sobre la salida final: otra columna
    # puede apartar filas por su tipo y las cifras deben cuadrar
    # (buenas + apartadas = total), no solo las de las reglas.
    apartadas_finales = len(resultado.filas_error)
    if nombre_motivo is not None:
        # Marcar: en la salida quedan buenas y marcadas, y otra
        # columna puede apartar de unas y de otras. Las tres cifras
        # salen de la salida final y suman el total; antes una
        # marcada apartada contaba como buena que quedaba.
        marcadas_quedan = sum(1 for fila in resultado.tabla.filas if fila.get(nombre_motivo))
        buenas_finales = len(resultado.tabla.filas) - marcadas_quedan
        if apartadas_finales:
            aviso_cuentas = (
                f"Calidad: {buenas_finales} "
                f"{'fila buena' if buenas_finales == 1 else 'filas buenas'} y "
                f"{marcadas_quedan} "
                f"{'marcada' if marcadas_quedan == 1 else 'marcadas'} con "
                f"problemas quedan, y {apartadas_finales} "
                f"{'apartada' if apartadas_finales == 1 else 'apartadas'} "
                f"de {total} ({con_problemas} "
                f"{'incumple' if con_problemas == 1 else 'incumplen'} alguna regla)."
            )
        else:
            aviso_cuentas = (
                f"Calidad: {buenas_finales} "
                f"{'fila buena' if buenas_finales == 1 else 'filas buenas'} y "
                f"{con_problemas} con problemas de {total}."
            )
    elif apartadas_finales == con_problemas:
        buenas_finales = len(resultado.tabla.filas)
        aviso_cuentas = (
            f"Calidad: {buenas_finales} "
            f"{'fila buena' if buenas_finales == 1 else 'filas buenas'} y "
            f"{con_problemas} con problemas de {total}."
        )
    else:
        buenas_finales = len(resultado.tabla.filas)
        aviso_cuentas = (
            f"Calidad: {buenas_finales} "
            f"{'fila buena' if buenas_finales == 1 else 'filas buenas'} y "
            f"{apartadas_finales} "
            f"{'apartada' if apartadas_finales == 1 else 'apartadas'} de {total} "
            f"({con_problemas} "
            f"{'incumple' if con_problemas == 1 else 'incumplen'} alguna regla)."
        )
    return ResultadoAccion(
        resultado.tabla,
        resultado.filas_error,
        (aviso_cuentas, *resultado.avisos[1:]),
        resultado.descartadas,
    )


def _texto_resultado(valor: object) -> str | None:
    """Resultado de una regla como texto; vacío es ``None``, no «»."""
    if valor is None or (isinstance(valor, str) and valor == ""):
        return None
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    return str(valor)


def _columna_segun_condicion(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Columna según condición»: primera regla que cumple manda.

    Si ninguna se cumple va el valor por defecto (vacío si se deja
    vacío). Una fila cuyo valor no encaja con el tipo de la columna de
    la regla va a la salida de error con el motivo.
    """
    tabla = entradas[0]
    nombre_nueva = _nombre_nueva_columna(tabla, parametros.get("nueva_columna"), "columna nueva")
    crudas = parametros.get("reglas")
    if not isinstance(crudas, list | tuple) or not crudas:
        raise ValueError("Escribe al menos una regla: si se cumple, qué resultado va.")
    reglas: list[tuple[dict, object, str | None]] = []
    for cruda in crudas:
        condicion = _validar_condicion(tabla, cruda, papel="regla")
        resultado_columna = None
        if isinstance(cruda, dict) and cruda.get("resultado_columna"):
            resultado_columna = _columna_existente(
                tabla, cruda.get("resultado_columna"), "columna del resultado"
            ).nombre
        resultado = cruda.get("resultado") if isinstance(cruda, dict) else None
        reglas.append((condicion, resultado, resultado_columna))
    por_defecto = parametros.get("valor_defecto", "")
    columnas = tabla.columnas + (Columna(nombre_nueva, "texto"),)
    filas: list[dict] = []
    errores: list[FilaError] = []
    for fila in tabla.filas:
        nueva = dict(fila)
        try:
            resultado: object = por_defecto
            for condicion, valor_regla, resultado_columna in reglas:
                if _cumple_condicion(condicion, fila):
                    resultado = (
                        fila.get(resultado_columna)
                        if resultado_columna is not None
                        else valor_regla
                    )
                    break
        except _ErrorCondicion as exc:
            nueva[nombre_nueva] = None
            errores.append(FilaError(nueva, (exc.columna,), exc.motivo))
            continue
        nueva[nombre_nueva] = _texto_resultado(resultado)
        filas.append(nueva)
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores))


def _columna_valor_fijo(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Añadir columna con valor fijo», convertido al tipo elegido."""
    tabla = entradas[0]
    nombre_nueva = _nombre_nueva_columna(tabla, parametros.get("nueva_columna"), "columna nueva")
    tipo = parametros.get("tipo") or "texto"
    if tipo not in ("texto", "numero", "fecha", "si_no"):
        raise ValueError("Elige el tipo del valor: texto, número, fecha o sí o no.")
    crudo = parametros.get("valor", "")
    if tipo == "fecha" and isinstance(crudo, str) and crudo.strip().casefold() == "hoy":
        valor: Valor = _hoy().isoformat()
    elif es_vacio(crudo):
        valor = None
    else:
        try:
            valor = convertir(crudo, tipo)
        except ValueError as exc:
            raise ValueError(
                f"El valor fijo «{crudo}» no encaja como {nombre_visible_tipo(tipo)}: {exc}"
            ) from exc
    columnas = tabla.columnas + (Columna(nombre_nueva, tipo),)
    filas = []
    for fila in tabla.filas:
        nueva = dict(fila)
        nueva[nombre_nueva] = valor
        filas.append(nueva)
    return particionar(Tabla(columnas, filas))


def _parte_texto(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Quedarse con una parte del texto» en una columna nueva.

    Si el separador no aparece la celda queda vacía y se avisa de
    cuántas; no es un error y la fila no se aparta.
    """
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"))
    modo = parametros.get("modo") or "antes_de"
    if modo not in ("antes_de", "despues_de", "primeros", "ultimos", "entre"):
        raise ValueError(
            "Elige qué parte: lo de antes o después de un separador, las "
            "primeras o últimas letras, o lo que hay entre dos separadores."
        )
    separador = parametros.get("separador") or ""
    separador2 = parametros.get("separador2") or ""
    if not isinstance(separador, str) or not isinstance(separador2, str):
        raise ValueError("Los separadores deben ser texto.")
    if modo in ("antes_de", "despues_de", "entre") and separador == "":
        raise ValueError("Escribe el separador por el que cortar el texto.")
    if modo == "entre" and separador2 == "":
        raise ValueError("Escribe el segundo separador, el que cierra la parte.")
    cantidad = _numero_parametro(parametros, "cantidad", 1)
    if modo in ("primeros", "ultimos") and cantidad < 1:
        raise ValueError("La cantidad de letras debe ser al menos 1.")
    nombre_nueva = _nombre_nueva_columna(
        tabla,
        _nombre_derivado(parametros, "nueva_columna", f"parte de {columna.nombre}"),
        "columna nueva",
    )
    columnas = tabla.columnas + (Columna(nombre_nueva, "texto"),)
    filas = []
    sin_separador = 0
    parte_vacia = 0
    for fila in tabla.filas:
        nueva = dict(fila)
        valor = fila.get(columna.nombre)
        if es_vacio(valor):
            nueva[nombre_nueva] = None
            filas.append(nueva)
            continue
        texto = str(convertir(valor, "texto"))
        parte: str | None
        if modo == "primeros":
            parte = texto[:cantidad]
        elif modo == "ultimos":
            parte = texto[-cantidad:]
        elif modo == "antes_de":
            parte = texto.split(separador, 1)[0] if separador in texto else None
        elif modo == "despues_de":
            parte = texto.split(separador, 1)[1] if separador in texto else None
        else:  # entre
            if separador in texto and separador2 in texto.split(separador, 1)[1]:
                parte = texto.split(separador, 1)[1].split(separador2, 1)[0]
            else:
                parte = None
        if parte is None:
            sin_separador += 1
        elif parte == "":
            # El separador está al principio o al final: la parte existe
            # pero está vacía, y también se cuenta en el aviso.
            parte_vacia += 1
        nueva[nombre_nueva] = parte if parte else None
        filas.append(nueva)
    lista_avisos: list[str] = []
    if sin_separador:
        lista_avisos.append(
            f"En {sin_separador} fila no aparece el separador y la parte queda vacía."
            if sin_separador == 1
            else f"En {sin_separador} filas no aparece el separador y la parte queda vacía."
        )
    if parte_vacia:
        lista_avisos.append(
            f"En {parte_vacia} fila la parte pedida está vacía "
            "(el separador está al principio o al final) y queda vacía."
            if parte_vacia == 1
            else f"En {parte_vacia} filas la parte pedida está vacía "
            "(el separador está al principio o al final) y queda vacía."
        )
    return particionar(Tabla(columnas, filas), avisos=tuple(lista_avisos))


_PARTES_FECHA = {
    "anno": ("año", "entero"),
    "mes": ("mes", "entero"),
    "dia": ("día", "entero"),
    "trimestre": ("trimestre", "entero"),
    "mes_anno": ("mes y año", "texto"),
    "trimestre_anno": ("trimestre y año", "texto"),
}


def _valor_parte_fecha(fecha: date, parte: str) -> Valor:
    """Parte pedida de una fecha; mes/trimestre y año, ordenables como texto."""
    trimestre = (fecha.month - 1) // 3 + 1
    return {
        "anno": fecha.year,
        "mes": fecha.month,
        "dia": fecha.day,
        "trimestre": trimestre,
        "mes_anno": f"{fecha.year:04d}-{fecha.month:02d}",
        "trimestre_anno": f"{fecha.year:04d}-T{trimestre}",
    }[parte]


def _sacar_parte_fecha(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Sacar parte de la fecha» en una columna nueva, sin destruirla.

    ``sustituir_original`` solo lo pone la migración de los pasos
    retirados «Quedarse con el año/mes/día», para que un flujo guardado
    dé exactamente el mismo resultado que antes.
    """
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"), "columna de fecha")
    parte = parametros.get("parte") or "anno"
    if parte not in _PARTES_FECHA:
        raise ValueError(
            "Elige qué parte sacar: el año, el mes, el día, el trimestre, "
            "el mes y el año o el trimestre y el año."
        )
    etiqueta, tipo_nueva = _PARTES_FECHA[parte]
    if _es_si(parametros.get("sustituir_original"), "sustituir la columna original"):
        return _transformar_columnas(
            [columna.nombre],
            entradas,
            lambda valor: _valor_parte_fecha(_fecha_de_valor(valor), parte),
            tipo_resultado=tipo_nueva,
        )
    nombre_nueva = _nombre_nueva_columna(
        tabla,
        _nombre_derivado(parametros, "nueva_columna", f"{etiqueta} de {columna.nombre}"),
        "columna nueva",
    )
    columnas = tabla.columnas + (Columna(nombre_nueva, tipo_nueva),)
    filas: list[dict] = []
    errores: list[FilaError] = []
    for fila in tabla.filas:
        nueva = dict(fila)
        valor = fila.get(columna.nombre)
        if es_vacio(valor):
            nueva[nombre_nueva] = None
            filas.append(nueva)
            continue
        try:
            nueva[nombre_nueva] = _valor_parte_fecha(_fecha_de_valor(valor), parte)
        except ValueError:
            nueva[nombre_nueva] = None
            errores.append(
                FilaError(
                    nueva,
                    (columna.nombre,),
                    f"«{columna.nombre}» vale «{valor}» y no es una fecha válida.",
                )
            )
            continue
        filas.append(nueva)
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores))


def _calcular_fechas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Calcular con fechas» en una columna nueva.

    Sumar/restar días y fin de mes dan una fecha; días entre y días
    hasta hoy dan un número. Fecha inválida a error con motivo; vacía
    queda vacía.
    """
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"), "columna de fecha")
    operacion = parametros.get("operacion") or "sumar_dias"
    if operacion not in (
        "sumar_dias",
        "restar_dias",
        "dias_entre",
        "dias_hasta_hoy",
        "fin_de_mes",
    ):
        raise ValueError(
            "Elige qué calcular: sumar o restar días, días entre dos "
            "fechas, días hasta hoy o el último día del mes."
        )
    cantidad = _numero_parametro(parametros, "cantidad", 30)
    if operacion in ("sumar_dias", "restar_dias") and cantidad < 0:
        raise ValueError("La cantidad de días no puede ser negativa.")
    columna_hasta = None
    if operacion == "dias_entre":
        columna_hasta = _columna_existente(
            tabla, parametros.get("columna_hasta"), "columna de fecha hasta"
        )
    derivados = {
        "sumar_dias": f"{columna.nombre} más {cantidad} días",
        "restar_dias": f"{columna.nombre} menos {cantidad} días",
        "dias_entre": (
            f"días entre {columna.nombre} y {columna_hasta.nombre if columna_hasta else ''}"
        ),
        "dias_hasta_hoy": f"días desde {columna.nombre} hasta hoy",
        "fin_de_mes": f"fin de mes de {columna.nombre}",
    }
    nombre_nueva = _nombre_nueva_columna(
        tabla,
        _nombre_derivado(parametros, "nueva_columna", derivados[operacion]),
        "columna nueva",
    )
    tipo_nueva = "entero" if operacion in ("dias_entre", "dias_hasta_hoy") else "fecha"
    columnas = tabla.columnas + (Columna(nombre_nueva, tipo_nueva),)
    filas: list[dict] = []
    errores: list[FilaError] = []
    for fila in tabla.filas:
        nueva = dict(fila)
        valor = fila.get(columna.nombre)
        hasta_valor = fila.get(columna_hasta.nombre) if columna_hasta else None
        if es_vacio(valor) or (operacion == "dias_entre" and es_vacio(hasta_valor)):
            nueva[nombre_nueva] = None
            filas.append(nueva)
            continue
        try:
            fecha = _fecha_de_valor(valor)
            if operacion == "sumar_dias":
                resultado: Valor = (fecha + timedelta(days=cantidad)).isoformat()
            elif operacion == "restar_dias":
                resultado = (fecha - timedelta(days=cantidad)).isoformat()
            elif operacion == "dias_entre":
                assert columna_hasta is not None
                resultado = (_fecha_de_valor(hasta_valor) - fecha).days
            elif operacion == "dias_hasta_hoy":
                resultado = (_hoy() - fecha).days
            else:
                ultimo = calendar.monthrange(fecha.year, fecha.month)[1]
                resultado = date(fecha.year, fecha.month, ultimo).isoformat()
        except OverflowError:
            # 9999-12-31 más un día (o una cantidad enorme) se sale del
            # calendario: la fila va a error en llano, no revienta el paso.
            nueva[nombre_nueva] = None
            errores.append(
                FilaError(
                    nueva,
                    (columna.nombre,),
                    f"«{columna.nombre}» vale «{valor}» y al "
                    f"{'sumarle' if operacion == 'sumar_dias' else 'restarle'} "
                    f"{cantidad} días se sale del calendario "
                    "(del año 1 al 9999). Revisa la fecha o la cantidad.",
                )
            )
            continue
        except ValueError:
            mala = columna.nombre
            valor_malo = valor
            # Si la fecha de partida vale, la mala es la de llegada.
            try:
                _fecha_de_valor(valor)
            except ValueError:
                pass
            else:
                if columna_hasta is not None:
                    mala, valor_malo = columna_hasta.nombre, hasta_valor
            nueva[nombre_nueva] = None
            errores.append(
                FilaError(
                    nueva,
                    (mala,),
                    f"«{mala}» vale «{valor_malo}» y no es una fecha válida.",
                )
            )
            continue
        nueva[nombre_nueva] = resultado
        filas.append(nueva)
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores))


def _columnas_a_filas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Columnas a filas» (despivotar).

    Las columnas no marcadas se quedan como datos fijos de cada fila
    resultante; no se pierden. Las celdas vacías no crean fila. El tipo
    del valor es el común de las columnas convertidas; si se mezclan
    tipos, texto y se avisa.
    """
    tabla = entradas[0]
    elegidas = _lista_columnas(tabla, parametros.get("columnas"), "columnas que pasan a filas")
    if not elegidas:
        raise ValueError("Marca al menos una columna que pase a filas, por ejemplo los meses.")
    identificadoras = [c for c in tabla.columnas if c.nombre not in elegidas]
    nombre_concepto = parametros.get("nombre_concepto") or "concepto"
    nombre_valor = parametros.get("nombre_valor") or "valor"
    for nombre, papel in (
        (nombre_concepto, "columna del concepto"),
        (nombre_valor, "columna del valor"),
    ):
        if not isinstance(nombre, str) or not nombre.strip():
            raise ValueError(f"Pon un nombre a la {papel}.")
    nombre_concepto = nombre_concepto.strip()  # type: ignore[union-attr]
    nombre_valor = nombre_valor.strip()  # type: ignore[union-attr]
    if nombre_concepto == nombre_valor:
        raise ValueError("La columna del concepto y la del valor deben llamarse distinto.")
    for nombre in (nombre_concepto, nombre_valor):
        if nombre in {c.nombre for c in identificadoras}:
            raise ValueError(
                f"Ya hay una columna llamada «{nombre}» entre las que se "
                "quedan fijas. Elige otro nombre."
            )
    tipos = {tabla.columna(nombre).tipo for nombre in elegidas}  # type: ignore[union-attr]
    avisos: list[str] = []
    if len(tipos) == 1:
        tipo_valor = tipos.pop()
    elif tipos <= {"entero", "numero", "porcentaje"}:
        tipo_valor = "numero"
    else:
        tipo_valor = "texto"
        avisos.append(
            "Las columnas convertidas mezclan tipos, así que la columna "
            f"«{nombre_valor}» queda como texto."
        )
    columnas = tuple(identificadoras) + (
        Columna(nombre_concepto, "texto"),
        Columna(nombre_valor, tipo_valor),
    )
    filas: list[dict] = []
    vacias = 0
    for fila in tabla.filas:
        for nombre in elegidas:
            valor = fila.get(nombre)
            if es_vacio(valor):
                vacias += 1
                continue
            nueva = {c.nombre: fila.get(c.nombre) for c in identificadoras}
            nueva[nombre_concepto] = nombre
            nueva[nombre_valor] = convertir(valor, "texto") if tipo_valor == "texto" else valor
            filas.append(nueva)
    if vacias:
        avisos.append(
            f"{vacias} celda vacía no ha creado fila."
            if vacias == 1
            else f"{vacias} celdas vacías no han creado fila."
        )
    return particionar(Tabla(columnas, filas), avisos=tuple(avisos))


_LIMITE_COLUMNAS_PIVOTE = 200


def _filas_a_columnas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Filas a columnas» (pivotar, como una tabla dinámica).

    Los valores de la columna clave se vuelven columnas; si se repiten
    en un grupo se suman, se cuentan o se queda el primero según la
    medida. Una clave vacía no puede ser una columna: esa fila va a la
    salida de error. Como mucho salen 200 columnas nuevas.
    """
    tabla = entradas[0]
    agrupar = _lista_columnas(tabla, parametros.get("agrupar"), "columnas de agrupación")
    clave = _columna_existente(tabla, parametros.get("columna_clave"), "columna clave")
    valor_col = _columna_existente(tabla, parametros.get("columna_valor"), "columna de valores")
    medida = parametros.get("medida") or "primero"
    if medida not in ("sumar", "contar", "primero"):
        raise ValueError(
            "Elige qué hacer si un valor se repite: sumarlo, contar las "
            "filas o quedarse con el primero."
        )
    if clave.nombre in agrupar or valor_col.nombre in agrupar:
        raise ValueError(
            "La columna clave y la de valores no pueden estar también en «agrupar por»."
        )
    if medida == "sumar":
        # Sumar obviando un valor que no es número daría un total que no
        # es el total: se bloquea con error en llano, sin cifra, igual
        # que agrupar y resumir (decisión de Angel, 0.9.3).
        malos = []
        for fila in tabla.filas:
            valor = fila.get(valor_col.nombre)
            if es_vacio(valor):
                continue
            try:
                convertir(valor, "numero")
            except ValueError:
                malos.append(valor)
        if malos:
            raise error_valores_que_no_encajan(valor_col.nombre, malos, "numero")
    errores: list[FilaError] = []
    nombres_nuevos: list[str] = []
    grupos: dict[tuple, dict] = {}
    orden: list[tuple] = []
    for indice, fila in enumerate(tabla.filas):
        valor_clave = fila.get(clave.nombre)
        if es_vacio(valor_clave):
            errores.append(
                FilaError(
                    fila,
                    (clave.nombre,),
                    f"«{clave.nombre}» está vacío y un vacío no puede ser una columna nueva.",
                )
            )
            continue
        nombre_nuevo = _texto_resultado(valor_clave) or ""
        if nombre_nuevo in agrupar:
            raise ValueError(
                f"El valor «{nombre_nuevo}» de «{clave.nombre}» chocaría con "
                "una columna de agrupación. Renombra esa columna antes."
            )
        if nombre_nuevo not in nombres_nuevos:
            nombres_nuevos.append(nombre_nuevo)
            if len(nombres_nuevos) > _LIMITE_COLUMNAS_PIVOTE:
                raise ValueError(
                    f"«{clave.nombre}» tiene más de {_LIMITE_COLUMNAS_PIVOTE} "
                    "valores distintos y saldrían demasiadas columnas. "
                    "Filtra antes o elige otra columna clave."
                )
        if agrupar and any(es_vacio(fila.get(nombre)) for nombre in agrupar):
            clave_grupo: tuple = (("sin_clave", indice),)
        else:
            clave_grupo = tuple(_clave_valor(fila.get(nombre)) for nombre in agrupar)
        if clave_grupo not in grupos:
            grupos[clave_grupo] = {"fila": fila, "celdas": {}}
            orden.append(clave_grupo)
        celda = grupos[clave_grupo]["celdas"].setdefault(nombre_nuevo, [])
        celda.append(fila)
    if not agrupar and not orden:
        orden = [()]
        grupos[()] = {"fila": {}, "celdas": {}}
    tipo_nuevas = {"sumar": "numero", "contar": "entero"}.get(medida, valor_col.tipo)
    columnas = tuple(
        tabla.columna(nombre) or Columna(nombre, "texto") for nombre in agrupar
    ) + tuple(Columna(nombre, tipo_nuevas) for nombre in nombres_nuevos)
    filas: list[dict] = []
    repetidas_primero = 0
    for clave_grupo in orden:
        grupo = grupos[clave_grupo]
        nueva = {nombre: grupo["fila"].get(nombre) for nombre in agrupar}
        for nombre_nuevo in nombres_nuevos:
            celdas = grupo["celdas"].get(nombre_nuevo, [])
            valores = [
                f.get(valor_col.nombre) for f in celdas if not es_vacio(f.get(valor_col.nombre))
            ]
            if medida == "contar":
                nueva[nombre_nuevo] = len(celdas) if celdas else None
            elif medida == "sumar":
                # Ya validado arriba: todo valor no vacío es número.
                numeros: list[int | float] = []
                for f in celdas:
                    if es_vacio(f.get(valor_col.nombre)):
                        continue
                    convertido = convertir(f.get(valor_col.nombre), "numero")
                    assert isinstance(convertido, int | float)
                    numeros.append(convertido)
                # Sin valores la celda queda vacía: vacío no es 0.
                nueva[nombre_nuevo] = _normalizar_numero(sum(numeros)) if numeros else None
            else:  # primero
                if len(valores) > 1:
                    repetidas_primero += 1
                nueva[nombre_nuevo] = valores[0] if valores else None
        filas.append(nueva)
    avisos: tuple[str, ...] = ()
    if repetidas_primero:
        avisos = (
            f"En {repetidas_primero} casilla había más de un valor y se ha quedado el primero."
            if repetidas_primero == 1
            else f"En {repetidas_primero} casillas había más de un valor y se "
            "ha quedado el primero.",
        )
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores), avisos=avisos)


def _clave_historico(valor: Valor, tipo: str = "texto") -> tuple[str, object]:
    """Identidad de un valor en el histórico según el tipo de su columna.

    La misma clave escrita de otra manera es la misma persona: en
    número 1, «1.0» y «01»; en fecha dos formatos del mismo día; en
    correo otra capitalización. En texto «001» y «1» siguen siendo
    códigos distintos.
    """
    if es_vacio(valor):
        return ("vacio", None)
    clave = clave_canonica(valor, tipo)
    return clave if clave is not None else ("vacio", None)


def _texto_historico(valor: Valor) -> str:
    """Valor en llano para la columna «cambios»."""
    if es_vacio(valor):
        return "vacío"
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    return str(valor).strip()


def _historico_cambios(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Histórico de cambios»: una fila por versión, con vigencia.

    Las fotos repetidas (meses apilados) se ordenan por clave y fecha.
    Sin cambio en lo vigilado no hay versión nueva; dos valores
    distintos para la misma clave el mismo día van a error con su
    motivo, nunca se elige uno en silencio. «Válido hasta» es el día
    anterior al cambio (o al cierre por baja) y queda vacío en la
    versión vigente.
    """
    tabla = entradas[0]
    claves = _lista_columnas(tabla, parametros.get("columnas_clave"), "columnas clave")
    if not claves:
        raise ValueError(
            "Elige al menos una columna clave: la que identifica a cada "
            "uno en todas las fotos, por ejemplo el código de cliente."
        )
    columna_fecha = _columna_existente(
        tabla, parametros.get("columna_fecha"), "columna de fecha"
    ).nombre
    if columna_fecha in claves:
        raise ValueError("La columna de fecha no puede ser también clave del histórico.")
    vigilar = _lista_columnas(tabla, parametros.get("columnas_vigilar"), "columnas a vigilar")
    if not vigilar:
        vigilar = [n for n in tabla.nombres() if n not in claves and n != columna_fecha]
    if not vigilar:
        raise ValueError(
            "No queda ninguna columna que vigilar: elige al menos una "
            "además de la clave y la fecha."
        )
    for nombre in vigilar:
        if nombre in claves or nombre == columna_fecha:
            raise ValueError(
                f"«{nombre}» no puede ser también columna vigilada: ya es "
                "clave o fecha del histórico."
            )
    si_desaparece = parametros.get("si_desaparece") or "mantener"
    if si_desaparece not in ("mantener", "cerrar"):
        raise ValueError(
            "Elige qué hacer si una clave desaparece de una foto: dejar "
            "su versión vigente o cerrarla como baja en esa fecha."
        )

    errores: list[FilaError] = []
    # Observaciones válidas por clave, en orden de primera aparición.
    por_clave: dict[tuple, list[tuple[date | datetime, dict]]] = {}
    orden_claves: list[tuple] = []
    fechas_foto: set[date | datetime] = set()
    con_hora = False
    for fila in tabla.filas:
        if any(es_vacio(fila.get(nombre)) for nombre in claves):
            errores.append(
                FilaError(
                    dict(fila),
                    tuple(n for n in claves if es_vacio(fila.get(n))),
                    "La clave está vacía: sin identificar a quién pertenece "
                    "la foto no puede entrar en el histórico.",
                )
            )
            continue
        cruda = fila.get(columna_fecha)
        if es_vacio(cruda):
            errores.append(
                FilaError(
                    dict(fila),
                    (columna_fecha,),
                    "La fecha está vacía: sin saber de cuándo es la foto "
                    "no puede entrar en el histórico.",
                )
            )
            continue
        try:
            momento, trae_hora = _momento_de_valor(cruda)  # type: ignore[arg-type]
            con_hora = con_hora or trae_hora
        except ValueError:
            errores.append(
                FilaError(
                    dict(fila),
                    (columna_fecha,),
                    f"«{cruda}» no es una fecha válida en «{columna_fecha}»: "
                    "esa foto no puede entrar en el histórico.",
                )
            )
            continue
        clave = tuple(
            _clave_historico(
                fila.get(nombre), tabla.columna(nombre).tipo if tabla.columna(nombre) else "texto"
            )
            for nombre in claves
        )
        if clave not in por_clave:
            por_clave[clave] = []
            orden_claves.append(clave)
        por_clave[clave].append((momento, dict(fila)))
        fechas_foto.add(momento)
    if con_hora:
        # Mezcla de fechas y fechas con hora: todo a fecha con hora.
        fechas_foto = {
            f if isinstance(f, datetime) else datetime(f.year, f.month, f.day) for f in fechas_foto
        }
        por_clave = {
            clave: [
                (
                    m if isinstance(m, datetime) else datetime(m.year, m.month, m.day),
                    fila,
                )
                for m, fila in observaciones
            ]
            for clave, observaciones in por_clave.items()
        }
    paso = timedelta(seconds=1) if con_hora else timedelta(days=1)
    fotos_ordenadas = sorted(fechas_foto)

    versiones: list[dict] = []
    conflictos = 0
    bajas = 0
    cambios_detectados = 0
    observaciones_validas = 0
    for clave in orden_claves:
        observaciones = sorted(por_clave[clave], key=lambda par: par[0])
        # Mismo día: repetida igual se absorbe; distinta es conflicto.
        limpias: list[tuple[date | datetime, dict]] = []
        indice = 0
        while indice < len(observaciones):
            momento = observaciones[indice][0]
            grupo = []
            while indice < len(observaciones) and observaciones[indice][0] == momento:
                grupo.append(observaciones[indice][1])
                indice += 1
            huellas = {
                tuple(
                    _clave_historico(
                        fila.get(nombre),
                        tabla.columna(nombre).tipo if tabla.columna(nombre) else "texto",
                    )
                    for nombre in vigilar
                )
                for fila in grupo
            }
            if len(huellas) > 1:
                conflictos += 1
                for fila in grupo:
                    errores.append(
                        FilaError(
                            fila,
                            tuple(vigilar),
                            "Conflicto: la misma clave tiene dos valores "
                            "distintos el mismo día en lo vigilado. No se "
                            "ha elegido ninguno; corrige la foto y repite.",
                        )
                    )
                continue
            observaciones_validas += len(grupo)
            limpias.append((momento, grupo[0]))
        if not limpias:
            continue
        presentes = {momento for momento, _ in limpias}
        # Eventos: observaciones y, si se cierra, la primera foto en
        # la que la clave ya no está tras haber estado.
        eventos: list[tuple[date | datetime, dict | None]] = list(limpias)
        if si_desaparece == "cerrar":
            primera = limpias[0][0]
            for foto in fotos_ordenadas:
                if foto > primera and foto not in presentes:
                    eventos.append((foto, None))
            eventos.sort(key=lambda par: par[0])
        actual: dict | None = None
        huella_actual: tuple | None = None
        for momento, fila in eventos:
            if fila is None:
                if actual is not None:
                    actual["_hasta"] = momento - paso
                    actual["_vigente"] = False
                    versiones.append(actual)
                    actual = None
                    huella_actual = None
                    bajas += 1
                continue
            huella = tuple(
                _clave_historico(
                    fila.get(nombre),
                    tabla.columna(nombre).tipo if tabla.columna(nombre) else "texto",
                )
                for nombre in vigilar
            )
            if actual is not None and huella == huella_actual:
                continue  # Sin cambios: no duplica.
            if actual is not None:
                actual["_hasta"] = momento - paso
                actual["_vigente"] = False
                versiones.append(actual)
                cambios_detectados += 1
                anterior = actual["_fila"]
                detalle = "; ".join(
                    f"{nombre}: {_texto_historico(anterior.get(nombre))} → "
                    f"{_texto_historico(fila.get(nombre))}"
                    for nombre in vigilar
                    if _clave_historico(
                        anterior.get(nombre),
                        tabla.columna(nombre).tipo if tabla.columna(nombre) else "texto",
                    )
                    != _clave_historico(
                        fila.get(nombre),
                        tabla.columna(nombre).tipo if tabla.columna(nombre) else "texto",
                    )
                )
            elif versiones and versiones[-1]["_clave"] == clave:
                detalle = "vuelve a aparecer"
            else:
                detalle = "alta"
            actual = {
                "_clave": clave,
                "_fila": fila,
                "_desde": momento,
                "_hasta": None,
                "_vigente": True,
                "_cambios": detalle,
            }
            huella_actual = huella
        if actual is not None:
            versiones.append(actual)

    usados = set(tabla.nombres()) - {columna_fecha}
    nombre_desde = _nombre_libre("válido desde", usados)
    usados.add(nombre_desde)
    nombre_hasta = _nombre_libre("válido hasta", usados)
    usados.add(nombre_hasta)
    nombre_vigente = _nombre_libre("vigente", usados)
    usados.add(nombre_vigente)
    nombre_cambios = _nombre_libre("cambios", usados)
    tipo_fecha = "fecha_hora" if con_hora else "fecha"
    columnas = tuple(c for c in tabla.columnas if c.nombre != columna_fecha) + (
        Columna(nombre_desde, tipo_fecha),
        Columna(nombre_hasta, tipo_fecha),
        Columna(nombre_vigente, "si_no"),
        Columna(nombre_cambios, "texto"),
    )
    filas = []
    for version in versiones:
        nueva = {
            c.nombre: version["_fila"].get(c.nombre)
            for c in tabla.columnas
            if c.nombre != columna_fecha
        }
        nueva[nombre_desde] = version["_desde"].isoformat()
        nueva[nombre_hasta] = version["_hasta"].isoformat() if version["_hasta"] else None
        nueva[nombre_vigente] = version["_vigente"]
        nueva[nombre_cambios] = version["_cambios"]
        filas.append(nueva)
    vigentes = sum(1 for v in versiones if v["_vigente"])
    avisos = [
        f"Histórico: {len(versiones)} "
        f"{'versión' if len(versiones) == 1 else 'versiones'} de "
        f"{len(orden_claves)} {'clave' if len(orden_claves) == 1 else 'claves'} "
        f"({vigentes} vigentes, {len(versiones) - vigentes} cerradas); "
        f"{cambios_detectados} "
        f"{'cambio detectado' if cambios_detectados == 1 else 'cambios detectados'}. "
        "Las fotos sin cambios no crean versión nueva."
    ]
    if conflictos:
        avisos.append(
            f"{conflictos} {'conflicto' if conflictos == 1 else 'conflictos'} "
            "del mismo día en la salida de error: no se ha elegido "
            "ningún valor en silencio."
        )
    if bajas:
        avisos.append(
            f"{bajas} {'baja' if bajas == 1 else 'bajas'} por desaparecer "
            "de una foto; si vuelve a aparecer abre versión nueva."
        )
    return particionar(
        Tabla(columnas, filas),
        errores_previos=tuple(errores),
        avisos=tuple(avisos),
        descartadas=max(0, observaciones_validas - len(versiones)),
    )


def _antiguedad_maxima(valor: object) -> int | None:
    """Antigüedad máxima en días: vacío sin límite, entero no negativo."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if isinstance(valor, bool):
        raise ValueError(
            "La antigüedad máxima debe ser un número de días, por "
            "ejemplo 90, o quedar vacía para no poner límite."
        )
    try:
        numero = float(str(valor).strip().replace(",", "."))
    except ValueError:
        raise ValueError(
            "La antigüedad máxima debe ser un número de días, por "
            "ejemplo 90, o quedar vacía para no poner límite."
        ) from None
    if numero < 0 or numero != int(numero):
        raise ValueError(
            "La antigüedad máxima debe ser un número entero de días "
            "no negativo, por ejemplo 90, o quedar vacía."
        )
    return int(numero)


def _valor_vigente_fecha(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Valor vigente en la fecha»: el valor que valía ese día (as-of).

    Sin fecha de fin vale el último cambio anterior o del mismo día;
    con fecha de fin, el intervalo que contiene la fecha (así encaja
    la salida de «Histórico de cambios»). Sin valor vigente, conflicto
    de dos valores a la vez o valor demasiado antiguo: las columnas
    traídas quedan vacías, el «estado vigencia» lo dice por fila y el
    aviso lo cuenta. Nunca se elige un valor en silencio.
    """
    principal, secundaria = entradas[0], entradas[1]
    claves_principal = _lista_columnas(
        principal, parametros.get("claves_principal"), "clave principal"
    )
    claves_secundaria = _lista_columnas(
        secundaria, parametros.get("claves_secundaria"), "clave de la tabla de vigencias"
    )
    if not claves_principal or not claves_secundaria:
        raise ValueError(
            "Marca la clave en las dos tablas: lo que identifica a "
            "cada uno, por ejemplo el código de producto."
        )
    if len(claves_principal) != len(claves_secundaria):
        raise ValueError(
            "Marca el mismo número de columnas clave en las dos "
            "tablas, en el mismo orden: cada columna de la principal "
            "se empareja con la de su posición en la de vigencias."
        )
    fecha_principal = _columna_existente(
        principal, parametros.get("fecha_principal"), "fecha de cada fila"
    ).nombre
    if fecha_principal in claves_principal:
        raise ValueError("La fecha de cada fila no puede ser también clave.")
    desde = _columna_existente(
        secundaria, parametros.get("vigencia_desde_secundaria"), "desde cuándo vale"
    ).nombre
    crudo_hasta = parametros.get("vigencia_hasta_secundaria")
    hasta = (
        _columna_existente(secundaria, crudo_hasta, "hasta cuándo vale").nombre
        if isinstance(crudo_hasta, str) and crudo_hasta.strip()
        else None
    )
    if hasta is not None and hasta == desde:
        raise ValueError(
            "«Desde cuándo vale» y «hasta cuándo vale» no pueden ser "
            "la misma columna: elige dos columnas distintas o deja "
            "el hasta vacío."
        )
    for nombre in (desde, hasta):
        if nombre is not None and nombre in claves_secundaria:
            raise ValueError(
                f"«{nombre}» no puede ser también clave: ya es la "
                "fecha de vigencia en la otra tabla."
            )
    a_traer = _lista_columnas(secundaria, parametros.get("columnas_a_traer"), "columnas a traer")
    if not a_traer:
        raise ValueError(
            "Elige al menos una columna a traer del valor vigente, "
            "por ejemplo el precio o la tarifa."
        )
    antiguedad = _antiguedad_maxima(parametros.get("antiguedad_maxima_dias"))

    # Vigencias utilizables por clave, ordenadas por desde. Las que no
    # se pueden usar (clave o desde vacío o inválido, hasta inválido o
    # anterior al desde) se cuentan y se avisan, no se usan en silencio.
    con_hora = False
    indice: dict[tuple, list[tuple[date | datetime, date | datetime | None, dict]]] = {}
    vigencias_ignoradas = 0
    for fila in secundaria.filas:
        clave = tuple(_clave_union(fila.get(nombre)) for nombre in claves_secundaria)
        crudo_desde = fila.get(desde)
        if any(parte is None for parte in clave) or es_vacio(crudo_desde):
            vigencias_ignoradas += 1
            continue
        try:
            momento_desde, trae_hora = _momento_de_valor(crudo_desde)  # type: ignore[arg-type]
            momento_hasta: date | datetime | None = None
            if hasta is not None and not es_vacio(fila.get(hasta)):
                momento_hasta, trae_hora_hasta = _momento_de_valor(fila.get(hasta))  # type: ignore[arg-type]
                trae_hora = trae_hora or trae_hora_hasta
        except ValueError:
            vigencias_ignoradas += 1
            continue
        con_hora = con_hora or trae_hora
        indice.setdefault(clave, []).append((momento_desde, momento_hasta, dict(fila)))
    # Fechas de la principal, parseadas una vez.
    momentos: list[date | datetime | None] = []
    for fila in principal.filas:
        cruda = fila.get(fecha_principal)
        if es_vacio(cruda):
            momentos.append(None)
            continue
        try:
            momento, trae_hora = _momento_de_valor(cruda)  # type: ignore[arg-type]
        except ValueError:
            momentos.append(None)
            continue
        con_hora = con_hora or trae_hora
        momentos.append(momento)
    if con_hora:
        # Mezcla de fechas y fechas con hora: todo a fecha con hora.
        def _con_hora(momento: date | datetime) -> datetime:
            return (
                momento
                if isinstance(momento, datetime)
                else datetime(momento.year, momento.month, momento.day)
            )

        indice = {
            clave: [
                (_con_hora(d), _con_hora(h) if h is not None else None, fila)
                for d, h, fila in vigencias
            ]
            for clave, vigencias in indice.items()
        }
        momentos = [_con_hora(m) if m is not None else None for m in momentos]
    for vigencias in indice.values():
        vigencias.sort(key=lambda vigencia: vigencia[0])
    # Hasta anterior al desde: intervalo imposible, no se usa.
    for clave, vigencias in indice.items():
        buenas = [v for v in vigencias if v[1] is None or v[1] >= v[0]]
        vigencias_ignoradas += len(vigencias) - len(buenas)
        indice[clave] = buenas

    usados = set(principal.nombres())
    traidas: list[tuple[Columna, str]] = []
    for nombre in a_traer:
        columna = secundaria.columna(nombre)
        assert columna is not None  # ya validada en _lista_columnas
        nombre_salida = _nombre_libre(nombre, usados)
        usados.add(nombre_salida)
        traidas.append((columna, nombre_salida))
    nombre_desde = _nombre_libre("valor vigente desde", usados)
    usados.add(nombre_desde)
    nombre_estado = _nombre_libre("estado vigencia", usados)
    columnas = (
        principal.columnas
        + tuple(Columna(nombre_salida, columna.tipo) for columna, nombre_salida in traidas)
        + (
            Columna(nombre_desde, "fecha_hora" if con_hora else "fecha"),
            Columna(nombre_estado, "texto"),
        )
    )

    filas: list[dict] = []
    conteos = {"vigente": 0, "sin": 0, "conflicto": 0, "antiguo": 0, "sin_clave_fecha": 0}
    for fila, momento in zip(principal.filas, momentos, strict=True):
        nueva = dict(fila)
        for _, nombre_salida in traidas:
            nueva[nombre_salida] = None
        nueva[nombre_desde] = None
        clave = tuple(_clave_union(fila.get(nombre)) for nombre in claves_principal)
        if momento is None or any(parte is None for parte in clave):
            nueva[nombre_estado] = "sin clave o sin fecha: no se puede buscar"
            conteos["sin_clave_fecha"] += 1
            filas.append(nueva)
            continue
        vigencias = indice.get(clave, [])
        # Solo pueden valer las que ya habían empezado en esa fecha.
        empezadas = vigencias[: bisect.bisect_right([v[0] for v in vigencias], momento)]
        if hasta is not None:
            candidatas = [v for v in empezadas if v[1] is None or momento <= v[1]]
        elif empezadas:
            ultimo_desde = empezadas[-1][0]
            candidatas = [v for v in empezadas if v[0] == ultimo_desde]
        else:
            candidatas = []
        if not candidatas:
            nueva[nombre_estado] = "sin valor vigente en esa fecha"
            conteos["sin"] += 1
            filas.append(nueva)
            continue
        # Duplicadas que traen lo mismo no son conflicto; dos valores
        # distintos a la vez sí, y no se elige ninguno.
        huellas = {
            tuple(
                _clave_historico(v[2].get(columna.nombre), columna.tipo) for columna, _ in traidas
            )
            for v in candidatas
        }
        if len(huellas) > 1:
            nueva[nombre_estado] = "conflicto: dos valores vigentes a la vez"
            conteos["conflicto"] += 1
            filas.append(nueva)
            continue
        elegida = candidatas[-1]
        if antiguedad is not None:
            dias = (momento - elegida[0]).total_seconds() / 86400  # type: ignore[operator]
            if dias > antiguedad:
                nueva[nombre_estado] = "valor demasiado antiguo"
                nueva[nombre_desde] = elegida[0].isoformat()
                conteos["antiguo"] += 1
                filas.append(nueva)
                continue
        for columna, nombre_salida in traidas:
            nueva[nombre_salida] = elegida[2].get(columna.nombre)
        nueva[nombre_desde] = elegida[0].isoformat()
        nueva[nombre_estado] = "vigente"
        conteos["vigente"] += 1
        filas.append(nueva)

    total = len(principal.filas)
    avisos = [
        f"Valor vigente: {conteos['vigente']} de {total} "
        f"{'fila con' if total == 1 else 'filas con'} el valor que "
        "valía en su fecha."
    ]
    if conteos["sin"]:
        avisos.append(
            f"{conteos['sin']} sin valor vigente en su fecha: las columnas traídas quedan vacías."
        )
    if conteos["conflicto"]:
        avisos.append(
            f"{conteos['conflicto']} en conflicto: dos valores "
            "distintos valían a la vez y no se ha elegido ninguno; "
            "corrige las vigencias y repite."
        )
    if conteos["antiguo"]:
        avisos.append(
            f"{conteos['antiguo']} con el valor demasiado antiguo "
            f"(empezó a valer más de {antiguedad} días antes): no se "
            "ha traído."
        )
    if conteos["sin_clave_fecha"]:
        avisos.append(
            f"{conteos['sin_clave_fecha']} sin clave o sin fecha: no "
            "se ha podido buscar su valor vigente."
        )
    if vigencias_ignoradas:
        avisos.append(
            f"{vigencias_ignoradas} "
            f"{'vigencia ignorada' if vigencias_ignoradas == 1 else 'vigencias ignoradas'} "
            "en la otra tabla por clave o fecha de vigencia vacía o "
            "inválida, o por terminar antes de empezar."
        )
    return particionar(Tabla(columnas, filas), avisos=tuple(avisos))


# Tope de parejas solapadas: más allá, la salida sería inmanejable y
# casi seguro el grupo está mal elegido; se para en llano antes de
# materializar millones de filas.
_MAX_PAREJAS_SOLAPE = 2_000_000


def _momento_solape(valor: Valor) -> tuple[datetime, str]:
    """Momento comparable de inicio/fin y su clase: fecha, fecha_hora u hora.

    Todo se lleva a ``datetime``: una fecha es su medianoche y una hora
    del día, esa hora de un día de referencia. Así se comparan igual
    reservas por días y turnos por horas.

    Raises:
        ValueError: si el valor no es fecha, fecha con hora ni hora.
    """
    texto = str(valor).strip()
    if "T" in texto or (" " in texto and ":" in texto):
        convertido = convertir(valor, "fecha_hora")
        return datetime.fromisoformat(str(convertido)), "fecha_hora"
    try:
        return datetime.combine(_fecha_de_valor(valor), datetime.min.time()), "fecha"
    except ValueError:
        pass
    convertido = convertir(valor, "hora")  # ValueError si tampoco es hora
    hora = time.fromisoformat(str(convertido))
    return datetime.combine(date(2000, 1, 1), hora), "hora"


def _texto_momento_solape(momento: datetime, clase: str) -> str:
    """Momento en el formato de su clase: fecha, fecha con hora u hora."""
    if clase == "fecha":
        return momento.date().isoformat()
    if clase == "hora":
        if momento.microsecond:
            return momento.time().isoformat(timespec="microseconds")
        return momento.time().isoformat(timespec="seconds" if momento.second else "minutes")
    return momento.isoformat()


def _detectar_solapes(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Detectar solapes»: filas que se pisan en el tiempo por grupo.

    Intervalos semiabiertos [inicio, fin): tocarse en un extremo no es
    solape. Con «fin incluido» una fecha de fin suma un día. El fin
    puede venir de una columna o de inicio más duración; con horas del
    día, un fin anterior al inicio es del día siguiente (turno de
    noche). Filas inutilizables (inicio/fin vacío o inválido, fin
    antes que inicio, grupo vacío) van a error con su motivo. Barrido
    ordenado por inicio dentro de cada grupo, con tope de parejas.
    """
    tabla = entradas[0]
    grupos = _lista_columnas(tabla, parametros.get("columnas_grupo"), "columnas de grupo")
    inicio_nombre = _columna_existente(
        tabla, parametros.get("columna_inicio"), "columna de inicio"
    ).nombre
    crudo_fin = parametros.get("columna_fin")
    fin_nombre = (
        _columna_existente(tabla, crudo_fin, "columna de fin").nombre
        if isinstance(crudo_fin, str) and crudo_fin.strip()
        else None
    )
    cruda_duracion = parametros.get("columna_duracion")
    duracion_nombre = (
        _columna_existente(tabla, cruda_duracion, "columna de duración").nombre
        if isinstance(cruda_duracion, str) and cruda_duracion.strip()
        else None
    )
    if fin_nombre is not None and duracion_nombre is not None:
        raise ValueError(
            "Elige cómo termina cada fila: la columna de fin o la duración, no las dos a la vez."
        )
    if fin_nombre is None and duracion_nombre is None:
        raise ValueError(
            "Elige la columna de fin o la de duración: sin saber "
            "cuándo termina cada fila no se pueden buscar solapes."
        )
    for nombre in (fin_nombre, duracion_nombre):
        if nombre is not None and nombre == inicio_nombre:
            raise ValueError(
                f"«{nombre}» no puede ser a la vez el inicio y el "
                "fin o la duración: elige columnas distintas."
            )
    if inicio_nombre in grupos or fin_nombre in grupos or duracion_nombre in grupos:
        raise ValueError(
            "El inicio, el fin y la duración no pueden ser también "
            "grupo: el grupo es quién o qué se compara (la persona, "
            "la sala), no cuándo."
        )
    como_termina = parametros.get("como_termina") or "termina_en_fin"
    if como_termina not in ("termina_en_fin", "fin_incluido"):
        raise ValueError(
            "Elige cómo leer la fecha de fin: termina en el fin o el fin es el último día incluido."
        )
    modo = parametros.get("modo") or "todas"
    if modo not in ("todas", "solo_conflictos"):
        raise ValueError(
            "Elige qué sacar: todas las filas marcadas o solo las parejas que se pisan."
        )
    identificar = _lista_columnas(
        tabla, parametros.get("columnas_identificar"), "columnas que identifican"
    )

    errores: list[FilaError] = []
    # Intervalos utilizables: (nº de fila 1-based, fila, inicio, fin).
    por_grupo: dict[tuple, list[tuple[int, dict, datetime, datetime]]] = {}
    clase_salida = "fecha"
    for numero, fila in enumerate(tabla.filas, start=1):
        if grupos and any(es_vacio(fila.get(nombre)) for nombre in grupos):
            errores.append(
                FilaError(
                    dict(fila),
                    tuple(n for n in grupos if es_vacio(fila.get(n))),
                    "El grupo está vacío: sin saber de quién o de qué "
                    "es esta fila no se puede comparar con las demás.",
                )
            )
            continue
        crudo_inicio = fila.get(inicio_nombre)
        if es_vacio(crudo_inicio):
            errores.append(
                FilaError(
                    dict(fila),
                    (inicio_nombre,),
                    "El inicio está vacío: sin saber cuándo empieza "
                    "esta fila no se puede buscar si se pisa con otra.",
                )
            )
            continue
        try:
            inicio, clase_inicio = _momento_solape(crudo_inicio)  # type: ignore[arg-type]
        except ValueError:
            errores.append(
                FilaError(
                    dict(fila),
                    (inicio_nombre,),
                    f"«{crudo_inicio}» no es una fecha ni una hora "
                    f"válida en «{inicio_nombre}»: esa fila no puede "
                    "entrar en la comparación.",
                )
            )
            continue
        if duracion_nombre is not None:
            cruda = fila.get(duracion_nombre)
            if es_vacio(cruda):
                errores.append(
                    FilaError(
                        dict(fila),
                        (duracion_nombre,),
                        "La duración está vacía: sin saber cuánto dura "
                        "esta fila no se sabe cuándo termina.",
                    )
                )
                continue
            try:
                minutos = convertir(cruda, "duracion")
            except ValueError:
                errores.append(
                    FilaError(
                        dict(fila),
                        (duracion_nombre,),
                        f"«{cruda}» no es una duración válida en "
                        f"«{duracion_nombre}» (por ejemplo, 7:30 o 450 "
                        "minutos): esa fila no puede entrar en la "
                        "comparación.",
                    )
                )
                continue
            if not isinstance(minutos, int | float) or minutos < 0:
                errores.append(
                    FilaError(
                        dict(fila),
                        (duracion_nombre,),
                        "La duración es negativa: una fila no puede terminar antes de empezar.",
                    )
                )
                continue
            fin = inicio + timedelta(minutes=float(minutos))
            clase_fin = clase_inicio
        else:
            assert fin_nombre is not None
            crudo_fin_valor = fila.get(fin_nombre)
            if es_vacio(crudo_fin_valor):
                errores.append(
                    FilaError(
                        dict(fila),
                        (fin_nombre,),
                        "El fin está vacío: sin saber cuándo termina "
                        "esta fila no se puede buscar si se pisa con "
                        "otra. Si sigue abierta, ponle una fecha de "
                        "fin o usa una duración.",
                    )
                )
                continue
            try:
                fin, clase_fin = _momento_solape(crudo_fin_valor)  # type: ignore[arg-type]
            except ValueError:
                errores.append(
                    FilaError(
                        dict(fila),
                        (fin_nombre,),
                        f"«{crudo_fin_valor}» no es una fecha ni una "
                        f"hora válida en «{fin_nombre}»: esa fila no "
                        "puede entrar en la comparación.",
                    )
                )
                continue
            if clase_inicio == "hora" and clase_fin == "hora" and fin < inicio:
                fin += timedelta(days=1)  # Turno de noche.
            if como_termina == "fin_incluido" and clase_fin == "fecha":
                fin += timedelta(days=1)
        if fin < inicio:
            errores.append(
                FilaError(
                    dict(fila),
                    (fin_nombre or duracion_nombre or inicio_nombre,),
                    "Termina antes de empezar: revisa el inicio y el "
                    "fin de esta fila, porque así no puede entrar en "
                    "la comparación.",
                )
            )
            continue
        if "fecha_hora" in (clase_inicio, clase_fin):
            clase_salida = "fecha_hora"
        elif clase_salida == "fecha" and "hora" in (clase_inicio, clase_fin):
            clase_salida = "hora"
        clave = tuple(_clave_union(fila.get(nombre)) for nombre in grupos)
        por_grupo.setdefault(clave, []).append((numero, dict(fila), inicio, fin))

    # Barrido por grupo: ordenadas por inicio, solo pueden pisarse con
    # las que aún no han terminado cuando empieza la siguiente.
    parejas: list[tuple[tuple, tuple, datetime, datetime]] = []
    solapes_por_fila: dict[int, list[tuple[int, float]]] = {}
    for intervalos in por_grupo.values():
        intervalos.sort(key=lambda item: (item[2], item[3], item[0]))
        activos: list[tuple[int, dict, datetime, datetime]] = []
        for actual in intervalos:
            activos = [a for a in activos if a[3] > actual[2]]
            for otro in activos:
                desde = max(otro[2], actual[2])
                hasta = min(otro[3], actual[3])
                if hasta <= desde:
                    continue  # Se tocan en un extremo: no se pisan.
                if len(parejas) >= _MAX_PAREJAS_SOLAPE:
                    raise ValueError(
                        f"Hay demasiadas parejas solapadas (más de {_MAX_PAREJAS_SOLAPE:,}".replace(
                            ",", "."
                        )
                        + "): casi seguro el grupo está mal elegido o "
                        "falta agrupar por persona, sala o cliente. "
                        "Agrupa más fino o filtra antes de repetir."
                    )
                minutos = (hasta - desde).total_seconds() / 60
                parejas.append((otro, actual, desde, hasta))
                solapes_por_fila.setdefault(otro[0], []).append((actual[0], minutos))
                solapes_por_fila.setdefault(actual[0], []).append((otro[0], minutos))
            activos.append(actual)
    parejas.sort(key=lambda pareja: (pareja[2], pareja[0][0], pareja[1][0]))
    filas_con_solape = len(solapes_por_fila)
    utilizables = sum(len(intervalos) for intervalos in por_grupo.values())
    sin_solape = utilizables - filas_con_solape

    def _minutos_texto(minutos: float) -> int | float:
        return int(minutos) if float(minutos).is_integer() else round(minutos, 2)

    avisos = [
        f"Solapes: {len(parejas)} "
        f"{'pareja que se pisa' if len(parejas) == 1 else 'parejas que se pisan'} "
        f"entre {filas_con_solape} de {utilizables} filas comparadas; "
        f"{sin_solape} sin solape. Tocarse en un extremo no cuenta "
        "como solape."
    ]
    if errores:
        avisos.append(
            f"{len(errores)} {'fila' if len(errores) == 1 else 'filas'} "
            "en la salida de error con su motivo: no han entrado en "
            "la comparación."
        )

    if modo == "todas":
        usados = set(tabla.nombres())
        nombre_n = _nombre_libre("nº de solapes", usados)
        usados.add(nombre_n)
        nombre_con = _nombre_libre("solapa con", usados)
        usados.add(nombre_con)
        nombre_total = _nombre_libre("solape total", usados)
        usados.add(nombre_total)
        nombre_dias = _nombre_libre("solape total (días)", usados)
        columnas = tabla.columnas + (
            Columna(nombre_n, "entero"),
            Columna(nombre_con, "texto"),
            Columna(nombre_total, "duracion"),
            Columna(nombre_dias, "numero"),
        )
        utilizables_numeros = {item[0] for intervalos in por_grupo.values() for item in intervalos}
        filas = []
        for numero, fila in enumerate(tabla.filas, start=1):
            # Las filas en error ya van apartadas; aquí solo las buenas.
            if numero not in utilizables_numeros:
                continue
            nueva = dict(fila)
            propios = sorted(solapes_por_fila.get(numero, []))
            nueva[nombre_n] = len(propios)
            nueva[nombre_con] = (
                ", ".join(f"fila {otro}" for otro, _ in propios) if propios else None
            )
            total_minutos = sum(minutos for _, minutos in propios)
            nueva[nombre_total] = _minutos_texto(total_minutos)
            nueva[nombre_dias] = round(total_minutos / 1440, 4)
            filas.append(nueva)
        return particionar(
            Tabla(columnas, filas),
            errores_previos=tuple(errores),
            avisos=tuple(avisos),
        )

    # Solo conflictos: una fila por pareja, con las dos identificadas.
    tipo_momento = {"fecha": "fecha", "fecha_hora": "fecha_hora", "hora": "hora"}[clase_salida]
    columnas_lista: list[Columna] = []
    for nombre in grupos:
        columna = tabla.columna(nombre)
        assert columna is not None
        columnas_lista.append(columna)
    columnas_lista += [Columna("fila", "entero"), Columna("otra fila", "entero")]
    for nombre in identificar:
        if nombre in grupos:
            continue
        columna = tabla.columna(nombre)
        assert columna is not None
        columnas_lista.append(
            Columna(_nombre_libre(nombre, {c.nombre for c in columnas_lista}), columna.tipo)
        )
        columnas_lista.append(
            Columna(
                _nombre_libre(f"otra fila: {nombre}", {c.nombre for c in columnas_lista}),
                columna.tipo,
            )
        )
    columnas_lista += [
        Columna("solape desde", tipo_momento),
        Columna("solape hasta", tipo_momento),
        Columna("solape (minutos)", "numero"),
        Columna("solape (días)", "numero"),
        Columna("solape", "duracion"),
    ]
    filas_parejas = []
    for otro, actual, desde, hasta in parejas:
        minutos = (hasta - desde).total_seconds() / 60
        nueva: dict = {nombre: otro[1].get(nombre) for nombre in grupos}
        nueva["fila"] = otro[0]
        nueva["otra fila"] = actual[0]
        for nombre in identificar:
            if nombre in grupos:
                continue
            nueva[nombre] = otro[1].get(nombre)
            nueva[f"otra fila: {nombre}"] = actual[1].get(nombre)
        nueva["solape desde"] = _texto_momento_solape(desde, clase_salida)
        nueva["solape hasta"] = _texto_momento_solape(hasta, clase_salida)
        nueva["solape (minutos)"] = _minutos_texto(minutos)
        nueva["solape (días)"] = round(minutos / 1440, 4)
        nueva["solape"] = _minutos_texto(minutos)
        filas_parejas.append(nueva)
    return particionar(
        Tabla(tuple(columnas_lista), filas_parejas),
        errores_previos=tuple(errores),
        avisos=tuple(avisos),
        descartadas=sin_solape,
    )


def _decimal_llano(valor: object, papel: str) -> Decimal:
    """Número escrito por el usuario («1.234,56») como Decimal exacto."""
    if isinstance(valor, bool) or valor is None or (isinstance(valor, str) and not valor.strip()):
        raise ValueError(f"Escribe {papel}, por ejemplo 1.234,56.")
    try:
        convertido = convertir(valor, "numero")  # type: ignore[arg-type]
    except ValueError as exc:
        raise ValueError(f"«{valor}» no es un importe válido para {papel}.") from exc
    assert isinstance(convertido, int | float)
    return Decimal(str(convertido))


def _peso_decimal(valor: object, tipo: str) -> Decimal:
    """Peso de una fila como Decimal; la duración cuenta en minutos."""
    convertido = convertir(valor, "duracion" if tipo == "duracion" else "numero")  # type: ignore[arg-type]
    assert isinstance(convertido, int | float)
    return Decimal(str(convertido))


def _numero_sin_ceros(cantidad: Decimal) -> str:
    """Decimal en llano sin ceros de más: «1.234,5», «3»."""
    texto = format(cantidad.normalize(), "f")
    entero, _, decimales = texto.partition(".")
    signo = "-" if entero.startswith("-") else ""
    entero = entero.lstrip("-")
    agrupado = f"{int(entero):,}".replace(",", ".") if entero else "0"
    return f"{signo}{agrupado}" + (f",{decimales}" if decimales else "")


def _repartir_total(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Repartir un total»: prorrateo proporcional exacto al céntimo.

    Cada grupo (o toda la tabla) reparte su total según el peso de
    cada fila. Método del mayor resto, determinista: cada parte se
    trunca al céntimo y los céntimos que faltan van, de uno en uno, a
    las filas con mayor resto; en empate, a la de mayor peso y, si
    sigue el empate, a la primera en el orden de llegada. Así las
    partes suman exactamente el total, también con total negativo
    (se reparte el valor absoluto y se aplica el signo). Peso cero
    recibe cero; peso vacío, negativo o no numérico, grupo vacío y
    total vacío o en conflicto dentro del grupo van a error con su
    motivo y no entran en el reparto. Si los pesos suman cero y el
    total no es cero, el grupo entero va a error: no se inventa un
    reparto a partes iguales.
    """
    tabla = entradas[0]
    grupos = _lista_columnas(tabla, parametros.get("columnas_grupo"), "columnas de grupo")
    columna_peso = _columna_existente(tabla, parametros.get("columna_peso"), "columna de peso")
    peso_nombre = columna_peso.nombre
    origen = parametros.get("origen_total") or "fijo"
    if origen not in ("fijo", "columna"):
        raise ValueError(
            "Elige de dónde sale el total: un importe fijo o una "
            "columna con el total de cada grupo."
        )
    total_fijo: Decimal | None = None
    total_nombre: str | None = None
    if origen == "fijo":
        total_fijo = _decimal_llano(parametros.get("total_fijo"), "el importe total a repartir")
    else:
        total_nombre = _columna_existente(
            tabla, parametros.get("columna_total"), "columna con el total de cada grupo"
        ).nombre
        if total_nombre == peso_nombre:
            raise ValueError(
                f"«{total_nombre}» no puede ser a la vez el peso y el "
                "total: el peso dice cuánto le toca a cada fila y el "
                "total es lo que se reparte entre todas."
            )
    if peso_nombre in grupos or (total_nombre is not None and total_nombre in grupos):
        raise ValueError(
            "El peso y el total no pueden ser también grupo: el grupo "
            "es entre quiénes se reparte (el centro, el mes), no cuánto."
        )
    nombre_pedido = parametros.get("nombre_parte")
    if nombre_pedido is not None and not isinstance(nombre_pedido, str):
        raise ValueError("El nombre de la columna con la parte debe ser un texto.")
    usados = set(tabla.nombres())
    nombre_parte = _nombre_libre((nombre_pedido or "").strip() or "parte del total", usados)
    usados.add(nombre_parte)
    nombre_pct = _nombre_libre(f"{nombre_parte} (%)", usados)
    usados.add(nombre_pct)
    nombre_explicacion = _nombre_libre("cómo se ha repartido", usados)

    # Primera pasada: filas utilizables agrupadas, resto a error.
    errores: list[tuple[int, FilaError]] = []
    # grupo -> [(nº fila, fila, peso, total de su fila o None)]
    por_grupo: dict[tuple, list[tuple[int, dict, Decimal, Decimal | None]]] = {}
    for numero, fila in enumerate(tabla.filas, start=1):
        if grupos and any(es_vacio(fila.get(nombre)) for nombre in grupos):
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        tuple(n for n in grupos if es_vacio(fila.get(n))),
                        "El grupo está vacío: sin saber a qué grupo "
                        "pertenece esta fila no se sabe qué total le toca repartir.",
                    ),
                )
            )
            continue
        crudo_peso = fila.get(peso_nombre)
        if es_vacio(crudo_peso):
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (peso_nombre,),
                        f"El peso está vacío en «{peso_nombre}»: sin "
                        "peso no se sabe qué parte le toca a esta fila.",
                    ),
                )
            )
            continue
        try:
            peso = _peso_decimal(crudo_peso, columna_peso.tipo)
        except ValueError:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (peso_nombre,),
                        f"«{crudo_peso}» no es un peso válido en "
                        f"«{peso_nombre}»: el peso debe ser un número "
                        "(metros, horas, importe…); esa fila no entra en el reparto.",
                    ),
                )
            )
            continue
        if peso < 0:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (peso_nombre,),
                        f"El peso es negativo ({_numero_sin_ceros(peso)}) "
                        f"en «{peso_nombre}»: un peso negativo no tiene "
                        "sentido al repartir; revisa si ese valor debería "
                        "ser positivo o ir en otro grupo.",
                    ),
                )
            )
            continue
        total_fila: Decimal | None = None
        if total_nombre is not None:
            crudo_total = fila.get(total_nombre)
            if es_vacio(crudo_total):
                errores.append(
                    (
                        numero,
                        FilaError(
                            dict(fila),
                            (total_nombre,),
                            f"El total está vacío en «{total_nombre}»: "
                            "sin el total de su grupo no se sabe qué "
                            "repartir a esta fila.",
                        ),
                    )
                )
                continue
            try:
                total_fila = _peso_decimal(crudo_total, "numero")
            except ValueError:
                errores.append(
                    (
                        numero,
                        FilaError(
                            dict(fila),
                            (total_nombre,),
                            f"«{crudo_total}» no es un total válido en "
                            f"«{total_nombre}»: el total debe ser un importe.",
                        ),
                    )
                )
                continue
        clave = tuple(_clave_union(fila.get(nombre)) for nombre in grupos)
        por_grupo.setdefault(clave, []).append((numero, dict(fila), peso, total_fila))

    avisos: list[str] = []
    partes: dict[int, tuple[Decimal, Decimal, str]] = {}
    filas_repartidas = 0
    ajustes = 0
    con_peso_cero = 0
    totales_repartidos: list[Decimal] = []
    for miembros in por_grupo.values():
        if total_nombre is not None:
            distintos = sorted({miembro[3] for miembro in miembros if miembro[3] is not None})
            if len(distintos) > 1:
                lista = ", ".join(_dinero_texto(total) for total in distintos)
                for numero, fila, _peso, _total in miembros:
                    errores.append(
                        (
                            numero,
                            FilaError(
                                fila,
                                (total_nombre,),
                                f"En este grupo hay totales distintos en "
                                f"«{total_nombre}» ({lista}): todas las "
                                "filas del grupo deben traer el mismo "
                                "total para poder repartirlo; revisa cuál es el bueno.",
                            ),
                        )
                    )
                continue
            total = distintos[0] if distintos else Decimal(0)
        else:
            assert total_fijo is not None
            total = total_fijo
        if total and total.adjusted() > 17:
            raise ValueError(
                "El total a repartir es demasiado grande para repartirlo "
                "al céntimo sin perder exactitud: no cabe como importe. "
                "Trabaja en otra unidad (miles o millones) antes de repartir."
            )
        with localcontext() as contexto:
            contexto.prec = 60
            total_centimos = int((abs(total) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        total_redondeado = Decimal(total_centimos) / 100
        if total < 0:
            total_redondeado = -total_redondeado
        if total_redondeado != total:
            avisos.append(
                f"El total {_numero_sin_ceros(total)} se ha redondeado "
                f"al céntimo ({_dinero_texto(total_redondeado)}) para "
                "poder repartirlo exacto; las partes suman el total redondeado."
            )
        suma_pesos = sum((miembro[2] for miembro in miembros), Decimal(0))
        if suma_pesos == 0 and total_centimos != 0:
            for numero, fila, _peso, _total in miembros:
                errores.append(
                    (
                        numero,
                        FilaError(
                            fila,
                            (peso_nombre,),
                            f"Los pesos de este grupo suman cero y hay "
                            f"{_dinero_texto(total_redondeado)} que "
                            "repartir: sin peso en ninguna fila no hay "
                            "forma de saber qué parte le toca a cada "
                            "una. Revisa la columna de peso; no se ha "
                            "repartido a partes iguales por nuestra cuenta.",
                        ),
                    )
                )
            continue
        signo = -1 if total < 0 else 1
        # Mayor resto determinista sobre el valor absoluto en céntimos.
        calculo: list[tuple[int, dict, Decimal, int, Decimal]] = []
        for numero, fila, peso, _total in miembros:
            exacta = Decimal(total_centimos) * peso / suma_pesos if suma_pesos else Decimal(0)
            base = int(exacta)  # exacta >= 0: truncar es redondear hacia abajo.
            calculo.append((numero, fila, peso, base, exacta - base))
        faltan = total_centimos - sum(item[3] for item in calculo)
        orden_ajuste = sorted(
            (item for item in calculo if item[2] > 0),
            key=lambda item: (-item[4], -item[2], item[0]),
        )
        con_ajuste = {item[0] for item in orden_ajuste[:faltan]}
        ajustes += len(con_ajuste)
        totales_repartidos.append(total_redondeado)
        for numero, _fila, peso, base, _resto in calculo:
            centimos = signo * (base + (1 if numero in con_ajuste else 0))
            parte = Decimal(centimos) / 100
            porcentaje = peso / suma_pesos * 100 if suma_pesos else Decimal(0)
            explicacion = (
                f"peso {_numero_sin_ceros(peso)} de {_numero_sin_ceros(suma_pesos)} "
                f"({f'{porcentaje:.2f}'.replace('.', ',')} %): le tocan "
                f"{_dinero_texto(parte)} de {_dinero_texto(total_redondeado)}"
            )
            if numero in con_ajuste:
                explicacion += ", con el ajuste de un céntimo para que la suma cuadre al céntimo"
            if peso == 0:
                con_peso_cero += 1
                explicacion += "; peso cero, parte cero"
            partes[numero] = (parte, porcentaje, explicacion + ".")
            filas_repartidas += 1

    if grupos:
        avisos.insert(
            0,
            f"Reparto por grupo: {len(totales_repartidos)} "
            f"{'grupo' if len(totales_repartidos) == 1 else 'grupos'}, "
            f"{filas_repartidas} filas según «{peso_nombre}»; en cada "
            "grupo las partes suman exactamente su total, al céntimo.",
        )
    elif totales_repartidos:
        avisos.insert(
            0,
            f"Reparto: {_dinero_texto(totales_repartidos[0])} entre "
            f"{filas_repartidas} filas según «{peso_nombre}»; las "
            "partes suman exactamente el total, al céntimo.",
        )
    if ajustes:
        avisos.append(
            f"Ajuste de un céntimo en {ajustes} "
            f"{'fila' if ajustes == 1 else 'filas'} (la de mayor resto "
            "al redondear) para que la suma cuadre al céntimo; viene "
            "dicho en la explicación de cada una."
        )
    if con_peso_cero:
        avisos.append(
            f"{con_peso_cero} {'fila' if con_peso_cero == 1 else 'filas'} "
            "con peso cero recibe cero, como toca."
            if con_peso_cero == 1
            else f"{con_peso_cero} filas con peso cero reciben cero, como toca."
        )
    if errores:
        avisos.append(
            f"{len(errores)} {'fila' if len(errores) == 1 else 'filas'} "
            "en la salida de error con su motivo: no han entrado en el "
            "reparto, que se ha hecho entre las demás."
        )

    columnas = tabla.columnas + (
        Columna(nombre_parte, "numero"),
        Columna(nombre_pct, "porcentaje"),
        Columna(nombre_explicacion, "texto"),
    )
    filas = []
    for numero, fila in enumerate(tabla.filas, start=1):
        if numero not in partes:
            continue
        parte, porcentaje, explicacion = partes[numero]
        nueva = dict(fila)
        nueva[nombre_parte] = float(parte)
        nueva[nombre_pct] = float(porcentaje.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
        nueva[nombre_explicacion] = explicacion
        filas.append(nueva)
    return particionar(
        Tabla(columnas, filas),
        errores_previos=tuple(error for _numero, error in sorted(errores)),
        avisos=tuple(avisos),
    )


def _decimal_serie(valor: object, tipo: str) -> Decimal:
    """Valor de la serie como Decimal exacto; duración en minutos."""
    convertido = convertir(valor, "duracion" if tipo == "duracion" else "numero")  # type: ignore[arg-type]
    assert isinstance(convertido, int | float)
    return Decimal(str(convertido))


def _salida_serie(cantidad: Decimal, *, redondear: bool = False) -> int | float:
    """Decimal como número de celda, sin ruido binario de más."""
    if redondear:
        with localcontext() as contexto:
            contexto.prec = max(60, len(cantidad.as_tuple().digits) + 20)
            cantidad = cantidad.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    if cantidad == cantidad.to_integral_value():
        return int(cantidad)
    return float(cantidad.normalize())


def _acumulado_media_movil(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Acumulado y media móvil»: serie ordenada por grupo y fecha.

    Cada grupo se ordena por fecha con orden estable (misma fecha,
    orden de llegada) y cada fila lleva el acumulado hasta ella, la
    suma y la media de su ventana reciente y la variación desde la
    fila anterior del grupo. La ventana puede ser de filas (la actual
    y las N-1 anteriores presentes), de días calendario (hoy y los
    N-1 días anteriores) o de meses calendario (este mes y los N-1
    anteriores). Los huecos no se inventan: un periodo sin fila no
    aparece a cero y la ventana cuenta solo filas presentes; el
    aviso declara cuántos periodos faltan entre la primera y la
    última fecha cuando la ventana es de días o de meses. Fila sin
    grupo, sin fecha válida o sin valor válido va a error con su
    motivo y no entra en ningún cálculo.
    """
    tabla = entradas[0]
    grupos = _lista_columnas(tabla, parametros.get("columnas_grupo"), "columnas de grupo")
    fecha_nombre = _columna_existente(
        tabla, parametros.get("columna_fecha"), "columna con la fecha"
    ).nombre
    columna_valor = _columna_existente(tabla, parametros.get("columna_valor"), "columna del valor")
    valor_nombre = columna_valor.nombre
    if fecha_nombre == valor_nombre:
        raise ValueError(
            f"«{fecha_nombre}» no puede ser a la vez la fecha y el "
            "valor: la fecha ordena la serie y el valor es lo que se acumula."
        )
    if fecha_nombre in grupos or valor_nombre in grupos:
        raise ValueError(
            "La fecha y el valor no pueden ser también grupo: el "
            "grupo es de quién es la serie (la tienda, el cliente), "
            "no cuándo ni cuánto."
        )
    ventana_tipo = parametros.get("ventana_tipo") or "filas"
    if ventana_tipo not in ("filas", "dias", "meses"):
        raise ValueError(
            "Elige la ventana reciente: las últimas filas, los últimos días o los últimos meses."
        )
    crudo_n = parametros.get("ventana_n")
    if crudo_n is None or (isinstance(crudo_n, str) and not crudo_n.strip()):
        crudo_n = 3
    try:
        n_decimal = _decimal_serie(crudo_n, "numero")
    except ValueError as exc:
        raise ValueError(
            "Escribe cuántas filas, días o meses lleva la ventana, por ejemplo 3."
        ) from exc
    if n_decimal != n_decimal.to_integral_value() or not 1 <= n_decimal <= 10_000:
        raise ValueError(
            "La ventana debe ser un número entero entre 1 y 10.000 "
            "filas, días o meses; por ejemplo, 3 para los últimos 3 meses."
        )
    ventana_n = int(n_decimal)

    errores: list[tuple[int, FilaError]] = []
    # grupo -> [(nº llegada, fila, momento, valor)] en orden de llegada.
    por_grupo: dict[tuple, list[tuple[int, dict, datetime, Decimal]]] = {}
    for numero, fila in enumerate(tabla.filas, start=1):
        if grupos and any(es_vacio(fila.get(nombre)) for nombre in grupos):
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        tuple(n for n in grupos if es_vacio(fila.get(n))),
                        "El grupo está vacío: sin saber de quién es "
                        "esta fila no se sabe en qué serie va su acumulado.",
                    ),
                )
            )
            continue
        cruda_fecha = fila.get(fecha_nombre)
        if es_vacio(cruda_fecha):
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (fecha_nombre,),
                        f"La fecha está vacía en «{fecha_nombre}»: sin "
                        "fecha no se sabe dónde va esta fila en la serie.",
                    ),
                )
            )
            continue
        try:
            momento, clase = _momento_solape(cruda_fecha)  # type: ignore[arg-type]
            if clase == "hora":
                raise ValueError("solo hora")
        except ValueError:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (fecha_nombre,),
                        f"«{cruda_fecha}» no es una fecha válida en "
                        f"«{fecha_nombre}»: esa fila no puede entrar en la serie.",
                    ),
                )
            )
            continue
        crudo_valor = fila.get(valor_nombre)
        if es_vacio(crudo_valor):
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (valor_nombre,),
                        f"El valor está vacío en «{valor_nombre}»: no "
                        "se inventa un cero, así que esa fila no entra "
                        "en el acumulado ni en la ventana.",
                    ),
                )
            )
            continue
        try:
            valor = _decimal_serie(crudo_valor, columna_valor.tipo)
        except ValueError:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (valor_nombre,),
                        f"«{crudo_valor}» no es un valor válido en "
                        f"«{valor_nombre}»: el valor debe ser un número "
                        "para poder acumularlo.",
                    ),
                )
            )
            continue
        clave = tuple(_clave_union(fila.get(nombre)) for nombre in grupos)
        por_grupo.setdefault(clave, []).append((numero, dict(fila), momento, valor))

    unidad = {"filas": "filas", "dias": "días", "meses": "meses"}[ventana_tipo]
    etiqueta_ventana = (
        "última fila"
        if ventana_n == 1 and ventana_tipo == "filas"
        else "último día"
        if ventana_n == 1 and ventana_tipo == "dias"
        else "último mes"
        if ventana_n == 1
        else f"últimas {ventana_n} filas"
        if ventana_tipo == "filas"
        else f"últimos {ventana_n} {unidad}"
    )
    usados = set(tabla.nombres())
    nombre_acumulado = _nombre_libre(f"acumulado de {valor_nombre}", usados)
    usados.add(nombre_acumulado)
    nombre_suma = _nombre_libre(f"suma {etiqueta_ventana}", usados)
    usados.add(nombre_suma)
    nombre_media = _nombre_libre(f"media {etiqueta_ventana}", usados)
    usados.add(nombre_media)
    nombre_variacion = _nombre_libre("variación desde la fila anterior", usados)
    usados.add(nombre_variacion)
    nombre_variacion_pct = _nombre_libre("variación desde la fila anterior (%)", usados)
    usados.add(nombre_variacion_pct)
    nombre_en_ventana = _nombre_libre("filas en la ventana", usados)

    tipo_valor = columna_valor.tipo
    tipo_media = "numero" if tipo_valor == "entero" else tipo_valor
    columnas = tabla.columnas + (
        Columna(nombre_acumulado, tipo_valor),
        Columna(nombre_suma, tipo_valor),
        Columna(nombre_media, tipo_media),
        Columna(nombre_variacion, tipo_media),
        Columna(nombre_variacion_pct, "porcentaje"),
        Columna(nombre_en_ventana, "entero"),
    )

    def inicio_ventana(momento: datetime) -> datetime:
        """Primer instante incluido en la ventana de días o meses."""
        if ventana_tipo == "dias":
            return datetime.combine(
                momento.date() - timedelta(days=ventana_n - 1), datetime.min.time()
            )
        anno = momento.year
        mes = momento.month - (ventana_n - 1)
        while mes < 1:
            mes += 12
            anno -= 1
        return datetime(anno, mes, 1)

    filas: list[dict] = []
    huecos = 0
    fechas_repetidas = 0
    sin_porcentaje = 0
    for miembros in por_grupo.values():
        # Orden estable: fecha y, a igual fecha, orden de llegada.
        ordenados = sorted(miembros, key=lambda item: (item[2], item[0]))
        if ventana_tipo == "meses" and ordenados:
            presentes = {(item[2].year, item[2].month) for item in ordenados}
            primero = min(presentes)
            ultimo = max(presentes)
            total_meses = (ultimo[0] - primero[0]) * 12 + ultimo[1] - primero[1] + 1
            huecos += total_meses - len(presentes)
        elif ventana_tipo == "dias" and ordenados:
            presentes_dias = {item[2].date() for item in ordenados}
            huecos += (max(presentes_dias) - min(presentes_dias)).days + 1 - len(presentes_dias)
        fechas_repetidas += len(ordenados) - len({item[2] for item in ordenados})
        acumulado = Decimal(0)
        anterior: Decimal | None = None
        for posicion, (_numero, fila, momento, valor) in enumerate(ordenados):
            with localcontext() as contexto:
                contexto.prec = max(
                    60,
                    len(acumulado.as_tuple().digits)
                    + len(valor.as_tuple().digits)
                    + abs(acumulado.as_tuple().exponent)
                    + abs(valor.as_tuple().exponent)
                    + 20,
                )
                acumulado += valor
            if ventana_tipo == "filas":
                ventana = ordenados[max(0, posicion - ventana_n + 1) : posicion + 1]
            else:
                desde = inicio_ventana(momento)
                ventana = [item for item in ordenados[: posicion + 1] if item[2] >= desde]
            with localcontext() as contexto:
                contexto.prec = max(
                    60,
                    sum(
                        len(item[3].as_tuple().digits) + abs(item[3].as_tuple().exponent)
                        for item in ventana
                    )
                    + 20,
                )
                suma_ventana = sum((item[3] for item in ventana), Decimal(0))
                media_ventana = suma_ventana / len(ventana)
            nueva = dict(fila)
            nueva[nombre_acumulado] = _salida_serie(acumulado)
            nueva[nombre_suma] = _salida_serie(suma_ventana)
            nueva[nombre_media] = _salida_serie(media_ventana, redondear=True)
            if anterior is None:
                nueva[nombre_variacion] = None
                nueva[nombre_variacion_pct] = None
            else:
                with localcontext() as contexto:
                    contexto.prec = max(
                        60,
                        len(valor.as_tuple().digits)
                        + len(anterior.as_tuple().digits)
                        + abs(valor.as_tuple().exponent)
                        + abs(anterior.as_tuple().exponent)
                        + 20,
                    )
                    variacion = valor - anterior
                    variacion_pct = variacion / abs(anterior) * 100 if anterior else None
                nueva[nombre_variacion] = _salida_serie(variacion)
                if anterior == 0:
                    nueva[nombre_variacion_pct] = None
                    sin_porcentaje += 1
                else:
                    nueva[nombre_variacion_pct] = _salida_serie(variacion_pct, redondear=True)
            nueva[nombre_en_ventana] = len(ventana)
            filas.append(nueva)
            anterior = valor

    avisos = [
        f"Serie ordenada por {'grupo y ' if grupos else ''}fecha: "
        f"{len(filas)} filas en {len(por_grupo)} "
        f"{'grupo' if len(por_grupo) == 1 else 'grupos'}, acumulado "
        f"de «{valor_nombre}» y suma y media de {etiqueta_ventana} "
        "incluida la fila actual."
    ]
    if huecos:
        periodo = (
            "mes"
            if huecos == 1 and ventana_tipo == "meses"
            else "día"
            if huecos == 1
            else "meses"
            if ventana_tipo == "meses"
            else "días"
        )
        avisos.append(
            f"Hay huecos: {'falta' if huecos == 1 else 'faltan'} "
            f"{huecos} {periodo} entre la primera "
            "y la última fecha de su grupo. No se han inventado filas "
            "a cero: la ventana y la variación cuentan solo las filas presentes."
        )
    elif ventana_tipo == "filas":
        avisos.append(
            "La ventana cuenta filas presentes: si falta un periodo "
            "en tus datos no se inventa una fila a cero."
        )
    if fechas_repetidas:
        avisos.append(
            f"{fechas_repetidas} "
            f"{'fila comparte' if fechas_repetidas == 1 else 'filas comparten'} "
            "fecha con otra de su grupo: conservan el orden en que "
            "llegaron y cada una acumula sobre la anterior."
        )
    if sin_porcentaje:
        avisos.append(
            f"En {sin_porcentaje} "
            f"{'fila' if sin_porcentaje == 1 else 'filas'} la variación "
            "en porcentaje queda vacía porque la fila anterior valía "
            "cero: dividir entre cero no da un porcentaje honesto."
        )
    if errores:
        avisos.append(
            f"{len(errores)} {'fila' if len(errores) == 1 else 'filas'} "
            "en la salida de error con su motivo: no han entrado en la serie."
        )
    return particionar(
        Tabla(columnas, filas),
        errores_previos=tuple(error for _numero, error in sorted(errores)),
        avisos=tuple(avisos),
    )


def _ultima_fila_grupo(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Quedarse con la última fila de cada grupo»: una por grupo.

    Dentro de cada grupo gana el valor más alto de la columna de
    orden (modo «ultima») o el más bajo (modo «primera»): fecha,
    fecha con hora, hora, número, porcentaje o duración. Si varias
    filas empatan en el valor ganador, el parámetro ``empates``
    decide a la vista: «conservar» (por defecto) se queda con todas
    las empatadas, «primera_llegada» o «ultima_llegada» se queda con
    una según el orden en que llegaron; en los tres casos el aviso
    cuenta los grupos con empate. Nunca se elige una empatada en
    silencio. Fila sin grupo (con grupo elegido) o sin valor válido
    en la columna de orden va a error con su motivo y no compite.
    Las filas válidas que no ganan se cuentan en ``descartadas`` y
    la salida conserva el orden de llegada de las que se quedan.
    """
    tabla = entradas[0]
    grupos = _lista_columnas(tabla, parametros.get("columnas_grupo"), "columnas de grupo")
    columna_orden = _columna_existente(
        tabla, parametros.get("columna_orden"), "columna que dice cuál es la última"
    )
    orden_nombre = columna_orden.nombre
    if orden_nombre in grupos:
        raise ValueError(
            f"«{orden_nombre}» no puede ser a la vez grupo y orden: "
            "el grupo dice de quién es la fila (el cliente) y el "
            "orden dice cuál manda (la fecha o el número)."
        )
    modo = parametros.get("modo") or "ultima"
    if modo not in ("ultima", "primera"):
        raise ValueError(
            "Elige qué fila se queda: la última (fecha o número más "
            "alto) o la primera (fecha o número más bajo)."
        )
    empates = parametros.get("empates") or "conservar"
    if empates not in ("conservar", "primera_llegada", "ultima_llegada"):
        raise ValueError(
            "Elige qué hacer si varias filas empatan: conservar "
            "todas las empatadas, quedarse con la primera que llegó "
            "o con la última que llegó."
        )

    errores: list[tuple[int, FilaError]] = []
    # grupo -> [(nº llegada, fila, clave de orden)] en orden de llegada.
    por_grupo: dict[tuple, list[tuple[int, dict, tuple]]] = {}
    validas = 0
    for numero, fila in enumerate(tabla.filas, start=1):
        if grupos and any(es_vacio(fila.get(nombre)) for nombre in grupos):
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        tuple(n for n in grupos if es_vacio(fila.get(n))),
                        "El grupo está vacío: sin saber de quién es "
                        "esta fila no se sabe contra cuáles compite "
                        "por ser la última de su grupo.",
                    ),
                )
            )
            continue
        crudo = fila.get(orden_nombre)
        if es_vacio(crudo):
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (orden_nombre,),
                        f"«{orden_nombre}» está vacío: sin fecha ni "
                        "número no se sabe si esta fila es la última "
                        "de su grupo, así que no compite.",
                    ),
                )
            )
            continue
        try:
            convertir(crudo, columna_orden.tipo)  # type: ignore[arg-type]
        except ValueError:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (orden_nombre,),
                        f"«{crudo}» no es un valor válido en "
                        f"«{orden_nombre}»: para decidir cuál es la "
                        "última de su grupo hace falta una fecha o "
                        "un número que se pueda comparar.",
                    ),
                )
            )
            continue
        validas += 1
        clave = tuple(
            _clave_historico(
                fila.get(nombre), tabla.columna(nombre).tipo if tabla.columna(nombre) else "texto"
            )
            for nombre in grupos
        )
        por_grupo.setdefault(clave, []).append(
            (numero, dict(fila), _clave_orden(crudo, columna_orden.tipo))
        )

    quedan: list[tuple[int, dict]] = []
    grupos_con_empate = 0
    filas_empatadas = 0
    for miembros in por_grupo.values():
        claves = [miembro[2] for miembro in miembros]
        ganadora = max(claves) if modo == "ultima" else min(claves)
        empatadas = [miembro for miembro in miembros if miembro[2] == ganadora]
        if len(empatadas) > 1:
            grupos_con_empate += 1
            filas_empatadas += len(empatadas)
        if empates == "conservar" or len(empatadas) == 1:
            elegidas = empatadas
        elif empates == "primera_llegada":
            elegidas = [empatadas[0]]
        else:
            elegidas = [empatadas[-1]]
        quedan.extend((numero, fila) for numero, fila, _clave in elegidas)

    quedan.sort(key=lambda item: item[0])
    filas = [fila for _numero, fila in quedan]
    descartadas = validas - len(filas)
    cual = "última" if modo == "ultima" else "primera"
    avisos = [
        f"Se ha quedado la {cual} fila de cada grupo según "
        f"«{orden_nombre}»: {len(filas)} "
        f"{'fila' if len(filas) == 1 else 'filas'} en "
        f"{len(por_grupo)} {'grupo' if len(por_grupo) == 1 else 'grupos'}"
        + (
            f" y {descartadas} "
            f"{'descartada' if descartadas == 1 else 'descartadas'} "
            "por no ser la elegida de su grupo."
            if descartadas
            else ", sin descartar ninguna."
        )
    ]
    if grupos_con_empate:
        if empates == "conservar":
            avisos.append(
                f"Empate en {grupos_con_empate} "
                f"{'grupo' if grupos_con_empate == 1 else 'grupos'}: "
                f"{filas_empatadas} filas comparten el valor "
                f"{'más alto' if modo == 'ultima' else 'más bajo'} "
                f"de «{orden_nombre}» y se han conservado todas, "
                "porque nada dice cuál manda. Si solo debe quedar "
                "una, elige en «Si varias filas empatan» quedarse "
                "con la primera o la última que llegó."
            )
        else:
            llegada = "primera" if empates == "primera_llegada" else "última"
            avisos.append(
                f"Empate en {grupos_con_empate} "
                f"{'grupo' if grupos_con_empate == 1 else 'grupos'}: "
                f"{filas_empatadas} filas compartían el valor "
                f"{'más alto' if modo == 'ultima' else 'más bajo'} "
                f"de «{orden_nombre}» y, como elegiste, se ha "
                f"quedado la {llegada} que llegó de cada grupo."
            )
    if errores:
        avisos.append(
            f"{len(errores)} {'fila' if len(errores) == 1 else 'filas'} "
            "en la salida de error con su motivo: no han competido "
            "por ser la elegida de su grupo."
        )
    return particionar(
        tabla.con_filas(filas),
        errores_previos=tuple(error for _numero, error in sorted(errores)),
        avisos=tuple(avisos),
        descartadas=descartadas,
    )


def _comparar_cantidades(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Comparar dos cantidades (arqueo)»: esperado contra real.

    La diferencia es real menos esperada y siempre queda escrita.
    Cero exacto es «cuadra»; diferencia distinta de cero dentro de
    la tolerancia declarada (céntimos o porcentaje de lo esperado,
    basta una) es «cuadra con diferencia de redondeo»; el resto es
    «no cuadra». Nunca se oculta una diferencia real ni se redondea
    a cero: el aviso cuenta cada estado y suma las diferencias
    aceptadas como redondeo, con signo y en valor absoluto. La
    tolerancia en porcentaje no perdona nada si lo esperado es cero.
    Cantidad vacía o no numérica va a error con su motivo.
    """
    tabla = entradas[0]
    esperada = _columna_existente(
        tabla, parametros.get("columna_esperada"), "columna de cantidad esperada"
    )
    real = _columna_existente(tabla, parametros.get("columna_real"), "columna de cantidad real")
    if esperada.nombre == real.nombre:
        raise ValueError(
            "La cantidad esperada y la real no pueden ser la misma "
            "columna: elige dos columnas distintas, por ejemplo la "
            "caja que debería haber y la contada."
        )
    centimos = _decimal_llano(
        parametros.get("tolerancia_centimos", 1), "la tolerancia de redondeo en céntimos"
    )
    porcentaje = _decimal_llano(
        parametros.get("tolerancia_porcentaje", 0), "la tolerancia en porcentaje"
    )
    if centimos < 0 or porcentaje < 0:
        raise ValueError(
            "La tolerancia no puede ser negativa: escribe 0 si solo quieres que cuadre lo exacto."
        )
    tolerancia = centimos / Decimal(100)

    usados = set(tabla.nombres())
    nombre_diferencia = _nombre_libre("diferencia", usados)
    usados.add(nombre_diferencia)
    nombre_porcentaje = _nombre_libre("diferencia %", usados)
    usados.add(nombre_porcentaje)
    nombre_estado = _nombre_libre("estado del arqueo", usados)
    tipo_diferencia = "porcentaje" if esperada.tipo == real.tipo == "porcentaje" else "numero"
    columnas = (
        *tabla.columnas,
        Columna(nombre_diferencia, tipo_diferencia),
        Columna(nombre_porcentaje, "porcentaje"),
        Columna(nombre_estado, "texto"),
    )

    filas: list[dict] = []
    errores: list[tuple[int, FilaError]] = []
    exactas = aceptadas = no_cuadran = 0
    suma_aceptadas = Decimal(0)
    suma_abs_aceptadas = Decimal(0)
    suma_no_cuadran = Decimal(0)
    for numero, fila in enumerate(tabla.filas, start=1):
        valores: dict[str, Decimal] = {}
        malas: list[str] = []
        motivos: list[str] = []
        for columna in (esperada, real):
            crudo = fila.get(columna.nombre)
            if es_vacio(crudo):
                malas.append(columna.nombre)
                motivos.append(f"«{columna.nombre}» está vacío")
                continue
            try:
                valor = _numero_o_none(crudo, columna.nombre)
            except ValueError:
                malas.append(columna.nombre)
                motivos.append(f"«{crudo}» en «{columna.nombre}» no es un número")
                continue
            assert valor is not None
            valores[columna.nombre] = valor
        if malas:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        tuple(malas),
                        "No se puede hacer el arqueo: "
                        + " y ".join(motivos)
                        + ". Sin las dos cantidades no se sabe si cuadra.",
                    ),
                )
            )
            continue
        esperado = valores[esperada.nombre]
        diferencia = valores[real.nombre] - esperado
        if diferencia == 0:
            estado = "cuadra"
            exactas += 1
        elif abs(diferencia) <= tolerancia or (
            porcentaje > 0
            and esperado != 0
            and abs(diferencia) <= abs(esperado) * porcentaje / Decimal(100)
        ):
            estado = "cuadra con diferencia de redondeo"
            aceptadas += 1
            suma_aceptadas += diferencia
            suma_abs_aceptadas += abs(diferencia)
        else:
            estado = "no cuadra"
            no_cuadran += 1
            suma_no_cuadran += diferencia
        nueva = dict(fila)
        nueva[nombre_diferencia] = _normalizar_numero(float(diferencia))
        nueva[nombre_porcentaje] = (
            _normalizar_numero(float(diferencia / abs(esperado) * 100)) if esperado != 0 else None
        )
        nueva[nombre_estado] = estado
        filas.append(nueva)

    avisos = [
        f"Arqueo de «{esperada.nombre}» contra «{real.nombre}»: "
        f"{exactas} {'cuadra' if exactas == 1 else 'cuadran'} exacto, "
        f"{aceptadas} con diferencia de redondeo dentro de la "
        f"tolerancia declarada y {no_cuadran} no "
        f"{'cuadra' if no_cuadran == 1 else 'cuadran'}, de "
        f"{len(filas)} {'fila comparada' if len(filas) == 1 else 'filas comparadas'}."
    ]
    if aceptadas:
        avisos.append(
            "Las diferencias aceptadas como redondeo suman "
            f"{_dinero_texto(suma_aceptadas)} con signo "
            f"({_dinero_texto(suma_abs_aceptadas)} en valor absoluto) "
            "y quedan escritas en la columna de diferencia: darlas "
            "por buenas no las borra."
        )
    if no_cuadran:
        avisos.append(
            "Las que no cuadran suman "
            f"{_dinero_texto(suma_no_cuadran)} de diferencia con "
            "signo (real menos esperada): revísalas antes de dar "
            "el arqueo por bueno."
        )
    if errores:
        avisos.append(
            f"{len(errores)} {'fila' if len(errores) == 1 else 'filas'} "
            "en la salida de error con su motivo: no han entrado "
            "en el arqueo."
        )
    return particionar(
        Tabla(columnas, filas),
        errores_previos=tuple(error for _numero, error in sorted(errores)),
        avisos=tuple(avisos),
    )


def _clave_unidad(texto: object) -> str | None:
    """Unidad escrita en una celda («Kilos», «m³», «litros») como clave.

    Sin acentos, sin espacios ni puntos y con los superíndices en
    cifra, para que «m ³», «m3» y «metros cúbicos» sean lo mismo.
    Lo que no se reconoce devuelve None: nunca se adivina.
    """
    if not isinstance(texto, str):
        return None
    limpio = unicodedata.normalize("NFKD", texto.strip().lower())
    limpio = "".join(c for c in limpio if not unicodedata.combining(c))
    limpio = limpio.replace("³", "3").replace("²", "2").replace("µ", "m")
    limpio = re.sub(r"[\s._/()-]+", "", limpio)
    if limpio in _UNIDADES:
        return limpio
    return _ALIAS_UNIDAD.get(limpio)


def _convertir_unidades(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Convertir unidades»: misma familia, factor exacto en Decimal.

    La unidad de origen es fija para todas las filas o viene en una
    columna, fila a fila. Solo se convierte dentro de la misma
    familia (masa, volumen, longitud, superficie, energía, tiempo);
    para lo demás la persona declara su factor («otra unidad» en el
    origen o en el destino) y la cantidad se multiplica por él, sin
    inventar nada si falta. La convertida sale en columna nueva
    «cantidad (destino)»; la original se conserva salvo que se pida
    lo contrario. Cantidad vacía o no numérica, unidad vacía,
    desconocida o de otra familia van a error con su motivo.
    """
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"), "columna con la cantidad")
    modo = parametros.get("modo_origen") or "fija"
    if modo not in ("fija", "columna"):
        raise ValueError(
            "Elige si la unidad de origen es la misma en todas las "
            "filas o viene en una columna, fila a fila."
        )
    destino = parametros.get("unidad_destino") or "kg"
    if destino != "propia" and destino not in _UNIDADES:
        raise ValueError(f"«{destino}» no es una unidad de la lista: elige una del desplegable.")
    origen_fijo = parametros.get("unidad_origen") or "g"
    if modo == "fija" and origen_fijo != "propia" and origen_fijo not in _UNIDADES:
        raise ValueError(
            f"«{origen_fijo}» no es una unidad de la lista: elige una del desplegable."
        )
    columna_unidad: Columna | None = None
    if modo == "columna":
        columna_unidad = _columna_existente(
            tabla, parametros.get("columna_unidad"), "columna con la unidad de cada fila"
        )
        if columna_unidad.nombre == columna.nombre:
            raise ValueError(
                f"«{columna.nombre}» no puede ser a la vez la cantidad "
                "y la unidad: elige la columna donde viene escrita la "
                "unidad de cada fila."
            )
    con_factor = destino == "propia" or (modo == "fija" and origen_fijo == "propia")
    factor: Decimal | None = None
    if con_factor:
        factor = _decimal_llano(
            parametros.get("factor_propio"), "tu factor de conversión, por ejemplo 12"
        )
        if factor <= 0:
            raise ValueError(
                "Tu factor tiene que ser mayor que cero: es por cuánto "
                "se multiplica la cantidad, por ejemplo 12 para pasar "
                "cajas de 12 a unidades."
            )
    elif modo == "fija":
        familia_origen = _UNIDADES[origen_fijo][1]
        familia_destino = _UNIDADES[destino][1]
        if familia_origen != familia_destino:
            raise ValueError(
                f"No se puede convertir de {_UNIDADES[origen_fijo][0]} "
                f"({familia_origen}) a {_UNIDADES[destino][0]} "
                f"({familia_destino}): son familias distintas. Si es "
                "una equivalencia tuya, elige «otra unidad» y declara "
                "tu factor."
            )
    conservar = parametros.get("conservar_original", True)
    if not isinstance(conservar, bool):
        conservar = bool(conservar)
    if destino == "propia":
        etiqueta_destino = str(parametros.get("nombre_unidad_propia") or "").strip() or "convertida"
    else:
        etiqueta_destino = _UNIDADES[destino][0]
    usados = set(tabla.nombres())
    nombre_nueva = _nombre_libre(f"{columna.nombre} ({etiqueta_destino})", usados)
    columnas = tuple(c for c in tabla.columnas if conservar or c.nombre != columna.nombre) + (
        Columna(nombre_nueva, "numero"),
    )

    filas: list[dict] = []
    errores: list[tuple[int, FilaError]] = []
    convertidas = 0
    for numero, fila in enumerate(tabla.filas, start=1):
        crudo = fila.get(columna.nombre)
        malas: list[str] = []
        motivos: list[str] = []
        cantidad: Decimal | None = None
        if es_vacio(crudo):
            malas.append(columna.nombre)
            motivos.append(f"«{columna.nombre}» está vacío")
        else:
            try:
                cantidad = _numero_o_none(crudo, columna.nombre)
            except ValueError:
                malas.append(columna.nombre)
                motivos.append(f"«{crudo}» en «{columna.nombre}» no es un número")
        clave_origen: str | None = None
        if factor is None:
            if modo == "fija":
                clave_origen = origen_fijo
            else:
                assert columna_unidad is not None
                texto_unidad = fila.get(columna_unidad.nombre)
                if es_vacio(texto_unidad):
                    malas.append(columna_unidad.nombre)
                    motivos.append(
                        f"«{columna_unidad.nombre}» está vacío y sin unidad "
                        "no se sabe de qué convertir"
                    )
                else:
                    clave_origen = _clave_unidad(texto_unidad)
                    if clave_origen is None:
                        malas.append(columna_unidad.nombre)
                        motivos.append(
                            f"«{texto_unidad}» en «{columna_unidad.nombre}» no es "
                            "una unidad conocida (g, kg, t, ml, l, m³, m, km, "
                            "m², ha, Wh, kWh, min, h…); si es una equivalencia "
                            "tuya, usa «otra unidad» con tu factor"
                        )
                    elif _UNIDADES[clave_origen][1] != _UNIDADES[destino][1]:
                        malas.append(columna_unidad.nombre)
                        motivos.append(
                            f"«{texto_unidad}» es de {_UNIDADES[clave_origen][1]} "
                            f"y el destino {_UNIDADES[destino][0]} es de "
                            f"{_UNIDADES[destino][1]}: no se convierte entre "
                            "familias distintas"
                        )
                        clave_origen = None
        if malas or cantidad is None:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        tuple(malas),
                        "No se puede convertir: " + " y ".join(motivos) + ".",
                    ),
                )
            )
            continue
        if factor is not None:
            convertido = cantidad * factor
        else:
            assert clave_origen is not None
            convertido = cantidad * _UNIDADES[clave_origen][2] / _UNIDADES[destino][2]
        nueva = dict(fila)
        if not conservar:
            nueva.pop(columna.nombre, None)
        nueva[nombre_nueva] = _normalizar_numero(float(convertido))
        filas.append(nueva)
        convertidas += 1

    if factor is not None:
        detalle = f"multiplicando por tu factor {_numero_sin_ceros(factor)}"
    elif modo == "fija":
        detalle = f"de {_UNIDADES[origen_fijo][0]} a {_UNIDADES[destino][0]}"
    else:
        assert columna_unidad is not None
        detalle = (
            f"desde la unidad de cada fila en «{columna_unidad.nombre}» a {_UNIDADES[destino][0]}"
        )
    avisos = [
        f"Convertidas {convertidas} de {len(tabla.filas)} "
        f"{'fila' if len(tabla.filas) == 1 else 'filas'} de "
        f"«{columna.nombre}» {detalle}, en la columna nueva "
        f"«{nombre_nueva}»"
        + ("." if conservar else f"; la columna original «{columna.nombre}» no se conserva.")
    ]
    if errores:
        avisos.append(
            f"{len(errores)} {'fila' if len(errores) == 1 else 'filas'} "
            "en la salida de error con su motivo: no se han convertido."
        )
    return particionar(
        Tabla(columnas, filas),
        errores_previos=tuple(error for _numero, error in sorted(errores)),
        avisos=tuple(avisos),
    )


def _vencimientos_caducidades(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Vencimientos y caducidades»: días que quedan y estado por fila.

    Referencia hoy en Europe/Madrid o la fecha escrita; umbrales
    «muy pronto» (7) y «próximo» (30) declarados en días. Orden por
    urgencia por defecto: lo más vencido primero, sin fecha al final,
    estable a igual días. Sin fecha queda marcada; fecha que no vale
    va a error con motivo. No envía alertas: es una lista.
    """
    tabla = entradas[0]
    columna = _columna_existente(
        tabla, parametros.get("columna"), "columna con la fecha de vencimiento"
    )
    cruda_referencia = parametros.get("fecha_referencia")
    if cruda_referencia is None or (
        isinstance(cruda_referencia, str) and cruda_referencia.strip().casefold() in ("", "hoy")
    ):
        referencia = _hoy()
    else:
        try:
            referencia = _fecha_de_valor(cruda_referencia)  # type: ignore[arg-type]
        except ValueError as exc:
            raise ValueError(
                f"La fecha de referencia «{cruda_referencia}» no es una "
                "fecha válida: escríbela como 31/12/2026 o déjala "
                "vacía para usar hoy."
            ) from exc
    urgente = _numero_parametro(parametros, "umbral_urgente", 7)
    proximo = _numero_parametro(parametros, "umbral_proximo", 30)
    if urgente < 0 or proximo < 0:
        raise ValueError(
            "Los umbrales de días no pueden ser negativos: «vence muy "
            "pronto» y «próximo» cuentan días desde la fecha de "
            "referencia."
        )
    if urgente > proximo:
        raise ValueError(
            f"«Vence muy pronto» ({urgente} días) no puede llegar más "
            f"lejos que «próximo» ({proximo} días): deja muy pronto "
            "en 7 y próximo en 30, por ejemplo."
        )
    ordenar = parametros.get("ordenar_urgencia", True)
    if not isinstance(ordenar, bool):
        ordenar = bool(ordenar)
    usados = set(tabla.nombres())
    nombre_dias = _nombre_libre("días restantes", usados)
    usados.add(nombre_dias)
    nombre_estado = _nombre_libre("estado del vencimiento", usados)
    columnas = tabla.columnas + (
        Columna(nombre_dias, "entero"),
        Columna(nombre_estado, "texto"),
    )

    filas: list[dict] = []
    errores: list[tuple[int, FilaError]] = []
    conteos = {
        "vencido": 0,
        "vence hoy": 0,
        "vence muy pronto": 0,
        "próximo": 0,
        "vigente": 0,
        "sin fecha": 0,
    }
    for numero, fila in enumerate(tabla.filas, start=1):
        crudo = fila.get(columna.nombre)
        nueva = dict(fila)
        if es_vacio(crudo):
            nueva[nombre_dias] = None
            nueva[nombre_estado] = "sin fecha"
            conteos["sin fecha"] += 1
            filas.append(nueva)
            continue
        try:
            vencimiento = _fecha_de_valor(crudo)
        except ValueError:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (columna.nombre,),
                        f"«{crudo}» en «{columna.nombre}» no es una "
                        "fecha válida y no se sabe si está vencido: "
                        "corrige la fecha o déjala vacía si no tiene.",
                    ),
                )
            )
            continue
        dias = (vencimiento - referencia).days
        if dias < 0:
            estado = "vencido"
        elif dias == 0:
            estado = "vence hoy"
        elif dias <= urgente:
            estado = "vence muy pronto"
        elif dias <= proximo:
            estado = "próximo"
        else:
            estado = "vigente"
        nueva[nombre_dias] = dias
        nueva[nombre_estado] = estado
        conteos[estado] += 1
        filas.append(nueva)

    if ordenar:
        # Urgencia: días restantes de menor a mayor; sin fecha, al
        # final. Estable: a igual días manda el orden de llegada.
        filas.sort(
            key=lambda f: (
                f[nombre_dias] is None,
                f[nombre_dias] if f[nombre_dias] is not None else 0,
            )
        )
    detalle = ", ".join(f"{conteos[estado]} {estado}" for estado in conteos if conteos[estado])
    avisos = [
        f"Vencimientos a {referencia.strftime('%d/%m/%Y')}: "
        + (detalle or "sin filas")
        + f", de {len(tabla.filas)} "
        f"{'fila' if len(tabla.filas) == 1 else 'filas'}"
        + ("; lista ordenada por urgencia." if ordenar else ".")
        + " Es una lista para mirar o exportar: no se ha enviado "
        "ninguna alerta."
    ]
    if conteos["sin fecha"]:
        avisos.append(
            f"{conteos['sin fecha']} sin fecha de vencimiento: quedan "
            "marcadas «sin fecha», no se les ha inventado ninguna."
        )
    if errores:
        avisos.append(
            f"{len(errores)} {'fila' if len(errores) == 1 else 'filas'} "
            "en la salida de error con su motivo: su fecha no vale."
        )
    return particionar(
        Tabla(columnas, filas),
        errores_previos=tuple(error for _numero, error in sorted(errores)),
        avisos=tuple(avisos),
    )


def _consumo_entre_lecturas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Consumo entre lecturas»: diferencia de lecturas acumuladas.

    Cada contador se ordena por fecha (estable a igual fecha) y cada
    fila lleva consumo del periodo, días, consumo por día y estado.
    La primera lectura no tiene consumo. Lectura que baja: a error
    con motivo por defecto y no entra (la siguiente resta de la
    última buena); reinicio declarado consume la lectura nueva
    entera; vuelta de dígitos suma hasta el tope más la nueva.
    Huecos: periodo largo queda con sus días, sin inventar filas.
    """
    tabla = entradas[0]
    grupos = _lista_columnas(tabla, parametros.get("columnas_grupo"), "columnas de contador")
    fecha_nombre = _columna_existente(
        tabla, parametros.get("columna_fecha"), "columna con la fecha de la lectura"
    ).nombre
    columna_lectura = _columna_existente(
        tabla, parametros.get("columna_lectura"), "columna con la lectura acumulada"
    )
    lectura_nombre = columna_lectura.nombre
    if fecha_nombre == lectura_nombre or fecha_nombre in grupos or lectura_nombre in grupos:
        raise ValueError(
            "El contador, la fecha y la lectura deben ser columnas "
            "distintas: el contador dice de quién, la fecha cuándo y "
            "la lectura cuánto marca."
        )
    si_baja = parametros.get("si_baja") or "error"
    if si_baja not in ("error", "reinicio", "vuelta"):
        raise ValueError(
            "Di qué pasa si una lectura baja: es un error, se cambió "
            "el contador (reinicio) o dio la vuelta a sus dígitos."
        )
    tope = None
    if si_baja == "vuelta":
        crudo_tope = parametros.get("tope_contador", 99999)
        try:
            tope = _decimal_serie(crudo_tope, "numero")
        except ValueError as exc:
            raise ValueError(
                "Escribe el tope del contador, por ejemplo 99999 si tiene 5 dígitos."
            ) from exc
        if tope <= 0:
            raise ValueError(
                "El tope del contador debe ser mayor que cero, por "
                "ejemplo 99999 en un contador de 5 dígitos."
            )

    errores: list[tuple[int, FilaError]] = []
    por_grupo: dict[tuple, list[tuple[int, dict, datetime, Decimal]]] = {}
    orden_grupos: list[tuple] = []
    for numero, fila in enumerate(tabla.filas, start=1):
        if grupos and any(es_vacio(fila.get(nombre)) for nombre in grupos):
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        tuple(n for n in grupos if es_vacio(fila.get(n))),
                        "El contador está vacío: sin saber de qué contador es "
                        "esta lectura no se sabe de cuál restarla.",
                    ),
                )
            )
            continue
        cruda_fecha = fila.get(fecha_nombre)
        if es_vacio(cruda_fecha):
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (fecha_nombre,),
                        f"La fecha está vacía en «{fecha_nombre}»: sin fecha no "
                        "se sabe dónde va esta lectura en la serie.",
                    ),
                )
            )
            continue
        try:
            momento, clase = _momento_solape(cruda_fecha)  # type: ignore[arg-type]
            if clase == "hora":
                raise ValueError("solo hora")
        except ValueError:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (fecha_nombre,),
                        f"«{cruda_fecha}» no es una fecha válida en "
                        f"«{fecha_nombre}»: esa lectura no puede entrar.",
                    ),
                )
            )
            continue
        cruda_lectura = fila.get(lectura_nombre)
        if es_vacio(cruda_lectura):
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (lectura_nombre,),
                        f"La lectura está vacía en «{lectura_nombre}»: no se "
                        "inventa un cero, así que esa fila no entra.",
                    ),
                )
            )
            continue
        try:
            lectura = _decimal_serie(cruda_lectura, columna_lectura.tipo)
        except ValueError:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (lectura_nombre,),
                        f"«{cruda_lectura}» en «{lectura_nombre}» no es un "
                        "número y no se puede restar de la lectura anterior.",
                    ),
                )
            )
            continue
        if lectura < 0:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (lectura_nombre,),
                        f"La lectura «{cruda_lectura}» en «{lectura_nombre}» es "
                        "negativa: un contador acumulado no marca negativo, "
                        "revisa si es un consumo ya calculado.",
                    ),
                )
            )
            continue
        clave = tuple(fila.get(nombre) for nombre in grupos)
        if clave not in por_grupo:
            por_grupo[clave] = []
            orden_grupos.append(clave)
        por_grupo[clave].append((numero, fila, momento, lectura))

    usados = set(tabla.nombres())
    nombre_consumo = _nombre_libre("consumo del periodo", usados)
    usados.add(nombre_consumo)
    nombre_dias = _nombre_libre("días del periodo", usados)
    usados.add(nombre_dias)
    nombre_por_dia = _nombre_libre("consumo por día", usados)
    usados.add(nombre_por_dia)
    nombre_estado = _nombre_libre("estado de la lectura", usados)
    columnas = tabla.columnas + (
        Columna(nombre_consumo, "numero"),
        Columna(nombre_dias, "numero"),
        Columna(nombre_por_dia, "numero"),
        Columna(nombre_estado, "texto"),
    )
    filas: list[dict] = []
    periodos = reinicios = vueltas = huecos = mismo_dia = 0
    total_consumo = Decimal(0)
    for clave in orden_grupos:
        serie = sorted(por_grupo[clave], key=lambda item: (item[2], item[0]))
        anterior: tuple[datetime, Decimal] | None = None
        for numero, fila, momento, lectura in serie:
            nueva = dict(fila)
            if anterior is None:
                nueva[nombre_consumo] = None
                nueva[nombre_dias] = None
                nueva[nombre_por_dia] = None
                nueva[nombre_estado] = "primera lectura"
                filas.append(nueva)
                anterior = (momento, lectura)
                continue
            momento_ant, lectura_ant = anterior
            dias = Decimal(str((momento - momento_ant).total_seconds())) / Decimal(86400)
            if lectura < lectura_ant and si_baja == "error":
                errores.append(
                    (
                        numero,
                        FilaError(
                            dict(fila),
                            (lectura_nombre,),
                            f"La lectura baja de {_numero_sin_ceros(lectura_ant)} a "
                            f"{_numero_sin_ceros(lectura)} en «{lectura_nombre}»: un "
                            "contador no baja solo. Si se cambió el contador o dio "
                            "la vuelta a sus dígitos, dilo en la opción del paso; "
                            "si no, corrige la lectura.",
                        ),
                    )
                )
                continue
            if lectura < lectura_ant and si_baja == "reinicio":
                consumo = lectura
                estado = "reinicio de contador"
                reinicios += 1
            elif lectura < lectura_ant and si_baja == "vuelta":
                assert tope is not None
                if lectura_ant > tope or lectura > tope:
                    errores.append(
                        (
                            numero,
                            FilaError(
                                dict(fila),
                                (lectura_nombre,),
                                f"La lectura supera el tope declarado "
                                f"({_numero_sin_ceros(tope)}): revisa el tope del "
                                "contador, porque así la vuelta no cuadra.",
                            ),
                        )
                    )
                    continue
                # Paso por el cero: un dígito más que el tope (99999 -> 100000).
                paso = Decimal(1)
                while paso <= tope:
                    paso *= 10
                consumo = (paso - lectura_ant) + lectura
                estado = "vuelta de contador"
                vueltas += 1
            else:
                consumo = lectura - lectura_ant
                estado = "normal"
            periodos += 1
            total_consumo += consumo
            if dias > 45:
                huecos += 1
            if dias == 0:
                mismo_dia += 1
            nueva[nombre_consumo] = _salida_serie(consumo)
            nueva[nombre_dias] = _salida_serie(dias)
            nueva[nombre_por_dia] = (
                _salida_serie(consumo / dias, redondear=True) if dias > 0 else None
            )
            nueva[nombre_estado] = estado
            filas.append(nueva)
            anterior = (momento, lectura)

    avisos = [
        f"Consumo entre lecturas: {periodos} "
        f"{'periodo' if periodos == 1 else 'periodos'} en "
        f"{len(orden_grupos)} {'contador' if len(orden_grupos) == 1 else 'contadores'}, "
        f"consumo total {_numero_sin_ceros(total_consumo)} según "
        f"«{lectura_nombre}»; la primera lectura de cada contador no "
        "tiene consumo, no se ha inventado desde cero."
    ]
    if reinicios:
        avisos.append(
            f"{reinicios} reinicio(s) de contador declarados: "
            "el consumo de ese periodo es la lectura nueva entera."
        )
    if vueltas:
        avisos.append(
            f"{vueltas} vuelta(s) de contador declaradas con tope "
            f"{_numero_sin_ceros(tope)}: consumo calculado pasando por cero."
        )
    if huecos:
        avisos.append(
            f"{huecos} periodo(s) de más de 45 días: posible hueco "
            "de lecturas; quedan con sus días reales, sin inventar filas."
        )
    if mismo_dia:
        avisos.append(
            f"{mismo_dia} periodo(s) de 0 días (dos lecturas el mismo "
            "momento): consumo por día vacío, no se divide entre cero."
        )
    if errores:
        avisos.append(
            f"{len(errores)} {'fila' if len(errores) == 1 else 'filas'} "
            "en la salida de error con su motivo: no han entrado "
            "en la serie."
        )
    return particionar(
        Tabla(columnas, filas),
        errores_previos=tuple(error for _numero, error in sorted(errores)),
        avisos=tuple(avisos),
    )


_FECHA_EN_TEXTO = re.compile(r"^(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})")


def _fecha_parametro(parametros: dict, clave: str, papel: str) -> date:
    """Fecha escrita en un parámetro, o error llano si falta o no vale."""
    crudo = parametros.get(clave)
    if crudo is None or (isinstance(crudo, str) and not crudo.strip()):
        raise ValueError(f"Escribe la fecha {papel} del calendario, por ejemplo 01/01/2027.")
    try:
        return _fecha_de_valor(crudo)  # type: ignore[arg-type]
    except ValueError as exc:
        raise ValueError(
            f"La fecha {papel} «{crudo}» no es una fecha válida: escríbela como 01/01/2027."
        ) from exc


def _texto_parametro(parametros: dict, clave: str, por_defecto: str = "") -> str:
    crudo = parametros.get(clave)
    if crudo is None:
        return por_defecto
    if not isinstance(crudo, str):
        raise ValueError(f"«{clave}» debe ser texto.")
    return crudo.strip()


def _festivos_declarados(texto: str) -> dict[date, list[tuple[str, str]]]:
    """Festivos y tramos escritos por la persona, día a día.

    Formato: entradas separadas por «;» o salto de línea, cada una
    «fecha nombre» o «fecha..fecha nombre» para un tramo de cierre.
    """
    por_dia: dict[date, list[tuple[str, str]]] = {}
    for entrada in re.split(r"[;\n]+", texto):
        entrada = entrada.strip()
        if not entrada:
            continue
        coincidencia = _FECHA_EN_TEXTO.match(entrada)
        if coincidencia is None:
            raise ValueError(
                f"«{entrada}» no empieza por una fecha: escribe cada "
                "festivo como «01/01/2027 Año Nuevo» y cada tramo "
                "como «01/08/2027..15/08/2027 Cierre», separados por «;»."
            )
        try:
            inicio = _fecha_de_valor(coincidencia.group(1))
        except ValueError as exc:
            raise ValueError(
                f"«{coincidencia.group(1)}» en los festivos no es una fecha válida."
            ) from exc
        resto = entrada[coincidencia.end() :].strip()
        fin = inicio
        tipo = "festivo"
        if resto.startswith(".."):
            resto = resto[2:].strip()
            coincidencia_fin = _FECHA_EN_TEXTO.match(resto)
            if coincidencia_fin is None:
                raise ValueError(
                    f"El tramo «{entrada}» no dice hasta qué fecha llega: "
                    "escríbelo como «01/08/2027..15/08/2027 Cierre»."
                )
            try:
                fin = _fecha_de_valor(coincidencia_fin.group(1))
            except ValueError as exc:
                raise ValueError(
                    f"«{coincidencia_fin.group(1)}» en el tramo no es una fecha válida."
                ) from exc
            resto = resto[coincidencia_fin.end() :].strip()
            tipo = "cierre"
            if fin < inicio:
                raise ValueError(
                    f"El tramo «{entrada}» termina antes de empezar: revisa las dos fechas."
                )
            if (fin - inicio).days > 366:
                raise ValueError(
                    f"El tramo «{entrada}» pasa de un año: divídelo o revisa las fechas."
                )
        nombre = resto or ("Cierre" if tipo == "cierre" else "Festivo")
        dia = inicio
        while dia <= fin:
            por_dia.setdefault(dia, []).append((tipo, nombre))
            dia += timedelta(days=1)
    return por_dia


def _crear_calendario(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Crear un calendario»: tabla visible con procedencia por fila.

    Mecanismo genérico del híbrido: estructura de dominio como dato
    (laboral, turnos, tarifario ilustrativo, escolar, ejercicio),
    festivos y tramos de la persona, sin contenido oficial precargado.
    """
    estructura = estructura_por_clave(
        _texto_parametro(parametros, "tipo_calendario", "laboral") or "laboral"
    )
    nombre = _texto_parametro(parametros, "nombre", "Mi calendario") or "Mi calendario"
    ambito = _texto_parametro(parametros, "ambito")
    desde = _fecha_parametro(parametros, "desde", "de inicio")
    hasta = _fecha_parametro(parametros, "hasta", "de fin")
    if hasta < desde:
        raise ValueError(
            f"El calendario termina el {hasta.strftime('%d/%m/%Y')} antes de "
            f"empezar el {desde.strftime('%d/%m/%Y')}: revisa las fechas."
        )
    dias = (hasta - desde).days + 1
    if estructura.clave == "tarifario" and dias > 366:
        raise ValueError(
            f"Un calendario tarifario de {dias} días serían {dias * 24} "
            "filas por horas: crea un año cada vez (366 días como mucho)."
        )
    if dias > 1827:
        raise ValueError(
            f"Un calendario de {dias} días pasa de cinco años: crea uno "
            "por año o por vigencia, como se revisan los festivos."
        )
    regla = _texto_parametro(parametros, "dias_laborables", "lunes_viernes")
    laborables_semana: set[int] | None = {
        "lunes_viernes": {0, 1, 2, 3, 4},
        "lunes_sabado": {0, 1, 2, 3, 4, 5},
        "todos": set(range(7)),
        "sin_declarar": None,
    }.get(regla, {0, 1, 2, 3, 4})
    festivos = _festivos_declarados(_texto_parametro(parametros, "festivos"))
    fuera = sum(1 for dia in festivos if dia < desde or dia > hasta)
    patron = [
        parte.strip()
        for parte in _texto_parametro(
            parametros,
            "patron_turnos",
            "mañana, mañana, tarde, tarde, noche, noche, descanso, descanso",
        ).split(",")
        if parte.strip()
    ]
    if estructura.clave == "turnos" and not patron:
        raise ValueError(
            "Escribe el patrón de turnos que se repite, por ejemplo "
            "«mañana, mañana, tarde, tarde, noche, noche, descanso, descanso»."
        )
    minutos_turno = _numero_parametro(parametros, "minutos_turno", 480)
    minutos_descanso = _numero_parametro(parametros, "minutos_descanso", 30)
    if minutos_turno < 0 or minutos_descanso < 0 or minutos_descanso > minutos_turno:
        raise ValueError(
            "Los minutos de turno y descanso no encajan: el descanso no "
            "puede pasar del turno ni ser negativo."
        )
    inicio_ejercicio = (7, 1)
    if estructura.clave == "ejercicio":
        crudo_inicio = _texto_parametro(parametros, "inicio_ejercicio", "01/07")
        partes = crudo_inicio.split("/")
        try:
            dia_inicio, mes_inicio = int(partes[0]), int(partes[1])
            date(2024, mes_inicio, dia_inicio)
        except (ValueError, IndexError) as exc:
            raise ValueError(
                f"«{crudo_inicio}» no dice cuándo empieza el ejercicio: "
                "escríbelo como día/mes, por ejemplo 01/07."
            ) from exc
        inicio_ejercicio = (mes_inicio, dia_inicio)
    fuente = _texto_parametro(parametros, "fuente") or "sin fuente declarada"
    version = _texto_parametro(parametros, "version", "1") or "1"
    vigencia = f"{desde.strftime('%d/%m/%Y')} a {hasta.strftime('%d/%m/%Y')}"

    columnas = (
        Columna("fecha", "fecha"),
        Columna("hora", "entero"),
        Columna("día de la semana", "texto"),
        Columna("nombre", "texto"),
        Columna("tipo", "texto"),
        Columna("ámbito", "texto"),
        Columna("es laborable", "si_no"),
        Columna("periodo", "texto"),
        Columna("turno", "texto"),
        Columna("minutos planificados", "entero"),
        Columna("calendario", "texto"),
        Columna("vigencia", "texto"),
        Columna("fuente", "texto"),
        Columna("versión", "texto"),
        Columna("notas", "texto"),
    )
    filas: list[dict] = []
    solapes = 0
    dias_festivos = 0
    for desplazamiento in range(dias):
        dia = desde + timedelta(days=desplazamiento)
        declarados = festivos.get(dia, [])
        if len(declarados) > 1:
            solapes += 1
        if declarados:
            dias_festivos += 1
        turno = ""
        minutos: int | None = None
        periodo = ""
        notas = ""
        if estructura.clave == "turnos":
            turno = patron[desplazamiento % len(patron)]
            es_laborable: bool | None = turno.casefold() != "descanso"
            minutos = minutos_turno - minutos_descanso if es_laborable else 0
            tipo_dia = "descanso" if not es_laborable else "turno"
        elif laborables_semana is None:
            es_laborable = None
            tipo_dia = "sin comprobar"
        else:
            es_laborable = dia.weekday() in laborables_semana
            tipo_dia = "laborable" if es_laborable else "no laborable"
        if estructura.clave == "escolar":
            periodo = TRIMESTRE_ESCOLAR_POR_MES[dia.month]
            notas = "Estructura escolar ilustrativa: ajusta los no lectivos a tu centro."
        if estructura.clave == "ejercicio":
            mes_inicio, dia_inicio = inicio_ejercicio
            anno = dia.year if (dia.month, dia.day) >= (mes_inicio, dia_inicio) else dia.year - 1
            meses = (dia.year - anno) * 12 + dia.month - mes_inicio
            if dia.day < dia_inicio:
                meses -= 1
            periodo = f"ejercicio {anno}-{anno + 1} · trimestre {meses // 3 + 1}"
        if declarados:
            # Festivo o cierre manda sobre la regla semanal y el turno
            # queda escrito: no se esconde ninguna de las dos cosas.
            es_laborable = False
            tipo_dia = declarados[0][0]
            if estructura.clave == "turnos":
                minutos = 0
            if len(declarados) > 1:
                notas = (
                    "Solape en este día: "
                    + " y ".join(f"{tipo} «{nombre_dia}»" for tipo, nombre_dia in declarados)
                    + "."
                )
        base = {
            "fecha": dia.isoformat(),
            "día de la semana": DIAS_SEMANA[dia.weekday()],
            "nombre": " + ".join(nombre_dia for _tipo, nombre_dia in declarados),
            "tipo": tipo_dia,
            "ámbito": ambito,
            "es laborable": es_laborable,
            "periodo": periodo,
            "turno": turno,
            "minutos planificados": minutos,
            "calendario": nombre,
            "vigencia": vigencia,
            "fuente": fuente,
            "versión": version,
            "notas": notas,
        }
        if estructura.clave == "tarifario":
            temporada = TEMPORADA_POR_MES[dia.month]
            for hora in range(24):
                fila = dict(base)
                fila["hora"] = hora
                fila["periodo"] = (
                    PERIODO_FESTIVO
                    if es_laborable is False
                    else PERIODO_TARIFARIO[(temporada, FRANJA_POR_HORA[hora])]
                )
                fila["notas"] = (
                    "Periodo ilustrativo, no normativo: sustituye esta "
                    "estructura por la tabla de tu tarifa y zona."
                )
                filas.append(fila)
        else:
            fila = dict(base)
            fila["hora"] = None
            filas.append(fila)
    avisos = [
        f"Calendario «{nombre}» creado: {len(filas)} "
        f"{'fila' if len(filas) == 1 else 'filas'} con vigencia {vigencia}"
        + (f", ámbito {ambito}" if ambito else "")
        + f", fuente: {fuente}, versión {version}. "
        f"{dias_festivos} días con festivo o cierre declarado."
    ]
    if estructura.ilustrativa:
        avisos.append(
            f"«{estructura.nombre}» es una estructura ilustrativa, no "
            "normativa: ajusta festivos, tramos y reglas a tu sitio "
            "antes de usarla para decidir o facturar."
        )
    if fuente == "sin fuente declarada":
        avisos.append(
            "Sin fuente declarada: el calendario lo dice en cada fila. "
            "Escribe de dónde salieron las fechas para poder defenderlo."
        )
    if solapes:
        avisos.append(
            f"{solapes} {'día con solape' if solapes == 1 else 'días con solape'} "
            "de festivos o tramos: la fila lleva todos los nombres y la nota lo dice."
        )
    if fuera:
        avisos.append(
            f"{fuera} {'festivo o tramo' if fuera == 1 else 'festivos o tramos'} "
            "fuera de la vigencia no han entrado en el calendario."
        )
    if laborables_semana is None and estructura.clave != "turnos":
        avisos.append(
            "Sin regla de días laborables declarada: cada día queda sin "
            "comprobar salvo festivo o cierre; no se ha supuesto lunes a viernes."
        )
    return particionar(Tabla(columnas, filas), avisos=tuple(avisos))


def _normalizar_nombre(texto: str) -> str:
    return "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto.strip().casefold())
        if not unicodedata.combining(caracter)
    )


def _columna_calendario(tabla: Tabla, *nombres: str) -> str | None:
    buscados = {_normalizar_nombre(nombre) for nombre in nombres}
    for columna in tabla.columnas:
        if _normalizar_nombre(columna.nombre) in buscados:
            return columna.nombre
    return None


def _laborable_de_calendario(fila: dict, columna: str | None, tipo: str) -> bool | None:
    if columna is not None and not es_vacio(fila.get(columna)):
        valor = fila[columna]
        if isinstance(valor, bool):
            return valor
        texto = _normalizar_nombre(str(valor))
        if texto in ("si", "true", "1", "laborable", "lectivo"):
            return True
        if texto in ("no", "false", "0", "no laborable", "festivo", "cierre"):
            return False
        return None
    texto_tipo = _normalizar_nombre(tipo)
    if texto_tipo in ("festivo", "cierre", "no laborable", "descanso", "no lectivo"):
        return False
    if texto_tipo in ("laborable", "lectivo", "turno"):
        return True
    return None


def _aplicar_calendario(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Aplicar un calendario»: marcar, excluir, desplazar o contar.

    El calendario puede ser el de «Crear un calendario» o uno
    importado por la persona. Fecha fuera de cobertura = sin
    comprobar; contradicción entre filas o capas = conflicto visible;
    nunca se elige en silencio ni se supone laborable.
    """
    datos, calendario = entradas
    columna = _columna_existente(
        datos, parametros.get("columna"), "columna con la fecha en tus datos"
    )
    cruda_fecha_cal = parametros.get("fecha_secundaria")
    if cruda_fecha_cal:
        columna_fecha_cal = _columna_existente(
            calendario, cruda_fecha_cal, "columna de fecha en el calendario"
        ).nombre
    else:
        encontrada = _columna_calendario(calendario, "fecha", "día", "dia")
        if encontrada is None:
            raise ValueError(
                "El calendario no tiene una columna «fecha»: elige cuál "
                "de sus columnas es la fecha de cada día."
            )
        columna_fecha_cal = encontrada
    col_nombre = _columna_calendario(calendario, "nombre")
    col_tipo = _columna_calendario(calendario, "tipo")
    col_laborable = _columna_calendario(calendario, "es laborable", "laborable")
    col_periodo = _columna_calendario(calendario, "periodo", "período")
    col_ambito = _columna_calendario(calendario, "ámbito", "ambito")
    col_hora = _columna_calendario(calendario, "hora")
    col_fuente = _columna_calendario(calendario, "fuente")
    col_version = _columna_calendario(calendario, "versión", "version")
    ambito = _texto_parametro(parametros, "ambito")
    if ambito and col_ambito is None:
        raise ValueError(
            f"Has pedido el ámbito «{ambito}» pero el calendario no "
            "tiene columna «ámbito» para distinguirlo."
        )
    modo = _texto_parametro(parametros, "modo", "marcar") or "marcar"
    if modo not in ("marcar", "excluir"):
        raise ValueError("Elige marcar los no laborables o excluirlos.")
    desplazar = _texto_parametro(parametros, "desplazar", "no") or "no"
    if desplazar not in ("no", "siguiente", "anterior"):
        raise ValueError("Elige sin desplazar, al siguiente laborable o al anterior.")
    cruda_hasta = parametros.get("columna_hasta")
    columna_hasta = (
        _columna_existente(datos, cruda_hasta, "columna de fecha final").nombre
        if cruda_hasta
        else None
    )

    # Índice del calendario: (fecha, hora o None) → entradas del día.
    indice: dict[tuple[date, int | None], list[dict]] = {}
    fechas_cal: list[date] = []
    filas_cal_invalidas = 0
    for fila in calendario.filas:
        if ambito and _normalizar_nombre(str(fila.get(col_ambito) or "")) != _normalizar_nombre(
            ambito
        ):
            continue
        cruda = fila.get(columna_fecha_cal)
        if es_vacio(cruda):
            filas_cal_invalidas += 1
            continue
        try:
            dia = _fecha_de_valor(cruda)
        except ValueError:
            filas_cal_invalidas += 1
            continue
        hora: int | None = None
        if col_hora is not None and not es_vacio(fila.get(col_hora)):
            try:
                hora = int(float(str(fila[col_hora]).replace(",", ".")))
            except ValueError:
                filas_cal_invalidas += 1
                continue
        tipo = str(fila.get(col_tipo) or "") if col_tipo else ""
        entrada = {
            "laborable": _laborable_de_calendario(fila, col_laborable, tipo),
            "nombre": str(fila.get(col_nombre) or "") if col_nombre else "",
            "tipo": tipo,
            "periodo": str(fila.get(col_periodo) or "") if col_periodo else "",
            "fuente": str(fila.get(col_fuente) or "") if col_fuente else "",
            "version": str(fila.get(col_version) or "") if col_version else "",
        }
        indice.setdefault((dia, hora), []).append(entrada)
        fechas_cal.append(dia)

    def estado_dia(dia: date, hora: int | None) -> tuple[str, dict | None]:
        """laborable / no laborable / sin comprobar / conflicto + entrada."""
        entradas_dia = indice.get((dia, hora))
        if entradas_dia is None and hora is not None:
            entradas_dia = indice.get((dia, None))
        if not entradas_dia:
            return "sin comprobar", None
        firmas = {
            (entrada["laborable"], entrada["tipo"], entrada["periodo"]) for entrada in entradas_dia
        }
        if len(firmas) > 1:
            return "conflicto en el calendario", entradas_dia[0]
        laborable = entradas_dia[0]["laborable"]
        if laborable is True:
            return "sí", entradas_dia[0]
        if laborable is False:
            return "no", entradas_dia[0]
        return "sin comprobar", entradas_dia[0]

    def laborable_en(dia: date) -> bool | None:
        estados = {
            estado_dia(dia, hora)[0] for (fecha_indice, hora) in indice if fecha_indice == dia
        }
        if estados == {"sí"}:
            return True
        if estados and estados <= {"no"}:
            return False
        return None

    usados = set(datos.nombres())
    nombre_laborable = _nombre_libre("es laborable", usados)
    usados.add(nombre_laborable)
    nombre_dia = _nombre_libre("nombre del día", usados)
    usados.add(nombre_dia)
    nombre_tipo = _nombre_libre("tipo de día", usados)
    usados.add(nombre_tipo)
    nombre_periodo = _nombre_libre("periodo", usados)
    usados.add(nombre_periodo)
    columnas = datos.columnas + (
        Columna(nombre_laborable, "texto"),
        Columna(nombre_dia, "texto"),
        Columna(nombre_tipo, "texto"),
        Columna(nombre_periodo, "texto"),
    )
    nombre_ajustada = ""
    if desplazar != "no":
        nombre_ajustada = _nombre_libre("fecha ajustada", usados)
        usados.add(nombre_ajustada)
        columnas += (Columna(nombre_ajustada, "fecha"),)
    nombre_conteo = nombre_sin = ""
    if columna_hasta:
        nombre_conteo = _nombre_libre("días laborables", usados)
        usados.add(nombre_conteo)
        nombre_sin = _nombre_libre("días sin comprobar", usados)
        columnas += (Columna(nombre_conteo, "entero"), Columna(nombre_sin, "entero"))

    filas: list[dict] = []
    errores: list[tuple[int, FilaError]] = []
    conteos = {
        "sí": 0,
        "no": 0,
        "sin comprobar": 0,
        "conflicto en el calendario": 0,
        "sin fecha": 0,
    }
    excluidas = 0
    sin_ajuste = 0
    for numero, fila in enumerate(datos.filas, start=1):
        crudo = fila.get(columna.nombre)
        nueva = dict(fila)
        if es_vacio(crudo):
            conteos["sin fecha"] += 1
            nueva[nombre_laborable] = "sin fecha"
            nueva[nombre_dia] = nueva[nombre_tipo] = nueva[nombre_periodo] = ""
            if nombre_ajustada:
                nueva[nombre_ajustada] = None
            if columna_hasta:
                nueva[nombre_conteo] = nueva[nombre_sin] = None
            filas.append(nueva)
            continue
        try:
            momento, con_hora = _momento_de_valor(crudo)
        except ValueError:
            errores.append(
                (
                    numero,
                    FilaError(
                        dict(fila),
                        (columna.nombre,),
                        f"«{crudo}» en «{columna.nombre}» no es una fecha "
                        "válida y no se puede comprobar contra el calendario.",
                    ),
                )
            )
            continue
        dia = momento.date() if isinstance(momento, datetime) else momento
        hora = momento.hour if con_hora and isinstance(momento, datetime) else None
        estado, entrada = estado_dia(dia, hora)
        conteos[estado] += 1
        if modo == "excluir" and estado == "no":
            excluidas += 1
            continue
        nueva[nombre_laborable] = estado
        nueva[nombre_dia] = entrada["nombre"] if entrada else ""
        nueva[nombre_tipo] = entrada["tipo"] if entrada else ""
        nueva[nombre_periodo] = entrada["periodo"] if entrada else ""
        if nombre_ajustada:
            ajustada: date | None = dia if estado == "sí" else None
            if estado == "no" and fechas_cal:
                paso = timedelta(days=1 if desplazar == "siguiente" else -1)
                candidato = dia + paso
                limite = max(fechas_cal) if desplazar == "siguiente" else min(fechas_cal)
                while (candidato - limite).days * paso.days <= 0:
                    if laborable_en(candidato) is True:
                        ajustada = candidato
                        break
                    candidato += paso
            if ajustada is None and estado in ("no", "sin comprobar", "conflicto en el calendario"):
                sin_ajuste += 1
            nueva[nombre_ajustada] = ajustada.isoformat() if ajustada else None
        if columna_hasta:
            crudo_hasta = fila.get(columna_hasta)
            if es_vacio(crudo_hasta):
                nueva[nombre_conteo] = nueva[nombre_sin] = None
            else:
                try:
                    hasta = _fecha_de_valor(crudo_hasta)
                except ValueError:
                    errores.append(
                        (
                            numero,
                            FilaError(
                                dict(fila),
                                (columna_hasta,),
                                f"«{crudo_hasta}» en «{columna_hasta}» no es "
                                "una fecha válida para contar días laborables.",
                            ),
                        )
                    )
                    continue
                if hasta < dia:
                    errores.append(
                        (
                            numero,
                            FilaError(
                                dict(fila),
                                (columna_hasta,),
                                "La fecha final va antes que la inicial: no "
                                "se cuentan días laborables hacia atrás.",
                            ),
                        )
                    )
                    continue
                if (hasta - dia).days > 3660:
                    errores.append(
                        (
                            numero,
                            FilaError(
                                dict(fila),
                                (columna_hasta,),
                                "El rango pasa de diez años: divídelo para "
                                "contar los días laborables.",
                            ),
                        )
                    )
                    continue
                laborables = sin_comprobar = 0
                cursor = dia
                while cursor <= hasta:
                    es = laborable_en(cursor)
                    if es is True:
                        laborables += 1
                    elif es is None:
                        sin_comprobar += 1
                    cursor += timedelta(days=1)
                nueva[nombre_conteo] = laborables
                nueva[nombre_sin] = sin_comprobar
        filas.append(nueva)

    cobertura = (
        f"del {min(fechas_cal).strftime('%d/%m/%Y')} al {max(fechas_cal).strftime('%d/%m/%Y')}"
        if fechas_cal
        else "sin fechas válidas"
    )
    fuentes = sorted(
        {
            entrada["fuente"]
            for entradas_dia in indice.values()
            for entrada in entradas_dia
            if entrada["fuente"]
        }
    )
    versiones = sorted(
        {
            entrada["version"]
            for entradas_dia in indice.values()
            for entrada in entradas_dia
            if entrada["version"]
        }
    )
    detalle = ", ".join(
        f"{conteos[estado]} {etiqueta}"
        for estado, etiqueta in (
            ("sí", "laborables"),
            ("no", "no laborables"),
            ("sin comprobar", "sin comprobar"),
            ("conflicto en el calendario", "en conflicto"),
            ("sin fecha", "sin fecha"),
        )
        if conteos[estado]
    )
    avisos = [
        f"Calendario aplicado (cobertura {cobertura}"
        + (f", ámbito {ambito}" if ambito else "")
        + (f", fuente: {', '.join(fuentes)}" if fuentes else "")
        + (f", versión {', '.join(versiones)}" if versiones else "")
        + f"): {detalle or 'sin filas'}, de {len(datos.filas)} filas."
    ]
    if conteos["sin comprobar"]:
        avisos.append(
            f"{conteos['sin comprobar']} fechas quedan sin comprobar: el "
            "calendario no las cubre o no dice si son laborables, y no se "
            "han supuesto laborables."
        )
    if conteos["conflicto en el calendario"]:
        avisos.append(
            f"{conteos['conflicto en el calendario']} fechas con conflicto "
            "en el calendario: dos filas o capas se contradicen ese día y "
            "no se ha elegido ninguna en silencio."
        )
    if excluidas:
        avisos.append(
            f"{excluidas} {'fila excluida' if excluidas == 1 else 'filas excluidas'} "
            "por caer en día no laborable; lo sin comprobar se ha conservado."
        )
    if sin_ajuste:
        avisos.append(
            f"{sin_ajuste} fechas sin fecha ajustada: el calendario no "
            "llega a un día laborable en esa dirección o el día no se "
            "pudo comprobar."
        )
    if filas_cal_invalidas:
        avisos.append(
            f"{filas_cal_invalidas} filas del calendario con fecha u hora "
            "no válida no se han aplicado."
        )
    return particionar(
        Tabla(columnas, filas),
        errores_previos=tuple(error for _numero, error in sorted(errores)),
        avisos=tuple(avisos),
        descartadas=excluidas,
    )


# --- Recetas, necesidades y jerarquías (motor en jerarquias.py) ---


def _columna_opcional(tabla: Tabla, parametros: dict, clave: str, papel: str) -> Columna | None:
    """Columna opcional elegida, o None si no se eligió ninguna."""
    crudo = parametros.get(clave)
    if crudo is None or (isinstance(crudo, str) and not crudo.strip()):
        return None
    return _columna_existente(tabla, crudo, papel)


def _nombre_celda(valor: Valor) -> str | None:
    """Nombre de una celda como texto limpio; vacío es None."""
    if es_vacio(valor):
        return None
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, int | float):
        return _numero_sin_ceros(Decimal(str(valor)))
    texto = str(valor).strip()
    return texto or None


def _decimal_celda(valor: Valor) -> Decimal | None:
    """Número de una celda como Decimal; vacío es None, malo lanza."""
    if es_vacio(valor):
        return None
    if isinstance(valor, str) and valor.strip().endswith("%"):
        convertido = convertir(valor, "porcentaje")
    else:
        convertido = convertir(valor, "numero")  # type: ignore[arg-type]
    assert isinstance(convertido, int | float)
    return Decimal(str(convertido))


def _profundidad_parametro(parametros: dict) -> int:
    """Tope de niveles declarado, entre 1 y 100."""
    profundidad = _numero_parametro(parametros, "profundidad_maxima", 20)
    if not 1 <= profundidad <= 100:
        raise ValueError(
            "La profundidad máxima va de 1 a 100 niveles: 20 basta "
            "para una receta o un organigrama normal."
        )
    return profundidad


def _unidad_normalizada(texto: str | None) -> str | None:
    """Unidad comparable: clave conocida o texto propio limpio."""
    if not texto:
        return None
    conocida = _clave_unidad(texto)
    if conocida:
        return conocida
    limpio = unicodedata.normalize("NFKD", texto.strip().lower())
    limpio = "".join(c for c in limpio if not unicodedata.combining(c))
    return re.sub(r"[\s._/()-]+", "", limpio) or None


def _convertir_cantidad_unidades(
    cantidad: Decimal, desde: str | None, hasta: str | None, contexto: str
) -> Decimal:
    """Cantidad pasada a la unidad del artículo, o error en llano.

    Sin unidad en los dos lados no hay nada que convertir. Con unidad
    en un solo lado no se supone: mezclar sin declarar es el error
    clásico de gramos contra kilos.
    """
    origen = _unidad_normalizada(desde)
    destino = _unidad_normalizada(hasta)
    if origen is None and destino is None:
        return cantidad
    if origen is None or destino is None:
        declarada = desde or hasta
        raise ValueError(
            f"En {contexto} la unidad «{declarada}» está declarada en "
            "un solo lado: declara la unidad en la relación y en el "
            "artículo, o en ninguno, para no mezclar gramos con kilos."
        )
    if origen == destino:
        return cantidad
    if origen in _UNIDADES and destino in _UNIDADES:
        familia_origen = _UNIDADES[origen][1]
        familia_destino = _UNIDADES[destino][1]
        if familia_origen == familia_destino:
            return cantidad * _UNIDADES[origen][2] / _UNIDADES[destino][2]
        raise ValueError(
            f"En {contexto} se mezclan {_UNIDADES[origen][0]} "
            f"({familia_origen}) con {_UNIDADES[destino][0]} "
            f"({familia_destino}): son familias distintas y no se "
            "convierte entre ellas."
        )
    raise ValueError(
        f"En {contexto} la unidad «{desde}» no encaja con «{hasta}»: "
        "si es una equivalencia tuya (cajas, docenas…), declara la "
        "misma unidad en los dos lados o convierte antes con "
        "«Convertir unidades» y tu factor."
    )


def _parse_relaciones(
    tabla: Tabla, parametros: dict
) -> tuple[list[Relacion], list[FilaError], int]:
    """Relaciones padre→hijo validadas; lo malo, a error con motivo.

    Cantidad cero o negativa, merma fuera de 0–100 y padre o hijo
    vacío van a la salida de error. La misma relación repetida se
    suma (son dos usos) y se cuenta para el aviso.
    """
    padre = _columna_existente(tabla, parametros.get("columna_padre"), "columna del producto")
    hijo = _columna_existente(
        tabla, parametros.get("columna_hijo"), "columna del ingrediente o componente"
    )
    if padre.nombre == hijo.nombre:
        raise ValueError(
            f"«{padre.nombre}» no puede ser a la vez el producto y su "
            "componente: elige la columna de cada uno."
        )
    cantidad_col = _columna_opcional(
        tabla, parametros, "columna_cantidad", "columna de la cantidad"
    )
    unidad_col = _columna_opcional(tabla, parametros, "columna_unidad", "columna de la unidad")
    merma_col = _columna_opcional(tabla, parametros, "columna_merma", "columna de la merma")
    errores: list[FilaError] = []
    por_clave: dict[tuple, Relacion] = {}
    orden: list[tuple] = []
    repetidas = 0
    for numero, fila in enumerate(tabla.filas, start=1):
        nombre_padre = _nombre_celda(fila.get(padre.nombre))
        nombre_hijo = _nombre_celda(fila.get(hijo.nombre))
        malas: list[str] = []
        motivos: list[str] = []
        if nombre_padre is None:
            malas.append(padre.nombre)
            motivos.append(f"«{padre.nombre}» está vacío")
        if nombre_hijo is None:
            malas.append(hijo.nombre)
            motivos.append(f"«{hijo.nombre}» está vacío")
        cantidad = Decimal(1)
        if cantidad_col is not None:
            try:
                leida = _decimal_celda(fila.get(cantidad_col.nombre))
            except ValueError:
                leida = None
                malas.append(cantidad_col.nombre)
                motivos.append(
                    f"«{fila.get(cantidad_col.nombre)}» en «{cantidad_col.nombre}» no es un número"
                )
            if leida is None and cantidad_col.nombre not in malas:
                malas.append(cantidad_col.nombre)
                motivos.append(f"«{cantidad_col.nombre}» está vacío")
            elif leida is not None:
                cantidad = leida
                if cantidad <= 0:
                    malas.append(cantidad_col.nombre)
                    motivos.append(
                        f"la cantidad es {_numero_sin_ceros(cantidad)} y "
                        "tiene que ser mayor que cero"
                    )
        merma = Decimal(0)
        if merma_col is not None and not es_vacio(fila.get(merma_col.nombre)):
            try:
                leida_merma = _decimal_celda(fila.get(merma_col.nombre))
            except ValueError:
                leida_merma = None
                malas.append(merma_col.nombre)
                motivos.append(
                    f"«{fila.get(merma_col.nombre)}» en «{merma_col.nombre}» no es un porcentaje"
                )
            if leida_merma is not None:
                merma = leida_merma
                if not 0 <= merma < 100:
                    malas.append(merma_col.nombre)
                    motivos.append(
                        f"la merma es {_numero_sin_ceros(merma)} % y va de 0 a menos de 100"
                    )
        if malas or nombre_padre is None or nombre_hijo is None:
            errores.append(
                FilaError(
                    dict(fila),
                    tuple(malas),
                    "Esta relación no entra: " + " y ".join(motivos) + ".",
                )
            )
            continue
        unidad = _nombre_celda(fila.get(unidad_col.nombre)) if unidad_col is not None else None
        clave = (nombre_padre, nombre_hijo, _unidad_normalizada(unidad), merma)
        if clave in por_clave:
            repetidas += 1
            anterior = por_clave[clave]
            por_clave[clave] = Relacion(
                anterior.padre,
                anterior.hijo,
                anterior.cantidad + cantidad,
                anterior.unidad,
                anterior.merma,
                anterior.indice,
            )
        else:
            por_clave[clave] = Relacion(nombre_padre, nombre_hijo, cantidad, unidad, merma, numero)
            orden.append(clave)
    return [por_clave[clave] for clave in orden], errores, repetidas


def _parse_articulos(tabla: Tabla, parametros: dict) -> tuple[dict[str, Articulo], list[FilaError]]:
    """Artículos por nombre; duplicado en conflicto, a error.

    Precio, almacén o coste propio negativos van a error. El mismo
    artículo repetido con los mismos datos se queda una vez; con
    datos distintos no se elige en silencio.
    """
    nombre_col = _columna_existente(
        tabla, parametros.get("columna_articulo_secundaria"), "columna del artículo"
    )
    precio_col = _columna_opcional(
        tabla, parametros, "columna_precio_secundaria", "columna del precio"
    )
    unidad_col = _columna_opcional(
        tabla, parametros, "columna_unidad_secundaria", "columna de la unidad del artículo"
    )
    coste_col = _columna_opcional(
        tabla, parametros, "columna_coste_propio_secundaria", "columna del coste propio"
    )
    almacen_col = _columna_opcional(
        tabla, parametros, "columna_almacen_secundaria", "columna de existencias"
    )
    articulos: dict[str, Articulo] = {}
    errores: list[FilaError] = []
    for numero, fila in enumerate(tabla.filas, start=1):
        nombre = _nombre_celda(fila.get(nombre_col.nombre))
        malas: list[str] = []
        motivos: list[str] = []
        if nombre is None:
            malas.append(nombre_col.nombre)
            motivos.append(f"«{nombre_col.nombre}» está vacío")
        valores: dict[str, Decimal | None] = {}
        for clave, columna, papel in (
            ("precio", precio_col, "el precio"),
            ("coste_propio", coste_col, "el coste propio"),
            ("almacen", almacen_col, "las existencias"),
        ):
            if columna is None:
                valores[clave] = None
                continue
            try:
                valor = _decimal_celda(fila.get(columna.nombre))
            except ValueError:
                valor = None
                malas.append(columna.nombre)
                motivos.append(
                    f"«{fila.get(columna.nombre)}» en «{columna.nombre}» no es un número"
                )
            if valor is not None and valor < 0:
                malas.append(columna.nombre)
                motivos.append(f"{papel} es negativo ({_numero_sin_ceros(valor)})")
            valores[clave] = valor
        if malas or nombre is None:
            errores.append(
                FilaError(
                    dict(fila),
                    tuple(malas),
                    "Este artículo no entra: " + " y ".join(motivos) + ".",
                )
            )
            continue
        articulo = Articulo(
            nombre,
            precio=valores["precio"],
            unidad=_nombre_celda(fila.get(unidad_col.nombre)) if unidad_col else None,
            coste_propio=valores["coste_propio"] or Decimal(0),
            almacen=valores["almacen"],
            indice=numero,
        )
        anterior = articulos.get(nombre)
        if anterior is not None:
            mismo = (
                anterior.precio == articulo.precio
                and _unidad_normalizada(anterior.unidad) == _unidad_normalizada(articulo.unidad)
                and anterior.coste_propio == articulo.coste_propio
                and anterior.almacen == articulo.almacen
            )
            if not mismo:
                errores.append(
                    FilaError(
                        dict(fila),
                        (nombre_col.nombre,),
                        f"«{nombre}» ya estaba en la tabla de artículos "
                        "con otros datos: no se elige en silencio cuál "
                        "manda. Deja una sola fila por artículo.",
                    )
                )
            continue
        articulos[nombre] = articulo
    return articulos, errores


def _errores_de_ciclo(
    tabla: Tabla, relaciones: list[Relacion], ciclos: list[list[str]], columna_padre: str
) -> list[FilaError]:
    """Filas de relación que forman un ciclo, con el camino en llano."""
    en_ciclo = nodos_en_ciclo(ciclos)
    camino_por_nodo = {nodo: ciclo for ciclo in ciclos for nodo in ciclo}
    errores = []
    for relacion in relaciones:
        if relacion.padre in en_ciclo and relacion.hijo in en_ciclo:
            ciclo = camino_por_nodo[relacion.padre]
            errores.append(
                FilaError(
                    dict(tabla.filas[relacion.indice - 1]),
                    (columna_padre,),
                    f"«{ciclo[0]}» se contiene a sí mismo: "
                    f"{camino_en_llano(ciclo)}. Esa rama se para aquí; "
                    "corrige la relación que cierra el ciclo.",
                )
            )
    return errores


def _alcanzan_ciclo(relaciones: list[Relacion], en_ciclo: set[str]) -> set[str]:
    """Nodos desde los que se llega a un ciclo (su coste no existe)."""
    padres_de: dict[str, set[str]] = {}
    for relacion in relaciones:
        padres_de.setdefault(relacion.hijo, set()).add(relacion.padre)
    alcanzan = set(en_ciclo)
    cola = list(en_ciclo)
    while cola:
        nodo = cola.pop()
        for padre in padres_de.get(nodo, set()):
            if padre not in alcanzan:
                alcanzan.add(padre)
                cola.append(padre)
    return alcanzan


def _numero_decimal(valor: Decimal | None) -> int | float | None:
    """Decimal como número de salida sin ruido binario."""
    if valor is None:
        return None
    return _normalizar_numero(float(valor))


def _coste_receta_producto(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Coste de una receta o producto»: escandallo multinivel.

    Rombo contado por uso, merma y coste propio declarados, precio
    comprado frente a calculado sin doble conteo, unidades
    convertidas dentro de su familia y ciclo a error con su camino.
    Sin precio, el coste sale parcial y declarado.
    """
    relaciones_tabla, articulos_tabla = entradas
    manda = parametros.get("que_manda") or "calculado"
    if manda not in ("calculado", "comprado"):
        raise ValueError(
            "Elige qué manda si algo tiene precio y también receta: "
            "la receta o el precio de compra."
        )
    alcance = parametros.get("alcance") or "productos"
    if alcance not in ("productos", "todos"):
        raise ValueError("Elige si calcular los productos finales o todo.")
    profundidad = _profundidad_parametro(parametros)
    relaciones, errores, repetidas = _parse_relaciones(relaciones_tabla, parametros)
    articulos, errores_articulos = _parse_articulos(articulos_tabla, parametros)
    errores += errores_articulos
    ciclos = detectar_ciclos(relaciones)
    en_ciclo = nodos_en_ciclo(ciclos)
    if ciclos:
        errores += _errores_de_ciclo(
            relaciones_tabla, relaciones, ciclos, str(parametros.get("columna_padre"))
        )
    alcanzan = _alcanzan_ciclo(relaciones, en_ciclo)
    motor = MotorCoste(
        [r for r in relaciones if r.padre not in alcanzan],
        articulos,
        manda=manda,
        convertir=_convertir_cantidad_unidades,
        profundidad_maxima_=profundidad,
    )
    padres = list(dict.fromkeys(r.padre for r in relaciones))
    hijos = {r.hijo for r in relaciones}
    if alcance == "todos":
        productos = list(dict.fromkeys(padres + [r.hijo for r in relaciones] + list(articulos)))
    else:
        productos = [padre for padre in padres if padre not in hijos]
        productos += [
            nombre for nombre in articulos if nombre not in hijos and nombre not in padres
        ]
        if not productos:
            productos = padres
    filas: list[dict] = []
    parciales = sin_coste = 0
    for producto in productos:
        if producto in alcanzan:
            ciclo = next(
                (c for c in ciclos if producto in c),
                ciclos[0] if ciclos else [producto, producto],
            )
            filas.append(
                {
                    "producto": producto,
                    "coste total": None,
                    "coste de ingredientes": None,
                    "coste de semielaborados": None,
                    "coste propio": None,
                    "nº de ingredientes": None,
                    "ingredientes sin precio": "",
                    "estado del coste": "ciclo en la receta",
                    "qué falta": (
                        f"«{ciclo[0]}» se contiene a sí mismo: {camino_en_llano(ciclo)}."
                    ),
                }
            )
            sin_coste += 1
            continue
        try:
            resultado = motor.coste(producto)
        except ErrorJerarquia as error:
            raise ValueError(str(error)) from error
        if resultado.estado == "parcial":
            parciales += 1
        if resultado.coste_total is None:
            sin_coste += 1
        filas.append(
            {
                "producto": producto,
                "coste total": _numero_decimal(resultado.coste_total),
                "coste de ingredientes": _numero_decimal(resultado.coste_ingredientes),
                "coste de semielaborados": _numero_decimal(resultado.coste_semielaborados),
                "coste propio": _numero_decimal(resultado.coste_propio),
                "nº de ingredientes": len(resultado.ingredientes),
                "ingredientes sin precio": ", ".join(sorted(resultado.sin_precio)),
                "estado del coste": resultado.estado,
                "qué falta": resultado.motivo,
            }
        )
    for indice, motivo in sorted(motor.errores_relacion.items()):
        errores.append(
            FilaError(
                dict(relaciones_tabla.filas[indice - 1]),
                (str(parametros.get("columna_unidad")),),
                motivo + " Esa cantidad no ha entrado en el coste.",
            )
        )
    columnas = (
        Columna("producto", "texto"),
        Columna("coste total", "numero"),
        Columna("coste de ingredientes", "numero"),
        Columna("coste de semielaborados", "numero"),
        Columna("coste propio", "numero"),
        Columna("nº de ingredientes", "entero"),
        Columna("ingredientes sin precio", "texto"),
        Columna("estado del coste", "texto"),
        Columna("qué falta", "texto"),
    )
    avisos = [
        f"Coste calculado de {len(filas)} "
        f"{'producto' if len(filas) == 1 else 'productos'}: el "
        "componente compartido se cuenta en cada uso y la merma "
        "declarada ya va en la cantidad a tener."
    ]
    if parciales:
        avisos.append(
            f"{parciales} con coste parcial: faltan precios y el total "
            "es solo lo conocido, declarado en «estado del coste», "
            "nunca un total bueno."
        )
    if sin_coste:
        avisos.append(
            f"{sin_coste} sin coste: sin escandallo ni precio, o con "
            "un ciclo en su receta. No se ha inventado un cero."
        )
    if motor.con_precio_y_receta:
        manda_texto = "la receta" if manda == "calculado" else "el precio de compra"
        avisos.append(
            "Con precio y receta a la vez: "
            + ", ".join(sorted(motor.con_precio_y_receta))
            + f". Manda {manda_texto}, como elegiste; sumar los dos "
            "sería contar dos veces lo mismo."
        )
    if motor.comprados_sin_precio:
        avisos.append(
            "Elegiste que manda el precio de compra, pero no tienen "
            "precio y se han valorado por su receta: "
            + ", ".join(sorted(motor.comprados_sin_precio))
            + "."
        )
    huerfanos = sorted(
        {r.hijo for r in relaciones if r.hijo not in articulos and r.hijo not in padres}
    )
    if huerfanos:
        avisos.append(
            "Ingredientes sin ficha en la tabla de precios "
            "(huérfanos): " + ", ".join(huerfanos) + "."
        )
    if repetidas:
        avisos.append(
            f"{repetidas} relación repetida se ha sumado a la suya: "
            "son dos usos del mismo componente."
        )
    if errores:
        avisos.append(
            f"{len(errores)} {'fila' if len(errores) == 1 else 'filas'} "
            "en la salida de error con su motivo."
        )
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores), avisos=tuple(avisos))


def _necesidades_fabricar_comprar(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Qué necesito fabricar o comprar»: explosión con neto.

    Demanda agregada nivel a nivel: el rombo suma por uso y el
    almacén de cada nivel descuenta antes de fabricar más. Frontera
    honesta: explosión sí, MRP completo no.
    """
    relaciones_tabla, articulos_tabla = entradas
    producto = _texto_parametro(parametros, "producto")
    if not producto:
        raise ValueError(
            "Escribe el producto del pedido, tal como viene en la "
            "tabla de materiales, por ejemplo «Bicicleta»."
        )
    cantidad_pedida = _decimal_llano(
        parametros.get("cantidad_pedida", 1), "la cantidad pedida, por ejemplo 50"
    )
    if cantidad_pedida <= 0:
        raise ValueError("La cantidad pedida tiene que ser mayor que cero.")
    descontar = (parametros.get("descontar_almacen") or "si") == "si"
    alcance = parametros.get("alcance") or "compradas"
    if alcance not in ("compradas", "todo"):
        raise ValueError("Elige si enseñar solo las piezas a comprar o todo.")
    profundidad = _profundidad_parametro(parametros)
    relaciones, errores, repetidas = _parse_relaciones(relaciones_tabla, parametros)
    articulos, errores_articulos = _parse_articulos(articulos_tabla, parametros)
    errores += errores_articulos
    conocidos = {r.padre for r in relaciones} | {r.hijo for r in relaciones} | set(articulos)
    if producto not in conocidos:
        raise ValueError(
            f"«{producto}» no está ni en la tabla de materiales ni en "
            "la de artículos: revisa el nombre del producto del pedido."
        )
    columnas = (
        Columna("pieza", "texto"),
        Columna("necesidad bruta", "numero"),
        Columna("en almacén", "numero"),
        Columna("a comprar" if alcance == "compradas" else "a fabricar o comprar", "numero"),
        Columna("unidad", "texto"),
        Columna("viene de", "texto"),
        Columna("estado", "texto"),
        Columna("coste de lo que falta", "numero"),
    )
    ciclos = detectar_ciclos(relaciones)
    alcanzables = {producto}
    hijos = hijos_por_padre(relaciones)
    cola = [producto]
    while cola:
        nodo = cola.pop()
        for relacion in hijos.get(nodo, []):
            if relacion.hijo not in alcanzables:
                alcanzables.add(relacion.hijo)
                cola.append(relacion.hijo)
    ciclos_alcanzables = [c for c in ciclos if any(n in alcanzables for n in c)]
    if ciclos_alcanzables:
        errores += _errores_de_ciclo(
            relaciones_tabla,
            relaciones,
            ciclos_alcanzables,
            str(parametros.get("columna_padre")),
        )
        ciclo = ciclos_alcanzables[0]
        return particionar(
            Tabla(columnas, []),
            errores_previos=tuple(errores),
            avisos=(
                f"No se ha explotado el pedido: «{ciclo[0]}» se "
                f"contiene a sí mismo ({camino_en_llano(ciclo)}). "
                "Corrige la relación que cierra el ciclo y vuelve a "
                "ejecutar; las filas del ciclo están en la salida de "
                "error con su camino.",
            ),
        )
    try:
        resultados, errores_unidad = explotar(
            relaciones,
            articulos,
            producto=producto,
            cantidad_pedida=cantidad_pedida,
            unidad_pedida=_texto_parametro(parametros, "unidad_pedida") or None,
            descontar_almacen=descontar,
            convertir=_convertir_cantidad_unidades,
            profundidad_maxima_=profundidad,
        )
    except (ErrorJerarquia, ValueError) as error:
        raise ValueError(str(error)) from error
    for indice, motivo in sorted(errores_unidad.items()):
        errores.append(
            FilaError(
                dict(relaciones_tabla.filas[indice - 1]),
                (str(parametros.get("columna_unidad")),),
                motivo + " Esa cantidad no ha entrado en la explosión.",
            )
        )
    nombre_neto = "a comprar" if alcance == "compradas" else "a fabricar o comprar"
    filas: list[dict] = []
    huerfanas: list[str] = []
    coste_falta = Decimal(0)
    con_coste = False
    for resultado in resultados:
        if resultado.huerfana:
            huerfanas.append(resultado.pieza)
        if alcance == "compradas" and resultado.se_fabrica:
            continue
        if resultado.se_fabrica:
            estado = "se fabrica" if resultado.a_comprar_o_fabricar else "cubierto por almacén"
        elif resultado.huerfana:
            estado = "sin ficha en artículos (huérfana)"
        elif resultado.a_comprar_o_fabricar:
            estado = "a comprar"
        else:
            estado = "cubierto por almacén"
        coste = None
        if resultado.precio is not None and not resultado.se_fabrica:
            coste = resultado.precio * resultado.a_comprar_o_fabricar
            coste_falta += coste
            con_coste = True
        filas.append(
            {
                "pieza": resultado.pieza,
                "necesidad bruta": _numero_decimal(resultado.necesidad_bruta),
                "en almacén": _numero_decimal(resultado.en_almacen),
                nombre_neto: _numero_decimal(resultado.a_comprar_o_fabricar),
                "unidad": resultado.unidad or "",
                "viene de": ", ".join(resultado.viene_de),
                "estado": estado,
                "coste de lo que falta": _numero_decimal(coste),
            }
        )
    avisos = [
        f"Pedido de {_numero_sin_ceros(cantidad_pedida)} × «{producto}» "
        "explotado hasta pieza comprada: lo compartido se suma por "
        "cada uso"
        + (
            " y el almacén descuenta en cada nivel, así lo que ya hay "
            "hecho no pide sus piezas otra vez."
            if descontar
            else " y sin descontar el almacén de los semielaborados."
        )
        + " Es explosión de necesidades, no planificación: sin plazos "
        "de entrega, capacidad ni lote mínimo."
    ]
    if con_coste:
        avisos.append(
            f"Lo que falta comprar suma {_numero_sin_ceros(coste_falta)} a los precios declarados."
        )
    if huerfanas:
        avisos.append(
            "Piezas sin ficha en la tabla de artículos (huérfanas), "
            "con el almacén sin comprobar: " + ", ".join(sorted(huerfanas)) + "."
        )
    if repetidas:
        avisos.append(
            f"{repetidas} relación repetida se ha sumado a la suya: "
            "son dos usos del mismo componente."
        )
    if errores:
        avisos.append(
            f"{len(errores)} {'fila' if len(errores) == 1 else 'filas'} "
            "en la salida de error con su motivo."
        )
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores), avisos=tuple(avisos))


def _organigrama_categorias(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """«Organigrama y categorías»: ruta, nivel, conteos y suma.

    Huérfano marcado sin inventar raíz; duplicado con dos jefes y
    ciclo, a error con su camino. La suma de lo que cuelga incluye
    o no a la propia persona, declarado en el parámetro.
    """
    tabla = entradas[0]
    nombre_col = _columna_existente(
        tabla, parametros.get("columna_nombre"), "columna de la persona o categoría"
    )
    padre_col = _columna_existente(
        tabla, parametros.get("columna_padre"), "columna de quién depende"
    )
    if nombre_col.nombre == padre_col.nombre:
        raise ValueError(
            f"«{nombre_col.nombre}» no puede ser a la vez la persona "
            "y su jefe: elige la columna de cada uno."
        )
    valor_col = _columna_opcional(
        tabla, parametros, "columna_valor", "columna a sumar de lo que cuelga"
    )
    incluye_propio = (parametros.get("suma_incluye_propio") or "si") == "si"
    profundidad = _profundidad_parametro(parametros)
    errores: list[FilaError] = []
    personas: dict[str, dict] = {}
    orden: list[str] = []
    for numero, fila in enumerate(tabla.filas, start=1):
        nombre = _nombre_celda(fila.get(nombre_col.nombre))
        padre = _nombre_celda(fila.get(padre_col.nombre))
        malas: list[str] = []
        motivos: list[str] = []
        if nombre is None:
            malas.append(nombre_col.nombre)
            motivos.append(f"«{nombre_col.nombre}» está vacío")
        if nombre is not None and padre == nombre:
            malas.append(padre_col.nombre)
            motivos.append(f"«{nombre}» depende de sí mismo: {nombre} › {nombre}")
        valor: Decimal | None = None
        if valor_col is not None and not es_vacio(fila.get(valor_col.nombre)):
            try:
                valor = _decimal_celda(fila.get(valor_col.nombre))
            except ValueError:
                malas.append(valor_col.nombre)
                motivos.append(
                    f"«{fila.get(valor_col.nombre)}» en «{valor_col.nombre}» "
                    "no es un número y no puede sumarse"
                )
        if nombre is not None and nombre in personas and not malas:
            malas.append(nombre_col.nombre)
            motivos.append(
                f"«{nombre}» ya estaba en la tabla"
                + (
                    f" dependiendo de «{personas[nombre]['padre']}»"
                    if personas[nombre]["padre"]
                    else " sin depender de nadie"
                )
                + ": no se elige un jefe en silencio. Deja una sola "
                "fila por persona o categoría."
            )
        if malas or nombre is None:
            errores.append(
                FilaError(
                    dict(fila),
                    tuple(malas),
                    "Esta fila no entra en el organigrama: " + " y ".join(motivos) + ".",
                )
            )
            continue
        personas[nombre] = {
            "fila": dict(fila),
            "padre": padre,
            "valor": valor,
            "numero": numero,
        }
        orden.append(nombre)
    relaciones = [
        Relacion(datos["padre"], nombre, Decimal(1), indice=datos["numero"])
        for nombre, datos in personas.items()
        if datos["padre"] in personas
    ]
    ciclos = detectar_ciclos(relaciones)
    en_ciclo = nodos_en_ciclo(ciclos)
    # Quien cuelga de un ciclo tampoco tiene ruta: a error declarado.
    hijos_de: dict[str, list[str]] = {}
    for nombre, datos in personas.items():
        if datos["padre"] in personas:
            hijos_de.setdefault(datos["padre"], []).append(nombre)
    afectados = set(en_ciclo)
    cola = list(en_ciclo)
    while cola:
        nodo = cola.pop()
        for hijo in hijos_de.get(nodo, []):
            if hijo not in afectados:
                afectados.add(hijo)
                cola.append(hijo)
    for nombre in orden:
        if nombre in afectados:
            ciclo = next(c for c in ciclos if nombre in c) if nombre in en_ciclo else ciclos[0]
            errores.append(
                FilaError(
                    dict(personas[nombre]["fila"]),
                    (padre_col.nombre,),
                    f"Hay un ciclo de dependencia: {camino_en_llano(ciclo)}. "
                    f"«{nombre}» no tiene ruta hasta que se corrija "
                    "la dependencia que cierra el ciclo.",
                )
            )
    validas = [nombre for nombre in orden if nombre not in afectados]
    huerfanos = [
        nombre
        for nombre in validas
        if personas[nombre]["padre"] is not None and personas[nombre]["padre"] not in personas
    ]

    def ruta_y_nivel(nombre: str) -> tuple[list[str], int]:
        ruta = [nombre]
        actual = nombre
        while personas[actual]["padre"] in personas:
            actual = personas[actual]["padre"]
            ruta.append(actual)
            if len(ruta) > profundidad:
                raise ValueError(
                    f"«{nombre}» cuelga más de {profundidad} niveles: "
                    "revisa si hay un ciclo o sube la profundidad "
                    "máxima del paso."
                )
        ruta.reverse()
        return ruta, len(ruta)

    memoria: dict[str, tuple[int, Decimal, int]] = {}

    def totales(nombre: str) -> tuple[int, Decimal, int]:
        """(subordinados totales, suma con propio, valores que faltan)."""
        if nombre in memoria:
            return memoria[nombre]
        subordinados = 0
        suma = personas[nombre]["valor"] or Decimal(0)
        faltan = 1 if valor_col is not None and personas[nombre]["valor"] is None else 0
        for hijo in hijos_de.get(nombre, []):
            if hijo in afectados:
                continue
            sub_hijo, suma_hijo, faltan_hijo = totales(hijo)
            subordinados += 1 + sub_hijo
            suma += suma_hijo
            faltan += faltan_hijo
        memoria[nombre] = (subordinados, suma, faltan)
        return memoria[nombre]

    usados = set(tabla.nombres())
    nombre_ruta = _nombre_libre("ruta", usados)
    usados.add(nombre_ruta)
    nombre_nivel = _nombre_libre("nivel", usados)
    usados.add(nombre_nivel)
    nombre_directos = _nombre_libre("dependen directamente", usados)
    usados.add(nombre_directos)
    nombre_totales = _nombre_libre("dependen en total", usados)
    usados.add(nombre_totales)
    etiqueta_suma = (
        "suma del equipo (con la persona)" if incluye_propio else "suma de lo que cuelga"
    )
    nombre_suma = _nombre_libre(etiqueta_suma, usados)
    usados.add(nombre_suma)
    nombre_estado = _nombre_libre("estado en la jerarquía", usados)
    columnas = tabla.columnas + (
        Columna(nombre_ruta, "texto"),
        Columna(nombre_nivel, "entero"),
        Columna(nombre_directos, "entero"),
        Columna(nombre_totales, "entero"),
        Columna(nombre_suma, "numero"),
        Columna(nombre_estado, "texto"),
    )
    # Profundidad de todos antes de sumar: una cadena larguísima se
    # para en llano aquí, sin agotar la pila sumando desde la raíz.
    rutas = {nombre: ruta_y_nivel(nombre) for nombre in validas}
    filas: list[dict] = []
    sin_valor = 0
    for nombre in validas:
        ruta, nivel = rutas[nombre]
        subordinados, suma_con_propio, faltan = totales(nombre)
        if valor_col is None:
            suma = None
        elif incluye_propio:
            suma = suma_con_propio
        else:
            suma = suma_con_propio - (personas[nombre]["valor"] or Decimal(0))
        if faltan:
            sin_valor += 1
        if nombre in huerfanos:
            estado = f"huérfano: «{personas[nombre]['padre']}» no está en la tabla"
        elif personas[nombre]["padre"] is None:
            estado = "raíz"
        else:
            estado = "correcto"
        if valor_col is not None and faltan:
            estado += f"; suma parcial: faltan {faltan} valores"
        nueva = dict(personas[nombre]["fila"])
        nueva[nombre_ruta] = " › ".join(ruta)
        nueva[nombre_nivel] = nivel
        nueva[nombre_directos] = len([h for h in hijos_de.get(nombre, []) if h not in afectados])
        nueva[nombre_totales] = subordinados
        nueva[nombre_suma] = _numero_decimal(suma)
        nueva[nombre_estado] = estado
        filas.append(nueva)
    raices = [n for n in validas if personas[n]["padre"] is None]
    avisos = [
        f"Jerarquía de {len(filas)} "
        f"{'persona o categoría' if len(filas) == 1 else 'personas o categorías'} "
        f"con {len(raices)} "
        f"{'raíz' if len(raices) == 1 else 'raíces'}"
        + (
            "; la suma incluye a la persona y a todo lo que cuelga."
            if incluye_propio and valor_col is not None
            else "; la suma es solo de lo que cuelga, sin la persona."
            if valor_col is not None
            else "."
        )
    ]
    if huerfanos:
        avisos.append(
            f"{len(huerfanos)} huérfano(s) con un jefe o categoría "
            "madre que no está en la tabla: "
            + ", ".join(f"«{n}» depende de «{personas[n]['padre']}»" for n in huerfanos)
            + ". Quedan como raíz marcada, sin inventar a su jefe."
        )
    if sin_valor:
        avisos.append(
            f"{sin_valor} suma(s) parciales por valores vacíos en "
            f"«{valor_col.nombre if valor_col else ''}»: lo vacío no "
            "cuenta como cero en silencio, queda declarado en el estado."
        )
    if errores:
        avisos.append(
            f"{len(errores)} {'fila' if len(errores) == 1 else 'filas'} "
            "en la salida de error con su motivo."
        )
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores), avisos=tuple(avisos))


def _repetir_por_cada(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """La caja no es una acción suelta: la ejecuta el motor del flujo."""
    raise ValueError(
        "«Repetir pasos por cada…» se ejecuta como caja en el lienzo, "
        "con sus pasos dentro; no como un paso suelto."
    )


def _mi_codigo_python(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """Paso avanzado: código Python con pandas, en sandbox.

    Contrato estricto (``codigo_python``): entra una tabla en
    ``datos`` y sale una tabla en ``resultado``, sin archivos, red ni
    sistema. Las cuentas se reconcilian con la verdad: entraron,
    salieron (correctas y apartadas) y la diferencia se declara sin
    inventar qué hizo el código por dentro; si salen más filas de las
    que entraron, se dice que el código las ha creado.
    """
    tabla = entradas[0]
    codigo = parametros.get("codigo")
    if not isinstance(codigo, str) or not codigo.strip():
        raise ValueError(
            "Escribe tu código Python en el paso: entra «datos» y debe "
            "salir «resultado» con tu tabla transformada."
        )
    if parametros.get("codigo_importado_sin_aprobar"):
        huella = hashlib.sha256(codigo.encode("utf-8")).hexdigest()
        if huella not in (parametros.get("huellas_codigo_aprobadas") or []):
            raise ValueError(
                "Código Python importado en cuarentena: revísalo y aprueba su "
                f"huella SHA-256 ({huella[:12]}…) para poder ejecutarlo. Si el "
                "código cambia, la huella cambia y vuelve a cuarentena."
            )
    salida = ejecutar_codigo_python(tabla, codigo)
    resultado = particionar(salida["tabla"])
    entraron = len(tabla.filas)
    buenas = len(resultado.tabla.filas)
    apartadas = len(resultado.filas_error)
    salieron = buenas + apartadas

    def filas_texto(numero: int) -> str:
        return f"{numero} fila" if numero == 1 else f"{numero} filas"

    cuentas = (
        f"Paso avanzado · Mi código Python: entraron {filas_texto(entraron)} "
        f"y salieron {filas_texto(salieron)} ({buenas} en la salida "
        f"correcta y {apartadas} apartadas en la de error)."
    )
    if salieron < entraron:
        cuentas += (
            f" {filas_texto(entraron - salieron)} que entraron no "
            "salen: tu código las ha filtrado, agrupado o resumido; "
            "míralo en tu código si necesitas esa cuenta."
        )
    elif salieron > entraron:
        cuentas += (
            f" Salieron {filas_texto(salieron - entraron)} más de las "
            "que entraron: tu código las ha creado."
        )
    if salida["aislamiento"] == "bubblewrap":
        cuentas += (
            " Ejecutado en proceso aislado sin red (bubblewrap), con límites de tiempo y memoria."
        )
    else:
        cuentas += (
            " Ejecutado en proceso separado con límites de tiempo; en "
            "este equipo no hay bubblewrap, así que el aislamiento de "
            "archivos y red lo dan la validación previa y el gancho de "
            "auditoría, no el sistema operativo."
        )
    avisos = [cuentas, *resultado.avisos]
    if salida["no_encajan"]:
        avisos.append(
            f"{salida['no_encajan']} valores no encajaban en el tipo "
            "declarado de su columna y han llegado vacíos a «datos» "
            "(las columnas numéricas y de fecha llegan convertidas "
            "según su tipo)."
        )
    if salida["impreso"]:
        avisos.append("Tu código imprimió: " + salida["impreso"])
    return ResultadoAccion(
        resultado.tabla,
        resultado.filas_error,
        tuple(avisos),
        max(0, entraron - salieron),
    )


_EJECUTORES: dict[str, Callable[[dict, list[Tabla]], ResultadoAccion]] = {
    "repetir_por_cada": _repetir_por_cada,
    "recortar_espacios": _recortar_espacios,
    "mayusculas": _poner_caso,
    "minusculas": lambda p, e: _cambiar_caso(p, e, mayusculas=False),
    "quitar_duplicados": _quitar_duplicados,
    "quitar_filas_vacias": _quitar_filas_vacias,
    "quitar_filas_con_celdas_vacias": _quitar_filas_con_celdas_vacias,
    "quitar_filas_con_errores": _quitar_filas_con_errores,
    "cambiar_tipo": _cambiar_tipo,
    "rellenar_vacios": _rellenar_vacios,
    "unir_tablas": _unir_tablas,
    "filas_sin_pareja": _filas_sin_pareja,
    "generar_esperadas": _generar_esperadas,
    "apilar": _apilar,
    "buscar_en_otra": _buscar_en_otra,
    "buscar_parecidos": _buscar_parecidos,
    "valor_vigente_fecha": _valor_vigente_fecha,
    "mapear": _mapear,
    "seleccionar_renombrar": _seleccionar_renombrar,
    "eliminar_columna": _eliminar_columna,
    "calculadora": _calculadora,
    "agrupar_resumir": _agrupar_resumir,
    "ordenar": _ordenar,
    "duplicar_tabla": _duplicar_tabla,
    "anadir_id": lambda p, e: _anadir_columna_numerada(
        p, e, por_defecto="id", primera=True, papel="identificador"
    ),
    "anadir_numero_fila": lambda p, e: _anadir_columna_numerada(
        p, e, por_defecto="nº de fila", primera=False, papel="número de fila"
    ),
    "tomar_muestra": _tomar_muestra,
    "quitar_espacios_dobles": _quitar_espacios_dobles,
    "quitar_acentos": _quitar_acentos,
    "buscar_reemplazar": _buscar_reemplazar,
    "modificar_unico_valor": _modificar_unico_valor,
    "ver_filas_con_errores": _ver_filas_con_errores,
    "eliminar_filas": _eliminar_filas,
    "filtrar": _filtrar,
    "extraer_anno": lambda p, e: _extraer_parte_fecha(p, e, "anno"),
    "extraer_mes": lambda p, e: _extraer_parte_fecha(p, e, "mes"),
    "extraer_dia": lambda p, e: _extraer_parte_fecha(p, e, "dia"),
    "redondear": _redondear,
    "absoluto": _absoluto,
    "invertir": _invertir,
    "dividir_columna": _dividir_columna,
    "unir_columnas": _unir_columnas,
    "columna_por_ejemplos": _columna_por_ejemplos,
    "comprobar_datos": _comprobar_datos,
    "comprobar_calidad": _comprobar_calidad,
    "columna_segun_condicion": _columna_segun_condicion,
    "columna_valor_fijo": _columna_valor_fijo,
    "parte_texto": _parte_texto,
    "sacar_parte_fecha": _sacar_parte_fecha,
    "calcular_fechas": _calcular_fechas,
    "modificar_valor": _modificar_valor,
    "columnas_a_filas": _columnas_a_filas,
    "filas_a_columnas": _filas_a_columnas,
    "numerar_filas": _numerar_filas,
    "historico_cambios": _historico_cambios,
    "detectar_solapes": _detectar_solapes,
    "repartir_total": _repartir_total,
    "acumulado_media_movil": _acumulado_media_movil,
    "ultima_fila_grupo": _ultima_fila_grupo,
    "comparar_cantidades": _comparar_cantidades,
    "convertir_unidades": _convertir_unidades,
    "vencimientos_caducidades": _vencimientos_caducidades,
    "consumo_entre_lecturas": _consumo_entre_lecturas,
    "crear_calendario": _crear_calendario,
    "aplicar_calendario": _aplicar_calendario,
    "coste_receta_producto": _coste_receta_producto,
    "necesidades_fabricar_comprar": _necesidades_fabricar_comprar,
    "organigrama_categorias": _organigrama_categorias,
    "mi_codigo_python": _mi_codigo_python,
}


def ejecutar_accion(accion_id: str, parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """Ejecuta una acción del catálogo sobre sus tablas de entrada.

    Args:
        accion_id: id de la acción.
        parametros: parámetros según el esquema del catálogo.
        entradas: tablas de entrada (1 o 2 según la acción, 2 o más en
            «Apilar tablas»; en las de dos, la principal primero y la
            secundaria después). Las acciones retiradas se ejecutan igual
            que siempre.

    Returns:
        Resultado con la tabla buena, las filas de error, los avisos y las
        descartadas. Salvo en uniones, apilar, agrupar y «Mi código
        Python» (que puede crear filas), se cumple
        entrada = buenas + error + descartadas.

    Raises:
        ValueError: si la acción no existe, faltan entradas o los parámetros
            no encajan (columna inexistente, nombre repetido…), en lenguaje
            llano.
        TypeError: si los parámetros no son un diccionario o una entrada no
            es una ``Tabla``.
    """
    accion = accion_por_id(accion_id)
    if not isinstance(parametros, dict):
        raise TypeError("Los parámetros deben ser un diccionario.")
    if len(entradas) < accion["num_entradas"]:
        raise ValueError(
            f"La acción «{accion['nombre']}» necesita {accion['num_entradas']} tabla(s) de entrada."
        )
    for entrada in entradas:
        if not isinstance(entrada, Tabla):
            raise TypeError("Cada entrada debe ser una Tabla.")
    return _EJECUTORES[accion_id](parametros, list(entradas))
