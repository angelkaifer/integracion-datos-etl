"""Cálculo dinámico de informes sobre el resultado de una salida.

Un informe agrupa por uno o más campos (sin máximo) y calcula una de las
nueve medidas del dashboard. El cálculo es puro: recibe la tabla ya
ejecutada y no toca el archivo original ni limpia valores por su cuenta.
Los valores vacíos no cuentan en las medidas de campo; los no numéricos
en una medida numérica se ignoran y se avisan contados.
"""

import math
from decimal import Decimal
from statistics import median
from typing import Any

from .tipos import Columna, Tabla, convertir, es_vacio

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
)
MEDIDAS_NUMERICAS = ("sumar", "media", "mediana")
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
}


def nombre_columna_medida(medida: str, campo_medida: str | None) -> str:
    """Nombre visible de la columna calculada por una medida.

    Args:
        medida: una de ``MEDIDAS_INFORME``.
        campo_medida: campo medido; ``None`` solo al contar filas.

    Returns:
        Nombre de la columna resultante.

    Raises:
        ValueError: si la medida no existe o falta el campo.
    """
    if medida not in MEDIDAS_INFORME:
        raise ValueError("La medida del informe no existe.")
    if medida != "contar" and not campo_medida:
        raise ValueError("Elige el campo que quieres medir en el informe.")
    return _NOMBRE_COLUMNA[medida].format(campo=campo_medida)


def _normalizar_numero(valor: int | float) -> int | float:
    """Quita ruido binario y devuelve entero cuando el valor es entero."""
    if isinstance(valor, float):
        redondeado = round(valor, 10)
        return int(redondeado) if redondeado.is_integer() else redondeado
    return valor


def _clave_distinto(valor: Any) -> tuple[str, Any]:
    """Clave que distingue texto, número y sí/no al contar distintos."""
    if isinstance(valor, bool):
        return ("si_no", valor)
    if isinstance(valor, int | float):
        return ("numero", Decimal(str(valor)))
    return ("texto", valor)


def _clave_orden(valor: Any) -> tuple[int, float, str]:
    """Clave estable para ordenar grupos sin mezclar tipos incompatibles."""
    if valor is None:
        return (2, 0.0, "")
    if isinstance(valor, bool):
        return (0, float(valor), "")
    if isinstance(valor, int | float):
        return (0, float(valor), "")
    return (1, 0.0, str(valor).casefold())


def _valores_campo(filas: list[dict], campo: str) -> list[Any]:
    """Valores no vacíos de un campo, en el orden de llegada."""
    return [fila.get(campo) for fila in filas if not es_vacio(fila.get(campo))]


def _numeros(filas: list[dict], campo: str) -> tuple[list[int | float], int]:
    """Números de un campo y cuántos valores no numéricos se ignoraron."""
    numeros: list[int | float] = []
    ignorados = 0
    for valor in _valores_campo(filas, campo):
        try:
            convertido = convertir(valor, "numero")
        except ValueError:
            ignorados += 1
        else:
            assert isinstance(convertido, int | float)
            numeros.append(convertido)
    return numeros, ignorados


def _minimo_maximo(filas: list[dict], campo: str, tipo_campo: str, medida: str) -> tuple[Any, int]:
    """Mínimo o máximo según el tipo declarado de la columna."""
    valores = _valores_campo(filas, campo)
    if not valores:
        return None, 0
    if tipo_campo in ("entero", "numero"):
        numeros, ignorados = _numeros(filas, campo)
        if not numeros:
            return None, ignorados
        elegido = min(numeros) if medida == "minimo" else max(numeros)
        return _normalizar_numero(elegido), ignorados
    if tipo_campo in ("fecha", "fecha_hora", "hora"):
        convertidos: list[tuple[str, Any]] = []
        ignorados = 0
        for valor in valores:
            try:
                convertido = convertir(valor, tipo_campo)
            except ValueError:
                ignorados += 1
            else:
                convertidos.append((str(convertido), convertido))
        if not convertidos:
            return None, ignorados
        elegido = min(convertidos) if medida == "minimo" else max(convertidos)
        return elegido[1], ignorados
    if tipo_campo == "si_no":
        convertidos_si_no: list[bool] = []
        ignorados = 0
        for valor in valores:
            try:
                convertido = convertir(valor, "si_no")
            except ValueError:
                ignorados += 1
            else:
                assert isinstance(convertido, bool)
                convertidos_si_no.append(convertido)
        if not convertidos_si_no:
            return None, ignorados
        return (
            min(convertidos_si_no) if medida == "minimo" else max(convertidos_si_no),
            ignorados,
        )
    textos = [str(valor) for valor in valores]
    elegido_texto = (
        min(textos, key=str.casefold) if medida == "minimo" else max(textos, key=str.casefold)
    )
    return valores[textos.index(elegido_texto)], 0


def _calcular_grupo(
    filas: list[dict], medida: str, campo_medida: str | None, tipo_campo: str
) -> tuple[Any, int]:
    """Calcula una medida en un grupo y cuenta valores ignorados."""
    if medida == "contar":
        return len(filas), 0
    assert campo_medida is not None
    if medida == "distintos":
        valores = _valores_campo(filas, campo_medida)
        return len({_clave_distinto(valor) for valor in valores}), 0
    if medida in ("primero", "ultimo"):
        valores = _valores_campo(filas, campo_medida)
        if not valores:
            return None, 0
        elegido = valores[0] if medida == "primero" else valores[-1]
        # La columna calculada declara el tipo del campo: el valor sale
        # convertido a ese tipo, igual que mínimo/máximo.
        try:
            return convertir(elegido, tipo_campo), 0
        except ValueError:
            return elegido, 1
    if medida in ("minimo", "maximo"):
        return _minimo_maximo(filas, campo_medida, tipo_campo, medida)

    numeros, ignorados = _numeros(filas, campo_medida)
    if medida == "sumar":
        return _normalizar_numero(sum(numeros)), ignorados
    if not numeros:
        return None, ignorados
    if medida == "media":
        return _normalizar_numero(sum(numeros) / len(numeros)), ignorados
    return _normalizar_numero(float(median(numeros))), ignorados


def _tipo_columna_medida(medida: str, tipo_campo: str) -> str:
    """Tipo de la columna calculada según la medida y el campo medido."""
    if medida in ("contar", "distintos"):
        return "entero"
    if medida in MEDIDAS_NUMERICAS:
        return "numero"
    return tipo_campo


def calcular_informe(
    tabla: Tabla,
    agrupar: tuple[str, ...],
    medida: str,
    campo_medida: str | None,
) -> tuple[Tabla, tuple[str, ...], int | float | None]:
    """Agrupa una tabla y calcula la medida elegida en cada grupo.

    Args:
        tabla: resultado actual de la salida, con sus tipos guardados.
        agrupar: uno o más campos de la tabla, sin máximo y sin repetir.
        medida: una de las nueve medidas de ``MEDIDAS_INFORME``.
        campo_medida: campo medido; ``None`` solo al contar filas.

    Returns:
        Tupla ``(tabla_informe, avisos, total)``. ``total`` solo se calcula
        al contar o sumar, sumando los grupos; en el resto es ``None``.

    Raises:
        ValueError: si falta un campo, la medida no existe o el campo de
            medida no encaja con la medida.
    """
    if not agrupar:
        raise ValueError("Elige al menos un campo para agrupar el informe.")
    if len(set(agrupar)) != len(agrupar):
        raise ValueError("Los campos de agrupación no se pueden repetir.")
    for campo in agrupar:
        if tabla.columna(campo) is None:
            raise ValueError(f"El campo «{campo}» no está en la salida.")
    nombre_medida = nombre_columna_medida(medida, campo_medida)
    tipo_campo = "texto"
    if campo_medida is not None:
        columna_campo = tabla.columna(campo_medida)
        if columna_campo is None:
            raise ValueError(f"El campo «{campo_medida}» no está en la salida.")
        tipo_campo = columna_campo.tipo
    if nombre_medida in agrupar:
        nombre_medida = f"{nombre_medida} (medida)"

    grupos: dict[tuple[Any, ...], list[dict]] = {}
    for fila in tabla.filas:
        clave = tuple(fila.get(campo) for campo in agrupar)
        grupos.setdefault(clave, []).append(fila)

    filas: list[dict] = []
    ignorados_total = 0
    desbordados = 0
    for clave in sorted(grupos, key=lambda item: tuple(_clave_orden(v) for v in item)):
        valor, ignorados = _calcular_grupo(grupos[clave], medida, campo_medida, tipo_campo)
        ignorados_total += ignorados
        if isinstance(valor, float) and not math.isfinite(valor):
            # Desborda a infinito: vacío con aviso, no un hueco silencioso.
            valor = None
            desbordados += 1
        fila = dict(zip(agrupar, clave, strict=True))
        fila[nombre_medida] = valor
        filas.append(fila)

    columnas = tuple(tabla.columna(campo) or Columna(campo, "texto") for campo in agrupar) + (
        Columna(nombre_medida, _tipo_columna_medida(medida, tipo_campo)),
    )
    avisos: tuple[str, ...] = ()
    if ignorados_total:
        # En llano y con la base: qué se calculó y qué no pudo entrar.
        avisos = (
            f"«{NOMBRES_MEDIDA[medida]}» se calcula solo con los valores "
            f"que encajan en «{campo_medida}»: "
            + (
                "1 valor que no encaja no ha entrado "
                if ignorados_total == 1
                else f"{ignorados_total} valores que no encajan no han entrado "
            )
            + "en la cuenta (por ejemplo, un texto donde va un número no "
            "suma). No se ha convertido ninguno en silencio.",
        )
    if desbordados:
        avisos = avisos + (
            "Algún grupo suma cantidades tan grandes que el resultado no "
            "cabe en un número usable; ese grupo queda vacío.",
        )
    total: int | float | None = None
    if medida in ("contar", "sumar"):
        total = _normalizar_numero(sum(fila[nombre_medida] or 0 for fila in filas))
        if isinstance(total, float) and not math.isfinite(total):
            total = None
    return Tabla(columnas, filas), avisos, total
