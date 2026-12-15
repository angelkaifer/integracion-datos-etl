"""Cálculo dinámico de informes sobre el resultado de una salida.

Un informe agrupa por uno o más campos (sin máximo) y calcula una de las
medidas del dashboard, incluido el porcentaje de una columna respecto a
otra («coste como % de ventas») o respecto al total general. El cálculo es puro: recibe la tabla ya
ejecutada y no toca el archivo original ni limpia valores por su cuenta.
Los valores vacíos no cuentan en las medidas de campo. Si un valor no
vacío no encaja en el tipo medido, el cálculo se bloquea con un error en
llano y sin cifra: ningún agregado obvia valores presentando un total
que no es el total. Contar filas y contar distintos no bloquean.
"""

import math
from decimal import Decimal, localcontext
from typing import Any

from .tipos import (
    Columna,
    Tabla,
    Valor,
    clave_canonica,
    convertir,
    error_valores_que_no_encajan,
    es_vacio,
)

MEDIDAS_INFORME = (
    "contar",
    "sumar",
    "media",
    "minimo",
    "maximo",
    "distintos",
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
MEDIDAS_NUMERICAS = (
    "sumar",
    "media",
    "mediana",
    "percentil_25",
    "percentil_75",
    "percentil_90",
    "media_ponderada",
    "porcentaje",
    "porcentaje_total",
)
# Percentil de cada medida percentil_*: el valor bajo el que queda ese
# porcentaje de los datos (percentil 25: uno de cada cuatro queda por
# debajo; percentil 90: solo uno de cada diez lo supera).
PERCENTILES = {"percentil_25": 25, "percentil_75": 75, "percentil_90": 90}
# Medidas cuyo resultado es un porcentaje (puntos porcentuales).
MEDIDAS_PORCENTAJE = ("porcentaje", "porcentaje_total")
NOMBRES_MEDIDA = {
    "contar": "Contar filas",
    "sumar": "Sumar",
    "media": "Media",
    "minimo": "Mínimo",
    "maximo": "Máximo",
    "distintos": "Contar valores distintos",
    "primero": "Primer valor",
    "ultimo": "Último valor",
    "mediana": "Mediana",
    "percentil_25": "Percentil 25 (valor bajo típico)",
    "percentil_75": "Percentil 75 (valor alto típico)",
    "percentil_90": "Percentil 90 (casi el máximo)",
    "media_ponderada": "Media ponderada (según otra columna)",
    "porcentaje": "Porcentaje de otra columna",
    "porcentaje_total": "Porcentaje del total",
}
_NOMBRE_COLUMNA = {
    "contar": "filas",
    "sumar": "total de {campo}",
    "media": "media de {campo}",
    "minimo": "mínimo de {campo}",
    "maximo": "máximo de {campo}",
    "distintos": "valores distintos de {campo}",
    "primero": "primer valor de {campo}",
    "ultimo": "último valor de {campo}",
    "mediana": "mediana de {campo}",
    "percentil_25": "percentil 25 de {campo}",
    "percentil_75": "percentil 75 de {campo}",
    "percentil_90": "percentil 90 de {campo}",
    "media_ponderada": "media ponderada de {campo} según {base}",
    "porcentaje": "{campo} como % de {base}",
    "porcentaje_total": "{campo} (% del total)",
}


def nombre_columna_medida(
    medida: str, campo_medida: str | None, campo_base: str | None = None
) -> str:
    """Nombre visible de la columna calculada por una medida.

    Args:
        medida: una de ``MEDIDAS_INFORME``.
        campo_medida: campo medido; ``None`` solo al contar filas.
        campo_base: columna denominador, solo en «porcentaje» («coste
            como % de ventas»: campo_medida es coste, campo_base ventas).

    Returns:
        Nombre de la columna resultante.

    Raises:
        ValueError: si la medida no existe o falta un campo.
    """
    if medida not in MEDIDAS_INFORME:
        raise ValueError("La medida del informe no existe.")
    if medida != "contar" and not campo_medida:
        raise ValueError("Elige el campo que quieres medir en el informe.")
    if medida == "porcentaje" and not campo_base:
        raise ValueError(
            "Elige la columna respecto a la que quieres el porcentaje: "
            "por ejemplo, coste como % de ventas."
        )
    if medida == "media_ponderada" and not campo_base:
        raise ValueError(
            "Elige la columna que hace de peso en la media ponderada: "
            "por ejemplo, precio medio según las unidades vendidas."
        )
    return _NOMBRE_COLUMNA[medida].format(campo=campo_medida, base=campo_base)


def _normalizar_numero(valor: int | float) -> int | float:
    """Devuelve entero cuando el valor es entero, sin tocar cifras.

    Antes se redondeaba a 12 cifras significativas («ruido binario»)
    y un importe de 1.234.567.890.123,45 salía cambiado, con los
    céntimos perdidos; los cuartiles colapsaban y el resumen marcaba
    atípicos falsos. Los cálculos llegan en Decimal y el float ya
    trae su representación corta exacta: no hay nada que limpiar.
    """
    if isinstance(valor, float):
        if not math.isfinite(valor):
            return valor
        return int(valor) if valor.is_integer() and abs(valor) < 1e15 else valor
    return valor


def _clave_distinto(valor: Any, tipo_campo: str = "texto") -> tuple[str, Any]:
    """Clave de distinto según el tipo de la columna medida.

    En una columna número «1», «1.0» y «01» son un solo valor; en
    texto «001» y «1» siguen siendo dos códigos distintos.
    """
    clave = clave_canonica(valor, tipo_campo)
    assert clave is not None  # los vacíos ya quedaron fuera
    return clave


def _clave_orden(valor: Any, tipo: str = "texto") -> tuple[int, Decimal, str]:
    """Clave estable para ordenar grupos sin mezclar tipos incompatibles.

    El número va en Decimal: un entero de más de 308 dígitos no cabe
    en un float y ordenar grupos desbordaba con un error técnico.
    Según el tipo de la columna: en duración «7:30» va antes que
    «10:00» (como texto era al revés) y en fecha manda el día.
    """
    if valor is None or es_vacio(valor):
        return (2, Decimal(0), "")
    if tipo and tipo != "texto":
        try:
            convertido = convertir(valor, tipo)
        except ValueError:
            convertido = None
        if isinstance(convertido, bool):
            return (0, Decimal(int(convertido)), "")
        if isinstance(convertido, int | float):
            return (0, Decimal(str(convertido)), "")
        if convertido is not None:
            return (0, Decimal(0), str(convertido).casefold())
    if isinstance(valor, bool):
        return (0, Decimal(int(valor)), "")
    if isinstance(valor, int):
        return (0, Decimal(valor), "")
    if isinstance(valor, float):
        return (0, Decimal(str(valor)) if math.isfinite(valor) else Decimal(0), "")
    return (1, Decimal(0), str(valor).casefold())


def _valores_campo(filas: list[dict], campo: str) -> list[Any]:
    """Valores no vacíos de un campo, en el orden de llegada."""
    return [fila.get(campo) for fila in filas if not es_vacio(fila.get(campo))]


def _convertidos(
    filas: list[dict], campo: str, tipo: str, tipo_error: str | None = None
) -> list[Valor]:
    """Valores no vacíos convertidos a ``tipo``, o error si alguno no encaja.

    Raises:
        ValorQueNoEncajaError: si algún valor no vacío no encaja en el
            tipo medido, con cuántos y un ejemplo, sin cifra.
    """
    convertidos: list[Valor] = []
    malos: list[Valor] = []
    for valor in _valores_campo(filas, campo):
        try:
            convertidos.append(convertir(valor, tipo))
        except ValueError:
            malos.append(valor)
    if malos:
        raise error_valores_que_no_encajan(campo, malos, tipo_error or tipo)
    return convertidos


def _numeros(filas: list[dict], campo: str, tipo_campo: str = "numero") -> list[int | float]:
    """Números de un campo; un valor que no es número bloquea el cálculo.

    Un texto «28,5 %» vale sus puntos porcentuales (28,5), igual que en
    una columna de tipo porcentaje.
    """
    numeros: list[int | float] = []
    for convertido in _convertidos(
        filas, campo, "duracion" if tipo_campo == "duracion" else "porcentaje", tipo_campo
    ):
        assert isinstance(convertido, int | float)
        numeros.append(convertido)
    return numeros


def _minimo_maximo(filas: list[dict], campo: str, tipo_campo: str, medida: str) -> Any:
    """Mínimo o máximo según el tipo declarado de la columna.

    Un valor que no encaja en ese tipo (número, fecha u hora, sí/no)
    bloquea el cálculo: no se obvia presentando el extremo del resto.
    En texto, correo y dirección web se ordena como texto, como siempre.
    """
    valores = _valores_campo(filas, campo)
    if not valores:
        return None
    if tipo_campo in (
        "entero",
        "numero",
        "porcentaje",
        "duracion",
        "fecha",
        "fecha_hora",
        "hora",
        "si_no",
    ):
        convertidos = _convertidos(filas, campo, tipo_campo)
        if tipo_campo in ("entero", "numero", "porcentaje", "duracion"):
            numeros = [valor for valor in convertidos if isinstance(valor, int | float)]
            elegido_numero = min(numeros) if medida == "minimo" else max(numeros)
            return _normalizar_numero(elegido_numero)
        if tipo_campo == "si_no":
            booleanos = [valor for valor in convertidos if isinstance(valor, bool)]
            return min(booleanos) if medida == "minimo" else max(booleanos)
        if tipo_campo == "fecha_hora":
            # Por instante real, no por texto: 02:00+02:00 es antes
            # que 01:00+00:00 aunque su texto sea mayor. Sin zona se
            # compara tal cual se escribió.
            from datetime import UTC, datetime

            def instante(valor: Any) -> datetime:
                momento = datetime.fromisoformat(str(valor))
                if momento.tzinfo is not None:
                    momento = momento.astimezone(UTC).replace(tzinfo=None)
                return momento

            elegido_momento = (
                min(convertidos, key=instante)
                if medida == "minimo"
                else max(convertidos, key=instante)
            )
            return elegido_momento
        textos_iso = [str(valor) for valor in convertidos]
        elegido = min(textos_iso) if medida == "minimo" else max(textos_iso)
        return convertidos[textos_iso.index(elegido)]
    textos = [str(valor) for valor in valores]
    elegido_texto = (
        min(textos, key=str.casefold) if medida == "minimo" else max(textos, key=str.casefold)
    )
    return valores[textos.index(elegido_texto)]


def _decimal(numero: int | float) -> Decimal:
    """Decimal exacto desde el texto del número, sin desbordar a infinito."""
    return Decimal(str(numero))


def _precision_para(decimales: list[Decimal]) -> int:
    """Precisión que no redondea enteros de más de 28 dígitos."""
    digitos = sum(len(d.as_tuple().digits) + abs(d.as_tuple().exponent) for d in decimales)
    return max(50, min(100_000, digitos + 20))


def _suma_decimal(numeros: list[int | float]) -> Decimal:
    """Suma que no desborda ni redondea: 1e308+1e308 y enteros largos."""
    decimales = [_decimal(numero) for numero in numeros]
    with localcontext() as contexto:
        contexto.prec = _precision_para(decimales)
        return sum(decimales, Decimal(0))


def _porcentaje(numerador: Decimal, denominador: Decimal) -> int | float | None:
    """Puntos porcentuales numerador/denominador; vacío si no se puede.

    Denominador cero, infinito o no-número: ``None``, nunca un 0 % ni
    un infinito disfrazado de cifra. Las sumas llegan en Decimal para
    que un total que desborda un float (dos grupos de 1e308) dé su
    porcentaje de verdad (50 % cada uno, 100 % el total) en vez de
    0 % por grupo y total vacío sin aviso. Los negativos se calculan
    tal cual (un coste con ventas negativas da un porcentaje
    negativo, que es lo que dicen los datos).
    """
    if not denominador or not denominador.is_finite():
        return None
    with localcontext() as contexto:
        contexto.prec = _precision_para([numerador, denominador])
        return _normalizar_numero(float(numerador / denominador * 100))


def percentil(numeros: list[int | float], porcentaje: int) -> int | float | None:
    """Percentil con interpolación lineal (como Excel PERCENTILE.INC).

    El percentil 50 coincide con la mediana. Sin valores devuelve
    ``None``: vacío, nunca un cero inventado. La interpolación va en
    Decimal: entre -1e308 y 1e308 la diferencia desborda un float y
    el percentil salía infinito.
    """
    if not numeros:
        return None
    ordenados = sorted(numeros)
    if len(ordenados) == 1:
        return _normalizar_numero(ordenados[0])
    rango = porcentaje / 100 * (len(ordenados) - 1)
    bajo = math.floor(rango)
    alto = math.ceil(rango)
    if bajo == alto:
        return _normalizar_numero(ordenados[int(rango)])
    fraccion = _decimal(rango - bajo)
    with localcontext() as contexto:
        contexto.prec = _precision_para([_decimal(ordenados[bajo]), _decimal(ordenados[alto])])
        valor = (
            _decimal(ordenados[bajo])
            + (_decimal(ordenados[alto]) - _decimal(ordenados[bajo])) * fraccion
        )
        if valor == valor.to_integral_value():
            return int(valor)
        return _normalizar_numero(float(valor))


def media_ponderada(pares: list[tuple[int | float, int | float]]) -> int | float | None:
    """Media de valores pesados por su peso; ``None`` si no pesa nada.

    Los pares con peso cero no aportan. Un peso negativo no tiene
    sentido como peso (unidades, metros, horas) y bloquea en llano
    en vez de dar una media rara en silencio. La suma va en Decimal
    para que valores enormes no desborden a infinito.

    Raises:
        ValueError: si algún peso es negativo.
    """
    if any(peso < 0 for _valor, peso in pares):
        raise ValueError(
            "La columna de peso tiene valores negativos y no puede "
            "hacer de peso en la media ponderada. Revisa esa columna "
            "o elige otra."
        )
    peso_total = _suma_decimal([peso for _valor, peso in pares])
    if not peso_total:
        return None
    decimales = [_decimal(valor) for valor, _ in pares] + [_decimal(peso) for _, peso in pares]
    with localcontext() as contexto:
        contexto.prec = _precision_para(decimales) * 2
        suma = sum((_decimal(valor) * _decimal(peso) for valor, peso in pares), Decimal(0))
        resultado = suma / peso_total
        if resultado == resultado.to_integral_value():
            return int(resultado)
        return _normalizar_numero(float(resultado))


def _pares_ponderados(
    filas: list[dict],
    campo: str,
    campo_peso: str,
    tipo_campo: str,
    tipo_peso: str = "numero",
) -> list[tuple[int | float, int | float]]:
    """Pares (valor, peso) con ambos presentes; vacío no entra.

    Una fila sin valor o sin peso no puede pesar en la media: queda
    fuera, igual que los vacíos en el resto de medidas.
    """
    pares: list[tuple[int | float, int | float]] = []
    for fila in filas:
        if es_vacio(fila.get(campo)) or es_vacio(fila.get(campo_peso)):
            continue
        valor = convertir(fila.get(campo), "duracion" if tipo_campo == "duracion" else "porcentaje")
        peso = convertir(
            fila.get(campo_peso), "duracion" if tipo_peso == "duracion" else "porcentaje"
        )
        assert isinstance(valor, int | float) and isinstance(peso, int | float)
        pares.append((valor, peso))
    return pares


def _calcular_grupo(
    filas: list[dict],
    medida: str,
    campo_medida: str | None,
    tipo_campo: str,
    campo_base: str | None = None,
    denominador_total: Decimal | None = None,
    tipo_base: str = "numero",
) -> Any:
    """Calcula una medida en un grupo; lo que no encaja bloquea antes."""
    if medida == "contar":
        return len(filas)
    assert campo_medida is not None
    if medida == "distintos":
        valores = _valores_campo(filas, campo_medida)
        return len({_clave_distinto(valor, tipo_campo) for valor in valores})
    if medida in ("primero", "ultimo"):
        valores = _valores_campo(filas, campo_medida)
        if not valores:
            return None
        elegido = valores[0] if medida == "primero" else valores[-1]
        # La columna calculada declara el tipo del campo: el valor sale
        # convertido a ese tipo, igual que mínimo/máximo. Si el elegido
        # no convierte, ya bloqueó la validación previa con el conteo.
        return convertir(elegido, tipo_campo)
    if medida in ("minimo", "maximo"):
        return _minimo_maximo(filas, campo_medida, tipo_campo, medida)

    if medida == "media_ponderada":
        assert campo_base is not None
        return media_ponderada(
            _pares_ponderados(filas, campo_medida, campo_base, tipo_campo, tipo_base)
        )
    numeros = _numeros(filas, campo_medida, tipo_campo)
    if medida == "porcentaje":
        assert campo_base is not None
        # Solo pares completos: una fila con coste pero sin ventas
        # no puede aportar al numerador un coste sin su denominador
        # (era un ratio de dos conjuntos distintos).
        pares = _pares_ponderados(filas, campo_medida, campo_base, tipo_campo, tipo_base)
        if not pares:
            return None
        return _porcentaje(
            _suma_decimal([valor for valor, _base in pares]),
            _suma_decimal([base for _valor, base in pares]),
        )
    if medida == "porcentaje_total":
        if not numeros or denominador_total is None:
            return None
        return _porcentaje(_suma_decimal(numeros), denominador_total)
    if medida == "sumar":
        # Sin valores no hay total: vacío, nunca un 0 inventado que
        # parece una suma real (un grupo que suma cero de verdad sí
        # sale 0, porque trae valores).
        if not numeros:
            return None
        total = _suma_decimal(numeros)
        if total == total.to_integral_value() and all(
            isinstance(n, int) and not isinstance(n, bool) for n in numeros
        ):
            return int(total)
        if abs(total) > Decimal("1.7976931348623157e308"):
            return math.inf if total > 0 else -math.inf
        return _normalizar_numero(float(total))
    if not numeros:
        return None
    if medida == "media":
        # En Decimal: la media de dos 1e308 es 1e308, no infinito.
        total = _suma_decimal(numeros)
        with localcontext() as contexto:
            contexto.prec = _precision_para([total])
            media = total / len(numeros)
        return (
            int(media) if media == media.to_integral_value() else _normalizar_numero(float(media))
        )
    if medida in PERCENTILES:
        return percentil(numeros, PERCENTILES[medida])
    # Mediana = percentil 50, también en Decimal (statistics.median
    # sumaba los dos centrales en float y desbordaba).
    return percentil(numeros, 50)


def _validar_valores_medida(
    tabla: Tabla,
    grupos: dict[tuple[Any, ...], list[dict]],
    medida: str,
    campo_medida: str | None,
    tipo_campo: str,
    campo_base: str | None = None,
    tipo_base: str = "numero",
) -> None:
    """Bloquea si algún valor medido no encaja, contando sobre todo.

    Sumar, media, mediana y mínimo/máximo miran todos los valores no
    vacíos de la columna; primero/último solo el valor elegido de cada
    grupo (los demás no entran en ese resultado). Contar y distintos
    no bloquean. Los vacíos quedan fuera, como siempre: vacío no es un
    valor que no encaja.

    Raises:
        ValorQueNoEncajaError: con columna, cuántos y un ejemplo.
    """
    if campo_medida is None or medida in ("contar", "distintos"):
        return
    if medida in ("primero", "ultimo"):
        malos: list[Valor] = []
        for filas_grupo in grupos.values():
            valores = _valores_campo(filas_grupo, campo_medida)
            if not valores:
                continue
            elegido = valores[0] if medida == "primero" else valores[-1]
            try:
                convertir(elegido, tipo_campo)
            except ValueError:
                malos.append(elegido)
        if malos:
            raise error_valores_que_no_encajan(campo_medida, malos, tipo_campo)
        return
    if medida in ("minimo", "maximo") and tipo_campo not in (
        "entero",
        "numero",
        "porcentaje",
        "duracion",
        "fecha",
        "fecha_hora",
        "hora",
        "si_no",
    ):
        return
    if medida in ("minimo", "maximo"):
        _convertidos(list(tabla.filas), campo_medida, tipo_campo)
    else:
        # Numéricas y porcentaje: «28,5 %» vale sus puntos; el error
        # habla de número, que es el tipo de la columna medida.
        _numeros(list(tabla.filas), campo_medida, tipo_campo)
        if medida in ("porcentaje", "media_ponderada") and campo_base is not None:
            # La columna denominador/peso también bloquea si trae un
            # valor que no es número: sin obviarlo en el cálculo.
            _numeros(list(tabla.filas), campo_base, tipo_base)
            if medida == "media_ponderada":
                # Peso negativo: error en llano antes de calcular nada.
                media_ponderada(
                    _pares_ponderados(
                        list(tabla.filas), campo_medida, campo_base, tipo_campo, tipo_base
                    )
                )


def _tipo_columna_medida(medida: str, tipo_campo: str) -> str:
    """Tipo de la columna calculada según la medida y el campo medido."""
    if medida in ("contar", "distintos"):
        return "entero"
    if medida in MEDIDAS_PORCENTAJE:
        return "porcentaje"
    if medida in MEDIDAS_NUMERICAS:
        # La media/mediana/percentil/ponderada de duraciones es una
        # duración y la de porcentajes, un porcentaje; sumar duraciones
        # también. Sumar porcentajes no: eso es puntos, un número.
        if tipo_campo == "duracion" and medida != "porcentaje_total":
            return "duracion"
        if tipo_campo == "porcentaje" and medida in (
            "media",
            "mediana",
            "percentil_25",
            "percentil_75",
            "percentil_90",
            "media_ponderada",
        ):
            return "porcentaje"
        return "numero"
    return tipo_campo


def calcular_informe(
    tabla: Tabla,
    agrupar: tuple[str, ...],
    medida: str,
    campo_medida: str | None,
    campo_base: str | None = None,
    orden: str = "grupo",
) -> tuple[Tabla, tuple[str, ...], int | float | None]:
    """Agrupa una tabla y calcula la medida elegida en cada grupo.

    Args:
        tabla: resultado actual de la salida, con sus tipos guardados.
        agrupar: uno o más campos de la tabla, sin máximo y sin repetir.
        medida: una de las medidas de ``MEDIDAS_INFORME``.
        campo_medida: campo medido; ``None`` solo al contar filas.
        campo_base: columna denominador, solo en «porcentaje» (suma de
            ``campo_medida`` entre suma de ``campo_base`` en cada grupo,
            por ejemplo coste como % de ventas). En
            «porcentaje_total» el denominador es la suma de
            ``campo_medida`` en toda la tabla.

    Returns:
        Tupla ``(tabla_informe, avisos, total)``. ``total`` se calcula al
        contar o sumar (sumando los grupos), en porcentaje (el
        porcentaje general, no la suma de porcentajes) y en media,
        mediana, percentiles y media ponderada (recalculado sobre
        todas las filas, nunca promediando los grupos); en el resto es
        ``None``. Un grupo cuyo denominador o peso suma cero o no tiene
        valores queda vacío, con aviso, sin cifra engañosa.

    Raises:
        ValueError: si falta un campo, la medida no existe o algún valor
            no vacío no encaja en el tipo medido (sin cifra).
    """
    if not agrupar:
        raise ValueError("Elige al menos un campo para agrupar el informe.")
    if len(set(agrupar)) != len(agrupar):
        raise ValueError("Los campos de agrupación no se pueden repetir.")
    for campo in agrupar:
        if tabla.columna(campo) is None:
            raise ValueError(f"El campo «{campo}» no está en la salida.")
    nombre_medida = nombre_columna_medida(medida, campo_medida, campo_base)
    tipo_campo = "texto"
    if campo_medida is not None:
        columna_campo = tabla.columna(campo_medida)
        if columna_campo is None:
            raise ValueError(f"El campo «{campo_medida}» no está en la salida.")
        tipo_campo = columna_campo.tipo
    tipo_base = "numero"
    if medida in ("porcentaje", "media_ponderada"):
        assert campo_base is not None  # lo exige nombre_columna_medida
        columna_base = tabla.columna(campo_base)
        if columna_base is None:
            raise ValueError(f"El campo «{campo_base}» no está en la salida.")
        tipo_base = columna_base.tipo
    if nombre_medida in agrupar:
        # Hasta que sea único: «(medida)» también puede estar ocupado.
        candidato = f"{nombre_medida} (medida)"
        contador = 2
        while candidato in agrupar:
            candidato = f"{nombre_medida} (medida {contador})"
            contador += 1
        nombre_medida = candidato

    # Grupo según el tipo de cada campo: en número «1» y «1.0» son el
    # mismo grupo; en texto «001» y «1» no. Se enseña el primer valor
    # tal cual llegó.
    grupos: dict[tuple[Any, ...], list[dict]] = {}
    clave_visible: dict[tuple[Any, ...], tuple[Any, ...]] = {}
    for fila in tabla.filas:
        clave = tuple(
            clave_canonica(
                fila.get(campo),
                (tabla.columna(campo).tipo if tabla.columna(campo) else "texto"),
            )
            or ("vacio", None)
            for campo in agrupar
        )
        if clave not in grupos:
            grupos[clave] = []
            clave_visible[clave] = tuple(fila.get(campo) for campo in agrupar)
        grupos[clave].append(fila)

    _validar_valores_medida(tabla, grupos, medida, campo_medida, tipo_campo, campo_base, tipo_base)

    denominador_total: Decimal | None = None
    if medida == "porcentaje_total" and campo_medida is not None:
        denominador_total = _suma_decimal(_numeros(list(tabla.filas), campo_medida, tipo_campo))
    filas: list[dict] = []
    desbordados = 0
    sin_denominador = 0
    sin_peso = 0
    sin_valores_suma = 0
    tipos_grupo = [
        tabla.columna(campo).tipo if tabla.columna(campo) else "texto" for campo in agrupar
    ]
    for clave in sorted(
        grupos,
        key=lambda item: tuple(
            _clave_orden(v, tipo) for v, tipo in zip(clave_visible[item], tipos_grupo, strict=True)
        ),
    ):
        valor = _calcular_grupo(
            grupos[clave],
            medida,
            campo_medida,
            tipo_campo,
            campo_base,
            denominador_total,
            tipo_base,
        )
        if medida in MEDIDAS_PORCENTAJE and valor is None:
            sin_denominador += 1
        if medida == "media_ponderada" and valor is None:
            sin_peso += 1
        if medida == "sumar" and valor is None:
            sin_valores_suma += 1
        if isinstance(valor, float) and not math.isfinite(valor):
            # Desborda a infinito: vacío con aviso, no un hueco silencioso.
            valor = None
            desbordados += 1
        fila = dict(zip(agrupar, clave_visible[clave], strict=True))
        fila[nombre_medida] = valor
        filas.append(fila)

    if orden == "medida_desc":
        # De mayor a menor por la medida; vacío al final, desempate
        # por grupo para que el orden sea estable y explicable.
        filas.sort(
            key=lambda fila: (
                fila[nombre_medida] is None,
                -Decimal(str(fila[nombre_medida]))
                if isinstance(fila[nombre_medida], int | float)
                else Decimal(0),
            )
        )
    columnas = tuple(tabla.columna(campo) or Columna(campo, "texto") for campo in agrupar) + (
        Columna(nombre_medida, _tipo_columna_medida(medida, tipo_campo)),
    )
    lista_avisos: list[str] = []
    if desbordados:
        lista_avisos.append(
            "Algún grupo suma cantidades tan grandes que el resultado no "
            "cabe en un número usable; ese grupo queda vacío."
        )
    if sin_denominador:
        base_nombre = campo_base if medida == "porcentaje" else campo_medida
        lista_avisos.append(
            f"En {sin_denominador} {'grupo' if sin_denominador == 1 else 'grupos'} "
            f"«{base_nombre}» suma cero, no tiene valores o no es una "
            "cifra usable, así que el porcentaje no se puede calcular "
            "y queda vacío."
        )
    if sin_peso:
        lista_avisos.append(
            f"En {sin_peso} {'grupo' if sin_peso == 1 else 'grupos'} "
            f"«{campo_base}» suma cero o no tiene valores, así que la "
            "media ponderada no se puede calcular y queda vacía."
        )
    if sin_valores_suma:
        lista_avisos.append(
            f"En {sin_valores_suma} "
            f"{'grupo' if sin_valores_suma == 1 else 'grupos'} "
            f"«{campo_medida}» no tiene valores, así que la suma queda "
            "vacía en vez de enseñar un cero que no es un total."
        )
    total: int | float | None = None
    if medida == "contar":
        total = _normalizar_numero(sum(fila[nombre_medida] or 0 for fila in filas))
    elif medida == "sumar":
        # Solo suman los grupos con valores; si ninguno trae, el total
        # general también queda vacío, no un cero inventado. Y si un
        # grupo desbordó, el total no es la suma de los demás: sería
        # un total parcial disfrazado de total general.
        sumados = [fila[nombre_medida] for fila in filas if fila[nombre_medida] is not None]
        if desbordados:
            total = None
            lista_avisos.append(
                "El total general queda vacío porque algún grupo "
                "desborda: sumar solo los demás daría un total parcial."
            )
        else:
            if sumados:
                suma_total = _suma_decimal(sumados)
                total = (
                    int(suma_total)
                    if suma_total == suma_total.to_integral_value()
                    and all(isinstance(n, int) for n in sumados)
                    else None
                    if abs(suma_total) > Decimal("1.7976931348623157e308")
                    else _normalizar_numero(float(suma_total))
                )
            else:
                total = None
    elif medida == "porcentaje" and campo_medida is not None and campo_base is not None:
        # El total es el porcentaje general, nunca la suma de los
        # porcentajes de cada grupo.
        pares = _pares_ponderados(
            list(tabla.filas), campo_medida, campo_base, tipo_campo, tipo_base
        )
        numerador = _suma_decimal([valor for valor, _base in pares])
        denominador = _suma_decimal([base for _valor, base in pares])
        total = _porcentaje(numerador, denominador) if pares else None
    elif medida == "porcentaje_total":
        total = _porcentaje(denominador_total or Decimal(0), denominador_total or Decimal(0))
    elif medida in ("media", "mediana", "media_ponderada") or medida in PERCENTILES:
        # El total general se recalcula sobre todas las filas, nunca
        # promediando los grupos (un grupo grande pesa más que uno
        # pequeño, y la mediana general no es la media de medianas).
        total = _calcular_grupo(
            list(tabla.filas),
            medida,
            campo_medida,
            tipo_campo,
            campo_base,
            tipo_base=tipo_base,
        )
    if isinstance(total, float) and not math.isfinite(total):
        # El total desborda aunque los grupos quepan (o al revés):
        # vacío con aviso, nunca un hueco silencioso ni un infinito.
        total = None
        lista_avisos.append(
            "El total general da un resultado tan grande que no cabe "
            "en un número usable; el total queda vacío."
        )
    return Tabla(columnas, filas), tuple(lista_avisos), total
