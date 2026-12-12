"""Tipos de columna, valores en bruto y tablas.

La carga es en bruto: un valor es ``str | int | float | bool | None`` tal cual
llegó. La detección de tipos solo avisa; nunca limpia ni reescribe datos.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time
from functools import lru_cache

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
_ENTERO_RE = re.compile(r"^[+-]?\d+$")
# Decimal con coma (miles opcionales con punto): «45,99», «1.250,50», «-0,5».
_NUMERO_COMA_RE = re.compile(r"^[+-]?(\d{1,3}(\.\d{3})+|\d+),\d+$")
# Decimal con punto: «45.99», «.5», exponente opcional «1.5e3».
_NUMERO_PUNTO_RE = re.compile(r"^[+-]?(\d+\.\d+|\.\d+)([eE][+-]?\d+)?$")
_NUMERO_ENTERO_EXP_RE = re.compile(r"^[+-]?\d+[eE][+-]?\d+$")
# Miles con punto sin decimales: «1.250.000» (un solo punto es decimal: «1.250»).
_MILES_RE = re.compile(r"^[+-]?\d{1,3}(\.\d{3}){2,}$")
_FECHA_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FECHA_ES_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_FECHA_HORA_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?"
    r"(Z|[+-]\d{2}:?\d{2})?$"
)
_HORA_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")
# Duración: puede pasar de 24 h y ser negativa; «7:30» a secas es
# ambiguo con la hora del día y se clasifica como hora, pero encaja
# también como duración si la persona elige ese tipo a propósito.
_DURACION_RE = re.compile(r"^([+-]?)(\d+):([0-5]\d)(?::([0-5]\d))?$")
_DURACION_HM_RE = re.compile(
    r"^([+-]?)\s*(?:(\d+(?:[.,]\d+)?)\s*h(?:oras?)?)?\s*"
    r"(?:(\d+)\s*(?:min(?:utos?)?|m))?$",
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


def _fecha_valida(texto: str) -> date | None:
    """Interpreta una fecha ISO o dd/mm/aaaa si existe en el calendario."""
    if _FECHA_ISO_RE.match(texto):
        try:
            return date.fromisoformat(texto)
        except ValueError:
            return None
    coincidencia = _FECHA_ES_RE.match(texto)
    if coincidencia:
        dia, mes, anio = (int(parte) for parte in coincidencia.groups())
        try:
            return date(anio, mes, dia)
        except ValueError:
            return None
    return None


def _fecha_hora_valida(texto: str) -> datetime | None:
    """Interpreta una fecha con hora ISO si es válida."""
    if not _FECHA_HORA_RE.match(texto):
        return None
    normalizado = texto.replace(" ", "T", 1)
    if normalizado.endswith("Z"):
        normalizado = normalizado[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalizado)
    except ValueError:
        return None


def _hora_valida(texto: str) -> time | None:
    """Interpreta una hora hh:mm[:ss] si es válida."""
    coincidencia = _HORA_RE.match(texto)
    if not coincidencia:
        return None
    hora, minuto, segundo = coincidencia.groups()
    try:
        return time(int(hora), int(minuto), int(segundo or 0))
    except ValueError:
        return None


def minutos_desde_texto(texto: str) -> int | float | None:
    """Minutos de una duración escrita, o ``None`` si no lo es.

    Acepta «7:30», «30:15», «-1:30», «7:30:30», «7h 30min», «7,5 h»
    y «90 min». Los minutos y segundos de la forma con dos puntos
    deben ser 00–59: «7:75» no es una duración.
    """
    limpio = texto.strip()
    coincidencia = _DURACION_RE.match(limpio)
    if coincidencia:
        signo, horas, minutos, segundos = coincidencia.groups()
        total = int(horas) * 60 + int(minutos) + int(segundos or 0) / 60
        total = -total if signo == "-" else total
        return int(total) if float(total).is_integer() else total
    coincidencia = _DURACION_HM_RE.match(limpio)
    if coincidencia and (coincidencia.group(2) or coincidencia.group(3)):
        signo, horas, minutos = coincidencia.groups()
        total = float((horas or "0").replace(",", ".")) * 60 + int(minutos or 0)
        if not math.isfinite(total):
            return None
        total = -total if signo == "-" else total
        return int(total) if float(total).is_integer() else total
    return None


def formatear_duracion(minutos: int | float) -> str:
    """Duración en minutos como «7:30» (con segundos si hacen falta)."""
    signo = "-" if minutos < 0 else ""
    segundos_totales = round(abs(float(minutos)) * 60)
    horas, resto = divmod(segundos_totales, 3600)
    minutos_resto, segundos = divmod(resto, 60)
    base = f"{signo}{horas}:{minutos_resto:02d}"
    return base + (f":{segundos:02d}" if segundos else "")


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
        «45,99» y «1.250,50» son ``numero``; «juan@email» es ``texto``;
        una fecha imposible («32/13/2026») es ``texto``.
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
        if (
            _ENTERO_RE.match(interior)
            or _NUMERO_COMA_RE.match(interior)
            or _NUMERO_PUNTO_RE.match(interior)
        ):
            try:
                return "porcentaje" if math.isfinite(_numero_desde_texto(interior)) else "texto"
            except (ValueError, OverflowError):
                return "texto"
    if _ENTERO_RE.match(texto) or _MILES_RE.match(texto):
        return "entero"
    if (
        _NUMERO_COMA_RE.match(texto)
        or _NUMERO_PUNTO_RE.match(texto)
        or _NUMERO_ENTERO_EXP_RE.match(texto)
    ):
        # «1e309» tiene forma de número pero desborda a infinito.
        try:
            return "numero" if math.isfinite(_numero_desde_texto(texto)) else "texto"
        except (ValueError, OverflowError):
            return "texto"
    if _fecha_valida(texto) is not None:
        return "fecha"
    if _fecha_hora_valida(texto) is not None:
        return "fecha_hora"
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


def _numero_desde_texto(texto: str) -> int | float:
    """Número desde texto español o con punto; entero si no hay decimales."""
    if _ENTERO_RE.match(texto):
        return int(texto)
    if _MILES_RE.match(texto):
        return int(texto.replace(".", ""))
    if _NUMERO_COMA_RE.match(texto):
        return float(texto.replace(".", "").replace(",", "."))
    if _NUMERO_PUNTO_RE.match(texto) or _NUMERO_ENTERO_EXP_RE.match(texto):
        return float(texto)
    raise ValueError(f"«{texto}» no es un número (por ejemplo, 45,99).")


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
        raise ValueError(f"«{valor}» no es un número (por ejemplo, 45,99).")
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


def _convertir_fecha(valor: Valor, tipo: str) -> str:
    """Convierte a fecha, fecha_hora u hora en texto ISO."""
    if not isinstance(valor, str):
        raise ValueError(f"«{valor}» no es una fecha ni una hora.")
    texto = valor.strip()
    fecha = _fecha_valida(texto)
    momento = _fecha_hora_valida(texto)
    hora = _hora_valida(texto)
    if tipo == "fecha":
        if fecha is not None:
            return fecha.isoformat()
        if momento is not None:
            return momento.date().isoformat()
        raise ValueError(f"«{valor}» no es una fecha válida (por ejemplo, 05/02/2026).")
    if tipo == "fecha_hora":
        if momento is not None:
            return momento.isoformat()
        if fecha is not None:
            return datetime(fecha.year, fecha.month, fecha.day).isoformat()
        raise ValueError(
            f"«{valor}» no es una fecha con hora válida (por ejemplo, 05/02/2026 09:30)."
        )
    if hora is not None:
        return hora.isoformat(timespec="seconds" if hora.second else "minutes")
    if momento is not None:
        return momento.time().isoformat(timespec="seconds" if momento.second else "minutes")
    raise ValueError(f"«{valor}» no es una hora válida (por ejemplo, 09:30).")
