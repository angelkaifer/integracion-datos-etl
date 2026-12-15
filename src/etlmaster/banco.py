"""Banco de construcción de resultados paso a paso.

Grafo de análisis propio, separado del grafo ETL: piezas pequeñas en
llano con puertos tipados (tabla, cifra, gráfico, texto), inspección
intermedia y código R visible por pieza. Nada mágico: cada pieza hace
una cosa, dice cuántas filas entraron, cuántas se usaron y cuántas
quedaron fuera y por qué, y ningún agregado parcial se presenta como
total.

R es el lenguaje del banco (0.10.56, punto 15 del testeo 3): no hay
plantillas de script de R sueltas; cada pieza construible enseña el
código R que la hace y, donde aplica, la persona experta lo ve y lo
toca. Editar marca la pieza como «código tocado», se puede deshacer y
volver al código generado, y el código tocado solo se ejecuta cuando
la persona pulsa ejecutar (nunca al abrir, guardar o insertar un
componente), por el mismo control estricto: entra una tabla
(``datos``) y sale una tabla o resultado (``resultado``), sin
archivos, red ni sistema. La frontera y sus límites viven en
``r_externo`` y se declaran en llano; no es un aislamiento absoluto.

El catálogo es datos (``CATALOGO_PIEZAS``) para que añadir piezas de
profesión sea añadir una entrada y su cálculo, sin tocar el lienzo.
Las piezas baratas se calculan en vivo en el servidor (descriptivos y
frecuencias también sin R); las caras («Comparar grupos»,
«Contingencia» y cualquier pieza con código tocado) solo se ejecutan
cuando la persona pulsa ejecutar, con Rscript externo y R base, sin
paquetes nuevos. Sin R, esas piezas quedan en espera en ámbar con sus
descriptivos ya comprobados y el resto del banco funciona igual.

Familia 2 (0.10.57): correlación (Pearson/Spearman), regresión lineal
construible por variables, serie temporal con tendencia, media
móvil, descomposición estacional básica y previsión sencilla, y
gráficos de investigación (dispersión con recta, residuos,
histograma/densidad, caja por grupo y serie con previsión), cada uno
con su tabla exacta detrás. El coeficiente, el ajuste y la previsión
puntual se calculan en la pieza (descriptivos, también sin R); el
intervalo, el valor p y los errores estándar los da R. Sin R esas
piezas quedan en espera en ámbar, enviables sin contraste inventado,
y su tabla ya calculada alimenta la pieza siguiente (por ejemplo el
gráfico de residuos); los gráficos de investigación calculan en vivo
sin R y el dashboard funciona perfecto sin R.

Pieza avanzada propia (0.10.58, decisión de Angel: piezas avanzadas
abiertas al máximo en ambos bancos): «Mi código R» es un paso que la
persona crea desde cero en el banco, con el mismo contrato estricto
que el código tocado (entra una tabla en ``datos`` y sale una tabla o
resultado en ``resultado``, sin archivos, red ni sistema), editor con
aviso de paso avanzado, semilla visible, deshacer y vuelta a la
plantilla, inspección con cuentas reconciliadas (entraron/salieron;
qué filas usó el código por dentro no se inventa), «Enviar a
dashboard» si el resultado es apto y espera en ámbar si falta R. Solo
se ejecuta al pulsar ejecutar, nunca al abrir, guardar o insertar un
componente. En Trabajo, el espejo es el nodo «Mi código Python» con
pandas en sandbox (``codigo_python``).

Enviar al dashboard (0.10.43): solo lo que la persona envía llega a
Informes, una tarjeta por pieza. El criterio de aptitud vive en
``aptitud_dashboard`` y es el mismo para el botón, el servidor y los
tests: resultado presentable y al día (gráfico con puntos, texto con
cifras, tabla resumen o tabla elegida/filtrada con filas, comparación
con resultado). La única excepción es «Comparar grupos» sin R o con
fallo de R: sus medias descriptivas y supuestos ya comprobados sí
pueden ir al dashboard, marcadas sin contraste; un freno de supuestos
(grupo pequeño, grupos constantes o sin elegir) no es un resultado y
no se envía.
"""

import hashlib
import json
import math
import re
import statistics
import unicodedata
from decimal import Decimal, localcontext
from typing import Any

from .banco_fase2 import (
    CATALOGO_PIEZAS_FASE2,
    CODIGO_R_NUMERO,
    COMODINES_FASE2,
    VARIANTES_FASE2,
    codigo_r_fase2,
    ejecutar_fase2,
)
from .dominio import CableBanco, PiezaBanco
from .informes import MEDIDAS_INFORME, NOMBRES_MEDIDA, calcular_informe
from .tipos import (
    Columna,
    Tabla,
    clave_canonica,
    convertir,
    error_valores_que_no_encajan,
    es_vacio,
    etiqueta_canonica,
    etiqueta_grupo,
    interpretar_fecha,
    interpretar_momento,
    interpretar_numero,
    minutos_desde_texto,
)

VERSION_PLANTILLAS_R = 3
# Semilla visible por defecto donde hay aleatoriedad (p simulado en
# contingencia y código tocado): la misma semilla y los mismos datos
# dan el mismo resultado; se puede cambiar en la pieza.
SEMILLA_DEFECTO = 20261213
MAX_CODIGO_R_EDITADO = 20_000
# Piezas cuyo código R se puede tocar: entra una tabla y sale una
# tabla o resultado. «Elegir tabla» (origen), «Gráfico» (sale un
# gráfico) y «Texto con huecos» (sale texto) enseñan su código, pero
# no se editan aquí porque su salida no es tabla/cifra.
TIPOS_CODIGO_R_EDITABLE = (
    "mi_codigo_r",
    *(e["id"] for e in CATALOGO_PIEZAS_FASE2 + VARIANTES_FASE2 + COMODINES_FASE2),
    "filtrar",
    "agrupar_resumir",
    "descriptivos",
    "frecuencias",
    "palabras_repetidas",
    "curva_roc",
    "comparar_grupos",
    "contingencia",
    "correlacion",
    "regresion",
    "serie_temporal",
)
METODOS_CONTINGENCIA = ("auto", "chi_cuadrado", "fisher")
METODOS_CORRELACION = ("ambos", "pearson", "spearman")
TIPOS_GRAFICO_INVESTIGACION = (
    "dispersion_recta",
    "residuos",
    "histograma",
    "densidad",
    "caja_grupo",
    "violin",
    "serie_prevision",
)

# Palabras vacías en español de «Palabras más repetidas»: visibles en
# la pieza (campo editable) y en su código R, nunca escondidas. Se
# comparan sin acentos ni mayúsculas, como las palabras contadas.
PALABRAS_VACIAS_ES = (
    "a",
    "al",
    "algo",
    "algunas",
    "algunos",
    "ante",
    "antes",
    "como",
    "con",
    "contra",
    "cual",
    "cuando",
    "de",
    "del",
    "desde",
    "donde",
    "durante",
    "e",
    "el",
    "ella",
    "ellas",
    "ellos",
    "en",
    "entre",
    "era",
    "es",
    "esa",
    "esas",
    "ese",
    "eso",
    "esos",
    "esta",
    "estas",
    "este",
    "esto",
    "estos",
    "está",
    "están",
    "fue",
    "ha",
    "han",
    "hasta",
    "hay",
    "la",
    "las",
    "le",
    "les",
    "lo",
    "los",
    "más",
    "me",
    "mi",
    "mis",
    "mucho",
    "muy",
    "ni",
    "no",
    "nos",
    "nuestra",
    "nuestro",
    "o",
    "os",
    "otra",
    "otras",
    "otro",
    "otros",
    "para",
    "pero",
    "poco",
    "por",
    "porque",
    "que",
    "qué",
    "quien",
    "quienes",
    "se",
    "si",
    "sí",
    "sin",
    "sobre",
    "su",
    "sus",
    "también",
    "te",
    "tiene",
    "tienen",
    "tu",
    "tus",
    "un",
    "una",
    "unas",
    "uno",
    "unos",
    "y",
    "ya",
    "yo",
)


def _campo_banco(clave, etiqueta, tipo, defecto, ayuda, **extra):
    """Campo configurable genérico, la misma forma que la fase 2.

    La interfaz ya pinta estos campos sin saber estadística: columna,
    seleccion (opciones texto u objeto valor/etiqueta), numero y texto.
    """
    campo = {
        "clave": clave,
        "etiqueta": etiqueta,
        "tipo": tipo,
        "opciones": (),
        "defecto": defecto,
        "ayuda": ayuda,
        "requerido": True,
        "rol": "cualquiera",
    }
    campo.update(extra)
    return campo


# Catálogo de piezas como datos extensibles. «vivo» = resultado barato
# que se recalcula al cambiar parámetros; la pieza cara (comparar
# grupos, modelo R) espera a «Ejecutar hasta aquí» / ejecutar todo.
CATALOGO_PIEZAS: tuple[dict[str, Any], ...] = (
    {
        "id": "elegir_tabla",
        "titulo": "Elegir tabla",
        "descripcion": "una de tus salidas",
        "entradas": [],
        "salidas": [{"puerto": "tabla", "tipo": "tabla"}],
        "vivo": True,
        "resultado_dashboard": "tabla",
        "familia": "Partir de una tabla",
        "codigo_r_editable": False,
    },
    {
        "id": "filtrar",
        "titulo": "Filtrar",
        "descripcion": "quedarte con unas filas",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [{"puerto": "tabla", "tipo": "tabla"}],
        "vivo": True,
        "resultado_dashboard": "tabla",
        "familia": "Partir de una tabla",
        "codigo_r_editable": True,
    },
    {
        "id": "agrupar_resumir",
        "titulo": "Agrupar y resumir",
        "descripcion": "contar filas, máximo, mediana, media…",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": True,
        "resultado_dashboard": "tabla",
        "familia": "Resumir",
        "codigo_r_editable": True,
    },
    {
        "id": "descriptivos",
        "titulo": "Descriptivos",
        "descripcion": "media, mediana, dispersión…",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": True,
        "resultado_dashboard": "tabla",
        "familia": "Descriptivos",
        "codigo_r_editable": True,
    },
    {
        "id": "frecuencias",
        "titulo": "Frecuencias y proporciones",
        "descripcion": "cuántas veces sale cada valor",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": True,
        "resultado_dashboard": "tabla",
        "familia": "Descriptivos",
        "codigo_r_editable": True,
    },
    {
        "id": "palabras_repetidas",
        "titulo": "Palabras más repetidas",
        "descripcion": (
            "contar palabras en respuestas de texto: qué se repite y "
            "en cuántas respuestas sale cada palabra"
        ),
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": True,
        "resultado_dashboard": "tabla",
        "familia": "Descriptivos",
        "codigo_r_editable": True,
        "palabras_clave": "texto palabras repetidas frecuencia respuestas comentarios",
        "campos": (
            _campo_banco(
                "columna_texto",
                "Columna de texto",
                "columna",
                None,
                "La columna con las respuestas o comentarios que quieres contar.",
                rol="cualquiera",
            ),
            _campo_banco(
                "top_n",
                "Cuántas palabras enseñar",
                "numero",
                20,
                "Las más repetidas primero; la cifra dice cuántas distintas hay en total.",
                minimo=1,
                maximo=500,
                entero=True,
            ),
            _campo_banco(
                "minimo_letras",
                "Mínimo de letras por palabra",
                "numero",
                3,
                "Las palabras más cortas que esto no se cuentan y quedan contadas aparte.",
                minimo=1,
                maximo=30,
                entero=True,
            ),
            _campo_banco(
                "quitar_vacias",
                "Quitar palabras vacías (de, la, que…)",
                "seleccion",
                "si",
                "Sin quitarlas, «de» y «la» tapan lo que de verdad se repite.",
                opciones=(
                    {"valor": "si", "etiqueta": "Sí, quitarlas"},
                    {"valor": "no", "etiqueta": "No, contarlas también"},
                ),
            ),
            _campo_banco(
                "palabras_vacias",
                "Palabras vacías que se quitan (separadas por comas)",
                "texto",
                ", ".join(PALABRAS_VACIAS_ES),
                "La lista entera, a la vista: añade o quita las tuyas.",
                requerido=False,
            ),
        ),
        "avisos_interpretacion": (
            "Cuenta palabras tal cual se escriben (sin mayúsculas ni "
            "acentos): no lematiza, así que «corre» y «corriendo» son "
            "palabras distintas, y no entiende negaciones: «no me gusta» "
            "cuenta «gusta» igual.",
        ),
    },
    {
        "id": "comparar_grupos",
        "titulo": "Comparar grupos",
        "descripcion": "con supuestos comprobados",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": False,
        "resultado_dashboard": "comparacion",
        "familia": "Comparación de grupos",
        "codigo_r_editable": True,
    },
    {
        "id": "contingencia",
        "titulo": "Tabla de contingencia",
        "descripcion": "cruzar dos columnas y contrastar",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": False,
        "resultado_dashboard": "tabla",
        "familia": "Tablas de contingencia",
        "codigo_r_editable": True,
    },
    {
        "id": "correlacion",
        "titulo": "Correlación",
        "descripcion": "¿suben y bajan a la vez dos columnas?",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": False,
        "resultado_dashboard": "tabla",
        "familia": "Relación entre dos columnas",
        "codigo_r_editable": True,
    },
    {
        "id": "regresion",
        "titulo": "Regresión lineal",
        "descripcion": "explicar una columna con otras",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": False,
        "resultado_dashboard": "tabla",
        "familia": "Explicar con otras columnas",
        "codigo_r_editable": True,
    },
    {
        "id": "curva_roc",
        "titulo": "Curva ROC y AUC",
        "descripcion": (
            "qué tan bien separa una puntuación el sí del no: curva "
            "roc, auc, umbral, sensibilidad y especificidad"
        ),
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
            {"puerto": "grafico", "tipo": "grafico"},
        ],
        "vivo": False,
        "resultado_dashboard": "grafico",
        "familia": "Explicar con otras columnas",
        "codigo_r_editable": True,
        "palabras_clave": "roc auc curva umbral sensibilidad especificidad clasificar puntuacion",
        "campos": (
            _campo_banco(
                "columna_realidad",
                "Columna de la realidad (sí/no)",
                "columna",
                None,
                "Lo que de verdad pasó, con dos valores distintos.",
                rol="binaria",
            ),
            _campo_banco(
                "valor_si",
                "Valor que cuenta como «sí»",
                "texto",
                "",
                "Escríbelo tal cual sale en la columna, por ejemplo «sí» o «1».",
            ),
            _campo_banco(
                "columna_puntuacion",
                "Columna de puntuación",
                "columna",
                None,
                "El número que ordena: probabilidad, nota, riesgo… cualquier puntuación.",
                rol="numerica",
            ),
            _campo_banco(
                "direccion",
                "¿Una puntuación mayor apunta al «sí»?",
                "seleccion",
                "mayor_es_si",
                "Si menor puntuación significa más «sí», invierte la dirección aquí.",
                opciones=(
                    {"valor": "mayor_es_si", "etiqueta": "Mayor puntuación, más «sí»"},
                    {"valor": "menor_es_si", "etiqueta": "Menor puntuación, más «sí»"},
                ),
            ),
            _campo_banco(
                "umbral",
                "Umbral (vacío = sugerencia de Youden)",
                "texto",
                "",
                "Desde qué puntuación cuentas «sí». Vacío: se sugiere el de Youden, declarado.",
                requerido=False,
            ),
            _campo_banco(
                "nivel_confianza",
                "Nivel de confianza del intervalo",
                "numero",
                0.95,
                "0,95 es lo habitual. El intervalo del AUC lo da R (DeLong).",
                minimo=0.5,
                maximo=0.999,
            ),
            _campo_banco(
                "mismos_datos",
                "¿La puntuación viene de un modelo ajustado con estos mismos datos?",
                "seleccion",
                "no",
                "Si es así, el AUC sale optimista: el modelo ya vio estas filas.",
                opciones=(
                    {"valor": "no", "etiqueta": "No, viene de otra parte"},
                    {"valor": "si", "etiqueta": "Sí, de un modelo con estos datos"},
                ),
            ),
        ),
        "avisos_interpretacion": (
            "AUC 0,5 es azar y 1 es separación perfecta en estas filas; "
            "el umbral de Youden es una sugerencia (equilibra "
            "sensibilidad y especificidad), no una orden: el coste de "
            "cada error lo pones tú.",
        ),
    },
    {
        "id": "serie_temporal",
        "titulo": "Serie temporal",
        "descripcion": "tendencia, estacionalidad y previsión sencilla",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": False,
        "resultado_dashboard": "grafico",
        "familia": "Series en el tiempo",
        "codigo_r_editable": True,
    },
    {
        "id": "grafico_investigacion",
        "titulo": "Gráfico de investigación",
        "descripcion": (
            "dispersión con recta, residuos, histograma, densidad, "
            "caja por grupo, violín por grupo, serie con previsión"
        ),
        "palabras_clave": (
            "violin caja histograma densidad residuos dispersion recta "
            "serie prevision distribucion grupo"
        ),
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [{"puerto": "grafico", "tipo": "grafico"}],
        "vivo": True,
        "resultado_dashboard": "grafico",
        "familia": "Gráficos de investigación",
        "codigo_r_editable": False,
    },
    {
        "id": "mi_codigo_r",
        "titulo": "Mi código R",
        "descripcion": "paso avanzado: tu código R, datos → resultado",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": False,
        "resultado_dashboard": "tabla",
        "familia": "Avanzado",
        "codigo_r_editable": True,
        "avanzado": True,
    },
    {
        "id": "grafico",
        "titulo": "Gráfico",
        "descripcion": (
            "barras, barras horizontales, barras apiladas, barras "
            "agrupadas, línea, área, dispersión, tarta, rosquilla, "
            "pirámide, embudo, cascada y mapa de calor"
        ),
        "palabras_clave": (
            "tarta rosquilla circular piramide area embudo cascada "
            "mapa calor horizontales apiladas agrupadas barras linea dispersion"
        ),
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [{"puerto": "grafico", "tipo": "grafico"}],
        "vivo": True,
        "resultado_dashboard": "grafico",
        "familia": "Presentar",
        "codigo_r_editable": False,
    },
    {
        "id": "texto_huecos",
        "titulo": "Texto con huecos",
        "descripcion": "«subió un {x} %»",
        "entradas": [{"puerto": "cifra", "tipo": "cifra", "multiple": True}],
        "salidas": [{"puerto": "texto", "tipo": "texto"}],
        "vivo": True,
        "resultado_dashboard": "texto",
        "familia": "Presentar",
        "codigo_r_editable": False,
    },
)

# Fase 2: 12 piezas + 18 variantes + 3 comodines declarados (30/33).
_TODAS_PIEZAS = CATALOGO_PIEZAS + CATALOGO_PIEZAS_FASE2 + VARIANTES_FASE2 + COMODINES_FASE2
_ORDEN_FAMILIA = {
    familia: i for i, familia in enumerate(dict.fromkeys(p["familia"] for p in _TODAS_PIEZAS))
}
CATALOGO_PIEZAS = tuple(sorted(_TODAS_PIEZAS, key=lambda p: _ORDEN_FAMILIA[p["familia"]]))
TIPOS_FASE2 = frozenset(e["id"] for e in CATALOGO_PIEZAS_FASE2 + VARIANTES_FASE2 + COMODINES_FASE2)

_POR_ID = {pieza["id"]: pieza for pieza in CATALOGO_PIEZAS}

OPERADORES_FILTRO = (
    "igual",
    "distinto",
    "mayor",
    "mayor_igual",
    "menor",
    "menor_igual",
    "contiene",
    "vacio",
    "no_vacio",
)
# Todas las medidas que antes calculaba el formulario de informes
# debajo del banco (0.10.54, punto 12): ahora son esta pieza, con el
# mismo cálculo (``informes.calcular_informe``) para que la cifra de
# la pieza y la de un informe guardado de antes coincidan. Las
# medidas viejas de la pieza («total», «cuenta») siguen valiendo en
# piezas ya guardadas y se traducen a «sumar» y «contar».
MEDIDAS_AGRUPAR = MEDIDAS_INFORME
MEDIDAS_AGRUPAR_VIEJAS = {"total": "sumar", "cuenta": "contar"}
TIPOS_GRAFICO = (
    "barras",
    "barras_horizontales",
    "barras_apiladas",
    "barras_agrupadas",
    "linea",
    "area",
    "dispersion",
    "tarta",
    "rosquilla",
    "piramide",
    "embudo",
    "cascada",
    "mapa_calor",
)
# Tipos que separan por una tercera columna de grupo («columna_grupo»):
# sin ella no hay dos series que enfrentar, apilar o cruzar.
TIPOS_GRAFICO_CON_GRUPO = ("piramide", "mapa_calor", "barras_apiladas", "barras_agrupadas")
NOMBRES_TIPO_GRAFICO = {
    "barras": "barras",
    "barras_horizontales": "barras horizontales",
    "barras_apiladas": "barras apiladas",
    "barras_agrupadas": "barras agrupadas",
    "linea": "línea",
    "area": "área",
    "dispersion": "dispersión",
    "tarta": "tarta",
    "rosquilla": "rosquilla",
    "piramide": "pirámide",
    "embudo": "embudo",
    "cascada": "cascada",
    "mapa_calor": "mapa de calor",
    "violin": "violín por grupo",
    "curva_roc": "curva ROC",
}


def pieza_catalogo(tipo: str) -> dict[str, Any] | None:
    """Entrada del catálogo de un tipo de pieza, o ``None``.

    Args:
        tipo: identificador del tipo de pieza.

    Returns:
        La entrada del catálogo (copia superficial) o ``None``.
    """
    entrada = _POR_ID.get(tipo)
    return dict(entrada) if entrada else None


def _palabras_busqueda(texto: str) -> list[str]:
    """Palabras de búsqueda: minúsculas, sin acentos, solo letras/números."""
    descompuesto = unicodedata.normalize("NFD", str(texto).casefold())
    sin_acentos = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", sin_acentos)


def buscar_piezas_banco(consulta: str) -> list[dict[str, Any]]:
    """Piezas del banco que casan con la consulta, por palabra completa.

    Cada palabra buscada tiene que ser una palabra entera del título,
    la descripción, la familia o las palabras clave de la pieza:
    «roc» encuentra «Curva ROC y AUC» y no «Control de proceso», y
    «area» encuentra el gráfico de área y no «pareadas». El título
    exacto va primero, como en la paleta.

    Args:
        consulta: texto buscado, con o sin acentos.

    Returns:
        Entradas del catálogo que casan, en orden de catálogo salvo
        el título exacto o que empieza por la consulta, que va antes.
    """
    buscadas = _palabras_busqueda(consulta)
    if not buscadas:
        return [dict(pieza) for pieza in CATALOGO_PIEZAS]
    casan = []
    for pieza in CATALOGO_PIEZAS:
        bolsa = set(
            _palabras_busqueda(
                " ".join(
                    str(pieza.get(clave) or "")
                    for clave in ("titulo", "descripcion", "familia", "palabras_clave")
                )
            )
        )
        if all(palabra in bolsa for palabra in buscadas):
            casan.append(pieza)

    def rango(pieza: dict) -> int:
        titulo = _palabras_busqueda(str(pieza.get("titulo") or ""))
        if titulo == buscadas:
            return 0
        if titulo[: len(buscadas)] == buscadas:
            return 1
        return 2

    return [dict(pieza) for pieza in sorted(casan, key=rango)]


def semilla_de(pieza: PiezaBanco) -> int:
    """Semilla visible de la pieza (aleatoriedad reproducible).

    Args:
        pieza: pieza del banco.

    Returns:
        Entero entre 0 y 2**31-1; la de por defecto si no hay una
        válida guardada. La configuración avisa si lo guardado no vale.
    """
    valor = pieza.parametros.get("semilla")
    if isinstance(valor, bool):
        return SEMILLA_DEFECTO
    if isinstance(valor, int) and 0 <= valor <= 2**31 - 1:
        return valor
    if isinstance(valor, str) and valor.strip().isdigit():
        numero = int(valor.strip())
        if 0 <= numero <= 2**31 - 1:
            return numero
    return SEMILLA_DEFECTO


def codigo_r_editado_de(pieza: PiezaBanco) -> str:
    """Código R tocado guardado en la pieza, o ``""`` si no hay."""
    valor = pieza.parametros.get("codigo_r_editado")
    return valor if isinstance(valor, str) else ""


def es_codigo_tocado(pieza: PiezaBanco, nombre_salida: str = "", tipos: dict | None = None) -> bool:
    """True si la persona tocó el código R de esta pieza.

    Tocado es que hay código guardado y no coincide con el generado
    ahora desde su configuración: volver al generado (o guardar el
    mismo texto) deja de estar tocado sin perder nada. El generado
    con los tipos de la tabla que llega y el generado sin tipos
    («auto») son el mismo código a estos efectos: guardar cualquiera
    de los dos no marca la pieza como tocada.
    """
    if pieza.tipo == "mi_codigo_r":
        # La pieza propia es código de la persona desde que nace,
        # aunque aún lleve la plantilla sin tocar.
        return True
    editado = codigo_r_editado_de(pieza)
    if not editado.strip():
        return False
    if pieza.tipo not in TIPOS_CODIGO_R_EDITABLE:
        return False
    if editado.strip() == codigo_r_generado(pieza, nombre_salida).strip():
        return False
    con_tipos = codigo_r_generado(pieza, nombre_salida, tipos=tipos) if tipos else ""
    return not (con_tipos and editado.strip() == con_tipos.strip())


def es_vivo(pieza: PiezaBanco, tipos: dict | None = None) -> bool:
    """True si la pieza se recalcula en vivo al cambiar su configuración.

    Una pieza con código tocado nunca es viva: su código solo se
    ejecuta cuando la persona pulsa ejecutar, aunque venga de un
    componente o archivo importado.
    """
    entrada = _POR_ID.get(pieza.tipo) or {}
    return bool(entrada.get("vivo")) and not es_codigo_tocado(pieza, tipos=tipos)


def tipos_de_entradas(entradas: list[dict]) -> dict:
    """Tipos de columna de la tabla que llega a la pieza, si llega."""
    for entrada in entradas or []:
        tabla = tabla_de_resultado(entrada.get("resultado"))
        if tabla is not None:
            return {columna.nombre: columna.tipo for columna in tabla.columnas}
    return {}


def _suma_segura(valores: list) -> int | float | None:
    try:
        decimales = [Decimal(str(v)) for v in valores]
        with localcontext() as contexto:
            contexto.prec = max(
                60,
                sum(len(d.as_tuple().digits) + abs(d.as_tuple().exponent) for d in decimales) + 20,
            )
            total = sum(decimales, Decimal(0))
        if total == total.to_integral_value() and all(
            isinstance(v, int) and not isinstance(v, bool) for v in valores
        ):
            return int(total)
        if abs(total) > Decimal("1.7976931348623157e308"):
            return None
        return _normalizar(float(total))
    except (OverflowError, ValueError):
        return None


class ErrorPiezaBanco(ValueError):
    """Fallo de una pieza, aislado a esa pieza, con texto llano.

    Puede llevar datos parciales ya comprobados (en «Comparar grupos»,
    la tabla descriptiva y los supuestos) para enseñarlos en el panel
    «Datos que pasan aquí» junto al aviso, sin presentar ninguna cifra
    inferencial que no se haya calculado.
    """

    def __init__(self, mensaje: str, datos: dict | None = None) -> None:
        """Crea el error.

        Args:
            mensaje: qué ha pasado y qué puede hacer la persona, en llano.
            datos: resultado parcial comprobado, si lo hay.
        """
        super().__init__(mensaje)
        self.datos = datos


def _entradas_de(pieza: PiezaBanco, cables: list[CableBanco]) -> list[CableBanco]:
    return [cable for cable in cables if cable.destino_id == pieza.id]


def validar_grafo(piezas: list[PiezaBanco], cables: list[CableBanco]) -> list[str]:
    """Valida el grafo del banco y devuelve el orden de ejecución.

    Comprueba ids únicos, cables entre piezas existentes, puertos que
    existen en el catálogo y tipos que encajan, una sola entrada donde
    el puerto no admite varias, y que no haya ciclos. Una pieza sin
    configurar o sin conectar no es un error del grafo: es su estado.

    Args:
        piezas: piezas del banco.
        cables: cables entre piezas.

    Returns:
        Ids de pieza en orden topológico (entradas antes que salidas).

    Raises:
        ValueError: en llano si el grafo no encaja; no se guarda nada.
    """
    ids = [pieza.id for pieza in piezas]
    if len(set(ids)) != len(ids):
        raise ValueError("Hay dos piezas con el mismo identificador. No se ha guardado nada.")
    por_id = {pieza.id: pieza for pieza in piezas}
    ids_cable = [cable.id for cable in cables]
    if len(set(ids_cable)) != len(ids_cable):
        raise ValueError("Hay dos cables con el mismo identificador. No se ha guardado nada.")
    vistos: set[tuple[str, str, str]] = set()
    for cable in cables:
        origen = por_id.get(cable.origen_id)
        destino = por_id.get(cable.destino_id)
        if origen is None or destino is None:
            raise ValueError(
                "Un cable apunta a una pieza que ya no está en el banco. No se ha guardado nada."
            )
        salida = next(
            (
                puerto
                for puerto in _POR_ID[origen.tipo]["salidas"]
                if puerto["puerto"] == cable.puerto_origen
            ),
            None,
        )
        entrada = next(
            (
                puerto
                for puerto in _POR_ID[destino.tipo]["entradas"]
                if puerto["puerto"] == cable.puerto_destino
            ),
            None,
        )
        if salida is None:
            raise ValueError(
                f"«{origen.nombre}» no produce {cable.puerto_origen}, así que "
                "ese cable no puede salir de ahí. No se ha guardado nada."
            )
        if entrada is None:
            raise ValueError(
                f"«{destino.nombre}» no recibe {cable.puerto_destino}, así que "
                "ese cable no puede llegar ahí. No se ha guardado nada."
            )
        if salida["tipo"] != entrada["tipo"]:
            raise ValueError(
                f"Ese cable lleva {salida['tipo']} y «{destino.nombre}» espera "
                f"{entrada['tipo']}: no encajan. No se ha guardado nada."
            )
        clave = (cable.origen_id, cable.destino_id, cable.puerto_destino)
        if clave in vistos:
            raise ValueError("Ese cable ya existe entre las dos piezas. No se ha guardado nada.")
        vistos.add(clave)
    for pieza in piezas:
        for puerto in _POR_ID[pieza.tipo]["entradas"]:
            if puerto.get("multiple"):
                continue
            cuantos = sum(
                1
                for cable in cables
                if cable.destino_id == pieza.id and cable.puerto_destino == puerto["puerto"]
            )
            if cuantos > 1:
                raise ValueError(
                    f"«{pieza.nombre}» recibe una sola tabla y tiene {cuantos} "
                    "cables de entrada. Quita los que sobren; no se ha guardado nada."
                )
    # Orden topológico (Kahn) estable por el orden de las piezas.
    grado = {pieza.id: 0 for pieza in piezas}
    salientes: dict[str, list[str]] = {pieza.id: [] for pieza in piezas}
    for cable in cables:
        grado[cable.destino_id] += 1
        salientes[cable.origen_id].append(cable.destino_id)
    cola = [pieza.id for pieza in piezas if grado[pieza.id] == 0]
    orden: list[str] = []
    while cola:
        actual = cola.pop(0)
        orden.append(actual)
        for siguiente in salientes[actual]:
            grado[siguiente] -= 1
            if grado[siguiente] == 0:
                cola.append(siguiente)
    if len(orden) != len(piezas):
        raise ValueError(
            "Las piezas forman un círculo: una pieza no puede alimentarse de "
            "sí misma a través de otras. Quita un cable del círculo; no se "
            "ha guardado nada."
        )
    return orden


def ancestros(pieza_id: str, cables: list[CableBanco]) -> set[str]:
    """Pieza y todo lo que la alimenta, para «Ejecutar hasta aquí».

    Args:
        pieza_id: pieza destino.
        cables: cables del banco.

    Returns:
        Conjunto de ids que hay que ejecutar para llegar a la pieza.
    """
    vistos = {pieza_id}
    pendientes = [pieza_id]
    while pendientes:
        actual = pendientes.pop()
        for cable in cables:
            if cable.destino_id == actual and cable.origen_id not in vistos:
                vistos.add(cable.origen_id)
                pendientes.append(cable.origen_id)
    return vistos


def campos_agrupar(pieza: PiezaBanco) -> list[str]:
    """Columnas de agrupación de una pieza «Agrupar y resumir».

    Acepta la forma nueva (``agrupar_campos``, uno o más campos como
    en el antiguo formulario de informes) y la vieja de piezas ya
    guardadas (``agrupar``, una sola columna).
    """
    campos = pieza.parametros.get("agrupar_campos")
    if isinstance(campos, list):
        limpios = [str(campo).strip() for campo in campos if str(campo).strip()]
        if limpios:
            return limpios
    unico = pieza.parametros.get("agrupar")
    return [unico.strip()] if isinstance(unico, str) and unico.strip() else []


def medida_agrupar(pieza: PiezaBanco) -> str:
    """Medida de «Agrupar y resumir», traduciendo las viejas."""
    medida = str(pieza.parametros.get("medida") or "media").strip()
    return MEDIDAS_AGRUPAR_VIEJAS.get(medida, medida)


def columnas_predictoras(pieza: PiezaBanco) -> list[str]:
    """Columnas que explican en «Regresión lineal», sin repetir.

    Acepta la lista ``columnas_predictoras`` (construible por
    variables: una para regresión simple, varias para múltiple).
    """
    campos = pieza.parametros.get("columnas_predictoras")
    if not isinstance(campos, list):
        return []
    limpios: list[str] = []
    for campo in campos:
        nombre = str(campo).strip()
        if nombre and nombre not in limpios:
            limpios.append(nombre)
    return limpios


def entero_param(pieza: PiezaBanco, clave: str, defecto: int) -> int | None:
    """Entero de un parámetro, o ``None`` si lo guardado no es entero."""
    valor = pieza.parametros.get(clave)
    if valor in (None, ""):
        return defecto
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str) and re.fullmatch(r"[+-]?\d+", valor.strip()):
        return int(valor.strip())
    return None


def configuracion_faltante(pieza: PiezaBanco, cables: list[CableBanco]) -> str | None:
    """Qué le falta a una pieza para poder calcularse, en llano.

    Args:
        pieza: pieza a revisar.
        cables: cables del banco.

    Returns:
        Motivo en llano si está sin configurar, o ``None`` si está lista.
    """
    parametros = pieza.parametros
    entradas = _entradas_de(pieza, cables)

    def texto(clave: str) -> str:
        valor = parametros.get(clave)
        return valor.strip() if isinstance(valor, str) else ""

    if pieza.tipo == "elegir_tabla":
        if not texto("salida_id"):
            return "Elige una de tus salidas para empezar."
        return None
    # Cuarentena: código importado no se ejecuta hasta aprobar su huella exacta.
    if parametros.get("codigo_importado_sin_aprobar"):
        import hashlib as _hashlib

        codigo = codigo_r_editado_de(pieza)
        huella = _hashlib.sha256(codigo.encode("utf-8")).hexdigest() if codigo else ""
        aprobadas = parametros.get("huellas_codigo_aprobadas") or []
        if huella not in aprobadas:
            return (
                "Código importado en cuarentena: revísalo y aprueba su huella "
                f"SHA-256 ({huella[:12]}…) para poder ejecutarlo. Si el código "
                "cambia, la huella cambia y vuelve a cuarentena."
            )
    if pieza.tipo in TIPOS_FASE2:
        if not entradas:
            return "Conecta una tabla de entrada con un cable."
        entrada = _POR_ID[pieza.tipo]
        for campo in entrada.get("campos", []):
            if not campo.get("requerido"):
                continue
            valor = parametros.get(campo["clave"])
            if valor in (None, "", []):
                return f"Elige «{campo['etiqueta']}» para esta pieza."
            if campo["tipo"] == "columnas" and campo.get("minimo", 1) > len(valor or []):
                return f"«{campo['etiqueta']}» necesita al menos {campo['minimo']} columnas."
        return None
    if pieza.tipo == "texto_huecos":
        if not entradas:
            return "Conecta una pieza que dé una cifra (agrupar o comparar grupos)."
        if not texto("plantilla"):
            return "Escribe el texto con huecos, por ejemplo «subió un {x} %»."
        huecos = parametros.get("huecos")
        if not isinstance(huecos, list) or not huecos:
            return "Di qué cifra va en cada hueco del texto."
        return None
    if not entradas:
        return "Conecta una tabla de entrada con un cable."
    semilla = parametros.get("semilla")
    if semilla not in (None, "") and str(semilla).strip() != str(semilla_de(pieza)):
        return (
            "La semilla debe ser un número entero entre 0 y 2147483647: "
            "es la que hace reproducible lo aleatorio."
        )
    if es_codigo_tocado(pieza):
        # El código tocado manda: recibe «datos» y produce
        # «resultado»; no necesita las columnas de la configuración.
        if len(codigo_r_editado_de(pieza)) > MAX_CODIGO_R_EDITADO:
            return (
                f"El código R tocado pasa de {MAX_CODIGO_R_EDITADO:,} "
                "caracteres. Acórtalo o vuelve al código generado."
            )
        return None
    if pieza.tipo == "filtrar":
        if not texto("columna"):
            return "Elige la columna por la que filtrar."
        operador = texto("operador") or "igual"
        if operador not in OPERADORES_FILTRO:
            return "Elige cómo comparar: igual, mayor, contiene…"
        if operador not in ("vacio", "no_vacio") and not texto("valor"):
            return "Escribe el valor con el que comparar."
    elif pieza.tipo == "agrupar_resumir":
        if not campos_agrupar(pieza):
            return "Elige al menos una columna por la que agrupar."
        medida = medida_agrupar(pieza)
        if medida not in MEDIDAS_AGRUPAR:
            return "Elige qué calcular: contar filas, sumar, media, mínimo, máximo, mediana…"
        if medida != "contar" and not texto("campo_medida"):
            return "Elige la columna que quieres medir."
        if medida in ("porcentaje", "media_ponderada") and not texto("campo_base"):
            return "Elige la otra columna: la de referencia del porcentaje o la que hace de peso."
    elif pieza.tipo == "descriptivos":
        if not texto("columna_valor"):
            return "Elige la columna numérica que quieres describir."
    elif pieza.tipo == "frecuencias":
        if not texto("columna"):
            return "Elige la columna de la que contar valores."
    elif pieza.tipo == "comparar_grupos":
        if not texto("columna_grupo"):
            return "Elige la columna que separa los grupos."
        if not texto("columna_valor"):
            return "Elige la columna numérica que quieres comparar."
    elif pieza.tipo == "contingencia":
        if not texto("columna_filas"):
            return "Elige la columna que va en las filas del cruce."
        if not texto("columna_columnas"):
            return "Elige la columna que va en las columnas del cruce."
        if texto("columna_filas") == texto("columna_columnas"):
            return "Elige dos columnas distintas para cruzarlas."
        if (texto("metodo") or "auto") not in METODOS_CONTINGENCIA:
            return "Elige el contraste: automático, chi-cuadrado o Fisher."
    elif pieza.tipo == "correlacion":
        if not texto("columna_x"):
            return "Elige la primera columna numérica."
        if not texto("columna_y"):
            return "Elige la segunda columna numérica."
        if texto("columna_x") == texto("columna_y"):
            return "Elige dos columnas distintas: una columna consigo misma siempre da 1."
        if (texto("metodo") or "ambos") not in METODOS_CORRELACION:
            return "Elige el método: Pearson, Spearman o los dos."
    elif pieza.tipo == "regresion":
        if not texto("columna_respuesta"):
            return "Elige la columna que quieres explicar."
        predictoras = columnas_predictoras(pieza)
        if not predictoras:
            return (
                "Elige al menos una columna que explique: una es "
                "regresión simple, varias es múltiple."
            )
        if texto("columna_respuesta") in predictoras:
            return (
                "La columna a explicar no puede explicarse a sí misma: quítala de las que explican."
            )
    elif pieza.tipo == "serie_temporal":
        if not texto("columna_tiempo"):
            return "Elige la columna del tiempo (fecha o número que ordena)."
        if not texto("columna_valor"):
            return "Elige la columna numérica de la serie."
        if texto("columna_tiempo") == texto("columna_valor"):
            return "Elige dos columnas distintas: el tiempo y el valor."
        periodo = entero_param(pieza, "periodo_estacional", 12)
        if periodo is None or not 0 <= periodo <= 52:
            return (
                "El periodo estacional debe ser un entero entre 0 y 52 "
                "(12 si es mensual, 7 si es diario semanal, 0 si no hay "
                "estacionalidad)."
            )
        pasos = entero_param(pieza, "pasos_prevision", 3)
        if pasos is None or not 1 <= pasos <= 24:
            return "La previsión debe ser de 1 a 24 pasos: más lejos, menos se puede decir."
        ventana = entero_param(pieza, "ventana_media_movil", 0)
        if ventana is None or ventana == 1 or not 0 <= ventana <= 51:
            return "La ventana de la media móvil debe ser 0 (automática) o un entero entre 2 y 51."
    elif pieza.tipo == "grafico_investigacion":
        tipo_inv = texto("tipo_investigacion") or "dispersion_recta"
        if tipo_inv not in TIPOS_GRAFICO_INVESTIGACION:
            return (
                "Elige el gráfico: dispersión con recta, residuos, "
                "histograma, densidad, caja por grupo, violín por grupo "
                "o serie con previsión."
            )
        if tipo_inv in ("dispersion_recta", "residuos", "serie_prevision"):
            if not texto("columna_x"):
                return "Elige qué va en el eje horizontal."
            if not texto("columna_y"):
                return "Elige la columna numérica del eje vertical."
        elif tipo_inv in ("histograma", "densidad"):
            if not texto("columna_y"):
                return "Elige la columna numérica que quieres mirar."
            intervalos = entero_param(pieza, "intervalos", 0)
            if intervalos is None or intervalos == 1 or not 0 <= intervalos <= 50:
                return (
                    "Los intervalos del histograma deben ser 0 "
                    "(automáticos) o un entero entre 2 y 50."
                )
        elif tipo_inv in ("caja_grupo", "violin"):
            if not texto("columna_grupo"):
                return "Elige la columna que separa los grupos."
            if not texto("columna_y"):
                return "Elige la columna numérica de cada grupo."
            if tipo_inv == "violin" and (texto("ancho_violin") or "igual") not in (
                "igual",
                "proporcional_n",
            ):
                return (
                    "Elige el ancho del violín: igual para todos los "
                    "grupos o proporcional a cuántas filas tiene cada uno."
                )
    elif pieza.tipo == "grafico":
        tipo_grafico = texto("tipo_grafico") or "barras"
        if tipo_grafico not in TIPOS_GRAFICO:
            return (
                "Elige el tipo de gráfico: barras, barras horizontales, "
                "barras apiladas, barras agrupadas, línea, área, "
                "dispersión, tarta, rosquilla, pirámide, embudo, "
                "cascada o mapa de calor."
            )
        if not texto("columna_x"):
            return (
                "Elige la columna de categorías (en la pirámide, los tramos)."
                if tipo_grafico in ("tarta", "rosquilla", "piramide", "embudo", "cascada")
                else "Elige qué va en el eje horizontal."
            )
        if not texto("columna_y"):
            return "Elige la columna numérica del valor."
        if tipo_grafico in TIPOS_GRAFICO_CON_GRUPO and not texto("columna_grupo"):
            return (
                "Elige la columna que separa los grupos: la pirámide "
                "enfrenta dos grupos, y las apiladas, agrupadas y el "
                "mapa de calor cruzan categoría con grupo."
            )
        if tipo_grafico in ("tarta", "rosquilla"):
            umbral = parametros.get("umbral_otras_pct")
            if umbral not in (None, ""):
                try:
                    numero = float(str(umbral).replace(",", "."))
                except ValueError:
                    return (
                        "El corte de «Otras» debe ser un porcentaje entre "
                        "0 y 100: las porciones por debajo se juntan en «Otras»."
                    )
                if not 0 <= numero <= 100:
                    return (
                        "El corte de «Otras» debe ser un porcentaje entre "
                        "0 y 100: las porciones por debajo se juntan en «Otras»."
                    )
        if tipo_grafico == "piramide" and (texto("piramide_en") or "conteo") not in (
            "conteo",
            "porcentaje",
        ):
            return "Elige si la pirámide va en conteo o en porcentaje del total."
    elif pieza.tipo == "palabras_repetidas":
        if not texto("columna_texto"):
            return "Elige la columna de texto de la que contar palabras."
        top_n = entero_param(pieza, "top_n", 20)
        if top_n is None or not 1 <= top_n <= 500:
            return "Cuántas palabras enseñar debe ser un entero entre 1 y 500."
        minimo = entero_param(pieza, "minimo_letras", 3)
        if minimo is None or not 1 <= minimo <= 30:
            return "El mínimo de letras por palabra debe ser un entero entre 1 y 30."
        if (texto("quitar_vacias") or "si") not in ("si", "no"):
            return "Di si se quitan las palabras vacías (de, la, que…)."
    elif pieza.tipo == "curva_roc":
        if not texto("columna_realidad"):
            return "Elige la columna de la realidad: lo que de verdad pasó (sí/no)."
        if not texto("valor_si"):
            return "Escribe qué valor de esa columna cuenta como «sí», tal cual sale."
        if not texto("columna_puntuacion"):
            return "Elige la columna de puntuación: el número que ordena."
        if texto("columna_realidad") == texto("columna_puntuacion"):
            return "Elige dos columnas distintas: la realidad y la puntuación."
        if (texto("direccion") or "mayor_es_si") not in ("mayor_es_si", "menor_es_si"):
            return "Di si una puntuación mayor apunta al «sí» o al revés."
        umbral = texto("umbral")
        if umbral:
            try:
                float(umbral.replace(",", "."))
            except ValueError:
                return (
                    "El umbral debe ser un número de la puntuación, o "
                    "déjalo vacío y se sugiere el de Youden."
                )
        nivel = parametros.get("nivel_confianza")
        if nivel not in (None, ""):
            try:
                numero_nivel = float(str(nivel).replace(",", "."))
            except ValueError:
                return "El nivel de confianza debe ser un número entre 0,5 y 0,999."
            if not 0.5 <= numero_nivel <= 0.999:
                return "El nivel de confianza debe ser un número entre 0,5 y 0,999."
    return None


def aptitud_dashboard(
    pieza: PiezaBanco,
    codigo_estado: str,
    resultado: dict | None,
    motivo: str = "",
) -> dict[str, Any]:
    """Si el resultado de una pieza puede enviarse al dashboard, y por qué.

    Criterio (0.10.43), el mismo para el botón, el servidor y los tests:

    - Apto: pieza al día con resultado presentable. Gráfico con al
      menos un punto; texto con huecos ya rellenos; agrupar y resumir
      con al menos un grupo; comparar grupos con contraste calculado;
      elegir tabla o filtrar con una tabla al día con filas (la tabla
      tal cual también es un resultado que la persona construyó).
    - Excepción: comparar grupos en error solo por falta de R o fallo
      de R (``sin_contraste_r``) es apto con sus medias descriptivas y
      supuestos, marcado sin contraste. Un freno de supuestos (grupo
      con menos de 2 filas, grupos constantes o sin elegir) no es un
      resultado y no se envía.
    - No apto: sin configurar, desactualizada sin ejecutar, en error,
      gráfico sin puntos, tabla sin filas o texto vacío. El motivo va
      en llano para enseñarlo junto al botón deshabilitado.

    Args:
        pieza: pieza cuyo resultado se valora.
        codigo_estado: estado vigente (sin_configurar, al_dia,
            desactualizada o error).
        resultado: resultado vigente de la pieza, si lo hay; en
            comparar sin R, el parcial descriptivo ya comprobado.
        motivo: motivo del estado, en llano, si lo hay.

    Returns:
        Dict ``{apto, clase, motivo, sin_contraste_r}``: clase es cómo
        se presenta la tarjeta (grafico, texto, tabla o comparacion).
    """
    clase = str(_POR_ID[pieza.tipo].get("resultado_dashboard") or "tabla")
    resultado = resultado or {}

    def no_apto(texto: str) -> dict[str, Any]:
        return {
            "apto": False,
            "clase": clase,
            "motivo": texto,
            "sin_contraste_r": False,
        }

    def apto(sin_contraste_r: bool = False) -> dict[str, Any]:
        return {
            "apto": True,
            "clase": clase,
            "motivo": "",
            "sin_contraste_r": sin_contraste_r,
        }

    if pieza.tipo == "comparar_grupos":
        cifra = resultado.get("cifra") if isinstance(resultado.get("cifra"), dict) else {}
        tabla = resultado.get("tabla") if isinstance(resultado.get("tabla"), dict) else {}
        con_resultado = cifra.get("diferencia") is not None and bool(tabla.get("filas"))
        if codigo_estado == "al_dia" and con_resultado:
            return apto()
        if codigo_estado == "error" and con_resultado and resultado.get("sin_contraste_r"):
            return apto(sin_contraste_r=True)
    if pieza.tipo in ("contingencia", "correlacion", "regresion", "serie_temporal", "curva_roc"):
        # Familia 1 y 2: sin R, lo descriptivo ya calculado (conteos,
        # coeficiente, ajuste con residuos, serie con previsión
        # puntual) sí va al dashboard, marcado sin contraste; el
        # intervalo o el valor p no se inventan. Un freno de
        # supuestos no lleva la marca y no se envía.
        tabla = resultado.get("tabla") if isinstance(resultado.get("tabla"), dict) else {}
        grafico = resultado.get("grafico") if isinstance(resultado.get("grafico"), dict) else {}
        if (
            codigo_estado == "error"
            and (tabla.get("filas") or grafico.get("puntos"))
            and resultado.get("sin_contraste_r")
        ):
            return apto(sin_contraste_r=True)
    if codigo_estado == "sin_configurar":
        return no_apto(
            "Todavía no se puede enviar al dashboard: "
            + (motivo or "termina de configurar esta pieza.")
        )
    if codigo_estado == "desactualizada":
        return no_apto(
            "Todavía no se puede enviar al dashboard: la pieza está "
            "desactualizada. Ejecútala («Ejecutar hasta aquí») y envía "
            "el resultado nuevo, no uno viejo."
        )
    if codigo_estado == "error":
        return no_apto(
            "Todavía no se puede enviar al dashboard: la pieza tiene un "
            "error. " + (motivo or "Revisa el aviso de esta pieza.")
        )
    # Al día: falta que el resultado sea presentable, no un vacío.
    if pieza.tipo in ("grafico", "grafico_investigacion", "serie_temporal", "curva_roc"):
        grafico = resultado.get("grafico") if isinstance(resultado.get("grafico"), dict) else {}
        if not grafico.get("puntos"):
            return no_apto(
                "Este gráfico no tiene puntos que dibujar, así que no "
                "aporta nada en el dashboard. Revisa las columnas o la "
                "tabla que le llega."
            )
        return apto()
    if pieza.tipo == "texto_huecos":
        if not str(resultado.get("texto") or "").strip():
            return no_apto(
                "Este texto está vacío: escribe el texto y sus huecos antes de enviarlo."
            )
        return apto()
    tabla = resultado.get("tabla") if isinstance(resultado.get("tabla"), dict) else {}
    if not tabla.get("filas"):
        if pieza.tipo == "agrupar_resumir":
            return no_apto(
                "Este resumen no tiene ningún grupo con datos, así que "
                "no aporta nada en el dashboard. Revisa la tabla que le llega."
            )
        return no_apto(
            "Esta tabla no tiene filas, así que no aporta nada en el "
            "dashboard. Revisa la salida o el filtro antes de enviarla."
        )
    return apto()


def huella_pieza(
    pieza: PiezaBanco,
    huellas_entrada: list[str],
    huella_origen: str = "",
) -> str:
    """Huella de vigencia: plantilla, parámetros y entradas.

    Cambiar un parámetro, un cable de entrada o el resultado guardado
    de la salida de origen cambia la huella y marca la pieza (y lo que
    cuelga de ella) desactualizada. Moverla o renombrarla no.

    Args:
        pieza: pieza cuya huella se calcula.
        huellas_entrada: huellas de las piezas que la alimentan, en
            orden de cable.
        huella_origen: huella del resultado guardado de la salida
            elegida (solo «Elegir tabla»).

    Returns:
        Huella hexadecimal.
    """
    texto = json.dumps(
        [
            pieza.tipo,
            VERSION_PLANTILLAS_R,
            pieza.parametros,
            huellas_entrada,
            huella_origen,
        ],
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def formatear_numero_es(valor: Any) -> str:
    """Número en formato español: miles con punto y decimales con coma.

    Args:
        valor: número a enseñar.

    Returns:
        Texto con como máximo dos decimales, sin ceros de relleno.
    """
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        return str(valor)
    numero = float(valor)
    if not math.isfinite(numero):
        return str(valor)
    texto = f"{numero:,.2f}"
    texto = texto.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    if "," in texto:
        texto = texto.rstrip("0").rstrip(",")
    return texto


def formatear_p(valor: Any) -> str:
    """Valor p en llano, sin enseñar un cero imposible.

    Un contraste muy claro da p tan pequeño que R lo devuelve como 0
    por redondeo; «valor p = 0» sería falso (nunca es exactamente
    cero). Por debajo de 0,001 se enseña «< 0,001» y entre 0,001 y
    0,01 con tres decimales, para que no se lea 0 al redondear a dos.
    """
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        return str(valor)
    numero = float(valor)
    if not math.isfinite(numero):
        return str(valor)
    if 0 <= numero < 0.001:
        return "< 0,001"
    if numero < 0.01:
        return f"{numero:.3f}".replace(".", ",")
    return formatear_numero_es(numero)


def _normalizar(numero: float) -> int | float:
    if isinstance(numero, int) and not isinstance(numero, bool):
        return numero
    redondeado = round(float(numero), 10)
    if redondeado == 0 and abs(numero) >= 1e-12:
        return float(numero)  # un diminuto real no se presenta como cero
    if redondeado == 0:
        return 0  # ruido binario de un cálculo (residuo 3e-15), no un dato
    return int(redondeado) if redondeado == int(redondeado) else redondeado


def _tabla_a_dict(tabla: Tabla) -> dict[str, Any]:
    return {
        "columnas": [
            {"nombre": columna.nombre, "tipo": columna.tipo} for columna in tabla.columnas
        ],
        "filas": tabla.filas,
    }


def tabla_de_resultado(datos: dict | None) -> Tabla | None:
    """Tabla que produce un resultado guardado o vivo, si produce tabla.

    Args:
        datos: resultado de una pieza.

    Returns:
        La tabla, o ``None`` si la pieza produce otra cosa.
    """
    if not datos or not isinstance(datos.get("tabla"), dict):
        return None
    tabla = datos["tabla"]
    columnas = tuple(
        Columna(columna["nombre"], columna["tipo"]) for columna in tabla.get("columnas", [])
    )
    return Tabla(columnas, list(tabla.get("filas", [])))


def _resultado_base(tipo: str, resumen: str) -> dict[str, Any]:
    return {
        "tipo": tipo,
        "tabla": None,
        "tabla_coeficientes": None,
        "cifra": None,
        "grafico": None,
        "texto": None,
        "avisos": [],
        "supuestos": [],
        "filas_entrada": 0,
        "filas_salida": 0,
        "filas_usadas": 0,
        "ausentes": 0,
        "resumen": resumen,
        "error": None,
        "codigo_tocado": False,
        "espera_r": False,
        "sin_contraste_r": False,
        "semilla": None,
    }


def _columna_o_error(tabla: Tabla, nombre: str, pieza: PiezaBanco) -> Columna:
    columna = tabla.columna(nombre)
    if columna is None:
        disponibles = ", ".join(f"«{c.nombre}»" for c in tabla.columnas) or "ninguna"
        raise ErrorPiezaBanco(
            f"La columna «{nombre}» ya no está en la tabla que llega a "
            f"«{pieza.nombre}» (llegan: {disponibles}). Elige otra columna "
            "en esta pieza; el resto del banco sigue igual."
        )
    return columna


TIPOS_NUMERICOS_BANCO = ("entero", "numero", "porcentaje", "duracion")


def _tipo_numerico(columna: Columna) -> str:
    """Tipo con el que leer un número: el declarado si es numérico.

    Un porcentaje «28,5 %» y una duración «7:30» son números en su
    columna (puntos porcentuales y minutos); leerlos siempre como
    «numero» los rechazaba como si no encajaran.
    """
    return columna.tipo if columna.tipo in TIPOS_NUMERICOS_BANCO else "numero"


def _numero_de(valor: Any, columna: Columna) -> float:
    return float(convertir(valor, _tipo_numerico(columna)))  # type: ignore[arg-type]


def _numeros_de(tabla: Tabla, columna: Columna) -> tuple[list[tuple[dict, float]], int]:
    """Valores numéricos de una columna, con ausentes contados.

    Un valor no vacío que no es número bloquea el cálculo sin cifra:
    ningún agregado obvia valores presentando un total parcial.
    """
    pares: list[tuple[dict, float]] = []
    ausentes = 0
    malos: list[Any] = []
    for fila in tabla.filas:
        valor = fila.get(columna.nombre)
        if es_vacio(valor):
            ausentes += 1
            continue
        try:
            convertido = _numero_de(valor, columna)
        except ValueError:
            malos.append(valor)
            continue
        pares.append((fila, convertido))
    if malos:
        raise ErrorPiezaBanco(
            str(error_valores_que_no_encajan(columna.nombre, malos, _tipo_numerico(columna)))
        )
    return pares, ausentes


def _clave_orden_grupo(etiqueta: str, tipo: str = "") -> tuple[int, float, str]:
    """Orden de un grupo según el tipo de su columna.

    Sin tipo, «10:00» iba antes que «7:30» y «05/02/2026» se ordenaba
    como texto: en duración manda los minutos, en fecha el día y en
    porcentaje los puntos, como en el resto de la app.
    """
    if etiqueta == "sin valor":
        return (2, 0.0, "")
    if tipo and tipo != "texto":
        try:
            convertido = convertir(etiqueta, tipo)
        except ValueError:
            convertido = None
        if isinstance(convertido, bool):
            return (0, float(convertido), "")
        if isinstance(convertido, int | float):
            return (0, float(convertido), "")
        if convertido is not None:
            return (0, 0.0, str(convertido).casefold())
    try:
        return (0, float(etiqueta.replace(",", ".")), "")
    except ValueError:
        return (1, 0.0, etiqueta.casefold())


def _entrada_tabla(entradas: list[dict], pieza: PiezaBanco) -> Tabla:
    for entrada in entradas:
        if entrada["cable"].puerto_destino == "tabla":
            tabla = tabla_de_resultado(entrada.get("resultado"))
            if tabla is not None:
                return tabla
    raise ErrorPiezaBanco(
        f"A «{pieza.nombre}» todavía no le llega una tabla calculada. "
        "Revisa la pieza anterior: puede estar sin configurar o desactualizada."
    )


def _ejecutar_elegir(pieza: PiezaBanco, contexto: dict) -> dict:
    tabla = contexto.get("tabla_salida")
    nombre_salida = contexto.get("nombre_salida") or pieza.nombre
    if tabla is None:
        raise ErrorPiezaBanco(
            f"La salida «{nombre_salida}» todavía no tiene resultado guardado: "
            "pulsa «▶ Ejecutar transformación» en «3 · Trabajo» y vuelve aquí. "
            "El banco trabaja sobre salidas ya ejecutadas, nunca sobre una muestra."
        )
    resultado = _resultado_base("tabla", f"{len(tabla.filas)} filas · {nombre_salida}")
    resultado["tabla"] = _tabla_a_dict(tabla)
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(tabla.filas)
    resultado["filas_usadas"] = len(tabla.filas)
    if contexto.get("salida_desactualizada"):
        resultado["avisos"].append(
            "La salida tiene cambios sin ejecutar en «3 · Trabajo»: esto es "
            "su último resultado guardado, con su fecha, no el nuevo."
        )
    return resultado


def _instante_comparable(convertido: Any, tipo: str) -> Any:
    """Valor comparable: fecha_hora con zona, como instante UTC."""
    if tipo != "fecha_hora" or not isinstance(convertido, str):
        return convertido
    from datetime import UTC, datetime

    momento = datetime.fromisoformat(convertido)
    if momento.tzinfo is not None:
        return momento.astimezone(UTC).replace(tzinfo=None)
    return momento


def _ejecutar_filtrar(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna = _columna_o_error(tabla, str(parametros.get("columna") or ""), pieza)
    operador = str(parametros.get("operador") or "igual")
    valor_texto = str(parametros.get("valor") or "")
    esperado: Any = None
    if operador not in ("vacio", "no_vacio", "contiene"):
        try:
            esperado = convertir(valor_texto, columna.tipo)
        except ValueError:
            raise ErrorPiezaBanco(
                f"El valor «{valor_texto}» no encaja en la columna "
                f"«{columna.nombre}». Escribe un valor de esa columna o "
                "cambia la comparación."
            ) from None
    quedan: list[dict] = []
    fuera = 0
    ausentes = 0
    no_encajan: list = []
    for fila in tabla.filas:
        valor = fila.get(columna.nombre)
        if operador == "vacio":
            cumple = es_vacio(valor)
        elif operador == "no_vacio":
            cumple = not es_vacio(valor)
        elif es_vacio(valor):
            ausentes += 1
            continue
        elif operador == "contiene":
            cumple = valor_texto.casefold() in str(valor).casefold()
        else:
            try:
                actual = convertir(valor, columna.tipo)
            except ValueError:
                no_encajan.append(valor)
                continue
            if operador in ("igual", "distinto"):
                # La misma igualdad que agrupa: según el tipo (correo
                # sin capitalización, fecha en cualquier formato,
                # URL con la ruta exacta). En texto se sigue buscando
                # sin distinguir mayúsculas, como hasta ahora.
                if columna.tipo == "texto":
                    iguales = str(actual).casefold() == str(esperado).casefold()
                else:
                    iguales = clave_canonica(valor, columna.tipo) == clave_canonica(
                        valor_texto, columna.tipo
                    )
                cumple = iguales if operador == "igual" else not iguales
            else:
                # Fecha y hora se compara por instante, no como texto
                # ISO: «10:00+01:00» es antes que «09:30Z» aunque el
                # texto diga lo contrario.
                actual_cmp = _instante_comparable(actual, columna.tipo)
                esperado_cmp = _instante_comparable(esperado, columna.tipo)
                if operador == "mayor":
                    cumple = actual_cmp > esperado_cmp
                elif operador == "mayor_igual":
                    cumple = actual_cmp >= esperado_cmp
                elif operador == "menor":
                    cumple = actual_cmp < esperado_cmp
                else:  # menor_igual
                    cumple = actual_cmp <= esperado_cmp
        if cumple:
            quedan.append(fila)
        else:
            fuera += 1
    if no_encajan:
        raise ErrorPiezaBanco(
            f"Hay {len(no_encajan)} "
            f"{'valor' if len(no_encajan) == 1 else 'valores'} en "
            f"«{columna.nombre}» que no encaja"
            f"{'' if len(no_encajan) == 1 else 'n'} con su tipo "
            f"(por ejemplo «{no_encajan[0]}»): no se puede comparar sin "
            "inventar si entra o sale. Corrige esos valores o el tipo "
            "de la columna y vuelve a filtrar."
        )
    resultado = _resultado_base("tabla", f"quedan {len(quedan)} de {len(tabla.filas)} filas")
    resultado["tabla"] = _tabla_a_dict(Tabla(tabla.columnas, quedan))
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(quedan)
    resultado["filas_usadas"] = len(quedan)
    resultado["ausentes"] = ausentes
    # Reconciliación: entraron = quedan + fuera por la condición + ausentes.
    if ausentes:
        resultado["avisos"].append(
            f"De {len(tabla.filas)} filas quedan {len(quedan)}: {fuera} no "
            f"cumplen la condición y {ausentes} tienen «{columna.nombre}» "
            "vacío, así que no se pueden comparar y quedan fuera."
        )
    elif fuera:
        resultado["avisos"].append(
            f"De {len(tabla.filas)} filas quedan {len(quedan)}: {fuera} no cumplen la condición."
        )
    return resultado


def _ejecutar_agrupar(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    """Agrupa y calcula una medida, como el antiguo informe de debajo.

    Mismo cálculo que un informe guardado (``calcular_informe``):
    contar filas, sumar, media, mínimo, máximo, distintos, primero,
    último, mediana, percentiles, media ponderada y porcentajes,
    agrupando por uno o más campos. La tabla que pasa aquí lleva
    además la columna «filas» con las filas usadas en cada grupo, y
    los conteos reconcilian: entraron = usadas + ausentes.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    campos = campos_agrupar(pieza)
    for campo in campos:
        _columna_o_error(tabla, campo, pieza)
    medida = medida_agrupar(pieza)
    campo_medida = str(parametros.get("campo_medida") or "").strip() or None
    campo_base = str(parametros.get("campo_base") or "").strip() or None
    if medida != "contar":
        _columna_o_error(tabla, campo_medida or "", pieza)
    if medida in ("porcentaje", "media_ponderada"):
        _columna_o_error(tabla, campo_base or "", pieza)
    try:
        tabla_resultado, avisos_calculo, total = calcular_informe(
            tabla,
            tuple(campos),
            medida,
            None if medida == "contar" else campo_medida,
            campo_base if medida in ("porcentaje", "media_ponderada") else None,
        )
    except ValueError as error:
        raise ErrorPiezaBanco(str(error)) from None

    def usada(fila: dict) -> bool:
        if medida == "contar":
            return True
        if campo_medida is None or es_vacio(fila.get(campo_medida)):
            return False
        if medida in ("porcentaje", "media_ponderada"):
            return campo_base is not None and not es_vacio(fila.get(campo_base))
        return True

    def clave_grupo(fila: dict) -> tuple:
        # La misma clave de grupo que calcular_informe (según tipo).
        return tuple(
            clave_canonica(
                fila.get(campo),
                (tabla.columna(campo).tipo if tabla.columna(campo) else "texto"),
            )
            or ("vacio", None)
            for campo in campos
        )

    usadas_por_grupo: dict[tuple, int] = {}
    usadas = 0
    for fila in tabla.filas:
        if not usada(fila):
            continue
        usadas += 1
        clave = clave_grupo(fila)
        usadas_por_grupo[clave] = usadas_por_grupo.get(clave, 0) + 1
    ausentes = len(tabla.filas) - usadas
    nombres = [columna.nombre for columna in tabla_resultado.columnas]
    nombre_filas = "filas"
    if nombre_filas in nombres:
        nombre_filas = "filas del grupo"
    contador_filas = 2
    while nombre_filas in nombres:
        nombre_filas = f"filas del grupo {contador_filas}"
        contador_filas += 1
    filas_salida = []
    for fila in tabla_resultado.filas:
        filas_salida.append({**fila, nombre_filas: usadas_por_grupo.get(clave_grupo(fila), 0)})
    columnas = tabla_resultado.columnas + (Columna(nombre_filas, "entero"),)
    nombre_medida = nombres[-1] if nombres else medida
    resumen = (
        f"{NOMBRES_MEDIDA.get(medida, medida).lower()} por " + ", ".join(campos)
        if medida == "contar"
        else f"{nombre_medida} por " + ", ".join(campos)
    )
    resultado = _resultado_base("tabla", resumen)
    resultado["tabla"] = _tabla_a_dict(Tabla(columnas, filas_salida))
    valores = [
        fila.get(nombre_medida)
        for fila in filas_salida
        if isinstance(fila.get(nombre_medida), int | float)
        and not isinstance(fila.get(nombre_medida), bool)
    ]
    resultado["cifra"] = {
        "resultado": _normalizar(valores[0]) if len(valores) == 1 else None,
        "total_general": total,
        "suma_resultados": (
            _suma_segura(valores) if valores and medida in ("contar", "sumar") else None
        ),
        "grupos": len(filas_salida),
        "filas_usadas": usadas,
    }
    avisos = list(avisos_calculo)
    if ausentes:
        que_falta = (
            f"«{campo_medida}» o «{campo_base}» vacío"
            if medida in ("porcentaje", "media_ponderada")
            else f"«{campo_medida}» vacío"
        )
        avisos.append(
            f"Se han usado {usadas} de {len(tabla.filas)} filas: "
            f"{ausentes} {'tiene' if ausentes == 1 else 'tienen'} "
            f"{que_falta} y no {'entra' if ausentes == 1 else 'entran'} "
            "en el cálculo. La columna "
            f"«{nombre_filas}» cuenta solo las usadas en cada grupo."
        )
    sin_valor = [
        campo for campo in campos if any(es_vacio(fila.get(campo)) for fila in tabla.filas)
    ]
    if sin_valor:
        avisos.append(
            "Hay filas sin valor en "
            + ", ".join(f"«{campo}»" for campo in sin_valor)
            + ": forman su propio grupo con ese hueco vacío, no se han tirado."
        )
    resultado["avisos"] = avisos
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(filas_salida)
    resultado["filas_usadas"] = usadas
    resultado["ausentes"] = ausentes
    return resultado


def _resumen_grupo(valores: list[float]) -> dict[str, Any]:
    return {
        "filas": len(valores),
        "media": _normalizar(statistics.fmean(valores)) if valores else None,
        "mediana": _normalizar(statistics.median(valores)) if valores else None,
        "desviacion": (_normalizar(statistics.stdev(valores)) if len(valores) > 1 else None),
    }


def _ejecutar_comparar(pieza: PiezaBanco, entradas: list[dict], contexto: dict) -> dict:
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna_grupo = _columna_o_error(tabla, str(parametros.get("columna_grupo") or ""), pieza)
    columna_valor = _columna_o_error(tabla, str(parametros.get("columna_valor") or ""), pieza)
    pares, ausentes_valor = _numeros_de(tabla, columna_valor)
    por_grupo: dict[str, list[float]] = {}
    registro_grupos: dict = {}
    ausentes_grupo = 0
    for fila, numero in pares:
        if es_vacio(fila.get(columna_grupo.nombre)):
            ausentes_grupo += 1
            continue
        etiqueta = etiqueta_canonica(
            fila.get(columna_grupo.nombre), columna_grupo.tipo, registro_grupos
        )
        por_grupo.setdefault(etiqueta, []).append(numero)
    ausentes = ausentes_valor + ausentes_grupo
    grupo_a = str(parametros.get("grupo_a") or "").strip()
    grupo_b = str(parametros.get("grupo_b") or "").strip()

    def _resolver_grupo(nombre: str) -> str:
        # El grupo elegido con otra escritura («2026-02-05» frente a
        # la etiqueta «05/02/2026») es el mismo grupo según su tipo.
        if not nombre or nombre in por_grupo:
            return nombre
        clave = clave_canonica(nombre, columna_grupo.tipo)
        for etiqueta in por_grupo:
            if clave_canonica(etiqueta, columna_grupo.tipo) == clave:
                return etiqueta
        return nombre

    grupo_a, grupo_b = _resolver_grupo(grupo_a), _resolver_grupo(grupo_b)
    disponibles = sorted(por_grupo, key=lambda e: _clave_orden_grupo(e, columna_grupo.tipo))
    if not grupo_a and not grupo_b and len(disponibles) == 2:
        grupo_a, grupo_b = disponibles
    # Usadas son solo las de los dos grupos elegidos: contar todos
    # los grupos decía que la comparación usaba filas que ni miraba,
    # y las cuentas no cuadraban con las medias enseñadas.
    elegidos = {grupo_a, grupo_b}
    usadas = sum(len(por_grupo[g]) for g in elegidos if g in por_grupo)
    otros_grupos = sum(
        len(valores) for grupo, valores in por_grupo.items() if grupo not in elegidos
    )
    supuestos: list[str] = [
        f"Filas que llegan: {len(tabla.filas)}; usadas en la comparación: "
        f"{usadas}; fuera por valor vacío: {ausentes} "
        f"({ausentes_valor} sin «{columna_valor.nombre}» y {ausentes_grupo} "
        f"sin grupo en «{columna_grupo.nombre}»)"
        + (
            f"; fuera por ser de otros grupos no elegidos: {otros_grupos}." if otros_grupos else "."
        ),
        "Esto compara estos dos grupos en estas filas: no prueba que el "
        "grupo cause la diferencia ni vale para otros periodos o tablas.",
    ]
    columnas = (
        Columna(columna_grupo.nombre, "texto"),
        Columna(f"media de {columna_valor.nombre}", "numero"),
        Columna(f"mediana de {columna_valor.nombre}", "numero"),
        Columna("desviación", "numero"),
        Columna("filas", "entero"),
    )

    def parcial(
        avisos: list[str], cifra: dict | None = None, sin_contraste_r: bool = False
    ) -> dict:
        filas = []
        for etiqueta in (grupo_a, grupo_b):
            if etiqueta in por_grupo:
                resumen = _resumen_grupo(por_grupo[etiqueta])
                filas.append(
                    {
                        columna_grupo.nombre: etiqueta,
                        f"media de {columna_valor.nombre}": resumen["media"],
                        f"mediana de {columna_valor.nombre}": resumen["mediana"],
                        "desviación": resumen["desviacion"],
                        "filas": resumen["filas"],
                    }
                )
        resultado = _resultado_base("cifra", f"comparar {grupo_a or '?'} y {grupo_b or '?'}")
        resultado["tabla"] = _tabla_a_dict(Tabla(columnas, filas))
        resultado["cifra"] = cifra
        resultado["avisos"] = avisos
        resultado["supuestos"] = supuestos
        resultado["filas_entrada"] = len(tabla.filas)
        resultado["filas_salida"] = len(filas)
        resultado["filas_usadas"] = usadas
        # Cuentas reconciliadas: entran = usadas + ausentes, donde
        # ausentes son los vacíos y los de otros grupos no elegidos
        # (el desglose va en los supuestos).
        resultado["ausentes"] = ausentes + otros_grupos
        # Solo el fallo de R (ausente o roto) deja un resultado
        # descriptivo enviable al dashboard, marcado sin contraste.
        # Un freno de supuestos no lleva esta marca: no es un resultado.
        resultado["sin_contraste_r"] = sin_contraste_r
        resultado["espera_r"] = sin_contraste_r
        return resultado

    if not grupo_a or not grupo_b or grupo_a == grupo_b:
        lista = ", ".join(f"«{grupo}»" for grupo in disponibles) or "ninguno con datos"
        raise ErrorPiezaBanco(
            "Elige los dos grupos que quieres comparar (con datos hay: "
            f"{lista}). Sin dos grupos no hay comparación que hacer.",
            datos=parcial([]),
        )
    for grupo in (grupo_a, grupo_b):
        if grupo not in por_grupo:
            lista = ", ".join(f"«{g}»" for g in disponibles) or "ninguno con datos"
            raise ErrorPiezaBanco(
                f"El grupo «{grupo}» no tiene filas con «{columna_valor.nombre}» "
                f"en la tabla que llega (grupos con datos: {lista}).",
                datos=parcial([]),
            )
    valores_a, valores_b = por_grupo[grupo_a], por_grupo[grupo_b]
    resumen_a, resumen_b = _resumen_grupo(valores_a), _resumen_grupo(valores_b)
    diferencia = _normalizar(float(resumen_b["media"]) - float(resumen_a["media"]))
    diferencia_porcentual = (
        _normalizar(100.0 * float(diferencia) / float(resumen_a["media"]))
        if resumen_a["media"]
        else None
    )
    # Tamaño del efecto descriptivo (también sin R): d de Cohen con
    # desviación combinada y g de Hedges con su corrección de muestra
    # pequeña. El contraste con R sigue siendo lo que da intervalo y p.
    n_a, n_b = len(valores_a), len(valores_b)
    efecto_d = None
    efecto_g = None
    if n_a > 1 and n_b > 1:
        varianza_combinada = (
            (n_a - 1) * float(resumen_a["desviacion"] or 0) ** 2
            + (n_b - 1) * float(resumen_b["desviacion"] or 0) ** 2
        ) / (n_a + n_b - 2)
        if varianza_combinada > 0:
            efecto_d = float(diferencia) / math.sqrt(varianza_combinada)
            correccion = 1 - 3 / (4 * (n_a + n_b) - 9) if (n_a + n_b) > 2 else 1.0
            efecto_g = efecto_d * correccion
    cifra_base = {
        "diferencia": diferencia,
        "diferencia_porcentual": diferencia_porcentual,
        "diferencia_medianas": _normalizar(
            float(resumen_b["mediana"]) - float(resumen_a["mediana"])
        ),
        "tamano_efecto_d": _normalizar(efecto_d) if efecto_d is not None else None,
        "tamano_efecto_g": _normalizar(efecto_g) if efecto_g is not None else None,
        f"media_{grupo_a}": resumen_a["media"],
        f"media_{grupo_b}": resumen_b["media"],
        f"filas_{grupo_a}": resumen_a["filas"],
        f"filas_{grupo_b}": resumen_b["filas"],
        "filas_usadas": usadas,
    }
    avisos: list[str] = []
    menor, mayor = sorted((len(valores_a), len(valores_b)))
    if menor and mayor >= 2 * menor:
        avisos.append(
            f"Revisa: grupos desiguales («{grupo_a}» tiene {len(valores_a)} "
            f"filas usadas y «{grupo_b}» {len(valores_b)}). La comparación "
            "sigue siendo válida con la prueba de Welch, pero el grupo "
            "pequeño manda en la precisión."
        )
    if menor < 10:
        avisos.append(
            f"Ojo: el grupo más pequeño solo tiene {menor} filas usadas. "
            "Con tan pocas, cualquier diferencia puede ser azar: no saques "
            "conclusiones firmes."
        )
    if diferencia_porcentual is None:
        avisos.append(
            f"La media de «{grupo_a}» es cero, así que la diferencia en "
            "porcentaje no se puede calcular; mira la diferencia absoluta."
        )
    supuestos.append(
        f"«{grupo_a}»: {resumen_a['filas']} filas, media "
        f"{formatear_numero_es(resumen_a['media'])}, mediana "
        f"{formatear_numero_es(resumen_a['mediana'])}. «{grupo_b}»: "
        f"{resumen_b['filas']} filas, media "
        f"{formatear_numero_es(resumen_b['media'])}, mediana "
        f"{formatear_numero_es(resumen_b['mediana'])}. Diferencia de medias "
        f"(«{grupo_b}» menos «{grupo_a}»): {formatear_numero_es(diferencia)}."
    )
    if efecto_d is not None:
        magnitud = abs(efecto_d)
        lectura = (
            "pequeña"
            if magnitud < 0.2
            else "entre pequeña y mediana"
            if magnitud < 0.5
            else "entre mediana y grande"
            if magnitud < 0.8
            else "grande"
        )
        supuestos.append(
            f"Tamaño del efecto: d = {formatear_numero_es(_normalizar(efecto_d))} "
            f"(g de Hedges = {formatear_numero_es(_normalizar(efecto_g))}), "
            f"una diferencia {lectura} comparada con la dispersión de los "
            "grupos. Es una regla orientativa: cuánto importa depende del "
            "tema y de la diferencia en unidades reales, no solo de d."
        )
    supuestos.append(
        "El contraste principal es Welch (no exige que los grupos se "
        "dispersen igual); Mann-Whitney acompaña sin suponer forma de "
        "campana y Shapiro-Wilk avisa si esa forma no encaja."
    )
    if menor < 2:
        raise ErrorPiezaBanco(
            "No se puede contrastar: un grupo tiene menos de 2 filas usadas "
            f"(«{grupo_a}»: {len(valores_a)}, «{grupo_b}»: {len(valores_b)}). "
            "Se enseñan las medias descriptivas, sin ninguna conclusión.",
            datos=parcial(avisos, cifra_base),
        )
    if (resumen_a["desviacion"] or 0) == 0 and (resumen_b["desviacion"] or 0) == 0:
        raise ErrorPiezaBanco(
            "No se puede contrastar: en los dos grupos todos los valores son "
            "iguales, así que no hay variación que comparar. Se enseñan las "
            "medias descriptivas, sin ninguna conclusión.",
            datos=parcial(avisos, cifra_base),
        )
    motor_r = contexto.get("motor_r")
    comparar_r = getattr(motor_r, "comparar_grupos", None)
    if comparar_r is None:
        raise ErrorPiezaBanco(
            "Sin contraste: falta R (R no encontrado en este equipo); "
            "las medias ya están y el resto funciona perfecto sin R. "
            "Descarga la última versión de R desde el enlace oficial de "
            "CRAN de este aviso, instálala y pulsa «Comprobar R».",
            datos=parcial(avisos, cifra_base, sin_contraste_r=True),
        )
    try:
        contraste = comparar_r(tabla, columna_grupo.nombre, columna_valor.nombre, grupo_a, grupo_b)
    except ValueError as error:
        mensaje = str(error)
        if "Se enseñan" not in mensaje:
            mensaje += (
                " Se enseñan las medias y los supuestos ya comprobados; "
                "el resto del banco sigue igual."
            )
        raise ErrorPiezaBanco(
            mensaje, datos=parcial(avisos, cifra_base, sin_contraste_r=True)
        ) from None
    cifra = dict(cifra_base)
    for clave in (
        "intervalo_min",
        "intervalo_max",
        "p_valor",
        "p_valor_mann_whitney",
        "shapiro_a",
        "shapiro_b",
    ):
        if contraste.get(clave) is not None:
            cifra[clave] = _normalizar(float(contraste[clave]))
    if cifra.get("p_valor") is not None:
        supuestos.append(
            "El valor p ("
            + formatear_p(cifra["p_valor"])
            + ") dice cuánto encajaría una diferencia así si en realidad no "
            "hubiera diferencia entre grupos; no es un veredicto de «real» "
            "o «azar» y no mide cuánto importa la diferencia."
        )
    if cifra.get("intervalo_min") is not None and cifra.get("intervalo_max") is not None:
        supuestos.append(
            "Intervalo de confianza del 95 % para la diferencia de medias: "
            f"de {formatear_numero_es(cifra['intervalo_min'])} a "
            f"{formatear_numero_es(cifra['intervalo_max'])}. Si el intervalo "
            "incluye el cero, los datos también encajan con que no haya diferencia."
        )
    for grupo, clave in ((grupo_a, "shapiro_a"), (grupo_b, "shapiro_b")):
        valor_p = cifra.get(clave)
        if valor_p is not None and float(valor_p) < 0.05:
            avisos.append(
                f"La forma de «{grupo}» no parece de campana (Shapiro-Wilk "
                f"p = {formatear_p(valor_p)}): mira también las "
                "medianas y la prueba de Mann-Whitney antes de concluir."
            )
    resultado = parcial(avisos, cifra)
    resultado["resumen"] = (
        f"diferencia {formatear_numero_es(diferencia)} "
        f"({grupo_b} − {grupo_a}) · {usadas} filas usadas"
    )
    return resultado


def _cuantil_tipo7(valores: list[float], probabilidad: float) -> float:
    """Cuantil como el de R por defecto (tipo 7), para que coincida."""
    ordenados = sorted(valores)
    if len(ordenados) == 1:
        return ordenados[0]
    posicion = (len(ordenados) - 1) * probabilidad
    bajo = math.floor(posicion)
    alto = math.ceil(posicion)
    if bajo == alto:
        return ordenados[int(posicion)]
    return ordenados[bajo] + (ordenados[alto] - ordenados[bajo]) * (posicion - bajo)


def _ejecutar_descriptivos(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    """Descriptivos de una columna numérica, en total o por grupo.

    Sin R también: media, mediana, dispersión, cuartiles, atípicos
    contados (nunca quitados) y asimetría, con ausentes reconciliados
    por grupo. Describe estas filas; no prueba causas.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna_valor = _columna_o_error(tabla, str(parametros.get("columna_valor") or ""), pieza)
    nombre_grupo = str(parametros.get("columna_grupo") or "").strip()
    columna_grupo = _columna_o_error(tabla, nombre_grupo, pieza) if nombre_grupo else None
    # Valores malos bloquean sin cifra, como en el resto del banco.
    _numeros_de(tabla, columna_valor)
    por_grupo: dict[str, list[float]] = {}
    ausentes_por_grupo: dict[str, int] = {}
    ausentes = 0
    etiqueta_de_clave: dict[Any, str] = {}
    for fila in tabla.filas:
        if columna_grupo:
            crudo_grupo = fila.get(columna_grupo.nombre)
            # Grupo por clave canónica: «05/02/2026» y «2026-02-05»
            # son el mismo grupo, no dos.
            clave_grupo = clave_canonica(crudo_grupo, columna_grupo.tipo) or ("vacio", None)
            etiqueta = etiqueta_de_clave.setdefault(clave_grupo, etiqueta_grupo(crudo_grupo))
        else:
            etiqueta = "todas las filas"
        valor = fila.get(columna_valor.nombre)
        if es_vacio(valor):
            ausentes += 1
            ausentes_por_grupo[etiqueta] = ausentes_por_grupo.get(etiqueta, 0) + 1
            por_grupo.setdefault(etiqueta, [])
            continue
        por_grupo.setdefault(etiqueta, []).append(_numero_de(valor, columna_valor))
    usadas = sum(len(valores) for valores in por_grupo.values())
    if not usadas:
        raise ErrorPiezaBanco(
            f"«{columna_valor.nombre}» no tiene ningún valor numérico en la "
            "tabla que llega, así que no hay descriptivos que calcular. "
            "Revisa la pieza anterior o elige otra columna."
        )
    etiquetas = sorted(
        por_grupo,
        key=lambda e: _clave_orden_grupo(e, columna_grupo.tipo if columna_grupo else ""),
    )
    filas: list[dict] = []
    avisos: list[str] = []
    for etiqueta in etiquetas:
        valores = por_grupo[etiqueta]
        if not valores:
            filas.append(
                {
                    "grupo": etiqueta,
                    "filas usadas": 0,
                    "ausentes": ausentes_por_grupo.get(etiqueta, 0),
                    "media": None,
                    "mediana": None,
                    "desviación": None,
                    "mínimo": None,
                    "cuartil 1": None,
                    "cuartil 3": None,
                    "máximo": None,
                    "rango intercuartílico": None,
                    "atípicos": 0,
                    "asimetría": None,
                }
            )
            avisos.append(
                f"El grupo «{etiqueta}» no tiene valores de "
                f"«{columna_valor.nombre}»: sale en la tabla con sus "
                "ausentes contados y sin cifras inventadas."
            )
            continue
        media = statistics.fmean(valores)
        desviacion = statistics.stdev(valores) if len(valores) > 1 else None
        q1 = _cuantil_tipo7(valores, 0.25)
        q3 = _cuantil_tipo7(valores, 0.75)
        rango_iqr = q3 - q1
        atipicos = sum(1 for v in valores if v < q1 - 1.5 * rango_iqr or v > q3 + 1.5 * rango_iqr)
        asimetria = None
        if len(valores) >= 3 and desviacion:
            momento = math.fsum((v - media) ** 3 for v in valores) / len(valores)
            asimetria = momento / (statistics.pstdev(valores) ** 3)
        filas.append(
            {
                "grupo": etiqueta,
                "filas usadas": len(valores),
                "ausentes": ausentes_por_grupo.get(etiqueta, 0),
                "media": _normalizar(media),
                "mediana": _normalizar(statistics.median(valores)),
                "desviación": _normalizar(desviacion) if desviacion is not None else None,
                "mínimo": _normalizar(min(valores)),
                "cuartil 1": _normalizar(q1),
                "cuartil 3": _normalizar(q3),
                "máximo": _normalizar(max(valores)),
                "rango intercuartílico": _normalizar(rango_iqr),
                "atípicos": atipicos,
                "asimetría": _normalizar(asimetria) if asimetria is not None else None,
            }
        )
        if atipicos:
            avisos.append(
                f"En «{etiqueta}» hay {atipicos} "
                f"{'valor atípico' if atipicos == 1 else 'valores atípicos'} "
                "(fuera de 1,5 veces el rango intercuartílico): se cuentan, "
                "no se quitan; la media los nota más que la mediana."
            )
        if asimetria is not None and abs(asimetria) > 1:
            avisos.append(
                f"«{etiqueta}» está muy torcido hacia "
                f"{'los valores altos' if asimetria > 0 else 'los valores bajos'} "
                f"(asimetría {formatear_numero_es(_normalizar(asimetria))}): "
                "la mediana describe mejor el centro que la media."
            )
        if len(valores) < 10:
            avisos.append(
                f"Ojo: «{etiqueta}» solo tiene {len(valores)} "
                f"{'fila usada' if len(valores) == 1 else 'filas usadas'}; "
                "sus descriptivos describen esas filas y poco más."
            )
    if ausentes:
        avisos.insert(
            0,
            f"Se han usado {usadas} de {len(tabla.filas)} filas: {ausentes} "
            f"{'tiene' if ausentes == 1 else 'tienen'} «{columna_valor.nombre}» "
            "vacío y "
            f"{'queda fuera, contada' if ausentes == 1 else 'quedan fuera, contadas'} "
            "en la columna «ausentes» de su grupo.",
        )
    columnas = (
        Columna("grupo", "texto"),
        Columna("filas usadas", "entero"),
        Columna("ausentes", "entero"),
        Columna("media", "numero"),
        Columna("mediana", "numero"),
        Columna("desviación", "numero"),
        Columna("mínimo", "numero"),
        Columna("cuartil 1", "numero"),
        Columna("cuartil 3", "numero"),
        Columna("máximo", "numero"),
        Columna("rango intercuartílico", "numero"),
        Columna("atípicos", "entero"),
        Columna("asimetría", "numero"),
    )
    resultado = _resultado_base(
        "tabla",
        f"descriptivos de {columna_valor.nombre}"
        + (f" por {columna_grupo.nombre}" if columna_grupo else "")
        + f" · {usadas} filas usadas",
    )
    resultado["tabla"] = _tabla_a_dict(Tabla(columnas, filas))
    primera = filas[0] if len(filas) == 1 else {}
    resultado["cifra"] = {
        "media": primera.get("media"),
        "mediana": primera.get("mediana"),
        "desviacion": primera.get("desviación"),
        "grupos": len(filas),
        "filas_usadas": usadas,
    }
    resultado["avisos"] = avisos
    resultado["supuestos"] = [
        f"Filas que llegan: {len(tabla.filas)}; usadas: {usadas}; fuera "
        f"por «{columna_valor.nombre}» vacío: {ausentes}.",
        "Esto describe estas filas: no prueba causas ni vale para otros "
        "periodos. La media se mueve con los extremos; la mediana, menos.",
    ]
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(filas)
    resultado["filas_usadas"] = usadas
    resultado["ausentes"] = ausentes
    return resultado


def _ejecutar_frecuencias(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    """Frecuencias y proporciones de una columna, sin R también.

    El porcentaje principal reparte solo las filas con valor (el
    denominador se dice); el porcentaje del total incluye los
    ausentes, que salen como fila «sin valor» contada, nunca tirada.
    """
    tabla = _entrada_tabla(entradas, pieza)
    columna = _columna_o_error(tabla, str(pieza.parametros.get("columna") or ""), pieza)
    conteos: dict[str, int] = {}
    etiqueta_de_clave: dict[Any, str] = {}
    ausentes = 0
    for fila in tabla.filas:
        valor = fila.get(columna.nombre)
        if es_vacio(valor):
            ausentes += 1
            continue
        # Mismo valor según el tipo, misma frecuencia: 1, «1.0» y
        # «01» en número; dos formatos de la misma fecha; el correo
        # con otra capitalización.
        clave = clave_canonica(valor, columna.tipo) or ("vacio", None)
        etiqueta = etiqueta_de_clave.setdefault(clave, etiqueta_grupo(valor))
        conteos[etiqueta] = conteos.get(etiqueta, 0) + 1
    usadas = sum(conteos.values())
    if not usadas:
        raise ErrorPiezaBanco(
            f"«{columna.nombre}» está vacía en todas las filas que llegan, "
            "así que no hay frecuencias que contar. Revisa la pieza "
            "anterior o elige otra columna."
        )
    ordenadas = sorted(
        conteos.items(), key=lambda par: (-par[1], _clave_orden_grupo(par[0], columna.tipo))
    )
    filas: list[dict] = []
    acumulado = 0.0
    for etiqueta, cuenta in ordenadas:
        porcentaje = 100.0 * cuenta / usadas
        acumulado += porcentaje
        filas.append(
            {
                columna.nombre: etiqueta,
                "filas": cuenta,
                "porcentaje": _normalizar(porcentaje),
                "porcentaje del total": _normalizar(100.0 * cuenta / len(tabla.filas)),
                "porcentaje acumulado": _normalizar(acumulado),
            }
        )
    if ausentes:
        filas.append(
            {
                columna.nombre: "sin valor",
                "filas": ausentes,
                "porcentaje": None,
                "porcentaje del total": _normalizar(100.0 * ausentes / len(tabla.filas)),
                "porcentaje acumulado": None,
            }
        )
    avisos: list[str] = []
    if ausentes:
        avisos.append(
            f"De {len(tabla.filas)} filas, {ausentes} "
            f"{'tiene' if ausentes == 1 else 'tienen'} "
            f"«{columna.nombre}» vacío: salen como «sin valor» y el "
            "«porcentaje» reparte solo las filas con valor; el "
            "«porcentaje del total» las incluye."
        )
    if len(conteos) > 20:
        avisos.append(
            f"Hay {len(conteos)} valores distintos: la tabla es larga y "
            "cada porcentaje es pequeño. Agrupar antes puede ayudar a leerla."
        )
    if len(conteos) == 1:
        avisos.append(
            f"«{columna.nombre}» solo tiene un valor con datos "
            f"(«{ordenadas[0][0]}»): no hay nada que repartir."
        )
    columnas = (
        Columna(columna.nombre, "texto"),
        Columna("filas", "entero"),
        Columna("porcentaje", "numero"),
        Columna("porcentaje del total", "numero"),
        Columna("porcentaje acumulado", "numero"),
    )
    resultado = _resultado_base(
        "tabla", f"frecuencias de {columna.nombre} · {len(conteos)} valores"
    )
    resultado["tabla"] = _tabla_a_dict(Tabla(columnas, filas))
    resultado["cifra"] = {
        "categorias": len(conteos),
        "filas_usadas": usadas,
        "porcentaje_mayor": filas[0]["porcentaje"] if filas else None,
    }
    resultado["avisos"] = avisos
    resultado["supuestos"] = [
        f"Filas que llegan: {len(tabla.filas)}; con valor: {usadas}; "
        f"sin valor: {ausentes}. «Porcentaje» reparte las {usadas} con "
        "valor; «porcentaje del total» reparte todas las que llegan.",
        "Esto cuenta estas filas: no prueba causas ni vale para otros periodos.",
    ]
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(filas)
    resultado["filas_usadas"] = usadas
    resultado["ausentes"] = ausentes
    return resultado


def _ejecutar_contingencia(pieza: PiezaBanco, entradas: list[dict], contexto: dict) -> dict:
    """Cruce de dos columnas: conteos, supuestos y contraste con R.

    La tabla de conteos, los esperados, el estadístico chi-cuadrado y
    la V de Cramér se calculan aquí (descriptivos, también sin R); el
    valor p lo da R (chi-cuadrado o Fisher, con p simulado y semilla
    visible cuando los esperados son pequeños). Sin R queda en espera
    en ámbar, enviable sin valor p inventado.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna_filas = _columna_o_error(tabla, str(parametros.get("columna_filas") or ""), pieza)
    columna_columnas = _columna_o_error(tabla, str(parametros.get("columna_columnas") or ""), pieza)
    metodo = str(parametros.get("metodo") or "auto")
    semilla = semilla_de(pieza)
    conteos: dict[tuple[str, str], int] = {}
    registro_filas: dict = {}
    registro_columnas: dict = {}
    ausentes_filas = 0
    ausentes_columnas = 0
    ausentes_ambas = 0
    for fila in tabla.filas:
        valor_fila = fila.get(columna_filas.nombre)
        valor_columna = fila.get(columna_columnas.nombre)
        if es_vacio(valor_fila) and es_vacio(valor_columna):
            ausentes_ambas += 1
            continue
        if es_vacio(valor_fila):
            ausentes_filas += 1
            continue
        if es_vacio(valor_columna):
            ausentes_columnas += 1
            continue
        clave = (
            etiqueta_canonica(valor_fila, columna_filas.tipo, registro_filas),
            etiqueta_canonica(valor_columna, columna_columnas.tipo, registro_columnas),
        )
        conteos[clave] = conteos.get(clave, 0) + 1
    ausentes = ausentes_filas + ausentes_columnas + ausentes_ambas
    usadas = sum(conteos.values())
    categorias_fila = sorted(
        {clave[0] for clave in conteos},
        key=lambda e: _clave_orden_grupo(e, columna_filas.tipo),
    )
    categorias_columna = sorted(
        {clave[1] for clave in conteos},
        key=lambda e: _clave_orden_grupo(e, columna_columnas.tipo),
    )
    supuestos: list[str] = [
        f"Filas que llegan: {len(tabla.filas)}; usadas en el cruce: "
        f"{usadas}; fuera por valor vacío: {ausentes} "
        f"({ausentes_filas} sin «{columna_filas.nombre}», "
        f"{ausentes_columnas} sin «{columna_columnas.nombre}» y "
        f"{ausentes_ambas} sin ninguna de las dos).",
        "Cada fila debe ser una observación independiente: si la misma "
        "persona o pedido sale repetido, el contraste exagera la certeza.",
        "Esto cruza estas filas: una asociación no prueba que una "
        "columna cause la otra ni vale para otros periodos.",
    ]

    def tabla_matriz() -> dict:
        nombres_usados = {columna_filas.nombre}
        nombres_columna: dict[str, str] = {}
        for categoria in categorias_columna:
            nombre = categoria
            while nombre in nombres_usados:
                nombre = f"{nombre} (columna)"
            nombres_usados.add(nombre)
            nombres_columna[categoria] = nombre
        nombre_total = "total"
        while nombre_total in nombres_usados:
            nombre_total = f"{nombre_total} (suma)"
        filas_matriz: list[dict] = []
        for categoria_fila in categorias_fila:
            fila_matriz: dict[str, Any] = {columna_filas.nombre: categoria_fila}
            total_fila = 0
            for categoria_columna in categorias_columna:
                cuenta = conteos.get((categoria_fila, categoria_columna), 0)
                fila_matriz[nombres_columna[categoria_columna]] = cuenta
                total_fila += cuenta
            fila_matriz[nombre_total] = total_fila
            filas_matriz.append(fila_matriz)
        fila_total: dict[str, Any] = {columna_filas.nombre: nombre_total}
        for categoria_columna in categorias_columna:
            fila_total[nombres_columna[categoria_columna]] = sum(
                conteos.get((cf, categoria_columna), 0) for cf in categorias_fila
            )
        fila_total[nombre_total] = usadas
        filas_matriz.append(fila_total)
        columnas_matriz = (
            (Columna(columna_filas.nombre, "texto"),)
            + tuple(Columna(nombres_columna[c], "entero") for c in categorias_columna)
            + (Columna(nombre_total, "entero"),)
        )
        return _tabla_a_dict(Tabla(columnas_matriz, filas_matriz))

    def parcial(avisos: list[str], cifra: dict | None, sin_contraste_r: bool = False) -> dict:
        resultado = _resultado_base(
            "tabla",
            f"cruce {columna_filas.nombre} × {columna_columnas.nombre} · {usadas} filas usadas",
        )
        resultado["tabla"] = tabla_matriz() if categorias_fila and categorias_columna else None
        resultado["cifra"] = cifra
        resultado["avisos"] = avisos
        resultado["supuestos"] = supuestos
        resultado["filas_entrada"] = len(tabla.filas)
        resultado["filas_salida"] = len(categorias_fila) + 1 if categorias_fila else 0
        resultado["filas_usadas"] = usadas
        resultado["ausentes"] = ausentes
        resultado["sin_contraste_r"] = sin_contraste_r
        resultado["espera_r"] = sin_contraste_r
        resultado["semilla"] = semilla
        return resultado

    if len(categorias_fila) < 2 or len(categorias_columna) < 2:
        raise ErrorPiezaBanco(
            "No hay cruce que contrastar: hacen falta al menos dos valores "
            f"con datos en cada columna (en «{columna_filas.nombre}» hay "
            f"{len(categorias_fila)} y en «{columna_columnas.nombre}» "
            f"{len(categorias_columna)}). Se enseñan los conteos, sin conclusión.",
            datos=parcial([], {"filas_usadas": usadas}),
        )
    totales_fila = {
        cf: sum(conteos.get((cf, cc), 0) for cc in categorias_columna) for cf in categorias_fila
    }
    totales_columna = {
        cc: sum(conteos.get((cf, cc), 0) for cf in categorias_fila) for cc in categorias_columna
    }
    esperados = {
        (cf, cc): totales_fila[cf] * totales_columna[cc] / usadas
        for cf in categorias_fila
        for cc in categorias_columna
    }
    esperado_minimo = min(esperados.values())
    celdas_pequenas = sum(1 for esperado in esperados.values() if esperado < 5)
    chi_cuadrado = math.fsum(
        (conteos.get(clave, 0) - esperado) ** 2 / esperado for clave, esperado in esperados.items()
    )
    grados = (len(categorias_fila) - 1) * (len(categorias_columna) - 1)
    cramer_v = math.sqrt(
        chi_cuadrado / (usadas * min(len(categorias_fila) - 1, len(categorias_columna) - 1))
    )
    es_2x2 = len(categorias_fila) == 2 and len(categorias_columna) == 2
    if metodo == "auto":
        metodo_efectivo = "fisher" if es_2x2 and esperado_minimo < 5 else "chi_cuadrado"
    else:
        metodo_efectivo = metodo
    simular = (metodo_efectivo == "chi_cuadrado" and esperado_minimo < 5) or (
        metodo_efectivo == "fisher" and not es_2x2
    )
    avisos: list[str] = []
    if celdas_pequenas:
        avisos.append(
            f"Revisa: {celdas_pequenas} de {len(esperados)} celdas esperarían "
            f"menos de 5 filas si no hubiera asociación (la menor, "
            f"{formatear_numero_es(_normalizar(esperado_minimo))}). Por eso "
            + (
                "se usa Fisher, que no depende de esa aproximación."
                if metodo_efectivo == "fisher" and not simular
                else f"el valor p se simula con semilla {semilla} "
                f"(misma semilla y mismos datos, mismo p)."
            )
        )
    if usadas < 20:
        avisos.append(
            f"Ojo: el cruce solo usa {usadas} filas; cualquier asociación "
            "puede ser azar: no saques conclusiones firmes."
        )
    supuestos.append(
        f"Esperado mínimo si no hubiera asociación: "
        f"{formatear_numero_es(_normalizar(esperado_minimo))}; celdas con "
        f"esperado menor que 5: {celdas_pequenas} de {len(esperados)}. "
        f"Chi-cuadrado (sin corrección de Yates): "
        f"{formatear_numero_es(_normalizar(chi_cuadrado))} con {grados} "
        f"{'grado' if grados == 1 else 'grados'} de libertad. "
        f"V de Cramér: {formatear_numero_es(_normalizar(cramer_v))} "
        "(0 = sin asociación en estas filas, 1 = asociación total; "
        "cuánto importa depende del tema, no solo del número)."
    )
    if simular:
        supuestos.append(
            f"El valor p se simula en R con semilla {semilla}: repetir con "
            "la misma semilla y los mismos datos da el mismo p."
        )
    cifra_base: dict[str, Any] = {
        "chi_cuadrado": _normalizar(chi_cuadrado),
        "grados_libertad": grados,
        "cramer_v": _normalizar(cramer_v),
        "esperado_minimo": _normalizar(esperado_minimo),
        "celdas_esperado_menor_5": celdas_pequenas,
        "filas_usadas": usadas,
        "semilla": semilla,
    }
    motor_r = contexto.get("motor_r")
    contingencia_r = getattr(motor_r, "contingencia", None)
    if contingencia_r is None:
        raise ErrorPiezaBanco(
            "Sin contraste: falta R (R no encontrado en este equipo); "
            "los conteos ya están y el resto funciona perfecto sin R. "
            "Descarga la última versión de R desde el enlace oficial de "
            "CRAN de este aviso, instálala y pulsa «Comprobar R».",
            datos=parcial(avisos, cifra_base, sin_contraste_r=True),
        )
    try:
        contraste = contingencia_r(
            tabla,
            columna_filas.nombre,
            columna_columnas.nombre,
            metodo_efectivo,
            simular,
            semilla,
        )
    except ValueError as error:
        mensaje = str(error)
        if "Se enseñan" not in mensaje:
            mensaje += (
                " Se enseñan los conteos y los supuestos ya comprobados; "
                "el resto del banco sigue igual."
            )
        raise ErrorPiezaBanco(
            mensaje, datos=parcial(avisos, cifra_base, sin_contraste_r=True)
        ) from None
    cifra = dict(cifra_base)
    if contraste.get("p_valor") is not None:
        cifra["p_valor"] = _normalizar(float(contraste["p_valor"]))
        nombre_metodo = "Fisher" if metodo_efectivo == "fisher" else "chi-cuadrado"
        supuestos.append(
            f"Contraste {nombre_metodo}"
            + (" con p simulado" if simular else "")
            + f": valor p = {formatear_p(cifra['p_valor'])}. Dice "
            "cuánto encajaría un cruce así si en realidad no hubiera "
            "asociación; no es un veredicto de «real» o «azar» y no mide "
            "cuánto importa la asociación (para eso mira los conteos, los "
            "porcentajes y la V de Cramér)."
        )
    return parcial(avisos, cifra)


def _pares_dos_columnas(
    tabla: Tabla, columna_x: Columna, columna_y: Columna
) -> tuple[list[tuple[dict, float, float]], int, int, int]:
    """Pares completos de dos columnas numéricas, ausentes reconciliados.

    Un valor no vacío que no es número bloquea sin cifra, como en el
    resto del banco. Devuelve pares y ausentes solo-x, solo-y y ambas.
    """
    pares: list[tuple[dict, float, float]] = []
    ausentes_x = ausentes_y = ausentes_ambas = 0
    malos_x: list[Any] = []
    malos_y: list[Any] = []
    for fila in tabla.filas:
        valor_x, valor_y = fila.get(columna_x.nombre), fila.get(columna_y.nombre)
        numero_x = numero_y = None
        if not es_vacio(valor_x):
            try:
                numero_x = _numero_de(valor_x, columna_x)
            except ValueError:
                malos_x.append(valor_x)
        if not es_vacio(valor_y):
            try:
                numero_y = _numero_de(valor_y, columna_y)
            except ValueError:
                malos_y.append(valor_y)
        if es_vacio(valor_x) and es_vacio(valor_y):
            ausentes_ambas += 1
        elif es_vacio(valor_x):
            ausentes_x += 1
        elif es_vacio(valor_y):
            ausentes_y += 1
        elif numero_x is not None and numero_y is not None:
            pares.append((fila, numero_x, numero_y))
    if malos_x:
        raise ErrorPiezaBanco(
            str(error_valores_que_no_encajan(columna_x.nombre, malos_x, _tipo_numerico(columna_x)))
        )
    if malos_y:
        raise ErrorPiezaBanco(
            str(error_valores_que_no_encajan(columna_y.nombre, malos_y, _tipo_numerico(columna_y)))
        )
    return pares, ausentes_x, ausentes_y, ausentes_ambas


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    """Coeficiente de Pearson, o ``None`` si una columna es constante."""
    media_x, media_y = statistics.fmean(xs), statistics.fmean(ys)
    sxx = math.fsum((x - media_x) ** 2 for x in xs)
    syy = math.fsum((y - media_y) ** 2 for y in ys)
    if sxx <= 0 or syy <= 0:
        return None
    return math.fsum(
        (x - media_x) * (y - media_y) for x, y in zip(xs, ys, strict=True)
    ) / math.sqrt(sxx * syy)


def _rangos(valores: list[float]) -> list[float]:
    """Rangos con empates promediados, como R (para Spearman)."""
    orden = sorted(range(len(valores)), key=lambda i: valores[i])
    rangos = [0.0] * len(valores)
    i = 0
    while i < len(orden):
        j = i
        while j + 1 < len(orden) and valores[orden[j + 1]] == valores[orden[i]]:
            j += 1
        rango_medio = (i + j) / 2 + 1
        for k in range(i, j + 1):
            rangos[orden[k]] = rango_medio
        i = j + 1
    return rangos


def _ols(diseno: list[list[float]], y: list[float]) -> list[float] | None:
    """Mínimos cuadrados por QR (Gram-Schmidt modificado).

    Devuelve los coeficientes, o ``None`` si el diseño es singular
    (una columna es combinación exacta de otras o constante): ahí no
    hay coeficientes únicos que enseñar y no se inventan.
    """
    n = len(y)
    k = len(diseno[0]) if diseno else 0
    columnas = [[diseno[i][j] for i in range(n)] for j in range(k)]
    q: list[list[float]] = []
    r = [[0.0] * k for _ in range(k)]
    for j in range(k):
        vector = list(columnas[j])
        norma_original = math.sqrt(math.fsum(v * v for v in vector))
        for i in range(j):
            r[i][j] = math.fsum(q[i][t] * vector[t] for t in range(n))
            vector = [vector[t] - r[i][j] * q[i][t] for t in range(n)]
        norma = math.sqrt(math.fsum(v * v for v in vector))
        if norma <= 1e-10 * max(norma_original, 1.0):
            return None
        r[j][j] = norma
        q.append([v / norma for v in vector])
    qty = [math.fsum(q[j][t] * y[t] for t in range(n)) for j in range(k)]
    coeficientes = [0.0] * k
    for j in range(k - 1, -1, -1):
        resto = qty[j] - math.fsum(r[j][m] * coeficientes[m] for m in range(j + 1, k))
        coeficientes[j] = resto / r[j][j]
    return coeficientes


def _ajustados(diseno: list[list[float]], coeficientes: list[float]) -> list[float]:
    return [
        math.fsum(fila[j] * coeficientes[j] for j in range(len(coeficientes))) for fila in diseno
    ]


def _espera_r(parcial: dict, mensaje: str) -> ErrorPiezaBanco:
    """Error de espera en ámbar: descriptivo hecho, contraste con R."""
    return ErrorPiezaBanco(mensaje, datos=parcial)


def _ejecutar_correlacion(pieza: PiezaBanco, entradas: list[dict], contexto: dict) -> dict:
    """Correlación Pearson/Spearman con supuestos y n usado.

    El coeficiente se calcula en la pieza (descriptivo); el intervalo
    (Pearson) y el valor p los da R. Sin R queda en espera en ámbar,
    enviable sin intervalo ni p inventado.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna_x = _columna_o_error(tabla, str(parametros.get("columna_x") or ""), pieza)
    columna_y = _columna_o_error(tabla, str(parametros.get("columna_y") or ""), pieza)
    metodo = str(parametros.get("metodo") or "ambos")
    pares, ausentes_x, ausentes_y, ausentes_ambas = _pares_dos_columnas(tabla, columna_x, columna_y)
    ausentes = ausentes_x + ausentes_y + ausentes_ambas
    xs = [par[1] for par in pares]
    ys = [par[2] for par in pares]
    n = len(pares)
    supuestos: list[str] = [
        f"Filas que llegan: {len(tabla.filas)}; usadas (con las dos "
        f"columnas): {n}; fuera por valor vacío: {ausentes} "
        f"({ausentes_x} sin «{columna_x.nombre}», {ausentes_y} sin "
        f"«{columna_y.nombre}» y {ausentes_ambas} sin ninguna de las dos).",
        "Cada fila debe ser una observación independiente: si la misma "
        "persona o pedido sale repetido, el contraste exagera la certeza.",
        "Correlación no es causa: que dos columnas suban a la vez no "
        "prueba que una mueva a la otra; puede haber una tercera detrás.",
    ]
    contraste_r: dict[str, float] = {}

    def parcial(avisos: list[str], cifra: dict | None, sin_contraste_r: bool = False) -> dict:
        filas = []
        if metodo in ("ambos", "pearson") and cifra and cifra.get("pearson_r") is not None:
            filas.append(
                {
                    "método": "Pearson",
                    "coeficiente": cifra["pearson_r"],
                    "filas usadas": n,
                    "intervalo mínimo": (
                        _normalizar(contraste_r["pearson_intervalo_min"])
                        if "pearson_intervalo_min" in contraste_r
                        else None
                    ),
                    "intervalo máximo": (
                        _normalizar(contraste_r["pearson_intervalo_max"])
                        if "pearson_intervalo_max" in contraste_r
                        else None
                    ),
                    "valor p": (
                        _normalizar(contraste_r["pearson_p"])
                        if "pearson_p" in contraste_r
                        else None
                    ),
                }
            )
        if metodo in ("ambos", "spearman") and cifra and cifra.get("spearman_rho") is not None:
            filas.append(
                {
                    "método": "Spearman",
                    "coeficiente": cifra["spearman_rho"],
                    "filas usadas": n,
                    "intervalo mínimo": None,
                    "intervalo máximo": None,
                    "valor p": (
                        _normalizar(contraste_r["spearman_p"])
                        if "spearman_p" in contraste_r
                        else None
                    ),
                }
            )
        columnas = (
            Columna("método", "texto"),
            Columna("coeficiente", "numero"),
            Columna("filas usadas", "entero"),
            Columna("intervalo mínimo", "numero"),
            Columna("intervalo máximo", "numero"),
            Columna("valor p", "numero"),
        )
        resultado = _resultado_base(
            "tabla",
            f"correlación {columna_x.nombre} × {columna_y.nombre} · {n} filas usadas",
        )
        resultado["tabla"] = _tabla_a_dict(Tabla(columnas, filas)) if filas else None
        resultado["cifra"] = cifra
        resultado["avisos"] = avisos
        resultado["supuestos"] = supuestos
        resultado["filas_entrada"] = len(tabla.filas)
        resultado["filas_salida"] = len(filas)
        resultado["filas_usadas"] = n
        resultado["ausentes"] = ausentes
        resultado["sin_contraste_r"] = sin_contraste_r
        resultado["espera_r"] = sin_contraste_r
        resultado["semilla"] = semilla_de(pieza)
        return resultado

    if n < 3:
        raise ErrorPiezaBanco(
            f"No hay correlación que calcular: solo {n} "
            f"{'fila tiene' if n == 1 else 'filas tienen'} las dos columnas "
            "y hacen falta al menos 3. Se enseñan las cuentas, sin conclusión.",
            datos=parcial([], {"filas_usadas": n}),
        )
    r_pearson = _pearson(xs, ys)
    if r_pearson is None:
        constante = columna_x.nombre if len(set(xs)) == 1 else columna_y.nombre
        raise ErrorPiezaBanco(
            f"No hay correlación que calcular: «{constante}» vale lo mismo "
            "en todas las filas usadas, así que no sube ni baja con nada. "
            "Se enseñan las cuentas, sin conclusión.",
            datos=parcial([], {"filas_usadas": n}),
        )
    rho = _pearson(_rangos(xs), _rangos(ys))
    cifra: dict[str, Any] = {"filas_usadas": n}
    if metodo in ("ambos", "pearson"):
        cifra["pearson_r"] = _normalizar(r_pearson)
    if metodo in ("ambos", "spearman") and rho is not None:
        cifra["spearman_rho"] = _normalizar(rho)
    avisos: list[str] = []
    if n < 10:
        avisos.append(
            f"Ojo: la correlación solo usa {n} filas; con tan pocas, un "
            "coeficiente alto puede ser azar: no saques conclusiones firmes."
        )
    empates = (n - len(set(xs))) + (n - len(set(ys)))
    if metodo in ("ambos", "spearman") and empates:
        avisos.append(
            "Hay valores repetidos (empates): Spearman los promedia en el "
            "rango y su valor p en R es aproximado, no exacto."
        )
    for nombre, valores in ((columna_x.nombre, xs), (columna_y.nombre, ys)):
        if n > 2 and statistics.pstdev(valores) > 0:
            media = statistics.fmean(valores)
            desviacion = statistics.pstdev(valores)
            extremos = sum(1 for v in valores if abs(v - media) > 3 * desviacion)
            if extremos:
                avisos.append(
                    f"Revisa: «{nombre}» tiene {extremos} "
                    f"{'valor extremo' if extremos == 1 else 'valores extremos'} "
                    "(a más de 3 desviaciones de su media). Pearson los nota "
                    "mucho; mira la dispersión con recta antes de concluir."
                )
    magnitud = abs(r_pearson)
    lectura = (
        "casi nula"
        if magnitud < 0.1
        else "débil"
        if magnitud < 0.3
        else "moderada"
        if magnitud < 0.5
        else "fuerte"
        if magnitud < 0.8
        else "muy fuerte"
    )
    supuestos.append(
        f"Pearson r = {formatear_numero_es(_normalizar(r_pearson))} con "
        f"{n} filas: relación en línea recta {lectura} en estas filas "
        "(regla orientativa; cuánto importa depende del tema). Pearson "
        "supone una relación recta y lo mueven los valores extremos."
    )
    if rho is not None and metodo in ("ambos", "spearman"):
        supuestos.append(
            f"Spearman rho = {formatear_numero_es(_normalizar(rho))}: la "
            "misma cuenta sobre rangos, así que mide si una sube cuando "
            "la otra sube aunque no sea en línea recta, y los extremos "
            "pesan menos. R no da intervalo para Spearman aquí; no se inventa."
        )
    motor_r = contexto.get("motor_r")
    correlacion_r = getattr(motor_r, "correlacion", None)
    if correlacion_r is None:
        raise _espera_r(
            parcial(avisos, cifra, sin_contraste_r=True),
            "Sin contraste: falta R (R no encontrado en este equipo); "
            "el coeficiente ya está y el resto funciona perfecto sin R. "
            "Descarga la última versión de R desde el enlace oficial de "
            "CRAN de este aviso, instálala y pulsa «Comprobar R».",
        )
    try:
        contraste_r.update(correlacion_r(tabla, columna_x.nombre, columna_y.nombre, metodo))
    except ValueError as error:
        mensaje = str(error)
        if "Se enseñan" not in mensaje:
            mensaje += (
                " Se enseñan el coeficiente y los supuestos ya comprobados; "
                "el resto del banco sigue igual."
            )
        raise ErrorPiezaBanco(mensaje, datos=parcial(avisos, cifra, sin_contraste_r=True)) from None
    if "pearson_intervalo_min" in contraste_r and "pearson_intervalo_max" in contraste_r:
        cifra["intervalo_min"] = _normalizar(contraste_r["pearson_intervalo_min"])
        cifra["intervalo_max"] = _normalizar(contraste_r["pearson_intervalo_max"])
        supuestos.append(
            "Intervalo de confianza del 95 % para Pearson: de "
            f"{formatear_numero_es(cifra['intervalo_min'])} a "
            f"{formatear_numero_es(cifra['intervalo_max'])}. Si el intervalo "
            "incluye el cero, los datos también encajan con que no haya relación."
        )
    for clave, nombre in (("pearson_p", "Pearson"), ("spearman_p", "Spearman")):
        if clave in contraste_r:
            cifra[f"p_valor_{clave.split('_')[0]}"] = _normalizar(contraste_r[clave])
            supuestos.append(
                f"Valor p de {nombre} = "
                f"{formatear_p(_normalizar(contraste_r[clave]))}: dice "
                "cuánto encajaría un coeficiente así si en realidad no "
                "hubiera relación; no es un veredicto de «real» o «azar»."
            )
    return parcial(avisos, cifra)


def _ejecutar_regresion(pieza: PiezaBanco, entradas: list[dict], contexto: dict) -> dict:
    """Regresión lineal construible por variables, simple o múltiple.

    Coeficientes, R² y residuos fila a fila se calculan en la pieza
    (la tabla que pasa son los residuos, para inspeccionarlos y para
    el gráfico de residuos); errores estándar, t y valores p los da
    R con ``lm``. Sin R queda en espera en ámbar, enviable sin
    contraste inventado. Avisos de supuestos calculados, no inventados:
    colinealidad (VIF), residuos extremos y rangos de extrapolación.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    respuesta = _columna_o_error(tabla, str(parametros.get("columna_respuesta") or ""), pieza)
    predictoras = [_columna_o_error(tabla, nombre, pieza) for nombre in columnas_predictoras(pieza)]
    columnas = [respuesta, *predictoras]
    for columna in columnas:
        _numeros_de(tabla, columna)  # valores malos bloquean sin cifra
    usadas_filas: list[tuple[int, list[float]]] = []
    ausentes_por_columna = {columna.nombre: 0 for columna in columnas}
    for indice, fila in enumerate(tabla.filas, start=1):
        valores: list[float] = []
        completa = True
        for columna in columnas:
            valor = fila.get(columna.nombre)
            if es_vacio(valor):
                ausentes_por_columna[columna.nombre] += 1
                completa = False
            else:
                valores.append(_numero_de(valor, columna))
        if completa:
            usadas_filas.append((indice, valores))
    n = len(usadas_filas)
    ausentes = len(tabla.filas) - n
    k = len(predictoras) + 1
    detalle_ausentes = ", ".join(
        f"{cuantos} sin «{nombre}»" for nombre, cuantos in ausentes_por_columna.items() if cuantos
    )
    supuestos: list[str] = [
        f"Filas que llegan: {len(tabla.filas)}; usadas (con todas las "
        f"columnas del modelo): {n}; fuera por valor vacío: {ausentes}"
        + (f" ({detalle_ausentes})" if detalle_ausentes else "")
        + ".",
        "El modelo supone que «"
        + respuesta.nombre
        + "» se mueve en línea recta con "
        + ", ".join(f"«{c.nombre}»" for c in predictoras)
        + ", que cada fila es independiente y, para los valores p e "
        "intervalos de R, que los residuos tienen forma de campana y "
        "dispersión parecida en todo el rango. Mira el gráfico de "
        "residuos: un embudo o una curva dicen que eso no se cumple.",
        "Regresión no es causa: un coeficiente dice cuánto se mueve «"
        + respuesta.nombre
        + "» en estas filas cuando la otra columna sube una unidad y "
        "las demás se quedan; no prueba que la mueva.",
    ]
    contraste_r: dict[str, float] = {}
    coeficientes: list[float] = []

    def parcial(
        avisos: list[str],
        cifra: dict | None,
        tabla_residuos: dict | None = None,
        sin_contraste_r: bool = False,
    ) -> dict:
        filas_coef = []
        terminos = ["constante", *[c.nombre for c in predictoras]]
        for i, termino in enumerate(terminos):
            if i >= len(coeficientes):
                break
            filas_coef.append(
                {
                    "término": termino,
                    "coeficiente": _normalizar(coeficientes[i]),
                    "error estándar": (
                        _normalizar(contraste_r[f"coef_{i}_error"])
                        if f"coef_{i}_error" in contraste_r
                        else None
                    ),
                    "t": (
                        _normalizar(contraste_r[f"coef_{i}_t"])
                        if f"coef_{i}_t" in contraste_r
                        else None
                    ),
                    "valor p": (
                        _normalizar(contraste_r[f"coef_{i}_p"])
                        if f"coef_{i}_p" in contraste_r
                        else None
                    ),
                }
            )
        resultado = _resultado_base(
            "tabla",
            f"regresión de {respuesta.nombre} · {n} filas usadas",
        )
        resultado["tabla"] = tabla_residuos
        resultado["tabla_coeficientes"] = (
            _tabla_a_dict(
                Tabla(
                    (
                        Columna("término", "texto"),
                        Columna("coeficiente", "numero"),
                        Columna("error estándar", "numero"),
                        Columna("t", "numero"),
                        Columna("valor p", "numero"),
                    ),
                    filas_coef,
                )
            )
            if filas_coef
            else None
        )
        resultado["cifra"] = cifra
        resultado["avisos"] = avisos
        resultado["supuestos"] = supuestos
        resultado["filas_entrada"] = len(tabla.filas)
        resultado["filas_salida"] = n if tabla_residuos else 0
        resultado["filas_usadas"] = n
        resultado["ausentes"] = ausentes
        resultado["sin_contraste_r"] = sin_contraste_r
        resultado["espera_r"] = sin_contraste_r
        resultado["semilla"] = semilla_de(pieza)
        return resultado

    if n <= k:
        raise ErrorPiezaBanco(
            f"No hay regresión que calcular: quedan {n} filas usadas y el "
            f"modelo tiene {k} coeficientes (constante y "
            f"{len(predictoras)} {'columna' if len(predictoras) == 1 else 'columnas'} "
            "que explican); hacen falta más filas que coeficientes para "
            "que queden residuos que mirar. Se enseñan las cuentas, sin conclusión.",
            datos=parcial([], {"filas_usadas": n}),
        )
    y = [valores[0] for _, valores in usadas_filas]
    if len(set(y)) == 1:
        raise ErrorPiezaBanco(
            f"No hay regresión que calcular: «{respuesta.nombre}» vale lo "
            "mismo en todas las filas usadas, así que no hay variación "
            "que explicar. Se enseñan las cuentas, sin conclusión.",
            datos=parcial([], {"filas_usadas": n}),
        )
    diseno = [[1.0, *valores[1:]] for _, valores in usadas_filas]
    ajuste = _ols(diseno, y)
    if ajuste is None:
        raise ErrorPiezaBanco(
            "No hay coeficientes únicos: una de las columnas que explican "
            "es combinación exacta de las otras o vale siempre lo mismo "
            "(colinealidad exacta). Quita la columna repetida y vuelve a "
            "ejecutar; se enseñan las cuentas, sin conclusión.",
            datos=parcial([], {"filas_usadas": n}),
        )
    coeficientes = ajuste
    ajustados = _ajustados(diseno, coeficientes)
    residuos = [real - ajustado for real, ajustado in zip(y, ajustados, strict=True)]
    media_y = statistics.fmean(y)
    sst = math.fsum((valor - media_y) ** 2 for valor in y)
    sse = math.fsum(residuo**2 for residuo in residuos)
    r2 = 1 - sse / sst if sst > 0 else 0.0
    r2_ajustado = 1 - (1 - r2) * (n - 1) / (n - k)
    sigma = math.sqrt(sse / (n - k))
    nombres_usados = {c.nombre for c in columnas} | {"fila"}
    nombre_ajustado = "ajustado" if "ajustado" not in nombres_usados else "valor ajustado"
    nombre_residuo = "residuo" if "residuo" not in nombres_usados else "residuo del modelo"
    filas_residuos = []
    for (indice, valores), ajustado, residuo in zip(usadas_filas, ajustados, residuos, strict=True):
        fila_residuo: dict[str, Any] = {"fila": indice, respuesta.nombre: _normalizar(valores[0])}
        for columna, valor in zip(predictoras, valores[1:], strict=True):
            fila_residuo[columna.nombre] = _normalizar(valor)
        fila_residuo[nombre_ajustado] = _normalizar(ajustado)
        fila_residuo[nombre_residuo] = _normalizar(residuo)
        filas_residuos.append(fila_residuo)
    columnas_residuos = (
        (Columna("fila", "entero"), Columna(respuesta.nombre, "numero"))
        + tuple(Columna(c.nombre, "numero") for c in predictoras)
        + (Columna(nombre_ajustado, "numero"), Columna(nombre_residuo, "numero"))
    )
    tabla_residuos = _tabla_a_dict(Tabla(columnas_residuos, filas_residuos))
    cifra: dict[str, Any] = {
        "r2": _normalizar(r2),
        "r2_ajustado": _normalizar(r2_ajustado),
        "sigma_residuos": _normalizar(sigma),
        "constante": _normalizar(coeficientes[0]),
        "filas_usadas": n,
    }
    avisos: list[str] = []
    if n < 10 * k:
        avisos.append(
            f"Ojo: {n} filas usadas para {k} coeficientes es poco "
            "(regla orientativa: unas 10 filas por coeficiente); los "
            "coeficientes pueden moverse mucho con filas nuevas."
        )
    if sigma <= 1e-9 * max(1.0, statistics.pstdev(y)):
        avisos.append(
            "El ajuste es perfecto en estas filas (residuos cero): suele "
            "ser una columna calculada desde las otras, no un "
            "descubrimiento; los valores p de R no significan nada aquí."
        )
    else:
        extremos = sum(1 for residuo in residuos if abs(residuo) > 3 * sigma)
        if extremos:
            avisos.append(
                f"Revisa: {extremos} "
                f"{'residuo extremo' if extremos == 1 else 'residuos extremos'} "
                "(a más de 3 veces la dispersión típica del residuo). "
                "Están en la tabla de residuos, contados y sin quitar: "
                "mira esas filas antes de concluir."
            )
    if len(predictoras) >= 2:
        for j, columna in enumerate(predictoras):
            objetivo = [valores[1 + j] for _, valores in usadas_filas]
            otros = [m for m in range(len(predictoras)) if m != j]
            diseno_otros = [[1.0, *[valores[1 + m] for m in otros]] for _, valores in usadas_filas]
            ajuste_otros = _ols(diseno_otros, objetivo)
            if ajuste_otros is None:
                continue
            ajustados_otros = _ajustados(diseno_otros, ajuste_otros)
            sst_otros = math.fsum((valor - statistics.fmean(objetivo)) ** 2 for valor in objetivo)
            if sst_otros <= 0:
                continue
            r2_otros = (
                1
                - math.fsum(
                    (real - ajustado) ** 2
                    for real, ajustado in zip(objetivo, ajustados_otros, strict=True)
                )
                / sst_otros
            )
            if r2_otros >= 0.999:
                avisos.append(
                    f"Revisa: «{columna.nombre}» casi se puede calcular "
                    "desde las demás columnas que explican (colinealidad "
                    "casi exacta): su coeficiente es inestable y no se "
                    "puede leer por separado."
                )
            elif r2_otros > 0.8:
                vif = 1 / (1 - r2_otros)
                avisos.append(
                    f"Revisa: «{columna.nombre}» se parece mucho a las "
                    f"demás columnas que explican (VIF "
                    f"{formatear_numero_es(_normalizar(vif))}, por encima "
                    "de 5): su coeficiente puede cambiar mucho si quitas "
                    "o añades una columna parecida."
                )
    rangos = ", ".join(
        f"«{columna.nombre}» entre "
        f"{formatear_numero_es(_normalizar(min(valores[1 + j] for _, valores in usadas_filas)))} "
        f"y {formatear_numero_es(_normalizar(max(valores[1 + j] for _, valores in usadas_filas)))}"
        for j, columna in enumerate(predictoras)
    )
    supuestos.append(
        f"R² = {formatear_numero_es(_normalizar(r2))} (ajustado "
        f"{formatear_numero_es(_normalizar(r2_ajustado))}): el modelo "
        f"explica el {formatear_numero_es(_normalizar(100 * r2))} % de "
        f"la variación de «{respuesta.nombre}» en estas {n} filas; el "
        "resto queda en los residuos. Fuera de los rangos vistos ("
        + rangos
        + ") el modelo extrapola y no hay datos que lo respalden."
    )
    for columna, coeficiente in zip(predictoras, coeficientes[1:], strict=True):
        supuestos.append(
            f"«{columna.nombre}»: coeficiente "
            f"{formatear_numero_es(_normalizar(coeficiente))}; cuando sube "
            f"una unidad y lo demás se queda, «{respuesta.nombre}» se "
            "mueve eso en estas filas."
        )
    motor_r = contexto.get("motor_r")
    regresion_r = getattr(motor_r, "regresion", None)
    if regresion_r is None:
        resultado = parcial(avisos, cifra, tabla_residuos, sin_contraste_r=True)
        resultado["grafico"] = _grafico_residuos(ajustados, residuos)
        raise _espera_r(
            resultado,
            "Sin contraste: falta R (R no encontrado en este equipo); "
            "el ajuste y los residuos ya están y el resto funciona "
            "perfecto sin R. Descarga la última versión de R desde el "
            "enlace oficial de CRAN de este aviso, instálala y pulsa "
            "«Comprobar R».",
        )
    try:
        contraste_r.update(regresion_r(tabla, respuesta.nombre, [c.nombre for c in predictoras]))
    except ValueError as error:
        mensaje = str(error)
        if "Se enseñan" not in mensaje:
            mensaje += (
                " Se enseñan el ajuste, los residuos y los supuestos ya "
                "comprobados; el resto del banco sigue igual."
            )
        resultado = parcial(avisos, cifra, tabla_residuos, sin_contraste_r=True)
        resultado["grafico"] = _grafico_residuos(ajustados, residuos)
        raise ErrorPiezaBanco(mensaje, datos=resultado) from None
    if "p_modelo" in contraste_r:
        cifra["p_valor_modelo"] = _normalizar(contraste_r["p_modelo"])
        supuestos.append(
            "Valor p del modelo en conjunto = "
            f"{formatear_p(cifra['p_valor_modelo'])}: dice cuánto "
            "encajaría un ajuste así si ninguna columna explicara nada; "
            "no es un veredicto y no sustituye a mirar los residuos."
        )
    resultado = parcial(avisos, cifra, tabla_residuos)
    resultado["grafico"] = _grafico_residuos(ajustados, residuos)
    resultado["resumen"] = (
        f"regresión de {respuesta.nombre} · R² "
        f"{formatear_numero_es(_normalizar(r2))} · {n} filas usadas"
    )
    return resultado


def _grafico_residuos(ajustados: list[float], residuos: list[float]) -> dict:
    """Gráfico de residuos contra ajustado, con su línea de cero."""
    return {
        "tipo": "residuos",
        "columna_x": "ajustado",
        "columna_y": "residuo",
        "puntos": [
            {"x": _normalizar(ajustado), "y": _normalizar(residuo)}
            for ajustado, residuo in zip(ajustados, residuos, strict=True)
        ],
        "linea_cero": True,
    }


def _ejecutar_serie_temporal(pieza: PiezaBanco, entradas: list[dict], contexto: dict) -> dict:
    """Serie temporal: tendencia, media móvil, estacional y previsión.

    Modelo aditivo sencillo y declarado: tendencia en línea recta más
    índice estacional por posición del periodo, ajustado por mínimos
    cuadrados en la pieza; la previsión puntual sale de ese modelo y
    su intervalo de predicción del 95 % lo da R (``predict.lm``).
    Sin R queda en espera en ámbar, enviable sin intervalo inventado.
    La previsión supone que el patrón sigue: no promete acierto.
    """
    from datetime import timedelta

    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna_tiempo = _columna_o_error(tabla, str(parametros.get("columna_tiempo") or ""), pieza)
    columna_valor = _columna_o_error(tabla, str(parametros.get("columna_valor") or ""), pieza)
    _numeros_de(tabla, columna_valor)
    periodo = entero_param(pieza, "periodo_estacional", 12) or 0
    pasos = entero_param(pieza, "pasos_prevision", 3) or 3
    ventana_param = entero_param(pieza, "ventana_media_movil", 0) or 0
    puntos: list[tuple[float, str, float, Any]] = []
    ausentes_tiempo = ausentes_valor = ausentes_ambas = 0
    malos_tiempo: list[Any] = []
    for fila in tabla.filas:
        tiempo_crudo = fila.get(columna_tiempo.nombre)
        valor_crudo = fila.get(columna_valor.nombre)
        if es_vacio(tiempo_crudo) and es_vacio(valor_crudo):
            ausentes_ambas += 1
            continue
        if es_vacio(tiempo_crudo):
            ausentes_tiempo += 1
            continue
        if es_vacio(valor_crudo):
            ausentes_valor += 1
            continue
        clave: float | None = None
        fecha = None
        try:
            clave = _numero_de(tiempo_crudo, columna_tiempo)
        except ValueError:
            fecha = interpretar_fecha(str(tiempo_crudo).strip())
            if fecha is not None:
                clave = float(fecha.toordinal())
        if clave is None:
            malos_tiempo.append(tiempo_crudo)
            continue
        puntos.append(
            (
                clave,
                etiqueta_grupo(tiempo_crudo),
                _numero_de(valor_crudo, columna_valor),
                fecha,
            )
        )
    if malos_tiempo:
        raise ErrorPiezaBanco(
            f"La columna del tiempo «{columna_tiempo.nombre}» lleva "
            f"valores que no son fecha ni número, por ejemplo "
            f"«{str(malos_tiempo[0])[:60]}». Corrige esos valores en "
            "«3 · Trabajo» o elige otra columna; no se ha calculado nada."
        )
    puntos.sort(key=lambda punto: punto[0])
    n = len(puntos)
    ausentes = ausentes_tiempo + ausentes_valor + ausentes_ambas
    supuestos: list[str] = [
        f"Filas que llegan: {len(tabla.filas)}; usadas en la serie: {n}; "
        f"fuera por valor vacío: {ausentes} ({ausentes_tiempo} sin "
        f"«{columna_tiempo.nombre}», {ausentes_valor} sin "
        f"«{columna_valor.nombre}» y {ausentes_ambas} sin ninguna de las dos).",
        "La serie se ordena por «"
        + columna_tiempo.nombre
        + "» y el modelo supone pasos regulares (cada fila, un paso): "
        "si faltan periodos en medio, la tendencia y la estacionalidad "
        "se leen por orden de filas, no por calendario.",
        "Previsión sencilla y declarada: tendencia en línea recta"
        + (" más patrón estacional que se repite" if periodo >= 2 else "")
        + ", suponiendo que el patrón sigue igual. No promete acierto: "
        "un cambio de patrón la deja fuera, intervalo incluido.",
    ]
    contraste_r: dict[str, float] = {}
    estado_modelo: dict[str, Any] = {}

    def parcial(avisos: list[str], cifra: dict | None, sin_contraste_r: bool = False) -> dict:
        resultado = _resultado_base(
            "grafico",
            f"serie de {columna_valor.nombre} · {n} pasos · previsión {pasos}",
        )
        resultado["tabla"] = estado_modelo.get("tabla")
        resultado["grafico"] = estado_modelo.get("grafico")
        resultado["cifra"] = cifra
        resultado["avisos"] = avisos
        resultado["supuestos"] = supuestos
        resultado["filas_entrada"] = len(tabla.filas)
        resultado["filas_salida"] = (n + pasos) if estado_modelo.get("tabla") else 0
        resultado["filas_usadas"] = n
        resultado["ausentes"] = ausentes
        resultado["sin_contraste_r"] = sin_contraste_r
        resultado["espera_r"] = sin_contraste_r
        resultado["semilla"] = semilla_de(pieza)
        return resultado

    if n < 3:
        raise ErrorPiezaBanco(
            f"No hay serie que ajustar: solo {n} "
            f"{'fila tiene' if n == 1 else 'filas tienen'} tiempo y valor "
            "y hacen falta al menos 3 pasos. Se enseñan las cuentas, sin previsión.",
            datos=parcial([], {"filas_usadas": n}),
        )
    claves = [punto[0] for punto in puntos]
    if len(set(claves)) != n:
        repetidos = sorted({punto[1] for punto in puntos if claves.count(punto[0]) > 1})
        raise ErrorPiezaBanco(
            "No hay serie que ajustar: el tiempo se repite en "
            + ", ".join(f"«{etiqueta}»" for etiqueta in repetidos[:5])
            + ". Agrupa antes a un valor por paso (por ejemplo con "
            "«Agrupar y resumir»); no se ha sumado ni promediado nada en silencio.",
            datos=parcial([], {"filas_usadas": n}),
        )
    valores = [punto[2] for punto in puntos]
    diferencias = [claves[i + 1] - claves[i] for i in range(n - 1)]
    paso_tipico = statistics.median(diferencias)
    avisos: list[str] = []
    huecos = sum(1 for diferencia in diferencias if diferencia > 1.5 * paso_tipico)
    if huecos:
        avisos.append(
            f"Revisa: hay {huecos} "
            f"{'salto' if huecos == 1 else 'saltos'} de tiempo más grandes "
            "que el paso típico (huecos en la serie). El modelo cuenta "
            "filas, no calendario: si falta un periodo, la estacionalidad "
            "se desplaza."
        )
    estacional = periodo >= 2 and n >= 2 * periodo and n > periodo + 2
    if periodo >= 2 and not estacional:
        avisos.append(
            f"Con {n} pasos no se puede estimar un patrón estacional de "
            f"periodo {periodo} (hacen falta al menos {2 * periodo} pasos, "
            "dos vueltas completas): se ajusta solo la tendencia y la "
            "columna «estacional» queda a cero, declarado."
        )
    periodo_efectivo = periodo if estacional else 0

    def diseno_de(t: int) -> list[float]:
        fila_diseno = [1.0, float(t)]
        if estacional:
            posicion = (t - 1) % periodo + 1
            fila_diseno += [1.0 if posicion == p else 0.0 for p in range(2, periodo + 1)]
        return fila_diseno

    diseno = [diseno_de(t) for t in range(1, n + 1)]
    coeficientes = _ols(diseno, valores)
    if coeficientes is None:
        raise ErrorPiezaBanco(
            "No se ha podido ajustar la serie con estos datos. Revisa el "
            "periodo estacional o junta más pasos; se enseñan las cuentas, "
            "sin previsión.",
            datos=parcial(avisos, {"filas_usadas": n}),
        )
    ajustados = _ajustados(diseno, coeficientes)
    residuos = [valor - ajustado for valor, ajustado in zip(valores, ajustados, strict=True)]
    grados = n - len(coeficientes)
    sigma = math.sqrt(math.fsum(r**2 for r in residuos) / grados) if grados > 0 else 0.0
    if estacional:
        indices = [0.0, *coeficientes[2:]]
        media_indices = statistics.fmean(indices)
        estacional_de = lambda t: indices[(t - 1) % periodo] - media_indices  # noqa: E731
        tendencia_de = lambda t: coeficientes[0] + coeficientes[1] * t + media_indices  # noqa: E731
    else:
        estacional_de = lambda t: 0.0  # noqa: E731
        tendencia_de = lambda t: coeficientes[0] + coeficientes[1] * t  # noqa: E731
    ventana = ventana_param or (periodo if periodo >= 2 else 3)
    if ventana > n:
        avisos.append(
            f"La ventana de la media móvil ({ventana}) es mayor que la "
            f"serie ({n} pasos): se usa {n} y solo el centro tiene valor."
        )
        ventana = n
    media_movil: list[float | None] = []
    mitad = ventana // 2
    for i in range(n):
        inicio = i - mitad if ventana % 2 == 1 else i - ventana // 2 + 1
        fin = inicio + ventana
        if inicio < 0 or fin > n:
            media_movil.append(None)
        else:
            media_movil.append(statistics.fmean(valores[inicio:fin]))
    previsiones = [_ajustados([diseno_de(t)], coeficientes)[0] for t in range(n + 1, n + pasos + 1)]
    es_fecha = puntos[-1][3] is not None
    etiquetas_futuras: list[str] = []
    for paso in range(1, pasos + 1):
        if es_fecha:
            fecha_futura = puntos[-1][3] + timedelta(days=round(paso_tipico) * paso)
            etiquetas_futuras.append(fecha_futura.isoformat())
        else:
            etiquetas_futuras.append(
                formatear_numero_es(_normalizar(claves[-1] + paso_tipico * paso))
            )
    if es_fecha and len(set(diferencias)) > 1:
        avisos.append(
            "Las fechas futuras se calculan con el paso típico de la "
            "serie: si tus pasos son meses, la fecha exacta puede "
            "correrse unos días; la previsión es por paso, no por día."
        )
    if pasos > max(1, n // 2):
        avisos.append(
            f"Ojo: prever {pasos} pasos con {n} de historia es mirar "
            "lejos; cuanto más lejos, menos dice la previsión."
        )
    supuestos.append(
        f"Tendencia: {formatear_numero_es(_normalizar(coeficientes[1]))} "
        f"por paso en estos {n} pasos. Dispersión típica del resto "
        f"(sigma): {formatear_numero_es(_normalizar(sigma))}."
        + (
            " La descomposición es aditiva: valor = tendencia + "
            "estacional + resto, y cada columna está en la tabla."
            if estacional
            else ""
        )
    )

    def construir_tabla_y_grafico() -> None:
        filas: list[dict] = []
        for i, punto in enumerate(puntos):
            t = i + 1
            filas.append(
                {
                    columna_tiempo.nombre: punto[1],
                    columna_valor.nombre: _normalizar(punto[2]),
                    "tendencia": _normalizar(tendencia_de(t)),
                    "media móvil": (
                        _normalizar(media_movil[i]) if media_movil[i] is not None else None
                    ),
                    "estacional": _normalizar(estacional_de(t)),
                    "ajustado": _normalizar(ajustados[i]),
                    "resto": _normalizar(residuos[i]),
                    "previsión": None,
                    "intervalo mínimo": None,
                    "intervalo máximo": None,
                }
            )
        puntos_grafico = [
            {"x": punto[1], "y": _normalizar(punto[2]), "serie": "valor"} for punto in puntos
        ]
        banda: list[dict] = []
        for paso in range(1, pasos + 1):
            t = n + paso
            intervalo_min = contraste_r.get(f"prev_{paso}_min")
            intervalo_max = contraste_r.get(f"prev_{paso}_max")
            filas.append(
                {
                    columna_tiempo.nombre: etiquetas_futuras[paso - 1],
                    columna_valor.nombre: None,
                    "tendencia": _normalizar(tendencia_de(t)),
                    "media móvil": None,
                    "estacional": _normalizar(estacional_de(t)),
                    "ajustado": None,
                    "resto": None,
                    "previsión": _normalizar(previsiones[paso - 1]),
                    "intervalo mínimo": (
                        _normalizar(intervalo_min) if intervalo_min is not None else None
                    ),
                    "intervalo máximo": (
                        _normalizar(intervalo_max) if intervalo_max is not None else None
                    ),
                }
            )
            puntos_grafico.append(
                {
                    "x": etiquetas_futuras[paso - 1],
                    "y": _normalizar(previsiones[paso - 1]),
                    "serie": "previsión",
                }
            )
            if intervalo_min is not None and intervalo_max is not None:
                banda.append(
                    {
                        "x": etiquetas_futuras[paso - 1],
                        "min": _normalizar(intervalo_min),
                        "max": _normalizar(intervalo_max),
                    }
                )
        # Duración (minutos) y porcentaje (puntos) conservan su tipo:
        # como «numero» a secas, la previsión de 570 dejaba de leerse
        # 9h 30min y el gráfico siguiente la trataba como cantidad.
        tipo_valor = (
            columna_valor.tipo if columna_valor.tipo in ("duracion", "porcentaje") else "numero"
        )
        columnas = (
            Columna(columna_tiempo.nombre, "texto"),
            Columna(columna_valor.nombre, tipo_valor),
            Columna("tendencia", tipo_valor),
            Columna("media móvil", tipo_valor),
            Columna("estacional", tipo_valor),
            Columna("ajustado", tipo_valor),
            Columna("resto", tipo_valor),
            Columna("previsión", tipo_valor),
            Columna("intervalo mínimo", tipo_valor),
            Columna("intervalo máximo", tipo_valor),
        )
        estado_modelo["tabla"] = _tabla_a_dict(Tabla(columnas, filas))
        estado_modelo["grafico"] = {
            "tipo": "serie_prevision",
            "columna_x": columna_tiempo.nombre,
            "columna_y": columna_valor.nombre,
            "puntos": puntos_grafico,
            "banda": banda,
        }

    construir_tabla_y_grafico()
    cifra: dict[str, Any] = {
        "pendiente_por_paso": _normalizar(coeficientes[1]),
        "prevision_siguiente": _normalizar(previsiones[0]),
        "sigma_residuos": _normalizar(sigma),
        "periodo_estacional": periodo_efectivo,
        "filas_usadas": n,
    }
    motor_r = contexto.get("motor_r")
    serie_r = getattr(motor_r, "serie_temporal", None)
    if serie_r is None:
        raise _espera_r(
            parcial(avisos, cifra, sin_contraste_r=True),
            "Sin intervalo: falta R (R no encontrado en este equipo); "
            "la serie y la previsión puntual ya están y el resto "
            "funciona perfecto sin R. Descarga la última versión de R "
            "desde el enlace oficial de CRAN de este aviso, instálala "
            "y pulsa «Comprobar R».",
        )
    try:
        contraste_r.update(serie_r(valores, periodo_efectivo, pasos))
    except ValueError as error:
        mensaje = str(error)
        if "Se enseñan" not in mensaje:
            mensaje += (
                " Se enseñan la serie, la descomposición y la previsión "
                "puntual ya calculadas; el resto del banco sigue igual."
            )
        raise ErrorPiezaBanco(mensaje, datos=parcial(avisos, cifra, sin_contraste_r=True)) from None
    construir_tabla_y_grafico()
    supuestos.append(
        "Intervalo de predicción del 95 % de R en la tabla y en la "
        "banda del gráfico: incluye el ruido de cada paso, no solo la "
        "duda de la tendencia, y aun así supone que el patrón sigue. "
        "Si el valor real cae fuera, el patrón ha cambiado."
    )
    return parcial(avisos, cifra)


def _ejecutar_grafico_investigacion(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    """Gráficos de investigación, en vivo y también sin R.

    Dispersión con recta, residuos, histograma, densidad, caja por
    grupo y serie con previsión. Cada gráfico lleva detrás su tabla
    exacta (los puntos, intervalos o cajas dibujados) y las cuentas
    reconcilian: entraron = usadas + ausentes.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    tipo = str(parametros.get("tipo_investigacion") or "dispersion_recta")

    def base(resumen: str) -> dict:
        resultado = _resultado_base("grafico", resumen)
        resultado["filas_entrada"] = len(tabla.filas)
        return resultado

    if tipo in ("dispersion_recta", "residuos"):
        columna_x = _columna_o_error(tabla, str(parametros.get("columna_x") or ""), pieza)
        columna_y = _columna_o_error(tabla, str(parametros.get("columna_y") or ""), pieza)
        pares, ausentes_x, ausentes_y, ausentes_ambas = _pares_dos_columnas(
            tabla, columna_x, columna_y
        )
        ausentes = ausentes_x + ausentes_y + ausentes_ambas
        xs = [par[1] for par in pares]
        ys = [par[2] for par in pares]
        if not pares:
            raise ErrorPiezaBanco(
                "No hay puntos que dibujar: ninguna fila tiene las dos "
                f"columnas («{columna_x.nombre}» y «{columna_y.nombre}»). "
                "Revisa la pieza anterior o elige otras columnas."
            )
        avisos: list[str] = []
        if ausentes:
            avisos.append(
                f"El gráfico dibuja {len(pares)} de {len(tabla.filas)} "
                f"filas: {ausentes} quedan fuera por valor vacío "
                f"({ausentes_x} sin «{columna_x.nombre}», {ausentes_y} sin "
                f"«{columna_y.nombre}» y {ausentes_ambas} sin ninguna). "
                "La tabla exacta lleva solo los puntos dibujados."
            )
        if tipo == "residuos":
            resultado = base(f"residuos · {len(pares)} puntos")
            resultado["tabla"] = _tabla_a_dict(
                Tabla(
                    (Columna(columna_x.nombre, "numero"), Columna(columna_y.nombre, "numero")),
                    [
                        {columna_x.nombre: _normalizar(x), columna_y.nombre: _normalizar(y)}
                        for x, y in zip(xs, ys, strict=True)
                    ],
                )
            )
            resultado["grafico"] = {
                "tipo": "residuos",
                "columna_x": columna_x.nombre,
                "columna_y": columna_y.nombre,
                "puntos": [
                    {"x": _normalizar(x), "y": _normalizar(y)} for x, y in zip(xs, ys, strict=True)
                ],
                "linea_cero": True,
            }
            resultado["supuestos"] = [
                f"Filas que llegan: {len(tabla.filas)}; puntos dibujados: "
                f"{len(pares)}; fuera por valor vacío: {ausentes}.",
                "Residuos contra ajustado: sin patrón (nube alrededor del "
                "cero) es lo bueno; una curva dice que falta forma en el "
                "modelo y un embudo, que la dispersión crece con el nivel. "
                f"Media del residuo dibujado: "
                f"{formatear_numero_es(_normalizar(statistics.fmean(ys)))}.",
            ]
            resultado["avisos"] = avisos
            resultado["filas_salida"] = len(pares)
            resultado["filas_usadas"] = len(pares)
            resultado["ausentes"] = ausentes
            return resultado
        if len(pares) < 2 or len(set(xs)) == 1:
            raise ErrorPiezaBanco(
                "No hay recta que dibujar: hacen falta al menos 2 puntos "
                f"con «{columna_x.nombre}» variando. Se enseñan las cuentas.",
            )
        coeficientes = _ols([[1.0, x] for x in xs], ys)
        if coeficientes is None:
            raise ErrorPiezaBanco("No hay recta que dibujar con estos puntos.")
        intercepto, pendiente = coeficientes
        ajustados = [intercepto + pendiente * x for x in xs]
        residuos = [y - ajustado for y, ajustado in zip(ys, ajustados, strict=True)]
        nombres = {columna_x.nombre, columna_y.nombre}
        nombre_ajustado = "ajustado" if "ajustado" not in nombres else "valor ajustado"
        nombre_residuo = "residuo" if "residuo" not in nombres else "residuo de la recta"
        resultado = base(f"dispersión con recta · {len(pares)} puntos")
        resultado["tabla"] = _tabla_a_dict(
            Tabla(
                (
                    Columna(columna_x.nombre, "numero"),
                    Columna(columna_y.nombre, "numero"),
                    Columna(nombre_ajustado, "numero"),
                    Columna(nombre_residuo, "numero"),
                ),
                [
                    {
                        columna_x.nombre: _normalizar(x),
                        columna_y.nombre: _normalizar(y),
                        nombre_ajustado: _normalizar(ajustado),
                        nombre_residuo: _normalizar(residuo),
                    }
                    for x, y, ajustado, residuo in zip(xs, ys, ajustados, residuos, strict=True)
                ],
            )
        )
        resultado["grafico"] = {
            "tipo": "dispersion_recta",
            "columna_x": columna_x.nombre,
            "columna_y": columna_y.nombre,
            "puntos": [
                {"x": _normalizar(x), "y": _normalizar(y)} for x, y in zip(xs, ys, strict=True)
            ],
            "recta": {
                "pendiente": _normalizar(pendiente),
                "intercepto": _normalizar(intercepto),
                "x_min": _normalizar(min(xs)),
                "x_max": _normalizar(max(xs)),
                "y_min": _normalizar(intercepto + pendiente * min(xs)),
                "y_max": _normalizar(intercepto + pendiente * max(xs)),
            },
        }
        r_pearson = _pearson(xs, ys)
        resultado["supuestos"] = [
            f"Filas que llegan: {len(tabla.filas)}; puntos dibujados: "
            f"{len(pares)}; fuera por valor vacío: {ausentes}.",
            f"Recta de mínimos cuadrados: «{columna_y.nombre}» = "
            f"{formatear_numero_es(_normalizar(intercepto))} + "
            f"{formatear_numero_es(_normalizar(pendiente))} × "
            f"«{columna_x.nombre}»"
            + (
                f"; correlación de Pearson r = {formatear_numero_es(_normalizar(r_pearson))}."
                if r_pearson is not None
                else "."
            )
            + " La recta describe estos puntos; no prueba causa y fuera "
            "del rango dibujado extrapola sin datos que la respalden.",
        ]
        if len(pares) < 10:
            avisos.append(
                f"Ojo: solo {len(pares)} puntos; la recta puede cambiar "
                "mucho con unos pocos puntos más."
            )
        resultado["avisos"] = avisos
        resultado["filas_salida"] = len(pares)
        resultado["filas_usadas"] = len(pares)
        resultado["ausentes"] = ausentes
        return resultado

    if tipo in ("histograma", "densidad"):
        columna_y = _columna_o_error(tabla, str(parametros.get("columna_y") or ""), pieza)
        pares_y, ausentes = _numeros_de(tabla, columna_y)
        valores = [numero for _, numero in pares_y]
        if not valores:
            raise ErrorPiezaBanco(
                f"«{columna_y.nombre}» no tiene ningún valor numérico en "
                "la tabla que llega: no hay gráfico que dibujar."
            )
        avisos = []
        if ausentes:
            avisos.append(
                f"El gráfico usa {len(valores)} de {len(tabla.filas)} "
                f"filas: {ausentes} tienen «{columna_y.nombre}» vacío y "
                "quedan fuera, contadas."
            )
        if tipo == "histograma":
            intervalos_param = entero_param(pieza, "intervalos", 0) or 0
            intervalos = intervalos_param or min(50, max(1, math.ceil(math.log2(len(valores))) + 1))
            minimo, maximo = min(valores), max(valores)
            if minimo == maximo:
                intervalos = 1
                ancho = 1.0
                minimo -= 0.5
            else:
                ancho = (maximo - minimo) / intervalos
            filas = []
            puntos = []
            for i in range(intervalos):
                desde = minimo + i * ancho
                hasta = desde + ancho
                cuenta = sum(
                    1
                    for valor in valores
                    if desde <= valor < hasta or (i == intervalos - 1 and valor == hasta)
                )
                centro = (desde + hasta) / 2
                filas.append(
                    {
                        "desde": _normalizar(desde),
                        "hasta": _normalizar(hasta),
                        "centro": _normalizar(centro),
                        "filas": cuenta,
                        "porcentaje": _normalizar(100.0 * cuenta / len(valores)),
                    }
                )
                puntos.append(
                    {
                        "x": _normalizar(centro),
                        "y": cuenta,
                        "desde": _normalizar(desde),
                        "hasta": _normalizar(hasta),
                    }
                )
            resultado = base(f"histograma de {columna_y.nombre} · {intervalos} intervalos")
            resultado["tabla"] = _tabla_a_dict(
                Tabla(
                    (
                        Columna("desde", "numero"),
                        Columna("hasta", "numero"),
                        Columna("centro", "numero"),
                        Columna("filas", "entero"),
                        Columna("porcentaje", "numero"),
                    ),
                    filas,
                )
            )
            resultado["grafico"] = {
                "tipo": "histograma",
                "columna_x": columna_y.nombre,
                "columna_y": "filas",
                "puntos": puntos,
                "ancho_intervalo": _normalizar(ancho),
            }
            resultado["supuestos"] = [
                f"Filas que llegan: {len(tabla.filas)}; usadas: "
                f"{len(valores)}; fuera por «{columna_y.nombre}» vacío: "
                f"{ausentes}. El porcentaje reparte las filas usadas.",
                f"{intervalos} intervalos de ancho "
                f"{formatear_numero_es(_normalizar(ancho))}"
                + (" (automáticos, regla de Sturges)" if not intervalos_param else "")
                + ": cada intervalo incluye su «desde» y excluye su "
                "«hasta», salvo el último, que incluye el máximo. Cambiar "
                "los intervalos cambia la forma que se ve.",
            ]
            resultado["avisos"] = avisos
            resultado["filas_salida"] = intervalos
            resultado["filas_usadas"] = len(valores)
            resultado["ausentes"] = ausentes
            return resultado
        if len(valores) < 2 or statistics.pstdev(valores) == 0:
            raise ErrorPiezaBanco(
                f"No hay densidad que dibujar: «{columna_y.nombre}» "
                "necesita al menos 2 valores distintos. Mira el "
                "histograma o los descriptivos."
            )
        desviacion = statistics.stdev(valores)
        iqr = _cuantil_tipo7(valores, 0.75) - _cuantil_tipo7(valores, 0.25)
        escala = min(desviacion, iqr / 1.34) if iqr > 0 else desviacion
        ancho_banda = 0.9 * escala * len(valores) ** (-0.2) or desviacion
        desde = min(valores) - 3 * ancho_banda
        hasta = max(valores) + 3 * ancho_banda
        rejilla = [desde + (hasta - desde) * i / 63 for i in range(64)]
        densidades = [
            math.fsum(math.exp(-0.5 * ((x - valor) / ancho_banda) ** 2) for valor in valores)
            / (len(valores) * ancho_banda * math.sqrt(2 * math.pi))
            for x in rejilla
        ]
        resultado = base(f"densidad de {columna_y.nombre} · {len(valores)} filas usadas")
        resultado["tabla"] = _tabla_a_dict(
            Tabla(
                (Columna(columna_y.nombre, "numero"), Columna("densidad", "numero")),
                [
                    {columna_y.nombre: _normalizar(x), "densidad": _normalizar(d)}
                    for x, d in zip(rejilla, densidades, strict=True)
                ],
            )
        )
        resultado["grafico"] = {
            "tipo": "densidad",
            "columna_x": columna_y.nombre,
            "columna_y": "densidad",
            "puntos": [
                {"x": _normalizar(x), "y": _normalizar(d)}
                for x, d in zip(rejilla, densidades, strict=True)
            ],
        }
        resultado["supuestos"] = [
            f"Filas que llegan: {len(tabla.filas)}; usadas: "
            f"{len(valores)}; fuera por «{columna_y.nombre}» vacío: {ausentes}.",
            "Curva de densidad suavizada (núcleo gaussiano, ancho de "
            f"banda {formatear_numero_es(_normalizar(ancho_banda))}, regla "
            "de Silverman): el área bajo la curva es 1 y la altura no "
            "es un conteo. Con pocas filas la curva inventa suavidad "
            "que los datos no tienen; compárala con el histograma.",
        ]
        if len(valores) < 30:
            avisos.append(
                f"Ojo: solo {len(valores)} filas usadas; la curva de "
                "densidad con tan pocas es más suavizado que dato."
            )
        resultado["avisos"] = avisos
        resultado["filas_salida"] = len(rejilla)
        resultado["filas_usadas"] = len(valores)
        resultado["ausentes"] = ausentes
        return resultado

    if tipo == "caja_grupo":
        columna_grupo = _columna_o_error(tabla, str(parametros.get("columna_grupo") or ""), pieza)
        columna_y = _columna_o_error(tabla, str(parametros.get("columna_y") or ""), pieza)
        _numeros_de(tabla, columna_y)
        por_grupo: dict[str, list[float]] = {}
        ausentes_por_grupo: dict[str, int] = {}
        registro_cajas: dict = {}
        ausentes = 0
        for fila in tabla.filas:
            etiqueta = etiqueta_canonica(
                fila.get(columna_grupo.nombre), columna_grupo.tipo, registro_cajas
            )
            valor = fila.get(columna_y.nombre)
            if es_vacio(valor):
                ausentes += 1
                ausentes_por_grupo[etiqueta] = ausentes_por_grupo.get(etiqueta, 0) + 1
                por_grupo.setdefault(etiqueta, [])
                continue
            por_grupo.setdefault(etiqueta, []).append(_numero_de(valor, columna_y))
        usadas = sum(len(valores) for valores in por_grupo.values())
        if not usadas:
            raise ErrorPiezaBanco(
                f"«{columna_y.nombre}» no tiene ningún valor numérico en "
                "la tabla que llega: no hay cajas que dibujar."
            )
        filas = []
        cajas = []
        avisos = []
        for etiqueta in sorted(por_grupo, key=lambda e: _clave_orden_grupo(e, columna_grupo.tipo)):
            valores = por_grupo[etiqueta]
            if not valores:
                filas.append(
                    {
                        columna_grupo.nombre: etiqueta,
                        "filas usadas": 0,
                        "ausentes": ausentes_por_grupo.get(etiqueta, 0),
                        "mínimo": None,
                        "cuartil 1": None,
                        "mediana": None,
                        "cuartil 3": None,
                        "máximo": None,
                        "atípicos": 0,
                    }
                )
                avisos.append(
                    f"El grupo «{etiqueta}» no tiene valores de "
                    f"«{columna_y.nombre}»: sale en la tabla con sus "
                    "ausentes y sin caja inventada."
                )
                continue
            q1 = _cuantil_tipo7(valores, 0.25)
            mediana = _cuantil_tipo7(valores, 0.5)
            q3 = _cuantil_tipo7(valores, 0.75)
            iqr = q3 - q1
            dentro = [v for v in valores if q1 - 1.5 * iqr <= v <= q3 + 1.5 * iqr]
            atipicos = sorted(v for v in valores if v < q1 - 1.5 * iqr or v > q3 + 1.5 * iqr)
            filas.append(
                {
                    columna_grupo.nombre: etiqueta,
                    "filas usadas": len(valores),
                    "ausentes": ausentes_por_grupo.get(etiqueta, 0),
                    "mínimo": _normalizar(min(valores)),
                    "cuartil 1": _normalizar(q1),
                    "mediana": _normalizar(mediana),
                    "cuartil 3": _normalizar(q3),
                    "máximo": _normalizar(max(valores)),
                    "atípicos": len(atipicos),
                }
            )
            cajas.append(
                {
                    "grupo": etiqueta,
                    "minimo": _normalizar(min(dentro) if dentro else min(valores)),
                    "cuartil_1": _normalizar(q1),
                    "mediana": _normalizar(mediana),
                    "cuartil_3": _normalizar(q3),
                    "maximo": _normalizar(max(dentro) if dentro else max(valores)),
                    "atipicos": [_normalizar(v) for v in atipicos],
                    "filas": len(valores),
                }
            )
            if len(valores) < 5:
                avisos.append(
                    f"Ojo: «{etiqueta}» solo tiene {len(valores)} "
                    f"{'fila usada' if len(valores) == 1 else 'filas usadas'}; "
                    "su caja describe esas filas y poco más."
                )
        if ausentes:
            avisos.insert(
                0,
                f"Se han usado {usadas} de {len(tabla.filas)} filas: "
                f"{ausentes} tienen «{columna_y.nombre}» vacío y quedan "
                "fuera, contadas en la columna «ausentes» de su grupo.",
            )
        resultado = base(f"caja de {columna_y.nombre} por {columna_grupo.nombre}")
        resultado["tabla"] = _tabla_a_dict(
            Tabla(
                (
                    Columna(columna_grupo.nombre, "texto"),
                    Columna("filas usadas", "entero"),
                    Columna("ausentes", "entero"),
                    Columna("mínimo", "numero"),
                    Columna("cuartil 1", "numero"),
                    Columna("mediana", "numero"),
                    Columna("cuartil 3", "numero"),
                    Columna("máximo", "numero"),
                    Columna("atípicos", "entero"),
                ),
                filas,
            )
        )
        resultado["grafico"] = {
            "tipo": "caja_grupo",
            "columna_x": columna_grupo.nombre,
            "columna_y": columna_y.nombre,
            "puntos": [{"x": caja["grupo"], "y": caja["mediana"]} for caja in cajas],
            "cajas": cajas,
        }
        resultado["supuestos"] = [
            f"Filas que llegan: {len(tabla.filas)}; usadas: {usadas}; "
            f"fuera por «{columna_y.nombre}» vacío: {ausentes}.",
            "La caja va del cuartil 1 al 3 con la mediana dentro; los "
            "bigotes llegan al valor más lejano dentro de 1,5 veces el "
            "rango intercuartílico y lo de fuera son atípicos contados, "
            "nunca quitados. Comparar cajas no prueba causa.",
        ]
        resultado["avisos"] = avisos
        resultado["filas_salida"] = len(filas)
        resultado["filas_usadas"] = usadas
        resultado["ausentes"] = ausentes
        return resultado

    if tipo == "violin":
        columna_grupo = _columna_o_error(tabla, str(parametros.get("columna_grupo") or ""), pieza)
        columna_y = _columna_o_error(tabla, str(parametros.get("columna_y") or ""), pieza)
        _numeros_de(tabla, columna_y)
        ancho = str(parametros.get("ancho_violin") or "igual")
        if ancho not in ("igual", "proporcional_n"):
            raise ErrorPiezaBanco(
                "Elige el ancho del violín: igual para todos los grupos "
                "o proporcional a cuántas filas tiene cada uno."
            )
        por_grupo: dict[str, list[float]] = {}
        ausentes_por_grupo: dict[str, int] = {}
        registro_violin: dict = {}
        ausentes = 0
        for fila in tabla.filas:
            etiqueta = etiqueta_canonica(
                fila.get(columna_grupo.nombre), columna_grupo.tipo, registro_violin
            )
            valor = fila.get(columna_y.nombre)
            por_grupo.setdefault(etiqueta, [])
            if es_vacio(valor):
                ausentes += 1
                ausentes_por_grupo[etiqueta] = ausentes_por_grupo.get(etiqueta, 0) + 1
                continue
            por_grupo[etiqueta].append(_numero_de(valor, columna_y))
        usadas = sum(len(valores) for valores in por_grupo.values())
        if not usadas:
            raise ErrorPiezaBanco(
                f"«{columna_y.nombre}» no tiene ningún valor numérico en "
                "la tabla que llega: no hay violines que dibujar."
            )
        maximo_n = max(len(valores) for valores in por_grupo.values())
        filas = []
        violines = []
        avisos = []
        for etiqueta in sorted(por_grupo, key=lambda e: _clave_orden_grupo(e, columna_grupo.tipo)):
            valores = por_grupo[etiqueta]
            if not valores:
                filas.append(
                    {
                        columna_grupo.nombre: etiqueta,
                        "filas usadas": 0,
                        "ausentes": ausentes_por_grupo.get(etiqueta, 0),
                        "mínimo": None,
                        "cuartil 1": None,
                        "mediana": None,
                        "cuartil 3": None,
                        "máximo": None,
                        "ancho de banda": None,
                    }
                )
                avisos.append(
                    f"El grupo «{etiqueta}» no tiene valores de "
                    f"«{columna_y.nombre}»: sale en la tabla con sus "
                    "ausentes y sin violín inventado."
                )
                continue
            q1 = _cuantil_tipo7(valores, 0.25)
            mediana = _cuantil_tipo7(valores, 0.5)
            q3 = _cuantil_tipo7(valores, 0.75)
            dibujable = len(valores) >= 2 and statistics.pstdev(valores) > 0
            ancho_banda = None
            if dibujable:
                desviacion = statistics.stdev(valores)
                iqr = q3 - q1
                escala = min(desviacion, iqr / 1.34) if iqr > 0 else desviacion
                ancho_banda = 0.9 * escala * len(valores) ** (-0.2) or desviacion
            filas.append(
                {
                    columna_grupo.nombre: etiqueta,
                    "filas usadas": len(valores),
                    "ausentes": ausentes_por_grupo.get(etiqueta, 0),
                    "mínimo": _normalizar(min(valores)),
                    "cuartil 1": _normalizar(q1),
                    "mediana": _normalizar(mediana),
                    "cuartil 3": _normalizar(q3),
                    "máximo": _normalizar(max(valores)),
                    "ancho de banda": (
                        _normalizar(ancho_banda) if ancho_banda is not None else None
                    ),
                }
            )
            if not dibujable:
                avisos.append(
                    f"«{etiqueta}» tiene {len(valores)} "
                    f"{'fila usada' if len(valores) == 1 else 'filas usadas'}"
                    + (" y todos los valores iguales" if len(valores) >= 2 else "")
                    + ": no hay forma que suavizar, así que sale en la "
                    "tabla sin violín inventado."
                )
                continue
            assert ancho_banda is not None
            desde = min(valores) - 3 * ancho_banda
            hasta = max(valores) + 3 * ancho_banda
            rejilla = [desde + (hasta - desde) * i / 63 for i in range(64)]
            densidades = [
                math.fsum(math.exp(-0.5 * ((x - valor) / ancho_banda) ** 2) for valor in valores)
                / (len(valores) * ancho_banda * math.sqrt(2 * math.pi))
                for x in rejilla
            ]
            tope = max(densidades) or 1.0
            escala_ancho = len(valores) / maximo_n if ancho == "proporcional_n" else 1.0
            violines.append(
                {
                    "grupo": etiqueta,
                    "filas": len(valores),
                    "minimo": _normalizar(min(valores)),
                    "cuartil_1": _normalizar(q1),
                    "mediana": _normalizar(mediana),
                    "cuartil_3": _normalizar(q3),
                    "maximo": _normalizar(max(valores)),
                    "ancho_banda": _normalizar(ancho_banda),
                    "curva": [
                        {
                            "valor": _normalizar(x),
                            "densidad": _normalizar(d),
                            # Semiancho 0..1 para dibujar: forma del
                            # grupo, escalada según el ancho elegido.
                            "semiancho": _normalizar(d / tope * escala_ancho),
                        }
                        for x, d in zip(rejilla, densidades, strict=True)
                    ],
                }
            )
            if len(valores) < 10:
                avisos.append(
                    f"Ojo: «{etiqueta}» solo tiene {len(valores)} filas "
                    "usadas; su violín es más suavizado que dato y la "
                    "caja de dentro (cuartiles y mediana) dice más."
                )
        if not violines:
            raise ErrorPiezaBanco(
                "No hay violín que dibujar: cada grupo necesita al "
                "menos 2 valores distintos. Mira la caja por grupo o "
                "los descriptivos; las cuentas van en el aviso."
            )
        if ausentes:
            avisos.insert(
                0,
                f"Se han usado {usadas} de {len(tabla.filas)} filas: "
                f"{ausentes} tienen «{columna_y.nombre}» vacío y quedan "
                "fuera, contadas en la columna «ausentes» de su grupo.",
            )
        resultado = base(f"violín de {columna_y.nombre} por {columna_grupo.nombre}")
        resultado["tabla"] = _tabla_a_dict(
            Tabla(
                (
                    Columna(columna_grupo.nombre, "texto"),
                    Columna("filas usadas", "entero"),
                    Columna("ausentes", "entero"),
                    Columna("mínimo", "numero"),
                    Columna("cuartil 1", "numero"),
                    Columna("mediana", "numero"),
                    Columna("cuartil 3", "numero"),
                    Columna("máximo", "numero"),
                    Columna("ancho de banda", "numero"),
                ),
                filas,
            )
        )
        resultado["grafico"] = {
            "tipo": "violin",
            "columna_x": columna_grupo.nombre,
            "columna_y": columna_y.nombre,
            "puntos": [{"x": violin["grupo"], "y": violin["mediana"]} for violin in violines],
            "violines": violines,
            "ancho": ancho,
        }
        resultado["supuestos"] = [
            f"Filas que llegan: {len(tabla.filas)}; usadas: {usadas}; "
            f"fuera por «{columna_y.nombre}» vacío: {ausentes}.",
            "Cada violín es la densidad suavizada de su grupo (núcleo "
            "gaussiano, regla de Silverman, ancho de banda en la "
            "tabla) con la caja dentro: cuartil 1, mediana y cuartil "
            "3. El ancho es "
            + (
                "proporcional a cuántas filas tiene cada grupo."
                if ancho == "proporcional_n"
                else "el mismo para todos los grupos, tengan las filas que tengan."
            )
            + " La forma sugiere dónde se juntan los valores; no prueba causa.",
        ]
        resultado["avisos"] = avisos
        resultado["filas_salida"] = len(filas)
        resultado["filas_usadas"] = usadas
        resultado["ausentes"] = ausentes
        return resultado

    # serie_prevision: dibuja la tabla que llega (normalmente la de la
    # pieza «Serie temporal») en su orden, con banda si la trae.
    columna_x = _columna_o_error(tabla, str(parametros.get("columna_x") or ""), pieza)
    columna_y = _columna_o_error(tabla, str(parametros.get("columna_y") or ""), pieza)
    nombre_prevision = str(parametros.get("columna_prevision") or "").strip()
    nombre_min = str(parametros.get("columna_intervalo_min") or "").strip()
    nombre_max = str(parametros.get("columna_intervalo_max") or "").strip()
    columna_prevision = (
        _columna_o_error(tabla, nombre_prevision, pieza) if nombre_prevision else None
    )
    columna_min = _columna_o_error(tabla, nombre_min, pieza) if nombre_min else None
    columna_max = _columna_o_error(tabla, nombre_max, pieza) if nombre_max else None
    for columna in (columna_y, columna_prevision, columna_min, columna_max):
        if columna is not None:
            _numeros_de(tabla, columna)
    puntos = []
    banda = []
    filas_exactas = []
    usadas = 0
    for fila in tabla.filas:
        etiqueta = etiqueta_grupo(fila.get(columna_x.nombre))
        valor = fila.get(columna_y.nombre)
        prevision = fila.get(columna_prevision.nombre) if columna_prevision else None
        fila_exacta: dict[str, Any] = {columna_x.nombre: etiqueta}
        fila_exacta[columna_y.nombre] = (
            _normalizar(_numero_de(valor, columna_y))  # type: ignore[arg-type]
            if not es_vacio(valor)
            else None
        )
        if columna_prevision:
            fila_exacta[columna_prevision.nombre] = (
                _normalizar(_numero_de(prevision, columna_prevision))  # type: ignore[arg-type]
                if not es_vacio(prevision)
                else None
            )
        intervalo_min = fila.get(columna_min.nombre) if columna_min else None
        intervalo_max = fila.get(columna_max.nombre) if columna_max else None
        if columna_min:
            fila_exacta[columna_min.nombre] = (
                _normalizar(_numero_de(intervalo_min, columna_min))  # type: ignore[arg-type]
                if not es_vacio(intervalo_min)
                else None
            )
        if columna_max:
            fila_exacta[columna_max.nombre] = (
                _normalizar(_numero_de(intervalo_max, columna_max))  # type: ignore[arg-type]
                if not es_vacio(intervalo_max)
                else None
            )
        if es_vacio(valor) and es_vacio(prevision):
            continue
        usadas += 1
        filas_exactas.append(fila_exacta)
        if not es_vacio(valor):
            puntos.append(
                {
                    "x": etiqueta,
                    "y": _normalizar(_numero_de(valor, columna_y)),  # type: ignore[arg-type]
                    "serie": "valor",
                }
            )
        if not es_vacio(prevision):
            puntos.append(
                {
                    "x": etiqueta,
                    "y": _normalizar(_numero_de(prevision, columna_prevision)),  # type: ignore[arg-type]
                    "serie": "previsión",
                }
            )
            if not es_vacio(intervalo_min) and not es_vacio(intervalo_max):
                banda.append(
                    {
                        "x": etiqueta,
                        "min": _normalizar(_numero_de(intervalo_min, columna_min)),  # type: ignore[arg-type]
                        "max": _normalizar(_numero_de(intervalo_max, columna_max)),  # type: ignore[arg-type]
                    }
                )
    ausentes = len(tabla.filas) - usadas
    if not puntos:
        raise ErrorPiezaBanco(
            "No hay serie que dibujar: ninguna fila trae valor ni "
            "previsión. Conecta la pieza «Serie temporal» o elige otras columnas."
        )

    def _tipo_exacta(columna: Columna) -> str:
        return columna.tipo if columna.tipo in ("duracion", "porcentaje") else "numero"

    columnas_exactas = [
        Columna(columna_x.nombre, "texto"),
        Columna(columna_y.nombre, _tipo_exacta(columna_y)),
    ]
    if columna_prevision:
        columnas_exactas.append(Columna(columna_prevision.nombre, _tipo_exacta(columna_prevision)))
    if columna_min:
        columnas_exactas.append(Columna(columna_min.nombre, _tipo_exacta(columna_min)))
    if columna_max:
        columnas_exactas.append(Columna(columna_max.nombre, _tipo_exacta(columna_max)))
    resultado = base(f"serie con previsión · {len(puntos)} puntos")
    resultado["tabla"] = _tabla_a_dict(Tabla(tuple(columnas_exactas), filas_exactas))
    resultado["grafico"] = {
        "tipo": "serie_prevision",
        "columna_x": columna_x.nombre,
        "columna_y": columna_y.nombre,
        "puntos": puntos,
        "banda": banda,
    }
    resultado["supuestos"] = [
        f"Filas que llegan: {len(tabla.filas)}; dibujadas: {usadas}; "
        f"sin valor ni previsión: {ausentes}. Se dibuja en el orden "
        "que llega la tabla, sin reordenar en silencio.",
        "La previsión y su banda vienen de la pieza anterior: suponen "
        "que el patrón sigue y no prometen acierto.",
    ]
    resultado["avisos"] = (
        [f"{ausentes} filas no traen valor ni previsión y no se dibujan; quedan contadas."]
        if ausentes
        else []
    )
    resultado["filas_salida"] = len(filas_exactas)
    resultado["filas_usadas"] = usadas
    resultado["ausentes"] = ausentes
    return resultado


def _ejecutar_codigo_editado(pieza: PiezaBanco, entradas: list[dict], contexto: dict) -> dict:
    """Ejecuta el código R tocado de una pieza, aislado a esa pieza.

    Entra una tabla (``datos``) y sale una tabla o resultado
    (``resultado``) por el control estricto de ``r_externo``. Sin R
    queda en espera en ámbar; un error de R se dice en llano y no
    tumba el resto del banco. Las cuentas dicen la verdad: entraron y
    salieron se saben; qué filas usó el código tocado no se sabe y no
    se inventa.
    """
    tabla = _entrada_tabla(entradas, pieza)
    semilla = semilla_de(pieza)
    propio = pieza.tipo == "mi_codigo_r"
    codigo = codigo_r_editado_de(pieza)
    if propio and not codigo.strip():
        codigo = codigo_r_generado(pieza)
    etiqueta = "mi código R" if propio else "código tocado"
    motor_r = contexto.get("motor_r")
    ejecutar = getattr(motor_r, "ejecutar_codigo_banco", None)
    if ejecutar is None:
        parcial = _resultado_base("tabla", f"{etiqueta} · {pieza.nombre}")
        parcial["codigo_tocado"] = True
        parcial["codigo_propio"] = propio
        parcial["espera_r"] = True
        parcial["sin_contraste_r"] = True
        parcial["semilla"] = semilla
        parcial["filas_entrada"] = len(tabla.filas)
        parcial["filas_usadas"] = None
        parcial["ausentes"] = None
        parcial["avisos"] = [
            (
                "Paso avanzado · Mi código R: sin R no se puede ejecutar. "
                "R no viene incluido: descarga la última versión "
                "desde el enlace oficial de CRAN de este aviso, "
                "instálala y pulsa «Comprobar R»; "
                "el resto funciona perfecto sin R."
                if propio
                else "Esta pieza lleva código R tocado por ti y sin R no se puede "
                "ejecutar. Puedes volver al código generado o descargar la "
                "última versión de R desde el enlace oficial de CRAN de "
                "este aviso, instalarla y pulsar «Comprobar R»; el resto funciona perfecto "
                "sin R."
            )
        ]
        raise ErrorPiezaBanco(
            f"En espera: falta R para ejecutar {etiqueta} de esta "
            "pieza; el resto funciona perfecto sin R. Descarga la "
            "última versión de R desde el enlace oficial de CRAN de "
            "este aviso, instálala y pulsa «Comprobar R».",
            datos=parcial,
        )
    try:
        generado = getattr(motor_r, "ejecutar_codigo_generado_banco", None)
        if pieza.tipo in TIPOS_FASE2 and callable(generado):
            # El código tocado de una pieza fase 2 puede seguir usando
            # su paquete del catálogo cerrado (survival, MASS…): sin
            # esto, tocar una línea lo hacía inejecutable.
            paquetes = [
                trozo.strip().split()[0]
                for trozo in str(_POR_ID[pieza.tipo].get("paquete") or "")
                .replace("+", ",")
                .split(",")
                if trozo.strip()
            ]
            salida = generado(tabla, codigo, semilla, paquetes)
        else:
            salida = ejecutar(tabla, codigo, semilla)
    except ValueError as error:
        parcial = _resultado_base("tabla", f"{etiqueta} · {pieza.nombre}")
        parcial["codigo_tocado"] = True
        parcial["codigo_propio"] = propio
        parcial["espera_r"] = "R no encontrado" in str(error)
        parcial["sin_contraste_r"] = parcial["espera_r"]
        parcial["semilla"] = semilla
        parcial["filas_entrada"] = len(tabla.filas)
        parcial["filas_usadas"] = None
        parcial["ausentes"] = None
        parcial["avisos"] = [
            "El fallo queda en esta pieza: revisa tu código R o deshaz "
            "el cambio"
            + ("." if propio else " o vuelve al código generado.")
            + " El resto del banco sigue igual."
        ]
        raise ErrorPiezaBanco(str(error), datos=parcial) from None
    resultado = _resultado_base(
        "tabla", f"{etiqueta} · {len(salida.get('tabla', {}).get('filas') or [])} filas"
    )
    resultado["tabla"] = salida.get("tabla")
    resultado["cifra"] = salida.get("cifra")
    resultado["codigo_tocado"] = True
    resultado["codigo_propio"] = propio
    resultado["semilla"] = semilla
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len((salida.get("tabla") or {}).get("filas") or [])
    resultado["filas_usadas"] = None
    resultado["ausentes"] = None
    resultado["avisos"] = [
        (
            f"Paso avanzado · Mi código R, ejecutado con semilla {semilla}: "
            if propio
            else f"Código tocado por ti, ejecutado con semilla {semilla}: "
        )
        + f"entraron {len(tabla.filas)} filas y salieron "
        f"{resultado['filas_salida']}. Qué filas usó tu código por "
        "dentro no se sabe desde fuera y no se inventa; míralo en tu "
        "código si necesitas esa cuenta."
    ]
    resultado["supuestos"] = [
        (
            "Resultado de tu código R propio: la pieza está marcada "
            "como paso avanzado y «volver a la plantilla» siempre está "
            "disponible."
            if propio
            else "Resultado de código R tocado: la pieza está marcada como tal y "
            "«volver al código generado» siempre está disponible."
        )
    ]
    return resultado


def _decimal_param(parametros: dict, clave: str, defecto: float) -> float:
    valor = parametros.get(clave)
    if valor in (None, ""):
        return defecto
    try:
        return float(str(valor).replace(",", "."))
    except ValueError:
        return defecto


def _filas_categoria_valor(
    tabla: Tabla,
    columna_x: Columna,
    columna_y: Columna,
    columna_grupo: Columna | None,
) -> tuple[list[dict[str, Any]], int, dict[str, int]]:
    """Filas (categoría, valor, grupo) utilizables, ausentes contados.

    La categoría y el grupo se etiquetan según el tipo de su columna
    (la misma fecha en dos escrituras es una sola categoría); el
    vacío queda fuera y contado, como en el gráfico de barras. Un
    valor no vacío que no es número bloquea sin gráfico, como en el
    resto del banco.
    """
    pares_y, ausentes_y = _numeros_de(tabla, columna_y)
    registro_x: dict = {}
    registro_grupo: dict = {}
    filas: list[dict[str, Any]] = []
    ausentes_x = 0
    ausentes_grupo = 0
    for fila, numero_y in pares_y:
        if es_vacio(fila.get(columna_x.nombre)):
            ausentes_x += 1
            continue
        grupo = None
        if columna_grupo is not None:
            if es_vacio(fila.get(columna_grupo.nombre)):
                ausentes_grupo += 1
                continue
            grupo = etiqueta_canonica(
                fila.get(columna_grupo.nombre), columna_grupo.tipo, registro_grupo
            )
        filas.append(
            {
                "categoria": etiqueta_canonica(
                    fila.get(columna_x.nombre), columna_x.tipo, registro_x
                ),
                "valor": numero_y,
                "grupo": grupo,
            }
        )
    ausentes = ausentes_y + ausentes_x + ausentes_grupo
    detalle = {"y": ausentes_y, "x": ausentes_x, "grupo": ausentes_grupo}
    return filas, ausentes, detalle


def _sumar_por(filas: list[dict], claves: tuple[str, ...]) -> list[dict[str, Any]]:
    """Suma el valor por combinación de claves, orden de llegada."""
    orden: list[tuple] = []
    sumas: dict[tuple, list[float]] = {}
    cuentas: dict[tuple, int] = {}
    for fila in filas:
        clave = tuple(fila[clave_] for clave_ in claves)
        if clave not in sumas:
            orden.append(clave)
            sumas[clave] = []
            cuentas[clave] = 0
        sumas[clave].append(fila["valor"])
        cuentas[clave] += 1
    salida = []
    for clave in orden:
        entrada = dict(zip(claves, clave, strict=True))
        entrada["valor"] = math.fsum(sumas[clave])
        entrada["filas"] = cuentas[clave]
        salida.append(entrada)
    return salida


def _resultado_grafico_nuevo(
    pieza: PiezaBanco,
    tabla: Tabla,
    tipo: str,
    columna_x: Columna,
    columna_y: Columna,
    columna_grupo: Columna | None,
    columnas_tabla: tuple[Columna, ...],
    filas_tabla: list[dict],
    grafico_extra: dict[str, Any],
    puntos: list[dict],
    usadas: int,
    ausentes: int,
    detalle_ausentes: dict[str, int],
    supuestos: list[str],
    avisos: list[str],
) -> dict:
    """Resultado común de los tipos nuevos: gráfico + tabla exacta.

    El gráfico lleva ``tipo`` y ``puntos`` como los de siempre (la
    aptitud para dashboard y la tabla exacta no cambian) más los
    datos propios de cada tipo (porciones, series, celdas…) para que
    el dibujo SVG los pinte sin recalcular nada.
    """
    nombre = NOMBRES_TIPO_GRAFICO.get(tipo, tipo)
    resultado = _resultado_base("grafico", f"gráfico de {nombre} · {len(puntos)} puntos")
    resultado["tabla"] = _tabla_a_dict(Tabla(columnas_tabla, filas_tabla))
    grafico = {
        "tipo": tipo,
        "columna_x": columna_x.nombre,
        "columna_y": columna_y.nombre,
        "puntos": puntos,
    }
    if columna_grupo is not None:
        grafico["columna_grupo"] = columna_grupo.nombre
    grafico.update(grafico_extra)
    resultado["grafico"] = grafico
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(filas_tabla)
    resultado["filas_usadas"] = usadas
    resultado["ausentes"] = ausentes
    if ausentes:
        partes = []
        if detalle_ausentes.get("y"):
            partes.append(f"{detalle_ausentes['y']} sin «{columna_y.nombre}»")
        if detalle_ausentes.get("x"):
            partes.append(f"{detalle_ausentes['x']} sin «{columna_x.nombre}»")
        if detalle_ausentes.get("grupo") and columna_grupo is not None:
            partes.append(f"{detalle_ausentes['grupo']} sin «{columna_grupo.nombre}»")
        avisos = [
            f"El gráfico usa {usadas} de {len(tabla.filas)} filas: "
            f"{ausentes} quedan fuera por valor vacío ({', '.join(partes)}). "
            "La tabla exacta lleva solo lo dibujado."
        ] + avisos
    resultado["avisos"] = avisos
    resultado["supuestos"] = [
        f"Filas que llegan: {len(tabla.filas)}; usadas: {usadas}; "
        f"fuera por valor vacío: {ausentes}."
    ] + supuestos
    return resultado


def _ejecutar_grafico_presentacion(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    """Tipos de presentación nuevos de «Gráfico», en vivo y sin R.

    Tarta/rosquilla, pirámide, área, embudo, cascada, mapa de calor,
    barras horizontales y barras apiladas/agrupadas. Donde una
    categoría se repite, el valor se suma y se declara (tarta,
    pirámide, mapa de calor, apiladas/agrupadas); donde manda el
    orden de llegada (área, embudo, cascada, horizontales) cada fila
    es un paso, como en línea y barras. Cada tipo lleva su tabla
    exacta detrás con las cifras dibujadas.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    tipo = str(parametros.get("tipo_grafico") or "barras")
    if tipo not in TIPOS_GRAFICO:
        raise ErrorPiezaBanco(
            f"El tipo de gráfico «{tipo}» no existe. Elige uno de: "
            + ", ".join(NOMBRES_TIPO_GRAFICO[t] for t in TIPOS_GRAFICO)
            + "."
        )
    columna_x = _columna_o_error(tabla, str(parametros.get("columna_x") or ""), pieza)
    columna_y = _columna_o_error(tabla, str(parametros.get("columna_y") or ""), pieza)
    columna_grupo = None
    if tipo in TIPOS_GRAFICO_CON_GRUPO:
        columna_grupo = _columna_o_error(tabla, str(parametros.get("columna_grupo") or ""), pieza)
    filas, ausentes, detalle = _filas_categoria_valor(tabla, columna_x, columna_y, columna_grupo)
    usadas = len(filas)
    if not filas:
        raise ErrorPiezaBanco(
            "No hay nada que dibujar: ninguna fila trae a la vez "
            f"«{columna_x.nombre}» y un valor en «{columna_y.nombre}»"
            + (f" y grupo en «{columna_grupo.nombre}»" if columna_grupo else "")
            + ". Revisa la pieza anterior o elige otras columnas."
        )
    nombre = NOMBRES_TIPO_GRAFICO[tipo]

    if tipo in ("area", "barras_horizontales", "embudo", "cascada"):
        avisos: list[str] = []
        supuestos: list[str] = []
        if tipo == "embudo":
            negativos = [f for f in filas if f["valor"] < 0]
            if negativos:
                raise ErrorPiezaBanco(
                    "El embudo no admite valores negativos: "
                    f"{len(negativos)} {'paso vale' if len(negativos) == 1 else 'pasos valen'} "
                    "menos que cero y un embudo cuenta cuántos quedan en "
                    "cada paso. Revisa «" + columna_y.nombre + "» o usa barras."
                )
            if filas[0]["valor"] == 0:
                raise ErrorPiezaBanco(
                    "El primer paso del embudo vale cero, así que no hay "
                    "conversión que repartir. Revisa el orden de las filas "
                    "o elige otras columnas."
                )
            if any(filas[i]["valor"] > filas[i - 1]["valor"] for i in range(1, len(filas))):
                avisos.append(
                    "Ojo: algún paso tiene más que el anterior; en un "
                    "embudo eso suele ser un orden cambiado o pasos que "
                    "no son la misma cohorte. Se dibuja tal cual llega."
                )
            primero = filas[0]["valor"]
            filas_tabla = []
            puntos = []
            for i, fila in enumerate(filas):
                anterior = filas[i - 1]["valor"] if i else None
                conversion = 100.0 * fila["valor"] / anterior if anterior not in (None, 0) else None
                del_primero = 100.0 * fila["valor"] / primero
                filas_tabla.append(
                    {
                        columna_x.nombre: fila["categoria"],
                        columna_y.nombre: _normalizar(fila["valor"]),
                        "porcentaje del primer paso": _normalizar(del_primero),
                        "conversión desde el paso anterior (%)": (
                            _normalizar(conversion) if conversion is not None else None
                        ),
                    }
                )
                puntos.append(
                    {
                        "x": fila["categoria"],
                        "y": _normalizar(fila["valor"]),
                        "porcentaje_del_primero": _normalizar(del_primero),
                        "conversion_anterior": (
                            _normalizar(conversion) if conversion is not None else None
                        ),
                    }
                )
            supuestos.append(
                "Cada fila es un paso en el orden que llega; el "
                "porcentaje reparte el primer paso y la conversión "
                "compara con el paso anterior."
            )
            return _resultado_grafico_nuevo(
                pieza,
                tabla,
                tipo,
                columna_x,
                columna_y,
                None,
                (
                    Columna(columna_x.nombre, "texto"),
                    Columna(columna_y.nombre, "numero"),
                    Columna("porcentaje del primer paso", "numero"),
                    Columna("conversión desde el paso anterior (%)", "numero"),
                ),
                filas_tabla,
                {"pasos": puntos},
                puntos,
                usadas,
                ausentes,
                detalle,
                supuestos,
                avisos,
            )
        if tipo == "cascada":
            acumulado = 0.0
            filas_tabla = []
            puntos = []
            for fila in filas:
                desde = acumulado
                acumulado += fila["valor"]
                filas_tabla.append(
                    {
                        columna_x.nombre: fila["categoria"],
                        "cambio": _normalizar(fila["valor"]),
                        "desde": _normalizar(desde),
                        "acumulado": _normalizar(acumulado),
                    }
                )
                puntos.append(
                    {
                        "x": fila["categoria"],
                        "y": _normalizar(fila["valor"]),
                        "desde": _normalizar(desde),
                        "hasta": _normalizar(acumulado),
                        "acumulado": _normalizar(acumulado),
                    }
                )
            supuestos.append(
                "Cada fila es un cambio (+/−) en el orden que llega; "
                "cada barra va del acumulado anterior al nuevo, y el "
                "acumulado final es la suma de todos los cambios: "
                f"{formatear_numero_es(_normalizar(acumulado))}."
            )
            return _resultado_grafico_nuevo(
                pieza,
                tabla,
                tipo,
                columna_x,
                columna_y,
                None,
                (
                    Columna(columna_x.nombre, "texto"),
                    Columna("cambio", "numero"),
                    Columna("desde", "numero"),
                    Columna("acumulado", "numero"),
                ),
                filas_tabla,
                {"pasos": puntos},
                puntos,
                usadas,
                ausentes,
                detalle,
                supuestos,
                avisos,
            )
        # área y barras horizontales: una fila, un punto, orden de llegada.
        puntos = [{"x": fila["categoria"], "y": _normalizar(fila["valor"])} for fila in filas]
        filas_tabla = [
            {columna_x.nombre: punto["x"], columna_y.nombre: punto["y"]} for punto in puntos
        ]
        supuestos.append(
            "Se dibuja en el orden que llega la tabla, sin reordenar "
            "en silencio; si una categoría se repite, sale repetida "
            "(agrupa antes con «Agrupar y resumir» si quieres sumarla)."
            if tipo == "area"
            else "Barras tumbadas en el orden que llega la tabla: "
            "cómodas cuando las etiquetas son largas."
        )
        extra: dict[str, Any] = (
            {"relleno": True} if tipo == "area" else {"orientacion": "horizontal"}
        )
        return _resultado_grafico_nuevo(
            pieza,
            tabla,
            tipo,
            columna_x,
            columna_y,
            None,
            (Columna(columna_x.nombre, "texto"), Columna(columna_y.nombre, "numero")),
            filas_tabla,
            extra,
            puntos,
            usadas,
            ausentes,
            detalle,
            supuestos,
            avisos,
        )

    if tipo in ("tarta", "rosquilla"):
        agregadas = _sumar_por(filas, ("categoria",))
        negativas = [a for a in agregadas if a["valor"] < 0]
        if negativas:
            nombres = ", ".join(f"«{a['categoria']}»" for a in negativas[:5])
            raise ErrorPiezaBanco(
                f"La {nombre} no admite valores negativos ({nombres} "
                "suma menos que cero): una porción no puede ser "
                "negativa. Revisa «" + columna_y.nombre + "» o usa barras, que sí enseñan el signo."
            )
        total = math.fsum(a["valor"] for a in agregadas)
        if total <= 0:
            raise ErrorPiezaBanco(
                f"La {nombre} suma cero: no hay total que repartir en "
                "porciones. Revisa «" + columna_y.nombre + "» o elige otra columna."
            )
        umbral = _decimal_param(parametros, "umbral_otras_pct", 0.0)
        avisos = []
        porciones = []
        otras: list[dict] = []
        for agregada in agregadas:
            porcentaje = 100.0 * agregada["valor"] / total
            if umbral > 0 and porcentaje < umbral and len(agregadas) > 1:
                otras.append(agregada)
            else:
                porciones.append({**agregada, "porcentaje": porcentaje})
        if otras and porciones:
            valor_otras = math.fsum(a["valor"] for a in otras)
            porciones.append(
                {
                    "categoria": "Otras",
                    "valor": valor_otras,
                    "filas": sum(a["filas"] for a in otras),
                    "porcentaje": 100.0 * valor_otras / total,
                }
            )
            avisos.append(
                f"«Otras» junta {len(otras)} "
                f"{'categoría' if len(otras) == 1 else 'categorías'} por debajo del "
                f"{formatear_numero_es(_normalizar(umbral))} % ("
                + ", ".join(f"«{a['categoria']}»" for a in otras)
                + "); su valor sumado va en la tabla exacta."
            )
        elif otras:
            # Todas bajo el corte: juntarlas en una sola porción del
            # 100 % no dice nada; se enseñan todas y se declara.
            porciones = [{**a, "porcentaje": 100.0 * a["valor"] / total} for a in agregadas]
            avisos.append(
                "Todas las porciones quedan por debajo del corte de "
                "«Otras», así que no se junta ninguna: se enseñan todas."
            )
        if len(porciones) > 8:
            avisos.append(
                f"Ojo: {len(porciones)} porciones se leen mal en una "
                f"{nombre}; unas barras comparan mejor. Puedes juntar "
                "las pequeñas con el corte de «Otras»."
            )
        if any(a["filas"] > 1 for a in agregadas):
            avisos.append(
                "Las categorías repetidas se han sumado antes de "
                "repartir el total; la tabla exacta lleva la suma."
            )
        angulo = 0.0
        filas_tabla = []
        puntos = []
        for porcion in porciones:
            grados = 360.0 * porcion["valor"] / total
            filas_tabla.append(
                {
                    columna_x.nombre: porcion["categoria"],
                    columna_y.nombre: _normalizar(porcion["valor"]),
                    "porcentaje": _normalizar(porcion["porcentaje"]),
                    "ángulo (grados)": _normalizar(grados),
                }
            )
            puntos.append(
                {
                    "x": porcion["categoria"],
                    "y": _normalizar(porcion["valor"]),
                    "porcentaje": _normalizar(porcion["porcentaje"]),
                    "angulo_desde": _normalizar(angulo),
                    "angulo_hasta": _normalizar(angulo + grados),
                    "etiqueta": (
                        f"{porcion['categoria']} · "
                        f"{formatear_numero_es(_normalizar(porcion['porcentaje']))} %"
                    ),
                }
            )
            angulo += grados
        supuestos = [
            f"Total repartido: {formatear_numero_es(_normalizar(total))} "
            f"de «{columna_y.nombre}»; los porcentajes suman 100 y cada "
            "ángulo es su parte de 360°."
            + (" La rosquilla deja el centro libre para el total." if tipo == "rosquilla" else "")
        ]
        return _resultado_grafico_nuevo(
            pieza,
            tabla,
            tipo,
            columna_x,
            columna_y,
            None,
            (
                Columna(columna_x.nombre, "texto"),
                Columna(columna_y.nombre, "numero"),
                Columna("porcentaje", "numero"),
                Columna("ángulo (grados)", "numero"),
            ),
            filas_tabla,
            {
                "porciones": puntos,
                "total": _normalizar(total),
                "hueco_central": 0.55 if tipo == "rosquilla" else 0,
            },
            puntos,
            usadas,
            ausentes,
            detalle,
            supuestos,
            avisos,
        )

    if tipo == "piramide":
        assert columna_grupo is not None
        agregadas = _sumar_por(filas, ("categoria", "grupo"))
        grupos: list[str] = []
        for fila in filas:
            if fila["grupo"] not in grupos:
                grupos.append(fila["grupo"])
        if len(grupos) != 2:
            raise ErrorPiezaBanco(
                "La pirámide enfrenta exactamente dos grupos y en «"
                + columna_grupo.nombre
                + f"» hay {len(grupos)}"
                + (f" ({', '.join('«' + g + '»' for g in grupos[:6])})" if grupos else "")
                + ". Filtra antes a los dos que quieres enfrentar o "
                "usa barras agrupadas."
            )
        negativas = [a for a in agregadas if a["valor"] < 0]
        if negativas:
            raise ErrorPiezaBanco(
                "La pirámide no admite valores negativos: cada lado "
                "cuenta cuántos hay en su tramo. Revisa «"
                + columna_y.nombre
                + "» o usa barras agrupadas."
            )
        tramos: list[str] = []
        for fila in filas:
            if fila["categoria"] not in tramos:
                tramos.append(fila["categoria"])
        orden = str(parametros.get("orden_tramos") or "como_llegan")
        if orden == "de_menor_a_mayor":
            tramos.sort(key=lambda t: _clave_orden_grupo(t, columna_x.tipo))
        elif orden != "como_llegan":
            raise ErrorPiezaBanco(
                "Elige el orden de los tramos: como llegan en la tabla o de menor a mayor."
            )
        por_clave = {(a["categoria"], a["grupo"]): a["valor"] for a in agregadas}
        total = math.fsum(a["valor"] for a in agregadas)
        en_porcentaje = str(parametros.get("piramide_en") or "conteo") == "porcentaje"
        if en_porcentaje and total <= 0:
            raise ErrorPiezaBanco(
                "La pirámide en porcentaje suma cero: no hay total que "
                "repartir. Revisa «" + columna_y.nombre + "»."
            )
        filas_tabla = []
        puntos = []
        faltan = 0
        for tramo in tramos:
            for indice, grupo in enumerate(grupos):
                valor = por_clave.get((tramo, grupo))
                if valor is None:
                    valor = 0.0
                    faltan += 1
                porcentaje = 100.0 * valor / total if total > 0 else 0.0
                dibujado = porcentaje if en_porcentaje else valor
                filas_tabla.append(
                    {
                        columna_x.nombre: tramo,
                        columna_grupo.nombre: grupo,
                        columna_y.nombre: _normalizar(valor),
                        "porcentaje del total": _normalizar(porcentaje),
                    }
                )
                puntos.append(
                    {
                        "x": tramo,
                        # Primer grupo a la izquierda (negativo solo
                        # para dibujar; la tabla lleva el valor real).
                        "y": _normalizar(-dibujado if indice == 0 else dibujado),
                        "grupo": grupo,
                        "valor": _normalizar(valor),
                        "porcentaje": _normalizar(porcentaje),
                    }
                )
        avisos = []
        if faltan:
            combinaciones = (
                "combinación tramo × grupo no llega"
                if faltan == 1
                else "combinaciones tramo × grupo no llegan"
            )
            avisos.append(
                f"{faltan} {combinaciones} en la tabla y salen a cero "
                "en la tabla exacta, sin inventar filas."
            )
        supuestos = [
            f"«{grupos[0]}» va a la izquierda y «{grupos[1]}» a la "
            "derecha; los tramos van "
            + ("de menor a mayor." if orden == "de_menor_a_mayor" else "en el orden que llegan."),
            "El porcentaje es sobre el total de los dos grupos, para "
            "que los dos lados se comparen en la misma escala."
            if en_porcentaje
            else "Se dibuja el conteo; la tabla exacta lleva también "
            "el porcentaje sobre el total de los dos grupos.",
        ]
        return _resultado_grafico_nuevo(
            pieza,
            tabla,
            tipo,
            columna_x,
            columna_y,
            columna_grupo,
            (
                Columna(columna_x.nombre, "texto"),
                Columna(columna_grupo.nombre, "texto"),
                Columna(columna_y.nombre, "numero"),
                Columna("porcentaje del total", "numero"),
            ),
            filas_tabla,
            {"grupos": grupos, "tramos": tramos, "en": "porcentaje" if en_porcentaje else "conteo"},
            puntos,
            usadas,
            ausentes,
            detalle,
            supuestos,
            avisos,
        )

    if tipo in ("barras_apiladas", "barras_agrupadas", "mapa_calor"):
        assert columna_grupo is not None
        agregadas = _sumar_por(filas, ("categoria", "grupo"))
        categorias: list[str] = []
        grupos = []
        for fila in filas:
            if fila["categoria"] not in categorias:
                categorias.append(fila["categoria"])
            if fila["grupo"] not in grupos:
                grupos.append(fila["grupo"])
        por_clave = {(a["categoria"], a["grupo"]): a["valor"] for a in agregadas}
        filas_tabla = []
        puntos = []
        faltan = 0
        if tipo == "mapa_calor":
            valores = [a["valor"] for a in agregadas]
            minimo, maximo = min(valores), max(valores)
            rango = maximo - minimo
            for categoria in categorias:
                for grupo in grupos:
                    valor = por_clave.get((categoria, grupo))
                    if valor is None:
                        faltan += 1
                        filas_tabla.append(
                            {
                                columna_x.nombre: categoria,
                                columna_grupo.nombre: grupo,
                                columna_y.nombre: None,
                            }
                        )
                        continue
                    intensidad = (valor - minimo) / rango if rango > 0 else 0.5
                    filas_tabla.append(
                        {
                            columna_x.nombre: categoria,
                            columna_grupo.nombre: grupo,
                            columna_y.nombre: _normalizar(valor),
                        }
                    )
                    puntos.append(
                        {
                            "x": categoria,
                            "y": grupo,
                            "valor": _normalizar(valor),
                            "intensidad": _normalizar(intensidad),
                        }
                    )
            avisos = []
            if faltan:
                avisos.append(
                    f"{faltan} {'celda no llega' if faltan == 1 else 'celdas no llegan'} "
                    "en la tabla: salen vacías en la tabla exacta, no a cero."
                )
            supuestos = [
                f"El color va del mínimo ({formatear_numero_es(_normalizar(minimo))}) "
                f"al máximo ({formatear_numero_es(_normalizar(maximo))}) de "
                "las celdas que llegan; la cifra exacta va en la tabla, "
                "el color solo orienta."
            ]
            return _resultado_grafico_nuevo(
                pieza,
                tabla,
                tipo,
                columna_x,
                columna_y,
                columna_grupo,
                (
                    Columna(columna_x.nombre, "texto"),
                    Columna(columna_grupo.nombre, "texto"),
                    Columna(columna_y.nombre, "numero"),
                ),
                filas_tabla,
                {
                    "categorias": categorias,
                    "grupos": grupos,
                    "celdas": puntos,
                    "minimo": _normalizar(minimo),
                    "maximo": _normalizar(maximo),
                },
                puntos,
                usadas,
                ausentes,
                detalle,
                supuestos,
                avisos,
            )
        # Apiladas / agrupadas: serie por grupo, cero declarado si falta.
        for categoria in categorias:
            total_categoria = math.fsum(por_clave.get((categoria, grupo), 0.0) for grupo in grupos)
            for grupo in grupos:
                valor = por_clave.get((categoria, grupo))
                if valor is None:
                    valor = 0.0
                    faltan += 1
                fila_tabla = {
                    columna_x.nombre: categoria,
                    columna_grupo.nombre: grupo,
                    columna_y.nombre: _normalizar(valor),
                }
                if tipo == "barras_apiladas":
                    fila_tabla["total de la categoría"] = _normalizar(total_categoria)
                filas_tabla.append(fila_tabla)
                puntos.append(
                    {
                        "x": categoria,
                        "y": _normalizar(valor),
                        "serie": grupo,
                    }
                )
        avisos = []
        if faltan:
            combinaciones = (
                "combinación categoría × grupo no llega"
                if faltan == 1
                else "combinaciones categoría × grupo no llegan"
            )
            avisos.append(f"{faltan} {combinaciones} y salen a cero en la tabla exacta.")
        if tipo == "barras_apiladas" and any(a["valor"] < 0 for a in agregadas):
            avisos.append(
                "Ojo: hay valores negativos y apilarlos mezcla sumas y "
                "restas en la misma barra; las agrupadas enseñan cada "
                "grupo por separado."
            )
        supuestos = [
            "Cada categoría suma sus grupos en una barra; el total de "
            "cada categoría va en la tabla exacta."
            if tipo == "barras_apiladas"
            else "Una barra por grupo dentro de cada categoría, en el "
            "orden que llegan categorías y grupos."
        ]
        columnas_tabla = (
            Columna(columna_x.nombre, "texto"),
            Columna(columna_grupo.nombre, "texto"),
            Columna(columna_y.nombre, "numero"),
        ) + ((Columna("total de la categoría", "numero"),) if tipo == "barras_apiladas" else ())
        return _resultado_grafico_nuevo(
            pieza,
            tabla,
            tipo,
            columna_x,
            columna_y,
            columna_grupo,
            columnas_tabla,
            filas_tabla,
            {"categorias": categorias, "series": grupos},
            puntos,
            usadas,
            ausentes,
            detalle,
            supuestos,
            avisos,
        )
    raise ErrorPiezaBanco(
        f"El tipo de gráfico «{tipo}» no existe. Elige uno de: "
        + ", ".join(NOMBRES_TIPO_GRAFICO[t] for t in TIPOS_GRAFICO)
        + "."
    )


def _ejecutar_grafico(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    tipo_grafico = str(parametros.get("tipo_grafico") or "barras")
    if tipo_grafico not in ("barras", "linea", "dispersion"):
        return _ejecutar_grafico_presentacion(pieza, entradas)
    columna_x = _columna_o_error(tabla, str(parametros.get("columna_x") or ""), pieza)
    columna_y = _columna_o_error(tabla, str(parametros.get("columna_y") or ""), pieza)
    pares_y, ausentes_y = _numeros_de(tabla, columna_y)
    puntos: list[dict[str, Any]] = []
    ausentes_x = 0
    malos_x: list[Any] = []
    for fila, numero_y in pares_y:
        valor_x = fila.get(columna_x.nombre)
        if es_vacio(valor_x):
            ausentes_x += 1
            continue
        if tipo_grafico == "dispersion":
            try:
                numero_x = _numero_de(valor_x, columna_x)
            except ValueError:
                malos_x.append(valor_x)
                continue
            puntos.append({"x": _normalizar(numero_x), "y": _normalizar(numero_y)})
        else:
            puntos.append({"x": etiqueta_grupo(valor_x), "y": _normalizar(numero_y)})
    if malos_x:
        raise ErrorPiezaBanco(
            str(error_valores_que_no_encajan(columna_x.nombre, malos_x, _tipo_numerico(columna_x)))
        )
    ausentes = ausentes_y + ausentes_x
    filas_exactas = [
        {columna_x.nombre: punto["x"], columna_y.nombre: punto["y"]} for punto in puntos
    ]
    columnas = (
        Columna(columna_x.nombre, "numero" if tipo_grafico == "dispersion" else "texto"),
        Columna(columna_y.nombre, "numero"),
    )
    resultado = _resultado_base("grafico", f"gráfico de {tipo_grafico} · {len(puntos)} puntos")
    resultado["tabla"] = _tabla_a_dict(Tabla(columnas, filas_exactas))
    resultado["grafico"] = {
        "tipo": tipo_grafico,
        "columna_x": columna_x.nombre,
        "columna_y": columna_y.nombre,
        "puntos": puntos,
    }
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(puntos)
    resultado["filas_usadas"] = len(puntos)
    resultado["ausentes"] = ausentes
    if ausentes:
        resultado["avisos"].append(
            f"El gráfico dibuja {len(puntos)} de {len(tabla.filas)} filas: "
            f"{ausentes} quedan fuera por valor vacío "
            f"({ausentes_y} sin «{columna_y.nombre}» y {ausentes_x} sin "
            f"«{columna_x.nombre}»). La tabla exacta de al lado lleva solo "
            "los puntos dibujados."
        )
    if not puntos:
        resultado["avisos"].append(
            "No hay puntos que dibujar con estas columnas; revisa la tabla que llega a esta pieza."
        )
    if tipo_grafico == "barras" and len(puntos) > 30:
        # Antes las barras se pisaban en 320 px y las etiquetas se
        # solapaban sin decirlo: ahora el gráfico se desplaza a lo
        # ancho y la tabla exacta sigue llevando todas.
        resultado["avisos"].append(
            f"Hay {len(puntos)} categorías: el gráfico se desplaza a lo "
            "ancho para que cada barra y su etiqueta se lean, y la tabla "
            "exacta de al lado lleva todas. Si quieres comparar de un "
            "vistazo, agrupa antes las categorías pequeñas."
        )
    return resultado


def _clave_palabra(palabra: str) -> str:
    """Palabra para contar: minúsculas y sin acentos, pero la ñ es ñ.

    «Árbol», «árbol» y «ARBOL» cuentan como la misma; «ano» y «año»
    no se funden, porque en español son palabras distintas.
    """
    protegida = palabra.casefold().replace("ñ", "\x00")
    descompuesta = unicodedata.normalize("NFD", protegida)
    sin_acentos = "".join(c for c in descompuesta if not unicodedata.combining(c))
    return sin_acentos.replace("\x00", "ñ")


_PATRON_PALABRA = re.compile(r"[^\W\d_]+", re.UNICODE)


def _ejecutar_palabras(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    """«Palabras más repetidas»: contar palabras, en vivo y sin R.

    Tokeniza cada respuesta en palabras (letras; los números y la
    puntuación separan y no cuentan), las cuenta sin mayúsculas ni
    acentos enseñando la escritura más frecuente, quita las vacías
    de la lista visible si así se pide y dice en cuántas respuestas
    sale cada una. No lematiza ni entiende negaciones, y lo declara.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna = _columna_o_error(tabla, str(parametros.get("columna_texto") or ""), pieza)
    top_n = entero_param(pieza, "top_n", 20) or 20
    minimo_letras = entero_param(pieza, "minimo_letras", 3) or 3
    quitar_vacias = str(parametros.get("quitar_vacias") or "si") == "si"
    lista_vacias = parametros.get("palabras_vacias")
    if isinstance(lista_vacias, str) and lista_vacias.strip():
        vacias = {
            _clave_palabra(trozo.strip())
            for trozo in re.split(r"[,\s]+", lista_vacias)
            if trozo.strip()
        }
    else:
        vacias = {_clave_palabra(palabra) for palabra in PALABRAS_VACIAS_ES}
    conteo: dict[str, int] = {}
    respuestas_con: dict[str, int] = {}
    escrituras: dict[str, dict[str, int]] = {}
    usadas = 0
    ausentes = 0
    palabras_totales = 0
    quitadas_vacias = 0
    quitadas_cortas = 0
    for fila in tabla.filas:
        valor = fila.get(columna.nombre)
        if es_vacio(valor):
            ausentes += 1
            continue
        usadas += 1
        en_esta: set[str] = set()
        for palabra in _PATRON_PALABRA.findall(str(valor)):
            clave = _clave_palabra(palabra)
            if len(clave) < minimo_letras:
                quitadas_cortas += 1
                continue
            if quitar_vacias and clave in vacias:
                quitadas_vacias += 1
                continue
            palabras_totales += 1
            conteo[clave] = conteo.get(clave, 0) + 1
            en_esta.add(clave)
            forma = palabra.casefold()
            escrituras.setdefault(clave, {})[forma] = (
                escrituras.setdefault(clave, {}).get(forma, 0) + 1
            )
        for clave in en_esta:
            respuestas_con[clave] = respuestas_con.get(clave, 0) + 1
    if not usadas:
        raise ErrorPiezaBanco(
            f"«{columna.nombre}» está vacía en todas las filas que "
            "llegan: no hay respuestas de las que contar palabras."
        )
    if not conteo:
        raise ErrorPiezaBanco(
            "No queda ninguna palabra que contar en «"
            + columna.nombre
            + f"»: {quitadas_vacias} vacías quitadas y {quitadas_cortas} "
            f"por debajo de {minimo_letras} letras. Baja el mínimo o "
            "deja de quitar las vacías para verlas."
        )
    ordenadas = sorted(conteo.items(), key=lambda par: (-par[1], par[0]))
    filas_tabla = []
    for clave, veces in ordenadas[:top_n]:
        forma = max(escrituras[clave].items(), key=lambda par: (par[1], par[0]))[0]
        filas_tabla.append(
            {
                "palabra": forma,
                "veces": veces,
                "en cuántas respuestas": respuestas_con[clave],
                "porcentaje de las palabras contadas": _normalizar(
                    100.0 * veces / palabras_totales
                ),
            }
        )
    resultado = _resultado_base(
        "tabla",
        f"palabras más repetidas de {columna.nombre} · "
        f"{len(conteo)} distintas en {usadas} respuestas",
    )
    resultado["tabla"] = _tabla_a_dict(
        Tabla(
            (
                Columna("palabra", "texto"),
                Columna("veces", "entero"),
                Columna("en cuántas respuestas", "entero"),
                Columna("porcentaje de las palabras contadas", "numero"),
            ),
            filas_tabla,
        )
    )
    resultado["cifra"] = {
        "palabras_contadas": palabras_totales,
        "palabras_distintas": len(conteo),
        "respuestas_con_texto": usadas,
        "palabras_vacias_quitadas": quitadas_vacias,
        "palabras_cortas_quitadas": quitadas_cortas,
    }
    if ordenadas:
        resultado["cifra"]["mas_repetida_veces"] = ordenadas[0][1]
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(filas_tabla)
    resultado["filas_usadas"] = usadas
    resultado["ausentes"] = ausentes
    avisos = []
    if ausentes:
        avisos.append(
            f"Se han contado {usadas} de {len(tabla.filas)} filas: "
            f"{ausentes} tienen «{columna.nombre}» vacío y quedan fuera, contadas."
        )
    if len(conteo) > top_n:
        avisos.append(
            f"Se enseñan las {top_n} más repetidas de {len(conteo)} "
            "palabras distintas; sube «Cuántas palabras enseñar» para ver más."
        )
    resultado["avisos"] = avisos
    resultado["supuestos"] = [
        f"Filas que llegan: {len(tabla.filas)}; respuestas con texto: "
        f"{usadas}; vacías fuera: {ausentes}. Palabras contadas: "
        f"{palabras_totales}; vacías quitadas: {quitadas_vacias}; "
        f"cortas (menos de {minimo_letras} letras) quitadas: {quitadas_cortas}.",
        "Se cuenta sin mayúsculas ni acentos (la ñ se respeta) y se "
        "enseña la escritura más frecuente. No lematiza: «corre» y "
        "«corriendo» son palabras distintas. No entiende negaciones: "
        "«no me gusta» cuenta «gusta» igual que «me gusta».",
        (
            f"Palabras vacías quitadas: la lista visible de la pieza ({len(vacias)} palabras)."
            if quitar_vacias
            else "No se quitan palabras vacías: «de», «la» y «que» salen contadas como las demás."
        ),
    ]
    return resultado


def _ejecutar_roc(pieza: PiezaBanco, entradas: list[dict], contexto: dict) -> dict:
    """«Curva ROC y AUC», híbrida como correlación.

    Curva, AUC (por rangos, empates promediados), tabla de umbrales
    con sensibilidad/especificidad/VPP/VPN y umbral elegido se
    calculan en la pieza, también sin R. El intervalo de confianza
    del AUC (DeLong) lo da R con el código generado de la pieza;
    sin R queda en espera en ámbar, enviable sin intervalo inventado.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna_realidad = _columna_o_error(tabla, str(parametros.get("columna_realidad") or ""), pieza)
    columna_puntuacion = _columna_o_error(
        tabla, str(parametros.get("columna_puntuacion") or ""), pieza
    )
    valor_si = str(parametros.get("valor_si") or "").strip()
    direccion = str(parametros.get("direccion") or "mayor_es_si")
    signo = 1.0 if direccion == "mayor_es_si" else -1.0
    nivel = _decimal_param(parametros, "nivel_confianza", 0.95)
    _numeros_de(tabla, columna_puntuacion)
    registro: dict = {}
    casos: list[tuple[bool, float]] = []
    etiquetas: dict[str, int] = {}
    ausentes = 0
    for fila in tabla.filas:
        realidad = fila.get(columna_realidad.nombre)
        puntuacion = fila.get(columna_puntuacion.nombre)
        if es_vacio(realidad) or es_vacio(puntuacion):
            ausentes += 1
            continue
        etiqueta = etiqueta_canonica(realidad, columna_realidad.tipo, registro)
        etiquetas[etiqueta] = etiquetas.get(etiqueta, 0) + 1
        casos.append((etiqueta, signo * _numero_de(puntuacion, columna_puntuacion)))
    if len(etiquetas) > 2:
        raise ErrorPiezaBanco(
            "La realidad tiene que tener dos valores y en «"
            + columna_realidad.nombre
            + f"» hay {len(etiquetas)} ({', '.join('«' + e + '»' for e in list(etiquetas)[:6])}). "
            "Agrupa o filtra antes a los dos que quieres separar."
        )
    if valor_si not in etiquetas:
        raise ErrorPiezaBanco(
            f"El valor «{valor_si}» no sale en «{columna_realidad.nombre}»"
            + (f" (salen: {', '.join('«' + e + '»' for e in etiquetas)}). " if etiquetas else ". ")
            + "Escríbelo tal cual sale en la columna."
        )
    positivos = [p for etiqueta, p in casos if etiqueta == valor_si]
    negativos = [p for etiqueta, p in casos if etiqueta != valor_si]
    n_si, n_no = len(positivos), len(negativos)
    if not n_si or not n_no:
        raise ErrorPiezaBanco(
            "No hay curva que dibujar: hacen falta casos de «sí» y de "
            f"«no» con puntuación, y hay {n_si} de «sí» y {n_no} de «no» "
            f"({ausentes} filas fuera por valor vacío)."
        )
    # AUC por rangos (Mann-Whitney): empates promediados, como R.
    rangos = _rangos([p for _, p in casos])
    suma_rangos_si = math.fsum(
        rango for (etiqueta, _), rango in zip(casos, rangos, strict=True) if etiqueta == valor_si
    )
    auc = (suma_rangos_si - n_si * (n_si + 1) / 2) / (n_si * n_no)
    # Tabla de umbrales: cada puntuación distinta como corte (>= = «sí»
    # en la dirección elegida; el umbral se enseña en la puntuación
    # original, sin el signo de la inversión).
    umbrales = sorted({p for _, p in casos}, reverse=True)
    filas_tabla = []
    puntos_curva = [{"x": 0, "y": 0}]
    mejor_youden: tuple[float, float, float] | None = None
    for umbral in umbrales:
        vp = sum(1 for p in positivos if p >= umbral)
        fp = sum(1 for p in negativos if p >= umbral)
        fn, vn = n_si - vp, n_no - fp
        sensibilidad = vp / n_si
        especificidad = vn / n_no
        youden = sensibilidad + especificidad - 1
        filas_tabla.append(
            {
                "umbral": _normalizar(signo * umbral),
                "verdaderos positivos": vp,
                "falsos positivos": fp,
                "verdaderos negativos": vn,
                "falsos negativos": fn,
                "sensibilidad": _normalizar(sensibilidad),
                "especificidad": _normalizar(especificidad),
                "valor predictivo positivo": (_normalizar(vp / (vp + fp)) if vp + fp else None),
                "valor predictivo negativo": (_normalizar(vn / (vn + fn)) if vn + fn else None),
                "índice de Youden": _normalizar(youden),
            }
        )
        puntos_curva.append(
            {
                "x": _normalizar(1 - especificidad),
                "y": _normalizar(sensibilidad),
                "umbral": _normalizar(signo * umbral),
            }
        )
        clave_youden = (youden, especificidad, umbral)
        if mejor_youden is None or clave_youden > mejor_youden:
            mejor_youden = clave_youden
    if puntos_curva[-1] != {"x": 1, "y": 1} and (
        puntos_curva[-1]["x"] != 1 or puntos_curva[-1]["y"] != 1
    ):
        puntos_curva.append({"x": 1, "y": 1})
    umbral_texto = str(parametros.get("umbral") or "").strip()
    if umbral_texto:
        try:
            umbral_elegido = signo * float(umbral_texto.replace(",", "."))
        except ValueError:
            raise ErrorPiezaBanco(
                "El umbral debe ser un número de la puntuación, o "
                "déjalo vacío y se sugiere el de Youden."
            ) from None
        origen_umbral = "el que pusiste"
    else:
        assert mejor_youden is not None
        umbral_elegido = mejor_youden[2]
        origen_umbral = "sugerencia de Youden"
    vp = sum(1 for p in positivos if p >= umbral_elegido)
    fp = sum(1 for p in negativos if p >= umbral_elegido)
    fn, vn = n_si - vp, n_no - fp
    cifra: dict[str, Any] = {
        "auc": _normalizar(auc),
        "casos_si": n_si,
        "casos_no": n_no,
        "umbral": _normalizar(signo * umbral_elegido),
        "sensibilidad": _normalizar(vp / n_si),
        "especificidad": _normalizar(vn / n_no),
        "valor_predictivo_positivo": _normalizar(vp / (vp + fp)) if vp + fp else None,
        "valor_predictivo_negativo": _normalizar(vn / (vn + fn)) if vn + fn else None,
        "indice_youden": _normalizar(vp / n_si + vn / n_no - 1),
    }
    avisos: list[str] = []
    if ausentes:
        avisos.append(
            f"La curva usa {len(casos)} de {len(tabla.filas)} filas: "
            f"{ausentes} quedan fuera por realidad o puntuación vacía, contadas."
        )
    if min(n_si, n_no) < 10:
        avisos.append(
            f"Ojo: solo hay {n_si} casos de «sí» y {n_no} de «no»; el "
            "AUC y su intervalo son muy anchos con tan pocos casos."
        )
    if str(parametros.get("mismos_datos") or "no") == "si":
        avisos.append(
            "La puntuación viene de un modelo ajustado con estos "
            "mismos datos: el AUC sale optimista, porque el modelo ya "
            "vio estas filas. Mídelo en filas que el modelo no haya visto."
        )
    if auc < 0.5:
        avisos.append(
            "El AUC queda por debajo de 0,5: la puntuación separa al "
            "revés de la dirección elegida. Revisa si menor puntuación "
            "apunta al «sí»."
        )
    lectura = (
        "azar (no separa)"
        if abs(auc - 0.5) < 0.05
        else "débil"
        if auc < 0.7
        else "aceptable"
        if auc < 0.8
        else "buena"
        if auc < 0.9
        else "excelente en estas filas"
    )
    supuestos = [
        f"Filas que llegan: {len(tabla.filas)}; usadas: {len(casos)} "
        f"({n_si} de «sí» y {n_no} de «no»); fuera por valor vacío: {ausentes}.",
        f"AUC = {formatear_numero_es(_normalizar(auc))}: si coges un "
        "caso de «sí» y uno de «no» al azar, la puntuación ordena "
        f"bien el {formatear_numero_es(_normalizar(100 * auc))} % de "
        f"las parejas (lectura orientativa: {lectura}). 0,5 es azar "
        "y 1 es separación perfecta en estas filas.",
        f"Umbral {formatear_numero_es(cifra['umbral'])} ({origen_umbral}): "
        f"sensibilidad {formatear_numero_es(cifra['sensibilidad'])} "
        f"({vp} de {n_si} «sí» detectados) y especificidad "
        f"{formatear_numero_es(cifra['especificidad'])} ({vn} de {n_no} "
        "«no» bien descartados). Youden equilibra las dos; el coste "
        "de cada error lo pones tú, no la curva.",
    ]

    def parcial(sin_contraste_r: bool) -> dict:
        resultado = _resultado_base(
            "grafico",
            f"curva ROC de {columna_puntuacion.nombre} · AUC "
            f"{formatear_numero_es(_normalizar(auc))}",
        )
        resultado["tabla"] = _tabla_a_dict(
            Tabla(
                (
                    Columna("umbral", "numero"),
                    Columna("verdaderos positivos", "entero"),
                    Columna("falsos positivos", "entero"),
                    Columna("verdaderos negativos", "entero"),
                    Columna("falsos negativos", "entero"),
                    Columna("sensibilidad", "numero"),
                    Columna("especificidad", "numero"),
                    Columna("valor predictivo positivo", "numero"),
                    Columna("valor predictivo negativo", "numero"),
                    Columna("índice de Youden", "numero"),
                ),
                filas_tabla,
            )
        )
        resultado["cifra"] = cifra
        resultado["grafico"] = {
            "tipo": "curva_roc",
            "columna_x": "1 − especificidad",
            "columna_y": "sensibilidad",
            "puntos": puntos_curva,
            "diagonal_azar": True,
            "auc": _normalizar(auc),
            "umbral": cifra["umbral"],
        }
        resultado["avisos"] = avisos
        resultado["supuestos"] = supuestos
        resultado["filas_entrada"] = len(tabla.filas)
        resultado["filas_salida"] = len(filas_tabla)
        resultado["filas_usadas"] = len(casos)
        resultado["ausentes"] = ausentes
        resultado["sin_contraste_r"] = sin_contraste_r
        resultado["espera_r"] = sin_contraste_r
        resultado["semilla"] = semilla_de(pieza)
        return resultado

    motor_r = contexto.get("motor_r")
    ejecutar = getattr(motor_r, "ejecutar_codigo_banco", None)
    if ejecutar is None:
        raise _espera_r(
            parcial(sin_contraste_r=True),
            "Sin intervalo: falta R (R no encontrado en este equipo); "
            "la curva, el AUC y la tabla de umbrales ya están y el "
            "resto funciona perfecto sin R. Descarga la última versión "
            "de R desde el enlace oficial de CRAN de este aviso, "
            "instálala y pulsa «Comprobar R».",
        )
    tipos = {columna.nombre: columna.tipo for columna in tabla.columnas}
    try:
        salida = ejecutar(tabla, codigo_r_generado(pieza, tipos=tipos), semilla_de(pieza))
    except ValueError as error:
        mensaje = str(error)
        if "Se enseñan" not in mensaje:
            mensaje += (
                " Se enseñan la curva, el AUC y la tabla de umbrales ya "
                "calculados; el resto del banco sigue igual."
            )
        raise ErrorPiezaBanco(mensaje, datos=parcial(sin_contraste_r=True)) from None
    cifra_r = salida.get("cifra") or {}
    if "ic_min" in cifra_r and "ic_max" in cifra_r:
        cifra["ic_min"] = _normalizar(float(cifra_r["ic_min"]))
        cifra["ic_max"] = _normalizar(float(cifra_r["ic_max"]))
        supuestos.append(
            f"Intervalo de confianza del {formatear_numero_es(_normalizar(100 * nivel))} % "
            f"para el AUC (DeLong, calculado por R): de "
            f"{formatear_numero_es(cifra['ic_min'])} a "
            f"{formatear_numero_es(cifra['ic_max'])}. Si incluye el "
            "0,5, los datos también encajan con que la puntuación no separe."
        )
        if "auc" in cifra_r and abs(float(cifra_r["auc"]) - auc) > 1e-6:
            avisos.append(
                "Ojo: el AUC que devuelve R ("
                + formatear_numero_es(_normalizar(float(cifra_r["auc"])))
                + ") no coincide con el de la pieza; revisa la columna "
                "de realidad y el valor «sí»."
            )
    else:
        avisos.append(
            "R no ha devuelto el intervalo del AUC; se enseñan la "
            "curva y el AUC sin intervalo inventado."
        )
    return parcial(sin_contraste_r=False)


_PATRON_HUECO = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _ejecutar_texto(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    parametros = pieza.parametros
    plantilla = str(parametros.get("plantilla") or "")
    huecos = parametros.get("huecos") or []
    cifras: dict[str, dict] = {}
    for entrada in entradas:
        resultado = entrada.get("resultado") or {}
        if isinstance(resultado.get("cifra"), dict):
            cifras[entrada["origen_id"]] = resultado["cifra"]
    valores: dict[str, str] = {}
    for hueco in huecos:
        if not isinstance(hueco, dict):
            continue
        nombre = str(hueco.get("nombre") or "").strip()
        campo = str(hueco.get("campo") or "").strip()
        origen_id = str(hueco.get("origen_id") or "")
        if not nombre or not campo:
            continue
        cifra = cifras.get(origen_id)
        if cifra is None or cifra.get(campo) is None:
            raise ErrorPiezaBanco(
                f"El hueco {{{nombre}}} espera la cifra «{campo}» de la pieza "
                "conectada y todavía no está calculada o no se puede calcular "
                "con estos datos. Revisa esa pieza; el texto no se rellena "
                "con un número inventado."
            )
        # Un hueco con un valor p se rellena con el mismo formato
        # honesto: nunca «0» a secas.
        valores[nombre] = (
            formatear_p(cifra[campo])
            if campo.startswith("p_valor") or campo.startswith("shapiro")
            else formatear_numero_es(cifra[campo])
        )
    faltan = [nombre for nombre in _PATRON_HUECO.findall(plantilla) if nombre not in valores]
    if faltan:
        lista = ", ".join("{" + nombre + "}" for nombre in faltan)
        raise ErrorPiezaBanco(
            f"En el texto quedan huecos sin cifra asignada: {lista}. Di qué cifra va en cada hueco."
        )
    texto = _PATRON_HUECO.sub(lambda coincidencia: valores[coincidencia.group(1)], plantilla)
    resultado = _resultado_base("texto", texto[:80])
    resultado["texto"] = texto
    resultado["filas_entrada"] = len(entradas)
    resultado["filas_salida"] = 1
    resultado["filas_usadas"] = len(valores)
    return resultado


def ejecutar_pieza(pieza: PiezaBanco, entradas: list[dict], contexto: dict | None = None) -> dict:
    """Calcula una pieza aislando también los desbordes numéricos."""
    try:
        return _ejecutar_pieza_interna(pieza, entradas, contexto)
    except OverflowError:
        raise ErrorPiezaBanco(
            "El resultado es demasiado grande para calcularlo con "
            "precisión en esta pieza. Revisa los valores extremos o "
            "divide el cálculo; el resto del banco no se ha tocado."
        ) from None


def _ejecutar_pieza_interna(
    pieza: PiezaBanco, entradas: list[dict], contexto: dict | None = None
) -> dict:
    """Calcula una pieza en el servidor desde sus entradas ya calculadas.

    Args:
        pieza: pieza a calcular (configurada).
        entradas: lista de ``{cable, origen_id, resultado}`` por cable
            de entrada, con el resultado vigente de la pieza origen.
        contexto: para «Elegir tabla», ``tabla_salida`` y
            ``nombre_salida``; para «Comparar grupos», ``motor_r``.

    Returns:
        Resultado serializable con tabla/cifra/gráfico/texto, avisos y
        conteos reconciliados (entraron, usadas, ausentes, salieron).

    Raises:
        ErrorPiezaBanco: si la pieza no se puede calcular, en llano y
            aislado a esta pieza.
    """
    contexto = contexto or {}
    if es_codigo_tocado(pieza, tipos=tipos_de_entradas(entradas)):
        return _ejecutar_codigo_editado(pieza, entradas, contexto)
    if pieza.tipo == "elegir_tabla":
        return _ejecutar_elegir(pieza, contexto)
    if pieza.tipo == "filtrar":
        return _ejecutar_filtrar(pieza, entradas)
    if pieza.tipo == "agrupar_resumir":
        return _ejecutar_agrupar(pieza, entradas)
    if pieza.tipo == "descriptivos":
        return _ejecutar_descriptivos(pieza, entradas)
    if pieza.tipo == "frecuencias":
        return _ejecutar_frecuencias(pieza, entradas)
    if pieza.tipo == "palabras_repetidas":
        return _ejecutar_palabras(pieza, entradas)
    if pieza.tipo == "curva_roc":
        return _ejecutar_roc(pieza, entradas, contexto)
    if pieza.tipo == "comparar_grupos":
        return _ejecutar_comparar(pieza, entradas, contexto)
    if pieza.tipo == "contingencia":
        return _ejecutar_contingencia(pieza, entradas, contexto)
    if pieza.tipo == "correlacion":
        return _ejecutar_correlacion(pieza, entradas, contexto)
    if pieza.tipo == "regresion":
        return _ejecutar_regresion(pieza, entradas, contexto)
    if pieza.tipo == "serie_temporal":
        return _ejecutar_serie_temporal(pieza, entradas, contexto)
    if pieza.tipo in TIPOS_FASE2:
        tabla = _entrada_tabla(entradas, pieza)
        motor = contexto.get("motor_r")
        entrada = _POR_ID[pieza.tipo]
        # Ruta segura código generado: paquetes declarados recomendados.
        if motor is not None and hasattr(motor, "ejecutar_codigo_generado_banco"):
            paquetes = [
                trozo.strip().split()[0]
                for trozo in str(entrada.get("paquete") or "").replace("+", ",").split(",")
                if trozo.strip()
            ]

            motor_real = motor

            class _MotorGenerado:
                def ejecutar_codigo_banco(self, tabla_, codigo, semilla):
                    return motor_real.ejecutar_codigo_generado_banco(
                        tabla_, codigo, semilla, paquetes
                    )

            motor = _MotorGenerado()
        try:
            resultado = ejecutar_fase2(
                tabla, pieza.tipo, pieza.parametros, motor, semilla_de(pieza)
            )
        except ValueError as error:
            raise ErrorPiezaBanco(str(error)) from None
        if resultado["estado"] != "al_dia":
            mensaje = resultado["avisos"][0] if resultado.get("avisos") else resultado["resumen"]
            raise ErrorPiezaBanco(mensaje, datos=resultado)
        return resultado
    if pieza.tipo == "grafico_investigacion":
        return _ejecutar_grafico_investigacion(pieza, entradas)
    if pieza.tipo == "grafico":
        return _ejecutar_grafico(pieza, entradas)
    return _ejecutar_texto(pieza, entradas)


def _r_texto(valor: Any) -> str:
    """Texto como literal de R entre comillas dobles, escapado."""
    return json.dumps(str(valor), ensure_ascii=False)


def codigo_r_pieza(pieza: PiezaBanco, nombre_salida: str = "", tipos: dict | None = None) -> str:
    """Código R vigente de una pieza: el tocado si lo hay, si no el generado.

    Args:
        pieza: pieza cuyo código se enseña.
        nombre_salida: nombre visible de la salida elegida, si aplica.
        tipos: tipos de columna de la tabla que llega, si se conocen.

    Returns:
        El código que manda en la pieza ahora mismo.
    """
    editado = codigo_r_editado_de(pieza)
    if editado.strip() and es_codigo_tocado(pieza, nombre_salida, tipos=tipos):
        return editado
    return codigo_r_generado(pieza, nombre_salida, tipos=tipos)


# Etiqueta de grupo en R, la misma que en la pieza: el vacío forma su
# grupo «sin valor» (aggregate/table/split tiran los NA y el grupo
# vacío desaparecía) y una categoría que dice «sin valor» en los datos
# se distingue como «sin valor (escrito así en los datos)».
_R_ETIQUETAR_GRUPO = (
    "etiquetar_grupo <- function(x) {\n"
    "  x <- as.character(x)\n"
    '  escrito <- !is.na(x) & tolower(trimws(x)) == "sin valor"\n'
    '  x[escrito] <- paste0(x[escrito], " (escrito así en los datos)")\n'
    '  x[is.na(x) | trimws(x) == ""] <- "sin valor"\n'
    "  x\n"
    "}\n"
)


def _valor_grupo_r(etiqueta: str) -> str:
    """Valor en los datos de una etiqueta de grupo elegida en la pieza.

    «sin valor (escrito así en los datos)» es la etiqueta visible; en
    la columna el valor es «sin valor» (con su capitalización), y eso
    es lo que el código R debe comparar.
    """
    sufijo = " (escrito así en los datos)"
    if etiqueta.endswith(sufijo) and etiqueta[: -len(sufijo)].strip().casefold() == "sin valor":
        return etiqueta[: -len(sufijo)]
    return etiqueta


# Bloque canónico del código R generado: agrupar y comparar según
# el tipo de la columna, como la pieza (ver el comentario en R).
_R_CANONICO = (
    CODIGO_R_NUMERO
    + _R_ETIQUETAR_GRUPO
    + r"""
# Agrupar y comparar según el tipo de la columna, como la pieza: la
# misma fecha escrita de otra manera («05/02/2026» y «2026-02-05»), el
# mismo número («1», «1.0», «01») o el mismo instante con otra zona
# («10:00+01:00» y «09:00Z») son un solo grupo, con la etiqueta de la
# primera escritura. En texto manda el texto tal cual: «001» y «1»
# son códigos distintos. Sin tipo conocido («auto») solo se funde lo
# que la forma declara sin ambigüedad: fechas, instantes, porcentajes,
# duraciones y números con marca decimal o de moneda; los códigos
# «001»/«1» no se funden.
.clave_fecha <- function(x) {
  texto <- trimws(as.character(x)); texto[is.na(texto)] <- ""
  salida <- rep(NA_character_, length(texto))
  # La forma manda el formato: probar el ISO sobre «05/02/2026» lo
  # leía como año 5. Año primero si empieza por cuatro cifras; si no,
  # día/mes como en español.
  iso <- grepl("^[0-9]{4}[-/.][0-9]{1,2}[-/.][0-9]{1,2}$", texto)
  es <- grepl("^[0-9]{1,2}[-/.][0-9]{1,2}[-/.]([0-9]{2}|[0-9]{4})$", texto)
  for (formato in c("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d")) {
    falta <- iso & is.na(salida)
    if (any(falta)) {
      fecha <- suppressWarnings(as.Date(texto[falta], format = formato))
      salida[falta] <- format(fecha, "%Y-%m-%d")
    }
  }
  es_corto <- grepl("^[0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{2}$", texto)
  for (formato in c("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y")) {
    falta <- es & !es_corto & is.na(salida)
    if (any(falta)) {
      fecha <- suppressWarnings(as.Date(texto[falta], format = formato))
      salida[falta] <- format(fecha, "%Y-%m-%d")
    }
  }
  # Año de dos cifras solo si de verdad trae dos: con %y, «29/02/2026»
  # se leía 2020 recortando el año.
  for (formato in c("%d/%m/%y", "%d-%m-%y", "%d.%m.%y")) {
    falta <- es_corto & is.na(salida)
    if (any(falta)) {
      fecha <- suppressWarnings(as.Date(texto[falta], format = formato))
      salida[falta] <- format(fecha, "%Y-%m-%d")
    }
  }
  # Mes en texto: «5 de febrero de 2026», «febrero 5, 2026», «5-feb-2026».
  con_letras <- is.na(salida) & grepl("[A-Za-z]", texto)
  if (any(con_letras)) {
    meses <- c(enero = 1, febrero = 2, marzo = 3, abril = 4, mayo = 5,
               junio = 6, julio = 7, agosto = 8, septiembre = 9,
               setiembre = 9, octubre = 10, noviembre = 11, diciembre = 12,
               ene = 1, feb = 2, mar = 3, abr = 4, may = 5, jun = 6,
               jul = 7, ago = 8, sep = 9, sept = 9, oct = 10, nov = 11,
               dic = 12)
    limpio <- tolower(texto[con_letras])
    acentos <- c("á", "é", "í", "ó", "ú")
    for (i in seq_along(acentos)) {
      limpio <- gsub(acentos[i], substring("aeiou", i, i), limpio,
                     fixed = TRUE)
    }
    dias <- "^(lunes|martes|miercoles|jueves|viernes|sabado|domingo)"
    limpio <- gsub(paste0(dias, "[.,]?[[:space:]]+"), "", limpio)
    for (nombre in names(meses)) {
      limpio <- gsub(paste0("\\b", nombre, "\\b\\.?"), meses[[nombre]], limpio)
    }
    limpio <- gsub("[,/-]", " ", limpio)
    limpio <- gsub("\\bde\\b", " ", limpio)
    limpio <- trimws(gsub("[[:space:]]+", " ", limpio))
    empieza_letra <- grepl("^[A-Za-z]", texto[con_letras])
    fecha <- rep(as.Date(NA), length(limpio))
    if (any(!empieza_letra)) {
      fecha[!empieza_letra] <- suppressWarnings(
        as.Date(limpio[!empieza_letra], format = "%d %m %Y"))
      falta <- !empieza_letra & is.na(fecha)
      if (any(falta)) fecha[falta] <- suppressWarnings(
        as.Date(limpio[falta], format = "%d %m %y"))
    }
    if (any(empieza_letra)) {
      fecha[empieza_letra] <- suppressWarnings(
        as.Date(limpio[empieza_letra], format = "%m %d %Y"))
    }
    salida[con_letras] <- format(fecha, "%Y-%m-%d")
  }
  salida
}
.parse_momento <- function(x) {
  # Instante desde fecha_hora en cualquier escritura: segundos desde
  # 1970 en UTC (sin zona, la hora de pared como si fuera UTC, como
  # compara la pieza) y si traía zona, porque «09:00» sin zona y
  # «09:00Z» no son el mismo valor al comparar igual.
  texto <- trimws(as.character(x)); texto[is.na(texto)] <- ""
  segundos <- rep(NA_real_, length(texto))
  con_zona <- rep(FALSE, length(texto))
  patron <- paste0(
    "^([0-9]{4})-([0-9]{1,2})-([0-9]{1,2})",
    "(?:[T ]([0-9]{1,2}):([0-9]{2})(?::([0-9]{2})(?:\\.([0-9]+))?)?",
    "[[:space:]]*(a\\.?[[:space:]]?m\\.?|p\\.?[[:space:]]?m\\.?|am|pm)?",
    "[[:space:]]*(Z|z|[+-][0-9]{2}:?[0-9]{2})?)?$")
  patron_es <- paste0(
    "^([0-9]{1,2})[/.-]([0-9]{1,2})[/.-]([0-9]{2}|[0-9]{4})",
    "(?:[[:space:]]+([0-9]{1,2}):([0-9]{2})(?::([0-9]{2})(?:\\.([0-9]+))?)?",
    "[[:space:]]*(a\\.?[[:space:]]?m\\.?|p\\.?[[:space:]]?m\\.?|am|pm)?",
    "[[:space:]]*(Z|z|[+-][0-9]{2}:?[0-9]{2})?)?$")
  for (i in seq_along(texto)) {
    trozos <- regmatches(texto[i], regexec(patron, texto[i]))[[1]]
    es <- FALSE
    if (length(trozos) != 10) {
      trozos <- regmatches(texto[i], regexec(patron_es, texto[i]))[[1]]
      es <- TRUE
    }
    if (length(trozos) != 10) next
    if (es) {
      dia <- as.integer(trozos[2]); mes <- as.integer(trozos[3])
      anio <- as.integer(trozos[4])
      if (nchar(trozos[4]) == 2) anio <- if (anio <= 49) 2000 + anio else 1900 + anio
    } else {
      anio <- as.integer(trozos[2]); mes <- as.integer(trozos[3])
      dia <- as.integer(trozos[4])
    }
    fecha <- suppressWarnings(as.Date(sprintf("%04d-%02d-%02d", anio, mes, dia)))
    if (is.na(fecha)) next
    hora <- if (nzchar(trozos[5])) as.integer(trozos[5]) else 0L
    minuto <- if (nzchar(trozos[6])) as.integer(trozos[6]) else 0L
    segundo <- if (nzchar(trozos[7])) as.integer(trozos[7]) else 0L
    fraccion <- if (nzchar(trozos[8])) as.numeric(paste0("0.", trozos[8])) else 0
    am_pm <- tolower(gsub("[.[:space:]]", "", trozos[9]))
    if (nzchar(am_pm)) {
      if (hora < 1 || hora > 12) next
      hora <- hora %% 12 + if (startsWith(am_pm, "p")) 12L else 0L
    }
    if (hora > 23 || minuto > 59 || segundo > 59) next
    desplazamiento <- 0
    zona <- trozos[10]
    if (nzchar(zona)) {
      con_zona[i] <- TRUE
      if (!zona %in% c("Z", "z")) {
        digitos <- gsub(":", "", substring(zona, 2))
        zh <- as.integer(substring(digitos, 1, 2))
        zm <- as.integer(substring(digitos, 3, 4))
        if (zm > 59 || zh > 14 || (zh == 14 && zm > 0)) {
          con_zona[i] <- FALSE; next
        }
        desplazamiento <- (zh * 3600 + zm * 60) *
          if (startsWith(zona, "-")) -1 else 1
      }
    }
    base <- as.numeric(as.POSIXct(
      sprintf("%04d-%02d-%02d %02d:%02d:%02d", anio, mes, dia, hora, minuto, segundo),
      tz = "UTC"))
    segundos[i] <- base + fraccion - desplazamiento
  }
  list(segundos = segundos, con_zona = con_zona)
}
.minutos_duracion <- function(x) {
  # Duración a minutos: «7:30», «30:15», «-1:30», «7h 30min», «90 min».
  texto <- trimws(as.character(x)); texto[is.na(texto)] <- ""
  salida <- rep(NA_real_, length(texto))
  patron <- "^([+-])?([0-9]+):([0-5][0-9])(?::([0-5][0-9])(?:\\.([0-9]+))?)?$"
  for (i in seq_along(texto)) {
    trozos <- regmatches(texto[i], regexec(patron, texto[i]))[[1]]
    if (length(trozos) == 6) {
      total <- as.numeric(trozos[3]) * 60 + as.numeric(trozos[4]) +
        (if (nzchar(trozos[5])) as.numeric(trozos[5]) else 0) / 60 +
        (if (nzchar(trozos[6])) as.numeric(paste0("0.", trozos[6])) else 0) / 60
      salida[i] <- if (trozos[2] == "-") -total else total
      next
    }
    limpio <- tolower(texto[i])
    patron_hm <- paste0(
      "^([+-])?[[:space:]]*",
      "(?:([0-9]+(?:[.,][0-9]+)?)[[:space:]]*h(?:oras?)?)?[[:space:]]*",
      "(?:([0-9]+(?:[.,][0-9]+)?)[[:space:]]*min(?:utos?)?)?[[:space:]]*",
      "(?:([0-9]+(?:[.,][0-9]+)?)[[:space:]]*s(?:egundos?)?)?$")
    trozos <- regmatches(limpio, regexec(patron_hm, limpio))[[1]]
    if (length(trozos) == 5 && any(nzchar(trozos[3:5]))) {
      parte <- function(v) if (nzchar(v)) as.numeric(sub(",", ".", v, fixed = TRUE)) else 0
      total <- parte(trozos[3]) * 60 + parte(trozos[4]) + parte(trozos[5]) / 60
      salida[i] <- if (trozos[2] == "-") -total else total
    }
  }
  salida
}
.segundos_hora <- function(x) {
  texto <- trimws(as.character(x)); texto[is.na(texto)] <- ""
  salida <- rep(NA_real_, length(texto))
  patron <- paste0(
    "^([0-9]{1,2}):([0-9]{2})(?::([0-9]{2})(?:\\.([0-9]+))?)?",
    "[[:space:]]*(a\\.?[[:space:]]?m\\.?|p\\.?[[:space:]]?m\\.?|am|pm)?$")
  for (i in seq_along(texto)) {
    trozos <- regmatches(texto[i], regexec(patron, texto[i],
                                           ignore.case = TRUE))[[1]]
    if (length(trozos) != 6) next
    hora <- as.integer(trozos[2]); minuto <- as.integer(trozos[3])
    segundo <- if (nzchar(trozos[4])) as.integer(trozos[4]) else 0L
    fraccion <- if (nzchar(trozos[5])) as.numeric(paste0("0.", trozos[5])) else 0
    am_pm <- tolower(gsub("[.[:space:]]", "", trozos[6]))
    if (nzchar(am_pm)) {
      if (hora < 1 || hora > 12) next
      hora <- hora %% 12 + if (startsWith(am_pm, "p")) 12L else 0L
    }
    if (hora > 23 || minuto > 59 || segundo > 59) next
    salida[i] <- hora * 3600 + minuto * 60 + segundo + fraccion
  }
  salida
}
.tipo_auto <- function(x) {
  texto <- trimws(as.character(x)); texto[is.na(texto)] <- ""
  con_valor <- texto[nzchar(texto)]
  if (!length(con_valor)) return("texto")
  if (all(!is.na(.clave_fecha(con_valor)))) return("fecha")
  if (all(!is.na(.parse_momento(con_valor)$segundos)) &&
      any(grepl("[0-9]:[0-9]{2}", con_valor))) return("fecha_hora")
  if (all(grepl("%[[:space:]]*$", con_valor)) &&
      all(!is.na(.numero(sub("%[[:space:]]*$", "", con_valor))))) {
    return("porcentaje")
  }
  if (all(grepl("^[+-]?[0-9]+:[0-5][0-9](:[0-5][0-9])?$", con_valor))) {
    return("duracion")
  }
  numeros <- .numero(con_valor)
  if (all(!is.na(numeros)) &&
      any(grepl("[.,][0-9]|€|\\$|£|%|[0-9][eE][+-]?[0-9]|^\\(", con_valor))) {
    return("numero")
  }
  "texto"
}
.numero_tipo <- function(x, tipo = "auto") {
  # Número según su tipo: porcentaje en puntos («28,5 %» es 28,5) y
  # duración en minutos («7:30» es 450), como lo lee la pieza.
  if (is.numeric(x)) return(as.numeric(x))
  if (identical(tipo, "auto")) tipo <- .tipo_auto(x)
  if (identical(tipo, "porcentaje")) {
    return(.numero(sub("%[[:space:]]*$", "", trimws(as.character(x)))))
  }
  if (identical(tipo, "duracion")) return(.minutos_duracion(x))
  .numero(x)
}
.clave_canonica <- function(x, tipo = "auto") {
  if (is.logical(x) && tipo %in% c("si_no", "auto")) {
    return(ifelse(is.na(x), NA_character_, ifelse(x, "si_no:si", "si_no:no")))
  }
  texto <- as.character(x)
  limpio <- trimws(texto); limpio[is.na(limpio)] <- ""
  vacio <- !nzchar(limpio)
  if (identical(tipo, "auto")) tipo <- .tipo_auto(x)
  clave <- paste0("texto:", texto)
  if (tipo == "fecha") {
    fecha <- .clave_fecha(limpio)
    clave <- ifelse(is.na(fecha), paste0("texto:", limpio), paste0("fecha:", fecha))
  } else if (tipo == "fecha_hora") {
    momento <- .parse_momento(limpio)
    clave <- ifelse(
      is.na(momento$segundos), paste0("texto:", limpio),
      paste0(ifelse(momento$con_zona, "momento:", "momento_sin_zona:"),
             sprintf("%.6f", momento$segundos)))
  } else if (tipo == "hora") {
    segundos <- .segundos_hora(limpio)
    clave <- ifelse(is.na(segundos), paste0("texto:", limpio),
                    paste0("hora:", sprintf("%.6f", segundos)))
  } else if (tipo %in% c("entero", "numero", "porcentaje", "duracion")) {
    numero <- .numero_tipo(x, tipo)
    numero[!is.na(numero) & numero == 0] <- 0
    clave <- ifelse(is.na(numero), paste0("texto:", limpio),
                    paste0("numero:", sprintf("%.15g", numero)))
  } else if (tipo == "si_no") {
    bajo <- tolower(limpio)
    bajo <- gsub("á", "a", bajo, fixed = TRUE)
    bajo <- gsub("é", "e", bajo, fixed = TRUE)
    bajo <- gsub("í", "i", bajo, fixed = TRUE)
    bajo <- gsub("ó", "o", bajo, fixed = TRUE)
    bajo <- gsub("ú", "u", bajo, fixed = TRUE)
    clave <- ifelse(bajo %in% c("si", "true"), "si_no:si",
             ifelse(bajo %in% c("no", "false"), "si_no:no",
                    paste0("texto:", limpio)))
  } else if (tipo == "email") {
    clave <- paste0("email:", tolower(limpio))
  } else if (tipo == "url") {
    clave <- sub("^([A-Za-z][A-Za-z0-9+.-]*://)([^/]*)", "\\1\\2", limpio)
    trozos <- regmatches(clave, regexec("^([A-Za-z][A-Za-z0-9+.-]*://)([^/]*)(.*)$", clave))
    clave <- vapply(trozos, function(t) {
      if (length(t) == 4) paste0("url:", tolower(t[2]), tolower(t[3]), t[4])
      else paste0("texto:", t[1])
    }, character(1))
  }
  clave[vacio] <- NA_character_
  clave
}
.etiqueta_canonica <- function(x, tipo = "auto") {
  etiquetas <- etiquetar_grupo(x)
  claves <- .clave_canonica(x, tipo)
  claves[is.na(claves)] <- "vacio"
  etiquetas[match(claves, claves)]
}
.comparable <- function(x, tipo = "auto") {
  # Valor ordenable según su tipo para mayor/menor: instante, fecha,
  # hora o número; NA si no encaja (queda fuera y se cuenta).
  if (identical(tipo, "auto")) tipo <- .tipo_auto(x)
  if (tipo == "fecha_hora") return(.parse_momento(x)$segundos)
  if (tipo == "fecha") {
    return(as.numeric(suppressWarnings(as.Date(.clave_fecha(x)))))
  }
  if (tipo == "hora") return(.segundos_hora(x))
  .numero_tipo(x, tipo)
}
"""
)


def codigo_r_generado(pieza: PiezaBanco, nombre_salida: str = "", tipos: dict | None = None) -> str:
    """Código R generado desde la configuración de la pieza.

    R es el lenguaje del banco: este código es el de la pieza, para
    verlo, tocarlo (donde aplica) y seguir en RStudio. Contrato de
    las piezas editables: entra una tabla en ``datos`` y sale
    ``resultado`` (un data.frame, un vector numérico con nombres o
    ``list(tabla = ..., cifra = ...)``), sin archivos, red ni sistema.

    Agrupar y comparar va según el tipo de la columna, como la pieza:
    la misma fecha en dos formatos o el mismo número escrito de otra
    manera es un solo grupo, y fecha_hora se compara por instante con
    su zona. Si el tipo no se conoce (``tipos`` sin esa columna), el
    código lleva «auto» y R solo funde lo que la forma declara sin
    ambigüedad (fechas, instantes, porcentajes, duraciones y números
    con marca decimal o de moneda); los códigos «001»/«1» no se
    funden ni en auto ni en texto.

    Args:
        pieza: pieza cuyo código se genera.
        nombre_salida: nombre visible de la salida elegida, si aplica.
        tipos: tipos de columna de la tabla que llega, si se conocen.

    Returns:
        Guion R comentado en llano.
    """
    parametros = pieza.parametros
    tipos = tipos or {}

    def tipo_de(nombre: str) -> str:
        return str(tipos.get(nombre) or "auto")

    if pieza.tipo in TIPOS_FASE2:
        try:
            return codigo_r_fase2(pieza.tipo, parametros, semilla_de(pieza))
        except ValueError:
            return codigo_r_fase2(pieza.tipo, {}, semilla_de(pieza))
    editable = pieza.tipo in TIPOS_CODIGO_R_EDITABLE
    propio = pieza.tipo == "mi_codigo_r"
    cabecera = (
        f"# ETLMaster · banco de construcción · "
        f"{'plantilla de tu código' if propio else 'código generado'} "
        f"v{VERSION_PLANTILLAS_R}\n"
        f"# Pieza: {pieza.nombre} ({_POR_ID[pieza.tipo]['titulo']})\n"
        "# R base, sin paquetes nuevos. R es el lenguaje del banco: "
        "este código es el de la pieza.\n"
        + (
            (
                "# Paso avanzado: es tu código. Entra una tabla en «datos» y debe salir "
                if propio
                else "# Puedes tocarlo: entra una tabla en «datos» y debe salir "
            )
            + "«resultado»\n# (data.frame, vector numérico con nombres o "
            "list(tabla = ..., cifra = ...)).\n"
            "# Sin archivos, red ni sistema; solo se ejecuta cuando pulsas ejecutar.\n"
            f"set.seed({semilla_de(pieza)})  # semilla visible: lo aleatorio se repite igual\n"
            if editable
            else "# «datos» es la tabla que llega a la pieza.\n"
        )
    )
    if pieza.tipo == "elegir_tabla":
        nombre = nombre_salida or "tu salida"
        cuerpo = (
            f"# Tabla de partida: la salida «{nombre}» ya ejecutada.\n"
            "# Exporta esa salida a CSV y cárgala así:\n"
            f"datos <- read.csv({_r_texto(nombre + '.csv')}, stringsAsFactors = FALSE, "
            'check.names = FALSE, colClasses = "character", encoding = "UTF-8", '
            "blank.lines.skip = FALSE)  # filas vacías de 1 columna no se saltan\n"
            "resultado <- datos\n"
        )
    elif pieza.tipo == "mi_codigo_r":
        cuerpo = (
            "# Paso avanzado: escribe aquí tu código R desde cero.\n"
            "# Contrato: entra una tabla en «datos» y debe salir\n"
            "# «resultado»: un data.frame, un vector numérico con\n"
            "# nombres o list(tabla = ..., cifra = ...).\n"
            "# Sin archivos, red ni sistema; solo R base (stats:: y\n"
            "# graphics::). Solo se ejecuta cuando pulsas ejecutar.\n"
            "# Ejemplo: media de una columna por grupo.\n"
            '#   resultado <- aggregate(datos[["importe"]],\n'
            '#     by = list(datos[["canal"]]), FUN = mean)\n'
            "# Tal cual está, la pieza devuelve la tabla sin tocar:\n"
            "resultado <- datos\n"
        )
    elif pieza.tipo == "filtrar":
        columna = str(parametros.get("columna") or "columna")
        operador = str(parametros.get("operador") or "igual")
        valor = str(parametros.get("valor") or "")
        simbolo = {
            "igual": "==",
            "distinto": "!=",
            "mayor": ">",
            "mayor_igual": ">=",
            "menor": "<",
            "menor_igual": "<=",
        }.get(operador)
        referencia = f"datos[[{_r_texto(columna)}]]"
        cuerpo_canonico = False
        tipo_columna = tipo_de(columna)
        if operador == "vacio":
            condicion = f'is.na({referencia}) | {referencia} == ""'
        elif operador == "no_vacio":
            condicion = f'!is.na({referencia}) & {referencia} != ""'
        elif operador == "contiene":
            # fixed=TRUE ignora ignore.case en R: minúsculas en ambos
            # lados, como el casefold de la pieza.
            condicion = (
                f"grepl(tolower({_r_texto(valor)}), "
                f"tolower(as.character({referencia})), fixed = TRUE)"
            )
        else:
            # Tipo con el que comparar: el de la columna si se conoce;
            # si no, el que declara la forma del valor escrito (una
            # fecha_hora con zona se compara por instante, no como
            # texto ISO, que ordenaba «10:00+01:00» después de
            # «09:30Z» siendo antes).
            tipo_comparar = tipo_columna
            if tipo_comparar == "auto":
                limpio = valor.strip()
                if interpretar_momento(limpio) is not None and re.search(r"\d{1,2}:\d{2}", limpio):
                    tipo_comparar = "fecha_hora"
                elif interpretar_fecha(limpio) is not None:
                    tipo_comparar = "fecha"
                elif limpio.endswith("%") and interpretar_numero(limpio[:-1]) is not None:
                    tipo_comparar = "porcentaje"
                elif re.fullmatch(r"[+-]?\d+:[0-5]\d(:[0-5]\d)?", limpio) or (
                    minutos_desde_texto(limpio) is not None
                    and re.search(r"\d\s*(h|min|s)\b", limpio)
                ):
                    tipo_comparar = "duracion"
            comparables = (
                "fecha",
                "fecha_hora",
                "hora",
                "entero",
                "numero",
                "porcentaje",
                "duracion",
            )
            numero = interpretar_numero(valor.strip())
            if tipo_comparar in comparables and operador not in ("igual", "distinto"):
                condicion = (
                    f".comparable({referencia}, {_r_texto(tipo_comparar)}) {simbolo} "
                    f".comparable({_r_texto(valor)}, {_r_texto(tipo_comparar)})"
                )
                cuerpo_canonico = True
            elif tipo_comparar not in ("auto", "texto") and operador in (
                "igual",
                "distinto",
            ):
                # Igualdad según el tipo, la misma que agrupa: fecha en
                # cualquier formato, instante con otra zona, correo
                # sin capitalización, sí/no con otra escritura.
                condicion = (
                    f".clave_canonica({referencia}, {_r_texto(tipo_comparar)}) {simbolo} "
                    f".clave_canonica({_r_texto(valor)}, {_r_texto(tipo_comparar)})"
                )
                cuerpo_canonico = True
            elif numero is not None and any(c in valor for c in ",€"):
                # Número escrito en español («1.234,56 €»): la columna
                # llega character y comparar como texto da 0 filas.
                # .numero la entiende igual que la pieza.
                condicion = f".numero({referencia}) {simbolo} {numero!r}"
                cuerpo_canonico = True
            elif numero is not None:
                # Comparar un número con el texto «100» en R compara
                # como texto («9» > «100»): si la columna es numérica
                # se compara como número; si es texto (códigos «001»),
                # se sigue comparando como texto.
                condicion = (
                    f"if (is.numeric({referencia})) {referencia} {simbolo} {numero!r} "
                    f"else {referencia} {simbolo} {_r_texto(valor)}"
                )
            elif operador in ("igual", "distinto"):
                # La pieza compara texto sin mayúsculas (casefold).
                condicion = (
                    f"tolower(as.character({referencia})) {simbolo} tolower({_r_texto(valor)})"
                )
            else:
                condicion = f"{referencia} {simbolo} {_r_texto(valor)}"
        cuerpo = (
            (_R_CANONICO if cuerpo_canonico else "") + f"quedan <- {condicion}\n"
            "quedan[is.na(quedan)] <- FALSE  # los vacíos quedan fuera y se cuentan\n"
            "resultado <- datos[quedan, , drop = FALSE]\n"
        )
    elif pieza.tipo == "agrupar_resumir":
        campos = campos_agrupar(pieza) or ["grupo"]
        medida = medida_agrupar(pieza)
        campo = str(parametros.get("campo_medida") or "valor")
        base = str(parametros.get("campo_base") or "base")
        # El grupo vacío forma su grupo «sin valor», como en la pieza:
        # sin etiquetar, aggregate/table/split tiran los NA y ese
        # grupo desaparecía del código R.
        previo_grupos = _R_CANONICO + "".join(
            f"grupo_{indice} <- .etiqueta_canonica(datos[[{_r_texto(campo_grupo)}]], "
            f"{_r_texto(tipo_de(campo_grupo))})\n"
            for indice, campo_grupo in enumerate(campos, start=1)
        )
        if medida in (
            "sumar",
            "media",
            "mediana",
            "percentil_25",
            "percentil_75",
            "percentil_90",
            "porcentaje",
            "porcentaje_total",
            "media_ponderada",
        ):
            # La medida puede venir como texto español («1.234,56 €»):
            # la pieza lo entiende y el R debe dar la misma cifra.
            columnas_numero = [campo] + (
                [base] if medida in ("porcentaje", "media_ponderada") else []
            )
            previo_grupos += "".join(
                f"datos[[{_r_texto(nombre)}]] <- .numero_tipo("
                f"datos[[{_r_texto(nombre)}]], {_r_texto(tipo_de(nombre))})\n"
                for nombre in dict.fromkeys(columnas_numero)
            )
        grupo_r = "list(" + ", ".join(f"grupo_{i}" for i in range(1, len(campos) + 1)) + ")"
        if medida == "contar":
            cuerpo = (
                "# Contar filas por grupo. Con dos o más campos, table()\n"
                "# cruza todos los valores y crea combinaciones que no\n"
                "# existen en los datos con Freq = 0 (grupo fantasma):\n"
                "# fuera, como en la pieza, solo grupos observados.\n"
                + previo_grupos
                + f"resultado <- as.data.frame(table({grupo_r}))\n"
                "resultado <- resultado[resultado$Freq > 0, , drop = FALSE]\n"
                "rownames(resultado) <- NULL\n"
            )
        elif medida in ("porcentaje", "porcentaje_total", "media_ponderada"):
            # El denominador del porcentaje del total es el de TODA la
            # tabla: se calcula antes de partir por grupos (dentro del
            # grupo daría siempre 100) y sin comentarios en mitad de la
            # llamada, que rompían el sapply al ejecutar en R.
            campo_r = f"grupo[[{_r_texto(campo)}]]"
            base_r = f"grupo[[{_r_texto(base)}]]"
            previo = ""
            if medida == "porcentaje":
                lineas = (
                    f"    numerador <- sum({campo_r}, na.rm = TRUE)\n"
                    f"    denominador <- sum({base_r}, na.rm = TRUE)\n"
                    f"    if (!any(!is.na({campo_r})) || !any(!is.na({base_r})) || "
                    "denominador == 0) NA_real_ else 100 * numerador / denominador\n"
                )
            elif medida == "porcentaje_total":
                previo = (
                    f"total_tabla <- sum(datos[[{_r_texto(campo)}]], na.rm = TRUE)"
                    "  # denominador: total de toda la tabla\n"
                )
                lineas = (
                    f"    if (!any(!is.na({campo_r})) || total_tabla == 0) NA_real_ "
                    f"else 100 * sum({campo_r}, na.rm = TRUE) / total_tabla\n"
                )
            else:
                lineas = (
                    f"    quedan <- !is.na({campo_r}) & !is.na({base_r})\n"
                    f"    if (!any(quedan) || sum({base_r}[quedan]) == 0) NA_real_ "
                    f"else weighted.mean({campo_r}[quedan], {base_r}[quedan])\n"
                )
            cuerpo = (
                f"# {NOMBRES_MEDIDA.get(medida, medida)} por grupo; los "
                "vacíos quedan fuera y se cuentan en la pieza.\n"
                + previo_grupos
                + previo
                + "por_grupo <- split(datos, "
                + grupo_r
                # drop = TRUE: sin él, con dos campos split cruza los
                # valores y crea grupos fantasma sin filas (NA).
                + ", drop = TRUE)\n"
                "resultado <- data.frame(grupo = names(por_grupo),\n"
                "  valor = sapply(por_grupo, function(grupo) {\n" + lineas + "  }),\n"
                "  stringsAsFactors = FALSE)\n"
            )
        else:
            # Cada función lleva sus vacíos dentro: pasar na.rm = TRUE
            # a una función propia sin ese argumento rompía en R
            # («unused argument») en distintos, primero, último y
            # percentiles. Sin valores el grupo queda NA, como en la
            # pieza, no un 0 o un infinito inventados.
            con_valores = 'function(x) { x <- x[!is.na(x) & x != ""]; '
            funcion = {
                "sumar": con_valores + "if (!length(x)) NA_real_ else sum(x) }",
                "media": con_valores + "if (!length(x)) NA_real_ else mean(x) }",
                "mediana": con_valores + "if (!length(x)) NA_real_ else median(x) }",
                "minimo": con_valores + "if (!length(x)) NA else min(x) }",
                "maximo": con_valores + "if (!length(x)) NA else max(x) }",
                "distintos": con_valores + "length(unique(x)) }",
                "primero": con_valores + "if (!length(x)) NA else x[1] }",
                "ultimo": con_valores + "if (!length(x)) NA else tail(x, 1) }",
                "percentil_25": con_valores
                + "if (!length(x)) NA_real_ else quantile(x, 0.25, names = FALSE) }",
                "percentil_75": con_valores
                + "if (!length(x)) NA_real_ else quantile(x, 0.75, names = FALSE) }",
                "percentil_90": con_valores
                + "if (!length(x)) NA_real_ else quantile(x, 0.90, names = FALSE) }",
            }.get(medida, con_valores + "if (!length(x)) NA_real_ else mean(x) }")
            cuerpo = (
                f"# {NOMBRES_MEDIDA.get(medida, medida)} por grupo; los "
                "vacíos quedan fuera y se cuentan en la pieza.\n"
                + previo_grupos
                + f"resultado <- aggregate(datos[[{_r_texto(campo)}]],\n"
                f"  by = {grupo_r},\n"
                f"  FUN = {funcion})\n"
            )
    elif pieza.tipo == "comparar_grupos":
        grupo = str(parametros.get("columna_grupo") or "grupo")
        valor = str(parametros.get("columna_valor") or "valor")
        grupo_a = str(parametros.get("grupo_a") or "grupo A")
        grupo_b = str(parametros.get("grupo_b") or "grupo B")
        cuerpo = (
            _R_CANONICO + f"valores <- .numero_tipo(datos[[{_r_texto(valor)}]], "
            f"{_r_texto(tipo_de(valor))})\n"
            + f"claves <- .clave_canonica(datos[[{_r_texto(grupo)}]], "
            f"{_r_texto(tipo_de(grupo))})\n" + f"a <- valores[!is.na(claves) & claves == "
            f".clave_canonica({_r_texto(_valor_grupo_r(grupo_a))}, "
            f"{_r_texto(tipo_de(grupo))})]\n"
            f"b <- valores[!is.na(claves) & claves == "
            f".clave_canonica({_r_texto(_valor_grupo_r(grupo_b))}, "
            f"{_r_texto(tipo_de(grupo))})]\n"
            "a <- a[!is.na(a)]; b <- b[!is.na(b)]  # ausentes fuera, contados\n"
            # Grupo pequeño o constante: error en llano, no el de R en
            # inglés («not enough observations», «essentially constant»).
            "if (length(a) < 2 || length(b) < 2) {\n"
            '  stop(paste0("No se puede contrastar: un grupo tiene menos de ",\n'
            '              "2 filas usadas (", length(a), " y ", length(b),\n'
            '              "). Añade filas o elige otros grupos."))\n'
            "}\n"
            "if (length(unique(a)) < 2 && length(unique(b)) < 2) {\n"
            '  stop(paste0("No se puede contrastar: en los dos grupos todos ",\n'
            '              "los valores son iguales, así que no hay variación ",\n'
            '              "que comparar."))\n'
            "}\n"
            "# Supuestos: tamaños, medias, medianas y forma de cada grupo.\n"
            "c(filas_a = length(a), filas_b = length(b),\n"
            "  media_a = mean(a), media_b = mean(b),\n"
            "  mediana_a = median(a), mediana_b = median(b))\n"
            # Shapiro solo con 3..5000 valores y variación: con un grupo\n"
            # de 2 o constante explotaba y tumbaba todo el resultado.\n"
            "shapiro_o_na <- function(x) {\n"
            "  if (length(x) < 3 || length(x) > 5000 ||\n"
            "      length(unique(x)) < 2) return(NA)\n"
            "  shapiro.test(x)$p.value\n"
            "}\n"
            "c(shapiro_a = shapiro_o_na(a), shapiro_b = shapiro_o_na(b))\n"
            "# Contraste principal (Welch, no exige varianzas iguales) y\n"
            "# alternativa sin suponer campana. El valor p no es un veredicto.\n"
            "contraste <- t.test(b, a, var.equal = FALSE)\n"
            "mann <- suppressWarnings(wilcox.test(b, a))  # empates: p aproximado\n"
            "# Tamaño del efecto: d de Cohen y g de Hedges.\n"
            "combinada <- sqrt(((length(a) - 1) * var(a) +\n"
            "  (length(b) - 1) * var(b)) / (length(a) + length(b) - 2))\n"
            "efecto_d <- (mean(b) - mean(a)) / combinada\n"
            "resultado <- list(\n"
            f"  tabla = data.frame(grupo = c({_r_texto(grupo_a)}, {_r_texto(grupo_b)}),\n"
            "    media = c(mean(a), mean(b)), mediana = c(median(a), median(b)),\n"
            "    desviacion = c(sd(a), sd(b)), filas = c(length(a), length(b))),\n"
            "  cifra = c(diferencia = mean(b) - mean(a),\n"
            "    p_valor = contraste$p.value,\n"
            "    p_valor_mann_whitney = mann$p.value,\n"
            "    tamano_efecto_d = efecto_d))\n"
        )
    elif pieza.tipo == "descriptivos":
        valor = str(parametros.get("columna_valor") or "valor")
        grupo = str(parametros.get("columna_grupo") or "").strip()
        if grupo:
            cuerpo = (
                _R_CANONICO + f"valores <- .numero_tipo(datos[[{_r_texto(valor)}]], "
                f"{_r_texto(tipo_de(valor))})\n"
                + f"grupos <- .etiqueta_canonica(datos[[{_r_texto(grupo)}]], "
                f"{_r_texto(tipo_de(grupo))})\n"
            )
        else:
            cuerpo = (
                _R_CANONICO + f"valores <- .numero_tipo(datos[[{_r_texto(valor)}]], "
                f"{_r_texto(tipo_de(valor))})\n"
                'grupos <- rep("todas las filas", length(valores))\n'
            )
        cuerpo += (
            "# Descriptivos por grupo; los ausentes se cuentan, no se tiran\n"
            "# en silencio, y los atípicos se cuentan, no se quitan.\n"
            "describir <- function(x) {\n"
            "  ausentes <- sum(is.na(x)); x <- x[!is.na(x)]\n"
            "  if (!length(x)) return(data.frame(filas_usadas = 0,\n"
            "    ausentes = ausentes, media = NA, mediana = NA,\n"
            "    desviacion = NA, minimo = NA, cuartil_1 = NA,\n"
            "    cuartil_3 = NA, maximo = NA, rango_intercuartilico = NA,\n"
            "    atipicos = 0))\n"
            "  cuartiles <- quantile(x, probs = c(0.25, 0.75), names = FALSE)\n"
            "  iqr <- cuartiles[2] - cuartiles[1]\n"
            "  data.frame(filas_usadas = length(x), ausentes = ausentes,\n"
            "    media = mean(x), mediana = median(x), desviacion = sd(x),\n"
            "    minimo = min(x), cuartil_1 = cuartiles[1], cuartil_3 = cuartiles[2],\n"
            "    maximo = max(x), rango_intercuartilico = iqr,\n"
            "    atipicos = sum(x < cuartiles[1] - 1.5 * iqr |\n"
            "                   x > cuartiles[2] + 1.5 * iqr))\n"
            "}\n"
            # Sin do.call ni variable «q»: el código generado debe poder
            # tocarse y ejecutarse tal cual por el control de seguridad.
            "partes <- lapply(split(valores, grupos), describir)\n"
            "resultado <- Reduce(rbind, partes)\n"
            "rownames(resultado) <- names(partes)\n"
            "resultado <- cbind(grupo = rownames(resultado), resultado)\n"
            "rownames(resultado) <- NULL\n"
        )
    elif pieza.tipo == "frecuencias":
        columna = str(parametros.get("columna") or "columna")
        cuerpo = (
            _R_CANONICO
            + f"valores <- as.character(datos[[{_r_texto(columna)}]])\n"
            + 'ausentes <- sum(is.na(valores) | trimws(valores) == "")\n'
            + 'con_valor <- valores[!is.na(valores) & trimws(valores) != ""]\n'
            + "if (!length(con_valor)) stop("
            + _r_texto(
                f"«{columna}» está vacía en todas las filas que llegan, "
                "así que no hay frecuencias que contar."
            )
            + ")\n"
            # La categoría escrita «sin valor» se distingue del hueco;
            # los ausentes salen en su fila, como en la pieza.
            + f"con_valor <- .etiqueta_canonica(con_valor, {_r_texto(tipo_de(columna))})\n"
            + "# «porcentaje» reparte solo las filas con valor; el del total\n"
            + "# incluye los ausentes, que salen contados como «sin valor».\n"
            + "conteos <- sort(table(con_valor), decreasing = TRUE)\n"
            + "resultado <- data.frame(valor = names(conteos),\n"
            + "  filas = as.integer(conteos),\n"
            + "  porcentaje = 100 * as.numeric(conteos) / length(con_valor),\n"
            + "  porcentaje_del_total = 100 * as.numeric(conteos) / length(valores),\n"
            + "  porcentaje_acumulado = cumsum(100 * as.numeric(conteos) / length(con_valor)),\n"
            + "  stringsAsFactors = FALSE)\n"
            + "if (ausentes > 0) resultado <- rbind(resultado, data.frame(\n"
            + '  valor = "sin valor", filas = ausentes, porcentaje = NA_real_,\n'
            + "  porcentaje_del_total = 100 * ausentes / length(valores),\n"
            + "  porcentaje_acumulado = NA_real_, stringsAsFactors = FALSE))\n"
        )
    elif pieza.tipo == "contingencia":
        filas_c = str(parametros.get("columna_filas") or "filas")
        columnas_c = str(parametros.get("columna_columnas") or "columnas")
        metodo = str(parametros.get("metodo") or "auto")
        cuerpo = (
            _R_CANONICO
            + f"en_filas <- datos[[{_r_texto(filas_c)}]]\n"
            + f"en_columnas <- datos[[{_r_texto(columnas_c)}]]\n"
            + 'completas <- !is.na(en_filas) & en_filas != "" &\n'
            + '  !is.na(en_columnas) & en_columnas != ""  # ausentes fuera, contados\n'
            # La categoría escrita «sin valor» se distingue, como en
            # la pieza; los ausentes ya quedaron fuera con completas.
            # Y la misma fecha o el mismo número en dos escrituras es
            # una sola fila/columna del cruce, según su tipo.
            + f"en_filas <- .etiqueta_canonica(en_filas, {_r_texto(tipo_de(filas_c))})\n"
            + f"en_columnas <- .etiqueta_canonica(en_columnas, "
            f"{_r_texto(tipo_de(columnas_c))})\n"
            + "cruce <- table(en_filas[completas], en_columnas[completas])\n"
            "# Supuestos: cada fila una observación independiente; esperados\n"
            "# si no hubiera asociación (la regla de 5 avisa, no decide sola).\n"
            "esperados <- outer(rowSums(cruce), colSums(cruce)) / sum(cruce)\n"
            "min(esperados); sum(esperados < 5)\n"
            f"# Método elegido en la pieza: {metodo}. Automático: Fisher en\n"
            "# 2x2 con esperado pequeño; si no, chi-cuadrado (p simulado\n"
            "# con la semilla de arriba si algún esperado es menor que 5).\n"
            "es_2x2 <- nrow(cruce) == 2 && ncol(cruce) == 2\n"
            + (
                'metodo <- if (es_2x2 && min(esperados) < 5) "fisher" else "chi"\n'
                if metodo == "auto"
                else f'metodo <- "{"fisher" if metodo == "fisher" else "chi"}"\n'
            )
            + 'simular <- (metodo == "chi" && min(esperados) < 5) ||\n'
            '  (metodo == "fisher" && !es_2x2)\n'
            'contraste <- if (metodo == "fisher") {\n'
            "  fisher.test(cruce, simulate.p.value = simular, B = 10000)\n"
            "} else {\n"
            "  chisq.test(cruce, correct = FALSE,\n"
            "             simulate.p.value = simular, B = 10000)\n"
            "}\n"
            "chi <- sum((cruce - esperados)^2 / esperados)\n"
            "cramer_v <- sqrt(chi / (sum(cruce) *\n"
            "  min(nrow(cruce) - 1, ncol(cruce) - 1)))\n"
            "# El valor p no es un veredicto: mira conteos y V de Cramér.\n"
            "resultado <- list(\n"
            "  tabla = cbind(categoria = rownames(cruce),\n"
            "                as.data.frame.matrix(cruce)),\n"
            "  cifra = c(p_valor = contraste$p.value, chi_cuadrado = chi,\n"
            "            cramer_v = cramer_v,\n"
            "            esperado_minimo = min(esperados)))\n"
        )
    elif pieza.tipo == "correlacion":
        columna_x = str(parametros.get("columna_x") or "x")
        columna_y = str(parametros.get("columna_y") or "y")
        metodo = str(parametros.get("metodo") or "ambos")
        cuerpo = (
            _R_CANONICO + f"x <- .numero_tipo(datos[[{_r_texto(columna_x)}]], "
            f"{_r_texto(tipo_de(columna_x))})\n"
            f"y <- .numero_tipo(datos[[{_r_texto(columna_y)}]], "
            f"{_r_texto(tipo_de(columna_y))})\n"
            "completas <- !is.na(x) & !is.na(y)  # ausentes fuera, contados\n"
            "x <- x[completas]; y <- y[completas]\n"
            "# Supuestos: filas independientes; Pearson supone relación\n"
            "# recta y lo mueven los extremos; Spearman va por rangos.\n"
            "# Correlación no es causa.\n"
            f"# Método elegido en la pieza: {metodo}.\n"
        )
        if metodo in ("ambos", "pearson"):
            cuerpo += (
                'pearson <- cor.test(x, y, method = "pearson")\n'
                "pearson$estimate; pearson$conf.int; pearson$p.value\n"
            )
        if metodo in ("ambos", "spearman"):
            cuerpo += (
                "# Spearman: R no da intervalo aquí; con empates el p es\n"
                "# aproximado.\n"
                'spearman <- suppressWarnings(cor.test(x, y, method = "spearman"))\n'
                "spearman$estimate; spearman$p.value\n"
            )
        cuerpo += "resultado <- data.frame(\n" + (
            '  metodo = c("Pearson", "Spearman"),\n'
            "  coeficiente = c(unname(pearson$estimate),\n"
            "                  unname(spearman$estimate)),\n"
            "  filas_usadas = length(x),\n"
            "  valor_p = c(pearson$p.value, spearman$p.value))\n"
            if metodo == "ambos"
            else f'  metodo = "{"Pearson" if metodo == "pearson" else "Spearman"}",\n'
            f"  coeficiente = unname({metodo}$estimate),\n"
            "  filas_usadas = length(x),\n"
            f"  valor_p = {metodo}$p.value)\n"
        )
    elif pieza.tipo == "regresion":
        respuesta = str(parametros.get("columna_respuesta") or "respuesta")
        predictoras = columnas_predictoras(pieza) or ["predictora"]
        asignaciones = _R_CANONICO + "".join(
            f"datos[[{_r_texto(nombre)}]] <- .numero_tipo("
            f"datos[[{_r_texto(nombre)}]], {_r_texto(tipo_de(nombre))})\n"
            for nombre in [respuesta, *predictoras]
        )
        # Nombres internos y/x1/x2: la fórmula no necesita comillas
        # invertidas (prohibidas en el código tocado) aunque tus
        # columnas lleven espacios.
        formula = " + ".join(f"x{i}" for i in range(1, len(predictoras) + 1))
        cuerpo = (
            asignaciones
            + "# Solo filas completas: los ausentes quedan fuera y se cuentan.\n"
            + "completas <- complete.cases(datos[, c("
            + ", ".join(_r_texto(nombre) for nombre in [respuesta, *predictoras])
            + "), drop = FALSE])\n"
            + "modelo_datos <- datos[completas, , drop = FALSE]\n"
            + "para_modelo <- data.frame(\n"
            + f"  y = modelo_datos[[{_r_texto(respuesta)}]]"
            + "".join(
                f",\n  x{i} = modelo_datos[[{_r_texto(nombre)}]]"
                for i, nombre in enumerate(predictoras, start=1)
            )
            + ")\n"
            + "# Supuestos: relación recta, filas independientes y, para\n"
            + "# los p, residuos con forma de campana y dispersión parecida.\n"
            + "# Regresión no es causa.\n"
            + f"modelo <- lm(y ~ {formula}, para_modelo)  # segundo argumento: los datos\n"
            + "summary(modelo)  # coeficientes, errores estándar, t, p y R2\n"
            + "graphics::plot(fitted(modelo), residuals(modelo))\n"
            + "# residuos: sin patrón alrededor del cero es lo bueno\n"
            + "graphics::abline(h = 0, lty = 2)\n"
            + "# La tabla que pasa son los residuos fila a fila.\n"
            + "resultado <- data.frame(fila = which(completas),\n"
            + f"  {_r_texto(respuesta)} = modelo_datos[[{_r_texto(respuesta)}]],\n"
            + "".join(
                f"  {_r_texto(nombre)} = modelo_datos[[{_r_texto(nombre)}]],\n"
                for nombre in predictoras
            )
            + "  ajustado = fitted(modelo), residuo = residuals(modelo),\n"
            + "  check.names = FALSE)\n"
        )
    elif pieza.tipo == "serie_temporal":
        columna_tiempo = str(parametros.get("columna_tiempo") or "tiempo")
        columna_valor = str(parametros.get("columna_valor") or "valor")
        periodo = entero_param(pieza, "periodo_estacional", 12) or 0
        pasos = entero_param(pieza, "pasos_prevision", 3) or 3
        ventana = entero_param(pieza, "ventana_media_movil", 0) or 0
        cuerpo = (
            _R_CANONICO + ".clave_tiempo <- function(x) {\n"
            "  # La misma clave que ordena la pieza: número, o fecha\n"
            "  # ISO / dd/mm/aaaa; ordenar el texto «01/02/2025»\n"
            "  # lexicográficamente desordenaba la serie.\n"
            "  numero <- .numero(x)\n"
            "  if (!all(is.na(numero))) return(numero)\n"
            "  texto <- trimws(as.character(x))\n"
            '  for (formato in c("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y",\n'
            '                    "%Y/%m/%d", "%d/%m/%y")) {\n'
            "    fecha <- suppressWarnings(as.Date(substr(texto, 1, 10),\n"
            "                                      format = formato))\n"
            "    if (!all(is.na(fecha))) return(as.numeric(fecha))\n"
            "  }\n"
            "  rep(NA_real_, length(x))\n"
            "}\n"
            f"clave <- .clave_tiempo(datos[[{_r_texto(columna_tiempo)}]])\n"
            f"valores_todos <- .numero_tipo(datos[[{_r_texto(columna_valor)}]], "
            f"{_r_texto(tipo_de(columna_valor))})\n"
            "completas <- !is.na(clave) & !is.na(valores_todos)\n"
            "orden <- order(clave[completas])\n"
            "serie <- datos[completas, , drop = FALSE][orden, , drop = FALSE]\n"
            "clave <- clave[completas][orden]\n"
            "valores <- valores_todos[completas][orden]\n"
            'if (anyDuplicated(clave)) stop("Hay tiempos repetidos: junta '
            'esos pasos antes de la serie.")\n'
            "n <- length(valores); t <- seq_len(n)\n"
            f"periodo <- {periodo}  # 12 mensual, 7 semanal, 0 sin estacionalidad\n"
            f"pasos <- {pasos}\n"
            f"ventana <- {ventana}  # 0 = automática: el periodo, o 3\n"
            "ventana <- if (ventana > 0) ventana else if (periodo >= 2) periodo else 3\n"
            "ventana <- min(ventana, n)\n"
            "# Media móvil centrada (bordes sin valor, declarado).\n"
            "media_movil <- as.numeric(filter(valores,\n"
            "  rep(1 / ventana, ventana), sides = 2))\n"
            "# Modelo aditivo declarado: tendencia recta + estacional.\n"
            "# La previsión supone que el patrón sigue: no promete acierto.\n"
            "estacional <- periodo >= 2 && n >= 2 * periodo && n > periodo + 2\n"
            "if (estacional) {\n"
            "  posicion <- factor((t - 1) %% periodo + 1)\n"
            "  modelo <- lm(valores ~ t + posicion)\n"
            "  futuro <- data.frame(t = (n + 1):(n + pasos),\n"
            "    posicion = factor(((n + 1):(n + pasos) - 1) %% periodo + 1,\n"
            "                      levels = levels(posicion)))\n"
            '  indices <- c(0, coef(modelo)[paste0("posicion", 2:periodo)])\n'
            "  media_indices <- mean(indices)\n"
            "  estacional_de <- function(tt) indices[(tt - 1) %% periodo + 1] - media_indices\n"
            "  tendencia_de <- function(tt) coef(modelo)[1] +\n"
            "    coef(modelo)[2] * tt + media_indices\n"
            "} else {\n"
            "  modelo <- lm(valores ~ t)\n"
            "  futuro <- data.frame(t = (n + 1):(n + pasos))\n"
            "  estacional_de <- function(tt) rep(0, length(tt))\n"
            "  tendencia_de <- function(tt) coef(modelo)[1] + coef(modelo)[2] * tt\n"
            "}\n"
            "prevision <- predict(modelo, newdata = futuro,\n"
            '                     interval = "prediction", level = 0.95)\n'
            "resultado <- data.frame(\n"
            f"  {_r_texto(columna_tiempo)} = c(as.character("
            f"serie[[{_r_texto(columna_tiempo)}]]), rep(NA, pasos)),\n"
            f"  {_r_texto(columna_valor)} = c(valores, rep(NA, pasos)),\n"
            "  tendencia = tendencia_de(c(t, (n + 1):(n + pasos))),\n"
            '  "media móvil" = c(media_movil, rep(NA, pasos)),\n'
            "  estacional = estacional_de(c(t, (n + 1):(n + pasos))),\n"
            "  ajustado = c(fitted(modelo), rep(NA, pasos)),\n"
            "  resto = c(residuals(modelo), rep(NA, pasos)),\n"
            '  "previsión" = c(rep(NA, n), prevision[, "fit"]),\n'
            '  "intervalo mínimo" = c(rep(NA, n), prevision[, "lwr"]),\n'
            '  "intervalo máximo" = c(rep(NA, n), prevision[, "upr"]),\n'
            "  check.names = FALSE)\n"
        )
    elif pieza.tipo == "palabras_repetidas":
        columna_texto = str(parametros.get("columna_texto") or "texto")
        top_n = entero_param(pieza, "top_n", 20) or 20
        minimo_letras = entero_param(pieza, "minimo_letras", 3) or 3
        quitar_vacias = str(parametros.get("quitar_vacias") or "si") == "si"
        lista_vacias = parametros.get("palabras_vacias")
        if isinstance(lista_vacias, str) and lista_vacias.strip():
            vacias = [
                _clave_palabra(trozo.strip())
                for trozo in re.split(r"[,\s]+", lista_vacias)
                if trozo.strip()
            ]
        else:
            vacias = [_clave_palabra(palabra) for palabra in PALABRAS_VACIAS_ES]
        vacias_r = ", ".join(_r_texto(palabra) for palabra in dict.fromkeys(vacias))
        cuerpo = (
            "# Contar palabras con R base: sin mayúsculas ni acentos\n"
            "# (la ñ se respeta con chartr explícito, porque tolower\n"
            "# con locale C no baja las mayúsculas acentuadas). No\n"
            "# lematiza ni entiende negaciones, como la pieza.\n"
            f"textos <- as.character(datos[[{_r_texto(columna_texto)}]])\n"
            'textos[is.na(textos)] <- ""\n'
            'respuestas <- textos[trimws(textos) != ""]\n'
            "bajar <- function(x) {\n"
            '  x <- chartr("ÁÉÍÓÚÜÑ", "áéíóúüñ", x)\n'
            "  x <- tolower(x)\n"
            '  chartr("áéíóúü", "aeiouu", x)\n'
            "}\n"
            "palabras_por_respuesta <- strsplit(bajar(respuestas),\n"
            '  "[^a-zñ]+", perl = TRUE)\n'
            "palabras_por_respuesta <- lapply(palabras_por_respuesta,\n"
            "  function(x) x[nzchar(x)])\n"
            f"minimo_letras <- {minimo_letras}\n"
            "palabras_por_respuesta <- lapply(palabras_por_respuesta,\n"
            "  function(x) x[nchar(x) >= minimo_letras])\n"
            + (
                f"vacias <- c({vacias_r})\n"
                "palabras_por_respuesta <- lapply(palabras_por_respuesta,\n"
                "  function(x) x[!x %in% vacias])\n"
                if quitar_vacias
                else "# Sin quitar palabras vacías, como elegiste.\n"
            )
            + "todas <- unlist(palabras_por_respuesta)\n"
            "conteos <- sort(table(todas), decreasing = TRUE)\n"
            "en_respuestas <- table(unlist(lapply(\n"
            "  palabras_por_respuesta, unique)))\n"
            f"top <- head(conteos, {top_n})\n"
            "resultado <- list(\n"
            "  tabla = data.frame(palabra = names(top),\n"
            "    veces = as.integer(top),\n"
            "    en_cuantas_respuestas = as.integer(\n"
            "      en_respuestas[names(top)]),\n"
            "    porcentaje = 100 * as.numeric(top) / length(todas),\n"
            "    stringsAsFactors = FALSE),\n"
            "  cifra = c(palabras_contadas = length(todas),\n"
            "    palabras_distintas = length(conteos),\n"
            "    respuestas_con_texto = length(respuestas)))\n"
        )
    elif pieza.tipo == "curva_roc":
        columna_realidad = str(parametros.get("columna_realidad") or "realidad")
        columna_puntuacion = str(parametros.get("columna_puntuacion") or "puntuacion")
        valor_si = str(parametros.get("valor_si") or "sí")
        direccion = str(parametros.get("direccion") or "mayor_es_si")
        nivel = _decimal_param(parametros, "nivel_confianza", 0.95)
        umbral_texto = str(parametros.get("umbral") or "").strip()
        umbral_numero = _decimal_param(parametros, "umbral", float("nan"))
        umbral_r = repr(umbral_numero) if math.isfinite(umbral_numero) else "NA_real_"
        cuerpo = (
            _R_CANONICO
            + "# Curva ROC y AUC con R base: AUC por rangos (empates\n"
            + "# promediados) e intervalo de DeLong en escala logit,\n"
            + "# truncado a [0, 1]. Sin paquetes nuevos.\n"
            + f"realidad <- .etiqueta_canonica(datos[[{_r_texto(columna_realidad)}]], "
            f"{_r_texto(tipo_de(columna_realidad))})\n"
            + f"puntuacion <- .numero_tipo(datos[[{_r_texto(columna_puntuacion)}]], "
            f"{_r_texto(tipo_de(columna_puntuacion))})\n"
            + 'completas <- !is.na(puntuacion) & realidad != "sin valor"\n'
            + "realidad <- realidad[completas]; puntuacion <- puntuacion[completas]\n"
            + (
                "puntuacion <- -puntuacion  # menor puntuación, más «sí»\n"
                if direccion == "menor_es_si"
                else ""
            )
            + f"es_si <- realidad == {_r_texto(valor_si)}\n"
            + "positivos <- puntuacion[es_si]; negativos <- puntuacion[!es_si]\n"
            + "n_si <- length(positivos); n_no <- length(negativos)\n"
            + 'if (n_si == 0 || n_no == 0) stop(paste0("Hacen falta casos de ",\n'
            + '  "«sí» y de «no» con puntuación."))\n'
            + "auc <- (sum(rank(puntuacion)[es_si]) - n_si * (n_si + 1) / 2) /\n"
            + "  (n_si * n_no)\n"
            + "# Componentes de DeLong: cuánto ordena bien cada caso.\n"
            + "comparar <- outer(positivos, negativos,\n"
            + "  function(a, b) (a > b) + 0.5 * (a == b))\n"
            + "v_si <- rowMeans(comparar); v_no <- colMeans(comparar)\n"
            + "varianza <- var(v_si) / n_si + var(v_no) / n_no\n"
            + f"nivel <- {nivel!r}\n"
            + "z <- qnorm(1 - (1 - nivel) / 2)\n"
            + "if (auc <= 0 || auc >= 1 || varianza <= 0) {\n"
            + "  ic_min <- auc; ic_max <- auc  # sin variación: intervalo puntual\n"
            + "} else {\n"
            + "  error_logit <- sqrt(varianza) / (auc * (1 - auc))\n"
            + "  ic_min <- plogis(qlogis(auc) - z * error_logit)\n"
            + "  ic_max <- plogis(qlogis(auc) + z * error_logit)\n"
            + "}\n"
            + "ic_min <- max(0, min(1, ic_min)); ic_max <- max(0, min(1, ic_max))\n"
            + "# Tabla de umbrales y curva (1 - especificidad, sensibilidad).\n"
            + "umbrales <- sort(unique(puntuacion), decreasing = TRUE)\n"
            + "filas <- lapply(umbrales, function(umbral) {\n"
            + "  vp <- sum(positivos >= umbral); fp <- sum(negativos >= umbral)\n"
            + "  fn <- n_si - vp; vn <- n_no - fp\n"
            + "  data.frame(umbral = "
            + ("-umbral" if direccion == "menor_es_si" else "umbral")
            + ", verdaderos_positivos = vp,\n"
            + "    falsos_positivos = fp, verdaderos_negativos = vn,\n"
            + "    falsos_negativos = fn, sensibilidad = vp / n_si,\n"
            + "    especificidad = vn / n_no,\n"
            + "    indice_youden = vp / n_si + vn / n_no - 1)\n"
            + "})\n"
            + "tabla_umbrales <- Reduce(rbind, filas)\n"
            + (
                f"umbral_elegido <- {umbral_r}\n"
                if umbral_texto
                else "# Umbral sugerido: el de Youden (equilibra\n"
                "# sensibilidad y especificidad), no una orden.\n"
                "umbral_elegido <- tabla_umbrales$umbral[\n"
                "  which.max(tabla_umbrales$indice_youden)]\n"
            )
            + "plot(1 - tabla_umbrales$especificidad,\n"
            + '     tabla_umbrales$sensibilidad, type = "l",\n'
            + '     xlab = "1 - especificidad", ylab = "sensibilidad")\n'
            + "abline(0, 1, lty = 2)  # diagonal del azar (AUC 0,5)\n"
            + "resultado <- list(tabla = tabla_umbrales,\n"
            + "  cifra = c(auc = auc, ic_min = ic_min, ic_max = ic_max,\n"
            + "    casos_si = n_si, casos_no = n_no,\n"
            + "    umbral = umbral_elegido))\n"
        )
    elif pieza.tipo in ("grafico_investigacion", "grafico"):
        # El número español («1.234,56 €») llega character a R: sin
        # .numero las 9 variantes caían y la pieza sí calculaba.
        if pieza.tipo == "grafico_investigacion":
            tipo_inv = str(parametros.get("tipo_investigacion") or "dispersion_recta")
        else:
            tipo_inv = str(parametros.get("tipo_grafico") or "barras")
        columna_x = str(parametros.get("columna_x") or "x")
        columna_y = str(parametros.get("columna_y") or "y")
        columna_grupo = str(parametros.get("columna_grupo") or "grupo")
        previo = (
            _R_CANONICO + f"x <- .numero_tipo(datos[[{_r_texto(columna_x)}]], "
            f"{_r_texto(tipo_de(columna_x))})\n"
            + f"y <- .numero_tipo(datos[[{_r_texto(columna_y)}]], "
            f"{_r_texto(tipo_de(columna_y))})\n" + "completas <- !is.na(x) & !is.na(y)\n"
        )
        if tipo_inv in ("dispersion", "dispersion_recta"):
            cuerpo = previo + (
                "plot(x[completas], y[completas],\n"
                f"  xlab = {_r_texto(columna_x)}, ylab = {_r_texto(columna_y)})\n"
                + (
                    "abline(lm(y[completas] ~ x[completas]))\n"
                    if tipo_inv == "dispersion_recta"
                    else ""
                )
            )
        elif tipo_inv == "residuos":
            cuerpo = previo + (
                "plot(x[completas], y[completas],\n"
                f"  xlab = {_r_texto(columna_x)}, ylab = {_r_texto(columna_y)})\n"
                "abline(h = 0, lty = 2)  # sin patrón alrededor del cero es lo bueno\n"
            )
        elif tipo_inv == "histograma":
            intervalos = entero_param(pieza, "intervalos", 0) or 0
            cuerpo = previo + (
                "valores <- y[!is.na(y)]\n"
                + (
                    f"intervalos <- {intervalos}\n"
                    if intervalos
                    else "# Automático como la pieza: raíz de Sturges acotada.\n"
                    "intervalos <- min(50, max(1, ceiling(log2(length(valores))) + 1))\n"
                )
                + "cortes <- seq(min(valores), max(valores),\n"
                "              length.out = intervalos + 1)\n"
                "hist(valores, breaks = cortes, right = FALSE,\n"
                "     include.lowest = TRUE,\n"
                f'     xlab = {_r_texto(columna_y)}, main = "")\n'
            )
        elif tipo_inv == "densidad":
            cuerpo = previo + (
                "valores <- y[!is.na(y)]\n"
                "plot(density(valores, n = 64),\n"
                f'  xlab = {_r_texto(columna_y)}, main = "")\n'
                "# Curva suavizada: el área es 1 y la altura no es un conteo.\n"
            )
        elif tipo_inv == "caja_grupo":
            cuerpo = (
                _R_CANONICO + f"y <- .numero_tipo(datos[[{_r_texto(columna_y)}]], "
                f"{_r_texto(tipo_de(columna_y))})\n"
                + f"grupo <- .etiqueta_canonica(datos[[{_r_texto(columna_grupo)}]], "
                f"{_r_texto(tipo_de(columna_grupo))})\n"
                + "# «cajas» guarda las cifras de cada caja (cuartiles,\n"
                + "# mediana, atípicos y filas) para inspeccionarlas.\n"
                + "cajas <- boxplot(y ~ grupo,\n"
                + f"  xlab = {_r_texto(columna_grupo)}, ylab = {_r_texto(columna_y)})\n"
            )
        elif tipo_inv == "violin":
            ancho = str(parametros.get("ancho_violin") or "igual")
            cuerpo = (
                _R_CANONICO + f"y <- .numero_tipo(datos[[{_r_texto(columna_y)}]], "
                f"{_r_texto(tipo_de(columna_y))})\n"
                + f"grupo <- .etiqueta_canonica(datos[[{_r_texto(columna_grupo)}]], "
                f"{_r_texto(tipo_de(columna_grupo))})\n"
                + "# Violín por grupo con R base: densidad suavizada\n"
                + "# (density + polygon) y la caja dentro (cuartiles y\n"
                + "# mediana). Ancho "
                + (
                    "proporcional a las filas de cada grupo.\n"
                    if ancho == "proporcional_n"
                    else "igual para todos los grupos.\n"
                )
                + "grupos <- unique(grupo[!is.na(y)])\n"
                + "por_grupo <- split(y[!is.na(y)], grupo[!is.na(y)])\n"
                + "por_grupo <- por_grupo[grupos]\n"
                + "plot(NULL, xlim = c(0.5, length(grupos) + 0.5),\n"
                + '     ylim = range(y, na.rm = TRUE), xaxt = "n",\n'
                + f"     xlab = {_r_texto(columna_grupo)}, ylab = {_r_texto(columna_y)})\n"
                + "axis(1, at = seq_along(grupos), labels = grupos)\n"
                + "maximo_n <- max(lengths(por_grupo))\n"
                + "for (i in seq_along(por_grupo)) {\n"
                + "  valores <- por_grupo[[i]]\n"
                + "  if (length(valores) < 2 || length(unique(valores)) < 2) next\n"
                + "  densidad <- density(valores, n = 64)\n"
                + "  escala <- "
                + ("length(valores) / maximo_n\n" if ancho == "proporcional_n" else "1\n")
                + "  semiancho <- densidad$y / max(densidad$y) * 0.4 * escala\n"
                + "  polygon(c(i - semiancho, rev(i + semiancho)),\n"
                + "          c(densidad$x, rev(densidad$x)),\n"
                + '          col = grDevices::adjustcolor("grey", 0.4))\n'
                + "  cuartiles <- quantile(valores, c(0.25, 0.5, 0.75),\n"
                + "                        names = FALSE)\n"
                + "  rect(i - 0.08, cuartiles[1], i + 0.08, cuartiles[3])\n"
                + "  segments(i - 0.08, cuartiles[2], i + 0.08, cuartiles[2],\n"
                + "           lwd = 2)\n"
                + "}\n"
            )
        elif tipo_inv == "serie_prevision":
            nombre_prevision = str(parametros.get("columna_prevision") or "").strip()
            nombre_min = str(parametros.get("columna_intervalo_min") or "").strip()
            nombre_max = str(parametros.get("columna_intervalo_max") or "").strip()
            cuerpo = previo + (
                'plot(y, type = "l",\n'
                f"  xlab = {_r_texto(columna_x)}, ylab = {_r_texto(columna_y)})\n"
            )
            if nombre_min and nombre_max:
                cuerpo += (
                    f"minimo <- .numero_tipo(datos[[{_r_texto(nombre_min)}]], "
                    f"{_r_texto(tipo_de(nombre_min))})\n"
                    f"maximo <- .numero_tipo(datos[[{_r_texto(nombre_max)}]], "
                    f"{_r_texto(tipo_de(nombre_max))})\n"
                    "ok <- !is.na(minimo) & !is.na(maximo)\n"
                    "polygon(c(which(ok), rev(which(ok))),\n"
                    "        c(maximo[ok], rev(minimo[ok])),\n"
                    '        col = grDevices::adjustcolor("grey", 0.3), border = NA)\n'
                    'lines(y, type = "l")\n'
                )
            if nombre_prevision:
                cuerpo += (
                    f"lines(.numero_tipo(datos[[{_r_texto(nombre_prevision)}]], "
                    f"{_r_texto(tipo_de(nombre_prevision))}), lty = 2)\n"
                )
        elif tipo_inv == "barras":
            cuerpo = previo + (
                "barplot(y,\n"
                f"  names.arg = datos[[{_r_texto(columna_x)}]],\n"
                f"  xlab = {_r_texto(columna_x)}, ylab = {_r_texto(columna_y)})\n"
            )
        elif tipo_inv == "linea":
            cuerpo = previo + (
                'plot(y, type = "l",\n'
                f"  xlab = {_r_texto(columna_x)}, ylab = {_r_texto(columna_y)})\n"
            )
        else:
            # Presentación nueva: categoría (y grupo) como etiqueta
            # según su tipo y valor numérico, como la pieza. Donde la
            # categoría se repite se suma; donde manda el orden, no.
            previo_categoria = (
                _R_CANONICO + f"categoria <- .etiqueta_canonica(datos[[{_r_texto(columna_x)}]], "
                f"{_r_texto(tipo_de(columna_x))})\n"
                + f"valor <- .numero_tipo(datos[[{_r_texto(columna_y)}]], "
                f"{_r_texto(tipo_de(columna_y))})\n"
            )
            if tipo_inv in TIPOS_GRAFICO_CON_GRUPO:
                previo_categoria += (
                    f"grupo <- .etiqueta_canonica(datos[[{_r_texto(columna_grupo)}]], "
                    f"{_r_texto(tipo_de(columna_grupo))})\n"
                    'completas <- !is.na(valor) & categoria != "sin valor" &\n'
                    '  grupo != "sin valor"\n'
                    "categoria <- categoria[completas]; grupo <- grupo[completas]\n"
                    "valor <- valor[completas]\n"
                    "# Suma por categoría x grupo, orden de llegada.\n"
                    "categorias <- unique(categoria); grupos <- unique(grupo)\n"
                    "matriz <- matrix(0, nrow = length(grupos),\n"
                    "                 ncol = length(categorias),\n"
                    "                 dimnames = list(grupos, categorias))\n"
                    "for (i in seq_along(valor)) {\n"
                    "  matriz[grupo[i], categoria[i]] <-\n"
                    "    matriz[grupo[i], categoria[i]] + valor[i]\n"
                    "}\n"
                )
            else:
                previo_categoria += (
                    'completas <- !is.na(valor) & categoria != "sin valor"\n'
                    "categoria <- categoria[completas]; valor <- valor[completas]\n"
                )
            if tipo_inv in ("tarta", "rosquilla"):
                umbral = _decimal_param(parametros, "umbral_otras_pct", 0.0)
                cuerpo = previo_categoria + (
                    "# Suma por categoría, orden de llegada; «Otras»\n"
                    f"# junta lo que quede por debajo del {umbral:g} %.\n"
                    "porciones <- tapply(valor, factor(categoria,\n"
                    "  levels = unique(categoria)), sum)\n"
                    'if (any(porciones < 0)) stop(paste0("La tarta no admite ",\n'
                    '  "valores negativos."))\n'
                    "total <- sum(porciones)\n"
                    'if (total <= 0) stop("La tarta suma cero.")\n'
                    f"umbral <- {umbral!r}\n"
                    "pequenas <- 100 * porciones / total < umbral\n"
                    "if (umbral > 0 && any(pequenas) && !all(pequenas)) {\n"
                    "  porciones <- c(porciones[!pequenas],\n"
                    "                 Otras = sum(porciones[pequenas]))\n"
                    "}\n"
                    'etiquetas <- paste0(names(porciones), " · ",\n'
                    '  round(100 * porciones / total, 1), " %")\n'
                    + (
                        "# Rosquilla: tarta con el centro tapado.\n"
                        "pie(porciones, labels = etiquetas)\n"
                        "symbols(0, 0, circles = 0.55, inches = FALSE,\n"
                        '        add = TRUE, bg = "white", fg = NA)\n'
                        if tipo_inv == "rosquilla"
                        else "pie(porciones, labels = etiquetas)\n"
                    )
                )
            elif tipo_inv == "piramide":
                en_porcentaje = str(parametros.get("piramide_en") or "conteo") == "porcentaje"
                cuerpo = previo_categoria + (
                    "# Pirámide: dos grupos enfrentados por tramo; el\n"
                    "# primer grupo va a la izquierda (negativo al dibujar).\n"
                    'if (length(grupos) != 2) stop(paste0("La pirámide enfrenta ",\n'
                    '  "exactamente dos grupos."))\n'
                    + (
                        "matriz <- 100 * matriz / sum(matriz)  # % del total\n"
                        if en_porcentaje
                        else ""
                    )
                    + "izquierda <- matriz[1, ]\n"
                    "derecha <- matriz[2, ]\n"
                    "limite <- max(izquierda, derecha)\n"
                    "plot(NULL, xlim = c(-limite, limite),\n"
                    "     ylim = c(0.5, length(categorias) + 0.5),\n"
                    '     yaxt = "n",\n'
                    f"     xlab = {_r_texto(columna_y)}, "
                    f"ylab = {_r_texto(columna_x)})\n"
                    "axis(2, at = seq_along(categorias), labels = categorias)\n"
                    "rect(-izquierda, seq_along(categorias) - 0.4, 0,\n"
                    "     seq_along(categorias) + 0.4)\n"
                    "rect(0, seq_along(categorias) - 0.4, derecha,\n"
                    "     seq_along(categorias) + 0.4,\n"
                    '     col = grDevices::adjustcolor("grey", 0.5))\n'
                    "abline(v = 0)\n"
                    'legend("topright", legend = grupos, bty = "n")\n'
                )
            elif tipo_inv == "mapa_calor":
                cuerpo = previo_categoria + (
                    "# Mapa de calor: color del mínimo al máximo de las\n"
                    "# celdas; la cifra exacta va en la tabla de la pieza.\n"
                    "image(x = seq_along(categorias), y = seq_along(grupos),\n"
                    '      z = t(matriz), xaxt = "n", yaxt = "n",\n'
                    f"      xlab = {_r_texto(columna_x)}, "
                    f"ylab = {_r_texto(columna_grupo)})\n"
                    "axis(1, at = seq_along(categorias), labels = categorias)\n"
                    "axis(2, at = seq_along(grupos), labels = grupos)\n"
                )
            elif tipo_inv in ("barras_apiladas", "barras_agrupadas"):
                cuerpo = previo_categoria + (
                    "barplot(matriz, beside = "
                    + ("TRUE" if tipo_inv == "barras_agrupadas" else "FALSE")
                    + ", legend.text = grupos,\n"
                    f"        xlab = {_r_texto(columna_x)}, "
                    f"ylab = {_r_texto(columna_y)})\n"
                )
            elif tipo_inv == "barras_horizontales":
                cuerpo = previo_categoria + (
                    "barplot(valor, horiz = TRUE, names.arg = categoria,\n"
                    f"        xlab = {_r_texto(columna_y)}, "
                    f"ylab = {_r_texto(columna_x)})\n"
                )
            elif tipo_inv == "area":
                cuerpo = previo_categoria + (
                    "# Área: línea con relleno hasta el cero, en el\n"
                    "# orden que llega la tabla.\n"
                    'plot(valor, type = "l", xaxt = "n",\n'
                    f"     xlab = {_r_texto(columna_x)}, "
                    f"ylab = {_r_texto(columna_y)})\n"
                    "axis(1, at = seq_along(categoria), labels = categoria)\n"
                    "polygon(c(seq_along(valor), rev(seq_along(valor))),\n"
                    "        c(valor, rep(0, length(valor))),\n"
                    '        col = grDevices::adjustcolor("grey", 0.4))\n'
                    'lines(valor, type = "l")\n'
                )
            elif tipo_inv == "embudo":
                cuerpo = previo_categoria + (
                    "# Embudo: cada fila un paso, en orden; conversión\n"
                    "# contra el primer paso y contra el anterior.\n"
                    'if (any(valor < 0)) stop(paste0("El embudo no admite ",\n'
                    '  "valores negativos."))\n'
                    "porcentaje <- 100 * valor / valor[1]\n"
                    "barplot(valor, horiz = TRUE, names.arg = paste0(\n"
                    '  categoria, " · ", round(porcentaje, 1), " %"),\n'
                    f"        xlab = {_r_texto(columna_y)})\n"
                )
            elif tipo_inv == "cascada":
                cuerpo = previo_categoria + (
                    "# Cascada: cada fila un cambio (+/-); cada barra va\n"
                    "# del acumulado anterior al nuevo.\n"
                    "acumulado <- cumsum(valor)\n"
                    "desde <- c(0, head(acumulado, -1))\n"
                    "plot(NULL, xlim = c(0.5, length(valor) + 0.5),\n"
                    '     ylim = range(c(0, desde, acumulado)), xaxt = "n",\n'
                    f"     xlab = {_r_texto(columna_x)}, "
                    f"ylab = {_r_texto(columna_y)})\n"
                    "axis(1, at = seq_along(categoria), labels = categoria)\n"
                    "rect(seq_along(valor) - 0.4, pmin(desde, acumulado),\n"
                    "     seq_along(valor) + 0.4, pmax(desde, acumulado))\n"
                )
            else:
                cuerpo = previo_categoria + (
                    f"# Tipo de gráfico no reconocido: {tipo_inv}. Elige\n"
                    "# uno de los tipos de la pieza.\n"
                    'plot(valor, type = "l")\n'
                )
    else:  # texto_huecos
        plantilla = str(parametros.get("plantilla") or "subió un {x} %")
        # Argumentos en el orden en que los huecos salen en la
        # plantilla (repetidos incluidos), no en el de la lista de
        # huecos; y el «%» literal se escapa «%%» para sprintf, que
        # si no lo tomaba como formato y rompía o comía la cifra.
        nombres = _PATRON_HUECO.findall(plantilla)
        formato = _PATRON_HUECO.sub("%s", plantilla.replace("%", "%%"))
        argumentos = ", ".join(f"cifra_{nombre}" for nombre in nombres) or "cifra_x"
        cuerpo = (
            "# Cada cifra viene de la pieza conectada a su hueco.\n"
            f"texto <- sprintf({_r_texto(formato)}, {argumentos})\n"
            "texto\n"
        )
    return cabecera + cuerpo
