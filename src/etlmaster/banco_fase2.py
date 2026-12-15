"""Motor declarativo de piezas y variantes estadísticas de la fase 2.

Catálogo como datos, compatible con ``banco.CATALOGO_PIEZAS``, para
integrarlo después en ``banco.py`` sin tocar todavía interfaz,
plantillas ni nodos: 12 piezas nuevas, 18 variantes (tipos propios
``variante_<id>``, con ``variante_de``) y 3 comodines declarados
(``comodin_<id>``) que abren «Mi código R». Cubiertas con pieza o
variante: 30 de 33 huecos.

Contrato:

- ``codigo_r_fase2(tipo, parametros, semilla)`` genera el código R
  visible de la entrada (acepta el id del catálogo y también el hueco
  sin prefijo: ``"anova"`` vale por ``"variante_anova"``). Entra una
  tabla en ``datos`` y sale ``resultado <- list(tabla = ..., cifra =
  ...)``. Sin parámetros devuelve la plantilla con marcadores
  comentados (columnas de ejemplo, ``NA_real_`` donde el número lo
  tiene que poner la persona: ningún margen ni referencia inventados).
- ``ejecutar_fase2(tabla, tipo, parametros, motor_r, semilla)``
  devuelve un dict de resultado compatible con el banco (las claves
  de ``banco._resultado_base`` más ``estado``, ``codigo_r``,
  ``paquete``, ``tanda`` y ``parametros``) o levanta ``ValueError``
  en llano si la configuración o los datos no valen (columna que no
  está, tipo que no encaja, cuentas insuficientes). Sin motor R
  devuelve ``estado="espera_r"`` sin contraste: en Python no se
  sustituye la inferencia de R, solo se validan columnas, tipos y
  cuentas (filas de entrada, usadas y ausentes según las columnas
  elegidas). Con motor llama a
  ``motor_r.ejecutar_codigo_banco(tabla, codigo, semilla)``.
- Ninguna pieza depende de un paquete CRAN sin fijar: mixtos usa
  ``nlme`` y el bosque ``rpart`` (recomendados que viajan con R), y
  meta-análisis y red se calculan en R base con las fórmulas a la
  vista en el código generado. Los comodines devuelven
  ``estado="comodin_declarado"`` sin ejecutar nada guiado.
"""

import json
import math
from string import Template
from typing import Any

from .tipos import Tabla, convertir, es_vacio

SEMILLA_DEFECTO_FASE2 = 20261213

# -- Campos configurables genéricos --------------------------------------
# tipo: columna | columnas | numero | texto | seleccion. «rol» guía la
# validación de la columna elegida (numerica, conteo, categorica,
# binaria, cualquiera) sin que la interfaz tenga que saber estadística.


def _campo(clave, etiqueta, tipo, defecto, ayuda, **extra):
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


def _col(clave, etiqueta, ayuda, rol="cualquiera", requerido=True):
    return _campo(clave, etiqueta, "columna", None, ayuda, rol=rol, requerido=requerido)


def _cols(clave, etiqueta, ayuda, rol="cualquiera", minimo=1, requerido=True):
    return _campo(
        clave, etiqueta, "columnas", (), ayuda, rol=rol, minimo=minimo, requerido=requerido
    )


def _num(clave, etiqueta, defecto, ayuda, **extra):
    return _campo(clave, etiqueta, "numero", defecto, ayuda, **extra)


def _txt(clave, etiqueta, defecto, ayuda, requerido=True):
    return _campo(clave, etiqueta, "texto", defecto, ayuda, requerido=requerido)


def _sel(clave, etiqueta, opciones, defecto, ayuda):
    return _campo(clave, etiqueta, "seleccion", defecto, ayuda, opciones=tuple(opciones))


_ALFA = _num(
    "alfa",
    "Riesgo de equivocarse (alfa)",
    0.05,
    "Probabilidad aceptada de dar por real una diferencia que no lo es.",
    minimo=0.001,
    maximo=0.2,
)
_NIVEL = _num(
    "nivel_confianza",
    "Nivel de confianza",
    0.95,
    "0,95 es lo habitual: el intervalo acierta 95 de cada 100 veces.",
    minimo=0.5,
    maximo=0.999,
)
_VALOR = _col("columna_valor", "Columna de valores", "La cantidad que se compara.", "numerica")
_GRUPO = _col("columna_grupo", "Columna de grupo", "Qué separa los grupos.", "categorica")
_PREDICTORAS = _cols(
    "columnas_predictoras",
    "Columnas que explican",
    "Una o varias; las de texto se tratan como categorías.",
)
_PREDICTORAS_OPC = _cols(
    "columnas_predictoras",
    "Columnas que explican (opcional)",
    "Déjalas vacías si no quieres ajustar por nada más.",
    minimo=0,
    requerido=False,
)


def _entrada(
    id_,
    titulo,
    descripcion,
    familia,
    paquete,
    origen,
    tanda,
    campos,
    avisos,
    forma="pieza",
    variante_de=None,
    llamada_r="",
):
    estado = "cubierta"
    if forma == "comodin":
        estado = "comodin_declarado"
    elif origen == "cran_cerrado":
        # Sin versión ni huella fijadas en el catálogo cerrado no se
        # promete la pieza: se declara no disponible, no se finge.
        estado = "no_disponible_hasta_fijar"
    return {
        "id": id_,
        "titulo": titulo,
        "descripcion": descripcion,
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": False,
        "resultado_dashboard": "tabla",
        "familia": familia,
        "codigo_r_editable": True,
        "campos": tuple(campos),
        "paquete": paquete,
        "origen_paquete": origen,  # base | recomendado | cran_cerrado | comodin_cran
        "version_paquete": None,  # se fija con el binario CRAN, nunca inventada
        "sha256_paquete": None,
        "estado_cobertura": estado,
        "tanda": tanda,
        "forma": forma,  # pieza | variante | comodin
        "variante_de": variante_de,
        "avisos_interpretacion": tuple(avisos),
        "llamada_r": llamada_r,
    }


# -- 12 piezas nuevas -----------------------------------------------------

CATALOGO_PIEZAS_FASE2: tuple[dict[str, Any], ...] = (
    _entrada(
        "mixtos",
        "Grupos dentro de grupos (mixtos)",
        "comparar teniendo en cuenta la sede, tienda o centro de cada fila",
        "Modelos con estructura",
        "nlme (viaja con R)",
        "recomendado",
        2,
        [
            _col("columna_respuesta", "Columna a explicar", "La cantidad de interés.", "numerica"),
            _col(
                "columna_grupo",
                "Columna de grupo (sede, tienda…)",
                "Cada grupo tiene su propio nivel de partida.",
                "categorica",
            ),
            _PREDICTORAS_OPC,
        ],
        [
            "Solo se guía el nivel propio de cada grupo (intercepto aleatorio); "
            "pendientes por grupo quedan para «Mi código R».",
            "Si el modelo no converge o sale singular, se declara: no se fuerza "
            "ni se esconde, y el modelo simple sigue disponible.",
        ],
        llamada_r="nlme::lme(",
    ),
    _entrada(
        "mediacion",
        "¿Pasa por…? (mediación)",
        "si el efecto de una columna sobre otra pasa por una tercera",
        "Explicar con otras columnas",
        "stats + boot",
        "recomendado",
        2,
        [
            _col("columna_x", "Columna de partida (X)", "La que podría influir.", "numerica"),
            _col(
                "columna_mediadora",
                "Columna puente (M)",
                "Por la que pasaría el efecto.",
                "numerica",
            ),
            _col("columna_y", "Columna final (Y)", "El resultado que importa.", "numerica"),
            _num(
                "repeticiones",
                "Repeticiones bootstrap",
                2000,
                "Más repeticiones, intervalo más estable; la semilla lo repite igual.",
                minimo=200,
                maximo=20000,
                entero=True,
            ),
        ],
        [
            "Sin un diseño que lo respalde, la mediación no prueba causalidad: "
            "el resultado es «compatible con que pase por M», nunca «demuestra que causa».",
            "El efecto indirecto se lee con su intervalo bootstrap, no solo con el valor p.",
        ],
        llamada_r="boot::boot(",
    ),
    _entrada(
        "clustering",
        "Segmentos parecidos (clustering)",
        "agrupar filas parecidas en segmentos sin nombre automático",
        "Descubrir grupos",
        "stats + cluster",
        "recomendado",
        1,
        [
            _cols(
                "columnas",
                "Columnas para parecerse",
                "Cantidades comparables; se escalan antes de agrupar.",
                "numerica",
                minimo=2,
            ),
            _num(
                "numero_segmentos",
                "Número de segmentos",
                3,
                "Pruébalo con la silueta: cerca de 1 separa bien, cerca de 0 mezcla.",
                minimo=2,
                maximo=50,
                entero=True,
            ),
            _sel(
                "metodo",
                "Método",
                ("kmeans", "pam"),
                "kmeans",
                "k-means es rápido; PAM aguanta mejor los extremos.",
            ),
        ],
        [
            "Los segmentos no tienen nombre automático: los nombras tú o quedan "
            "«Segmento 1», «Segmento 2»…",
            "Cambiar columnas o número de segmentos cambia los segmentos: "
            "la silueta declara lo estables que son.",
        ],
        llamada_r="kmeans(",
    ),
    _entrada(
        "arbol_decision",
        "Árbol de decisión",
        "reglas sí/no que predicen, con acierto en datos no usados",
        "Predecir y clasificar",
        "rpart",
        "recomendado",
        1,
        [
            _col(
                "columna_respuesta",
                "Columna a predecir",
                "Categoría (clasificar) o cantidad (predecir).",
            ),
            _PREDICTORAS,
            _sel(
                "tarea",
                "Tarea",
                ("clasificacion", "regresion"),
                "clasificacion",
                "Clasificar una categoría o predecir una cantidad.",
            ),
            _num(
                "proporcion_prueba",
                "Parte guardada para comprobar",
                0.3,
                "Filas que el árbol no ve al construirse; ahí se mide el acierto.",
                minimo=0.1,
                maximo=0.5,
            ),
        ],
        [
            "El acierto que vale es el de las filas guardadas, no el de las usadas "
            "para construir el árbol.",
            "El árbol se poda por validación cruzada: un árbol enorme memoriza, no predice.",
        ],
        llamada_r="rpart::rpart(",
    ),
    _entrada(
        "pca",
        "Resumir muchas columnas (PCA)",
        "pocas componentes que recogen la mayor parte de la variación",
        "Resumir columnas",
        "stats",
        "base",
        1,
        [
            _cols(
                "columnas",
                "Columnas a resumir",
                "Cantidades; dos como mínimo.",
                "numerica",
                minimo=2,
            ),
            _sel(
                "escalar",
                "Escalar columnas",
                ("si", "no"),
                "si",
                "Sí si las columnas van en unidades o tamaños muy distintos.",
            ),
        ],
        [
            "Las componentes no tienen nombre inventado: se lee qué columnas pesan en cada una.",
            "Resumir pierde información: la varianza explicada dice cuánta queda dentro.",
        ],
        llamada_r="prcomp(",
    ),
    _entrada(
        "mide_bien",
        "¿Mide bien? (fiabilidad)",
        "si las preguntas de una escala miden lo mismo (alfa)",
        "Medición y acuerdo",
        "stats",
        "base",
        1,
        [
            _cols(
                "columnas_items",
                "Preguntas de la escala",
                "Una columna por pregunta, todas en la misma dirección.",
                "numerica",
                minimo=2,
            ),
        ],
        [
            "Un alfa alto no valida la escala: solo dice que las preguntas van juntas.",
            "Si una pregunta puntúa al revés, hay que invertirla antes; si no, el alfa se hunde.",
        ],
        llamada_r="alfa <-",
    ),
    _entrada(
        "supervivencia",
        "Cuánto dura hasta que… (supervivencia)",
        "tiempo hasta un suceso, contando a quien sigue activo",
        "Tiempo hasta un suceso",
        "survival",
        "recomendado",
        1,
        [
            _col(
                "columna_tiempo",
                "Columna de tiempo",
                "Cuánto ha durado cada fila hasta el suceso o hasta hoy.",
                "numerica",
            ),
            _col(
                "columna_evento",
                "Columna del suceso",
                "Qué marca que el suceso ya ocurrió.",
                "binaria",
            ),
            _txt(
                "valor_evento",
                "Valor que marca el suceso",
                "sí",
                "Tal cual aparece en la columna, por ejemplo «sí» o «1».",
            ),
            _col(
                "columna_grupo",
                "Comparar por grupo (opcional)",
                "Déjala vacía para una sola curva.",
                "categorica",
                requerido=False,
            ),
            _cols(
                "columnas_predictoras",
                "Columnas que explican el riesgo (opcional, Cox)",
                "Con alguna elegida se ajusta un modelo de Cox.",
                minimo=0,
                requerido=False,
            ),
        ],
        [
            "«Sigue activo al cerrar los datos» no es un hueco: esa fila aporta "
            "hasta donde se la vio (censura).",
            "Cox supone que el riesgo relativo se mantiene en el tiempo; "
            "si no, su cifra resume mal.",
        ],
        llamada_r="survival::survfit(",
    ),
    _entrada(
        "control_proceso",
        "Control de proceso",
        "si el proceso está estable y si cabe en la tolerancia",
        "Calidad y proceso",
        "stats",
        "base",
        1,
        [
            _VALOR,
            _num(
                "tamano_subgrupo",
                "Filas por subgrupo",
                1,
                "1 = medidas sueltas; más = subgrupos seguidos de ese tamaño.",
                minimo=1,
                maximo=10,
                entero=True,
            ),
            _num(
                "limite_inferior",
                "Tolerancia inferior del cliente (opcional)",
                None,
                "Lo que pide el cliente, no lo que el proceso hace.",
                requerido=False,
            ),
            _num(
                "limite_superior",
                "Tolerancia superior del cliente (opcional)",
                None,
                "Con las dos tolerancias se calcula la capacidad (Cp/Cpk).",
                requerido=False,
            ),
        ],
        [
            "Los límites de control salen del proceso; la tolerancia la pone el "
            "cliente: son cosas distintas y salen separadas.",
            "Un punto fuera de límites pide mirar esa fila, no reajustar el proceso a ciegas.",
        ],
        llamada_r="limite_superior_control <-",
    ),
    _entrada(
        "benford",
        "Dígitos de importes (Benford)",
        "si el primer dígito de los importes sigue el patrón natural",
        "Auditoría de datos",
        "stats",
        "base",
        1,
        [
            _col(
                "columna_valor",
                "Columna de importes",
                "Importes naturales, con varios órdenes de magnitud.",
                "numerica",
            ),
        ],
        [
            "Solo aplica a importes naturales que abarcan varios órdenes de "
            "magnitud: precios fijos, códigos o topes lo rompen sin que pase nada.",
            "La salida es «revisar», nunca «fraude»: Benford señala dónde mirar.",
        ],
        llamada_r="pchisq(",
    ),
    _entrada(
        "muestra_auditoria",
        "Muestra de auditoría",
        "cuántos revisar y qué concluir de los errores encontrados",
        "Auditoría de datos",
        "stats",
        "base",
        2,
        [
            _num(
                "poblacion",
                "Tamaño de la población (opcional)",
                None,
                "Vacío = las filas de la tabla que llega.",
                minimo=1,
                requerido=False,
                entero=True,
            ),
            _num(
                "error_tolerable",
                "Error tolerable (proporción)",
                0.05,
                "El mayor porcentaje de errores que aceptarías sin actuar.",
                minimo=0.001,
                maximo=0.9,
            ),
            _num(
                "riesgo",
                "Riesgo de concluir mal",
                0.05,
                "Probabilidad aceptada de dar por bueno lo que no lo es.",
                minimo=0.001,
                maximo=0.5,
            ),
            _num(
                "errores_encontrados",
                "Errores encontrados al revisar",
                0,
                "0 para planificar; después, los que salgan en la muestra.",
                minimo=0,
                entero=True,
            ),
            _num(
                "tamano_muestra",
                "Muestra ya revisada (opcional)",
                None,
                "Si ya revisaste, cuántos fueron; vacío = la calculada.",
                minimo=1,
                requerido=False,
                entero=True,
            ),
        ],
        [
            "La conclusión es un límite superior de error («como mucho un X %»), "
            "no una certeza de que no hay errores.",
            "Riesgo y error tolerable son decisiones tuyas: salen declarados y editables.",
        ],
        llamada_r="qbeta(",
    ),
    _entrada(
        "meta_analisis",
        "Juntar estudios (meta-análisis)",
        "una cifra común desde varios resultados con su error",
        "Juntar resultados",
        "stats (R base)",
        "base",
        1,
        [
            _col(
                "columna_efecto",
                "Columna del efecto",
                "El resultado de cada estudio, en la misma medida.",
                "numerica",
            ),
            _col(
                "columna_error_estandar",
                "Columna del error estándar",
                "La precisión de cada efecto; sin ella no se puede juntar.",
                "numerica",
            ),
            _col(
                "columna_estudio",
                "Columna del estudio (opcional)",
                "Nombre de cada fila para la tabla de pesos.",
                "categorica",
                requerido=False,
            ),
            _sel(
                "metodo",
                "Método",
                ("REML", "DL", "FE"),
                "REML",
                "REML deja que los estudios difieran; FE supone que miden lo mismo.",
            ),
        ],
        [
            "Si los estudios difieren mucho entre sí (heterogeneidad), la cifra "
            "única se lee con ese aviso delante, no sola.",
            "Juntar solo estudios publicados puede sesgar: lo no publicado no está en la tabla.",
            "Cálculo propio en R base (REML/DL/FE), sin paquete metafor: "
            "mismo modelo, implementación declarada y código editable.",
        ],
        llamada_r="optimize(neg_reml",
    ),
    _entrada(
        "red_relaciones",
        "Red de relaciones",
        "quién se relaciona con quién y cuánto, según los datos",
        "Relaciones",
        "base (R base)",
        "base",
        1,
        [
            _col("columna_origen", "Columna de origen", "Quién o qué sale.", "categorica"),
            _col("columna_destino", "Columna de destino", "Quién o qué recibe.", "categorica"),
            _col(
                "columna_peso",
                "Columna de peso (opcional)",
                "Cuánto vale cada relación; vacío = contar relaciones.",
                "numerica",
                requerido=False,
            ),
            _sel(
                "dirigido",
                "Relaciones con dirección",
                ("si", "no"),
                "si",
                "Sí si importa quién va hacia quién.",
            ),
        ],
        [
            "Solo salen relaciones que constan en los datos: el dibujo no prueba influencia.",
            "Estar en el centro de la red no significa mandar: significa conectar mucho.",
        ],
        llamada_r="adyacencia <- matrix(",
    ),
)


# -- 18 variantes de piezas existentes (tipos propios variante_<id>) ------


def _variante(
    hueco,
    titulo,
    descripcion,
    familia,
    paquete,
    origen,
    tanda,
    campos,
    avisos,
    variante_de,
    llamada_r,
):
    return _entrada(
        f"variante_{hueco}",
        titulo,
        descripcion,
        familia,
        paquete,
        origen,
        tanda,
        campos,
        avisos,
        forma="variante",
        variante_de=variante_de,
        llamada_r=llamada_r,
    )


VARIANTES_FASE2: tuple[dict[str, Any], ...] = (
    _variante(
        "anova",
        "Comparar grupos: más de dos (ANOVA)",
        "si algún grupo difiere y qué pares difieren (post-hoc)",
        "Comparación de grupos",
        "stats",
        "base",
        1,
        [_VALOR, _GRUPO, _ALFA],
        [
            "El resultado global dice si algún grupo difiere; qué pares difieren "
            "lo dice el post-hoc de Tukey, ya corregido por mirar muchos pares.",
            "Si la forma no es de campana, Kruskal-Wallis va al lado como alternativa.",
        ],
        "comparar_grupos",
        "aov(",
    ),
    _variante(
        "pareadas",
        "Comparar grupos: antes y después (pareadas)",
        "los mismos, medidos dos veces",
        "Comparación de grupos",
        "stats",
        "base",
        1,
        [
            _col("columna_antes", "Columna de antes", "La primera medida.", "numerica"),
            _col(
                "columna_despues",
                "Columna de después",
                "La segunda medida, misma fila.",
                "numerica",
            ),
            _col(
                "columna_clave",
                "Columna clave (opcional)",
                "Identifica a cada uno; sin repetir.",
                "categorica",
                requerido=False,
            ),
        ],
        [
            "Cada fila es el mismo caso antes y después: lo que se contrasta es "
            "su cambio, no dos grupos sueltos.",
            "Sin pareja completa, la fila queda fuera y se cuenta como ausente.",
        ],
        "comparar_grupos",
        "t.test(despues, antes, paired = TRUE)",
    ),
    _variante(
        "una_muestra",
        "Comparar grupos: contra una referencia",
        "si tus valores se apartan de un valor de referencia tuyo",
        "Comparación de grupos",
        "stats",
        "base",
        1,
        [
            _VALOR,
            _num(
                "referencia",
                "Valor de referencia",
                None,
                "En tus unidades; lo escribes tú, no hay valor inventado.",
            ),
        ],
        [
            "La referencia es tuya: si la eliges después de ver los datos, "
            "el contraste pierde sentido.",
        ],
        "comparar_grupos",
        "t.test(valores, mu = referencia)",
    ),
    _variante(
        "tost",
        "Comparar grupos: son iguales a efectos prácticos (TOST)",
        "equivalencia dentro de un margen que te da igual",
        "Comparación de grupos",
        "stats",
        "base",
        2,
        [
            _VALOR,
            _GRUPO,
            _num(
                "margen",
                "Diferencia que te da igual",
                None,
                "En tus unidades: por debajo de eso, los grupos te valen igual. "
                "Sin margen no hay resultado.",
                minimo=0,
                minimo_exclusivo=True,
            ),
            _ALFA,
        ],
        [
            "«No hay diferencia significativa» no es equivalencia: TOST contrasta "
            "que la diferencia cabe dentro de tu margen.",
            "El margen lo pones tú antes de mirar: un margen enorme siempre «equivale».",
        ],
        "comparar_grupos",
        "p_tost <-",
    ),
    _variante(
        "ancova",
        "Comparar grupos: teniendo en cuenta otra columna (ANCOVA)",
        "comparar grupos ajustando por una covariable",
        "Comparación de grupos",
        "stats",
        "base",
        2,
        [
            _VALOR,
            _GRUPO,
            _col(
                "columna_covariable",
                "Teniendo en cuenta…",
                "La columna que podría explicar parte de la diferencia.",
                "numerica",
            ),
        ],
        [
            "Se enseña con y sin ajuste: si el ajuste cambia la conclusión, "
            "hay que entender por qué, no quedarse con la que gusta.",
            "Ajustar por algo que el propio grupo causó puede esconder el efecto.",
        ],
        "comparar_grupos",
        "lm(y ~ grupo + covariable",
    ),
    _variante(
        "manova",
        "Comparar grupos: varias medidas a la vez (MANOVA)",
        "si los grupos difieren en el conjunto de medidas",
        "Comparación de grupos",
        "stats",
        "base",
        2,
        [
            _cols(
                "columnas_respuesta",
                "Columnas de medidas",
                "Dos o más cantidades medidas a la vez.",
                "numerica",
                minimo=2,
            ),
            _GRUPO,
        ],
        [
            "Primero el resultado global y después medida a medida: el global "
            "no dice cuál difiere.",
        ],
        "comparar_grupos",
        "manova(",
    ),
    _variante(
        "logistica",
        "Regresión: qué hace probable que sí (logística)",
        "probabilidad de un sí/no según otras columnas",
        "Explicar con otras columnas",
        "stats",
        "base",
        1,
        [
            _col(
                "columna_respuesta", "Columna sí/no", "El suceso que se quiere explicar.", "binaria"
            ),
            _txt(
                "valor_exito", "Valor que cuenta como sí", "sí", "Tal cual aparece en la columna."
            ),
            _PREDICTORAS,
        ],
        [
            "Los coeficientes se leen como razón de probabilidades (odds ratio), "
            "no como puntos de probabilidad.",
            "Si una columna separa perfecto el sí del no, se avisa: no hay "
            "probabilidad del 100 % fingida.",
        ],
        "regresion",
        "glm(y ~ ., data = marco, family = binomial())",
    ),
    _variante(
        "poisson",
        "Regresión: conteos y tasas (Poisson)",
        "cuántas veces pasa algo, según otras columnas",
        "Explicar con otras columnas",
        "stats + MASS",
        "recomendado",
        1,
        [
            _col(
                "columna_respuesta",
                "Columna de conteo",
                "Veces que pasa: 0, 1, 2… sin decimales.",
                "conteo",
            ),
            _PREDICTORAS,
            _col(
                "columna_exposicion",
                "Columna de exposición (opcional)",
                "Sobre cuánto se cuenta (días, clientes…): convierte el conteo en tasa.",
                "numerica",
                requerido=False,
            ),
            _sel(
                "metodo",
                "Si el conteo varía más de lo esperado",
                ("auto", "poisson", "binomial_negativa"),
                "auto",
                "Automático comprueba la sobredispersión y declara el cambio.",
            ),
        ],
        [
            "Si hay sobredispersión y se ignora, los intervalos salen demasiado estrechos.",
            "Con exposición, lo que se explica es la tasa, no el conteo bruto.",
        ],
        "regresion",
        "glm(formula_modelo, data = marco, family = poisson())",
    ),
    _variante(
        "moderacion",
        "Regresión: depende de… (moderación)",
        "si la relación entre dos columnas cambia según una tercera",
        "Explicar con otras columnas",
        "stats",
        "base",
        1,
        [
            _col("columna_y", "Columna final (Y)", "El resultado.", "numerica"),
            _col("columna_x", "Columna de partida (X)", "La que influye.", "numerica"),
            _col(
                "columna_moderadora", "Depende de…", "La columna según la cual cambia la relación."
            ),
        ],
        [
            "La interacción se lee en el gráfico de la relación por niveles de "
            "la moderadora; el coeficiente solo no se interpreta a ciegas.",
        ],
        "regresion",
        "lm(y ~ x * moderadora",
    ),
    _variante(
        "random_forest",
        "Predecir: bosque aleatorio (random forest)",
        "muchos árboles votando, con acierto fuera de muestra",
        "Predecir y clasificar",
        "rpart (viaja con R)",
        "recomendado",
        2,
        [
            _col(
                "columna_respuesta",
                "Columna a predecir",
                "Categoría (clasificar) o cantidad (predecir).",
            ),
            _PREDICTORAS,
            _sel(
                "tarea",
                "Tarea",
                ("clasificacion", "regresion"),
                "clasificacion",
                "Clasificar una categoría o predecir una cantidad.",
            ),
            _num(
                "numero_arboles",
                "Número de árboles",
                500,
                "Más árboles, voto más estable.",
                minimo=50,
                maximo=5000,
                entero=True,
            ),
            _num(
                "proporcion_prueba",
                "Parte guardada para comprobar",
                0.3,
                "Filas que el bosque no ve al construirse.",
                minimo=0.1,
                maximo=0.5,
            ),
        ],
        [
            "«Importante» no es «causa»: la importancia dice qué columnas usa "
            "el bosque, no qué provoca qué.",
            "El acierto que vale es el de las filas guardadas, siempre visible.",
            "Bosque construido remuestreando árboles rpart (viaja con R), "
            "sin paquete ranger: aproximación declarada, código editable.",
        ],
        "arbol_decision",
        "rpart::rpart(",
    ),
    _variante(
        "icc",
        "¿Mide bien?: acuerdo entre mediciones (ICC)",
        "si jueces o mediciones repetidas concuerdan",
        "Medición y acuerdo",
        "stats",
        "base",
        1,
        [
            _cols(
                "columnas_mediciones",
                "Columnas de medición",
                "Una por juez o por repetición, sobre los mismos casos.",
                "numerica",
                minimo=2,
            ),
            _sel(
                "tipo_icc",
                "¿Quién mide?",
                ("mismos_jueces", "jueces_distintos"),
                "mismos_jueces",
                "Los mismos jueces siempre, o jueces distintos cada vez.",
            ),
        ],
        [
            "El ICC depende de cuánto varían los casos entre sí: con casos muy "
            "parecidos sale bajo aunque se mida fino.",
        ],
        "mide_bien",
        "icc <-",
    ),
    _variante(
        "bland_altman",
        "¿Mide bien?: concuerdan dos métodos (Bland-Altman)",
        "diferencia entre dos métodos contra su media",
        "Medición y acuerdo",
        "stats",
        "base",
        1,
        [
            _col("columna_metodo_a", "Método A", "Primera medición.", "numerica"),
            _col("columna_metodo_b", "Método B", "Segunda medición, misma fila.", "numerica"),
        ],
        [
            "Que correlacionen no es que concuerden: importa el sesgo medio y "
            "los límites donde cae casi toda diferencia.",
        ],
        "mide_bien",
        "limite_inferior <- sesgo",
    ),
    _variante(
        "binomial",
        "Frecuencias: proporción contra lo esperado (binomial)",
        "si la proporción observada encaja con la esperada",
        "Descriptivos",
        "stats",
        "base",
        1,
        [
            _col("columna", "Columna sí/no", "Cada fila, un caso.", "binaria"),
            _txt(
                "valor_exito", "Valor que cuenta como sí", "sí", "Tal cual aparece en la columna."
            ),
            _num(
                "proporcion_esperada",
                "Proporción esperada",
                None,
                "Entre 0 y 1; la escribes tú antes de ver el resultado.",
                minimo=0,
                maximo=1,
                minimo_exclusivo=True,
                maximo_exclusivo=True,
            ),
            _NIVEL,
        ],
        [
            "Lo esperado se escribe antes: elegirlo después convierte el contraste en un espejo.",
        ],
        "frecuencias",
        "binom.test(exitos, n, p = proporcion_esperada",
    ),
    _variante(
        "ab",
        "Contingencia: cuál convierte más (A/B)",
        "diferencia de proporciones entre dos versiones",
        "Tablas de contingencia",
        "stats",
        "base",
        1,
        [
            _col("columna_grupo", "Columna de versión", "A o B, dos valores.", "categorica"),
            _col("columna_resultado", "Columna de resultado", "Convertió o no.", "binaria"),
            _txt(
                "valor_exito",
                "Valor que cuenta como conversión",
                "sí",
                "Tal cual aparece en la columna.",
            ),
            _NIVEL,
        ],
        [
            "Mirar el resultado cada día y parar cuando gusta infla el error: "
            "decide el tamaño antes.",
            "Con muestras pequeñas el intervalo manda: la diferencia sola engaña.",
        ],
        "contingencia",
        "prop.test(",
    ),
    _variante(
        "mcnemar",
        "Pareadas: antes y después en proporción (McNemar)",
        "si la proporción de sí cambió en los mismos casos",
        "Comparación de grupos",
        "stats",
        "base",
        1,
        [
            _col("columna_antes", "Columna de antes", "Sí/no la primera vez.", "binaria"),
            _col(
                "columna_despues", "Columna de después", "Sí/no la segunda, misma fila.", "binaria"
            ),
            _txt(
                "valor_exito", "Valor que cuenta como sí", "sí", "Tal cual aparece en las columnas."
            ),
        ],
        [
            "Solo cuentan los que cambian: quien era sí y sigue sí no mueve el contraste.",
        ],
        "comparar_grupos",
        "mcnemar.test(",
    ),
    _variante(
        "intervalo_proporcion",
        "Frecuencias: intervalo de una proporción",
        "entre qué valores está la proporción de verdad",
        "Descriptivos",
        "stats",
        "base",
        1,
        [
            _col("columna", "Columna sí/no", "Cada fila, un caso.", "binaria"),
            _txt(
                "valor_exito", "Valor que cuenta como sí", "sí", "Tal cual aparece en la columna."
            ),
            _NIVEL,
        ],
        [
            "El intervalo se estrecha con más filas: con pocas, la proporción "
            "observada es solo una pista.",
        ],
        "frecuencias",
        "binom.test(exitos, n, conf.level = nivel",
    ),
    _variante(
        "arima",
        "Serie temporal: previsión ARIMA",
        "previsión con intervalo y diagnóstico de residuos",
        "Series en el tiempo",
        "stats",
        "base",
        2,
        [
            _col("columna_valor", "Columna de valores", "La serie, en orden.", "numerica"),
            _col(
                "columna_tiempo",
                "Columna de tiempo (opcional)",
                "Para ordenar la serie; vacío = orden de las filas.",
                "categorica",
                requerido=False,
            ),
            _num(
                "periodo_estacional",
                "Periodo estacional",
                0,
                "12 mensual, 7 semanal, 0 sin estacionalidad.",
                minimo=0,
                maximo=366,
                entero=True,
            ),
            _num(
                "pasos_prevision",
                "Pasos a prever",
                3,
                "Cuántos pasos hacia adelante.",
                minimo=1,
                maximo=120,
                entero=True,
            ),
        ],
        [
            "La previsión va siempre con intervalo: una cifra única sin "
            "intervalo promete lo que el método no da.",
            "El orden (p, d, q) se busca en un rango acotado y declarado, "
            "y los residuos se diagnostican antes de fiarse.",
        ],
        "serie_temporal",
        "arima(",
    ),
    _variante(
        "potencia",
        "Comparar grupos: cuántos necesito (potencia)",
        "tamaño muestral para detectar un efecto que te importa",
        "Comparación de grupos",
        "stats",
        "base",
        1,
        [
            _sel(
                "diseno",
                "Diseño",
                ("dos_grupos", "pareado", "una_muestra", "proporciones"),
                "dos_grupos",
                "Cómo se va a comparar cuando tengas los datos.",
            ),
            _num(
                "efecto",
                "Efecto a detectar",
                None,
                "En tus unidades (o puntos de proporción): la menor diferencia "
                "que te importa no perderte.",
            ),
            _num(
                "desviacion",
                "Dispersión esperada",
                1,
                "Desviación típica esperada, en las mismas unidades.",
                minimo=0,
                minimo_exclusivo=True,
            ),
            _num(
                "proporcion_base",
                "Proporción de partida (solo proporciones)",
                0.5,
                "La proporción actual, entre 0 y 1.",
                minimo=0,
                maximo=1,
                minimo_exclusivo=True,
                maximo_exclusivo=True,
            ),
            _num(
                "potencia_deseada",
                "Potencia deseada",
                0.8,
                "Probabilidad de detectar el efecto si existe; 0,8 es lo habitual.",
                minimo=0.5,
                maximo=0.999,
            ),
            _ALFA,
        ],
        [
            "Planificar con un efecto inventado da un número inventado: el "
            "efecto sale de lo que te importa, no de lo que salga barato.",
        ],
        "comparar_grupos",
        "power.t.test(",
    ),
)

# -- 3 comodines declarados: caso muy específico, «Mi código R» -----------

COMODINES_FASE2: tuple[dict[str, Any], ...] = (
    _entrada(
        "comodin_factorial",
        "Análisis factorial (comodín)",
        "caso muy específico: se abre «Mi código R» con ejemplo comentado",
        "Avanzado",
        "psych",
        "comodin_cran",
        None,
        [
            _cols(
                "columnas_items",
                "Columnas de ítems",
                "Las preguntas a factorizar.",
                "numerica",
                minimo=3,
            )
        ],
        [
            "La rotación y el número de factores son el constructo mismo: "
            "guiarlo escondería la decisión que crea el resultado.",
        ],
        forma="comodin",
        variante_de="mi_codigo_r",
        llamada_r="psych::fa(",
    ),
    _entrada(
        "comodin_bayes",
        "Factor de Bayes (comodín)",
        "caso muy específico: se abre «Mi código R» con ejemplo comentado",
        "Avanzado",
        "BayesFactor",
        "comodin_cran",
        None,
        [_VALOR, _GRUPO],
        [
            "La distribución previa (prior) es la decisión y no hay una segura "
            "que esconder tras un valor por defecto.",
        ],
        forma="comodin",
        variante_de="mi_codigo_r",
        llamada_r="BayesFactor::ttestBF(",
    ),
    _entrada(
        "comodin_mapa",
        "Mapa por zona (comodín)",
        "hueco de datos, no de estadística: falta cartografía con licencia",
        "Avanzado",
        "sf + leaflet",
        "comodin_cran",
        None,
        [
            _col(
                "columna_zona", "Columna de zona", "El código de zona de cada fila.", "categorica"
            ),
            _VALOR,
        ],
        [
            "Depende de cartografía y licencias que hoy no tenemos: no se "
            "promete mapa sin fuente geográfica. Agregar por zona sí se "
            "cubre con «Agrupar y resumir».",
        ],
        forma="comodin",
        variante_de="mi_codigo_r",
        llamada_r="leaflet::leaflet(",
    ),
)

_TODAS = CATALOGO_PIEZAS_FASE2 + VARIANTES_FASE2 + COMODINES_FASE2
_POR_ID = {entrada["id"]: entrada for entrada in _TODAS}
# El hueco sin prefijo también vale: "anova" -> "variante_anova".
_ALIAS = {}
for _e in _TODAS:
    for _prefijo in ("variante_", "comodin_"):
        if _e["id"].startswith(_prefijo):
            _ALIAS[_e["id"][len(_prefijo) :]] = _e["id"]


def entrada_fase2(tipo: str) -> dict[str, Any]:
    """Entrada del catálogo fase 2 de un tipo (id o hueco sin prefijo).

    Raises:
        TypeError: si ``tipo`` no es un texto.
        ValueError: si no es ninguna pieza, variante ni comodín fase 2.
    """
    if not isinstance(tipo, str):
        raise TypeError(f"«tipo» debe ser un texto; se ha recibido {type(tipo).__name__}.")
    clave = tipo.strip()
    entrada = _POR_ID.get(clave) or _POR_ID.get(_ALIAS.get(clave, ""))
    if entrada is None:
        conocidos = ", ".join(sorted(_POR_ID))
        raise ValueError(f"«{tipo}» no es una pieza ni variante de la fase 2. Hay: {conocidos}.")
    return entrada


# -- Parámetros: defectos declarados y validación de tipos ----------------


def _numero_de(valor: Any, campo: dict) -> float:
    if isinstance(valor, bool):
        raise TypeError(f"«{campo['etiqueta']}» debe ser un número, no sí/no.")
    if isinstance(valor, str):
        texto = valor.strip().replace(" ", "")
        if "," in texto and "." in texto:
            texto = texto.replace(".", "").replace(",", ".")
        elif "," in texto:
            texto = texto.replace(",", ".")
        try:
            valor = float(texto)
        except ValueError:
            raise ValueError(
                f"«{campo['etiqueta']}» debe ser un número; se ha recibido «{valor}»."
            ) from None
    if not isinstance(valor, int | float):
        raise TypeError(
            f"«{campo['etiqueta']}» debe ser un número; se ha recibido {type(valor).__name__}."
        )
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError(f"«{campo['etiqueta']}» debe ser un número finito.")
    if campo.get("entero") and numero != int(numero):
        raise ValueError(
            f"«{campo['etiqueta']}» debe ser un número entero; se ha recibido {numero:g}."
        )
    minimo, maximo = campo.get("minimo"), campo.get("maximo")
    if minimo is not None and (
        numero < minimo or (campo.get("minimo_exclusivo") and numero == minimo)
    ):
        raise ValueError(f"«{campo['etiqueta']}» debe ser mayor que {minimo:g}; es {numero:g}.")
    if maximo is not None and (
        numero > maximo or (campo.get("maximo_exclusivo") and numero == maximo)
    ):
        raise ValueError(f"«{campo['etiqueta']}» debe ser menor que {maximo:g}; es {numero:g}.")
    return numero


def _resolver_parametros(
    entrada: dict, parametros: dict | None, *, estricto: bool
) -> dict[str, Any]:
    """Parámetros con defectos aplicados y tipos validados.

    Con ``estricto=False`` (generar código) lo requerido que falta queda
    ``None`` y el código lleva marcador comentado; con ``estricto=True``
    (ejecutar) falta lo requerido y se levanta ``ValueError`` en llano.
    """
    if parametros is None:
        parametros = {}
    if not isinstance(parametros, dict):
        raise TypeError(
            f"«parametros» debe ser un diccionario; se ha recibido {type(parametros).__name__}."
        )
    campos = {campo["clave"]: campo for campo in entrada["campos"]}
    desconocidas = sorted(set(parametros) - set(campos) - {"semilla", "codigo_r_editado"})
    if desconocidas:
        raise ValueError(
            f"Parámetros que «{entrada['titulo']}» no tiene: {', '.join(desconocidas)}."
        )
    resueltos: dict[str, Any] = {}
    for clave, campo in campos.items():
        valor = parametros.get(clave, campo["defecto"])
        tipo = campo["tipo"]
        if tipo == "columna":
            if valor is not None and not isinstance(valor, str):
                raise TypeError(f"«{campo['etiqueta']}» debe ser el nombre de una columna.")
            valor = valor.strip() if isinstance(valor, str) and valor.strip() else None
        elif tipo == "columnas":
            if valor is None:
                valor = []
            elif isinstance(valor, str):
                valor = [valor]
            elif isinstance(valor, list | tuple):
                valor = list(valor)
            else:
                raise TypeError(f"«{campo['etiqueta']}» debe ser una lista de columnas.")
            limpias = []
            for nombre in valor:
                if not isinstance(nombre, str) or not nombre.strip():
                    raise TypeError(f"«{campo['etiqueta']}» solo admite nombres de columna.")
                if nombre.strip() not in limpias:
                    limpias.append(nombre.strip())
            valor = limpias
            if estricto and len(valor) < campo.get("minimo", 1):
                raise ValueError(
                    f"«{campo['etiqueta']}» necesita al menos "
                    f"{campo.get('minimo', 1)} columna(s) elegida(s) en «{entrada['titulo']}»."
                )
        elif tipo == "numero":
            if valor is not None and not (isinstance(valor, str) and not valor.strip()):
                valor = _numero_de(valor, campo)
            else:
                valor = None
        elif tipo == "texto":
            if valor is None:
                valor = None
            elif isinstance(valor, bool):
                valor = "sí" if valor else "no"
            elif isinstance(valor, int | float):
                valor = str(valor)
            elif isinstance(valor, str):
                valor = valor.strip() or None
            else:
                raise TypeError(f"«{campo['etiqueta']}» debe ser un texto.")
        elif tipo == "seleccion" and valor not in campo["opciones"]:
            opciones = ", ".join(f"«{opcion}»" for opcion in campo["opciones"])
            raise ValueError(f"«{campo['etiqueta']}» debe ser una de estas opciones: {opciones}.")
        if estricto and campo["requerido"] and valor is None:
            raise ValueError(
                f"Falta «{campo['etiqueta']}» en «{entrada['titulo']}»: "
                "sin eso no hay resultado, y no se inventa un valor."
            )
        resueltos[clave] = valor
    return resueltos


def _validar_semilla(semilla: Any) -> int:
    if isinstance(semilla, bool) or not isinstance(semilla, int):
        raise TypeError(
            f"«semilla» debe ser un número entero; se ha recibido {type(semilla).__name__}."
        )
    if not 0 <= semilla <= 2**31 - 1:
        raise ValueError(f"«semilla» debe estar entre 0 y {2**31 - 1}; es {semilla}.")
    return semilla


# -- Literales R escapados -------------------------------------------------


def _r_texto(valor: Any) -> str:
    return json.dumps(str(valor), ensure_ascii=False)


def _columna_r(parametros: dict, clave: str) -> str:
    nombre = parametros.get(clave)
    if not nombre:  # marcador de plantilla: se elige en la pieza
        nombre = clave.removeprefix("columna_").removeprefix("columnas_") or "columna"
    return _r_texto(nombre)


def _columnas_r(parametros: dict, clave: str, minimo: int = 1) -> str:
    nombres = parametros.get(clave) or [f"columna_{i}" for i in range(1, minimo + 1)]
    return "c(" + ", ".join(_r_texto(nombre) for nombre in nombres) + ")"


def _numero_r(parametros: dict, clave: str) -> str:
    valor = parametros.get(clave)
    if valor is None:  # lo pone la persona; NA honesto, no un invento
        return "NA_real_"
    return repr(float(valor))


def _texto_r(parametros: dict, clave: str) -> str:
    return _r_texto(parametros.get(clave) or "")


# Escrituras del sí/no que son el mismo valor (las de tipos._SI/_NO):
# «Sí», «SI», «si» y «true» cuentan como un solo «sí» en la validación
# y en el R generado; sin canonicalizar, una columna sí/no con varias
# escrituras parecía tener 4+ valores y el éxito «sí» no aparecía.
_SI_NO_CANONICO = {"sí": "sí", "si": "sí", "true": "sí", "no": "no", "false": "no"}


def _canon_si_no(texto: str) -> str:
    return _SI_NO_CANONICO.get(texto.strip().casefold(), texto.strip())


def _exito_r(parametros: dict, clave: str) -> str:
    # El valor de éxito también se canonicaliza: si la persona escribe
    # «SI» y los datos traen «sí», en R deben encontrarse.
    return _r_texto(_canon_si_no(str(parametros.get(clave) or "")))


# Número en R con la misma gramática que la pieza (ver tipos.py):
# lo comparten el preludio de la fase 2 y el código generado del
# banco, para que «123 €» no cuente usado en Python y NA en R.
CODIGO_R_NUMERO = r""".numero <- function(x) {
  # El mismo número que entiende la pieza: «1.234,56», «1,234.56»,
  # «123 €», «€ 123», «1.234,56 EUR», contable «(250,00 €)» negativo,
  # miles «1.250.000» (un solo signo es decimal: «1.234» es 1,234).
  # Como la pieza en Python, «28,5 %» y «7:30» no son un número a
  # secas: en columnas porcentaje/duración viajan ya convertidos a
  # puntos/minutos según su tipo antes de llegar a R.
  # Sin esto, R tiraba esas
  # filas como NA (o fallaba en inglés) y la pieza las contaba usadas.
  if (is.numeric(x)) return(as.numeric(x))
  x <- trimws(as.character(x)); x[is.na(x)] <- ""
  sin_moneda <- function(v) {
    v <- trimws(sub("[$€£¥₹₽]$", "", sub("^[$€£¥₹₽]", "", v)))
    codigos <- paste0("(EUR|USD|GBP|JPY|CHF|MXN|ARS|COP|CLP|PEN|BRL|",
                      "CAD|AUD|CNY|INR|RUB|KRW|TRY|ZAR|PLN|SEK|NOK|",
                      "DKK|CZK|HUF|RON|BGN|ILS|AED|SAR|QAR|KWD)")
    v <- trimws(sub(paste0("(^|[[:space:]])", codigos, "$"), "\\1", v,
                    ignore.case = TRUE))
    trimws(sub(paste0("^", codigos, "([[:space:]]|$)"), "", v,
               ignore.case = TRUE))
  }
  vapply(x, function(v) {
    v <- sin_moneda(trimws(v))
    negativo <- grepl("^\\(.*\\)$", v)
    if (negativo) v <- sin_moneda(trimws(sub("\\)$", "", sub("^\\(", "", v))))
    v <- gsub("[[:space:]]", "", v)
    if (!nzchar(v)) return(NA_real_)
    exponente <- ""
    trozos <- regmatches(v, regexec("^(.+?)([eE][+-]?[0-9]+)$", v))[[1]]
    if (length(trozos) == 3 && grepl("[0-9]$", trozos[2])) {
      v <- trozos[2]; exponente <- trozos[3]
    }
    if (grepl(".", v, fixed = TRUE) && grepl(",", v, fixed = TRUE)) {
      # Con los dos signos manda como decimal el último: «1.234,56»
      # y «1,234.56» son el mismo número.
      ultimo_punto <- max(gregexpr(".", v, fixed = TRUE)[[1]])
      ultima_coma <- max(gregexpr(",", v, fixed = TRUE)[[1]])
      if (ultima_coma > ultimo_punto) {
        v <- sub(",", ".", gsub(".", "", v, fixed = TRUE), fixed = TRUE)
      } else {
        v <- gsub(",", "", v, fixed = TRUE)
      }
    } else if (grepl("^[+-]?[0-9]{1,3}([.][0-9]{3}){2,}$", v)) {
      v <- gsub(".", "", v, fixed = TRUE)  # miles: 1.250.000
    } else if (grepl("^[+-]?[0-9]{1,3}([,][0-9]{3}){2,}$", v)) {
      v <- gsub(",", "", v, fixed = TRUE)
    } else {
      v <- sub(",", ".", v, fixed = TRUE)
    }
    numero <- suppressWarnings(as.numeric(paste0(v, exponente)))
    if (negativo && !is.na(numero)) numero <- -abs(numero)
    numero
  }, numeric(1), USE.NAMES = FALSE)
}
"""

_PRELUDIO_R = Template(
    """# ETLMaster · banco de construcción · fase 2
# $TITULO — $DESCRIPCION
# Paquete: $PAQUETE ($ORIGEN). Entra una tabla en «datos» y sale
# «resultado» como list(tabla = ..., cifra = ...), sin archivos, red
# ni sistema. Código visible y editable en la pieza.
$AVISOS
set.seed($SEMILLA)  # semilla visible: lo aleatorio se repite igual
$NUMERO.texto <- function(x) {
  x <- trimws(as.character(x)); x[is.na(x)] <- ""
  # Escrituras del sí/no: «Sí»/«SI»/«si»/«true» son un solo «sí» y
  # «No»/«NO»/«false» un solo «no», como en la validación de la pieza.
  bajo <- tolower(x)
  bajo <- gsub("á", "a", bajo, fixed = TRUE)
  bajo <- gsub("é", "e", bajo, fixed = TRUE)
  bajo <- gsub("í", "i", bajo, fixed = TRUE)
  bajo <- gsub("ó", "o", bajo, fixed = TRUE)
  bajo <- gsub("ú", "u", bajo, fixed = TRUE)
  x[bajo %in% c("si", "true")] <- "sí"
  x[bajo %in% c("no", "false")] <- "no"
  x
}
.col_num <- function(nombre) .numero(datos[[nombre]])
.col_txt <- function(nombre) .texto(datos[[nombre]])
.completas <- function(...) {
  partes <- list(...); ok <- rep(TRUE, length(partes[[1]]))
  for (parte in partes) {
    ok <- ok & !is.na(parte)
    if (is.character(parte)) ok <- ok & trimws(parte) != ""
  }
  ok
}
.coef <- function(modelo) {
  m <- summary(modelo)$coefficients
  data.frame(termino = rownames(m), estimacion = m[, 1],
             error_estandar = m[, 2], estadistico = m[, 3],
             valor_p = m[, 4], row.names = NULL, stringsAsFactors = FALSE)
}
.vector_marco <- function(nombre) {
  crudo <- datos[[nombre]]; num <- .numero(crudo); txt <- .texto(crudo)
  if (any(!is.na(num)) && all(txt == "" | !is.na(num))) return(num)
  txt[txt == ""] <- NA; factor(txt)
}
.marco <- function(nombre_y, nombres_x, y_numerica = TRUE) {
  marco <- data.frame(
    y = if (y_numerica) .col_num(nombre_y) else .vector_marco(nombre_y),
    stringsAsFactors = FALSE)
  for (i in seq_along(nombres_x)) marco[[paste0("x", i)]] <- .vector_marco(nombres_x[i])
  marco[complete.cases(marco), , drop = FALSE]
}
.filas_marco <- function(nombre_y, nombres_x, y_numerica = TRUE) {
  partes <- list(if (y_numerica) .col_num(nombre_y) else .vector_marco(nombre_y))
  for (nombre in nombres_x) partes[[length(partes) + 1]] <- .vector_marco(nombre)
  ok <- rep(TRUE, length(partes[[1]]))
  for (parte in partes) ok <- ok & !is.na(parte)
  ok
}
"""
)

_CIERRE_R = """
resultado$tabla <- as.data.frame(resultado$tabla, stringsAsFactors = FALSE)
rownames(resultado$tabla) <- NULL
resultado$cifra <- resultado$cifra[is.finite(resultado$cifra)]
"""


def _cuerpo(plantilla: str, **valores: str) -> str:
    return Template(plantilla).safe_substitute(**valores)


# -- Generadores de código R por hueco (datos -> resultado) ----------------

_GENERADORES: dict[str, Any] = {
    "anova": lambda p, semilla: _cuerpo(
        """
valores <- .col_num($VALOR); grupos <- .col_txt($GRUPO)
ok <- .completas(valores, grupos); valores <- valores[ok]; grupos <- factor(grupos[ok])
modelo <- aov(valores ~ grupos)
resumen <- summary(modelo)[[1]]
pares <- TukeyHSD(modelo)[[1]]  # qué pares difieren, ya corregido
kruskal <- kruskal.test(valores, grupos)  # alternativa sin suponer campana
resultado <- list(
  tabla = data.frame(par = rownames(pares), diferencia = pares[, "diff"],
                     intervalo_min = pares[, "lwr"], intervalo_max = pares[, "upr"],
                     valor_p = pares[, "p adj"], row.names = NULL,
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = length(valores), grupos = nlevels(grupos),
            p_anova = resumen[["Pr(>F)"]][1], p_kruskal_wallis = kruskal$p.value,
            eta_cuadrado = resumen[["Sum Sq"]][1] / sum(resumen[["Sum Sq"]])))
""",
        VALOR=_columna_r(p, "columna_valor"),
        GRUPO=_columna_r(p, "columna_grupo"),
    ),
    "pareadas": lambda p, semilla: _cuerpo(
        """
antes <- .col_num($ANTES); despues <- .col_num($DESPUES)
ok <- .completas(antes, despues); antes <- antes[ok]; despues <- despues[ok]
diferencia <- despues - antes
wilcoxon <- suppressWarnings(wilcox.test(despues, antes, paired = TRUE))
if (sd(diferencia) == 0) {
  # Cambio fijo en todas las parejas: t.test se niega («data are
  # essentially constant») pero el cambio es exacto, sin dispersión.
  intervalo <- c(mean(diferencia), mean(diferencia))
  p_valor <- if (mean(diferencia) == 0) 1 else wilcoxon$p.value
  p_wilcoxon <- if (mean(diferencia) == 0) 1 else wilcoxon$p.value
  dz <- NA_real_  # sin dispersión no hay tamaño de efecto finito
} else {
  contraste <- t.test(despues, antes, paired = TRUE)
  intervalo <- contraste$conf.int
  p_valor <- contraste$p.value
  p_wilcoxon <- wilcoxon$p.value
  dz <- mean(diferencia) / sd(diferencia)
}
resultado <- list(
  tabla = data.frame(momento = c("antes", "después", "cambio"),
                     media = c(mean(antes), mean(despues), mean(diferencia)),
                     mediana = c(median(antes), median(despues), median(diferencia)),
                     desviacion = c(sd(antes), sd(despues), sd(diferencia)),
                     filas = length(antes), stringsAsFactors = FALSE),
  cifra = c(filas_usadas = length(antes), diferencia_media = mean(diferencia),
            intervalo_min = intervalo[1],
            intervalo_max = intervalo[2], p_valor = p_valor,
            p_wilcoxon = p_wilcoxon,
            tamano_efecto_dz = dz))
""",
        ANTES=_columna_r(p, "columna_antes"),
        DESPUES=_columna_r(p, "columna_despues"),
    ),
    "una_muestra": lambda p, semilla: _cuerpo(
        """
valores <- .col_num($VALOR); valores <- valores[!is.na(valores)]
referencia <- $REFERENCIA  # la escribes tú, en tus unidades
contraste <- t.test(valores, mu = referencia)
wilcoxon <- suppressWarnings(wilcox.test(valores, mu = referencia))
resultado <- list(
  tabla = data.frame(filas = length(valores), media = mean(valores),
                     mediana = median(valores), desviacion = sd(valores),
                     referencia = referencia),
  cifra = c(filas_usadas = length(valores), media = mean(valores),
            diferencia = mean(valores) - referencia,
            intervalo_min = contraste$conf.int[1],
            intervalo_max = contraste$conf.int[2], p_valor = contraste$p.value,
            p_wilcoxon = wilcoxon$p.value))
""",
        VALOR=_columna_r(p, "columna_valor"),
        REFERENCIA=_numero_r(p, "referencia"),
    ),
    "tost": lambda p, semilla: _cuerpo(
        """
valores <- .col_num($VALOR); grupos <- .col_txt($GRUPO)
ok <- .completas(valores, grupos); valores <- valores[ok]; grupos <- grupos[ok]
niveles <- sort(unique(grupos)); a <- valores[grupos == niveles[1]]
b <- valores[grupos == niveles[2]]
margen <- $MARGEN  # diferencia que te da igual; sin margen no hay resultado
alfa <- $ALFA
contraste <- t.test(b, a, var.equal = FALSE)  # Welch
diferencia <- mean(b) - mean(a); error <- contraste$stderr
grados <- unname(contraste$parameter)
p_inferior <- pt((diferencia + margen) / error, grados, lower.tail = FALSE)
p_superior <- pt((diferencia - margen) / error, grados)
p_tost <- max(p_inferior, p_superior)
semi <- qt(1 - alfa, grados) * error  # intervalo 1-2*alfa, el de TOST
resultado <- list(
  tabla = data.frame(grupo = niveles, media = c(mean(a), mean(b)),
                     filas = c(length(a), length(b)), stringsAsFactors = FALSE),
  cifra = c(filas_usadas = length(valores), diferencia = diferencia, margen = margen,
            intervalo_min = diferencia - semi, intervalo_max = diferencia + semi,
            p_tost = p_tost, equivalente_1_si = as.numeric(p_tost < alfa)))
""",
        VALOR=_columna_r(p, "columna_valor"),
        GRUPO=_columna_r(p, "columna_grupo"),
        MARGEN=_numero_r(p, "margen"),
        ALFA=_numero_r(p, "alfa"),
    ),
    "ancova": lambda p, semilla: _cuerpo(
        """
y <- .col_num($VALOR); grupo <- .col_txt($GRUPO); covariable <- .col_num($COVARIABLE)
ok <- .completas(y, grupo, covariable)
marco <- data.frame(y = y[ok], grupo = factor(grupo[ok]), covariable = covariable[ok])
modelo <- lm(y ~ grupo + covariable, data = marco)  # con ajuste
sin_ajuste <- lm(y ~ grupo, data = marco)  # sin ajuste, para comparar
tabla_anova <- anova(modelo)
resultado <- list(
  tabla = .coef(modelo),
  cifra = c(filas_usadas = nrow(marco),
            p_grupo_ajustado = tabla_anova[["Pr(>F)"]][1],
            p_covariable = tabla_anova[["Pr(>F)"]][2],
            r2_con_ajuste = summary(modelo)$r.squared,
            r2_sin_ajuste = summary(sin_ajuste)$r.squared))
""",
        VALOR=_columna_r(p, "columna_valor"),
        GRUPO=_columna_r(p, "columna_grupo"),
        COVARIABLE=_columna_r(p, "columna_covariable"),
    ),
    "manova": lambda p, semilla: _cuerpo(
        """
nombres <- $RESPUESTAS; grupo <- .col_txt($GRUPO)
matriz <- sapply(nombres, function(nombre) .col_num(nombre))
ok <- complete.cases(matriz) & grupo != ""
matriz <- matriz[ok, , drop = FALSE]; grupo <- factor(grupo[ok])
modelo <- manova(matriz ~ grupo)
global <- summary(modelo, test = "Pillai")$stats
por_medida <- sapply(seq_len(ncol(matriz)), function(i)
  anova(lm(matriz[, i] ~ grupo))[["Pr(>F)"]][1])
resultado <- list(
  tabla = data.frame(medida = nombres, valor_p = por_medida,
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = nrow(matriz), grupos = nlevels(grupo),
            pillai = global[1, "Pillai"], p_global = global[1, "Pr(>F)"]))
""",
        RESPUESTAS=_columnas_r(p, "columnas_respuesta", 2),
        GRUPO=_columna_r(p, "columna_grupo"),
    ),
    "logistica": lambda p, semilla: _cuerpo(
        """
nombres_x <- $PREDICTORAS
marco <- .marco($RESPUESTA, nombres_x, y_numerica = FALSE)
marco$y <- as.integer(as.character(marco$y) == $EXITO)
modelo <- glm(y ~ ., data = marco, family = binomial())
tabla <- .coef(modelo)
tabla$razon_probabilidades <- exp(tabla$estimacion)  # odds ratio
tabla$intervalo_min <- exp(tabla$estimacion - qnorm(0.975) * tabla$error_estandar)
tabla$intervalo_max <- exp(tabla$estimacion + qnorm(0.975) * tabla$error_estandar)
# Con separación perfecta la razón no es finita: hueco declarado, no Inf.
for (columna_or in c("razon_probabilidades", "intervalo_min", "intervalo_max"))
  tabla[[columna_or]][!is.finite(tabla[[columna_or]])] <- NA
ajustados <- fitted(modelo); n1 <- sum(marco$y == 1); n0 <- sum(marco$y == 0)
auc <- (sum(rank(ajustados)[marco$y == 1]) - n1 * (n1 + 1) / 2) / (n1 * n0)
resultado <- list(
  tabla = tabla,
  cifra = c(filas_usadas = nrow(marco), proporcion_si = mean(marco$y),
            auc = auc,
            separacion_perfecta_1_si = as.numeric(
              any(ajustados < 1e-10 | ajustados > 1 - 1e-10))))
""",
        RESPUESTA=_columna_r(p, "columna_respuesta"),
        PREDICTORAS=_columnas_r(p, "columnas_predictoras"),
        EXITO=_exito_r(p, "valor_exito"),
    ),
    "poisson": lambda p, semilla: _cuerpo(
        """
nombres_x <- $PREDICTORAS; exposicion <- $EXPOSICION; metodo <- $METODO
nombres_todos <- if (nzchar(exposicion)) c(nombres_x, exposicion) else nombres_x
marco <- .marco($RESPUESTA, nombres_todos)
terminos <- paste0("x", seq_along(nombres_x))
if (nzchar(exposicion)) {
  terminos <- c(terminos, paste0("offset(log(x", length(nombres_todos), "))"))
}
formula_modelo <- as.formula(paste("y ~", paste(terminos, collapse = " + ")))
modelo <- glm(formula_modelo, data = marco, family = poisson())
dispersion <- sum(residuals(modelo, type = "pearson")^2) / df.residual(modelo)
uso_negativa <- metodo == "binomial_negativa" ||
  (metodo == "auto" && is.finite(dispersion) && dispersion > 1.5)
if (uso_negativa) {  # sobredispersión: binomial negativa, declarado
  modelo <- MASS::glm.nb(formula_modelo, data = marco)
}
tabla <- .coef(modelo)
tabla$razon_tasas <- exp(tabla$estimacion)
resultado <- list(
  tabla = tabla,
  cifra = c(filas_usadas = nrow(marco), dispersion_poisson = dispersion,
            binomial_negativa_1_si = as.numeric(uso_negativa),
            aic = AIC(modelo)))
""",
        RESPUESTA=_columna_r(p, "columna_respuesta"),
        PREDICTORAS=_columnas_r(p, "columnas_predictoras"),
        EXPOSICION=_r_texto(p.get("columna_exposicion") or ""),
        METODO=_texto_r(p, "metodo"),
    ),
    "moderacion": lambda p, semilla: _cuerpo(
        """
y <- .col_num($Y); x <- .col_num($X)
moderadora_cruda <- datos[[$MODERADORA]]
moderadora_num <- .numero(moderadora_cruda); moderadora_txt <- .texto(moderadora_cruda)
moderadora <- if (any(!is.na(moderadora_num)) &&
                   all(moderadora_txt == "" | !is.na(moderadora_num))) {
  moderadora_num
} else {
  factor(ifelse(moderadora_txt == "", NA, moderadora_txt))
}
ok <- .completas(y, x, moderadora)
marco <- data.frame(y = y[ok], x = x[ok], moderadora = moderadora[ok])
modelo <- lm(y ~ x * moderadora, data = marco)  # interacción: depende de…
tabla <- .coef(modelo)
fila_interaccion <- grep(":", tabla$termino)[1]
# El gráfico que manda: la relación por niveles de la moderadora.
# graphics::plot(marco$x, marco$y, col = marco$moderadora)
resultado <- list(
  tabla = tabla,
  cifra = c(filas_usadas = nrow(marco), r2 = summary(modelo)$r.squared,
            p_interaccion = tabla$valor_p[fila_interaccion]))
""",
        Y=_columna_r(p, "columna_y"),
        X=_columna_r(p, "columna_x"),
        MODERADORA=_columna_r(p, "columna_moderadora"),
    ),
    "random_forest": lambda p, semilla: _cuerpo(
        """
# Bosque aleatorio con rpart (paquete recomendado que viaja con R):
# cada árbol se entrena con una muestra con reemplazo y un subconjunto
# aleatorio de columnas; el voto/promedio de los árboles predice y el
# error fuera de bolsa (OOB) sale de las filas que cada árbol no vio.
nombres_x <- $PREDICTORAS; tarea <- $TAREA
marco <- .marco($RESPUESTA, nombres_x, y_numerica = tarea == "regresion")
if (tarea == "clasificacion") marco$y <- factor(as.character(marco$y))
indices <- sample(seq_len(nrow(marco)),
                  size = max(1, floor(nrow(marco) * (1 - $PROPORCION))))
entrena <- marco[indices, , drop = FALSE]; prueba <- marco[-indices, , drop = FALSE]
n_arboles <- $ARBOLES; n_x <- length(nombres_x)
mtry <- max(1, floor(if (tarea == "clasificacion") sqrt(n_x) else n_x / 3))
columnas_x <- paste0("x", seq_len(n_x))
importancia <- setNames(rep(0, n_x), columnas_x)
pred_prueba <- list(); pred_oob <- list(); filas_oob <- list()
for (arbol in seq_len(n_arboles)) {
  muestra <- sample(seq_len(nrow(entrena)), replace = TRUE)
  elegidas <- sort(sample(columnas_x, size = min(mtry, n_x)))
  formula_arbol <- as.formula(paste("y ~", paste(elegidas, collapse = " + ")))
  modelo <- rpart::rpart(formula_arbol, data = entrena[muestra, , drop = FALSE],
    method = if (tarea == "clasificacion") "class" else "anova",
    control = rpart::rpart.control(minsplit = 2, cp = 0, maxdepth = 30))
  if (!is.null(modelo$variable.importance)) {
    nombres_imp <- names(modelo$variable.importance)
    importancia[nombres_imp] <- importancia[nombres_imp] +
      as.numeric(modelo$variable.importance)
  }
  pred_prueba[[arbol]] <- if (tarea == "clasificacion") {
    as.character(predict(modelo, newdata = prueba, type = "class"))
  } else as.numeric(predict(modelo, newdata = prueba))
  fuera <- setdiff(seq_len(nrow(entrena)), unique(muestra))
  if (length(fuera)) {
    filas_oob[[arbol]] <- fuera
    pred_oob[[arbol]] <- if (tarea == "clasificacion") {
      as.character(predict(modelo, newdata = entrena[fuera, , drop = FALSE],
                           type = "class"))
    } else as.numeric(predict(modelo, newdata = entrena[fuera, , drop = FALSE]))
  }
}
votar <- function(predicciones, n) {
  matriz <- matrix(unlist(predicciones), nrow = n)
  if (tarea == "regresion") return(rowMeans(matriz))
  apply(matriz, 1, function(fila) names(sort(table(fila), decreasing = TRUE))[1])
}
predicho <- votar(pred_prueba, nrow(prueba))
# Error OOB: voto solo de los árboles que no vieron cada fila.
oob <- rep(NA, nrow(entrena))
for (fila in seq_len(nrow(entrena))) {
  votos <- c()
  for (arbol in seq_along(pred_oob))
    if (fila %in% filas_oob[[arbol]])
      votos <- c(votos, pred_oob[[arbol]][match(fila, filas_oob[[arbol]])])
  if (length(votos)) oob[fila] <- if (tarea == "regresion") {
    mean(as.numeric(votos))
  } else names(sort(table(votos), decreasing = TRUE))[1]
}
con_oob <- !is.na(oob)
error_oob <- if (tarea == "clasificacion") {
  mean(as.character(oob[con_oob]) != as.character(entrena$y[con_oob]))
} else mean((as.numeric(oob[con_oob]) - entrena$y[con_oob])^2)
resultado <- list(
  tabla = data.frame(
    columna = nombres_x,
    importancia = as.numeric(importancia[columnas_x]),
    stringsAsFactors = FALSE),
  cifra = c(filas_usadas = nrow(marco), filas_prueba = nrow(prueba),
            acierto_fuera_muestra = if (tarea == "clasificacion")
              mean(as.character(predicho) == as.character(prueba$y)) else NA,
            rmse_fuera_muestra = if (tarea == "regresion")
              sqrt(mean((predicho - prueba$y)^2)) else NA,
            error_oob = error_oob))
""",
        RESPUESTA=_columna_r(p, "columna_respuesta"),
        PREDICTORAS=_columnas_r(p, "columnas_predictoras"),
        TAREA=_texto_r(p, "tarea"),
        PROPORCION=_numero_r(p, "proporcion_prueba"),
        ARBOLES=_numero_r(p, "numero_arboles"),
        SEMILLA_CODIGO=str(semilla),
    ),
    "icc": lambda p, semilla: _cuerpo(
        """
nombres <- $MEDICIONES
matriz <- sapply(nombres, function(nombre) .col_num(nombre))
matriz <- matriz[complete.cases(matriz), , drop = FALSE]
n <- nrow(matriz); k <- ncol(matriz); media <- mean(matriz)
ss_casos <- k * sum((rowMeans(matriz) - media)^2)
ss_jueces <- n * sum((colMeans(matriz) - media)^2)
ss_total <- sum((matriz - media)^2); ss_error <- ss_total - ss_casos - ss_jueces
cm_casos <- ss_casos / (n - 1); cm_jueces <- ss_jueces / (k - 1)
cm_error <- ss_error / ((n - 1) * (k - 1))
icc_consistencia <- (cm_casos - cm_error) / (cm_casos + (k - 1) * cm_error)
icc_acuerdo <- (cm_casos - cm_error) /
  (cm_casos + (k - 1) * cm_error + k / n * (cm_jueces - cm_error))
icc <- if ($TIPO == "jueces_distintos") icc_acuerdo else icc_consistencia
resultado <- list(
  tabla = data.frame(fuente = c("casos", "jueces", "error"),
                     grados_libertad = c(n - 1, k - 1, (n - 1) * (k - 1)),
                     cuadrado_medio = c(cm_casos, cm_jueces, cm_error),
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = n, mediciones = k, icc = icc,
            icc_consistencia = icc_consistencia, icc_acuerdo = icc_acuerdo))
""",
        MEDICIONES=_columnas_r(p, "columnas_mediciones", 2),
        TIPO=_texto_r(p, "tipo_icc"),
    ),
    "bland_altman": lambda p, semilla: _cuerpo(
        """
a <- .col_num($A); b <- .col_num($B)
ok <- .completas(a, b); a <- a[ok]; b <- b[ok]
diferencia <- b - a; media <- (a + b) / 2
sesgo <- mean(diferencia); dispersion <- sd(diferencia)
limite_inferior <- sesgo - 1.96 * dispersion
limite_superior <- sesgo + 1.96 * dispersion
resultado <- list(
  tabla = data.frame(media_de_ambos = media, diferencia = diferencia),
  cifra = c(filas_usadas = length(a), sesgo_medio = sesgo,
            limite_inferior = limite_inferior, limite_superior = limite_superior,
            proporcion_dentro = mean(diferencia >= limite_inferior &
                                     diferencia <= limite_superior)))
""",
        A=_columna_r(p, "columna_metodo_a"),
        B=_columna_r(p, "columna_metodo_b"),
    ),
    "binomial": lambda p, semilla: _cuerpo(
        """
valores <- .col_txt($COLUMNA); valores <- valores[valores != ""]
n <- length(valores); exitos <- sum(valores == $EXITO)
proporcion_esperada <- $ESPERADA  # la escribes tú antes de ver el resultado
nivel <- $NIVEL
contraste <- binom.test(exitos, n, p = proporcion_esperada, conf.level = nivel)
resultado <- list(
  tabla = data.frame(filas = n, exitos = exitos, proporcion = exitos / n,
                     esperada = proporcion_esperada),
  cifra = c(filas_usadas = n, proporcion = exitos / n,
            intervalo_min = contraste$conf.int[1],
            intervalo_max = contraste$conf.int[2], p_valor = contraste$p.value))
""",
        COLUMNA=_columna_r(p, "columna"),
        EXITO=_exito_r(p, "valor_exito"),
        ESPERADA=_numero_r(p, "proporcion_esperada"),
        NIVEL=_numero_r(p, "nivel_confianza"),
    ),
    "ab": lambda p, semilla: _cuerpo(
        """
grupo <- .col_txt($GRUPO); resultado_col <- .col_txt($RESULTADO)
ok <- .completas(grupo, resultado_col)
grupo <- grupo[ok]; resultado_col <- resultado_col[ok]
niveles <- sort(unique(grupo))
exitos <- sapply(niveles, function(nivel) sum(grupo == nivel & resultado_col == $EXITO))
totales <- sapply(niveles, function(nivel) sum(grupo == nivel))
proporciones <- exitos / totales
fisher <- fisher.test(matrix(c(exitos, totales - exitos), nrow = 2))
if (sum(exitos) == 0 || sum(exitos) == sum(totales)) {
  # Nadie convierte o convierten todos en ambas versiones:
  # prop.test devuelve NaN; la diferencia es 0 y el intervalo sale
  # de Wilson por grupo (Newcombe), sin inventar un valor p.
  wilson <- function(x, n) {
    z <- qnorm(1 - (1 - $NIVEL) / 2); p <- x / n
    den <- 1 + z^2 / n
    centro <- (p + z^2 / (2 * n)) / den
    semi <- z * sqrt(p * (1 - p) / n + z^2 / (4 * n^2)) / den
    c(max(0, centro - semi), min(1, centro + semi))
  }
  ia <- wilson(exitos[1], totales[1]); ib <- wilson(exitos[2], totales[2])
  intervalo <- c(ib[1] - ia[2], ib[2] - ia[1]); p_valor <- 1
} else {
  contraste <- prop.test(exitos, totales, correct = FALSE, conf.level = $NIVEL)
  intervalo <- c(-contraste$conf.int[2], -contraste$conf.int[1])
  p_valor <- contraste$p.value
}
resultado <- list(
  tabla = data.frame(version = niveles, filas = totales, conversiones = exitos,
                     proporcion = proporciones, stringsAsFactors = FALSE),
  cifra = c(filas_usadas = length(grupo),
            diferencia = proporciones[2] - proporciones[1],
            intervalo_min = intervalo[1],
            intervalo_max = intervalo[2],
            p_valor = p_valor, p_fisher = fisher$p.value))
""",
        GRUPO=_columna_r(p, "columna_grupo"),
        RESULTADO=_columna_r(p, "columna_resultado"),
        EXITO=_exito_r(p, "valor_exito"),
        NIVEL=_numero_r(p, "nivel_confianza"),
    ),
    "mcnemar": lambda p, semilla: _cuerpo(
        """
antes <- .col_txt($ANTES); despues <- .col_txt($DESPUES)
ok <- .completas(antes, despues); antes <- antes[ok]; despues <- despues[ok]
antes_si <- antes == $EXITO; despues_si <- despues == $EXITO
cruce <- table(factor(antes_si, levels = c(FALSE, TRUE)),
               factor(despues_si, levels = c(FALSE, TRUE)))
discordantes <- cruce[1, 2] + cruce[2, 1]
# t(cruce): as.integer lee por columnas y la tabla se etiqueta por
# filas (antes, despues); sin transponer, los discordantes salían
# cruzados (no->sí contado como sí->no).
p_valor <- if (discordantes > 0) mcnemar.test(cruce, correct = FALSE)$p.value else 1
resultado <- list(
  tabla = data.frame(antes = c("no", "no", "sí", "sí"),
                     despues = c("no", "sí", "no", "sí"),
                     filas = as.integer(t(cruce)), stringsAsFactors = FALSE),
  cifra = c(filas_usadas = length(antes), proporcion_antes = mean(antes_si),
            proporcion_despues = mean(despues_si),
            cambio = mean(despues_si) - mean(antes_si),
            cambian = discordantes, p_valor = p_valor))
""",
        ANTES=_columna_r(p, "columna_antes"),
        DESPUES=_columna_r(p, "columna_despues"),
        EXITO=_exito_r(p, "valor_exito"),
    ),
    "intervalo_proporcion": lambda p, semilla: _cuerpo(
        """
valores <- .col_txt($COLUMNA); valores <- valores[valores != ""]
n <- length(valores); exitos <- sum(valores == $EXITO); nivel <- $NIVEL
contraste <- binom.test(exitos, n, conf.level = nivel)
resultado <- list(
  tabla = data.frame(filas = n, exitos = exitos, proporcion = exitos / n,
                     intervalo_min = contraste$conf.int[1],
                     intervalo_max = contraste$conf.int[2]),
  cifra = c(filas_usadas = n, proporcion = exitos / n,
            intervalo_min = contraste$conf.int[1],
            intervalo_max = contraste$conf.int[2]))
""",
        COLUMNA=_columna_r(p, "columna"),
        EXITO=_exito_r(p, "valor_exito"),
        NIVEL=_numero_r(p, "nivel_confianza"),
    ),
    "arima": lambda p, semilla: _cuerpo(
        """
valores <- .col_num($VALOR); tiempo <- $TIEMPO
if (nzchar(tiempo)) {
  textos_tiempo <- .col_txt(tiempo)
  # Tiempo numérico (año 2015..2026, mes 1..24, índice): es el caso
  # más común y no es una fecha; se ordena por el número tal cual.
  numeros_tiempo <- .numero(textos_tiempo)
  # as.Date con tryFormats explota (no da NA) si ningún valor encaja
  # —p. ej. un año «2015»—: se captura y queda NA para esos valores.
  fechas <- tryCatch(
    suppressWarnings(as.Date(textos_tiempo,
      tryFormats = c("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"))),
    error = function(error) rep(as.Date(NA), length(textos_tiempo)))
  # as.POSIXct con tryFormats explota (no da NA) ante una fecha sin
  # hora: se prueba formato a formato, que sí devuelve NA si no encaja.
  momentos <- rep(NA_real_, length(textos_tiempo))
  for (formato in c("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",
                    "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M",
                    "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M",
                    "%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M",
                    "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z")) {
    falta <- is.na(momentos)
    if (any(falta)) {
      momentos[falta] <- as.numeric(suppressWarnings(
        as.POSIXct(textos_tiempo[falta], tz = "UTC", format = formato)))
    }
  }
  # Con hora manda el momento (varias filas el mismo día se ordenan
  # por su hora); sin hora, la fecha. Si todo el tiempo es numérico,
  # manda el número (un año no se lee como fecha).
  clave_tiempo <- ifelse(!is.na(momentos), momentos / 86400, as.numeric(fechas))
  if (all(textos_tiempo == "" | !is.na(numeros_tiempo)) &&
      any(!is.na(numeros_tiempo))) {
    clave_tiempo <- numeros_tiempo
  }
  if (all(is.na(clave_tiempo))) {
    stop("La columna de tiempo no se lee ni como número (año, mes o ",
         "índice) ni como fecha: revisa esa columna o déjala vacía ",
         "para usar el orden de las filas.")
  }
  ok <- !is.na(valores) & !is.na(clave_tiempo)
  orden <- order(clave_tiempo[ok])
  valores <- valores[ok][orden]
} else {
  valores <- valores[!is.na(valores)]
}
periodo <- $PERIODO; pasos <- $PASOS
serie <- ts(valores, frequency = max(periodo, 1))
mejor <- NULL; mejor_aicc <- Inf; mejor_orden <- c(0, 0, 0)
for (pp in 0:2) for (dd in 0:1) for (qq in 0:2) {  # búsqueda acotada
  candidato <- tryCatch(
    arima(serie, order = c(pp, dd, qq),
          seasonal = if (periodo > 1) list(order = c(1, 0, 0), period = periodo)
                     else list(order = c(0, 0, 0), period = NA)),
    error = function(error) NULL)
  if (is.null(candidato)) next
  k <- length(coef(candidato)) + 1; n <- length(valores)
  aicc <- AIC(candidato) + if (n - k - 1 > 0) 2 * k * (k + 1) / (n - k - 1) else Inf
  if (aicc < mejor_aicc) {
    mejor <- candidato; mejor_aicc <- aicc; mejor_orden <- c(pp, dd, qq)
  }
}
prevision <- predict(mejor, n.ahead = pasos)
residuos <- residuals(mejor)
ljung <- tryCatch(Box.test(residuos, lag = min(10, length(residuos) - 1),
                           type = "Ljung-Box")$p.value,
                  error = function(error) NA)
resultado <- list(
  tabla = data.frame(paso = seq_len(pasos),
                     prevision = as.numeric(prevision$pred),
                     intervalo_min = as.numeric(prevision$pred - 1.96 * prevision$se),
                     intervalo_max = as.numeric(prevision$pred + 1.96 * prevision$se)),
  cifra = c(filas_usadas = length(valores), p = mejor_orden[1], d = mejor_orden[2],
            q = mejor_orden[3], aicc = mejor_aicc,
            desviacion_residuos = sd(residuos), p_ljung_box = ljung,
            prevision_1 = as.numeric(prevision$pred)[1]))
""",
        VALOR=_columna_r(p, "columna_valor"),
        TIEMPO=_r_texto(p.get("columna_tiempo") or ""),
        PERIODO=_numero_r(p, "periodo_estacional"),
        PASOS=_numero_r(p, "pasos_prevision"),
    ),
    "potencia": lambda p, semilla: _cuerpo(
        """
diseno <- $DISENO; efecto <- $EFECTO  # en tus unidades, lo pones tú
if (diseno == "proporciones") {
  p1 <- $BASE; p2 <- p1 + efecto
  calculo <- power.prop.test(p1 = p1, p2 = p2, sig.level = $ALFA,
                             power = $POTENCIA)
  n_por_grupo <- ceiling(calculo$n); n_total <- 2 * n_por_grupo
} else {
  tipo <- switch(diseno, dos_grupos = "two.sample", pareado = "paired",
                 una_muestra = "one.sample")
  calculo <- power.t.test(delta = efecto, sd = $DESVIACION, sig.level = $ALFA,
                          power = $POTENCIA, type = tipo)
  n_por_grupo <- ceiling(calculo$n)
  n_total <- if (diseno == "dos_grupos") 2 * n_por_grupo else n_por_grupo
}
resultado <- list(
  tabla = data.frame(diseno = diseno, efecto = efecto,
                     n_por_grupo = n_por_grupo, n_total = n_total,
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = nrow(datos), n_por_grupo = n_por_grupo,
            n_total = n_total, potencia = $POTENCIA, alfa = $ALFA))
""",
        DISENO=_texto_r(p, "diseno"),
        EFECTO=_numero_r(p, "efecto"),
        BASE=_numero_r(p, "proporcion_base"),
        ALFA=_numero_r(p, "alfa"),
        POTENCIA=_numero_r(p, "potencia_deseada"),
        DESVIACION=_numero_r(p, "desviacion"),
    ),
}


_GENERADORES.update(
    {
        "mixtos": lambda p, semilla: _cuerpo(
            """
# Modelo mixto con nlme (paquete recomendado que viaja con R):
# nivel propio de cada grupo (intercepto aleatorio), REML.
nombres_x <- $PREDICTORAS
marco <- .marco($RESPUESTA, nombres_x)
ok <- .filas_marco($RESPUESTA, nombres_x)
marco$g <- factor(.col_txt($GRUPO)[ok])  # nivel propio de cada grupo
terminos <- if (length(nombres_x)) paste0("x", seq_along(nombres_x)) else "1"
formula_modelo <- as.formula(paste("y ~", paste(terminos, collapse = " + ")))
modelo <- nlme::lme(formula_modelo, random = ~ 1 | g, data = marco,
                    method = "REML", na.action = na.omit)
coeficientes <- summary(modelo)$tTable
varianzas <- nlme::VarCorr(modelo)
varianza_grupo <- as.numeric(varianzas[1, "Variance"])
varianza_residual <- as.numeric(varianzas[2, "Variance"])
resultado <- list(
  tabla = data.frame(termino = rownames(coeficientes),
                     estimacion = coeficientes[, "Value"],
                     error_estandar = coeficientes[, "Std.Error"],
                     estadistico_t = coeficientes[, "t-value"],
                     valor_p = coeficientes[, "p-value"], row.names = NULL,
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = nrow(marco), grupos = nlevels(marco$g),
            varianza_grupo = varianza_grupo,
            varianza_residual = varianza_residual,
            proporcion_varianza_grupo = varianza_grupo /
              (varianza_grupo + varianza_residual),
            singular_1_si = as.numeric(varianza_grupo /
              (varianza_grupo + varianza_residual) < 1e-6)))
""",
            RESPUESTA=_columna_r(p, "columna_respuesta"),
            PREDICTORAS=_columnas_r(p, "columnas_predictoras", 0)
            if p.get("columnas_predictoras")
            else "character(0)",
            GRUPO=_columna_r(p, "columna_grupo"),
        ),
        "mediacion": lambda p, semilla: _cuerpo(
            """
x <- .col_num($X); m <- .col_num($M); y <- .col_num($Y)
ok <- .completas(x, m, y)
marco <- data.frame(x = x[ok], m = m[ok], y = y[ok])
camino_a <- coef(lm(m ~ x, data = marco))["x"]
modelo_y <- lm(y ~ x + m, data = marco)
camino_b <- coef(modelo_y)["m"]; directo <- coef(modelo_y)["x"]
total <- coef(lm(y ~ x, data = marco))["x"]
indirecto <- unname(camino_a * camino_b)
remuestreo <- boot::boot(marco, statistic = function(d, i) {
  dd <- d[i, ]
  unname(coef(lm(m ~ x, data = dd))["x"] * coef(lm(y ~ x + m, data = dd))["m"])
}, R = $REPETICIONES)
intervalo <- tryCatch(boot::boot.ci(remuestreo, type = "perc")$percent[4:5],
                      error = function(error) c(NA, NA))
resultado <- list(
  tabla = data.frame(efecto = c("indirecto (pasa por M)", "directo", "total"),
                     estimacion = c(indirecto, unname(directo), unname(total)),
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = nrow(marco), efecto_indirecto = indirecto,
            intervalo_min = intervalo[1], intervalo_max = intervalo[2],
            efecto_directo = unname(directo), efecto_total = unname(total),
            proporcion_mediada = indirecto / unname(total)))
""",
            X=_columna_r(p, "columna_x"),
            M=_columna_r(p, "columna_mediadora"),
            Y=_columna_r(p, "columna_y"),
            REPETICIONES=_numero_r(p, "repeticiones"),
        ),
        "clustering": lambda p, semilla: _cuerpo(
            """
nombres <- $COLUMNAS; k <- $K; metodo <- $METODO
matriz <- sapply(nombres, function(nombre) .col_num(nombre))
filas <- which(complete.cases(matriz)); matriz <- matriz[filas, , drop = FALSE]
escalada <- scale(matriz)  # unidades comparables antes de agrupar
if (metodo == "pam") {
  modelo <- cluster::pam(escalada, k = k); segmento <- modelo$clustering
  varianza_explicada <- NA
} else {
  modelo <- kmeans(escalada, centers = k, nstart = 25)
  segmento <- modelo$cluster
  varianza_explicada <- modelo$betweenss / modelo$totss
}
silueta <- cluster::silhouette(segmento, dist(escalada))
resultado <- list(
  tabla = data.frame(fila = filas, segmento = paste("Segmento", segmento),
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = length(filas), segmentos = k,
            silueta_media = mean(silueta[, "sil_width"]),
            varianza_explicada = varianza_explicada))
""",
            COLUMNAS=_columnas_r(p, "columnas", 2),
            K=_numero_r(p, "numero_segmentos"),
            METODO=_texto_r(p, "metodo"),
        ),
        "arbol_decision": lambda p, semilla: _cuerpo(
            """
nombres_x <- $PREDICTORAS; tarea <- $TAREA
marco <- .marco($RESPUESTA, nombres_x, y_numerica = tarea == "regresion")
if (tarea == "clasificacion") marco$y <- factor(as.character(marco$y))
indices <- sample(seq_len(nrow(marco)),
                  size = max(1, floor(nrow(marco) * (1 - $PROPORCION))))
entrena <- marco[indices, , drop = FALSE]; prueba <- marco[-indices, , drop = FALSE]
minsplit_real <- max(2, min(10, floor(nrow(entrena) / 2)))
modelo <- rpart::rpart(y ~ ., data = entrena,
                       method = if (tarea == "clasificacion") "class" else "anova",
                       control = rpart::rpart.control(
                         minsplit = minsplit_real,
                         minbucket = max(1, floor(minsplit_real / 2)),
                         cp = 0.001, xval = min(10, nrow(entrena))))
tabla_cp <- as.data.frame(modelo$cptable)
cp_optimo <- tabla_cp$CP[which.min(tabla_cp$xerror)]  # poda por validación cruzada
podado <- rpart::prune(modelo, cp = cp_optimo)
predicho <- predict(podado, newdata = prueba,
                    type = if (tarea == "clasificacion") "class" else "vector")
resultado <- list(
  tabla = data.frame(cp = tabla_cp$CP, divisiones = tabla_cp$nsplit,
                     error_relativo = tabla_cp$"rel error",
                     error_validacion = tabla_cp$xerror),
  cifra = c(filas_usadas = nrow(marco), filas_prueba = nrow(prueba),
            cp_optimo = cp_optimo,
            divisiones = max(tabla_cp$nsplit),
            divisiones_podado = sum(podado$frame$var != "<leaf>"),
            acierto_fuera_muestra = if (tarea == "clasificacion")
              mean(as.character(predicho) == as.character(prueba$y)) else NA,
            rmse_fuera_muestra = if (tarea == "regresion")
              sqrt(mean((predicho - prueba$y)^2)) else NA))
""",
            RESPUESTA=_columna_r(p, "columna_respuesta"),
            PREDICTORAS=_columnas_r(p, "columnas_predictoras"),
            TAREA=_texto_r(p, "tarea"),
            PROPORCION=_numero_r(p, "proporcion_prueba"),
        ),
        "pca": lambda p, semilla: _cuerpo(
            """
nombres <- $COLUMNAS
matriz <- sapply(nombres, function(nombre) .col_num(nombre))
matriz <- matriz[complete.cases(matriz), , drop = FALSE]
modelo <- prcomp(matriz, center = TRUE, scale. = $ESCALAR)
varianza <- modelo$sdev^2 / sum(modelo$sdev^2)
acumulada <- cumsum(varianza)
cargas <- modelo$rotation
resultado <- list(
  tabla = data.frame(
    componente = rep(colnames(cargas), each = nrow(cargas)),
    columna = rep(rownames(cargas), times = ncol(cargas)),
    carga = as.numeric(cargas),
    varianza_explicada = rep(varianza, each = nrow(cargas)),
    stringsAsFactors = FALSE),
  cifra = c(filas_usadas = nrow(matriz), columnas = length(nombres),
            varianza_pc1 = varianza[1],
            componentes_para_80 = which(acumulada >= 0.8)[1]))
""",
            COLUMNAS=_columnas_r(p, "columnas", 2),
            ESCALAR="TRUE" if p.get("escalar") == "si" else "FALSE",
        ),
        "mide_bien": lambda p, semilla: _cuerpo(
            """
nombres <- $ITEMS
matriz <- sapply(nombres, function(nombre) .col_num(nombre))
matriz <- matriz[complete.cases(matriz), , drop = FALSE]
alfa_de <- function(m) {
  k <- ncol(m)
  if (k < 2) return(NA)
  k / (k - 1) * (1 - sum(apply(m, 2, var)) / var(rowSums(m)))
}
alfa <- alfa_de(matriz)
total <- rowSums(matriz)
resultado <- list(
  tabla = data.frame(
    pregunta = nombres, media = colMeans(matriz),
    desviacion = apply(matriz, 2, sd),
    correlacion_con_el_resto = sapply(seq_along(nombres), function(i)
      cor(matriz[, i], total - matriz[, i])),
    alfa_si_se_quita = sapply(seq_along(nombres), function(i)
      alfa_de(matriz[, -i, drop = FALSE])),
    stringsAsFactors = FALSE),
  cifra = c(filas_usadas = nrow(matriz), preguntas = length(nombres), alfa = alfa))
""",
            ITEMS=_columnas_r(p, "columnas_items", 2),
        ),
        "supervivencia": lambda p, semilla: _cuerpo(
            """
tiempo <- .col_num($TIEMPO); evento <- .col_txt($EVENTO)
grupo <- $GRUPO; nombres_x <- $PREDICTORAS
grupo_valores <- if (nzchar(grupo)) .col_txt(grupo) else rep("todas", length(tiempo))
ok <- .completas(tiempo, evento, grupo_valores)
tiempo <- tiempo[ok]; evento_si <- as.integer(evento[ok] == $EXITO)
grupo_valores <- grupo_valores[ok]
objeto <- survival::Surv(tiempo, evento_si)
ajuste <- survival::survfit(objeto ~ grupo_valores)
niveles <- sort(unique(grupo_valores))
medianas <- sapply(niveles, function(nivel) {
  sub <- grupo_valores == nivel
  resumen <- summary(survival::survfit(survival::Surv(tiempo[sub], evento_si[sub]) ~ 1))$table
  c(mediana = unname(resumen["median"]),
    intervalo_min = unname(resumen["0.95LCL"]),
    intervalo_max = unname(resumen["0.95UCL"]))
})
tabla <- data.frame(grupo = niveles, mediana = medianas["mediana", ],
                    intervalo_min = medianas["intervalo_min", ],
                    intervalo_max = medianas["intervalo_max", ],
                    filas = as.integer(table(grupo_valores)),
                    stringsAsFactors = FALSE)
p_logrank <- NA; concordancia <- NA
if (length(niveles) > 1) {
  p_logrank <- 1 - pchisq(survival::survdiff(objeto ~ grupo_valores)$chisq,
                          length(niveles) - 1)
}
if (length(nombres_x) > 0) {  # Cox: qué explica el riesgo
  marco <- .marco($TIEMPO, nombres_x)
  marco$tiempo <- marco$y
  marco$evento <- as.integer(.col_txt($EVENTO)[.filas_marco($TIEMPO, nombres_x)] == $EXITO)
  marco$y <- NULL
  formula_cox <- as.formula(paste("survival::Surv(tiempo, evento) ~",
                                  paste0("x", seq_along(nombres_x), collapse = " + ")))
  modelo_cox <- survival::coxph(formula_cox, data = marco)
  tabla <- .coef(modelo_cox)
  tabla$razon_riesgo <- exp(tabla$estimacion)
  concordancia <- summary(modelo_cox)$concordance[1]
}
resultado <- list(
  tabla = tabla,
  cifra = c(filas_usadas = length(tiempo), sucesos = sum(evento_si),
            siguen_activos = sum(evento_si == 0), p_logrank = p_logrank,
            concordancia_cox = concordancia))
""",
            TIEMPO=_columna_r(p, "columna_tiempo"),
            EVENTO=_columna_r(p, "columna_evento"),
            EXITO=_exito_r(p, "valor_evento"),
            GRUPO=_r_texto(p.get("columna_grupo") or ""),
            PREDICTORAS=_columnas_r(p, "columnas_predictoras", 0)
            if p.get("columnas_predictoras")
            else "character(0)",
        ),
        "control_proceso": lambda p, semilla: _cuerpo(
            """
valores <- .col_num($VALOR); valores <- valores[!is.na(valores)]
m <- $SUBGRUPO
a2 <- c(1.880, 1.023, 0.729, 0.577, 0.483, 0.419, 0.373, 0.337, 0.308)
d2 <- c(1.128, 1.693, 2.059, 2.326, 2.534, 2.704, 2.847, 2.970, 3.078)
if (m > 1) {
  grupos <- floor(length(valores) / m)
  matriz <- matrix(valores[seq_len(grupos * m)], nrow = grupos, byrow = TRUE)
  puntos <- rowMeans(matriz); rangos <- apply(matriz, 1, function(f) max(f) - min(f))
  centro <- mean(puntos); sigma <- mean(rangos) / d2[m - 1]
  limite_superior_control <- centro + a2[m - 1] * mean(rangos)
  limite_inferior_control <- centro - a2[m - 1] * mean(rangos)
} else {
  puntos <- valores; centro <- mean(puntos)
  sigma <- mean(abs(diff(puntos))) / 1.128
  limite_superior_control <- centro + 3 * sigma
  limite_inferior_control <- centro - 3 * sigma
}
tolerancia_inferior <- $TOL_INF; tolerancia_superior <- $TOL_SUP
cp <- NA; cpk <- NA
if (is.finite(tolerancia_inferior) && is.finite(tolerancia_superior) && sigma > 0) {
  cp <- (tolerancia_superior - tolerancia_inferior) / (6 * sigma)
  cpk <- min(tolerancia_superior - centro, centro - tolerancia_inferior) / (3 * sigma)
}
resultado <- list(
  tabla = data.frame(punto = seq_along(puntos), valor = puntos, centro = centro,
                     limite_inferior_control = limite_inferior_control,
                     limite_superior_control = limite_superior_control,
                     fuera_de_control = as.integer(
                       puntos < limite_inferior_control |
                       puntos > limite_superior_control)),
  cifra = c(filas_usadas = length(valores), centro = centro, sigma = sigma,
            limite_inferior_control = limite_inferior_control,
            limite_superior_control = limite_superior_control,
            fuera_de_control = sum(puntos < limite_inferior_control |
                                   puntos > limite_superior_control),
            cp = cp, cpk = cpk))
""",
            VALOR=_columna_r(p, "columna_valor"),
            SUBGRUPO=_numero_r(p, "tamano_subgrupo"),
            TOL_INF=_numero_r(p, "limite_inferior"),
            TOL_SUP=_numero_r(p, "limite_superior"),
        ),
        "benford": lambda p, semilla: _cuerpo(
            """
valores <- .col_num($VALOR)
valores <- valores[!is.na(valores) & valores > 0]
digito <- pmin(9, floor(valores / 10^floor(log10(valores))))
observados <- as.integer(table(factor(digito, levels = 1:9)))
esperada <- log10(1 + 1 / (1:9)); esperados <- esperada * length(valores)
chi <- sum((observados - esperados)^2 / esperados)
resultado <- list(
  tabla = data.frame(digito = 1:9, observados = observados,
                     proporcion = observados / length(valores),
                     esperada = esperada),
  cifra = c(filas_usadas = length(valores), chi_cuadrado = chi,
            p_valor = pchisq(chi, df = 8, lower.tail = FALSE),
            desviacion_media = mean(abs(observados / length(valores) - esperada))))
""",
            VALOR=_columna_r(p, "columna_valor"),
        ),
        "muestra_auditoria": lambda p, semilla: _cuerpo(
            """
poblacion <- $POBLACION
if (!is.finite(poblacion)) poblacion <- nrow(datos)
error_tolerable <- $TOLERABLE; riesgo <- $RIESGO
errores <- $ERRORES; muestra_revisada <- $MUESTRA
# Aproximación binomial (conservadora): límite superior del error con
# «errores» hallados en n revisados, al riesgo declarado.
limite_superior <- function(n, errores) {
  ifelse(n <= errores, 1, qbeta(1 - riesgo, errores + 1, n - errores))
}
candidatas <- seq_len(min(poblacion, 100000))
cumplen <- candidatas[limite_superior(candidatas, errores) <= error_tolerable]
muestra_necesaria <- if (length(cumplen)) cumplen[1] else poblacion
muestra_conclusion <- if (is.finite(muestra_revisada)) {
  muestra_revisada
} else {
  muestra_necesaria
}
limite <- limite_superior(muestra_conclusion, errores)
resultado <- list(
  tabla = data.frame(
    concepto = c("población", "muestra necesaria", "errores encontrados",
                 "límite superior de error"),
    valor = c(poblacion, muestra_necesaria, errores, limite),
    stringsAsFactors = FALSE),
  cifra = c(filas_usadas = nrow(datos), poblacion = poblacion,
            muestra_necesaria = muestra_necesaria,
            limite_superior_error = limite,
            dentro_de_tolerancia_1_si = as.numeric(limite <= error_tolerable)))
""",
            POBLACION=_numero_r(p, "poblacion"),
            TOLERABLE=_numero_r(p, "error_tolerable"),
            RIESGO=_numero_r(p, "riesgo"),
            ERRORES=_numero_r(p, "errores_encontrados"),
            MUESTRA=_numero_r(p, "tamano_muestra"),
        ),
        "meta_analisis": lambda p, semilla: _cuerpo(
            """
# Meta-análisis en R base: efecto común ponderado por 1/(se^2+tau2).
# FE supone tau2=0; DL estima tau2 por momentos (DerSimonian-Laird);
# REML maximiza la verosimilitud restringida con optimize().
efecto <- .col_num($EFECTO); error_estandar <- .col_num($ERROR)
estudio <- $ESTUDIO
nombres <- if (nzchar(estudio)) .col_txt(estudio) else paste("Estudio", seq_along(efecto))
ok <- .completas(efecto, error_estandar, nombres)
efecto <- efecto[ok]; error_estandar <- error_estandar[ok]; nombres <- nombres[ok]
k <- length(efecto); varianza <- error_estandar^2; metodo <- $METODO
pesos_fe <- 1 / varianza
media_fe <- sum(pesos_fe * efecto) / sum(pesos_fe)
Q <- sum(pesos_fe * (efecto - media_fe)^2)
tau2 <- 0
if (metodo == "DL") {
  C <- sum(pesos_fe) - sum(pesos_fe^2) / sum(pesos_fe)
  tau2 <- max(0, (Q - (k - 1)) / C)
} else if (metodo == "REML") {
  neg_reml <- function(t2) {
    w <- 1 / (varianza + t2); media <- sum(w * efecto) / sum(w)
    0.5 * (sum(log(varianza + t2)) + log(sum(w)) +
           sum(w * (efecto - media)^2))
  }
  tope <- max(1, 10 * (var(efecto) + mean(varianza)))
  optimo <- optimize(neg_reml, interval = c(0, tope))
  tau2 <- if (neg_reml(0) <= optimo$objective) 0 else optimo$minimum
}
pesos <- 1 / (varianza + tau2)
estimacion <- sum(pesos * efecto) / sum(pesos)
error_comun <- sqrt(1 / sum(pesos))
z <- estimacion / error_comun
i2 <- if (Q > 0) max(0, 100 * (Q - (k - 1)) / Q) else 0
resultado <- list(
  tabla = data.frame(estudio = nombres, efecto = efecto,
                     error_estandar = error_estandar,
                     peso = 100 * pesos / sum(pesos),
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = k,
            estimacion_comun = estimacion,
            intervalo_min = estimacion - 1.96 * error_comun,
            intervalo_max = estimacion + 1.96 * error_comun,
            p_valor = 2 * pnorm(-abs(z)), tau2 = tau2, i2 = i2,
            p_heterogeneidad = pchisq(Q, df = k - 1, lower.tail = FALSE)))
""",
            EFECTO=_columna_r(p, "columna_efecto"),
            ERROR=_columna_r(p, "columna_error_estandar"),
            ESTUDIO=_r_texto(p.get("columna_estudio") or ""),
            METODO=_texto_r(p, "metodo"),
        ),
        "red_relaciones": lambda p, semilla: _cuerpo(
            """
# Red de relaciones en R base: matriz de adyacencia, grado,
# intermediación (Brandes), densidad y componentes por búsqueda.
origen <- .col_txt($ORIGEN); destino <- .col_txt($DESTINO)
peso_columna <- $PESO
peso <- if (nzchar(peso_columna)) .col_num(peso_columna) else rep(1, length(origen))
ok <- .completas(origen, destino, peso)
aristas <- aggregate(peso[ok],
                     by = list(origen = origen[ok], destino = destino[ok]),
                     FUN = sum)
names(aristas)[3] <- "peso"
dirigido <- $DIRIGIDO
nodos <- sort(unique(c(aristas$origen, aristas$destino)))
n <- length(nodos)
adyacencia <- matrix(0, n, n, dimnames = list(nodos, nodos))
for (i in seq_len(nrow(aristas))) {
  adyacencia[aristas$origen[i], aristas$destino[i]] <-
    adyacencia[aristas$origen[i], aristas$destino[i]] + aristas$peso[i]
  if (!dirigido)
    adyacencia[aristas$destino[i], aristas$origen[i]] <-
      adyacencia[aristas$destino[i], aristas$origen[i]] + aristas$peso[i]
}
grado <- rowSums(adyacencia != 0) + colSums(adyacencia != 0) -
  ifelse(diag(adyacencia) != 0, 1, 0)
# Brandes sin pesos: caminos más cortos por BFS desde cada nodo.
intermediacion <- setNames(rep(0, n), nodos)
vecinos_de <- function(v) setdiff(which(adyacencia[v, ] != 0), v)
for (fuente in seq_len(n)) {
  pila <- c(); predecesores <- vector("list", n)
  sigma <- rep(0, n); sigma[fuente] <- 1
  distancia <- rep(-1, n); distancia[fuente] <- 0
  cola <- fuente
  while (length(cola)) {
    v <- cola[1]; cola <- cola[-1]; pila <- c(pila, v)
    for (w in vecinos_de(v)) {
      if (distancia[w] < 0) { distancia[w] <- distancia[v] + 1; cola <- c(cola, w) }
      if (distancia[w] == distancia[v] + 1) {
        sigma[w] <- sigma[w] + sigma[v]
        predecesores[[w]] <- c(predecesores[[w]], v)
      }
    }
  }
  delta <- rep(0, n)
  for (w in rev(pila)) {
    for (v in predecesores[[w]])
      delta[v] <- delta[v] + (sigma[v] / sigma[w]) * (1 + delta[w])
    if (w != fuente) intermediacion[w] <- intermediacion[w] + delta[w]
  }
}
if (!dirigido) intermediacion <- intermediacion / 2
# Componentes (sin dirección para contarlas).
vistos <- rep(FALSE, n); componentes <- 0
for (v in seq_len(n)) if (!vistos[v]) {
  componentes <- componentes + 1; cola <- v; vistos[v] <- TRUE
  while (length(cola)) {
    actual <- cola[1]; cola <- cola[-1]
    enlazados <- which(adyacencia[actual, ] != 0 | adyacencia[, actual] != 0)
    nuevos <- enlazados[!vistos[enlazados]]
    vistos[nuevos] <- TRUE; cola <- c(cola, nuevos)
  }
}
autobucles <- sum(diag(adyacencia) != 0)
sin_diagonal <- adyacencia; diag(sin_diagonal) <- 0
relaciones <- sum(sin_diagonal != 0)
if (!dirigido) relaciones <- relaciones / 2
densidad <- if (n > 1) relaciones / (if (dirigido) n * (n - 1) else n * (n - 1) / 2) else 0
resultado <- list(
  tabla = data.frame(nodo = nodos, grado = as.numeric(grado),
                     intermediacion = as.numeric(intermediacion),
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = sum(ok), nodos = n,
            relaciones = relaciones, densidad = densidad,
            autobucles = autobucles,
            componentes = componentes))
""",
            ORIGEN=_columna_r(p, "columna_origen"),
            DESTINO=_columna_r(p, "columna_destino"),
            PESO=_r_texto(p.get("columna_peso") or ""),
            DIRIGIDO="TRUE" if p.get("dirigido") == "si" else "FALSE",
        ),
        "factorial": lambda p, semilla: _cuerpo(
            """
# Comodín declarado: la rotación y el número de factores son tu
# decisión experta. Ejemplo comentado para «Mi código R»:
#   items <- datos[, $ITEMS]
#   ajuste <- psych::fa(items, nfactors = 2, rotate = "oblimin")
#   ajuste$loadings; ajuste$communalities
resultado <- list(
  tabla = data.frame(concepto = "comodín: análisis factorial",
                     detalle = "edita este código en «Mi código R»",
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = nrow(datos)))
""",
            ITEMS=_columnas_r(p, "columnas_items", 3),
        ),
        "bayes": lambda p, semilla: _cuerpo(
            """
# Comodín declarado: la distribución previa (prior) es tu decisión.
# Ejemplo comentado para «Mi código R»:
#   a <- datos[[$VALOR]][datos[[$GRUPO]] == "A"]
#   b <- datos[[$VALOR]][datos[[$GRUPO]] == "B"]
#   BayesFactor::ttestBF(b, a, rscale = 0.707)
resultado <- list(
  tabla = data.frame(concepto = "comodín: factor de Bayes",
                     detalle = "edita este código en «Mi código R»",
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = nrow(datos)))
""",
            VALOR=_columna_r(p, "columna_valor"),
            GRUPO=_columna_r(p, "columna_grupo"),
        ),
        "mapa": lambda p, semilla: _cuerpo(
            """
# Comodín declarado: falta cartografía con licencia para tus zonas.
# Agregar por zona sí se cubre con «Agrupar y resumir». Con una
# fuente geográfica tuya, el ejemplo sería:
#   zonas <- sf::st_read("tus-zonas.geojson")
#   leaflet::leaflet(zonas) |> leaflet::addPolygons()
resultado <- list(
  tabla = data.frame(concepto = "comodín: mapa por zona",
                     detalle = "sin fuente geográfica no se promete mapa",
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = nrow(datos)))
""",
        ),
    }
)


def _hueco(entrada: dict) -> str:
    return entrada["id"].removeprefix("variante_").removeprefix("comodin_")


def codigo_r_fase2(
    tipo: str, parametros: dict | None = None, semilla: int = SEMILLA_DEFECTO_FASE2
) -> str:
    """Código R visible de una pieza, variante o comodín fase 2.

    Args:
        tipo: id del catálogo (``"variante_anova"``) o hueco sin
            prefijo (``"anova"``).
        parametros: valores de los ``campos`` de la entrada; lo que
            falte lleva el defecto declarado o marcador comentado.
        semilla: semilla visible para lo aleatorio.

    Returns:
        Guion R ``datos`` -> ``resultado`` list(tabla, cifra). En
        tanda 3 usa ``paquete::`` aunque la pieza aún no esté
        disponible hasta fijar versión y huella del binario CRAN.

    Raises:
        TypeError: si tipo, parámetros o semilla no tienen el tipo debido.
        ValueError: si el tipo no existe o un parámetro no vale.
    """
    entrada = entrada_fase2(tipo)
    semilla = _validar_semilla(semilla)
    resueltos = _resolver_parametros(entrada, parametros, estricto=False)
    avisos = "\n".join(f"# Aviso: {aviso}" for aviso in entrada["avisos_interpretacion"])
    cabecera = _PRELUDIO_R.safe_substitute(
        TITULO=entrada["titulo"],
        DESCRIPCION=entrada["descripcion"],
        PAQUETE=entrada["paquete"],
        ORIGEN={
            "base": "R base",
            "recomendado": "viaja con R",
            "cran_cerrado": "CRAN, binario fijado pendiente",
            "comodin_cran": "comodín, caso muy específico",
        }[entrada["origen_paquete"]],
        AVISOS=avisos,
        SEMILLA=semilla,
        NUMERO=CODIGO_R_NUMERO,
    )
    cuerpo = _GENERADORES[_hueco(entrada)](resueltos, semilla)
    return cabecera + cuerpo + _CIERRE_R


# -- Validación contra la tabla y cuentas ----------------------------------


def _etiqueta(valor: Any) -> str:
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, float) and valor == int(valor):
        return str(int(valor))
    # Misma canonicalización sí/no que el .texto del R generado.
    return _canon_si_no(str(valor))


def _columnas_elegidas(entrada: dict, parametros: dict) -> list[tuple[dict, str]]:
    elegidas = []
    for campo in entrada["campos"]:
        valor = parametros.get(campo["clave"])
        if campo["tipo"] == "columna" and valor:
            elegidas.append((campo, valor))
        elif campo["tipo"] == "columnas":
            elegidas.extend((campo, nombre) for nombre in valor or [])
    return elegidas


def _validar_tabla(
    tabla: Tabla, entrada: dict, parametros: dict
) -> tuple[int, int, list[dict], tuple[str, ...]]:
    """Valida columnas/tipos y reconcilia filas.

    Returns:
        ``(filas_usadas, ausentes, filas_completas, avisos)``: completa es la
        fila con valor en todas las columnas elegidas (en Benford,
        además importe positivo, que es lo que el método usa).

    Raises:
        ValueError: en llano si falta una columna, un valor no encaja
            con el rol pedido o las cuentas no dan para el método.
    """
    elegidas = _columnas_elegidas(entrada, parametros)
    for campo, nombre in elegidas:
        columna = tabla.columna(nombre)
        if columna is None:
            disponibles = ", ".join(f"«{c.nombre}»" for c in tabla.columnas) or "ninguna"
            raise ValueError(
                f"La columna «{nombre}» no está en la tabla que llega a "
                f"«{entrada['titulo']}» (llegan: {disponibles}). Elige otra columna."
            )
        if campo["rol"] in ("numerica", "conteo"):
            if columna.tipo in ("fecha", "fecha_hora", "hora", "email", "url", "si_no"):
                raise ValueError(
                    f"«{campo['etiqueta']}» necesita una columna de cantidades y "
                    f"«{nombre}» es de tipo {columna.tipo}."
                )
            malos = 0
            for fila in tabla.filas:
                valor = fila.get(nombre)
                if es_vacio(valor):
                    continue
                if isinstance(valor, bool):
                    malos += 1
                    continue
                try:
                    numero = _num_de(valor, columna.tipo)
                except (TypeError, ValueError):
                    malos += 1
                    continue
                if campo["rol"] == "conteo" and (numero < 0 or numero != int(numero)):
                    malos += 1
            if malos:
                esperado = "conteos enteros desde 0" if campo["rol"] == "conteo" else "números"
                raise ValueError(
                    f"La columna «{nombre}» tiene {malos} valor(es) que no son "
                    f"{esperado}: no se calcula un contraste obviándolos."
                )
    nombres = [nombre for _campo, nombre in elegidas]
    completas = [
        fila for fila in tabla.filas if all(not es_vacio(fila.get(nombre)) for nombre in nombres)
    ]
    avisos: list[str] = []
    hueco = _hueco(entrada)
    if hueco == "benford":
        nombre = parametros["columna_valor"]
        tipo_benford = tabla.columna(nombre).tipo if tabla.columna(nombre) else "numero"
        no_positivos = sum(1 for fila in completas if _num_de(fila[nombre], tipo_benford) <= 0)
        vacios = len(tabla.filas) - len(completas)
        completas = [fila for fila in completas if _num_de(fila[nombre], tipo_benford) > 0]
        if no_positivos or vacios:
            partes = []
            if no_positivos:
                partes.append(
                    f"{no_positivos} con importe cero o negativo (no positivo: "
                    "Benford solo usa importes positivos)"
                )
            if vacios:
                partes.append(f"{vacios} con el importe vacío")
            avisos.append(
                f"De {len(tabla.filas)} filas se usan {len(completas)}: "
                + " y ".join(partes)
                + " quedan fuera."
            )
    if hueco == "arima" and parametros.get("columna_tiempo"):
        avisos.extend(_avisos_huecos_arima(completas, parametros["columna_tiempo"]))
    if hueco == "red_relaciones":
        origen, destino = parametros["columna_origen"], parametros["columna_destino"]
        autobucles = sum(
            1 for fila in completas if _etiqueta(fila[origen]) == _etiqueta(fila[destino])
        )
        if autobucles:
            avisos.append(
                f"Hay {autobucles} "
                + (
                    "relación de un nodo consigo mismo (autobucle)"
                    if autobucles == 1
                    else "relaciones de un nodo consigo mismo (autobucles)"
                )
                + ": "
                "cuentan en la cifra «autobucles» y no en la densidad, que "
                "mide relaciones entre nodos distintos."
            )
    _validar_cuentas(
        entrada,
        parametros,
        completas,
        len(tabla.filas),
        {c.nombre: c.tipo for c in tabla.columnas},
    )
    return len(completas), len(tabla.filas) - len(completas), completas, tuple(avisos)


def _tipo_numerico_fase2(tipo: str | None) -> str:
    return tipo if tipo in ("entero", "numero", "porcentaje", "duracion") else "numero"


def _num_de(valor: Any, tipo: str | None) -> float:
    return float(convertir(valor, _tipo_numerico_fase2(tipo)))  # type: ignore[arg-type]


def _nums(filas: list[dict], nombre: str, tipo: str | None = None) -> list[float]:
    return [_num_de(fila[nombre], tipo) for fila in filas]


def _txts(filas: list[dict], nombre: str) -> list[str]:
    return [_etiqueta(fila[nombre]) for fila in filas]


def _exigir(condicion: bool, mensaje: str) -> None:
    if not condicion:
        raise ValueError(mensaje)


def _avisos_huecos_arima(filas: list[dict], nombre_tiempo: str) -> list[str]:
    """Huecos temporales: sin aviso, ARIMA los comprime como pasos seguidos."""
    from datetime import datetime

    # Tiempo numérico (año, mes, índice): huecos en esas unidades.
    numeros: list[float] = []
    for fila in filas:
        try:
            numeros.append(float(convertir(fila.get(nombre_tiempo), "numero")))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            numeros = []
            break
    if numeros:
        unicos_num = sorted(set(numeros))
        if len(unicos_num) < 3:
            return []
        pasos_num = [b - a for a, b in zip(unicos_num, unicos_num[1:], strict=False) if b > a]
        if not pasos_num:
            return []
        paso_num = min(pasos_num)
        huecos_num = [
            f"entre {_etiqueta(a)} y {_etiqueta(b)}"
            for a, b in zip(unicos_num, unicos_num[1:], strict=False)
            if b - a > paso_num
        ]
        if not huecos_num:
            return []
        return [
            f"La serie tiene huecos de tiempo ({'; '.join(huecos_num[:5])}): "
            f"el paso habitual es de {_etiqueta(paso_num)} y ahí falta más. "
            "ARIMA trata cada fila como el paso siguiente, así que el hueco "
            "se comprime: rellena los periodos que faltan o tenlo en cuenta "
            "al leer la previsión."
        ]
    momentos = []
    for fila in filas:
        texto = str(fila.get(nombre_tiempo) or "").strip()
        momento = None
        for tipo in ("fecha_hora", "fecha"):
            try:
                convertido = convertir(texto, tipo)
            except ValueError:
                continue
            momento = datetime.fromisoformat(str(convertido)).date()
            break
        if momento is None:
            return [
                "La columna de tiempo trae valores que no se leen ni como "
                "número (año, mes o índice) ni como fecha: revisa esa "
                "columna para que la serie se ordene de verdad."
            ]
        momentos.append(momento)
    unicos = sorted(set(momentos))
    if len(unicos) < 3:
        return []
    pasos = [(b - a).days for a, b in zip(unicos, unicos[1:], strict=False) if (b - a).days > 0]
    if not pasos:
        return []
    paso = min(pasos)
    huecos = [
        f"entre {a.isoformat()} y {b.isoformat()}"
        for a, b in zip(unicos, unicos[1:], strict=False)
        if (b - a).days > paso
    ]
    if not huecos:
        return []
    return [
        f"La serie tiene huecos de tiempo ({'; '.join(huecos[:5])}): "
        f"el paso habitual es de {paso} "
        f"{'día' if paso == 1 else 'días'} y ahí falta más. ARIMA trata "
        "cada fila como el paso siguiente, así que el hueco se comprime: "
        "rellena los periodos que faltan o tenlo en cuenta al leer la previsión."
    ]


def _validar_cuentas(
    entrada: dict,
    p: dict,
    filas: list[dict],
    filas_entrada: int,
    tipos: dict[str, str] | None = None,
) -> None:
    tipos = tipos or {}
    hueco, n, titulo = _hueco(entrada), len(filas), entrada["titulo"]
    # Roles binarios: como mucho dos valores entre las filas completas.
    for campo, nombre in _columnas_elegidas(entrada, p):
        if campo["rol"] == "binaria" and filas:
            distintos = sorted(set(_txts(filas, nombre)))
            _exigir(
                len(distintos) <= 2,
                f"«{campo['etiqueta']}» («{nombre}») tiene {len(distintos)} valores "
                f"distintos ({', '.join(distintos[:5])}) y «{titulo}» espera dos.",
            )
    if hueco in ("muestra_auditoria", "potencia"):
        if hueco == "potencia":
            _exigir(p["efecto"] != 0, "El efecto a detectar no puede ser 0 en «Potencia».")
            if p["diseno"] == "proporciones":
                destino = p["proporcion_base"] + p["efecto"]
                _exigir(
                    0 < destino < 1,
                    "La proporción de partida más el efecto debe quedar entre 0 y 1.",
                )
        else:
            poblacion = p.get("poblacion") or filas_entrada
            _exigir(poblacion >= 1, "La población de la muestra de auditoría debe ser al menos 1.")
            if p.get("tamano_muestra"):
                _exigir(
                    p["tamano_muestra"] <= poblacion,
                    "La muestra ya revisada no puede superar la población.",
                )
                _exigir(
                    p["errores_encontrados"] <= p["tamano_muestra"],
                    "Los errores encontrados no pueden superar la muestra revisada.",
                )
        return
    _exigir(n >= 2, f"«{titulo}» necesita al menos 2 filas completas y hay {n}.")

    # Constantes que sí se calculan: todo éxito en binomial/A-B, conteo
    # fijo en Poisson, efecto o error fijos en meta-análisis, nadie
    # cambia en McNemar y cambio fijo en pareadas. Rechazarlas era
    # decir «no se puede» de un resultado perfectamente definido.
    constantes_validas = {
        "binomial": {"columna"},
        "intervalo_proporcion": {"columna"},
        "poisson": {"columna_respuesta", "columna_exposicion"},
        "meta_analisis": {"columna_efecto", "columna_error_estandar", "columna_estudio"},
        "mcnemar": {"columna_antes", "columna_despues"},
        "ab": {"columna_resultado"},
        "pareadas": {"columna_antes", "columna_despues"},
    }.get(hueco, set())
    if hueco not in ("benford", "red_relaciones", "control_proceso", "arima"):
        for campo, nombre in _columnas_elegidas(entrada, p):
            if campo["clave"] in ("columna_grupo", "columna_origen", "columna_destino"):
                continue
            if campo["clave"] in constantes_validas:
                continue
            valores = {_etiqueta(fila[nombre]) for fila in filas}
            if len(valores) <= 1:
                raise ValueError(
                    f"La columna «{nombre}» es constante en las filas usadas "
                    f"(siempre «{next(iter(valores), '')}»): no varía y así "
                    f"«{titulo}» no se puede calcular. Elige otra columna o "
                    "revisa los datos."
                )
    if hueco == "ancova":
        por_grupo: dict[str, set[float]] = {}
        for fila in filas:
            por_grupo.setdefault(_etiqueta(fila[p["columna_grupo"]]), set()).add(
                _num_de(fila[p["columna_covariable"]], tipos.get(p["columna_covariable"]))
            )
        if len(por_grupo) >= 2 and all(len(v) == 1 for v in por_grupo.values()):
            raise ValueError(
                f"La covariable «{p['columna_covariable']}» es colineal con "
                "el grupo: dentro de cada grupo vale siempre lo mismo, así "
                "que ajustar por ella es lo mismo que ajustar por el grupo "
                "y no se pueden separar los dos efectos. Elige otra "
                "covariable que varíe dentro de los grupos."
            )

    def grupos(clave="columna_grupo"):
        return sorted(set(_txts(filas, p[clave])))

    def exito_presente(clave_columna, clave_valor="valor_exito"):
        _exigir(
            _etiqueta(p[clave_valor]) in set(_txts(filas, p[clave_columna])),
            f"El valor «{p[clave_valor]}» no aparece en «{p[clave_columna]}»: "
            "revisa cómo se escribe en tus datos.",
        )

    if hueco in ("anova", "ancova", "manova", "mixtos"):
        _exigir(len(grupos()) >= 2, f"«{titulo}» necesita al menos dos grupos con filas.")
        _exigir(n > len(grupos()), f"«{titulo}» necesita más filas que grupos.")
    elif hueco in ("tost", "ab"):
        _exigir(len(grupos()) == 2, f"«{titulo}» compara exactamente dos grupos.")
        for grupo in grupos():
            cuenta = _txts(filas, p["columna_grupo"]).count(grupo)
            _exigir(
                cuenta >= 2,
                f"El grupo «{grupo}» tiene {cuenta} fila(s) completa(s); hacen falta 2.",
            )
        if hueco == "ab":
            exito_presente("columna_resultado")
    elif hueco == "pareadas":
        _exigir(n >= 3, "Las pareadas necesitan al menos 3 parejas completas.")
        if p.get("columna_clave"):
            claves = _txts(filas, p["columna_clave"])
            _exigir(
                len(set(claves)) == len(claves),
                "La columna clave repite valores: cada pareja, una fila.",
            )
    elif hueco in ("logistica", "binomial", "intervalo_proporcion"):
        exito_presente("columna_respuesta" if hueco == "logistica" else "columna")
    elif hueco == "mcnemar":
        _exigir(
            _etiqueta(p["valor_exito"]) in set(_txts(filas, p["columna_antes"]))
            or _etiqueta(p["valor_exito"]) in set(_txts(filas, p["columna_despues"])),
            f"El valor «{p['valor_exito']}» no aparece ni en "
            f"«{p['columna_antes']}» ni en «{p['columna_despues']}»: "
            "revisa cómo se escribe en tus datos.",
        )
        _exigir(n >= 3, "McNemar necesita al menos 3 parejas completas.")
    elif hueco == "poisson":
        if p.get("columna_exposicion"):
            _exigir(
                all(
                    v > 0
                    for v in _nums(
                        filas, p["columna_exposicion"], tipos.get(p["columna_exposicion"])
                    )
                ),
                "La exposición debe ser mayor que 0 en todas las filas usadas.",
            )
    elif hueco == "moderacion":
        _exigir(n >= 5, "La moderación necesita al menos 5 filas completas.")
        _exigir(
            len(set(_nums(filas, p["columna_x"], tipos.get(p["columna_x"])))) >= 2,
            "La columna X no varía.",
        )
        _exigir(len(set(_txts(filas, p["columna_moderadora"]))) >= 2, "La moderadora no varía.")
    elif hueco in ("arbol_decision", "random_forest"):
        _exigir(n >= 10, f"«{titulo}» necesita al menos 10 filas completas para guardar prueba.")
        if p["tarea"] == "clasificacion":
            _exigir(
                len(set(_txts(filas, p["columna_respuesta"]))) >= 2,
                "La columna a predecir solo tiene una categoría.",
            )
    elif hueco in ("clustering", "pca", "mide_bien", "icc", "mediacion"):
        _exigir(n >= 3, f"«{titulo}» necesita al menos 3 filas completas.")
        if hueco == "clustering":
            _exigir(
                p["numero_segmentos"] < n,
                "El número de segmentos debe ser menor que las filas usadas.",
            )
        if hueco in ("clustering", "pca"):
            for nombre in p["columnas"]:
                _exigir(
                    len(set(_nums(filas, nombre, tipos.get(nombre)))) >= 2,
                    f"La columna «{nombre}» no varía.",
                )
    elif hueco == "bland_altman":
        _exigir(n >= 3, "Bland-Altman necesita al menos 3 parejas completas.")
    elif hueco == "arima":
        _exigir(n >= 8, "ARIMA necesita al menos 8 valores completos en la serie.")
        if p["periodo_estacional"] > 1:
            _exigir(
                p["periodo_estacional"] < n, "El periodo estacional debe ser menor que la serie."
            )
    elif hueco == "supervivencia":
        _exigir(
            all(v >= 0 for v in _nums(filas, p["columna_tiempo"], tipos.get(p["columna_tiempo"]))),
            "El tiempo no puede ser negativo.",
        )
        exito_presente("columna_evento", "valor_evento")
    elif hueco == "control_proceso":
        _exigir(n >= 5, "El control de proceso necesita al menos 5 valores completos.")
        _exigir(p["tamano_subgrupo"] <= n, "El subgrupo no puede ser mayor que las filas usadas.")
        inferior, superior = p.get("limite_inferior"), p.get("limite_superior")
        _exigir(
            (inferior is None) == (superior is None),
            "La tolerancia necesita los dos límites, inferior y superior, o ninguno.",
        )
        if inferior is not None:
            _exigir(inferior < superior, "La tolerancia inferior debe ser menor que la superior.")
    elif hueco == "benford":
        _exigir(n >= 5, "Benford necesita al menos 5 importes positivos.")
    elif hueco == "meta_analisis":
        _exigir(
            all(
                v > 0
                for v in _nums(
                    filas, p["columna_error_estandar"], tipos.get(p["columna_error_estandar"])
                )
            ),
            "El error estándar debe ser mayor que 0 en cada estudio.",
        )
    elif hueco == "red_relaciones" and p.get("columna_peso"):
        _exigir(
            all(v >= 0 for v in _nums(filas, p["columna_peso"], tipos.get(p["columna_peso"]))),
            "El peso no puede ser negativo.",
        )


def _resultado(
    entrada: dict,
    parametros: dict,
    semilla: int,
    codigo: str,
    estado: str,
    filas_entrada: int,
    filas_usadas: int,
    ausentes: int,
    tabla: dict | None = None,
    cifra: dict | None = None,
    avisos_extra: tuple[str, ...] = (),
    aviso_ausentes: bool = True,
) -> dict[str, Any]:
    """Dict de resultado compatible con el banco (ver ``_resultado_base``)."""
    avisos = list(avisos_extra)
    if ausentes and aviso_ausentes:
        avisos.append(
            f"{ausentes} de {filas_entrada} filas quedaron fuera por valores "
            "ausentes en las columnas elegidas; el resultado usa solo las completas."
        )
    resumen = {
        "al_dia": f"{entrada['titulo']} · {filas_usadas} filas usadas",
        "espera_r": f"en espera: falta R para «{entrada['titulo']}»",
        "no_disponible_hasta_fijar": (
            f"no disponible hasta fijar el paquete {entrada['paquete']} "
            "(binario CRAN con versión y huella)"
        ),
        "comodin_declarado": f"comodín declarado: «{entrada['titulo']}» va por «Mi código R»",
    }[estado]
    return {
        "tipo": entrada["id"],
        "titulo": entrada["titulo"],
        "forma": entrada["forma"],
        "variante_de": entrada["variante_de"],
        "estado": estado,
        "tabla": tabla,
        "tabla_coeficientes": None,
        "cifra": cifra,
        "grafico": None,
        "texto": None,
        "avisos": avisos,
        "supuestos": list(entrada["avisos_interpretacion"]),
        "filas_entrada": filas_entrada,
        "filas_salida": len(tabla.get("filas", [])) if isinstance(tabla, dict) else 0,
        "filas_usadas": filas_usadas,
        "ausentes": ausentes,
        "resumen": resumen,
        "error": None,
        "codigo_tocado": False,
        "espera_r": estado == "espera_r",
        "sin_contraste_r": estado != "al_dia",
        "semilla": semilla,
        "codigo_r": codigo,
        "paquete": entrada["paquete"],
        "estado_cobertura": entrada["estado_cobertura"],
        "tanda": entrada["tanda"],
        "parametros": parametros,
    }


def ejecutar_fase2(
    tabla: Tabla,
    tipo: str,
    parametros: dict | None = None,
    motor_r: Any = None,
    semilla: int = SEMILLA_DEFECTO_FASE2,
) -> dict[str, Any]:
    """Ejecuta una pieza o variante fase 2 sobre una tabla.

    Args:
        tabla: tabla que llega a la pieza.
        tipo: id del catálogo o hueco sin prefijo (``"anova"``).
        parametros: valores de los ``campos`` de la entrada.
        motor_r: motor con ``ejecutar_codigo_banco(tabla, codigo,
            semilla)`` (p. ej. ``r_externo.MotorRscript``) o ``None``
            si no hay R.
        semilla: semilla visible para lo aleatorio.

    Returns:
        Dict de resultado compatible con el banco. ``estado`` es
        ``"al_dia"`` con tabla/cifra de R, ``"espera_r"`` sin motor
        (sin contraste inventado en Python), ``"no_disponible_hasta_fijar"``
        en tanda 3 sin versión/huella fijadas, o ``"comodin_declarado"``
        en los 3 comodines. En todos, cuentas reconciliadas:
        ``filas_entrada = filas_usadas + ausentes``.

    Raises:
        TypeError: si la tabla, el tipo, los parámetros, la semilla o
            el motor no tienen el tipo debido.
        ValueError: en llano si la configuración o los datos no valen,
            o si el motor R devuelve un resultado que no se entiende.
            Los errores del propio código R en el motor se propagan.
    """
    if not isinstance(tabla, Tabla):
        raise TypeError(f"«tabla» debe ser una Tabla; se ha recibido {type(tabla).__name__}.")
    entrada = entrada_fase2(tipo)
    semilla = _validar_semilla(semilla)
    filas_entrada = len(tabla.filas)

    if entrada["forma"] == "comodin":
        resueltos = _resolver_parametros(entrada, parametros, estricto=False)
        for _campo, nombre in _columnas_elegidas(entrada, resueltos):
            if tabla.columna(nombre) is None:
                raise ValueError(f"La columna «{nombre}» no está en la tabla que llega.")
        codigo = codigo_r_fase2(entrada["id"], resueltos, semilla)
        return _resultado(
            entrada,
            resueltos,
            semilla,
            codigo,
            "comodin_declarado",
            filas_entrada,
            filas_entrada,
            0,
            avisos_extra=(
                "Caso muy específico sin cobertura guiada: se abre «Mi código R» "
                "con el ejemplo comentado de esta entrada.",
            ),
        )

    resueltos = _resolver_parametros(entrada, parametros, estricto=True)
    filas_usadas, ausentes, _completas, avisos_validacion = _validar_tabla(
        tabla, entrada, resueltos
    )
    aviso_ausentes = _hueco(entrada) != "benford"
    codigo = codigo_r_fase2(entrada["id"], resueltos, semilla)

    fijado = bool(entrada["version_paquete"] and entrada["sha256_paquete"])
    if entrada["origen_paquete"] == "cran_cerrado" and not fijado:
        return _resultado(
            entrada,
            resueltos,
            semilla,
            codigo,
            "no_disponible_hasta_fijar",
            filas_entrada,
            filas_usadas,
            ausentes,
            aviso_ausentes=aviso_ausentes,
            avisos_extra=avisos_validacion
            + (
                f"«{entrada['titulo']}» necesita el paquete {entrada['paquete']} de "
                "CRAN y aún no está fijado con versión y huella en el catálogo "
                "cerrado: se declara no disponible en vez de compilar o fingir "
                "el cálculo. El código R ya está generado para cuando se fije.",
            ),
        )

    aviso_sin_r = (
        "Sin contraste: falta R en este equipo. Las cuentas de filas ya están "
        "comprobadas y el código R de la pieza está generado; pulsa "
        "el enlace oficial de CRAN de este aviso para descargar la "
        "última versión de R, instálala y pulsa «Comprobar R» para calcularlo."
    )
    if motor_r is None:
        return _resultado(
            entrada,
            resueltos,
            semilla,
            codigo,
            "espera_r",
            filas_entrada,
            filas_usadas,
            ausentes,
            aviso_ausentes=aviso_ausentes,
            avisos_extra=avisos_validacion + (aviso_sin_r,),
        )
    ejecutar = getattr(motor_r, "ejecutar_codigo_banco", None)
    if not callable(ejecutar):
        raise TypeError("«motor_r» debe tener ejecutar_codigo_banco(tabla, codigo, semilla).")
    try:
        generado = getattr(motor_r, "ejecutar_codigo_generado_banco", None)
        if callable(generado):
            paquetes = [
                trozo.strip().split()[0]
                for trozo in str(entrada.get("paquete") or "").replace("+", ",").split(",")
                if trozo.strip()
            ]
            salida = generado(tabla, codigo, semilla, paquetes)
        else:
            salida = ejecutar(tabla, codigo, semilla)
    except ValueError as error:
        if "R no encontrado" in str(error):
            return _resultado(
                entrada,
                resueltos,
                semilla,
                codigo,
                "espera_r",
                filas_entrada,
                filas_usadas,
                ausentes,
                aviso_ausentes=aviso_ausentes,
                avisos_extra=avisos_validacion + (aviso_sin_r, str(error)),
            )
        raise
    if not isinstance(salida, dict) or not isinstance(salida.get("tabla"), dict):
        raise ValueError(
            f"El motor R no ha devuelto una tabla que se entienda para "
            f"«{entrada['titulo']}»; la pieza no se ha calculado."
        )
    cifra = salida.get("cifra")
    if cifra is not None and not isinstance(cifra, dict):
        raise ValueError(f"La cifra que ha devuelto R para «{entrada['titulo']}» no se entiende.")
    avisos_cifra: list[str] = []
    if isinstance(cifra, dict):
        if cifra.get("separacion_perfecta_1_si"):
            avisos_cifra.append(
                "Hay separación perfecta: una columna (o la combinación) "
                "separa el sí del no sin fallos en tus datos, así que la "
                "razón de probabilidades no es finita y las probabilidades "
                "ajustadas salen pegadas a 0 y 1. Léelo como «separa en "
                "esta muestra», no como certeza para casos nuevos."
            )
        if _hueco(entrada) == "arbol_decision" and not cifra.get(
            "divisiones_podado", cifra.get("divisiones")
        ):
            avisos_cifra.append(
                "El árbol no ha dividido: con estas filas y predictoras no "
                "hay un corte que mejore lo bastante (muestra mínima o "
                "predictoras sin señal). Prueba con más filas u otras columnas."
            )
    return _resultado(
        entrada,
        resueltos,
        semilla,
        codigo,
        "al_dia",
        filas_entrada,
        filas_usadas,
        ausentes,
        tabla=salida["tabla"],
        cifra=cifra,
        avisos_extra=avisos_validacion + tuple(avisos_cifra),
        aviso_ausentes=aviso_ausentes,
    )
