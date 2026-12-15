"""Resumen estadístico de una columna numérica, en Decimal exacto.

Es el elemento «Resumen estadístico» del dashboard: funciona siempre, sin
R. El cálculo recibe la tabla ya ejecutada de una salida y no limpia nada
por su cuenta: los valores vacíos se dejan fuera contados y un valor que
no es número bloquea el resumen con un error en llano y sin cifra, igual
que en los informes. Los atípicos se
detectan con el criterio habitual de 1,5 veces el rango intercuartílico.

El cálculo va en Decimal, no en float: un valor diminuto no sale cero,
un entero de más de 53 bits no se redondea y la media de dos 1e308 no
desborda a infinito (antes, con pandas en float64, las tres cosas
pasaban en silencio).
"""

import math
from decimal import Decimal, localcontext

from .informes import percentil
from .tipos import Columna, Tabla, Valor, convertir, error_valores_que_no_encajan, es_vacio

CONCEPTOS_RESUMEN = (
    "Valores",
    "Media",
    "Mediana",
    "Desviación típica",
    "Mínimo",
    "Cuartil 1 (25 %)",
    "Cuartil 3 (75 %)",
    "Máximo",
    "Valores atípicos",
)


def _decimal(numero: int | float) -> Decimal:
    """Decimal exacto desde el texto del número, sin desbordar."""
    return Decimal(str(numero))


def _precision(decimales: list[Decimal]) -> int:
    """Precisión que no redondea enteros de más de 28 dígitos."""
    digitos = sum(len(d.as_tuple().digits) + abs(d.as_tuple().exponent) for d in decimales)
    return max(60, min(100_000, digitos + 30))


def _como_numero(decimal: Decimal) -> int | float | None:
    """Decimal como número de la tabla: entero exacto si lo es.

    Un resultado que no cabe en un float finito (la desviación de
    valores cercanos a 1e308 puede pasar de ahí) devuelve ``None``:
    vacío, nunca un infinito disfrazado de cifra.
    """
    if decimal == decimal.to_integral_value():
        return int(decimal)
    try:
        numero = float(decimal)
    except OverflowError:
        return None
    return numero if math.isfinite(numero) and numero != 0 else None


def resumen_columna(tabla: Tabla, campo: str) -> tuple[Tabla, tuple[str, ...]]:
    """Resume una columna numérica: centro, dispersión, cuartiles y atípicos.

    Args:
        tabla: resultado actual de la salida, con sus tipos guardados.
        campo: columna numérica a resumir.

    Returns:
        Tupla ``(tabla_resumen, avisos)``. La tabla lleva una fila por
        concepto (``concepto`` texto, ``valor`` número; ``None`` cuando el
        concepto no se puede calcular, por ejemplo la desviación con un
        solo valor). Los avisos cuentan en lenguaje llano los valores
        vacíos dejados fuera y nombran los atípicos.

    Raises:
        ValueError: si el campo no está en la salida o algún valor no
            vacío no es número (sin cifra).
    """
    columna = tabla.columna(campo)
    if columna is None:
        raise ValueError(f"El campo «{campo}» no está en la salida.")
    # El resumen respeta el tipo: «28,5 %» en porcentaje y «7:30» en
    # duración (minutos) son valores, no errores.
    tipo = columna.tipo if columna.tipo in ("porcentaje", "duracion") else "numero"
    numeros: list[int | float] = []
    vacios = 0
    malos: list[Valor] = []
    for fila in tabla.filas:
        valor = fila.get(campo)
        if es_vacio(valor):
            vacios += 1
            continue
        try:
            convertido = convertir(valor, tipo)
        except ValueError:
            malos.append(valor)
        else:
            assert isinstance(convertido, int | float)
            if isinstance(convertido, float) and not math.isfinite(convertido):
                malos.append(valor)
            else:
                numeros.append(convertido)
    if malos:
        raise error_valores_que_no_encajan(campo, malos, tipo)

    avisos: list[str] = []
    if vacios:
        avisos.append(
            f"Se {'ha dejado' if vacios == 1 else 'han dejado'} fuera "
            f"{vacios} {'valor vacío' if vacios == 1 else 'valores vacíos'} "
            f"de «{campo}» al resumir."
        )
    if not numeros:
        avisos.append(
            f"«{campo}» no tiene valores numéricos que resumir. "
            "Revisa la salida o elige otra columna."
        )
        filas = [{"concepto": concepto, "valor": None} for concepto in CONCEPTOS_RESUMEN]
        return Tabla((Columna("concepto", "texto"), Columna("valor", "numero")), filas), tuple(
            avisos
        )

    decimales = [_decimal(numero) for numero in numeros]
    ordenados = sorted(decimales)
    with localcontext() as contexto:
        contexto.prec = _precision(decimales) * 2
        total = sum(decimales, Decimal(0))
        media = total / len(decimales)
        cuartil_1 = Decimal(str(percentil(numeros, 25)))
        cuartil_3 = Decimal(str(percentil(numeros, 75)))
        rango = cuartil_3 - cuartil_1
        limite_bajo = cuartil_1 - Decimal("1.5") * rango
        limite_alto = cuartil_3 + Decimal("1.5") * rango
        atipicos = [d for d in ordenados if d < limite_bajo or d > limite_alto]
        desviacion: Decimal | None = None
        if len(decimales) > 1:
            varianza = sum(((d - media) ** 2 for d in decimales), Decimal(0)) / (len(decimales) - 1)
            desviacion = varianza.sqrt()
    valores: dict[str, int | float | None] = {
        "Valores": len(numeros),
        "Media": _como_numero(media),
        "Mediana": percentil(numeros, 50),
        "Desviación típica": _como_numero(desviacion) if desviacion is not None else None,
        "Mínimo": _como_numero(ordenados[0]),
        "Cuartil 1 (25 %)": _como_numero(cuartil_1),
        "Cuartil 3 (75 %)": _como_numero(cuartil_3),
        "Máximo": _como_numero(ordenados[-1]),
        "Valores atípicos": len(atipicos),
    }
    if any(
        valor is None for concepto, valor in valores.items() if concepto != "Desviación típica"
    ) or (desviacion is not None and valores["Desviación típica"] is None):
        avisos.append(
            f"Algún valor del resumen de «{campo}» es tan grande o tan "
            "pequeño que no cabe en un número usable y queda vacío; "
            "el resto del resumen sí es correcto."
        )
    if atipicos:
        lista = "; ".join(
            format(valor.normalize(), "f").replace(".", ",") for valor in atipicos[:10]
        )
        if len(atipicos) > 10:
            lista += ", …"
        avisos.append(
            f"Valores atípicos en «{campo}» (muy alejados del resto): {lista}. "
            "No se ha tocado ninguno; se corrigen en el lienzo si son errores."
        )
    filas = [{"concepto": concepto, "valor": valores[concepto]} for concepto in CONCEPTOS_RESUMEN]
    return Tabla((Columna("concepto", "texto"), Columna("valor", "numero")), filas), tuple(avisos)
