"""Resumen estadístico de una columna numérica, en Python con pandas/numpy.

Es el elemento «Resumen estadístico» del dashboard: funciona siempre, sin
R. El cálculo recibe la tabla ya ejecutada de una salida y no limpia nada
por su cuenta: los valores vacíos se dejan fuera contados y los no
numéricos se ignoran contados, igual que en los informes. Los atípicos se
detectan con el criterio habitual de 1,5 veces el rango intercuartílico.
"""

from .tipos import Columna, Tabla, convertir, es_vacio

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


def _normalizar(valor: float) -> int | float:
    """Quita ruido binario y devuelve entero cuando el valor es entero."""
    redondeado = round(float(valor), 10)
    return int(redondeado) if redondeado.is_integer() else redondeado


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
        vacíos y no numéricos dejados fuera y nombran los atípicos.

    Raises:
        ValueError: si el campo no está en la salida.
    """
    if tabla.columna(campo) is None:
        raise ValueError(f"El campo «{campo}» no está en la salida.")
    numeros: list[float] = []
    vacios = 0
    ignorados = 0
    for fila in tabla.filas:
        valor = fila.get(campo)
        if es_vacio(valor):
            vacios += 1
            continue
        try:
            convertido = convertir(valor, "numero")
        except ValueError:
            ignorados += 1
        else:
            assert isinstance(convertido, int | float)
            numeros.append(float(convertido))

    avisos: list[str] = []
    if vacios:
        avisos.append(
            f"Se {'ha dejado' if vacios == 1 else 'han dejado'} fuera "
            f"{vacios} {'valor vacío' if vacios == 1 else 'valores vacíos'} "
            f"de «{campo}» al resumir."
        )
    if ignorados:
        avisos.append(
            f"El resumen se calcula solo con los valores numéricos de "
            f"«{campo}»: "
            + (
                "1 valor que no es número no ha entrado "
                if ignorados == 1
                else f"{ignorados} valores que no son número no han entrado "
            )
            + "en la cuenta. No se ha convertido ninguno en silencio."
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

    # pandas/numpy se importan aquí, no al arrancar: quien no usa el
    # resumen estadístico no paga su coste de importación.
    import numpy as np
    import pandas as pd

    serie = pd.Series(numeros, dtype="float64")
    cuartil_1 = float(serie.quantile(0.25))
    cuartil_3 = float(serie.quantile(0.75))
    rango = cuartil_3 - cuartil_1
    limite_bajo = cuartil_1 - 1.5 * rango
    limite_alto = cuartil_3 + 1.5 * rango
    atipicos = serie[(serie < limite_bajo) | (serie > limite_alto)]
    desviacion = float(serie.std(ddof=1)) if len(serie) > 1 else None
    valores: dict[str, int | float | None] = {
        "Valores": int(serie.count()),
        "Media": _normalizar(float(serie.mean())),
        "Mediana": _normalizar(float(serie.median())),
        "Desviación típica": _normalizar(desviacion) if desviacion is not None else None,
        "Mínimo": _normalizar(float(serie.min())),
        "Cuartil 1 (25 %)": _normalizar(cuartil_1),
        "Cuartil 3 (75 %)": _normalizar(cuartil_3),
        "Máximo": _normalizar(float(serie.max())),
        "Valores atípicos": int(atipicos.count()),
    }
    if len(atipicos):
        lista = "; ".join(
            str(_normalizar(float(valor))).replace(".", ",")
            for valor in np.sort(atipicos.to_numpy())[:10]
        )
        if len(atipicos) > 10:
            lista += ", …"
        avisos.append(
            f"Valores atípicos en «{campo}» (muy alejados del resto): {lista}. "
            "No se ha tocado ninguno; se corrigen en el lienzo si son errores."
        )
    filas = [{"concepto": concepto, "valor": valores[concepto]} for concepto in CONCEPTOS_RESUMEN]
    return Tabla((Columna("concepto", "texto"), Columna("valor", "numero")), filas), tuple(avisos)
