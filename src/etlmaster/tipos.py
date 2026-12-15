"""Tipos de columna, valores en bruto y tablas.

La carga es en bruto: un valor es ``str | int | float | bool | None`` tal cual
llegó. La detección de tipos solo avisa; nunca limpia ni reescribe datos.
"""

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from functools import lru_cache
from zoneinfo import ZoneInfo

from .validaciones import validar_en_opciones, validar_texto

# «porcentaje» guarda puntos porcentuales como número (28,5 significa
# 28,5 %); el signo % lo pone la presentación según el tipo de columna.
TIPOS: tuple[str, ...] = (
    "texto",
    "entero",
    "numero",
    "porcentaje",
    "fecha",
    "fecha_hora",
    "hora",
    "duracion",
    "si_no",
    "email",
    "url",
)

Valor = str | int | float | bool | None

# Nombre de cada tipo tal como lo ve la persona en la interfaz (glosario:
# nunca el identificador interno «fecha_hora» o «si_no» en un mensaje).
NOMBRE_VISIBLE_TIPO: dict[str, str] = {
    "texto": "texto",
    "entero": "número sin decimales",
    "numero": "número",
    "porcentaje": "porcentaje",
    "fecha": "fecha",
    "fecha_hora": "fecha y hora",
    "hora": "hora",
    "duracion": "duración (horas:minutos)",
    "si_no": "sí o no",
    "email": "correo",
    "url": "dirección web",
}


def nombre_visible_tipo(tipo: str) -> str:
    """Nombre llano de un tipo de columna para enseñarlo en pantalla.

    Args:
        tipo: identificador interno del tipo.

    Returns:
        El nombre visible («fecha y hora», «sí o no»…); si el tipo no se
        conoce, el propio identificador.
    """
    return NOMBRE_VISIBLE_TIPO.get(tipo, tipo)


class ValorQueNoEncajaError(ValueError):
    """Un cálculo se bloquea porque algún valor no encaja en su tipo.

    Es un ``ValueError`` en lenguaje llano como el resto, pero con tipo
    propio para que el dashboard lo enseñe como error del elemento (sin
    cifra) y no como «sin ejecutar». Ningún agregado obvia valores y
    presenta un total que no es el total.
    """


def error_valores_que_no_encajan(
    campo: str, valores_malos: list[Valor], tipo: str
) -> ValorQueNoEncajaError:
    """Error llano que bloquea un cálculo con valores que no encajan.

    Args:
        campo: columna medida.
        valores_malos: valores no vacíos que no encajan en ``tipo``;
            al menos uno.
        tipo: tipo medido (identificador interno).

    Returns:
        Error con la columna, cuántos valores no encajan y un ejemplo,
        sin ninguna cifra calculada y con los dos arreglos: corregir en
        Trabajo o cambiar la columna a Texto.
    """
    ejemplo = str(valores_malos[0])[:60]
    cuantos = len(valores_malos)
    return ValorQueNoEncajaError(
        f"No se ha calculado: en «{campo}» hay {cuantos} "
        f"{'valor' if cuantos == 1 else 'valores'} que no "
        f"{'encaja' if cuantos == 1 else 'encajan'} en el tipo de su "
        f"columna ({nombre_visible_tipo(tipo)}), por ejemplo «{ejemplo}». "
        "Corrige esos valores en «3 · Trabajo» o cambia la columna a "
        "Texto si son intencionados; mientras tanto no se enseña ninguna "
        "cifra para no dar un total que no es el total."
    )


_SI = {"sí", "si", "true"}
_NO = {"no", "false"}
# Fecha y hora ISO con zona opcional: «2026-11-12T09:30:00+01:00».
_FECHA_HORA_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?"
    r"(Z|[+-]\d{2}:?\d{2})?$"
)
_HORA_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?"
    r"(Z|[+-]\d{2}:?\d{2})?$"
)
_HORA_RE = re.compile(
    r"^(\d{1,2}):(\d{2})(?::(\d{2})(?:\.(\d{1,6}))?)?"
    r"\s*(a\.?\s?m\.?|p\.?\s?m\.?|am|pm)?$",
    re.IGNORECASE,
)
# Duración: puede pasar de 24 h y ser negativa; «7:30» a secas es
# ambiguo con la hora del día y se clasifica como hora, pero encaja
# también como duración si la persona elige ese tipo a propósito.
_DURACION_RE = re.compile(r"^([+-]?)(\d+):([0-5]\d)(?::([0-5]\d)(?:[.,](\d+))?)?$")
_DURACION_HM_RE = re.compile(
    r"^([+-]?)\s*(?:(\d+(?:[.,]\d+)?)\s*h(?:oras?)?)?\s*"
    r"(?:(\d+(?:[.,]\d+)?)\s*(?:min(?:utos?)?|m))?\s*"
    r"(?:(\d+(?:[.,]\d+)?)\s*s(?:eg(?:undos?)?)?)?$",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
_URL_RE = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.IGNORECASE)
# Teléfono español tal cual suele venir: 9 cifras empezando por 6, 7, 8 o 9,
# o agrupado de tres en tres («654 987 321»). No es una cantidad.
_TELEFONO_RE = re.compile(r"^[6789]\d{8}$|^\d{3} \d{3} \d{3}$")


@dataclass(frozen=True)
class Columna:
    """Columna de una tabla: nombre y tipo cerrado.

    Args:
        nombre: nombre tal cual llegó (no se recorta: las filas usan esa clave).
        tipo: uno de los tipos cerrados de ``TIPOS``.
    """

    nombre: str
    tipo: str

    def __post_init__(self) -> None:
        """Valida nombre y tipo.

        Raises:
            TypeError: si el nombre o el tipo no son textos.
            ValueError: si el nombre está vacío o el tipo no existe.
        """
        # Sin recortar: el nombre debe coincidir con la clave de las filas.
        validar_texto(self.nombre, "nombre de columna", recortar=False)
        validar_en_opciones(self.tipo, "tipo de columna", TIPOS)


class Tabla:
    """Tabla en bruto: columnas con tipo y filas nombre→valor.

    Toda fila tiene todas las columnas (``None`` si falta). No se exponen
    mutables: ``filas`` devuelve copias y ``columnas`` una tupla.
    """

    def __init__(
        self,
        columnas: tuple[Columna, ...] | list[Columna] = (),
        filas: tuple[dict, ...] | list[dict] = (),
    ) -> None:
        """Crea la tabla copiando columnas y filas.

        Args:
            columnas: columnas de la tabla, sin nombres repetidos.
            filas: filas como diccionarios nombre→valor; lo que falte es
                ``None`` y las claves que no son columna se descartan.

        Raises:
            TypeError: si alguna columna no es ``Columna`` o una fila no es
                un diccionario.
            ValueError: si hay nombres de columna repetidos.
        """
        columnas_tupla = tuple(columnas)
        for columna in columnas_tupla:
            if not isinstance(columna, Columna):
                raise TypeError(
                    f"Cada columna debe ser una Columna; se ha recibido {type(columna).__name__}."
                )
        nombres = [columna.nombre for columna in columnas_tupla]
        if len(set(nombres)) != len(nombres):
            repetidos = sorted({n for n in nombres if nombres.count(n) > 1})
            lista = ", ".join(f"«{nombre}»" for nombre in repetidos)
            raise ValueError(f"Hay columnas con el nombre repetido: {lista}.")
        self._columnas = columnas_tupla
        filas_copia: list[dict] = []
        for fila in filas:
            if not isinstance(fila, dict):
                raise TypeError(
                    "Cada fila debe ser un diccionario nombre→valor; se ha "
                    f"recibido {type(fila).__name__}."
                )
            filas_copia.append({nombre: fila.get(nombre) for nombre in nombres})
        self._filas = tuple(filas_copia)

    @property
    def columnas(self) -> tuple[Columna, ...]:
        """Columnas de la tabla, en orden."""
        return self._columnas

    @property
    def filas(self) -> tuple[dict, ...]:
        """Filas de la tabla (copias: mutarlas no afecta a la tabla)."""
        return tuple(dict(fila) for fila in self._filas)

    def nombres(self) -> list[str]:
        """Nombres de las columnas, en orden.

        Returns:
            Lista con los nombres.
        """
        return [columna.nombre for columna in self._columnas]

    def columna(self, nombre: str) -> Columna | None:
        """Busca una columna por nombre.

        Args:
            nombre: nombre buscado.

        Returns:
            La columna, o ``None`` si no existe.
        """
        for columna in self._columnas:
            if columna.nombre == nombre:
                return columna
        return None

    def con_filas(self, filas: tuple[dict, ...] | list[dict]) -> "Tabla":
        """Devuelve la misma tabla (mismas columnas) con otras filas.

        Args:
            filas: filas nuevas.

        Returns:
            Tabla nueva con estas columnas y las filas dadas.
        """
        return Tabla(self._columnas, filas)

    def __eq__(self, otro: object) -> bool:
        if not isinstance(otro, Tabla):
            return NotImplemented
        return self._columnas == otro._columnas and self._filas == otro._filas

    def __repr__(self) -> str:
        return f"Tabla(columnas={self._columnas!r}, filas={len(self._filas)})"


def es_vacio(valor: object) -> bool:
    """Dice si un valor está vacío (``None`` o texto en blanco).

    Args:
        valor: valor de celda.

    Returns:
        ``True`` si está vacío.
    """
    return valor is None or (isinstance(valor, str) and (not valor or valor.isspace()))


# Meses en español, nombre completo y abreviatura habitual, sin acentos.
_MESES: dict[str, int] = {
    "enero": 1,
    "ene": 1,
    "febrero": 2,
    "feb": 2,
    "marzo": 3,
    "mar": 3,
    "abril": 4,
    "abr": 4,
    "mayo": 5,
    "may": 5,
    "junio": 6,
    "jun": 6,
    "julio": 7,
    "jul": 7,
    "agosto": 8,
    "ago": 8,
    "septiembre": 9,
    "setiembre": 9,
    "sep": 9,
    "sept": 9,
    "octubre": 10,
    "oct": 10,
    "noviembre": 11,
    "nov": 11,
    "diciembre": 12,
    "dic": 12,
}
# Día de semana delante («lunes, 12 de noviembre de 2026»): se acepta y
# no se comprueba contra el calendario, manda la fecha escrita.
_DIA_SEMANA_RE = re.compile(
    r"^(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)"
    r"\.?\s*,?\s+"
    r"|^(?:lun|mar|mie|jue|vie|sab|dom)(?:\.|,)\s*"
)
_FECHA_ISO_ORDEN_RE = re.compile(r"^(\d{4})([-/.])(\d{1,2})\2(\d{1,2})$")
# En español manda día/mes siempre: «05/02» es 5 de febrero, nunca 2 de mayo.
_FECHA_DIA_MES_RE = re.compile(r"^(\d{1,2})([-/.])(\d{1,2})(?:\2(\d{2}|\d{4}))?$")
_FECHA_DIA_MES_TEXTO_RE = re.compile(r"^(\d{1,2})(?: de)? ([a-z]+)\.?(?: de)?(?: (\d{2}|\d{4}))?$")
_FECHA_MES_TEXTO_DIA_RE = re.compile(r"^([a-z]+)\.? (\d{1,2})(?: (\d{2}|\d{4}))?$")


def _sin_acentos(texto: str) -> str:
    """Minúsculas sin acentos para reconocer meses y días de semana."""
    descompuesto = unicodedata.normalize("NFD", texto.casefold())
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def _anio_resuelto(anio: str | None) -> int:
    """Año de una fecha escrita.

    Sin año, el año en curso en Europe/Madrid (declarado en la ayuda:
    «12/11» es el 12 de noviembre de este año). Con dos cifras,
    00–49 son 2000–2049 y 50–99 son 1950–1999.
    """
    if anio is None:
        return datetime.now(ZoneInfo("Europe/Madrid")).year
    valor = int(anio)
    if len(anio) == 2:
        return 2000 + valor if valor <= 49 else 1900 + valor
    return valor


def _fecha_segura(anio: str | None, mes: int, dia: int) -> date | None:
    """Fecha si existe en el calendario; «31/02» no se inventa."""
    try:
        return date(_anio_resuelto(anio), mes, dia)
    except ValueError:
        return None


def interpretar_fecha(texto: str) -> date | None:
    """Fecha desde cualquier estilo habitual, o ``None`` si no lo es.

    Acepta, entre otros: «12/11» y «5/2» (sin año: el año en curso en
    Europe/Madrid), «12/11/26», «12/11/2026», «12-11-2026»,
    «12.11.2026», «2026-11-12», «2026/11/12», «12 nov 2026»,
    «12-nov-2026», «12 de noviembre de 2026», «noviembre 12, 2026» y
    con día de semana delante («lunes, 12 de noviembre de 2026»).
    En español manda día/mes siempre. Una fecha imposible («31/02»)
    devuelve ``None``: nunca se inventa otra.

    Args:
        texto: valor tal cual llegó.

    Returns:
        La fecha, o ``None`` si el texto no es una fecha válida.
    """
    limpio = " ".join(_sin_acentos(texto.strip()).split())
    limpio = _DIA_SEMANA_RE.sub("", limpio, count=1)
    coincidencia = _FECHA_ISO_ORDEN_RE.match(limpio)
    if coincidencia:
        anio, _sep, mes, dia = coincidencia.groups()
        return _fecha_segura(anio, int(mes), int(dia))
    coincidencia = _FECHA_DIA_MES_RE.match(limpio)
    if coincidencia:
        dia, _sep, mes, anio = coincidencia.groups()
        return _fecha_segura(anio, int(mes), int(dia))
    # Mes en texto: los separadores y la coma pasan a espacios.
    con_espacios = " ".join(limpio.replace("-", " ").replace("/", " ").replace(",", " ").split())
    coincidencia = _FECHA_DIA_MES_TEXTO_RE.match(con_espacios)
    if coincidencia:
        dia, mes_texto, anio = coincidencia.groups()
        mes = _MESES.get(mes_texto)
        return _fecha_segura(anio, mes, int(dia)) if mes else None
    coincidencia = _FECHA_MES_TEXTO_DIA_RE.match(con_espacios)
    if coincidencia:
        mes_texto, dia, anio = coincidencia.groups()
        mes = _MESES.get(mes_texto)
        return _fecha_segura(anio, mes, int(dia)) if mes else None
    return None


def _hora_desde_partes(
    hora: str, minuto: str, segundo: str | None, fraccion: str | None, am_pm: str | None
) -> time | None:
    """Hora válida desde sus partes, con a. m./p. m. si viene."""
    valor_hora = int(hora)
    if am_pm:
        if not 1 <= valor_hora <= 12:
            return None
        es_pm = am_pm.casefold().replace(".", "").replace(" ", "").startswith("p")
        valor_hora = valor_hora % 12 + (12 if es_pm else 0)
    microsegundos = int((fraccion or "0").ljust(6, "0"))
    try:
        return time(valor_hora, int(minuto), int(segundo or 0), microsegundos)
    except ValueError:
        return None


_FECHA_HORA_TEXTO_RE = re.compile(
    r"^(.+?)[T ]+(\d{1,2}):(\d{2})(?::(\d{2})(?:\.(\d{1,6}))?)?"
    r"\s*(a\.?\s?m\.?|p\.?\s?m\.?|am|pm)?"
    r"\s*(Z|[+-]\d{2}:?\d{2})?$",
    re.IGNORECASE,
)


def _desplazamiento_zona(zona: str) -> timedelta | None:
    """Desplazamiento de una zona «+01:00», o ``None`` si no existe.

    Un desplazamiento real va de -14:00 a +14:00 y sus minutos son
    00-59: «+99:99» y «+01:99» no son zonas, son texto que no encaja
    (antes el segundo inventaba una zona de +02:39 y el primero, en
    fechas escritas en llano, rompía con un error en inglés).
    """
    digitos = zona[1:].replace(":", "")
    horas, minutos = int(digitos[:2]), int(digitos[2:])
    if minutos > 59 or horas > 14 or (horas == 14 and minutos):
        return None
    desplazamiento = timedelta(hours=horas, minutes=minutos)
    return -desplazamiento if zona[0] == "-" else desplazamiento


def interpretar_momento(texto: str) -> datetime | None:
    """Fecha con hora desde cualquier estilo habitual, o ``None``.

    Acepta la fecha en cualquier estilo de ``interpretar_fecha`` seguida
    de la hora («12/11/2026 09:30», «12 nov 2026 09:30:15») y el ISO con
    T y zona («2026-11-12T09:30:00+01:00»), que conserva su zona.

    Args:
        texto: valor tal cual llegó.

    Returns:
        El momento, o ``None`` si el texto no es una fecha con hora válida.
    """
    limpio = texto.strip()
    if _FECHA_HORA_RE.match(limpio):
        zona_iso = re.search(r"([+-]\d{2}:?\d{2})$", limpio)
        if zona_iso and _desplazamiento_zona(zona_iso.group(1)) is None:
            return None
        normalizado = limpio.replace(" ", "T", 1)
        if normalizado.endswith(("Z", "z")):
            normalizado = normalizado[:-1] + "+00:00"
        try:
            return datetime.fromisoformat(normalizado)
        except ValueError:
            return None
    coincidencia = _FECHA_HORA_TEXTO_RE.match(limpio)
    if not coincidencia:
        return None
    parte_fecha, hora, minuto, segundo, fraccion, am_pm, zona = coincidencia.groups()
    fecha = interpretar_fecha(parte_fecha)
    hora_valida = _hora_desde_partes(hora, minuto, segundo, fraccion, am_pm)
    if fecha is None or hora_valida is None:
        return None
    momento = datetime.combine(fecha, hora_valida)
    if zona:
        if zona in ("Z", "z"):
            return momento.replace(tzinfo=UTC)
        desplazamiento = _desplazamiento_zona(zona)
        if desplazamiento is None:
            return None
        return momento.replace(tzinfo=timezone(desplazamiento))
    return momento


def _hora_valida(texto: str) -> time | None:
    """Interpreta una hora hh:mm[:ss] (con a. m./p. m. si viene)."""
    coincidencia = _HORA_RE.match(texto)
    if not coincidencia:
        return None
    return _hora_desde_partes(*coincidencia.groups())


def minutos_desde_texto(texto: str) -> int | float | None:
    """Minutos de una duración escrita, o ``None`` si no lo es.

    Acepta «7:30», «30:15», «-1:30», «7:30:30», «7h 30min»,
    «7h 30min 15s», «7,5 h» y «90 min». Los minutos y segundos de la
    forma con dos puntos
    deben ser 00–59: «7:75» no es una duración.
    """
    limpio = texto.strip()
    coincidencia = _DURACION_RE.match(limpio)
    if coincidencia:
        signo, horas, minutos, segundos, fraccion = coincidencia.groups()
        if not fraccion:
            # Entero exacto aunque las horas sean enormes: pasar por
            # float cambiaba las últimas cifras o desbordaba.
            segundos_total = int(horas) * 3600 + int(minutos) * 60 + int(segundos or 0)
            return _minutos_desde_segundos(segundos_total, signo)
        if len(horas.lstrip("0")) > 15:
            return None
        segundos_total = int(segundos or 0) + float(f"0.{fraccion}")
        total = int(horas) * 60 + int(minutos) + segundos_total / 60
        if not math.isfinite(total):
            return None
        total = -total if signo == "-" else total
        return int(total) if float(total).is_integer() else total
    coincidencia = _DURACION_HM_RE.match(limpio)
    if coincidencia and (coincidencia.group(2) or coincidencia.group(3) or coincidencia.group(4)):
        signo, horas, minutos, segundos = coincidencia.groups()
        partes = (horas or "0", minutos or "0", segundos or "0")
        if all(parte.isdigit() for parte in partes):
            segundos_total = int(partes[0]) * 3600 + int(partes[1]) * 60 + int(partes[2])
            return _minutos_desde_segundos(segundos_total, signo)
        total = (
            float(partes[0].replace(",", ".")) * 60
            + float(partes[1].replace(",", "."))
            + float(partes[2].replace(",", ".")) / 60
        )
        if not math.isfinite(total):
            return None
        total = -total if signo == "-" else total
        return int(total) if float(total).is_integer() else total
    return None


def _minutos_desde_segundos(segundos_total: int, signo: str) -> int | float | None:
    """Minutos exactos desde segundos enteros, sin inventar cifras.

    Si los segundos no dan minutos enteros y el total es tan grande
    que un float ya no distingue el segundo, no se finge un valor:
    ``None`` (no encaja como duración guardable) antes que una cifra
    cambiada en silencio.
    """
    if segundos_total % 60 == 0:
        total = segundos_total // 60
        return -total if signo == "-" else total
    if segundos_total > 2**53:
        return None
    total = segundos_total / 60
    return -total if signo == "-" else total


def partes_duracion(minutos: int | float) -> tuple[str, int, int, Decimal]:
    """Descompone minutos en (signo, horas, minutos, segundos) exactos.

    Con Decimal, no con float: una duración enorme (1e20 minutos)
    salía con las últimas cifras inventadas por el redondeo binario
    («1666666666666666752h») y una de 1e308 desbordaba a infinito.
    ``Decimal`` del entero y del float es su valor exacto, sin tope
    de float; los segundos se escriben con 6 decimales como siempre.
    """
    if isinstance(minutos, float) and not math.isfinite(minutos):
        raise ValueError("La duración no es un número finito y no se puede escribir tal cual.")
    valor = Decimal(minutos)
    signo = "-" if valor < 0 else ""
    digitos = len(valor.as_tuple().digits)
    precision = max(60, digitos + 20, (valor.adjusted() + 20) if valor else 60)
    with localcontext() as contexto:
        contexto.prec = precision
        segundos_totales = abs(valor) * 60
        horas = int(segundos_totales // 3600)
        resto = segundos_totales - horas * 3600
        minutos_resto = int(resto // 60)
        segundos = resto - minutos_resto * 60
        # Si los segundos redondean a 60 al escribirlos con 6
        # decimales, se lleva el minuto en vez de enseñar «60s».
        if segundos.quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN) == 60:
            segundos = Decimal(0)
            minutos_resto += 1
            if minutos_resto == 60:
                minutos_resto = 0
                horas += 1
    return signo, horas, minutos_resto, segundos


def formatear_duracion(minutos: int | float) -> str:
    """Duración en minutos como «7:30» (con segundos si hacen falta)."""
    # La fracción de segundo se conserva: redondear a segundos enteros
    # convertía 0,06 s en «0:00» sin decir nada. La descomposición es
    # exacta (ver ``partes_duracion``) también con duraciones enormes.
    signo, horas, minutos_resto, segundos = partes_duracion(minutos)
    base = f"{signo}{horas}:{minutos_resto:02d}"
    if segundos:
        if segundos == int(segundos):
            base += f":{int(segundos):02d}"
        else:
            texto = f"{segundos:09.6f}".rstrip("0").rstrip(".")
            base += f":{texto}"
    return base


@lru_cache(maxsize=65536)
def _clasificar_texto(texto_original: str) -> str:
    """Clasifica un texto con caché: en una tabla los valores se repiten."""
    return _clasificar_valor_sin_cache(texto_original)


def clasificar_valor(valor: Valor) -> str:
    """Tipo más específico de un valor no vacío.

    Args:
        valor: valor de celda no vacío.

    Returns:
        Uno de los tipos cerrados. ``1``/``0`` nunca son ``si_no``;
        «45,99», «45.99» y «1.250,50» son ``numero``; «12/11» es
        ``fecha`` (año en curso); «juan@email» es ``texto``; una
        fecha imposible («31/02») es ``texto``.
    """
    if isinstance(valor, str):
        return _clasificar_texto(valor)
    return _clasificar_valor_sin_cache(valor)


def _clasificar_valor_sin_cache(valor: Valor) -> str:
    """Clasificación completa sin caché (ver ``clasificar_valor``)."""
    if isinstance(valor, bool):
        return "si_no"
    if isinstance(valor, int):
        return "entero"
    if isinstance(valor, float):
        # NaN/Infinity no son cantidades: texto, y la fila se aparta.
        return "numero" if math.isfinite(valor) else "texto"
    if not isinstance(valor, str):
        return "texto"
    texto = valor.strip()
    if not texto:
        return "texto"
    minusculas = texto.casefold()
    if minusculas in _SI or minusculas in _NO:
        return "si_no"
    if texto.endswith("%"):
        interior = texto[:-1].strip()
        if interpretar_numero(interior) is not None:
            return "porcentaje"
    # Un teléfono con espacios («654 987 321») no es una cantidad,
    # aunque como miles con espacio encajaría: se queda en texto y
    # solo se convierte si la persona lo pide a propósito.
    if _TELEFONO_RE.match(texto):
        return "texto"
    numero = interpretar_numero(texto)
    if numero is not None:
        return "entero" if isinstance(numero, int) else "numero"
    if interpretar_momento(texto) is not None:
        return "fecha_hora"
    if interpretar_fecha(texto) is not None:
        return "fecha"
    minutos = minutos_desde_texto(texto)
    if minutos is not None and (
        texto.startswith(("-", "+"))
        or abs(minutos) >= 24 * 60
        or "h" in texto.casefold()
        or "min" in texto.casefold()
    ):
        return "duracion"
    if _hora_valida(texto) is not None:
        return "hora"
    if es_correo_valido(texto):
        return "email"
    if es_direccion_web_valida(texto):
        return "url"
    return "texto"


def es_correo_valido(texto: str) -> bool:
    """Dice si un texto es un correo válido, con la regla de la detección.

    Args:
        texto: texto ya recortado de espacios.

    Returns:
        ``True`` si tiene forma de correo con dominio y extensión
        («ana@ejemplo.es» sí; «juan@email» no).
    """
    return _EMAIL_RE.match(texto) is not None


def es_direccion_web_valida(texto: str) -> bool:
    """Dice si un texto es una dirección web válida, como en la detección.

    Args:
        texto: texto ya recortado de espacios.

    Returns:
        ``True`` si es http(s) con servidor con punto o localhost.
    """
    if not _URL_RE.match(texto):
        return False
    anfitrion = texto.split("://", 1)[1].split("/")[0].split(":")[0]
    return "." in anfitrion or anfitrion.casefold() == "localhost"


def encaja(valor: Valor, tipo: str) -> bool:
    """Dice si un valor encaja con un tipo de columna.

    Args:
        valor: valor de celda.
        tipo: tipo de la columna.

    Returns:
        ``True`` si está vacío (encaja siempre), si el tipo es ``texto``
        (todo encaja), si es entero y el tipo ``numero``, o si su
        clasificación es exactamente el tipo.

    Raises:
        ValueError: si el tipo no existe.
    """
    if tipo == "texto":
        return True
    if tipo not in TIPOS:
        validar_en_opciones(tipo, "tipo de columna", TIPOS)
    if valor is None or (type(valor) is str and (not valor or valor.isspace())):
        return True
    if type(valor) is str:
        return _encaja_texto(valor, tipo)
    clasificado = clasificar_valor(valor)
    if clasificado == tipo:
        return True
    if clasificado == "entero" and tipo == "numero":
        return True
    # Un número ya guardado sin decimales (45.0, típico de Excel o
    # de una media que sale exacta) es un entero de verdad, igual
    # que el texto «45,0» ya encajaba; 46.5 sigue sin encajar.
    if (
        clasificado == "numero"
        and tipo == "entero"
        and isinstance(valor, int | float)
        and not isinstance(valor, bool)
        and float(valor).is_integer()
    ):
        return True
    # Un número guardado en una columna porcentaje son sus puntos
    # porcentuales (28,5 en la columna es 28,5 %): encaja.
    if clasificado in ("entero", "numero") and tipo == "porcentaje":
        return True
    # Un número en una columna duración son sus minutos (450 = 7:30).
    return clasificado in ("entero", "numero") and tipo == "duracion"


@lru_cache(maxsize=65536)
def _encaja_texto(valor: str, tipo: str) -> bool:
    """``encaja`` para textos con caché: los valores se repiten mucho."""
    clasificado = _clasificar_texto(valor)
    if tipo in ("entero", "numero", "porcentaje"):
        # «654 987 321» se clasifica texto (teléfono), pero encaja como
        # número si la columna se declaró número a propósito.
        texto = valor.strip()
        if tipo == "porcentaje" and texto.endswith("%"):
            texto = texto[:-1].strip()
        numero = interpretar_numero(texto)
        if numero is None:
            return False
        return tipo != "entero" or float(numero).is_integer()
    if tipo == "duracion":
        # «7:30» se clasifica hora por ambiguo, pero encaja como
        # duración si la columna se declaró duración a propósito.
        return minutos_desde_texto(valor.strip()) is not None
    return (
        clasificado == tipo
        or (clasificado == "entero" and tipo == "numero")
        or (clasificado in ("entero", "numero") and tipo == "porcentaje")
    )


def _parece_telefono(valores: list[Valor]) -> bool:
    """Mayoría de valores con pinta de teléfono: no son cantidades.

    Sin esta regla, una columna de teléfonos se detectaría como ``entero``
    y el aviso contaría como malos el teléfono con espacios y cualquier
    texto, cuando el problema real es que un teléfono no se suma.
    """
    if len(valores) < 2:
        return False
    telefonos = sum(
        1 for valor in valores if isinstance(valor, str) and _TELEFONO_RE.match(valor.strip())
    )
    return telefonos * 2 >= len(valores)


def _parece_codigo_con_ceros(valores: list[Valor]) -> bool:
    """Mayoría de enteros con cero a la izquierda: son códigos, no cantidades."""
    if len(valores) < 2:
        return False
    codigos = sum(
        1 for valor in valores if isinstance(valor, str) and re.match(r"^0\d+$", valor.strip())
    )
    return codigos * 2 >= len(valores)


def detectar_tipos(columnas: list[str], filas: list[dict]) -> list[Columna]:
    """Detecta el tipo de cada columna mirando sus valores en bruto.

    Args:
        columnas: nombres de columna, en orden.
        filas: filas nombre→valor tal cual llegaron.

    Returns:
        Una ``Columna`` por nombre. El tipo es la moda de las clasificaciones
        específicas (entero y numero se funden: ``numero`` si hay decimales,
        ``entero`` si todos son enteros); si la moda es ``texto`` o los que
        encajan son menos de la mitad de los no vacíos, el tipo es ``texto``.
        Las columnas de teléfonos o de códigos con ceros a la izquierda se
        quedan en ``texto``: no son cantidades.
    """
    resultado: list[Columna] = []
    for nombre in columnas:
        valores: list[Valor] = []
        for fila in filas:
            valor = fila.get(nombre)
            if not es_vacio(valor):
                valores.append(valor)
                if len(valores) >= 100:
                    break
        resultado.append(Columna(nombre, _detectar_tipo(valores)))
    return resultado


def _detectar_tipo(valores: list[Valor]) -> str:
    """Tipo detectado para los valores no vacíos de una columna."""
    if not valores:
        return "texto"
    if _parece_telefono(valores) or _parece_codigo_con_ceros(valores):
        return "texto"
    conteo: Counter[str] = Counter(clasificar_valor(valor) for valor in valores)
    # Una duración inconfundible («30:15») tiñe la columna: los «7:30»
    # de al lado son duraciones, no horas del día.
    if conteo["duracion"] and conteo["hora"]:
        conteo["duracion"] += conteo.pop("hora")
    numericos = conteo["entero"] + conteo["numero"]
    candidatos: dict[str, int] = {
        tipo: cantidad for tipo, cantidad in conteo.items() if tipo != "texto"
    }
    if numericos:
        candidatos.pop("entero", None)
        candidatos.pop("numero", None)
        candidatos["numero" if conteo["numero"] else "entero"] = numericos
    if not candidatos:
        return "texto"
    # Moda determinista: más cantidad; a igualdad, el orden de TIPOS.
    tipo, cantidad = max(candidatos.items(), key=lambda par: (par[1], -TIPOS.index(par[0])))
    if cantidad * 2 < len(valores):
        return "texto"
    return tipo


def aviso_tipos(columnas: list[str], filas: list[dict]) -> dict:
    """Aviso de valores que no encajan con el tipo detectado de su columna.

    Args:
        columnas: nombres de columna, en orden.
        filas: filas nombre→valor tal cual llegaron.

    Returns:
        ``{"total": int, "detalle": [...], "columnas": [...]}``. El detalle
        lleva como mucho 5 ejemplos por columna y ``columnas`` resume cada
        columna afectada (cuántos valores no encajan de cuántos, el tipo
        detectado y cuántos ejemplos quedan fuera), para que un archivo con
        un millón de valores malos no produzca un aviso de un millón de
        líneas. Solo avisa: los datos quedan en bruto.
    """
    detectadas = detectar_tipos(columnas, filas)
    detalle: list[dict] = []
    resumen: list[dict] = []
    total = 0
    for columna in detectadas:
        if columna.tipo == "texto":
            continue
        valores = 0
        no_encajan = 0
        ejemplos: list = []
        for fila in filas:
            valor = fila.get(columna.nombre)
            if es_vacio(valor):
                continue
            valores += 1
            if not encaja(valor, columna.tipo):
                no_encajan += 1
                if len(ejemplos) < 5 and valor not in ejemplos:
                    ejemplos.append(valor)
                    detalle.append({"columna": columna.nombre, "valor": valor})
        if no_encajan:
            total += no_encajan
            resumen.append(
                {
                    "columna": columna.nombre,
                    "tipo": columna.tipo,
                    "no_encajan": no_encajan,
                    "valores": valores,
                    "ejemplos": ejemplos,
                    "restantes": no_encajan - len(ejemplos),
                    # Ningún valor encaja: la detección ha descuadrado y
                    # el aviso debe decirlo y sugerir cambiar el tipo.
                    "columna_entera": no_encajan == valores,
                }
            )
    return {"total": total, "detalle": detalle, "columnas": resumen}


_ESPACIOS_MILES = " \u00a0\u202f\u2009"
_NUMERO_ESPACIOS_RE = re.compile(r"^(\d{1,3}(?: \d{3})+)(?:([.,])(\d*))?$")
_EXPONENTE_RE = re.compile(r"^(.+?)[eE]([+-]?\d+)$")


def _grupos_miles_validos(parte_entera: str, separador: str) -> str | None:
    """Dígitos de la parte entera si los grupos de miles son de tres."""
    grupos = parte_entera.split(separador)
    if not grupos[0].isdigit() or len(grupos[0]) > 3:
        return None
    if any(len(grupo) != 3 or not grupo.isdigit() for grupo in grupos[1:]):
        return None
    return "".join(grupos)


_SIMBOLOS_MONEDA = "€$£¥₹₽"
_CODIGOS_MONEDA = frozenset(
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


def _sin_moneda(texto: str) -> str:
    """Quita el adorno de moneda de un extremo, si lo hay.

    Símbolo (€, $, £, ¥, ₹, ₽) o código ISO habitual (EUR, USD, GBP…)
    al principio o al final. La moneda en sí no se pierde en la
    llegada: viaja escrita en la celda («1.234,56 USD») y la llegada
    avisa si en la hoja hay monedas distintas, para no sumarlas
    entre sí sin saberlo.
    """
    limpio = texto.strip()
    if limpio[:1] in _SIMBOLOS_MONEDA:
        return limpio[1:].strip()
    if limpio[-1:] in _SIMBOLOS_MONEDA:
        return limpio[:-1].strip()
    if len(limpio) > 3 and limpio[:3].upper() in _CODIGOS_MONEDA and limpio[3] in " \t\u00a0":
        return limpio[3:].strip()
    if len(limpio) > 3 and limpio[-3:].upper() in _CODIGOS_MONEDA and limpio[-4] in " \t\u00a0":
        return limpio[:-3].strip()
    return limpio


def _numero_canonico(texto: str) -> str | None:
    """Número desde cualquier estilo habitual, o ``None`` si no lo es.

    Acepta decimal con coma o con punto mezclados en la misma columna
    («1234,56» y «1234.56»), miles con el otro signo («1.234,56» y
    «1,234.56»: manda como decimal el último signo), miles con espacio
    normal o fino («1 234,56»), signo, contable entre paréntesis
    («(1.234,56)» es negativo), moneda en euros al principio o al
    final («1.234,56 €», «€ 1.234,56», «(250,00 €)», «1.234,56 EUR»,
    como llega el
    extracto del banco), «,5» y «.5», «5,» y «5.», y exponente
    («1,5e3»). Regla ambigua declarada, la de siempre en la app:
    «1.234» y «1,234» con un solo signo son decimales (1,234), no
    miles; los miles sin decimales necesitan dos grupos («1.250.000»)
    o espacio («1 250»). Lo que no encaja devuelve ``None``: nunca
    cero ni un truncado en silencio.

    Args:
        texto: valor tal cual llegó.

    Returns:
        Texto canónico con punto decimal («-1234.56», con los ceros
        finales tal cual vinieron) o ``None`` si no es un número.
    """
    limpio = texto.strip()
    if not limpio:
        return None
    # Moneda solo como adorno en un extremo: «1.234,56 €»,
    # «€ 1.234,56», «$1,234.56» o dentro del contable «(250,00 €)».
    # Un «€/mes» o
    # cualquier otra letra sigue sin ser un número.
    limpio = _sin_moneda(limpio)
    if not limpio:
        return None
    negativo = False
    if limpio.startswith("(") and limpio.endswith(")"):
        # Contable: «(1.234,56)» es -1234,56; sin signo dentro.
        negativo = True
        limpio = _sin_moneda(limpio[1:-1].strip())
        if limpio[:1] in "+-":
            return None
    if limpio[:1] in "+-":
        negativo = limpio[0] == "-"
        limpio = limpio[1:].strip()
    if not limpio or any(c.isalpha() and c not in "eE" for c in limpio):
        return None
    exponente = 0
    coincidencia = _EXPONENTE_RE.match(limpio)
    if coincidencia and coincidencia.group(1)[-1:].isdigit():
        limpio, exponente = coincidencia.group(1), int(coincidencia.group(2))
    for espacio in _ESPACIOS_MILES[1:]:
        limpio = limpio.replace(espacio, " ")
    canonico: str | None
    if " " in limpio:
        coincidencia = _NUMERO_ESPACIOS_RE.match(limpio)
        if not coincidencia:
            return None
        entero, _sep, decimales = coincidencia.groups()
        digitos = entero.replace(" ", "")
        canonico = f"{digitos}.{decimales}" if decimales else digitos
        if _sep and not decimales:
            canonico = f"{digitos}.0"
    elif "." in limpio and "," in limpio:
        # Con los dos signos, el último es el decimal y el otro, miles.
        decimal = "." if limpio.rfind(".") > limpio.rfind(",") else ","
        miles = "," if decimal == "." else "."
        parte_entera, _, decimales = limpio.rpartition(decimal)
        digitos = _grupos_miles_validos(parte_entera, miles)
        if digitos is None or not decimales.isdigit():
            return None
        canonico = f"{digitos}.{decimales}"
    elif "." in limpio or "," in limpio:
        separador = "." if "." in limpio else ","
        if limpio.count(separador) > 1:
            digitos = _grupos_miles_validos(limpio, separador)
            canonico = digitos
        else:
            parte_entera, _, decimales = limpio.partition(separador)
            if parte_entera and not parte_entera.isdigit():
                return None
            if decimales and not decimales.isdigit():
                return None
            if not parte_entera and not decimales:
                return None
            canonico = f"{parte_entera or '0'}.{decimales or '0'}"
    elif limpio.isdigit():
        canonico = limpio
    else:
        return None
    if canonico is None:
        return None
    if exponente:
        canonico = f"{canonico}e{exponente}"
    return ("-" if negativo else "") + canonico


def interpretar_numero(texto: str) -> int | float | None:
    """Número desde cualquier estilo habitual, o ``None`` si no lo es.

    Ver ``_numero_canonico`` para los estilos y la regla ambigua
    declarada («1.234» y «1,234» son decimales).

    Args:
        texto: valor tal cual llegó.

    Returns:
        ``int`` si no hay decimales, ``float`` si los hay, o ``None``
        (también si desborda, como «1e309»).
    """
    canonico = _numero_canonico(texto)
    if canonico is None:
        return None
    if "." not in canonico and "e" not in canonico:
        return int(canonico)
    numero = float(canonico)
    return numero if math.isfinite(numero) else None


def decimal_desde_texto(texto: str) -> Decimal | None:
    """Decimal exacto desde cualquier estilo habitual, o ``None``.

    Conserva la escala escrita («1.250,50» es Decimal('1250.50')) para
    buscar, ordenar y sumar sin perder los ceros finales.

    Args:
        texto: valor tal cual llegó.

    Returns:
        El ``Decimal`` exacto, o ``None`` si no es un número.
    """
    canonico = _numero_canonico(texto)
    return Decimal(canonico) if canonico is not None else None


def _numero_desde_texto(texto: str) -> int | float:
    """Número desde texto en cualquier estilo, o error en llano."""
    numero = interpretar_numero(texto)
    if numero is None:
        if _numero_canonico(texto) is not None:
            raise ValueError(f"«{texto}» es demasiado grande para ser un número usable.")
        raise ValueError(
            f"«{texto}» no es un número (por ejemplo, 45,99, 45.99, 1.234,56 o 1.234,56 €)."
        )
    return numero


def convertir(valor: Valor, tipo: str) -> Valor:
    """Convierte un valor a un tipo, o explica por qué no se puede.

    Args:
        valor: valor en bruto. Vacío se queda vacío (``None``), salvo a
            ``texto``, que devuelve el texto tal cual.
        tipo: tipo destino.

    Returns:
        A ``numero``/``entero`` un ``int``/``float``; a ``fecha`` texto ISO
        ``yyyy-mm-dd``; a ``si_no`` un ``bool``; a ``texto`` el texto tal
        cual, sin recortar.

    Raises:
        ValueError: si el tipo no existe o el valor no se puede convertir,
            con el motivo en lenguaje llano.
    """
    validar_en_opciones(tipo, "tipo de columna", TIPOS)
    if tipo == "texto":
        if valor is None:
            return None
        if isinstance(valor, bool):
            return "sí" if valor else "no"
        return valor if isinstance(valor, str) else _texto_de_numero(valor)
    if es_vacio(valor):
        return None
    if tipo in ("entero", "numero"):
        return _convertir_numero(valor, tipo)
    if tipo == "porcentaje":
        # «28,5 %» y 28,5 son lo mismo: puntos porcentuales.
        if isinstance(valor, str) and valor.strip().endswith("%"):
            return _convertir_numero(valor.strip()[:-1].strip(), "numero")
        return _convertir_numero(valor, "numero")
    if tipo == "duracion":
        if isinstance(valor, bool):
            raise ValueError(f"«{valor}» es un sí/no, no una duración.")
        if isinstance(valor, int | float):
            if isinstance(valor, float) and not math.isfinite(valor):
                raise ValueError(f"«{valor}» no es una duración usable.")
            return valor  # ya son minutos
        minutos = minutos_desde_texto(valor.strip()) if isinstance(valor, str) else None
        if minutos is None:
            raise ValueError(f"«{valor}» no es una duración válida (por ejemplo, 7:30 o 7h 30min).")
        return minutos
    if tipo == "si_no":
        return _convertir_si_no(valor)
    if tipo in ("fecha", "fecha_hora", "hora"):
        return _convertir_fecha(valor, tipo)
    # email y url: se validan y se devuelven sin espacios de los extremos.
    if not isinstance(valor, str) or clasificar_valor(valor) != tipo:
        nombre = (
            "un correo válido (por ejemplo, ana@ejemplo.es)"
            if tipo == "email"
            else "una dirección web válida (por ejemplo, https://ejemplo.es)"
        )
        raise ValueError(f"«{valor}» no parece {nombre}.")
    return valor.strip()


def _texto_de_numero(valor: int | float) -> str:
    """Texto de un número sin decimales innecesarios."""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor)


def _convertir_numero(valor: Valor, tipo: str) -> int | float:
    """Convierte a entero o numero."""
    if isinstance(valor, bool):
        raise ValueError(f"«{valor}» es un sí/no, no un número.")
    if isinstance(valor, int | float):
        numero: int | float = valor
    elif isinstance(valor, str):
        numero = _numero_desde_texto(valor.strip())
    else:
        raise ValueError(f"«{valor}» no es un número (por ejemplo, 45,99, 45.99 o 1.234,56).")
    if isinstance(numero, float) and not math.isfinite(numero):
        raise ValueError(f"«{valor}» es demasiado grande para ser un número usable.")
    if tipo == "entero":
        if isinstance(numero, float):
            if not numero.is_integer():
                raise ValueError(
                    f"«{valor}» tiene decimales y no cabe en un número "
                    "sin decimales, que sería, por ejemplo, 45."
                )
            return int(numero)
        return numero
    return numero


def _convertir_si_no(valor: Valor) -> bool:
    """Convierte a sí/no; 1 y 0 solo aquí, al convertir a propósito."""
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, int) and valor in (0, 1):
        return bool(valor)
    if isinstance(valor, str):
        minusculas = valor.strip().casefold()
        if minusculas in _SI:
            return True
        if minusculas in _NO:
            return False
    raise ValueError(f"«{valor}» no es un sí ni un no (escribe «sí» o «no»).")


def _hora_iso(hora: time) -> str:
    """Hora ISO sin perder la fracción de segundo si la trae."""
    if hora.microsecond:
        return hora.isoformat(timespec="microseconds")
    return hora.isoformat(timespec="seconds" if hora.second else "minutes")


def _convertir_fecha(valor: Valor, tipo: str) -> str:
    """Convierte a fecha, fecha_hora u hora en texto ISO."""
    if not isinstance(valor, str):
        raise ValueError(f"«{valor}» no es una fecha ni una hora.")
    texto = valor.strip()
    fecha = interpretar_fecha(texto)
    momento = interpretar_momento(texto)
    hora = _hora_valida(texto)
    if tipo == "fecha":
        if fecha is not None:
            return fecha.isoformat()
        if momento is not None:
            return momento.date().isoformat()
        raise ValueError(
            f"«{valor}» no es una fecha válida (por ejemplo, 05/02/2026, "
            "05/02 sin año —vale el año en curso—, 2026-02-05 o "
            "5 de febrero de 2026; en español manda día/mes)."
        )
    if tipo == "fecha_hora":
        if momento is not None:
            return momento.isoformat()
        if fecha is not None:
            return datetime(fecha.year, fecha.month, fecha.day).isoformat()
        raise ValueError(
            f"«{valor}» no es una fecha con hora válida (por ejemplo, "
            "05/02/2026 09:30 o 2026-02-05T09:30)."
        )
    if hora is not None:
        return _hora_iso(hora)
    if momento is not None:
        return _hora_iso(momento.time())
    raise ValueError(f"«{valor}» no es una hora válida (por ejemplo, 09:30).")


def etiqueta_grupo(valor: Valor) -> str:
    """Etiqueta visible de un grupo; el vacío es «sin valor».

    Una categoría que en los datos dice literalmente «sin valor» no
    puede llevar la misma etiqueta que el hueco vacío: se fundían en
    un solo grupo y las cifras mezclaban dos cosas distintas. Sale
    como «sin valor (escrito así en los datos)», también con otra
    capitalización, conservando cómo venía escrita. Es la misma
    etiqueta en la pieza y en el contraste con R: si cada uno
    etiquetara a su manera, R comparaba otro grupo (o ninguno).
    """
    if es_vacio(valor):
        return "sin valor"
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, str) and valor.strip().casefold() == "sin valor":
        return f"{valor} (escrito así en los datos)"
    return str(valor)


def clave_canonica(valor: Valor, tipo: str) -> tuple[str, object] | None:
    """Clave de igualdad de un valor según el tipo de su columna.

    Dos representaciones del mismo valor dan la misma clave: en una
    columna número «1», «1.0» y «01» son el mismo; en fecha
    «05/02/2026» y «2026-02-05» también; en fecha y hora el mismo
    instante con otra zona («10:00+01:00» y «09:00Z») también; en
    correo las mayúsculas no distinguen. En texto manda el texto tal
    cual: «001» y «1» son códigos distintos y no se funden, y un
    número guardado se distingue de su texto. Un valor que no encaja
    en el tipo conserva su texto como clave (solo coincide consigo
    mismo escrito igual), para no inventar igualdades ni perderlo.

    Args:
        valor: valor de celda en bruto.
        tipo: tipo declarado de la columna.

    Returns:
        Clave comparable y hashable, o ``None`` si el valor está vacío.
    """
    if es_vacio(valor):
        return None
    if tipo == "texto":
        if isinstance(valor, bool):
            return ("si_no", valor)
        if isinstance(valor, int | float):
            if isinstance(valor, float) and not math.isfinite(valor):
                return ("texto", str(valor))
            return ("numero", Decimal(str(valor)))
        return ("texto", valor)
    if isinstance(valor, bool) and tipo != "si_no":
        return ("si_no", valor)
    try:
        convertido = convertir(valor, tipo)
    except ValueError:
        return ("texto", valor.strip() if isinstance(valor, str) else str(valor))
    if tipo in ("entero", "numero", "porcentaje", "duracion"):
        assert isinstance(convertido, int | float)
        if isinstance(valor, str) and tipo != "duracion":
            # Decimal exacto desde el texto: pasar por float fundía
            # importes que solo difieren más allá de 15-16 cifras.
            texto = valor.strip()
            if tipo == "porcentaje" and texto.endswith("%"):
                texto = texto[:-1].strip()
            exacto = decimal_desde_texto(texto)
            if exacto is not None:
                return ("numero", exacto)
        return ("numero", Decimal(str(convertido)))
    if tipo == "si_no":
        return ("si_no", bool(convertido))
    if tipo == "email":
        return ("email", str(convertido).casefold())
    if tipo == "url":
        texto_url = str(convertido)
        esquema, separador, resto = texto_url.partition("://")
        anfitrion, barra, ruta = resto.partition("/")
        return ("url", f"{esquema.casefold()}{separador}{anfitrion.casefold()}{barra}{ruta}")
    if tipo == "fecha_hora":
        momento = datetime.fromisoformat(str(convertido))
        if momento.tzinfo is not None:
            # El mismo instante con otra zona es el mismo valor.
            return ("momento", momento.astimezone(UTC).replace(tzinfo=None).isoformat())
        return ("momento_sin_zona", momento.isoformat())
    # fecha y hora ya salen en ISO canónico de convertir().
    return (tipo, str(convertido))


def etiqueta_canonica(valor: Valor, tipo: str, registro: dict) -> str:
    """Etiqueta de grupo según el tipo: misma clave, mismo grupo.

    «05/02/2026» y «2026-02-05» en fecha, o «1» y «1.0» en número,
    son un solo grupo con la etiqueta de la primera escritura que
    llegó (``registro`` la recuerda entre filas). El vacío forma su
    grupo «sin valor».
    """
    clave = clave_canonica(valor, tipo) or ("vacio", None)
    return registro.setdefault(clave, etiqueta_grupo(valor))
