"""Panel inferior único de datos: filas preparadas y consulta en servidor.

El panel enseña siempre el mismo conjunto (buenas y errores juntos) venga de
una fuente en bruto, de un nodo o de una salida. Este módulo es puro: recibe
columnas y filas ya obtenidas, las prepara una vez (número estable, error y
motivo, texto de búsqueda y claves de orden) y responde a cada consulta
(buscar, solo errores, ordenar, totales y página) sin tocar la base de datos
ni ejecutar el flujo. La preparación de una carga se puede cachear porque la
carga es inmutable; la consulta sobre lo preparado es la parte que debe ir
en centésimas con 100.000 filas.

Semántica que fija el contrato:

- ``total`` cuenta las filas tras buscar y solo_errores; ``total_general``
  las de antes de buscar (buenas + errores).
- ``total_filas_error`` cuenta los errores tras buscar, antes de
  solo_errores (solo los errores visibles de este conjunto, nunca los
  apartados aguas arriba: esos se avisan aparte), y
  ``total_filas_error_general`` los de antes de buscar.
- El número de fila es estable en el conjunto completo sin filtrar: en la
  fuente es el orden original 1..N; en nodo y salida las buenas van 1..N y
  los errores a continuación, porque no hay un índice original común.
- Si ``desde`` pasa del final se devuelve la última página válida y el
  ``desde`` real de esa página, para que la interfaz no enseñe un vacío.
"""

import math
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import Decimal, DecimalException, localcontext
from functools import lru_cache

from .tipos import (
    Columna,
    Valor,
    clasificar_valor,
    decimal_desde_texto,
    es_correo_valido,
    es_direccion_web_valida,
    es_vacio,
    interpretar_fecha,
    interpretar_momento,
)
from .validaciones import validar_booleano, validar_entero

# Tope de filas de error que viajan en el campo antiguo ``filas_error``
# (el panel pagina con ``filas_panel``; esto solo conserva compatibilidad).
_TOPE_FILAS_ERROR = 50

# Motivo llano por tipo cuando un valor de la fuente no encaja con el tipo
# detectado de su columna. Se usa el nombre visible, nunca el interno.
_MOTIVO_TIPO = {
    "entero": "no es un número sin decimales",
    "numero": "no es un número",
    "porcentaje": "no es un porcentaje",
    "fecha": "no es una fecha válida",
    "fecha_hora": "no es una fecha y hora válida",
    "hora": "no es una hora válida",
    "duracion": "no es una duración válida",
    "si_no": "no es un sí o no",
    "email": "no es un correo válido",
    "url": "no es una dirección web válida",
}


@dataclass(frozen=True, slots=True)
class FilaPanel:
    """Una fila del panel ya preparada para buscar, ordenar y paginar.

    Args:
        numero: número estable en el conjunto completo sin filtrar, desde 1.
        valores: valores nombre→valor alineados con las columnas.
        es_error: si la fila es de error (no encaja o vino apartada).
        columnas_malas: columnas con el valor que no encaja, si las hay.
        motivo: explicación llana del error, o ``None`` si la fila es buena.
        texto_busqueda: representaciones visibles normalizadas (sin acentos
            ni mayúsculas) sobre las que busca el servidor.
        claves_orden: clave de orden tipada por columna, en el mismo orden
            que las columnas; ``None`` si el valor está vacío (va al final).
        decimales: valor numérico exacto por columna para los totales;
            ``None`` si no es numérico y ``False`` si está vacío.
    """

    numero: int
    valores: dict
    es_error: bool
    columnas_malas: tuple[str, ...]
    motivo: str | None
    texto_busqueda: str
    claves_orden: tuple
    decimales: tuple


@dataclass(frozen=True, slots=True)
class DatosPanel:
    """Conjunto completo del panel ya preparado, listo para consultar.

    Args:
        columnas: columnas del conjunto, en orden.
        filas: filas preparadas en orden de número (buenas y errores).
        total_filas_error_general: errores del conjunto antes de buscar.
        columnas_con_aviso: por columna, si alguna fila de error del
            conjunto completo tiene esa columna mala.
    """

    columnas: tuple[Columna, ...]
    filas: tuple[FilaPanel, ...]
    total_filas_error_general: int
    columnas_con_aviso: tuple[bool, ...]


def normalizar_texto(texto: str) -> str:
    """Texto sin acentos ni mayúsculas para buscar y ordenar, con la ñ intacta.

    Args:
        texto: texto a normalizar.

    Returns:
        El texto en minúsculas y sin acentos ni diéresis; la ñ se conserva
        como letra distinta, igual que en el resto de la aplicación.
    """
    if texto.isascii():
        # Camino rápido: sin acentos que quitar, solo minúsculas. Es el
        # caso de correos, fechas y números, que son la mayoría de celdas.
        return texto.casefold()
    # NFC primero: una ñ descompuesta (n + tilde combinante) es la
    # misma letra que la ñ compuesta; sin componer, la tilde se
    # quitaba como acento y «niño» se buscaba como «nino».
    texto = unicodedata.normalize("NFC", texto)
    protegido = texto.casefold().replace("ñ", "\ue000")
    descompuesto = unicodedata.normalize("NFD", protegido)
    limpio = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return limpio.replace("\ue000", "ñ")


def _decimal_desde_texto(texto: str) -> Decimal | None:
    """Decimal desde texto numérico en cualquier estilo habitual.

    Delega en la conversión central de tipos («1.234,56», «1,234.56»,
    «1 234,56», «1.234» decimal como siempre) para que buscar, ordenar
    y sumar vean el mismo número que ve «Cambiar el tipo».
    """
    limpio = texto.strip()
    if limpio.endswith("%"):
        limpio = limpio[:-1].strip()
    try:
        return decimal_desde_texto(limpio)
    except DecimalException:
        return None


def _fecha_desde_texto(texto: str) -> date | None:
    """Fecha en cualquier estilo habitual, con la conversión central."""
    return interpretar_fecha(texto)


def _momento_desde_texto(texto: str) -> datetime | None:
    """Fecha y hora en cualquier estilo, en UTC sin zona para comparar."""
    momento = interpretar_momento(texto)
    if momento is not None and momento.tzinfo is not None:
        momento = momento.astimezone(UTC).replace(tzinfo=None)
    return momento


def _hora_desde_texto(texto: str) -> time | None:
    """Hora hh:mm[:ss] ya clasificada como hora."""
    try:
        return time.fromisoformat(texto.strip())
    except ValueError:
        return None


def _texto_busqueda(
    valor: Valor, clasificacion: str, decimal: Decimal | None, base_normalizada: str
) -> str:
    """Texto de búsqueda de un valor: su forma visible y las equivalentes.

    Además del valor tal cual ya normalizado: sí/no para booleanos,
    dd/mm/aaaa para fechas ISO (y al revés), y decimal con coma para
    números con punto (y al revés). Las formas extra ya van normalizadas
    (son ASCII o «si»/«no»), así no se normaliza dos veces por celda.
    """
    if isinstance(valor, bool):
        return "si true" if valor else "no false"
    if isinstance(valor, int):
        return str(valor)
    if isinstance(valor, float):
        if not math.isfinite(valor):
            return str(valor).casefold()
        formas = [str(valor), str(valor).replace(".", ",")]
        if valor.is_integer() and abs(valor) < 1e15:
            formas.append(str(int(valor)))
        return " ".join(formas)
    if not isinstance(valor, str):
        return base_normalizada
    formas = [base_normalizada]
    texto = valor.strip()
    if clasificacion == "fecha":
        fecha = _fecha_desde_texto(texto)
        if fecha is not None:
            formas.append(fecha.strftime("%d/%m/%Y"))
            formas.append(fecha.isoformat())
    elif clasificacion == "fecha_hora":
        momento = _momento_desde_texto(texto)
        if momento is not None:
            formas.append(momento.strftime("%d/%m/%Y"))
            formas.append(momento.strftime("%d/%m/%Y %H:%M"))
            formas.append(momento.isoformat())
        # Y la fecha tal cual se escribió: con zona, la visible
        # (01/01 00:30+02:00) no es la de UTC (31/12) y buscar la
        # que se ve tiene que encontrarla.
        crudo = interpretar_momento(texto)
        if crudo is not None:
            formas.append(crudo.strftime("%d/%m/%Y"))
            formas.append(crudo.strftime("%d/%m/%Y %H:%M"))
    elif clasificacion in ("entero", "numero", "porcentaje", "duracion"):
        if "." in texto:
            formas.append(texto.replace(".", ","))
        if "," in texto:
            formas.append(texto.replace(",", "."))
        if decimal is not None and abs(decimal.adjusted()) <= 30:
            plano = format(decimal, "f")
            formas.append(plano)
            formas.append(plano.replace(".", ","))
    elif clasificacion == "si_no":
        formas.append("si" if texto.casefold() in ("sí", "si", "true") else "no")
    return " ".join(formas)


def _clave_tipada(
    valor: Valor, clasificacion: str, decimal: Decimal | None
) -> tuple[int, object] | None:
    """Clave según el tipo del propio valor, o ``None`` si es texto llano."""
    if isinstance(valor, bool):
        return (0, int(valor))
    if clasificacion in ("entero", "numero", "porcentaje", "duracion") and decimal is not None:
        return (1, decimal)
    if clasificacion == "si_no":
        return (0, 1 if str(valor).strip().casefold() in ("sí", "si", "true") else 0)
    if clasificacion == "fecha" and isinstance(valor, str):
        fecha = _fecha_desde_texto(valor)
        if fecha is not None:
            return (2, datetime(fecha.year, fecha.month, fecha.day))
    if clasificacion == "fecha_hora" and isinstance(valor, str):
        momento = _momento_desde_texto(valor)
        if momento is not None:
            return (2, momento)
    if clasificacion == "hora" and isinstance(valor, str):
        hora = _hora_desde_texto(valor)
        if hora is not None:
            # Con fracción de segundo: 12:00:00.250 va antes que
            # 12:00:00.500, no empatados en orden de llegada.
            return (
                3,
                Decimal(hora.hour * 3600 + hora.minute * 60 + hora.second)
                + Decimal(hora.microsecond) / Decimal(1_000_000),
            )
    return None


def _clave_orden(
    valor: Valor,
    clasificacion: str,
    decimal: Decimal | None,
    tipo_columna: str,
    texto_normalizado: str,
) -> tuple[int, object]:
    """Clave de orden tipada según la columna: números como número, etc.

    Lo que encaja con el tipo de la columna ordena por su valor tipado
    (número, fecha ISO o española, sí/no); lo que no encaja (la fila de
    error «NO ES NUMERO» en una columna de importes) va después en
    ascendente y en descendente, como texto sin acentos, para que al
    ordenar de mayor a menor no salga primero el error. En una columna de
    texto cada valor ordena por su propio tipo (número, fecha, sí/no y por
    último texto). El vacío no llega aquí: su clave es ``None`` y la
    consulta lo manda siempre al final.
    """
    tipada = _clave_tipada(valor, clasificacion, decimal)
    texto = texto_normalizado
    if tipo_columna == "texto":
        grupo, valor_clave = tipada if tipada is not None else (4, texto)
        return (False, grupo, valor_clave)
    encaja_tipo = (
        clasificacion == tipo_columna
        or (clasificacion == "entero" and tipo_columna == "numero")
        or (clasificacion in ("entero", "numero") and tipo_columna == "porcentaje")
        or (clasificacion in ("entero", "numero", "hora") and tipo_columna == "duracion")
        or (clasificacion in ("fecha", "fecha_hora") and tipo_columna in ("fecha", "fecha_hora"))
    )
    if encaja_tipo and tipada is not None:
        return (False, 0, tipada[1])
    if tipo_columna in ("email", "url") and clasificacion == tipo_columna:
        return (False, 0, texto)
    # Residual: no encaja con la columna; la consulta lo deja tras los que
    # encajan en ascendente y en descendente, antes de los vacíos.
    return (True, 1, texto)


def _clasificar_para_panel(valor: Valor, tipo_columna: str) -> str:
    """Clasificación de un valor para el panel, con atajos exactos.

    Clasificar cada celda con todas las expresiones regulares es lo que
    más cuesta al preparar 100.000 filas. Los atajos no cambian el
    resultado para lo que el panel necesita (si encaja con su columna, su
    clave de orden y su texto de búsqueda): un texto que empieza por
    letra no puede ser número, fecha ni hora; uno con «@» solo puede ser
    correo o texto; y en una columna de texto un correo o una dirección
    web ordenan y se buscan como texto llano.
    """
    if not isinstance(valor, str):
        return clasificar_valor(valor)
    texto = valor.strip()
    if texto.casefold() in ("sí", "si", "true", "no", "false"):
        return "si_no"
    primero = texto[:1]
    if primero.isdigit() or primero in "+-.":
        return clasificar_valor(valor)
    if tipo_columna == "email" and "@" in texto:
        return "email" if es_correo_valido(texto) else "texto"
    if tipo_columna == "url" and "://" in texto:
        return "url" if es_direccion_web_valida(texto) else "texto"
    return "texto"


@lru_cache(maxsize=65536)
def _analizar(
    tipo_python: str, valor: Valor, tipo_columna: str
) -> tuple[str, Decimal | None, tuple | None, str]:
    """Análisis de un valor: clasificación, decimal, clave de orden y búsqueda.

    Con caché acotada porque en una tabla los valores se repiten; la clave
    lleva el tipo Python porque ``1``, ``1.0`` y ``True`` se igualan entre sí
    pero no se enseñan ni se ordenan igual.
    """
    if es_vacio(valor):
        return ("texto", None, None, "")
    if isinstance(valor, str):
        texto = valor.strip()
        primero = texto[:1]
        if (
            tipo_columna == "texto"
            and not (primero.isdigit() or primero in "+-.")
            and texto.casefold() not in ("sí", "si", "true", "no", "false")
        ):
            # Texto llano: ordena y se busca por sí mismo normalizado.
            base = normalizar_texto(texto)
            return ("texto", None, (False, 4, base), base)
        if tipo_columna == "email" and es_correo_valido(texto):
            base = normalizar_texto(texto)
            return ("email", None, (False, 0, base), base)
    clasificacion = _clasificar_para_panel(valor, tipo_columna)
    decimal: Decimal | None = None
    if tipo_columna == "duracion" and isinstance(valor, str):
        from .tipos import minutos_desde_texto

        minutos = minutos_desde_texto(valor.strip())
        decimal = Decimal(str(minutos)) if minutos is not None else None
    elif clasificacion in ("entero", "numero", "porcentaje", "duracion") and not isinstance(
        valor, bool
    ):
        if isinstance(valor, int):
            decimal = Decimal(valor)
        elif isinstance(valor, float):
            decimal = Decimal(str(valor)) if math.isfinite(valor) else None
        elif isinstance(valor, str):
            # «28,5 %» vale sus puntos porcentuales.
            decimal = _decimal_desde_texto(valor.strip().removesuffix("%"))
    if isinstance(valor, bool):
        base = "si" if valor else "no"
    elif isinstance(valor, str):
        base = normalizar_texto(valor.strip())
    else:
        base = str(valor).casefold()
    clave = _clave_orden(valor, clasificacion, decimal, tipo_columna, base)
    texto = _texto_busqueda(valor, clasificacion, decimal, base)
    return (clasificacion, decimal, clave, texto)


def _analizar_valor(
    valor: Valor, tipo_columna: str = "texto"
) -> tuple[str, Decimal | None, tuple | None, str]:
    """Análisis de un valor con su tipo Python en la clave de la caché."""
    if not isinstance(valor, str | int | float | bool) and valor is not None:
        # Fuera del contrato de valores en bruto: se trata como texto para
        # que buscar y ordenar no rompan nunca con un dato raro.
        valor = str(valor)
    return _analizar(type(valor).__name__, valor, tipo_columna)


def _preparar_celdas(
    columnas: tuple[Columna, ...], valores: dict
) -> tuple[tuple, str, tuple[str, ...], tuple]:
    """Claves, texto de búsqueda, clasificación y decimal de cada celda."""
    claves: list = []
    textos: list[str] = []
    clasificaciones: list[str] = []
    decimales: list = []
    for columna in columnas:
        clasificacion, decimal, clave, texto = _analizar_valor(
            valores.get(columna.nombre), columna.tipo
        )
        clasificaciones.append(clasificacion)
        claves.append(clave)
        # Clave None solo si está vacío: se marca False para la cuenta.
        decimales.append(False if clave is None else decimal)
        if texto:
            textos.append(texto)
    # Separador que no aparece al teclear: buscar no cruza de columna.
    return tuple(claves), "\x00".join(textos), tuple(clasificaciones), tuple(decimales)


def _preparar_fila(
    numero: int,
    columnas: tuple[Columna, ...],
    valores: dict,
    columnas_malas: tuple[str, ...],
    motivo: str | None,
) -> FilaPanel:
    """Fila del panel con texto de búsqueda y claves de orden ya calculados."""
    claves, texto_busqueda, _clasificaciones, decimales = _preparar_celdas(columnas, valores)
    return FilaPanel(
        numero=numero,
        valores=valores,
        es_error=bool(columnas_malas) or motivo is not None,
        columnas_malas=columnas_malas,
        motivo=motivo,
        texto_busqueda=texto_busqueda,
        claves_orden=claves,
        decimales=decimales,
    )


def _cerrar_datos(columnas: tuple[Columna, ...], filas: list[FilaPanel]) -> DatosPanel:
    """Cierra el conjunto con su total de errores y columnas con aviso."""
    con_aviso = [False] * len(columnas)
    indice = {columna.nombre: posicion for posicion, columna in enumerate(columnas)}
    errores = 0
    for fila in filas:
        if fila.es_error:
            errores += 1
            for nombre in fila.columnas_malas:
                if nombre in indice:
                    con_aviso[indice[nombre]] = True
    return DatosPanel(columnas, tuple(filas), errores, tuple(con_aviso))


def preparar_fuente(columnas: tuple[Columna, ...], filas: list[dict]) -> DatosPanel:
    """Prepara todas las filas en bruto de una fuente, en su orden original.

    Nada se limpia: una fila es de error si algún valor no encaja con el
    tipo detectado de su columna, con las columnas malas y el motivo llano
    por columna (««importe» no es un número»).

    Args:
        columnas: columnas con su tipo detectado.
        filas: filas en bruto tal cual llegaron (se quedan como valores del
            panel; quien llama pasa copias que ya no va a mutar).

    Returns:
        Conjunto preparado con números 1..N en orden original.
    """
    tipos = {columna.nombre: columna.tipo for columna in columnas}
    preparadas: list[FilaPanel] = []
    for numero, fila in enumerate(filas, start=1):
        claves, texto_busqueda, clasificaciones, decimales = _preparar_celdas(columnas, fila)
        # Mala si no está vacía y su clasificación no encaja con el tipo
        # detectado (entero encaja en número; en texto encaja todo). Es la
        # misma regla de ``tipos.encaja``, sin clasificar dos veces.
        malas = tuple(
            columna.nombre
            for columna, clasificacion in zip(columnas, clasificaciones, strict=True)
            if columna.tipo != "texto"
            and clasificacion != columna.tipo
            and not (clasificacion == "entero" and columna.tipo == "numero")
            and not (clasificacion in ("entero", "numero") and columna.tipo == "porcentaje")
            and not (clasificacion in ("entero", "numero", "hora") and columna.tipo == "duracion")
            and not es_vacio(fila.get(columna.nombre))
        )
        motivo = None
        if malas:
            motivo = (
                "; ".join(
                    f"«{nombre}» {_MOTIVO_TIPO.get(tipos[nombre], 'no encaja')}" for nombre in malas
                )
                + "."
            )
        preparadas.append(
            FilaPanel(
                numero=numero,
                valores=fila,
                es_error=bool(malas),
                columnas_malas=malas,
                motivo=motivo,
                texto_busqueda=texto_busqueda,
                claves_orden=claves,
                decimales=decimales,
            )
        )
    return _cerrar_datos(columnas, preparadas)


def preparar_resultado(
    columnas: tuple[Columna, ...],
    filas_buenas: list[dict],
    filas_error: list[tuple[dict, tuple[str, ...], str]],
) -> DatosPanel:
    """Prepara el resultado de un nodo o salida: buenas y errores juntos.

    Las buenas llevan los números 1..N y los errores los siguientes, porque
    no hay un índice original común entre ambas salidas. Los valores se
    alinean con las columnas del resultado (lo que falte es ``None`` y lo
    que sobre se descarta, como hace la propia tabla).

    Args:
        columnas: columnas del resultado.
        filas_buenas: filas de la salida correcta.
        filas_error: filas apartadas como (fila, columnas_malas, motivo),
            con el motivo que ya traían.

    Returns:
        Conjunto preparado listo para consultar.
    """
    nombres = [columna.nombre for columna in columnas]
    preparadas: list[FilaPanel] = []
    numero = 0
    for fila in filas_buenas:
        numero += 1
        valores = {nombre: fila.get(nombre) for nombre in nombres}
        preparadas.append(_preparar_fila(numero, columnas, valores, (), None))
    for fila, malas, motivo in filas_error:
        numero += 1
        valores = {nombre: fila.get(nombre) for nombre in nombres}
        preparadas.append(_preparar_fila(numero, columnas, valores, tuple(malas), motivo))
    return _cerrar_datos(columnas, preparadas)


def _texto_parametro(valor: object, campo: str) -> str:
    """Parámetro de texto de la consulta: ``None`` es vacío, otro tipo no vale.

    Raises:
        ValueError: en lenguaje llano si no es texto.
    """
    if valor is None:
        return ""
    if not isinstance(valor, str):
        raise ValueError(f"El {campo} debe ser un texto.")
    return valor


def _indice_columna(datos: DatosPanel, nombre: str, papel: str) -> int | None:
    """Índice de la columna pedida, o error llano si no existe.

    Args:
        datos: conjunto preparado.
        nombre: nombre pedido; vacío significa que no se pide columna.
        papel: para el mensaje («ordenar por», «calcular los totales de»).

    Returns:
        El índice, o ``None`` si no se pidió columna.

    Raises:
        ValueError: si la columna no existe, con las disponibles.
    """
    if not nombre:
        return None
    nombres = [columna.nombre for columna in datos.columnas]
    if nombre in nombres:
        return nombres.index(nombre)
    if nombre.strip() in nombres:
        return nombres.index(nombre.strip())
    disponibles = ", ".join(f"«{disponible}»" for disponible in nombres) or "ninguna"
    # Sin decir «no existe»: eso el transporte lo traduce a 404 y esto es
    # un parámetro mal pedido, no algo que haya desaparecido.
    raise ValueError(
        f"No se puede {papel} «{nombre}» porque esa columna no está en "
        f"estos datos. Columnas disponibles: {disponibles}."
    )


def _numero_json(decimal: Decimal) -> int | float | None:
    """Decimal como número JSON seguro, o ``None`` si desborda.

    Entero exacto si no tiene decimales y cabe en el entero seguro de
    JSON (2^53); si no, float finito. Un valor enorme que no cabe en float
    devuelve ``None`` en vez de un infinito que rompería la respuesta o se
    volvería infinito al leerlo en el navegador.
    """
    if not decimal.is_finite():
        return None
    if decimal == decimal.to_integral_value() and abs(decimal) <= 2**53 - 1:
        return int(decimal)
    try:
        numero = float(decimal)
    except OverflowError:
        return None
    if not math.isfinite(numero) or numero == 0:
        return None
    # Si el float no representa el Decimal (2e60+3 salía 2e60), la
    # cifra enseñada sería otra: vacío con aviso, no redondeo mudo.
    # La comparación por repr deja pasar los decimales normales
    # (1306.49) cuyo float se lee de vuelta igual.
    if abs(decimal) >= 2**53:
        with localcontext() as contexto:
            contexto.prec = len(decimal.as_tuple().digits) + 10
            if Decimal(repr(numero)) != decimal.normalize():
                return None
    return numero


def _plural_panel(numero: int, singular: str, plural: str) -> str:
    """Singular o plural según el número, para avisos del panel.

    Args:
        numero: cantidad que manda.
        singular: forma para uno.
        plural: forma para el resto.

    Returns:
        La forma que toca.
    """
    return singular if numero == 1 else plural


def _totales(
    filas: list[FilaPanel] | tuple[FilaPanel, ...], columna: Columna, indice: int
) -> tuple[dict, list[str]]:
    """Cuenta, suma y media de una columna sobre el conjunto ya filtrado.

    La cuenta es de valores no vacíos. Suma y media usan Decimal para no
    arrastrar errores de float, pero si un valor no vacío no encaja como
    número (o trae decimales en una columna sin decimales) no se calculan:
    van a ``None`` con un aviso de error en llano, sin cifra parcial. La
    cuenta sí sigue. Si el resultado desborda, también ``None`` con aviso:
    nunca un 500.

    Args:
        filas: filas tras buscar y solo_errores (no solo la página).
        columna: columna de la que se calculan los totales.
        indice: posición de la columna en las filas preparadas.

    Returns:
        Par (totales, avisos_totales).
    """
    cuenta = 0
    numericos = 0
    malos = 0
    ejemplo_malo = ""
    suma = Decimal(0)
    try:
        with localcontext() as contexto:
            # Precisión según los dígitos que llegan: con 50 fijos,
            # sumar enteros de 60 dígitos redondeaba en silencio.
            contexto.prec = max(
                50,
                min(
                    100_000,
                    sum(
                        len(fila.decimales[indice].as_tuple().digits)
                        + abs(fila.decimales[indice].as_tuple().exponent)
                        for fila in filas
                        if isinstance(fila.decimales[indice], Decimal)
                    )
                    + 20,
                ),
            )
            for fila in filas:
                decimal = fila.decimales[indice]
                if decimal is False:
                    continue
                cuenta += 1
                if decimal is not None and not (
                    columna.tipo == "entero" and decimal != decimal.to_integral_value()
                ):
                    numericos += 1
                    suma += decimal
                else:
                    malos += 1
                    if not ejemplo_malo:
                        ejemplo_malo = str(fila.valores.get(columna.nombre))[:60]
            media = suma / numericos if numericos else None
    except (DecimalException, OverflowError, ValueError):
        return (
            {"columna": columna.nombre, "cuenta": cuenta, "suma": None, "media": None},
            [
                f"Los totales de «{columna.nombre}» son demasiado grandes "
                "para calcularlos; la cuenta sí es correcta."
            ],
        )
    if malos and (columna.tipo in ("entero", "numero", "porcentaje", "duracion") or numericos):
        # Bloqueo, no suma parcial: en una columna de texto sin ningún
        # número no hay total que bloquear y suma/media ya van a None.
        tipo_visible = {
            "entero": "número sin decimales",
            "porcentaje": "porcentaje",
            "duracion": "duración (horas:minutos)",
        }.get(columna.tipo, "número")
        return (
            {"columna": columna.nombre, "cuenta": cuenta, "suma": None, "media": None},
            [
                f"No se ha calculado la suma ni la media de «{columna.nombre}»: "
                f"hay {malos} {_plural_panel(malos, 'valor', 'valores')} que no "
                f"{_plural_panel(malos, 'encaja', 'encajan')} en el tipo de su "
                f"columna ({tipo_visible}), por ejemplo «{ejemplo_malo}». "
                "La cuenta sí es correcta. Corrige esos valores en "
                "«3 · Trabajo» o cambia la columna a Texto si son "
                "intencionados; mientras tanto no se enseña ninguna cifra "
                "para no dar un total que no es el total."
            ],
        )
    if not numericos:
        return (
            {"columna": columna.nombre, "cuenta": cuenta, "suma": None, "media": None},
            [],
        )
    suma_json = _numero_json(suma)
    media_json = _numero_json(media) if media is not None else None
    if suma_json is None or media_json is None:
        return (
            {"columna": columna.nombre, "cuenta": cuenta, "suma": None, "media": None},
            [
                f"Los totales de «{columna.nombre}» son demasiado grandes "
                "para enseñarlos; la cuenta sí es correcta."
            ],
        )
    return (
        {"columna": columna.nombre, "cuenta": cuenta, "suma": suma_json, "media": media_json},
        [],
    )


def consultar_panel(
    datos: DatosPanel,
    *,
    limite: int,
    desde: int = 0,
    buscar: str = "",
    solo_errores: bool = False,
    ordenar: str = "",
    direccion: str = "asc",
    columna_total: str = "",
) -> dict:
    """Consulta el panel: buscar, solo errores, ordenar, totales y página.

    Buscar mira en el servidor todas las filas (buenas y errores), sin
    acentos ni mayúsculas y también sobre la representación visible (sí/no,
    fecha dd/mm/aaaa, decimal con coma). Solo_errores filtra después de
    buscar. Ordenar es tipado, con los vacíos siempre al final en ascendente
    y descendente, y estable por número de fila. Los totales se calculan
    sobre el conjunto tras buscar y solo_errores, no solo sobre la página.

    Args:
        datos: conjunto preparado (fuente, nodo o salida).
        limite: máximo de filas de la página.
        desde: primera fila de la página, desde 0; si pasa del final se
            devuelve la última página válida y su ``desde`` real.
        buscar: texto a buscar en cualquier columna; vacío devuelve todo.
        solo_errores: si solo se enseñan las filas de error.
        ordenar: columna por la que ordenar; vacío, orden de número.
        direccion: ``asc`` o ``desc``.
        columna_total: columna de los totales; vacío, sin totales.

    Returns:
        Dict del contrato del panel: columnas con ``con_aviso``, filas y
        filas_panel de la página, total, total_general, total_filas_error,
        total_filas_error_general, filas_error (como mucho 50, tras buscar),
        desde real, mostrando, pagina, paginas, totales y avisos_totales.

    Raises:
        ValueError: en lenguaje llano si la paginación no vale, la dirección
            no es ascendente ni descendente, o la columna de orden o de
            totales no existe.
    """
    try:
        limite = validar_entero(limite, "límite de filas")
        desde = validar_entero(desde, "primera fila")
    except TypeError:
        raise ValueError("El número de filas a ver debe ser un número entero.") from None
    if limite < 1:
        raise ValueError("El número de filas a ver debe ser al menos 1.")
    if desde < 0:
        raise ValueError("La primera fila a ver no puede ser negativa.")
    try:
        solo_errores = validar_booleano(solo_errores, "solo errores")
    except TypeError:
        raise ValueError("El filtro de solo errores debe ser sí o no.") from None
    texto_buscar = normalizar_texto(_texto_parametro(buscar, "texto a buscar").strip())
    direccion_limpia = _texto_parametro(direccion, "orden").strip().casefold() or "asc"
    if direccion_limpia not in ("asc", "desc"):
        raise ValueError("El orden debe ser ascendente o descendente.")
    indice_orden = _indice_columna(
        datos, _texto_parametro(ordenar, "columna de orden"), "ordenar por"
    )
    indice_total = _indice_columna(
        datos, _texto_parametro(columna_total, "columna de totales"), "calcular los totales de"
    )

    buscadas: list[FilaPanel] | tuple[FilaPanel, ...] = (
        [fila for fila in datos.filas if texto_buscar in fila.texto_busqueda]
        if texto_buscar
        else datos.filas
    )
    total_filas_error = (
        sum(1 for fila in buscadas if fila.es_error)
        if texto_buscar
        else datos.total_filas_error_general
    )
    filas_error = []
    for fila in buscadas:
        if fila.es_error:
            filas_error.append(
                {
                    "fila": dict(fila.valores),
                    "columnas_malas": list(fila.columnas_malas),
                    "motivo": fila.motivo,
                }
            )
            if len(filas_error) >= _TOPE_FILAS_ERROR:
                break
    filtradas = [fila for fila in buscadas if fila.es_error] if solo_errores else buscadas

    totales = None
    avisos_totales: list[str] = []
    if indice_total is not None:
        totales, avisos_totales = _totales(filtradas, datos.columnas[indice_total], indice_total)

    if indice_orden is not None:
        principales: list[FilaPanel] = []
        residuales: list[FilaPanel] = []
        vacias: list[FilaPanel] = []
        for fila in filtradas:
            clave = fila.claves_orden[indice_orden]
            if clave is None:
                vacias.append(fila)
            elif clave[0]:
                residuales.append(fila)
            else:
                principales.append(fila)
        # La ordenación de Python es estable también con reverse: a igualdad
        # de clave se conserva el orden de número en ascendente y descendente.
        # Los residuales (no encajan con la columna) van tras los que
        # encajan en ambas direcciones, y los vacíos siempre al final.
        principales.sort(
            key=lambda fila: fila.claves_orden[indice_orden],
            reverse=direccion_limpia == "desc",
        )
        residuales.sort(key=lambda fila: fila.claves_orden[indice_orden][2])
        filtradas = principales + residuales + vacias

    total = len(filtradas)
    paginas = max(1, math.ceil(total / limite)) if total else 1
    if total and desde >= total:
        desde = (paginas - 1) * limite
    elif not total:
        desde = 0
    pagina = desde // limite + 1
    trozo = filtradas[desde : desde + limite]
    filas_panel = [
        {
            "numero": fila.numero,
            "valores": dict(fila.valores),
            "es_error": fila.es_error,
            "columnas_malas": list(fila.columnas_malas),
            "motivo": fila.motivo,
        }
        for fila in trozo
    ]
    return {
        "columnas": [
            {
                "nombre": columna.nombre,
                "tipo": columna.tipo,
                "con_aviso": datos.columnas_con_aviso[posicion],
            }
            for posicion, columna in enumerate(datos.columnas)
        ],
        "filas": [fila["valores"] for fila in filas_panel],
        "filas_panel": filas_panel,
        "total": total,
        "total_general": len(datos.filas),
        "total_filas_error": total_filas_error,
        "total_filas_error_general": datos.total_filas_error_general,
        "filas_error": filas_error,
        "desde": desde,
        "mostrando": len(trozo),
        "pagina": pagina,
        "paginas": paginas,
        "totales": totales,
        "avisos_totales": avisos_totales,
    }
