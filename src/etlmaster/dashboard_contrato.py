"""Contrato productor-lienzo del dashboard (F0).

Una pieza del dashboard es un JSON versionado con esta forma exacta::

    {"version": 1, "id": "...", "tipo": "tabla", "titulo": "...",
     "posicion": {"x": 0, "y": 0, "ancho": 6, "alto": 4},
     "datos": {...}, "opciones": {...}}

Tipos cerrados: ``indicador``, ``grafico``, ``tabla``, ``texto``,
``alerta`` y ``filtro``. La validación es estricta (Pydantic,
``extra="forbid"`` y modo estricto): claves de más, números como
texto, booleanos donde va un número, infinitos/NaN o incoherencias
(una comparación que no cuadra con el valor, un semáforo cuyo nivel
no sale de sus umbrales, una selección de filtro fuera de sus
opciones…) hacen la pieza mal formada.

Una pieza mal formada nunca tumba el resto: ``validar_lote`` la
sustituye por una pieza aviso en su mismo hueco (tipo ``texto`` con
``datos.aviso`` a ``True``, un ``motivo`` en clave y nivel
ámbar/rojo), conservando id, título y posición cuando se pueden leer.

Los resultados del banco de construcción (el dict de
``banco._resultado_base``: tabla/gráfico/texto/cifra, con ``error`` y
``espera_r``) entran por ``adaptar_resultado_banco`` según
``MAPEO_CATALOGO_BANCO``, el mapeo completo de las 49 piezas como
datos: 44 encajan directo (39 tabla + 4 gráfico + 1 texto), 2 van
con adaptador (``comparar_grupos`` -> tabla + indicador;
``mi_codigo_r`` -> tabla validada) y 3 no encajan hoy (los comodines
factorial/bayes/mapa, que no se ejecutan como pieza guiada: salen
como aviso explícito, sin inventar datos). Un resultado en
``espera_r`` o con ``error`` y sin datos presentables sale como
aviso en su hueco; si trae datos descriptivos ya comprobados y está
marcado ``sin_contraste_r`` (comparar grupos y familia sin R, el
mismo criterio que ``banco.aptitud_dashboard``), se adapta con ese
aviso dentro, nunca fingiendo el contraste.

Indicador, alerta y filtro no tienen productor en el banco: los
producen ``producir_indicador``, ``producir_alerta`` y
``producir_filtro`` en Python. En el indicador con formato
``porcentaje`` el valor va en puntos porcentuales (12,3 -> «12,3 %»).
La comparación del indicador va siempre (puede ocultarse con
``opciones.ocultar_comparacion``); su variación porcentual se calcula
sobre el valor absoluto del anterior, para que el signo diga si la
cifra sube o baja también cuando el anterior es negativo, y es
``null`` solo cuando el anterior es cero. Cuando no hay anterior
con el que comparar (sin columna temporal, un solo periodo o todo
el periodo elegido) no se inventa: ``valor_anterior`` y las
variaciones van a ``null`` y la etiqueta declara por qué.

Las columnas de tabla llevan un tipo cerrado de la casa
(``tipos.TIPOS``) y cada celda se contrasta contra él con
``tipos.encaja`` (el valor en bruto que encaja en su tipo; una
columna de texto exige texto). El subtipo de gráfico es el catálogo
cerrado del bloque 4 (línea, barras, barras apiladas, anillo de dos
a seis categorías, dispersión, mapa y mapa de calor): fuera tarta
con muchas porciones, 3D y doble eje. Los tipos de gráfico del
banco que no son de ese catálogo se traducen al subtipo que responde
a la misma pregunta (serie con previsión y curva ROC a línea,
histograma a barras, tarta o rosquilla a anillo si son de dos a
seis porciones y a barras si son más…), declarando la traducción en
un aviso y conservando el tipo original en ``extras.tipo_banco``;
un tipo desconocido sale como aviso, nunca se pinta inventado. Un
filtro cuyas afectadas no están en el lote sale como aviso en su
hueco al validar el lote.
"""

import json
import math
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from .tipos import TIPOS as _TIPOS_COLUMNA_CASA
from .tipos import encaja as _celda_encaja_en_tipo
from .tipos import nombre_visible_tipo as _nombre_visible_tipo

VERSION_CONTRATO = 1
TIPOS_PIEZA = ("indicador", "grafico", "tabla", "texto", "alerta", "filtro")
# Tipos cerrados de columna de la casa (tipos.TIPOS), en el contrato.
TIPOS_COLUMNA = _TIPOS_COLUMNA_CASA
# Catálogo cerrado de subtipos de gráfico (bloque 4 de la definición).
TIPOS_GRAFICO = (
    "linea",
    "barras",
    "barras_apiladas",
    "anillo",
    "dispersion",
    "mapa",
    "mapa_calor",
)

__all__ = [
    "MAPEO_CATALOGO_BANCO",
    "TIPOS_COLUMNA",
    "TIPOS_GRAFICO",
    "TIPOS_PIEZA",
    "VERSION_CONTRATO",
    "adaptar_lote_banco",
    "adaptar_resultado_banco",
    "cuentas_mapeo_banco",
    "esquema_json_contrato",
    "formatear_valor_indicador",
    "lote_a_json",
    "mapeo_pieza_banco",
    "pieza_aviso",
    "producir_alerta",
    "producir_filtro",
    "producir_indicador",
    "validar_lote",
    "validar_pieza",
    "validar_pieza_json",
]


# ---------------------------------------------------------------------------
# Tipos base estrictos
# ---------------------------------------------------------------------------


def _numero_finito(valor: Any) -> int | float:
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        raise ValueError("debe ser un número (no texto ni booleano)")
    if isinstance(valor, float) and not math.isfinite(valor):
        raise ValueError("debe ser un número finito (ni infinito ni NaN)")
    return valor


Numero = Annotated[int | float, BeforeValidator(_numero_finito)]


def _texto_no_vacio(valor: str) -> str:
    if not valor.strip():
        raise ValueError("no puede estar vacío")
    return valor


Texto = Annotated[str, Field(max_length=300), AfterValidator(_texto_no_vacio)]
TextoLargo = Annotated[str, Field(max_length=20_000), AfterValidator(_texto_no_vacio)]


def _id_valido(valor: str) -> str:
    if not valor.strip() or valor != valor.strip() or any(c in valor for c in "\n\r\t"):
        raise ValueError("debe ser un identificador sin espacios en los extremos")
    return valor


Identificador = Annotated[str, Field(max_length=200), AfterValidator(_id_valido)]


def _validar_json(valor: Any, profundidad: int = 0) -> Any:
    """Comprueba que un valor es JSON de verdad: sin tuplas, conjuntos,
    objetos ni números no finitos, y con claves de texto no vacías."""
    if profundidad > 20:
        raise ValueError("demasiado anidado para ser JSON del contrato")
    if valor is None or isinstance(valor, bool | str):
        return valor
    if isinstance(valor, int):
        return valor
    if isinstance(valor, float):
        if not math.isfinite(valor):
            raise ValueError("los números JSON deben ser finitos (ni infinito ni NaN)")
        return valor
    if isinstance(valor, list):
        for elemento in valor:
            _validar_json(elemento, profundidad + 1)
        return valor
    if isinstance(valor, dict):
        for clave, elemento in valor.items():
            if not isinstance(clave, str) or not clave:
                raise ValueError("las claves JSON deben ser texto no vacío")
            _validar_json(elemento, profundidad + 1)
        return valor
    raise ValueError(f"no es un valor JSON: {type(valor).__name__}")


JsonObjeto = Annotated[dict[str, Any], AfterValidator(_validar_json)]


class _Modelo(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Posicion(_Modelo):
    """Hueco en la rejilla del lienzo (celdas, desde 0)."""

    x: int = Field(ge=0, le=10_000)
    y: int = Field(ge=0, le=10_000)
    ancho: int = Field(ge=1, le=1_000)
    alto: int = Field(ge=1, le=1_000)


_POSICION_DEFECTO = {
    "indicador": {"x": 0, "y": 0, "ancho": 3, "alto": 2},
    "grafico": {"x": 0, "y": 0, "ancho": 6, "alto": 4},
    "tabla": {"x": 0, "y": 0, "ancho": 6, "alto": 4},
    "texto": {"x": 0, "y": 0, "ancho": 6, "alto": 2},
    "alerta": {"x": 0, "y": 0, "ancho": 6, "alto": 2},
    "filtro": {"x": 0, "y": 0, "ancho": 6, "alto": 2},
}


class Cuentas(_Modelo):
    """Filas que entraron, se usaron, quedaron fuera y salieron.

    ``None`` donde el productor no lo sabe (p. ej. qué filas usó por
    dentro «Mi código R»): no se inventa la cuenta.
    """

    filas_entrada: int | None = Field(ge=0)
    filas_salida: int | None = Field(ge=0)
    filas_usadas: int | None = Field(ge=0)
    ausentes: int | None = Field(ge=0)


def _cifra_valida(valor: Any) -> Any:
    if valor is None:
        return None
    if not isinstance(valor, dict):
        raise ValueError("la cifra debe ser un objeto de valores sueltos o null")
    for clave, elemento in valor.items():
        if not isinstance(clave, str) or not clave:
            raise ValueError("las claves de la cifra deben ser texto no vacío")
        if elemento is None or isinstance(elemento, bool | str):
            continue
        _numero_finito(elemento)
    return valor


Cifra = Annotated[dict[str, Any] | None, AfterValidator(_cifra_valida)]


class _DatosBase(_Modelo):
    avisos: list[TextoLargo]


class _DatosBanco(_DatosBase):
    """Procedencia común de lo que viene del banco de construcción."""

    supuestos: list[TextoLargo]
    resumen: TextoLargo | None
    cuentas: Cuentas | None
    cifra: Cifra


# ---------------------------------------------------------------------------
# Indicador
# ---------------------------------------------------------------------------

FormatoIndicador = Literal["moneda", "numero", "porcentaje"]
_SIMBOLOS_MONEDA = {"EUR": "€", "USD": "$", "GBP": "£", "JPY": "¥"}


def formatear_valor_indicador(
    valor: int | float,
    formato: str = "numero",
    moneda: str | None = None,
    decimales: int = 2,
    *,
    con_signo: bool = False,
) -> str:
    """Valor en llano español: miles con punto, decimales con coma.

    Args:
        valor: número finito; en ``porcentaje`` va en puntos
            porcentuales (12,3 se lee «12,3 %»).
        formato: ``moneda``, ``numero`` o ``porcentaje``.
        moneda: código de 3 letras si el formato es moneda.
        decimales: decimales a enseñar (0 a 6).
        con_signo: antepone «+» a los positivos (comparaciones).

    Returns:
        El texto formateado, p. ej. «1.234,56 €».

    Raises:
        TypeError: si el valor no es un número.
        ValueError: si el formato, la moneda o los decimales no valen.
    """
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        raise TypeError(f"«valor» debe ser un número; se ha recibido {type(valor).__name__}.")
    if isinstance(valor, float) and not math.isfinite(valor):
        raise ValueError("«valor» debe ser finito (ni infinito ni NaN).")
    if formato not in ("moneda", "numero", "porcentaje"):
        raise ValueError(f"«formato» debe ser moneda, numero o porcentaje; no «{formato}».")
    if formato == "moneda" and not (isinstance(moneda, str) and re.fullmatch(r"[A-Z]{3}", moneda)):
        raise ValueError("con formato moneda hace falta el código de 3 letras, p. ej. «EUR».")
    if formato != "moneda" and moneda is not None:
        raise ValueError("«moneda» solo vale con formato moneda.")
    if isinstance(decimales, bool) or not isinstance(decimales, int) or not 0 <= decimales <= 6:
        raise ValueError("«decimales» debe ser un entero entre 0 y 6.")
    limpio = 0.0 if valor == 0 else float(valor)  # -0,0 no es un dato
    texto = f"{limpio:,.{decimales}f}".replace(",", "\0").replace(".", ",").replace("\0", ".")
    if con_signo and limpio > 0:
        texto = "+" + texto
    if formato == "moneda":
        texto += " " + _SIMBOLOS_MONEDA.get(moneda or "", moneda or "")
    elif formato == "porcentaje":
        texto += " %"
    return texto


def formatear_variacion_indicador(
    variacion: int | float,
    formato: str = "numero",
    moneda: str | None = None,
    decimales: int = 2,
) -> str:
    """Variación absoluta con signo, en su unidad de verdad.

    La diferencia entre dos porcentajes son puntos porcentuales,
    no un porcentaje (D2 re-QA 0.11.103: «+1,8 % (2,3 %)» decía
    dos veces % y la primera cifra eran pp). El % relativo va
    aparte en ``variacion_porcentual``.
    """
    if formato == "porcentaje":
        texto = formatear_valor_indicador(
            variacion, "numero", None, decimales, con_signo=True)
        return texto + " pp"
    return formatear_valor_indicador(
        variacion, formato, moneda, decimales, con_signo=True)


class ComparacionIndicador(_Modelo):
    # None cuando no hay anterior con el que comparar: no se inventa
    # un anterior igual al valor ni un cero; la etiqueta lo declara.
    valor_anterior: Numero | None
    etiqueta: Texto | None
    variacion_absoluta: Numero | None
    # 100 * variación / valor anterior, solo con anterior positivo:
    # desde cero o desde un negativo el % engaña (de −1.250 a 250
    # no es «+120 %»); va a null y la variación absoluta lo dice.
    variacion_porcentual: Numero | None
    variacion_formateada: Texto | None


class SemaforoIndicador(_Modelo):
    nivel: Literal["verde", "ambar", "rojo"]
    umbral_ambar: Numero
    umbral_rojo: Numero
    direccion: Literal["mayor_mejor", "menor_mejor"]


def _nivel_semaforo(
    valor: int | float, umbral_ambar: int | float, umbral_rojo: int | float, direccion: str
) -> str:
    """Nivel que sale de los umbrales; valida su orden según dirección."""
    if direccion == "mayor_mejor":
        if not umbral_rojo < umbral_ambar:
            raise ValueError(
                "con «mayor_mejor» el umbral rojo debe ser menor que el ámbar "
                f"({umbral_rojo} no es menor que {umbral_ambar})."
            )
        if valor >= umbral_ambar:
            return "verde"
        return "ambar" if valor >= umbral_rojo else "rojo"
    if direccion == "menor_mejor":
        if not umbral_ambar < umbral_rojo:
            raise ValueError(
                "con «menor_mejor» el umbral ámbar debe ser menor que el rojo "
                f"({umbral_ambar} no es menor que {umbral_rojo})."
            )
        if valor <= umbral_ambar:
            return "verde"
        return "ambar" if valor <= umbral_rojo else "rojo"
    raise ValueError(f"«direccion» debe ser mayor_mejor o menor_mejor; no «{direccion}».")


def _cerca(a: int | float, b: int | float) -> bool:
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)


class DatosIndicador(_DatosBanco):
    valor: Numero
    valor_formateado: Texto
    etiqueta: Texto | None
    formato: FormatoIndicador
    moneda: str | None
    decimales: int = Field(ge=0, le=6)
    # La comparación va siempre (bloques 2 y 4); ocultarla es una
    # opción de presentación (opciones.ocultar_comparacion), no
    # quitarla de los datos.
    comparacion: ComparacionIndicador
    semaforo: SemaforoIndicador | None

    @model_validator(mode="after")
    def _coherente(self) -> "DatosIndicador":
        esperado = formatear_valor_indicador(self.valor, self.formato, self.moneda, self.decimales)
        if self.valor_formateado != esperado:
            raise ValueError(f"«valor_formateado» debe ser «{esperado}» para este valor y formato.")
        if self.semaforo is not None:
            nivel = _nivel_semaforo(
                self.valor,
                self.semaforo.umbral_ambar,
                self.semaforo.umbral_rojo,
                self.semaforo.direccion,
            )
            if nivel != self.semaforo.nivel:
                raise ValueError(
                    f"el semáforo debe ser «{nivel}» para este valor y umbrales, "
                    f"no «{self.semaforo.nivel}»."
                )
        comp = self.comparacion
        if comp.valor_anterior is None:
            if (
                comp.variacion_absoluta is not None
                or comp.variacion_porcentual is not None
                or comp.variacion_formateada is not None
            ):
                raise ValueError(
                    "sin valor anterior no hay variación que enseñar: "
                    "las variaciones deben ir a null."
                )
            if not comp.etiqueta:
                raise ValueError(
                    "sin valor anterior la comparación debe declarar por qué "
                    "en su etiqueta (p. ej. «sin periodo anterior»)."
                )
            return self
        if comp.variacion_absoluta is None or comp.variacion_formateada is None:
            raise ValueError("con valor anterior la variación absoluta va siempre.")
        variacion = float(self.valor) - float(comp.valor_anterior)
        if not _cerca(comp.variacion_absoluta, variacion):
            raise ValueError(
                f"«variacion_absoluta» no cuadra: valor menos valor anterior es {variacion}."
            )
        if comp.valor_anterior <= 0:
            if comp.variacion_porcentual is not None:
                raise ValueError(
                    "con valor anterior cero o negativo la variación "
                    "porcentual debe ser null: el % engañaría."
                )
        else:
            porcentual = 100.0 * variacion / float(comp.valor_anterior)
            if comp.variacion_porcentual is None or not _cerca(
                comp.variacion_porcentual, porcentual
            ):
                raise ValueError(f"«variacion_porcentual» no cuadra: debe ser {porcentual}.")
        formateada = formatear_variacion_indicador(
            comp.variacion_absoluta,
            self.formato,
            self.moneda,
            self.decimales,
        )
        if comp.variacion_formateada != formateada:
            raise ValueError(f"«variacion_formateada» debe ser «{formateada}».")
        return self


# ---------------------------------------------------------------------------
# Tabla y gráfico
# ---------------------------------------------------------------------------


# Tipo cerrado de columna: el mismo catálogo que el resto de la
# casa (tipos.TIPOS); un test lo cruza para que no se desvíen.
TipoColumna = Literal[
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
]


class ColumnaTabla(_Modelo):
    nombre: Texto
    tipo: TipoColumna


def _celda_valida(valor: Any) -> Any:
    if valor is None or isinstance(valor, bool | str):
        return valor
    return _numero_finito(valor)


Celda = Annotated[Any, BeforeValidator(_celda_valida)]


def _celda_contra_tipo(valor: Any, columna: ColumnaTabla, indice: int) -> None:
    """Contrasta una celda contra el tipo declarado de su columna.

    El contraste es el de la casa (``tipos.encaja``): el valor en
    bruto que encaja en su tipo vale tal cual («1.250,50» en una
    columna de número, «12/11/2026» en una de fecha, «sí» en una de
    sí o no), el vacío encaja siempre y una columna de texto exige
    texto (un 42 en una columna de texto no es texto). Lo que no
    encaja hace la pieza mal formada: no se pinta como si encajara.
    """
    _celda_valida(valor)
    if valor is None:
        return
    if columna.tipo == "texto":
        encaja = isinstance(valor, str)
    else:
        encaja = _celda_encaja_en_tipo(valor, columna.tipo)
    if not encaja:
        raise ValueError(
            f"la celda de la fila {indice} en «{columna.nombre}» no encaja "
            f"en el tipo declarado de su columna "
            f"({_nombre_visible_tipo(columna.tipo)}): {valor!r}."
        )


def _validar_columnas_filas(columnas: list[ColumnaTabla], filas: list[dict[str, Any]]) -> None:
    if not columnas:
        raise ValueError("la tabla debe llevar al menos una columna.")
    nombres = [columna.nombre for columna in columnas]
    if len(set(nombres)) != len(nombres):
        raise ValueError(f"columnas repetidas en la tabla: {nombres}.")
    esperadas = set(nombres)
    for indice, fila in enumerate(filas):
        if set(fila) != esperadas:
            raise ValueError(
                f"la fila {indice} no trae exactamente las columnas de la tabla "
                f"(esperadas {sorted(esperadas)}, recibidas {sorted(fila)})."
            )
        for columna in columnas:
            _celda_contra_tipo(fila[columna.nombre], columna, indice)


class TablaExacta(_Modelo):
    """Tabla exacta detrás de un gráfico: las cifras dibujadas."""

    columnas: list[ColumnaTabla]
    filas: list[dict[str, Any]]

    @model_validator(mode="after")
    def _coherente(self) -> "TablaExacta":
        _validar_columnas_filas(self.columnas, self.filas)
        return self


class DatosTabla(_DatosBanco):
    columnas: list[ColumnaTabla]
    filas: list[dict[str, Any]]

    @model_validator(mode="after")
    def _coherente(self) -> "DatosTabla":
        _validar_columnas_filas(self.columnas, self.filas)
        return self


class PuntoGrafico(_Modelo):
    x: Numero | Texto
    # y puede ser texto (mapa de calor: la categoría del grupo) o
    # null (hueco en la serie); los demás datos del punto (desde,
    # hasta, porcentaje, grupo…) van en «extras», no sueltos.
    y: Numero | Texto | None
    serie: Texto | None
    extras: JsonObjeto


# Subtipo cerrado de gráfico: el catálogo del bloque 4 y no otro
# (fuera tarta con muchas porciones, 3D y doble eje, porque engañan
# más que informan). Un test lo cruza con TIPOS_GRAFICO.
TipoGrafico = Literal[
    "linea",
    "barras",
    "barras_apiladas",
    "anillo",
    "dispersion",
    "mapa",
    "mapa_calor",
]


class DatosGrafico(_DatosBanco):
    tipo_grafico: TipoGrafico
    columna_x: Texto | None
    columna_y: Texto | None
    columna_grupo: Texto | None
    puntos: list[PuntoGrafico] = Field(min_length=1)
    # Lo propio de cada tipo de gráfico del banco (banda, recta,
    # cajas, porciones, celdas…), tal cual y validado como JSON.
    extras: JsonObjeto
    tabla_exacta: TablaExacta | None

    @model_validator(mode="after")
    def _anillo_de_dos_a_seis(self) -> "DatosGrafico":
        if self.tipo_grafico != "anillo":
            return self
        categorias = {(type(punto.x).__name__, punto.x) for punto in self.puntos}
        if not 2 <= len(categorias) <= 6:
            raise ValueError(
                "un anillo solo vale con dos a seis categorías "
                f"(esta pieza trae {len(categorias)}); con más, barras."
            )
        total = 0.0
        for punto in self.puntos:
            if isinstance(punto.y, bool) or not isinstance(punto.y, int | float):
                raise ValueError("cada porción del anillo lleva un número en «y».")
            if punto.y < 0:
                raise ValueError("una porción del anillo no puede ser negativa.")
            total += float(punto.y)
        if total <= 0:
            raise ValueError("las porciones del anillo deben sumar más que cero.")
        return self


# ---------------------------------------------------------------------------
# Texto (y pieza aviso), alerta y filtro
# ---------------------------------------------------------------------------


class DatosTexto(_DatosBanco):
    texto: TextoLargo
    aviso: bool
    # Clave del motivo cuando es aviso: espera_r, error, no_encaja,
    # pieza_mal_formada, sin_datos, id_duplicado…
    motivo: str | None = Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=60)
    nivel: Literal["ambar", "rojo"] | None

    @model_validator(mode="after")
    def _coherente(self) -> "DatosTexto":
        if self.aviso and (self.motivo is None or self.nivel is None):
            raise ValueError("una pieza aviso lleva «motivo» y «nivel».")
        if not self.aviso and (self.motivo is not None or self.nivel is not None):
            raise ValueError("«motivo» y «nivel» solo valen en una pieza aviso.")
        return self


class UmbralAlerta(_Modelo):
    valor: Numero
    comparador: Literal["mayor", "mayor_igual", "menor", "menor_igual", "igual", "distinto"]
    descripcion: Texto | None


def _umbral_cruzado(valor: int | float, umbral: UmbralAlerta) -> bool:
    comparaciones = {
        "mayor": valor > umbral.valor,
        "mayor_igual": valor >= umbral.valor,
        "menor": valor < umbral.valor,
        "menor_igual": valor <= umbral.valor,
        "igual": valor == umbral.valor,
        "distinto": valor != umbral.valor,
    }
    return comparaciones[umbral.comparador]


class DatosAlerta(_DatosBase):
    nivel: Literal["verde", "ambar", "rojo"]
    mensaje: TextoLargo
    detalle: TextoLargo | None
    valor: Numero | None
    umbral: UmbralAlerta | None

    @model_validator(mode="after")
    def _coherente(self) -> "DatosAlerta":
        if self.valor is not None and self.umbral is not None:
            cruzado = _umbral_cruzado(self.valor, self.umbral)
            if cruzado and self.nivel == "verde":
                raise ValueError("el valor cruza el umbral: el nivel no puede ser verde.")
            if not cruzado and self.nivel != "verde":
                raise ValueError("el valor no cruza el umbral: el nivel debe ser verde.")
        return self


class OpcionFiltro(_Modelo):
    valor: str | int
    etiqueta: Texto

    @model_validator(mode="after")
    def _valor_no_vacio(self) -> "OpcionFiltro":
        if isinstance(self.valor, str):
            _texto_no_vacio(self.valor)
        return self


class LimitesFiltro(_Modelo):
    minimo: Numero
    maximo: Numero
    paso: Numero | None

    @model_validator(mode="after")
    def _coherente(self) -> "LimitesFiltro":
        # Mínimo = máximo es la medida constante, declarada en el
        # filtro («constante»): presente y explicada, no desaparece.
        if self.minimo > self.maximo:
            raise ValueError("en un rango el mínimo no puede pasar del máximo.")
        if self.paso is not None and not self.paso > 0:
            raise ValueError("el paso de un rango debe ser mayor que cero.")
        return self


class SeleccionRango(_Modelo):
    # Un solo lado vale («desde 100» sin tope, o «hasta 200»):
    # obligar a teclear los dos perdía el valor ya puesto
    # (QA 0.11.67, F2-3). Al menos un lado, y desde <= hasta.
    desde: Numero | None = None
    hasta: Numero | None = None

    @model_validator(mode="after")
    def _coherente(self) -> "SeleccionRango":
        if self.desde is None and self.hasta is None:
            raise ValueError("en la selección de rango pon «desde», «hasta» o los dos.")
        if self.desde is not None and self.hasta is not None and self.desde > self.hasta:
            raise ValueError("en la selección de rango «desde» no puede pasar de «hasta».")
        return self


class DatosFiltro(_DatosBase):
    tipo_filtro: Literal["periodo", "categoria", "rango"]
    opciones: list[OpcionFiltro] = Field(max_length=1_000)
    # periodo: un valor de las opciones o null (sin filtrar);
    # categoria: lista de valores de las opciones o null (todas);
    # rango: {desde, hasta} (un lado puede faltar) o null.
    seleccion: str | int | list[str | int] | SeleccionRango | None
    limites: LimitesFiltro | None
    # Rango de una medida constante (mínimo = máximo): se enseña
    # explicado en vez de desaparecer sin decir por qué.
    constante: bool = False
    # Periodo con el que nació el panel («ultimo» o «todo» en
    # pocas): para anunciar solo lo cambiado por la persona (T4).
    seleccion_inicial: str | None = None
    afectadas: list[Identificador] = Field(max_length=1_000)

    @model_validator(mode="after")
    def _coherente(self) -> "DatosFiltro":
        if len(set(self.afectadas)) != len(self.afectadas):
            raise ValueError("«afectadas» lleva identificadores repetidos.")
        valores = [opcion.valor for opcion in self.opciones]
        claves = [(type(v).__name__, v) for v in valores]
        if len(set(claves)) != len(claves):
            raise ValueError("las opciones del filtro llevan valores repetidos.")
        if self.tipo_filtro == "rango":
            if self.limites is None:
                raise ValueError("un filtro de rango lleva «limites» (mínimo y máximo).")
            if (self.limites.minimo == self.limites.maximo) != self.constante:
                raise ValueError(
                    "«constante» declara un rango con mínimo igual al máximo, y solo eso."
                )
            if self.opciones:
                raise ValueError("un filtro de rango no lleva opciones: lleva límites.")
            # Los límites son el mínimo/máximo de los datos de hoy,
            # informativos: teclear 0..1.000 sobre datos de 50..450
            # es legítimo y no se rechaza perdiendo el valor (F2-3).
            if self.seleccion is not None and not isinstance(
                self.seleccion, SeleccionRango
            ):
                raise ValueError("la selección de un rango es {desde, hasta} o null.")
            return self
        if self.limites is not None:
            raise ValueError("«limites» solo vale en un filtro de rango.")
        if not self.opciones:
            raise ValueError(f"un filtro de {self.tipo_filtro} lleva opciones.")
        if self.seleccion_inicial is not None and (
            self.tipo_filtro != "periodo"
            or self.seleccion_inicial not in valores
        ):
            raise ValueError(
                "«seleccion_inicial» solo vale en un filtro de periodo "
                "y debe ser una de sus opciones."
            )
        if self.tipo_filtro == "periodo":
            if any(not isinstance(v, str) for v in valores):
                raise ValueError("las opciones de un periodo son texto (p. ej. «2026-01»).")
            if self.seleccion is not None and (
                not isinstance(self.seleccion, str) or self.seleccion not in valores
            ):
                raise ValueError("la selección de periodo debe ser una de las opciones o null.")
        else:  # categoria
            if self.seleccion is not None:
                if not isinstance(self.seleccion, list) or not self.seleccion:
                    raise ValueError(
                        "la selección de categoría es una lista de opciones, "
                        "o null para todas (la lista vacía no vale)."
                    )
                claves_seleccion = [(type(v).__name__, v) for v in self.seleccion]
                if len(set(claves_seleccion)) != len(claves_seleccion):
                    raise ValueError("la selección de categoría lleva valores repetidos.")
                if any(clave not in claves for clave in claves_seleccion):
                    raise ValueError("la selección de categoría sale de las opciones.")
        return self


# ---------------------------------------------------------------------------
# Pieza completa
# ---------------------------------------------------------------------------


def _version_valida(valor: Any) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ValueError("debe ser el entero 1 (la versión del contrato)")
    return valor


class _PiezaBase(_Modelo):
    version: Annotated[Literal[1], BeforeValidator(_version_valida)]
    id: Identificador
    titulo: Texto
    posicion: Posicion
    opciones: JsonObjeto


class PiezaIndicador(_PiezaBase):
    tipo: Literal["indicador"]
    datos: DatosIndicador

    @model_validator(mode="after")
    def _ocultar_comparacion_es_booleano(self) -> "PiezaIndicador":
        # La comparación va siempre en los datos; ocultarla al pintar
        # es esta opción, y solo vale verdadero o falso.
        if "ocultar_comparacion" in self.opciones and not isinstance(
            self.opciones["ocultar_comparacion"], bool
        ):
            raise ValueError("«opciones.ocultar_comparacion» debe ser verdadero o falso.")
        return self


class PiezaGrafico(_PiezaBase):
    tipo: Literal["grafico"]
    datos: DatosGrafico


class PiezaTabla(_PiezaBase):
    tipo: Literal["tabla"]
    datos: DatosTabla


class PiezaTexto(_PiezaBase):
    tipo: Literal["texto"]
    datos: DatosTexto


class PiezaAlerta(_PiezaBase):
    tipo: Literal["alerta"]
    datos: DatosAlerta


class PiezaFiltro(_PiezaBase):
    tipo: Literal["filtro"]
    datos: DatosFiltro

    @model_validator(mode="after")
    def _no_se_afecta_a_si_mismo(self) -> "PiezaFiltro":
        if self.id in self.datos.afectadas:
            raise ValueError("un filtro no puede estar entre sus propias afectadas.")
        return self


PiezaContrato = Annotated[
    PiezaIndicador | PiezaGrafico | PiezaTabla | PiezaTexto | PiezaAlerta | PiezaFiltro,
    Field(discriminator="tipo"),
]
_ADAPTADOR_PIEZA = TypeAdapter(PiezaContrato)


_TRADUCCIONES_ERROR = (
    ("Field required", "falta este campo"),
    ("Extra inputs are not permitted", "esta clave no va en el contrato"),
    ("Input should be 1", "debe ser 1 (la versión del contrato)"),
    ("Input should be a valid integer", "debe ser un entero"),
    ("Input should be a valid string", "debe ser texto"),
    ("Input should be a valid boolean", "debe ser verdadero o falso"),
    ("Input should be a valid list", "debe ser una lista"),
    ("Input should be a valid dictionary", "debe ser un objeto"),
    ("Input should be a valid number", "debe ser un número"),
    ("String should have at most", "el texto es demasiado largo (máximo"),
    ("String should have at least", "el texto es demasiado corto (mínimo"),
    ("List should have at least", "la lista es demasiado corta (mínimo"),
    ("List should have at most", "la lista es demasiado larga (máximo"),
    ("Input should be greater than or equal to", "debe ser mayor o igual que"),
    ("Input should be greater than", "debe ser mayor que"),
    ("Input should be less than or equal to", "debe ser menor o igual que"),
    ("Input should be less than", "debe ser menor que"),
    ("Value error, ", ""),
)


def _mensaje_error(error: ValidationError) -> str:
    partes = []
    for detalle in error.errors()[:8]:
        loc = detalle["loc"]
        if loc and loc[0] in TIPOS_PIEZA:
            loc = loc[1:]
        ruta = ".".join(str(trozo) for trozo in loc) or "pieza"
        mensaje = detalle["msg"]
        if "discriminator 'tipo'" in mensaje or "expected tags" in mensaje:
            mensaje = "«tipo» debe ser indicador, grafico, tabla, texto, alerta o filtro"
        else:
            for ingles, espanol in _TRADUCCIONES_ERROR:
                mensaje = mensaje.replace(ingles, espanol)
            mensaje = mensaje.replace("characters", "caracteres").replace("items", "elementos")
        partes.append(f"{ruta}: {mensaje}")
    return "; ".join(partes)


def validar_pieza(pieza: Any) -> dict[str, Any]:
    """Valida una pieza del contrato y la devuelve como dict JSON.

    Args:
        pieza: dict con la forma del contrato (version, id, tipo,
            titulo, posicion, datos, opciones).

    Returns:
        La pieza validada, con los valores por defecto ya puestos.

    Raises:
        ValueError: en llano, con la ruta de cada campo mal formado.
    """
    if not isinstance(pieza, dict):
        raise ValueError(
            f"una pieza del dashboard es un objeto JSON; se ha recibido {type(pieza).__name__}."
        )
    try:
        validada = _ADAPTADOR_PIEZA.validate_python(pieza)
    except ValidationError as error:
        raise ValueError(f"Pieza de dashboard mal formada: {_mensaje_error(error)}.") from None
    volcada = validada.model_dump(mode="json")
    orden = ("version", "id", "tipo", "titulo", "posicion", "datos", "opciones")
    return {clave: volcada[clave] for clave in orden}


def validar_pieza_json(texto: str) -> dict[str, Any]:
    """Valida una pieza que llega como texto JSON.

    Raises:
        TypeError: si no llega texto.
        ValueError: si el JSON no se entiende o la pieza está mal formada.
    """
    if not isinstance(texto, str):
        raise TypeError(f"«texto» debe ser texto JSON; se ha recibido {type(texto).__name__}.")
    try:
        pieza = json.loads(texto)
    except json.JSONDecodeError as error:
        raise ValueError(f"El JSON de la pieza no se entiende: {error.msg}.") from None
    return validar_pieza(pieza)


def esquema_json_contrato() -> dict[str, Any]:
    """Esquema JSON del contrato v1, para quien pinte el lienzo."""
    return _ADAPTADOR_PIEZA.json_schema()


def _posicion_de(pieza: Any, indice: int) -> dict[str, Any]:
    if isinstance(pieza, dict):
        try:
            return Posicion.model_validate(pieza.get("posicion")).model_dump(mode="json")
        except ValidationError:
            pass
    return {"x": 0, "y": indice * 2, "ancho": 6, "alto": 2}


def pieza_aviso(
    id: str,
    titulo: str,
    texto: str,
    *,
    motivo: str = "sin_datos",
    nivel: str = "ambar",
    posicion: dict[str, Any] | None = None,
    opciones: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Pieza aviso para un hueco: dice en llano por qué no hay datos.

    Es una pieza ``texto`` con ``datos.aviso`` a ``True``; el lienzo
    la pinta en su hueco sin tumbar el resto.
    """
    return validar_pieza(
        {
            "version": VERSION_CONTRATO,
            "id": id,
            "tipo": "texto",
            "titulo": titulo,
            "posicion": posicion or dict(_POSICION_DEFECTO["texto"]),
            "datos": {
                "avisos": [],
                "supuestos": [],
                "resumen": None,
                "cuentas": None,
                "cifra": None,
                "texto": texto,
                "aviso": True,
                "motivo": motivo,
                "nivel": nivel,
            },
            "opciones": opciones or {},
        }
    )


def validar_lote(piezas: Any) -> list[dict[str, Any]]:
    """Valida un lote entero: lo mal formado sale como aviso en su hueco.

    Cada pieza se valida por separado; la que no encaja se sustituye
    por una pieza aviso conservando id, título y posición cuando se
    pueden leer (si no, id ``pieza-N`` y un hueco por orden). Un id
    repetido deja la primera y convierte las siguientes en aviso con
    id propio. Nada de lo que traiga una pieza tumba el lote.

    Args:
        piezas: lista de dicts con la forma del contrato.

    Returns:
        Lista de piezas validadas, en el mismo orden y número.

    Raises:
        TypeError: si el lote no es una lista.
    """
    if not isinstance(piezas, list):
        raise TypeError(f"«piezas» debe ser una lista; se ha recibido {type(piezas).__name__}.")
    salida: list[dict[str, Any]] = []
    vistos: set[str] = set()
    for indice, pieza in enumerate(piezas):
        try:
            validada = validar_pieza(pieza)
        except Exception as error:  # una pieza corrupta no tumba el lote
            id_crudo = pieza.get("id") if isinstance(pieza, dict) else None
            titulo_crudo = pieza.get("titulo") if isinstance(pieza, dict) else None
            id_aviso = id_crudo if isinstance(id_crudo, str) and id_crudo.strip() else None
            try:
                _id_valido(id_aviso or "")
            except ValueError:
                id_aviso = None
            if id_aviso is None or id_aviso in vistos:
                id_aviso = f"pieza-{indice + 1}"
                while id_aviso in vistos:
                    id_aviso += "-aviso"
            titulo = (
                titulo_crudo
                if isinstance(titulo_crudo, str) and titulo_crudo.strip()
                else "Pieza sin título"
            )
            version = pieza.get("version") if isinstance(pieza, dict) else None
            motivo = (
                "version_no_soportada"
                if isinstance(version, int)
                and not isinstance(version, bool)
                and version != VERSION_CONTRATO
                else "pieza_mal_formada"
            )
            texto = (
                "Esta pieza no se puede enseñar tal cual viene: "
                f"{str(error)[:600]} El resto del dashboard sigue igual."
            )
            validada = pieza_aviso(
                id_aviso,
                titulo[:300],
                texto,
                motivo=motivo,
                nivel="rojo",
                posicion=_posicion_de(pieza, indice),
            )
        if validada["id"] in vistos:
            validada = pieza_aviso(
                f"{validada['id']}:duplicada-{indice + 1}",
                validada["titulo"],
                "Hay otra pieza con el mismo identificador en el dashboard, "
                "así que esta no se enseña dos veces. Revisa de dónde viene; "
                "el resto sigue igual.",
                motivo="id_duplicado",
                nivel="rojo",
                posicion=validada["posicion"],
            )
        vistos.add(validada["id"])
        salida.append(validada)
    # Un filtro que promete recalcular piezas que no están en el lote
    # no se pinta como si funcionara: aviso en su hueco, resto igual.
    ids_lote = {pieza["id"] for pieza in salida}
    for indice, pieza in enumerate(salida):
        if pieza["tipo"] != "filtro":
            continue
        faltan = [afectada for afectada in pieza["datos"]["afectadas"] if afectada not in ids_lote]
        if faltan:
            salida[indice] = pieza_aviso(
                pieza["id"],
                pieza["titulo"],
                "Este filtro dice recalcular piezas que no están en el "
                f"dashboard ({', '.join(faltan)}), así que no se enseña "
                "como si funcionara. Revisa a qué piezas afecta; el "
                "resto sigue igual.",
                motivo="afectada_inexistente",
                nivel="rojo",
                posicion=pieza["posicion"],
                opciones=pieza["opciones"],
            )
    return salida


def lote_a_json(piezas: list[dict[str, Any]]) -> str:
    """Lote validado como texto JSON (sin NaN ni infinitos)."""
    return json.dumps(validar_lote(piezas), ensure_ascii=False, allow_nan=False)


# ---------------------------------------------------------------------------
# Productores nuevos en Python: indicador, alerta y filtro
# ---------------------------------------------------------------------------


def _pieza(tipo: str, id: str, titulo: str, datos: dict, posicion: Any, opciones: Any) -> dict:
    return validar_pieza(
        {
            "version": VERSION_CONTRATO,
            "id": id,
            "tipo": tipo,
            "titulo": titulo,
            "posicion": posicion or dict(_POSICION_DEFECTO[tipo]),
            "datos": datos,
            "opciones": opciones or {},
        }
    )


def producir_indicador(
    id: str,
    titulo: str,
    valor: int | float,
    *,
    formato: str = "numero",
    moneda: str | None = None,
    decimales: int | None = None,
    etiqueta: str | None = None,
    valor_anterior: int | float | None,
    etiqueta_comparacion: str | None = None,
    ocultar_comparacion: bool = False,
    umbral_ambar: int | float | None = None,
    umbral_rojo: int | float | None = None,
    direccion_semaforo: str = "mayor_mejor",
    posicion: dict[str, Any] | None = None,
    opciones: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Indicador con comparación y semáforo calculados, no escritos a mano.

    Args:
        id: identificador único de la pieza en el dashboard.
        titulo: título visible.
        valor: cifra actual; en porcentaje, puntos porcentuales.
        formato: ``moneda``, ``numero`` o ``porcentaje``.
        moneda: código de 3 letras con formato moneda (defecto EUR).
        decimales: decimales a enseñar; por defecto 2 (1 en porcentaje).
        etiqueta: qué mide el valor, si el título no basta.
        valor_anterior: cifra con la que comparar (periodo anterior
            u objetivo); ``None`` solo cuando no hay anterior, y
            entonces ``etiqueta_comparacion`` declara por qué.
        etiqueta_comparacion: contra qué se compara, en llano.
        ocultar_comparacion: la comparación sigue en los datos pero
            el lienzo no la pinta (``opciones.ocultar_comparacion``).
        umbral_ambar: frontera entre verde y ámbar del semáforo.
        umbral_rojo: frontera entre ámbar y rojo; van los dos o ninguno.
        direccion_semaforo: ``mayor_mejor`` o ``menor_mejor``.
        posicion: hueco en la rejilla; por defecto 3x2 en el origen.
        opciones: opciones del lienzo, JSON.

    Returns:
        Pieza indicador validada del contrato.

    Raises:
        TypeError: si el valor no es un número.
        ValueError: si formato, moneda, decimales o umbrales no valen.
    """
    if valor_anterior is None and not etiqueta_comparacion:
        raise ValueError(
            "sin «valor_anterior» la comparación debe declarar por qué en "
            "«etiqueta_comparacion» (p. ej. «sin periodo anterior con el "
            "que comparar»): no se inventa un anterior."
        )
    if not isinstance(ocultar_comparacion, bool):
        raise ValueError("«ocultar_comparacion» debe ser verdadero o falso.")
    if formato == "moneda" and moneda is None:
        moneda = "EUR"
    if decimales is None:
        decimales = 1 if formato == "porcentaje" else 2
    datos: dict[str, Any] = {
        "avisos": [],
        "supuestos": [],
        "resumen": None,
        "cuentas": None,
        "cifra": None,
        "valor": valor,
        "valor_formateado": formatear_valor_indicador(valor, formato, moneda, decimales),
        "etiqueta": etiqueta,
        "formato": formato,
        "moneda": moneda,
        "decimales": decimales,
        "comparacion": None,
        "semaforo": None,
    }
    if valor_anterior is None:
        datos["comparacion"] = {
            "valor_anterior": None,
            "etiqueta": etiqueta_comparacion,
            "variacion_absoluta": None,
            "variacion_porcentual": None,
            "variacion_formateada": None,
        }
    else:
        _numero_finito(valor_anterior)
        variacion = float(valor) - float(valor_anterior)
        datos["comparacion"] = {
            "valor_anterior": valor_anterior,
            "etiqueta": etiqueta_comparacion,
            "variacion_absoluta": variacion,
            # Solo con anterior positivo: desde cero o un negativo
            # el % engaña; la variación absoluta dice la verdad.
            "variacion_porcentual": (
                None if valor_anterior <= 0 else 100.0 * variacion / float(valor_anterior)
            ),
            "variacion_formateada": formatear_variacion_indicador(
                variacion, formato, moneda, decimales
            ),
        }
    if (umbral_ambar is None) != (umbral_rojo is None):
        raise ValueError("el semáforo lleva umbral ámbar y rojo, o ninguno.")
    if umbral_ambar is not None and umbral_rojo is not None:
        _numero_finito(umbral_ambar)
        _numero_finito(umbral_rojo)
        datos["semaforo"] = {
            "nivel": _nivel_semaforo(valor, umbral_ambar, umbral_rojo, direccion_semaforo),
            "umbral_ambar": umbral_ambar,
            "umbral_rojo": umbral_rojo,
            "direccion": direccion_semaforo,
        }
    opciones_finales = dict(opciones or {})
    if ocultar_comparacion:
        opciones_finales["ocultar_comparacion"] = True
    return _pieza("indicador", id, titulo, datos, posicion, opciones_finales)


def producir_alerta(
    id: str,
    titulo: str,
    nivel: str,
    mensaje: str,
    *,
    detalle: str | None = None,
    valor: int | float | None = None,
    umbral: int | float | None = None,
    comparador_umbral: str = "mayor_igual",
    descripcion_umbral: str | None = None,
    posicion: dict[str, Any] | None = None,
    opciones: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Alerta de negocio: nivel verde/ámbar/rojo, mensaje y umbral.

    Si van ``valor`` y ``umbral``, el nivel debe cuadrar con si el
    valor cruza el umbral (cruzado: ámbar o rojo; sin cruzar: verde);
    la gravedad entre ámbar y rojo la decide quien produce.
    """
    datos: dict[str, Any] = {
        "avisos": [],
        "nivel": nivel,
        "mensaje": mensaje,
        "detalle": detalle,
        "valor": valor,
        "umbral": None,
    }
    if umbral is not None:
        _numero_finito(umbral)
        datos["umbral"] = {
            "valor": umbral,
            "comparador": comparador_umbral,
            "descripcion": descripcion_umbral,
        }
    elif descripcion_umbral is not None:
        raise ValueError("«descripcion_umbral» sin «umbral» no describe nada.")
    if valor is not None:
        _numero_finito(valor)
    return _pieza("alerta", id, titulo, datos, posicion, opciones)


def producir_filtro(
    id: str,
    titulo: str,
    tipo_filtro: str,
    opciones_filtro: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    *,
    seleccion: Any = None,
    minimo: int | float | None = None,
    maximo: int | float | None = None,
    paso: int | float | None = None,
    afectadas: list[str] | tuple[str, ...] = (),
    posicion: dict[str, Any] | None = None,
    opciones: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Filtro de periodo, categoría o rango, con sus piezas afectadas.

    - ``periodo``: opciones ``{valor: "2026-01", etiqueta: "enero"}``;
      selección un valor o ``None`` (sin filtrar).
    - ``categoria``: opciones de texto o entero; selección lista de
      valores o ``None`` (todas). La lista vacía no vale.
    - ``rango``: sin opciones; ``minimo``/``maximo`` (y ``paso``
      opcional) y selección ``{desde, hasta}`` o ``None``.

    ``afectadas`` son los ids de las piezas que este filtro recalcula;
    el filtro no puede afectarse a sí mismo.
    """
    if tipo_filtro not in ("periodo", "categoria", "rango"):
        raise ValueError(f"«tipo_filtro» debe ser periodo, categoria o rango; no «{tipo_filtro}».")
    datos: dict[str, Any] = {
        "avisos": [],
        "tipo_filtro": tipo_filtro,
        "opciones": [dict(opcion) for opcion in opciones_filtro],
        "seleccion": seleccion,
        "limites": None,
        "afectadas": list(afectadas),
    }
    if tipo_filtro == "rango":
        if minimo is None or maximo is None:
            raise ValueError("un filtro de rango lleva «minimo» y «maximo».")
        datos["limites"] = {"minimo": minimo, "maximo": maximo, "paso": paso}
        datos["constante"] = minimo == maximo
    elif minimo is not None or maximo is not None or paso is not None:
        raise ValueError("«minimo»/«maximo»/«paso» solo valen en un filtro de rango.")
    return _pieza("filtro", id, titulo, datos, posicion, opciones)


# Mapeo completo del catálogo del banco (49 piezas) como datos:
# 44 directo + 2 con adaptador + 3 que no encajan hoy = 49.
# Un test lo cruza con el catálogo real para que no se desvíe.
MAPEO_CATALOGO_BANCO: tuple[dict[str, Any], ...] = (
    {
        "pieza": "elegir_tabla",
        "titulo": "Elegir tabla",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "filtrar",
        "titulo": "Filtrar",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "agrupar_resumir",
        "titulo": "Agrupar y resumir",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "descriptivos",
        "titulo": "Descriptivos",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "frecuencias",
        "titulo": "Frecuencias y proporciones",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "palabras_repetidas",
        "titulo": "Palabras más repetidas",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_binomial",
        "titulo": "Frecuencias: proporción contra lo esperado (binomial)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_intervalo_proporcion",
        "titulo": "Frecuencias: intervalo de una proporción",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "comparar_grupos",
        "titulo": "Comparar grupos",
        "clase_resultado": "comparacion",
        "encaje": "adaptador",
        "tipos_contrato": ("tabla", "indicador"),
    },
    {
        "pieza": "variante_anova",
        "titulo": "Comparar grupos: más de dos (ANOVA)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_pareadas",
        "titulo": "Comparar grupos: antes y después (pareadas)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_una_muestra",
        "titulo": "Comparar grupos: contra una referencia",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_tost",
        "titulo": "Comparar grupos: son iguales a efectos prácticos (TOST)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_ancova",
        "titulo": "Comparar grupos: teniendo en cuenta otra columna (ANCOVA)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_manova",
        "titulo": "Comparar grupos: varias medidas a la vez (MANOVA)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_mcnemar",
        "titulo": "Pareadas: antes y después en proporción (McNemar)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_potencia",
        "titulo": "Comparar grupos: cuántos necesito (potencia)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "contingencia",
        "titulo": "Tabla de contingencia",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_ab",
        "titulo": "Contingencia: cuál convierte más (A/B)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "correlacion",
        "titulo": "Correlación",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "regresion",
        "titulo": "Regresión lineal",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "curva_roc",
        "titulo": "Curva ROC y AUC",
        "clase_resultado": "grafico",
        "encaje": "directo",
        "tipos_contrato": ("grafico",),
    },
    {
        "pieza": "mediacion",
        "titulo": "¿Pasa por…? (mediación)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_logistica",
        "titulo": "Regresión: qué hace probable que sí (logística)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_poisson",
        "titulo": "Regresión: conteos y tasas (Poisson)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_moderacion",
        "titulo": "Regresión: depende de… (moderación)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "serie_temporal",
        "titulo": "Serie temporal",
        "clase_resultado": "grafico",
        "encaje": "directo",
        "tipos_contrato": ("grafico",),
    },
    {
        "pieza": "variante_arima",
        "titulo": "Serie temporal: previsión ARIMA",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "grafico_investigacion",
        "titulo": "Gráfico de investigación",
        "clase_resultado": "grafico",
        "encaje": "directo",
        "tipos_contrato": ("grafico",),
    },
    {
        "pieza": "mi_codigo_r",
        "titulo": "Mi código R",
        "clase_resultado": "tabla",
        "encaje": "adaptador",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "comodin_factorial",
        "titulo": "Análisis factorial (comodín)",
        "clase_resultado": "tabla",
        "encaje": "no_encaja",
        "tipos_contrato": (),
    },
    {
        "pieza": "comodin_bayes",
        "titulo": "Factor de Bayes (comodín)",
        "clase_resultado": "tabla",
        "encaje": "no_encaja",
        "tipos_contrato": (),
    },
    {
        "pieza": "comodin_mapa",
        "titulo": "Mapa por zona (comodín)",
        "clase_resultado": "tabla",
        "encaje": "no_encaja",
        "tipos_contrato": (),
    },
    {
        "pieza": "grafico",
        "titulo": "Gráfico",
        "clase_resultado": "grafico",
        "encaje": "directo",
        "tipos_contrato": ("grafico",),
    },
    {
        "pieza": "texto_huecos",
        "titulo": "Texto con huecos",
        "clase_resultado": "texto",
        "encaje": "directo",
        "tipos_contrato": ("texto",),
    },
    {
        "pieza": "mixtos",
        "titulo": "Grupos dentro de grupos (mixtos)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "clustering",
        "titulo": "Segmentos parecidos (clustering)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "arbol_decision",
        "titulo": "Árbol de decisión",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_random_forest",
        "titulo": "Predecir: bosque aleatorio (random forest)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "pca",
        "titulo": "Resumir muchas columnas (PCA)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "mide_bien",
        "titulo": "¿Mide bien? (fiabilidad)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_icc",
        "titulo": "¿Mide bien?: acuerdo entre mediciones (ICC)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "variante_bland_altman",
        "titulo": "¿Mide bien?: concuerdan dos métodos (Bland-Altman)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "supervivencia",
        "titulo": "Cuánto dura hasta que… (supervivencia)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "control_proceso",
        "titulo": "Control de proceso",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "benford",
        "titulo": "Dígitos de importes (Benford)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "muestra_auditoria",
        "titulo": "Muestra de auditoría",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "meta_analisis",
        "titulo": "Juntar estudios (meta-análisis)",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
    {
        "pieza": "red_relaciones",
        "titulo": "Red de relaciones",
        "clase_resultado": "tabla",
        "encaje": "directo",
        "tipos_contrato": ("tabla",),
    },
)


_POR_PIEZA_BANCO = {entrada["pieza"]: entrada for entrada in MAPEO_CATALOGO_BANCO}


def mapeo_pieza_banco(tipo_pieza: str) -> dict[str, Any] | None:
    """Entrada del mapeo de una pieza del banco, o ``None`` si no está."""
    entrada = _POR_PIEZA_BANCO.get(tipo_pieza)
    return dict(entrada) if entrada is not None else None


def cuentas_mapeo_banco() -> dict[str, Any]:
    """Cuentas del mapeo: total = directo + adaptador + no encaja."""
    cuentas: dict[str, Any] = {
        "total": len(MAPEO_CATALOGO_BANCO),
        "directo": 0,
        "adaptador": 0,
        "no_encaja": 0,
        "directo_por_tipo": {"tabla": 0, "grafico": 0, "texto": 0},
    }
    for entrada in MAPEO_CATALOGO_BANCO:
        cuentas[entrada["encaje"]] += 1
        if entrada["encaje"] == "directo":
            cuentas["directo_por_tipo"][entrada["tipos_contrato"][0]] += 1
    return cuentas


class _AvisoAdaptador(Exception):
    """El resultado no da una pieza presentable: aviso en su hueco."""

    def __init__(self, motivo: str, texto: str, nivel: str = "ambar") -> None:
        super().__init__(texto)
        self.motivo = motivo
        self.texto = texto
        self.nivel = nivel


def _escalar_json(valor: Any) -> Any:
    """Escalar del banco a JSON: Decimal a número, fecha a texto ISO."""
    if valor is None or isinstance(valor, bool | str):
        return valor
    if isinstance(valor, Decimal):
        if not valor.is_finite():
            raise _AvisoAdaptador(
                "resultado_mal_formado", "El resultado trae un número no finito y no se enseña."
            )
        return int(valor) if valor == valor.to_integral_value() else float(valor)
    if isinstance(valor, datetime | date):
        return valor.isoformat()
    return _numero_finito(valor)


def _json_de_banco(valor: Any, profundidad: int = 0) -> Any:
    if profundidad > 20:
        raise _AvisoAdaptador(
            "resultado_mal_formado", "El resultado viene demasiado anidado y no se enseña."
        )
    if isinstance(valor, list | tuple):
        return [_json_de_banco(elemento, profundidad + 1) for elemento in valor]
    if isinstance(valor, dict):
        salida = {}
        for clave, elemento in valor.items():
            if not isinstance(clave, str) or not clave:
                raise _AvisoAdaptador(
                    "resultado_mal_formado",
                    "El resultado trae claves que no son texto y no se enseña.",
                )
            salida[clave] = _json_de_banco(elemento, profundidad + 1)
        return salida
    try:
        return _escalar_json(valor)
    except _AvisoAdaptador:
        raise
    except ValueError:
        raise _AvisoAdaptador(
            "resultado_mal_formado",
            f"El resultado trae un valor que no encaja en el dashboard "
            f"({type(valor).__name__}) y no se enseña tal cual.",
        ) from None


def _textos_de(resultado: dict, clave: str) -> list[str]:
    valor = resultado.get(clave)
    if valor is None:
        return []
    if not isinstance(valor, list) or any(not isinstance(t, str) for t in valor):
        raise _AvisoAdaptador(
            "resultado_mal_formado", f"Los «{clave}» del resultado no son una lista de textos."
        )
    return [t for t in valor if t.strip()]


def _cuentas_de(resultado: dict) -> dict[str, Any] | None:
    cuentas: dict[str, Any] = {}
    for clave in ("filas_entrada", "filas_salida", "filas_usadas", "ausentes"):
        valor = resultado.get(clave)
        if valor is None:
            cuentas[clave] = None
        elif isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
            raise _AvisoAdaptador(
                "resultado_mal_formado",
                f"La cuenta «{clave}» del resultado no es un entero válido.",
            )
        else:
            cuentas[clave] = valor
    return cuentas if any(v is not None for v in cuentas.values()) else None


def _cifra_de(resultado: dict, avisos: list[str]) -> dict[str, Any] | None:
    cifra = resultado.get("cifra")
    if cifra is None:
        return None
    if not isinstance(cifra, dict):
        raise _AvisoAdaptador(
            "resultado_mal_formado", "La cifra del resultado no es un objeto de valores."
        )
    salida: dict[str, Any] = {}
    for clave, valor in cifra.items():
        if not isinstance(clave, str) or not clave:
            raise _AvisoAdaptador(
                "resultado_mal_formado", "La cifra del resultado trae claves que no son texto."
            )
        if isinstance(valor, float) and not math.isfinite(valor):
            salida[clave] = None
            avisos.append(
                f"La cifra «{clave}» no salió finita y se enseña vacía, no como un número."
            )
        elif valor is None or isinstance(valor, bool | str):
            salida[clave] = valor
        else:
            try:
                salida[clave] = _escalar_json(valor)
            except (ValueError, _AvisoAdaptador):
                raise _AvisoAdaptador(
                    "resultado_mal_formado",
                    f"La cifra «{clave}» no es un valor suelto y no se enseña tal cual.",
                ) from None
    return salida or None


def _procedencia(resultado: dict) -> dict[str, Any]:
    avisos = _textos_de(resultado, "avisos")
    resumen = resultado.get("resumen")
    if resumen is not None and not isinstance(resumen, str):
        raise _AvisoAdaptador("resultado_mal_formado", "El resumen del resultado no es texto.")
    return {
        "avisos": avisos,
        "supuestos": _textos_de(resultado, "supuestos"),
        "resumen": resumen if resumen and resumen.strip() else None,
        "cuentas": _cuentas_de(resultado),
        "cifra": _cifra_de(resultado, avisos),
    }


def _tabla_de(resultado: dict, *, exigir_filas: bool) -> dict[str, Any]:
    tabla = resultado.get("tabla")
    if not isinstance(tabla, dict):
        raise _AvisoAdaptador(
            "sin_datos", "Esta pieza todavía no tiene tabla que enseñar en el dashboard."
        )
    columnas = tabla.get("columnas")
    filas = tabla.get("filas")
    if not isinstance(columnas, list) or not columnas:
        raise _AvisoAdaptador(
            "resultado_mal_formado", "La tabla del resultado no trae columnas válidas."
        )
    columnas_json = []
    for columna in columnas:
        if (
            not isinstance(columna, dict)
            or not isinstance(columna.get("nombre"), str)
            or not columna["nombre"].strip()
            or not isinstance(columna.get("tipo"), str)
            or not columna["tipo"].strip()
        ):
            raise _AvisoAdaptador(
                "resultado_mal_formado",
                "Una columna de la tabla del resultado no trae nombre y tipo válidos.",
            )
        columnas_json.append({"nombre": columna["nombre"], "tipo": columna["tipo"]})
    if not isinstance(filas, list):
        raise _AvisoAdaptador(
            "resultado_mal_formado", "Las filas de la tabla del resultado no son una lista."
        )
    if exigir_filas and not filas:
        raise _AvisoAdaptador(
            "sin_datos",
            "Esta tabla no tiene filas, así que no aporta nada en el dashboard. "
            "Revisa la salida o el filtro antes de enseñarla.",
        )
    nombres = {columna["nombre"] for columna in columnas_json}
    filas_json = []
    for fila in filas:
        if not isinstance(fila, dict) or set(fila) != nombres:
            raise _AvisoAdaptador(
                "resultado_mal_formado",
                "Una fila de la tabla no trae exactamente las columnas declaradas.",
            )
        filas_json.append({clave: _json_de_banco(valor) for clave, valor in fila.items()})
    return {"columnas": columnas_json, "filas": filas_json}


# Tipos de gráfico del banco -> subtipo del catálogo cerrado que
# responde a la misma pregunta con los mismos puntos. La tarta y la
# rosquilla se resuelven según las porciones (anillo de dos a seis,
# barras con más) y la pirámide pasa a barras con el valor real de
# cada grupo (su «y» lleva signo solo para dibujar a la izquierda).
# Lo que no está aquí ni en el catálogo (3D, doble eje, inventado)
# no se pinta: aviso en su hueco.
_TIPO_GRAFICO_BANCO_A_CONTRATO = {
    "linea": "linea",
    "barras": "barras",
    "barras_apiladas": "barras_apiladas",
    "anillo": "anillo",
    "dispersion": "dispersion",
    "mapa": "mapa",
    "mapa_calor": "mapa_calor",
    "barras_horizontales": "barras",
    "barras_agrupadas": "barras",
    "area": "linea",
    "embudo": "barras",
    "cascada": "barras",
    "piramide": "barras",
    "residuos": "dispersion",
    "dispersion_recta": "dispersion",
    "histograma": "barras",
    "densidad": "linea",
    "curva_roc": "linea",
    "serie_prevision": "linea",
    # La mediana por grupo como barras; la caja/violín completa
    # queda en los extras y en la tabla exacta.
    "caja_grupo": "barras",
    "violin": "barras",
}


def _grafico_de(resultado: dict) -> dict[str, Any]:
    grafico = resultado.get("grafico")
    if not isinstance(grafico, dict):
        raise _AvisoAdaptador(
            "sin_datos", "Esta pieza todavía no tiene gráfico que enseñar en el dashboard."
        )
    tipo = grafico.get("tipo")
    puntos = grafico.get("puntos")
    if not isinstance(tipo, str) or not tipo.strip():
        raise _AvisoAdaptador(
            "resultado_mal_formado", "El gráfico del resultado no dice de qué tipo es."
        )
    if not isinstance(puntos, list) or not puntos:
        raise _AvisoAdaptador(
            "sin_datos",
            "Este gráfico no tiene puntos que dibujar, así que no aporta nada "
            "en el dashboard. Revisa las columnas o la tabla que le llega.",
        )
    puntos_json = []
    for punto in puntos:
        if not isinstance(punto, dict) or "x" not in punto or "y" not in punto:
            raise _AvisoAdaptador(
                "resultado_mal_formado", "Un punto del gráfico no trae su x y su y."
            )
        extras = {
            clave: _json_de_banco(valor)
            for clave, valor in punto.items()
            if clave not in ("x", "y", "serie")
        }
        serie = punto.get("serie")
        if serie is not None and not isinstance(serie, str):
            raise _AvisoAdaptador(
                "resultado_mal_formado", "La serie de un punto del gráfico no es texto."
            )
        puntos_json.append(
            {
                "x": _json_de_banco(punto["x"]),
                "y": _json_de_banco(punto["y"]),
                "serie": serie,
                "extras": extras,
            }
        )
    if tipo in ("tarta", "rosquilla"):
        categorias = {(type(punto["x"]).__name__, punto["x"]) for punto in puntos_json}
        porciones_validas = (
            all(
                isinstance(punto["y"], int | float)
                and not isinstance(punto["y"], bool)
                and punto["y"] >= 0
                for punto in puntos_json
            )
            and sum(
                float(punto["y"]) for punto in puntos_json if isinstance(punto["y"], int | float)
            )
            > 0
        )
        tipo_contrato = "anillo" if 2 <= len(categorias) <= 6 and porciones_validas else "barras"
    elif tipo in _TIPO_GRAFICO_BANCO_A_CONTRATO:
        tipo_contrato = _TIPO_GRAFICO_BANCO_A_CONTRATO[tipo]
    else:
        raise _AvisoAdaptador(
            "no_encaja",
            f"El gráfico «{tipo}» no está en el catálogo cerrado del dashboard "
            "(línea, barras, barras apiladas, anillo de dos a seis categorías, "
            "dispersión, mapa y mapa de calor; fuera tarta con muchas "
            "porciones, 3D y doble eje), así que no se pinta inventado. "
            "El resto del dashboard sigue igual.",
        )
    if tipo == "piramide":
        for punto in puntos_json:
            # «y» lleva el signo del lado izquierdo solo para dibujar;
            # en barras va el valor real y el grupo como serie.
            if isinstance(punto["extras"].get("valor"), int | float):
                punto["y"] = punto["extras"]["valor"]
            elif isinstance(punto["y"], int | float):
                punto["y"] = abs(punto["y"])
            if punto["serie"] is None and isinstance(punto["extras"].get("grupo"), str):
                punto["serie"] = punto["extras"]["grupo"]
    extras_grafico = {
        clave: _json_de_banco(valor)
        for clave, valor in grafico.items()
        if clave not in ("tipo", "columna_x", "columna_y", "columna_grupo", "puntos")
    }
    avisos_traduccion: list[str] = []
    if tipo_contrato != tipo:
        extras_grafico["tipo_banco"] = tipo
        avisos_traduccion.append(
            f"En el dashboard este gráfico se enseña como «{tipo_contrato}» "
            f"(catálogo cerrado de gráficos); el tipo original «{tipo}» y sus "
            "cifras completas quedan en los extras y en la tabla exacta."
        )
    datos: dict[str, Any] = {
        "avisos": avisos_traduccion,
        "tipo_grafico": tipo_contrato,
        "columna_x": grafico.get("columna_x"),
        "columna_y": grafico.get("columna_y"),
        "columna_grupo": grafico.get("columna_grupo"),
        "puntos": puntos_json,
        "extras": extras_grafico,
        "tabla_exacta": None,
    }
    for clave in ("columna_x", "columna_y", "columna_grupo"):
        if datos[clave] is not None and not isinstance(datos[clave], str):
            raise _AvisoAdaptador("resultado_mal_formado", f"La «{clave}» del gráfico no es texto.")
    if resultado.get("tabla") is not None:
        datos["tabla_exacta"] = _tabla_de(resultado, exigir_filas=True)
    return datos


def _construir_piezas(
    entrada: dict, resultado: dict, id: str, titulo: str, posicion: Any, opciones: dict
) -> list[dict[str, Any]]:
    clase = entrada["clase_resultado"]
    tipo_pieza = entrada["pieza"]
    procedencia = _procedencia(resultado)
    if tipo_pieza == "comparar_grupos":
        tabla = _tabla_de(resultado, exigir_filas=True)
        cifra = procedencia["cifra"] or {}
        diferencia = cifra.get("diferencia")
        if isinstance(diferencia, bool) or not isinstance(diferencia, int | float):
            raise _AvisoAdaptador(
                "sin_datos",
                "La comparación todavía no tiene diferencia calculada que enseñar.",
            )
        if len(tabla["filas"]) < 2 or len(tabla["columnas"]) < 2:
            raise _AvisoAdaptador(
                "resultado_mal_formado",
                "La tabla de la comparación no trae los dos grupos con su media.",
            )
        columna_grupo = tabla["columnas"][0]["nombre"]
        columna_media = tabla["columnas"][1]["nombre"]
        fila_a, fila_b = tabla["filas"][0], tabla["filas"][1]
        grupo_a, grupo_b = fila_a[columna_grupo], fila_b[columna_grupo]
        media_a, media_b = fila_a[columna_media], fila_b[columna_media]
        for media in (media_a, media_b):
            if isinstance(media, bool) or not isinstance(media, int | float):
                raise _AvisoAdaptador(
                    "resultado_mal_formado", "La media de un grupo comparado no es un número."
                )
        if not _cerca(float(media_b) - float(media_a), diferencia):
            raise _AvisoAdaptador(
                "resultado_mal_formado",
                "La diferencia de la comparación no cuadra con las medias de su tabla.",
            )
        posicion_tabla = posicion or dict(_POSICION_DEFECTO["tabla"])
        # Indicador a la derecha de la tabla; si no cabe en la rejilla,
        # debajo. Quien pinte el lienzo puede recolocar ambas.
        if posicion_tabla["x"] + posicion_tabla["ancho"] + 3 <= 10_000:
            posicion_indicador = {
                "x": posicion_tabla["x"] + posicion_tabla["ancho"],
                "y": posicion_tabla["y"],
                "ancho": 3,
                "alto": 2,
            }
        else:
            posicion_indicador = {
                "x": posicion_tabla["x"],
                "y": posicion_tabla["y"] + posicion_tabla["alto"],
                "ancho": 3,
                "alto": 2,
            }
        pieza_tabla = _pieza(
            "tabla",
            f"{id}:tabla",
            titulo,
            {**tabla, **procedencia},
            posicion_tabla,
            opciones,
        )
        indicador = producir_indicador(
            f"{id}:indicador",
            f"{titulo} · media",
            media_b,
            etiqueta=f"media de {grupo_b}",
            valor_anterior=media_a,
            etiqueta_comparacion=f"frente a {grupo_a}",
            posicion=posicion_indicador,
            opciones=opciones,
        )
        indicador["datos"].update(procedencia)
        return [pieza_tabla, validar_pieza(indicador)]
    if clase == "tabla":
        datos = {**_tabla_de(resultado, exigir_filas=True), **procedencia}
        if tipo_pieza == "mi_codigo_r":
            aviso_propio = (
                "Paso avanzado · Mi código R: resultado de tu código propio, "
                "con la tabla validada antes de enseñarla."
            )
            if not any("Mi código R" in aviso for aviso in datos["avisos"]):
                datos["avisos"] = [aviso_propio, *datos["avisos"]]
            opciones = {**opciones, "codigo_propio": True}
        return [_pieza("tabla", id, titulo, datos, posicion, opciones)]
    if clase == "grafico":
        grafico = _grafico_de(resultado)
        datos = {**grafico, **procedencia}
        datos["avisos"] = [*grafico["avisos"], *procedencia["avisos"]]
        return [_pieza("grafico", id, titulo, datos, posicion, opciones)]
    if clase == "texto":
        texto = resultado.get("texto")
        if not isinstance(texto, str) or not texto.strip():
            raise _AvisoAdaptador(
                "sin_datos", "Este texto está vacío: escribe el texto y sus huecos."
            )
        datos = {"texto": texto, "aviso": False, "motivo": None, "nivel": None, **procedencia}
        return [_pieza("texto", id, titulo, datos, posicion, opciones)]
    raise _AvisoAdaptador(
        "no_encaja",
        f"La clase de resultado «{clase}» no encaja en el dashboard sin adaptador.",
    )


def adaptar_resultado_banco(
    tipo_pieza: str,
    resultado: Any,
    *,
    id: str,
    titulo: str | None = None,
    posicion: dict[str, Any] | None = None,
    opciones: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Adapta el resultado de una pieza del banco a piezas del contrato.

    Devuelve una lista: una pieza en el caso directo y en
    ``mi_codigo_r``; dos en ``comparar_grupos`` (tabla de medias e
    indicador con la media del segundo grupo comparada con la del
    primero, ids ``<id>:tabla`` y ``<id>:indicador``); y una pieza
    aviso en su hueco cuando no hay nada presentable que enseñar
    (comodín que no encaja, ``espera_r``/``error`` sin datos, tabla
    sin filas, gráfico sin puntos, resultado mal formado…). Si el
    resultado trae datos descriptivos marcados ``sin_contraste_r`` se
    adapta con ese aviso dentro, como en ``aptitud_dashboard``.

    Args:
        tipo_pieza: id del catálogo del banco (p. ej. ``descriptivos``).
        resultado: dict de resultado del banco, o ``None``.
        id: identificador de la pieza en el dashboard.
        titulo: título visible; por defecto el del catálogo.
        posicion: hueco en la rejilla; por defecto según el tipo.
        opciones: opciones del lienzo; el adaptador añade ``origen``.

    Raises:
        ValueError: si ``tipo_pieza`` no está en el catálogo o el id,
            el título, la posición o las opciones no valen. El
            contenido del resultado nunca lanza: sale como aviso.
    """
    entrada = _POR_PIEZA_BANCO.get(tipo_pieza) if isinstance(tipo_pieza, str) else None
    if entrada is None:
        raise ValueError(f"«{tipo_pieza}» no es una pieza del catálogo del banco.")
    titulo = titulo if titulo is not None else entrada["titulo"]
    # Los argumentos de quien llama se validan antes: un error ahí es
    # de programación, no un aviso en el hueco.
    pieza_aviso(id, titulo, "comprobación", posicion=posicion, opciones=opciones)
    opciones_finales = {
        **(opciones or {}),
        "origen": {"banco_pieza": tipo_pieza, "clase_resultado": entrada["clase_resultado"]},
    }
    posicion_aviso = posicion or dict(
        _POSICION_DEFECTO[entrada["tipos_contrato"][0]]
        if entrada["tipos_contrato"]
        else _POSICION_DEFECTO["texto"]
    )

    def aviso(motivo: str, texto: str, nivel: str = "ambar") -> list[dict[str, Any]]:
        return [
            pieza_aviso(
                id,
                titulo,
                texto[:2_000],
                motivo=motivo,
                nivel=nivel,
                posicion=posicion_aviso,
                opciones=opciones_finales,
            )
        ]

    if entrada["encaje"] == "no_encaja":
        return aviso(
            "no_encaja",
            f"«{entrada['titulo']}» no encaja todavía en el dashboard: es un "
            "comodín declarado que no se ejecuta como pieza guiada y va por "
            "«Mi código R». No se inventa ningún resultado para este hueco.",
        )
    if not isinstance(resultado, dict):
        return aviso(
            "sin_resultado",
            "Esta pieza todavía no tiene resultado que enseñar en el dashboard.",
        )
    estado = resultado.get("estado")
    if estado in ("comodin_declarado", "no_disponible_hasta_fijar"):
        textos = _textos_de(resultado, "avisos") if isinstance(resultado, dict) else []
        return aviso(
            str(estado),
            " ".join(textos)
            or f"«{entrada['titulo']}» no está disponible todavía para el dashboard.",
        )
    error = resultado.get("error")
    error = error if isinstance(error, str) and error.strip() else None
    espera_r = resultado.get("espera_r") is True or estado == "espera_r"
    sin_contraste = resultado.get("sin_contraste_r") is True
    try:
        piezas = _construir_piezas(entrada, resultado, id, titulo, posicion, opciones_finales)
    except _AvisoAdaptador as fallo:
        if espera_r:
            textos = []
            try:
                textos = _textos_de(resultado, "avisos")
            except _AvisoAdaptador:
                textos = []
            return aviso(
                "espera_r",
                error
                or " ".join(textos)
                or "En espera: falta R para calcular esta pieza; el resto del "
                "dashboard sigue igual y no se inventa ninguna cifra.",
            )
        if error:
            return aviso("error", error, nivel="rojo")
        return aviso(fallo.motivo, fallo.texto, nivel=fallo.nivel)
    except Exception as fallo:  # el contenido del resultado nunca tumba el lote
        if error:
            return aviso("error", error, nivel="rojo")
        return aviso(
            "resultado_mal_formado",
            "El resultado de esta pieza no encaja en el dashboard tal cual "
            f"viene ({type(fallo).__name__}: {str(fallo)[:400]}). "
            "El resto sigue igual.",
            nivel="rojo",
        )
    if (error or espera_r) and not sin_contraste:
        if espera_r:
            return aviso(
                "espera_r",
                error
                or "En espera: falta R para calcular esta pieza; el resto del "
                "dashboard sigue igual y no se inventa ninguna cifra.",
            )
        return aviso("error", error or "Esta pieza tiene un error.", nivel="rojo")
    if sin_contraste:
        aviso_sin_contraste = error or (
            "Sin contraste de R: se enseñan los datos ya comprobados en "
            "Python, marcados sin contraste; el intervalo y el valor p no "
            "se inventan."
        )
        for pieza in piezas:
            if aviso_sin_contraste not in pieza["datos"]["avisos"]:
                pieza["datos"]["avisos"] = [aviso_sin_contraste, *pieza["datos"]["avisos"]]
            pieza["opciones"] = {**pieza["opciones"], "sin_contraste_r": True}
        piezas = [validar_pieza(pieza) for pieza in piezas]
    return piezas


def adaptar_lote_banco(entradas: Any) -> list[dict[str, Any]]:
    """Adapta un lote de resultados del banco sin que uno tumbe el resto.

    Cada entrada es ``{pieza, resultado, id, titulo?, posicion?,
    opciones?}``. Una entrada mal formada sale como pieza aviso en su
    hueco y el lote final pasa por ``validar_lote`` (ids repetidos
    incluidos).
    """
    if not isinstance(entradas, list):
        raise TypeError(f"«entradas» debe ser una lista; se ha recibido {type(entradas).__name__}.")
    piezas: list[dict[str, Any]] = []
    for indice, entrada in enumerate(entradas):
        try:
            if not isinstance(entrada, dict):
                raise ValueError("cada entrada del lote es un objeto")
            piezas.extend(
                adaptar_resultado_banco(
                    entrada.get("pieza"),
                    entrada.get("resultado"),
                    id=entrada.get("id") or f"pieza-{indice + 1}",
                    titulo=entrada.get("titulo"),
                    posicion=entrada.get("posicion"),
                    opciones=entrada.get("opciones"),
                )
            )
        except Exception as error:
            id_crudo = entrada.get("id") if isinstance(entrada, dict) else None
            piezas.append(
                pieza_aviso(
                    id_crudo
                    if isinstance(id_crudo, str) and id_crudo.strip()
                    else f"pieza-{indice + 1}",
                    "Pieza sin título",
                    "Esta entrada no se puede adaptar al dashboard tal cual "
                    f"viene: {str(error)[:400]} El resto sigue igual.",
                    motivo="pieza_mal_formada",
                    nivel="rojo",
                    posicion=_posicion_de(entrada, indice),
                )
            )
    return validar_lote(piezas)
