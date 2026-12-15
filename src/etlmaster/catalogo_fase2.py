"""Catálogo fase 2 como datos y funciones puras, sin interfaz ni ejecución.

Fuentes (2026-12-14): inventario de operaciones y «cómo se resuelve» de
plantillas generales, catálogo de 50 preguntas guiadas, catálogo cerrado
de paquetes R y avales de Psicología y Marketing. Avales aplicados:
General segunda tras Todos y primero en Todos; una entrada por operación
con selector de variantes visible y explicación de una línea; variante
común preseleccionada; «Todo lo del primer archivo» (con sustantivo);
«Elegir columnas finales» como ajuste aparte, no como variante excluyente;
búsqueda por palabras de la variante con motivo del encaje.

Derivación de los 54 problemas, sin inventar operaciones:
38 problemas son las 38 operaciones del inventario (18 ya tienen plantilla
secundaria que pasa a General conservando su id; 20 no tienen plantilla
que las nombre hoy y reciben id ``gen-*``). Los otros 16 agrupan las 29
preguntas guiadas de análisis/informes que no son operación ETL ni quedan
ya nombradas por una base del inventario (se excluyen las preguntas de
resumir/describir, comparar dos grupos, relacionar, contingencia,
acumulado, gráfico/informe/dashboard y las 6 de preparación ETL, ya
cubiertas por las bases 16, 20, 22, 36, 37, 38 y las de preparación);
esas 29 se agrupan por familia y destino (pieza/variante/comodín) en 16
problemas. 38 + 16 = 54. Cada problema declara su origen.
"""

from __future__ import annotations

import hashlib
import unicodedata
from copy import deepcopy
from functools import lru_cache

__all__ = [
    "MAPA_SECTORIAL_BASE",
    "MAPA_SECUNDARIAS_GENERAL_BASE",
    "PAQUETES_R_CERRADO",
    "PLANTILLAS_GENERALES",
    "PREGUNTAS_GUIADAS",
    "PROBLEMAS_FASE2",
    "buscar_catalogo",
    "estado_cuarentena",
    "filtros_catalogo",
    "huella_codigo",
    "metadatos_plantilla",
    "plan_medicion_sesion_r",
    "pregunta_busqueda",
    "puntuar_busqueda",
]


def _v(id_: str, nombre: str, explicacion: str, palabras: str, pre: bool = False) -> dict:
    return {
        "id": id_,
        "nombre": nombre,
        "explicacion": explicacion,
        "palabras": [p.strip() for p in palabras.split("|") if p.strip()],
        "preseleccionada": pre,
    }


def _ajuste_columnas() -> dict:
    return {
        "id": "elegir-columnas-finales",
        "nombre": "Elegir columnas finales",
        "explicacion": "Ajuste aparte: qué columnas quedan, sea cual sea la variante.",
        "palabras": ["elegir columnas finales", "quedarme con columnas", "columnas finales"],
        "opcional": True,
        "en_selector_variantes": False,
    }


# fmt: off
# (nº inventario, id, nombre llano, familia, descripción, necesitas, obtienes,
#  palabras, variantes, ajuste de columnas aparte)
_BASES = [
    (1, "gen-juntar-dos-archivos", "Juntar dos archivos por una columna común",
     "Unir tablas", "Une dos archivos por la columna que comparten.",
     "Dos archivos y su columna común", "Una tabla con las filas juntadas",
     "juntar dos archivos|unir dos tablas|cruzar dos archivos|columna común",
     [_v("solo-coincidencias", "Solo coincidencias",
         "Quedan las filas que están en los dos archivos.",
         "solo coincidencias|los que coinciden|en los dos", True),
      _v("todo-primer-archivo", "Todo lo del primer archivo",
         "Quedan todas las filas del primer archivo; donde no hay pareja, hueco.",
         "todo lo del primer archivo|todas las filas del primero|no perder filas"),
      _v("lo-que-no-tiene-pareja", "Lo que no tiene pareja",
         "Quedan solo las filas de un archivo sin pareja en el otro.",
         "sin pareja|lo que no tiene pareja|que no están en el otro")], True),
    (2, "gen-traer-datos-otra-lista", "Traer datos de otra lista (buscar un valor)",
     "Unir tablas", "Busca cada fila en otra lista y trae los datos que elijas.",
     "Tu tabla y la lista donde buscar", "Tu tabla con los datos traídos, sin multiplicar filas",
     "traer datos de otra lista|buscar un valor|buscarv|traer el precio|completar datos",
     [_v("dejar-hueco", "Dejar hueco si no está",
         "Si no lo encuentra, la celda queda vacía y la fila se queda.",
         "dejar hueco|dejar vacío|si no está", True),
      _v("poner-cero", "Poner cero si no está",
         "Si no lo encuentra, pone 0 en las columnas de número.",
         "poner cero|si no está cero"),
      _v("apartar-sin-pareja", "Apartar la fila si no está",
         "Si no lo encuentra, la fila va a apartadas con el motivo.",
         "apartar si no está|a la salida de error")], True),
    (3, "gen-buscar-parecidos", "Buscar parecidos cuando el nombre no coincide exacto",
     "Unir tablas", "Propone la pareja más parecida de cada nombre en la otra lista.",
     "Dos listas con nombres escritos de distinta forma",
     "Cada nombre con su parecido propuesto y su parecido en %",
     "buscar parecidos|nombre no coincide|parecidos|casi iguales|acentos y abreviaturas",
     [_v("proponer-parecido", "Proponer el más parecido",
         "Propone una pareja por nombre; tú confirmas, no fusiona solo.",
         "proponer parecido|más parecido", True),
      _v("solo-parecidos-claros", "Solo parecidos claros",
         "Solo propone cuando el parecido es alto; el resto queda sin propuesta.",
         "parecidos claros|parecido alto"),
      _v("revisar-dudosos", "Revisar los dudosos",
         "Separa los dudosos para que los mires uno a uno.",
         "dudosos|revisar parecidos")], False),
    (4, "sec-sin-pareja", "Filas que están en uno y no en otro",
     "Unir tablas", "Se queda solo con las filas sin pareja en la otra lista.",
     "Dos listas y la columna para emparejar", "Las filas que no tienen pareja",
     "sin pareja|no está en la otra lista|huérfanos|faltan en la otra",
     [_v("principal-sin-pareja", "Las del principal sin pareja",
         "Filas de la lista principal que no están en la otra.",
         "principal sin coincidencia|faltan en la otra", True),
      _v("otra-sin-pareja", "Las de la otra sin pareja",
         "Filas de la otra lista que no están en la principal.",
         "otra sin coincidencia|faltan en la principal")], False),
    (5, "sec-apilar-archivos", "Apilar archivos uno debajo de otro",
     "Unir tablas", "Pone las filas de varios archivos una debajo de otra.",
     "Varios archivos parecidos", "Una sola tabla con todas las filas",
     "apilar archivos|uno debajo de otro|juntar exportaciones|un archivo por centro",
     [_v("apilar-con-origen", "Apilar y anotar el origen",
         "Añade una columna con el archivo del que vino cada fila.",
         "apilar con origen|de qué archivo vino", True),
      _v("apilar-sin-origen", "Apilar sin anotar el origen",
         "Solo las filas, sin columna de origen.", "apilar sin origen|solo filas")], True),
    (6, "gen-volcar-otra-tabla", "Volcar filas en otra tabla con mapeo",
     "Unir tablas", "La tabla destino conserva sus filas y recibe debajo las tuyas.",
     "Tabla de origen y tabla de destino", "Destino con tus filas volcadas debajo",
     "volcar en otra tabla|mapeo de columnas|pasar filas a otra tabla",
     [_v("emparejar-columnas", "Emparejar columnas a mano",
         "Tú dices qué columna tuya va a cada columna del destino.",
         "emparejar columnas|mapeo a mano", True),
      _v("mismo-nombre", "Columnas con el mismo nombre",
         "Empareja solo las columnas que se llaman igual en las dos.",
         "mismo nombre|columnas iguales")], True),
    (7, "gen-combinaciones-esperadas", "Qué debería haber y falta (combinaciones esperadas)",
     "Unir tablas", "Combina cada valor con cada valor para ver qué falta.",
     "Dos listas (p. ej. clientes y meses) y lo que ya hay",
     "Las combinaciones esperadas que faltan",
     "combinaciones esperadas|qué debería haber|qué falta|cada cliente cada mes",
     [_v("las-que-faltan", "Solo las que faltan",
         "Salen las combinaciones esperadas que no están en tus datos.",
         "las que faltan|solo faltantes", True),
      _v("todas-las-combinaciones", "Todas las combinaciones",
         "Salen todas, marcando cuáles están y cuáles faltan.",
         "todas las combinaciones|marcadas")], False),
    (8, "gen-valor-vigente-fecha", "Valor que valía en cada fecha",
     "Unir tablas", "Trae el valor que valía en la fecha de cada fila.",
     "Tus filas con fecha y la lista de valores con su desde",
     "Cada fila con el valor vigente ese día",
     "valor vigente|precio que valía|en la fecha|as-of|tarifa de ese día",
     [_v("vigente-en-la-fecha", "El valor que valía ese día",
         "El último valor que empezó antes de la fecha de la fila.",
         "valor que valía ese día|vigente en la fecha", True),
      _v("vigente-con-tope", "Con tope de antigüedad",
         "Si el valor vigente es demasiado viejo, queda hueco y se avisa.",
         "tope de antigüedad|demasiado viejo")], False),
    (9, "gen-calendario", "Aplicar un calendario (laborables, festivos)",
     "Unir tablas", "Cruza tus fechas con un calendario de laborables y festivos.",
     "Tus filas con fecha y un calendario", "Cada fila marcada o ajustada según el calendario",
     "calendario|laborables|festivos|días laborables|turnos",
     [_v("marcar-no-laborables", "Marcar los no laborables",
         "Conserva todas las filas y marca las de días no laborables.",
         "marcar no laborables|conservar todas", True),
      _v("excluir-no-laborables", "Excluir los no laborables",
         "Quita las filas de días no laborables.", "excluir no laborables|quitar festivos"),
      _v("mover-al-laborable", "Mover al laborable siguiente",
         "Si cae en no laborable, la fecha ajustada va al siguiente laborable.",
         "mover al siguiente laborable|fecha ajustada")], False),
    (10, "sec-duplicados-calidad", "Quitar repetidos y filas imposibles",
     "Limpiar", "Deja una fila de cada grupo repetido y aparta las imposibles.",
     "Una tabla con repetidos o filas que no pueden ser",
     "Filas únicas y apartadas con motivo",
     "repetidos|duplicados|dos veces|filas imposibles|calidad",
     [_v("repetidos-e-imposibles", "Repetidos e imposibles",
         "Quita repetidos y aparta las filas imposibles con su motivo.",
         "repetidos e imposibles|limpiar todo", True),
      _v("solo-repetidos", "Solo repetidos",
         "Deja una sola fila de cada grupo repetido.", "solo repetidos|sin duplicados"),
      _v("solo-imposibles", "Solo filas imposibles",
         "Aparta las que rompen las reglas de calidad que marques.",
         "solo imposibles|reglas de calidad")], False),
    (11, "sec-variantes-limpieza", "Unificar nombres escritos de varias formas",
     "Limpiar", "Espacios, mayúsculas y acentos dejan de crear valores distintos.",
     "Una tabla con el mismo nombre escrito de varias formas",
     "Cada nombre escrito de una sola forma",
     "escrito de varias formas|mayúsculas|espacios|acentos|mismo nombre distinto",
     [_v("unificar-escritura", "Unificar la escritura",
         "Espacios, mayúsculas y acentos de una vez en las columnas que marques.",
         "unificar escritura|espacios y mayúsculas", True),
      _v("cambiar-valores-concretos", "Cambiar valores concretos",
         "Este valor pasa a ser este otro, uno a uno.", "cambiar valores|este por este"),
      _v("buscar-y-reemplazar", "Buscar y reemplazar texto",
         "Cambia cada aparición de un texto por otro.", "buscar y reemplazar|sustituir texto")],
     False),
    (12, "sec-texto-a-numeros", "Importes y fechas que vienen como texto",
     "Limpiar", "Convierte texto en número o fecha de verdad, para poder sumar.",
     "Columnas que parecen número o fecha pero son texto",
     "Columnas convertidas y apartadas con motivo",
     "importe como texto|coma decimal|símbolo euro|no suma|fecha como texto",
     [_v("a-numero", "A número", "Importes y cantidades pasan a número.",
         "a número|importes texto", True),
      _v("a-fecha", "A fecha", "Fechas escritas como texto pasan a fecha.",
         "a fecha|fechas texto"),
      _v("a-si-no", "A sí o no", "Valores tipo sí/no pasan a sí o no de verdad.",
         "a sí o no|verdadero falso")], False),
    (13, "gen-rellenar-huecos", "Rellenar huecos con el valor anterior o uno fijo",
     "Limpiar", "Rellena celdas vacías sin teclearlas una a una.",
     "Una tabla con celdas vacías", "La tabla sin esos huecos",
     "rellenar huecos|celdas vacías|valor anterior|valor fijo",
     [_v("valor-anterior", "Con el valor anterior",
         "Cada hueco toma el último valor escrito encima.", "valor anterior|el de arriba", True),
      _v("valor-fijo", "Con un valor fijo",
         "Todos los huecos toman el valor que escribas.", "valor fijo|mismo valor"),
      _v("valor-siguiente", "Con el valor siguiente",
         "Cada hueco toma el primer valor escrito debajo.", "valor siguiente|el de abajo")],
     False),
    (14, "gen-filtrar-filas", "Quedarme solo con las filas que cumplen…",
     "Limpiar", "Filtra por las condiciones que digas, en llano.",
     "Una tabla y tus condiciones", "Solo las filas que cumplen",
     "filtrar filas|quedarme solo con|condiciones|solo las que cumplen",
     [_v("cumplen-todas", "Cumplen todas las condiciones",
         "Deben cumplirse todas a la vez.", "todas las condiciones|y además", True),
      _v("cumplen-alguna", "Cumplen alguna condición",
         "Basta con que se cumpla una.", "alguna condición|o bien")], False),
    (15, "sec-excepciones-reglas", "Excepciones que rompen la regla, con motivo",
     "Limpiar", "Aparta las filas que rompen tu regla y dice por qué.",
     "Una tabla y la regla que debería cumplirse",
     "Excepciones apartadas con su motivo",
     "excepciones|rompen la regla|fuera de regla|supera el límite",
     [_v("apartar-excepciones", "Apartarlas con motivo",
         "Salen de la tabla buena y quedan en apartadas con el motivo.",
         "apartar excepciones|con motivo", True),
      _v("marcar-excepciones", "Marcarlas y conservarlas",
         "Se quedan en la tabla, marcadas con su motivo.",
         "marcar excepciones|conservar marcadas")], False),
    (16, "sec-agrupar-total", "Agrupar y totalizar",
     "Resumir y comparar", "Total, media o conteo por cada grupo.",
     "Una tabla con una columna de grupo y una de cantidad",
     "Una fila por grupo con su resumen",
     "agrupar|total por|sumar por|resumen por grupo|cuánto por cada",
     [_v("total-por-grupo", "Total por grupo", "Suma la cantidad de cada grupo.",
         "total por grupo|suma por", True),
      _v("media-por-grupo", "Media por grupo", "La media de cada grupo.",
         "media por grupo|promedio por"),
      _v("contar-por-grupo", "Contar por grupo", "Cuántas filas hay en cada grupo.",
         "contar por grupo|cuántos por"),
      _v("porcentaje-del-total", "Porcentaje del total",
         "Qué parte del total es cada grupo, en %.", "porcentaje del total|parte del total")],
     True),
    (17, "sec-repetir-por-grupo", "El mismo resumen por cada grupo",
     "Resumir y comparar", "Repite los mismos pasos por sede, cliente o responsable.",
     "Una tabla con grupos y los pasos a repetir",
     "El resultado de cada grupo, junto o separado",
     "mismo resumen por|separado por sede|por cada cliente|repetir pasos",
     [_v("resultado-junto", "Un resultado junto",
         "Todos los grupos en una tabla, con su grupo anotado.",
         "resultado junto|todos en una tabla", True),
      _v("resultado-por-grupo", "Un resultado por grupo",
         "Cada grupo con su resultado separado, para entregar lo suyo a cada uno.",
         "resultado por grupo|cada uno lo suyo")], False),
    (18, "sec-serie-temporal", "Evolución mes a mes",
     "Resumir y comparar", "Cómo sube, baja o se dispara algo con el tiempo.",
     "Filas con fecha y cantidad", "Una fila por mes con su total y su cambio",
     "evolución mes a mes|mes a mes|sube o baja|histórico de meses",
     [_v("evolucion-mes-a-mes", "Evolución mes a mes",
         "El total de cada mes, en orden.", "evolución mensual|cada mes", True),
      _v("comparar-mes-anterior", "Comparar con el mes anterior",
         "Cada mes contra el anterior, con su variación en %.",
         "mes anterior|variación mensual"),
      _v("evolucion-por-trimestre", "Evolución por trimestre",
         "El total de cada trimestre, en orden.", "por trimestre|trimestral")], False),
    (19, "gen-comparar-dos-archivos", "Comparar dos meses o dos archivos (qué cambió)",
     "Resumir y comparar", "Qué apareció, qué desapareció y qué cambió de valor.",
     "Dos fotos de lo mismo en dos fechas", "Altas, bajas y cambios, fila a fila",
     "comparar dos archivos|qué cambió|dos meses|altas y bajas",
     [_v("que-cambio", "Qué cambió, todo junto",
         "Altas, bajas y cambios de valor en una lista.", "qué cambió|todo junto", True),
      _v("altas-y-bajas", "Solo altas y bajas",
         "Lo que apareció y lo que desapareció.", "altas y bajas|apareció desapareció"),
      _v("solo-cambios-de-valor", "Solo cambios de valor",
         "Filas que están en los dos pero con otro valor.", "cambios de valor|otro valor")],
     False),
    (20, "gen-acumulado-media-movil", "Acumulado y media móvil",
     "Resumir y comparar", "El acumulado hasta cada fecha y la media reciente.",
     "Una serie en el tiempo (ventas por mes, visitas por día)",
     "La serie con acumulado y media móvil añadidos",
     "acumulado|media móvil|suma acumulada|tendencia reciente",
     [_v("acumulado", "Acumulado", "La suma desde el principio hasta cada fila.",
         "acumulado|suma hasta hoy", True),
      _v("media-movil", "Media móvil", "La media de las últimas filas o meses.",
         "media móvil|media reciente"),
      _v("acumulado-y-media", "Acumulado y media móvil",
         "Las dos columnas a la vez.", "acumulado y media|las dos")], False),
    (21, "gen-ultima-fila-grupo", "Última fila de cada grupo",
     "Resumir y comparar", "Una fila por grupo: la última, o la primera.",
     "Filas con grupo y fecha o número", "Una fila por grupo",
     "última fila de cada grupo|último pedido de cada cliente|una fila por grupo",
     [_v("ultima-de-cada-grupo", "La última de cada grupo",
         "La de fecha o número más alto de cada grupo.", "la última|más reciente", True),
      _v("primera-de-cada-grupo", "La primera de cada grupo",
         "La de fecha o número más bajo de cada grupo.", "la primera|más antigua")], False),
    (22, "gen-ranking-n-primeros", "Los N primeros (ranking)",
     "Resumir y comparar", "Los N mayores o menores, ordenados.",
     "Una tabla y la columna por la que ordenar", "Las N primeras filas del ranking",
     "ranking|los n primeros|top|los mayores|los menores",
     [_v("mayores-primero", "Los N mayores",
         "Ordena de mayor a menor y se queda con los N primeros.",
         "n mayores|top mayores", True),
      _v("menores-primero", "Los N menores",
         "Ordena de menor a mayor y se queda con los N primeros.",
         "n menores|top menores"),
      _v("primeros-tal-cual", "Los N primeros tal cual",
         "Las N primeras filas en el orden que ya traen.", "primeras filas|tal cual")], False),
    (23, "gen-columna-calculada", "Calcular una columna nueva",
     "Calcular", "Una columna nueva calculada con las que ya tienes.",
     "Una tabla y qué quieres calcular", "La tabla con la columna nueva",
     "columna calculada|columna nueva|calcular|fórmula",
     [_v("calcular-con-columnas", "Calcular con columnas",
         "Sumar, restar, multiplicar o dividir columnas entre sí.",
         "calcular con columnas|operar columnas", True),
      _v("segun-condicion", "Según condición (si… entonces…)",
         "Si se cumple esto, este valor; si no, este otro.",
         "si entonces|según condición"),
      _v("redondear-o-unidades", "Redondear o convertir unidades",
         "Redondea decimales o pasa de una unidad a otra.",
         "redondear|convertir unidades")], False),
    (24, "sec-ratio-rendimiento", "Rendimiento por unidad",
     "Calcular", "Coste, margen o conversión por cada unidad.",
     "Totales y unidades (platos, km, visitas…)", "El rendimiento por unidad, fila a fila",
     "rendimiento por unidad|coste por unidad|margen por|por kilómetro",
     [_v("coste-por-unidad", "Coste por unidad", "El coste dividido entre las unidades.",
         "coste por unidad|coste unitario", True),
      _v("margen-por-unidad", "Margen por unidad", "El margen dividido entre las unidades.",
         "margen por unidad|margen unitario"),
      _v("rendimiento-porcentual", "Rendimiento en %",
         "El resultado como porcentaje de lo que entró.", "rendimiento porcentaje|conversión")],
     False),
    (25, "sec-prorrateo-reparto", "Repartir un total entre varios",
     "Calcular", "Reparte un total según el peso de cada uno, y cuadra.",
     "Un total y el peso de cada parte", "La parte de cada uno, sumando el total",
     "repartir un total|prorrateo|reparto proporcional|repartir gasto",
     [_v("repartir-por-peso", "Por peso de cada uno",
         "Quien más peso tiene, más parte recibe.", "por peso|proporcional", True),
      _v("partes-iguales", "A partes iguales",
         "El total dividido entre todos por igual.", "partes iguales|a escote")], False),
    (26, "sec-arqueo-parcial", "Pagos parciales: cuánto falta",
     "Calcular", "Compara lo esperado con lo real y dice cuánto falta.",
     "Lo esperado y lo cobrado o contado", "Diferencia y resto pendiente por fila",
     "pagos parciales|cuánto falta|arqueo|esperado y cobrado",
     [_v("cuanto-falta", "Cuánto falta de verdad",
         "El resto pendiente de cada fila.", "cuánto falta|resto pendiente", True),
      _v("diferencia-esperado-real", "Diferencia esperado–real",
         "Real menos esperado, con su signo.", "diferencia|descuadre"),
      _v("solo-los-que-no-cuadran", "Solo los que no cuadran",
         "Solo las filas donde esperado y real difieren.", "no cuadran|solo descuadres")],
     False),
    (27, "sec-vencimientos-proximos", "Vencimientos por urgencia",
     "Calcular", "Vencido, esta semana o próximo, ordenado por urgencia.",
     "Filas con fecha de vencimiento", "Días que quedan y estado por fila",
     "vencimientos|vence esta semana|caducan|renovaciones vencidas",
     [_v("orden-urgencia", "Todos, por urgencia",
         "Vencido primero, después esta semana y próximo.", "por urgencia|todos vencimientos",
         True),
      _v("solo-vencidos", "Solo vencidos", "Solo lo que ya venció y sigue pendiente.",
         "solo vencidos|ya venció"),
      _v("proximos-a-vencer", "Próximos a vencer",
         "Lo que vence pronto, para avisar antes.", "próximos a vencer|avisar antes")], False),
    (28, "sec-solapes", "Fechas que se pisan",
     "Calcular", "Reservas, pólizas o turnos que se solapan en el tiempo.",
     "Filas con grupo, inicio y fin", "Las filas marcadas con sus solapes",
     "fechas que se pisan|solapes|doble reserva|turnos solapados",
     [_v("marcar-solapes", "Marcar todas con sus solapes",
         "Todas las filas, marcadas con qué se pisan.", "marcar solapes|todas marcadas", True),
      _v("solo-parejas-que-se-pisan", "Solo las parejas que se pisan",
         "Solo las parejas en conflicto, una por fila.", "parejas que se pisan|solo conflictos")],
     False),
    (29, "gen-consumo-entre-lecturas", "Consumo entre lecturas",
     "Calcular", "De lecturas acumuladas de contador al consumo de cada periodo.",
     "Lecturas de contador con fecha", "El consumo entre lectura y lectura",
     "consumo entre lecturas|contador|lecturas acumuladas|luz agua gas",
     [_v("consumo-normal", "Consumo entre lecturas",
         "Cada lectura menos la anterior, por contador.", "consumo normal|entre lecturas", True),
      _v("contador-cambiado", "Se cambió el contador",
         "Si la lectura baja, empieza de cero: contador nuevo.",
         "contador cambiado|empieza de cero"),
      _v("contador-dio-la-vuelta", "El contador dio la vuelta",
         "Si la lectura baja, dio la vuelta a sus dígitos (99999 → 00010).",
         "dio la vuelta|99999")], False),
    (30, "sec-reponer-fabricar", "Qué hay que reponer o fabricar",
     "Calcular", "Qué pedir o fabricar, y cuánto, según stock y recetas.",
     "Stock, mínimos y qué lleva cada producto", "Lista de reposición o fabricación",
     "reponer|fabricar o comprar|bajo mínimo|cuánto pedir|coste receta",
     [_v("que-reponer", "Qué reponer", "Lo que está bajo el mínimo y cuánto pedir.",
         "qué reponer|bajo mínimo", True),
      _v("que-fabricar-o-comprar", "Qué fabricar o comprar",
         "Explota la receta hasta la última pieza y descuenta almacén.",
         "fabricar o comprar|lista de materiales"),
      _v("coste-de-receta", "Coste de una receta o producto",
         "Suma todo lo que cuelga de cada producto.", "coste de receta|coste producto")],
     False),
    (31, "gen-girar-tabla", "Columnas a filas y filas a columnas (girar la tabla)",
     "Dar forma a la tabla", "Gira la tabla: meses en columnas pasan a filas, o al revés.",
     "Una tabla ancha o larga", "La misma tabla girada",
     "girar la tabla|columnas a filas|filas a columnas|tabla dinámica",
     [_v("columnas-a-filas", "Columnas a filas",
         "Cada columna marcada se vuelve una fila.", "columnas a filas|despivotar", True),
      _v("filas-a-columnas", "Filas a columnas",
         "Cada valor distinto se vuelve una columna nueva.", "filas a columnas|pivotar")],
     True),
    (32, "gen-partir-unir-texto", "Partir o unir columnas de texto",
     "Dar forma a la tabla", "Parte una columna en dos o junta varias en una.",
     "Columnas de texto", "Columnas nuevas partidas o unidas",
     "partir columna|unir columnas|parte del texto|nombre y apellidos",
     [_v("partir-columna", "Partir una columna",
         "Parte por un separador en dos columnas nuevas.", "partir columna|separar texto", True),
      _v("unir-columnas", "Unir columnas",
         "Junta dos o más columnas con un separador.", "unir columnas|juntar texto"),
      _v("quedarse-con-parte", "Quedarse con una parte",
         "Lo de antes o después de un separador, o las primeras letras.",
         "parte del texto|primeras letras")], False),
    (33, "gen-calcular-fechas", "Calcular con fechas (días entre, sumar meses)",
     "Dar forma a la tabla", "Días entre fechas, sumar días o sacar el mes y el año.",
     "Columnas de fecha", "Columna nueva con el cálculo de fechas",
     "calcular con fechas|días entre fechas|sumar días|mes y año",
     [_v("dias-entre-fechas", "Días entre dos fechas",
         "Cuántos días van de una fecha a la otra.", "días entre|cuántos días", True),
      _v("sumar-restar-dias", "Sumar o restar días",
         "Una fecha nueva sumando o restando días.", "sumar días|restar días"),
      _v("parte-de-la-fecha", "Sacar parte de la fecha",
         "El año, el mes, el trimestre o el mes y año.", "parte de la fecha|mes y año")],
     False),
    (34, "sec-mes-nuevo-repetir", "Repetir el cierre con el archivo nuevo",
     "Repetir y cruzar", "El mismo cierre cada mes, sin rehacerlo a mano.",
     "El flujo guardado y el archivo del mes nuevo", "El cierre repetido con datos nuevos",
     "mes nuevo|repetir el cierre|archivo nuevo cada mes|rehacer resumen",
     [_v("repetir-con-archivo-nuevo", "Repetir con el archivo nuevo",
         "Los mismos pasos sobre el archivo nuevo; lo nuevo se ve, no se tapa.",
         "repetir cierre|archivo nuevo", True),
      _v("ver-que-cambio-al-repetir", "Ver qué cambió al repetir",
         "Compara el cierre nuevo con el anterior.", "qué cambió al repetir|comparar cierres")],
     False),
    (35, "sec-relacionar-externa", "Cruzar con una serie externa",
     "Repetir y cruzar", "Cruza tus datos con clima, precios u otra serie por fecha o clave.",
     "Tus datos y la serie externa", "Tus datos con la serie externa al lado",
     "serie externa|cruzar con clima|precios por fecha|relacionar externa",
     [_v("cruzar-por-fecha", "Cruzar por fecha",
         "Cada fila toma el valor externo de su fecha.", "cruzar por fecha|por día", True),
      _v("cruzar-por-clave", "Cruzar por clave",
         "Cada fila toma el valor externo de su clave.", "cruzar por clave|por código")],
     False),
    (36, "sec-informe-direccion", "Informe para enseñar",
     "Análisis e informes", "Un informe con cifras y gráfico, sin pasar la tabla entera.",
     "Una tabla ya preparada", "Informe listo para enseñar o guardar congelado",
     "informe para enseñar|informe dirección|resumen para enseñar|dashboard",
     [_v("informe-con-grafico", "Informe con gráfico",
         "Cifras resumidas y gráfico, con su tabla exacta detrás.",
         "informe con gráfico|con gráfico", True),
      _v("informe-en-texto", "Informe en texto con cifras",
         "Texto con huecos que se rellenan con tus cifras.", "informe en texto|cifras en texto"),
      _v("dashboard-que-se-refresca", "Dashboard que se refresca",
         "Tarjetas que se actualizan al recargar los datos.",
         "dashboard|se refresca")], False),
    (37, "gen-descriptivos-frecuencias", "Cómo es una columna (descriptivos y frecuencias)",
     "Análisis e informes", "Media, mediana, dispersión y cuántos hay de cada valor.",
     "Una tabla ya preparada", "Descriptivos y frecuencias de la columna",
     "cómo es una columna|descriptivos|frecuencias|media y mediana",
     [_v("como-es-una-columna", "Cómo es una columna",
         "Media, mediana, dispersión, cuartiles y extremos.",
         "cómo es|descriptivos columna", True),
      _v("cuantos-de-cada-valor", "Cuántos hay de cada valor",
         "Conteo y porcentaje de cada valor.", "cuántos de cada|frecuencias"),
      _v("valores-raros", "Valores raros o atípicos",
         "Los valores que se salen de lo normal, señalados.",
         "valores raros|atípicos|outliers")], False),
    (38, "gen-estadistica-comparada", "Comparar grupos y relaciones (estadística)",
     "Análisis e informes", "¿Difieren los grupos? ¿Se relacionan dos cantidades?",
     "Una tabla ya preparada", "Contraste con R y su código visible; sin R, ámbar honesto",
     "estadística|comparar grupos|correlación|regresión|chi-cuadrado",
     [_v("comparar-dos-grupos", "Comparar dos grupos",
         "¿Difieren dos grupos? Contraste y tamaño del efecto.",
         "comparar dos grupos|difieren", True),
      _v("dependen-dos-categorias", "Dependen dos categorías",
         "Tabla de contingencia: ¿dependen dos categorías?",
         "contingencia|dependen categorías"),
      _v("se-relacionan-dos-cantidades", "Se relacionan dos cantidades",
         "Correlación con su intervalo.", "correlación|se relacionan"),
      _v("cuanto-influye-una-en-otra", "Cuánto influye una en otra",
         "Regresión lineal con residuos a la vista.", "regresión|cuánto influye")], False),
]

PLANTILLAS_GENERALES: tuple[dict, ...] = tuple(
    {
        "id": id_,
        "numero_inventario": numero,
        "nombre": nombre,
        "sector": "General",
        "familia": familia,
        "descripcion": descripcion,
        "necesitas": necesitas,
        "obtienes": obtienes,
        "palabras": [p.strip() for p in palabras.split("|") if p.strip()],
        "selector_variantes": "visible",
        "variantes": variantes,
        "ajuste_columnas": _ajuste_columnas() if ajuste else None,
        "estado": (
            "plantilla_existente_pasa_a_general" if id_.startswith("sec-")
            else "sin_plantilla_hoy"
        ),
    }
    for numero, id_, nombre, familia, descripcion, necesitas, obtienes, palabras, variantes, ajuste
    in _BASES
)

_BASE_POR_ID = {p["id"]: p for p in PLANTILLAS_GENERALES}

# 21 sectoriales existentes -> base (primera del inventario) + variante
# preseleccionada de su caso; el resto de bases del inventario, declaradas.
# (id, nombre, sector, base_id, variante_id, bases_secundarias, palabras)
_SECTORIALES = [
    ("conciliar-banco-facturas", "Conciliar banco con facturas", "Autónomo y gestoría",
     "gen-juntar-dos-archivos", "solo-coincidencias", [],
     "banco|conciliar|extracto|facturas|cobros|pagos|descuadre"),
    ("resumen-trimestral-autonomo", "Resumen trimestral del autónomo", "Autónomo y gestoría",
     "sec-serie-temporal", "evolucion-por-trimestre", ["sec-agrupar-total"],
     "trimestre|iva|autónomo|impuestos|gestoría"),
    ("ventas-stock-tienda", "Ventas y stock de tienda", "Comercio",
     "sec-agrupar-total", "total-por-grupo", ["gen-traer-datos-otra-lista"],
     "tienda|ventas|stock|inventario|reposición"),
    ("pedidos-tienda-online", "Pedidos de tienda online", "Comercio",
     "sec-serie-temporal", "evolucion-mes-a-mes", ["sec-agrupar-total"],
     "pedidos|online|ecommerce|canal|ventas"),
    ("informe-mensual-agencia", "Informe mensual de agencia", "Agencia y marketing",
     "sec-agrupar-total", "total-por-grupo", ["gen-columna-calculada"],
     "agencia|campañas|marketing|cpa|roas|clientes"),
    ("food-cost-restaurante", "Food cost de restaurante", "Hostelería",
     "sec-reponer-fabricar", "coste-de-receta", ["sec-ratio-rendimiento"],
     "restaurante|food cost|platos|cocina|margen"),
    ("control-economico-obra", "Control económico de obra", "Construcción",
     "sec-agrupar-total", "total-por-grupo", ["gen-columna-calculada"],
     "obra|construcción|certificaciones|presupuesto|desviación"),
    ("cobros-impagos", "Cobros e impagos", "Academia y clínica",
     "sec-vencimientos-proximos", "solo-vencidos", [],
     "impagos|cobros|cuotas|academia|clínica|vencidas"),
    ("consolidar-sedes-analista", "Consolidar ventas de varias sedes", "Empresa y análisis",
     "sec-apilar-archivos", "apilar-con-origen", ["sec-serie-temporal"],
     "sedes|consolidar|analista|mensual|integración"),
    ("descuadres-almacen-distribuidora", "Descuadres de almacén", "Distribución y almacén",
     "gen-traer-datos-otra-lista", "apartar-sin-pareja", ["gen-columna-calculada"],
     "almacén|recuento|descuadre|stock|existencias|inventario"),
    ("leads-portales-inmobiliaria", "Leads de portales sin repetidos", "Inmobiliaria",
     "sec-duplicados-calidad", "solo-repetidos", [],
     "inmobiliaria|leads|portales|clientes|demanda"),
    ("produccion-calidad-fabrica", "Producción y calidad por orden", "Fábrica e industria",
     "sec-agrupar-total", "total-por-grupo", ["sec-ratio-rendimiento"],
     "fábrica|producción|calidad|orden|turno|piezas"),
    ("renovaciones-correduria", "Renovaciones de pólizas", "Seguros",
     "sec-vencimientos-proximos", "proximos-a-vencer", [],
     "correduría|seguros|pólizas|renovaciones|cartera"),
    ("consumo-energia", "Consumo por suministro y mes", "Energía",
     "sec-serie-temporal", "evolucion-mes-a-mes", ["sec-agrupar-total"],
     "energía|consumo|kwh|suministro|contador|lecturas"),
    ("entregas-cooperativa", "Entregas por socio y parcela", "Cooperativa y campo",
     "sec-agrupar-total", "total-por-grupo", ["gen-columna-calculada"],
     "cooperativa|socios|parcela|entregas|campaña"),
    ("ejecucion-presupuestaria-municipal", "Ejecución presupuestaria por capítulo",
     "Administración y municipal", "sec-agrupar-total", "porcentaje-del-total",
     ["gen-columna-calculada"], "municipal|ayuntamiento|presupuesto|ejecución|capítulos"),
    ("horas-rrhh", "Horas por empleado y centro", "Recursos humanos",
     "sec-agrupar-total", "total-por-grupo", [],
     "rrhh|recursos humanos|horas|fichajes|nómina|empleados"),
    ("coste-rutas-transporte", "Coste por camión y ruta", "Transporte y flota",
     "sec-agrupar-total", "total-por-grupo", ["sec-ratio-rendimiento"],
     "transporte|camiones|flota|rutas|kilómetros|combustible"),
    ("ocupacion-alojamiento", "Ocupación e ingresos por mes y canal", "Alojamiento y turismo",
     "sec-serie-temporal", "evolucion-mes-a-mes", ["sec-ratio-rendimiento"],
     "alojamiento|hotel|reservas|habitaciones|ocupación|canal"),
    ("avisos-servicios-tecnicos", "Avisos y reparaciones por técnico", "Servicios técnicos",
     "sec-agrupar-total", "contar-por-grupo", [],
     "servicios técnicos|avisos|reparaciones|técnicos|averías"),
    ("cuotas-comunidades-fincas", "Cuotas pendientes por comunidad", "Administración de fincas",
     "gen-filtrar-filas", "cumplen-todas", ["sec-agrupar-total"],
     "fincas|comunidad de propietarios|cuotas|vecinos|morosos"),
]

MAPA_SECTORIAL_BASE: dict[str, dict] = {
    id_: {
        "plantilla_id": id_,
        "nombre": nombre,
        "sector": sector,
        "base_id": base_id,
        "base_nombre": _BASE_POR_ID[base_id]["nombre"],
        "variante_preseleccionada": variante_id,
        "bases_secundarias": secundarias,
        "palabras": [p.strip() for p in palabras.split("|") if p.strip()],
        "declaracion_base": (
            f"Es {_BASE_POR_ID[base_id]['nombre'].lower()}, con los nombres de tu sector."
        ),
    }
    for id_, nombre, sector, base_id, variante_id, secundarias, palabras in _SECTORIALES
}

# 18 secundarias (son la propia base, pasan a General) + 3 General actuales.
MAPA_SECUNDARIAS_GENERAL_BASE: dict[str, dict] = {
    p["id"]: {
        "plantilla_id": p["id"],
        "nombre": p["nombre"],
        "sector": "General",
        "sector_anterior": "Problemas frecuentes",
        "base_id": p["id"],
        "base_nombre": p["nombre"],
        "variante_preseleccionada": next(
            v["id"] for v in p["variantes"] if v["preseleccionada"]
        ),
        "bases_secundarias": [],
        "palabras": list(p["palabras"]),
    }
    for p in PLANTILLAS_GENERALES
    if p["id"].startswith("sec-")
}
MAPA_SECUNDARIAS_GENERAL_BASE.update({
    "preparar-facturas-vencidas": {
        "plantilla_id": "preparar-facturas-vencidas",
        "nombre": "Preparar facturas vencidas", "sector": "General",
        "sector_anterior": "General", "base_id": "sec-vencimientos-proximos",
        "base_nombre": _BASE_POR_ID["sec-vencimientos-proximos"]["nombre"],
        "variante_preseleccionada": "solo-vencidos", "bases_secundarias": [],
        "palabras": ["facturas", "vencidas", "cobros"],
    },
    "preparar-clientes-sin-repetidos": {
        "plantilla_id": "preparar-clientes-sin-repetidos",
        "nombre": "Preparar la lista de clientes sin repetidos", "sector": "General",
        "sector_anterior": "General", "base_id": "sec-duplicados-calidad",
        "base_nombre": _BASE_POR_ID["sec-duplicados-calidad"]["nombre"],
        "variante_preseleccionada": "solo-repetidos", "bases_secundarias": [],
        "palabras": ["clientes", "duplicados", "correo", "limpiar"],
    },
    "gen-limpiar-excel": {
        "plantilla_id": "gen-limpiar-excel",
        "nombre": "Limpiar un Excel", "sector": "General",
        "sector_anterior": "General", "base_id": "sec-duplicados-calidad",
        "base_nombre": _BASE_POR_ID["sec-duplicados-calidad"]["nombre"],
        "variante_preseleccionada": "repetidos-e-imposibles",
        "bases_secundarias": ["sec-variantes-limpieza", "sec-texto-a-numeros"],
        "palabras": ["limpiar un excel", "limpiar excel", "excel sucio",
                     "arreglar excel", "limpiar hoja", "hoja de cálculo",
                     "archivo excel", "excel"],
    },
    "gen-hacer-grafico": {
        "plantilla_id": "gen-hacer-grafico",
        "nombre": "Hacer un gráfico de tus datos", "sector": "General",
        "sector_anterior": "General", "base_id": "sec-informe-direccion",
        "base_nombre": _BASE_POR_ID["sec-informe-direccion"]["nombre"],
        "variante_preseleccionada": "informe-con-grafico",
        "bases_secundarias": ["sec-agrupar-total"],
        "palabras": ["hacer un gráfico", "gráfico de tus datos", "gráfico",
                     "gráfico de barras", "gráfica", "enseñar un gráfico"],
    },
    "preparar-inventario": {
        "plantilla_id": "preparar-inventario",
        "nombre": "Preparar el inventario para revisar", "sector": "General",
        "sector_anterior": "General", "base_id": "gen-columna-calculada",
        "base_nombre": _BASE_POR_ID["gen-columna-calculada"]["nombre"],
        "variante_preseleccionada": "calcular-con-columnas",
        "bases_secundarias": ["gen-filtrar-filas"],
        "palabras": ["inventario", "stock", "almacén"],
    },
})

# 50 preguntas exactas: (familia, pregunta, detalle, evidencia resumida,
# estado_hoy, estado destino, destino_tipo, destino nombre o base_id, nota)
_PREGUNTAS = [
    ("Resumir y describir", "¿Cómo es esta columna?",
     "media, mediana, dispersión, cuartiles, extremos",
     "jamovi Exploration; JASP Descriptives", "pieza", "pieza", "pieza", "Descriptivos", ""),
    ("Resumir y describir", "¿Cuántos hay de cada valor y qué %?", "",
     "jamovi/JASP Frequencies", "pieza", "pieza", "pieza", "Frecuencias", ""),
    ("Resumir y describir", "¿Cuál es el total/media por grupo, sede o mes?", "",
     "Power BI Group by; Alteryx Summarize", "pieza", "pieza", "pieza",
     "Agrupar y resumir", ""),
    ("Resumir y describir", "¿Qué parte del total es cada grupo?", "",
     "Tableau % of total", "pieza", "variante", "variante",
     "Agrupar y resumir: porcentaje del total", ""),
    ("Resumir y describir", "¿Cuáles son los N mayores/menores?", "",
     "Excel filtros Top 10; Tableau Top N", "nodo_trabajo", "plantilla", "plantilla",
     "gen-ranking-n-primeros", "Hoy: ordenar + primeras filas."),
    ("Resumir y describir", "¿Hay valores raros o atípicos?", "",
     "JASP raincloud/boxplot; SPSS Explore", "pieza", "variante", "variante",
     "Descriptivos: valores raros", "Gráfico de caja y descriptivos."),
    ("Resumir y describir", "¿Cómo se reparte, es normal?", "histograma/densidad",
     "jamovi Exploration plots", "pieza", "variante", "variante",
     "Gráfico de investigación: histograma/densidad", ""),
    ("Comparar", "¿Difieren dos grupos?", "t/Mann-Whitney, efecto Cohen",
     "jamovi T-Tests; JASP T-Tests", "pieza", "pieza", "pieza", "Comparar grupos", ""),
    ("Comparar", "¿Difieren más de dos grupos?", "ANOVA y post-hoc",
     "jamovi/JASP ANOVA", "solo_codigo_r", "variante", "variante",
     "Comparar grupos: más de dos (ANOVA)", "Hueco de pieza hoy."),
    ("Comparar", "¿Cambió antes/después en los mismos?", "pareadas",
     "jamovi/JASP Paired T-Test", "solo_codigo_r", "variante", "variante",
     "Comparar grupos: pareadas", "Hueco de pieza hoy; emparejar por clave."),
    ("Comparar", "¿Difiere de un valor de referencia?", "una muestra",
     "JASP One Sample T-Test", "solo_codigo_r", "variante", "variante",
     "Comparar grupos: contra referencia", ""),
    ("Comparar", "¿Son equivalentes dentro de un margen?", "TOST",
     "JASP Equivalence T-Tests", "solo_codigo_r", "variante", "variante",
     "Comparar grupos: equivalencia TOST", "El margen lo pone el usuario, sin defecto."),
    ("Comparar", "¿Comparar ajustando por otra variable?", "ANCOVA",
     "JASP ANOVA ANCOVA", "solo_codigo_r", "variante", "variante",
     "Comparar grupos: ajustando (ANCOVA)", ""),
    ("Comparar", "¿Varias respuestas a la vez?", "MANOVA",
     "JASP MANOVA", "solo_codigo_r", "variante", "variante",
     "Comparar grupos: varias respuestas (MANOVA)", ""),
    ("Comparar", "¿Grupos dentro de centros/personas?", "mixtos",
     "JASP Mixed Models; módulo jamovi", "solo_codigo_r", "pieza", "pieza",
     "Modelos mixtos (intercepto por grupo)", "Paquete CRAN fijado: lme4."),
    ("Relacionar y predecir", "¿Se relacionan dos cantidades?",
     "Pearson/Spearman + intervalo", "jamovi Regression correlation",
     "pieza", "pieza", "pieza", "Correlación", ""),
    ("Relacionar y predecir", "¿Cuánto influye X en Y?", "regresión lineal, residuos",
     "jamovi/JASP Linear Regression", "pieza", "pieza", "pieza", "Regresión lineal", ""),
    ("Relacionar y predecir", "¿Qué hace probable que sí/no?", "logística",
     "JASP Logistic Regression", "solo_codigo_r", "variante", "variante",
     "Regresión: logística sí/no", "Hueco de pieza hoy."),
    ("Relacionar y predecir", "¿Conteos o tasas?", "Poisson/GLM",
     "JASP GLM", "solo_codigo_r", "variante", "variante",
     "Regresión: conteos/tasas Poisson", ""),
    ("Relacionar y predecir", "¿Efecto a través de otra variable?",
     "mediación/moderación", "JASP PROCESS; módulos jamovi",
     "solo_codigo_r", "pieza", "pieza", "Mediación",
     "Moderación: variante de Regresión con interacción."),
    ("Relacionar y predecir", "¿Segmentos naturales de clientes?", "clustering",
     "JASP Machine Learning; Alteryx clustering", "solo_codigo_r", "pieza", "pieza",
     "Segmentos (clustering)", "Hueco de pieza hoy."),
    ("Relacionar y predecir", "¿Clasificar/predecir con reglas?",
     "árbol, random forest", "JASP ML; KNIME", "solo_codigo_r", "pieza", "pieza",
     "Predecir/clasificar (árbol)", "Random forest: variante con ranger fijado."),
    ("Relacionar y predecir", "¿Dimensiones ocultas de una encuesta?", "PCA/factorial",
     "jamovi Factor; JASP Factor", "solo_codigo_r", "pieza", "pieza",
     "PCA (resumir columnas)", "Factorial: comodín declarado «Mi código R»."),
    ("Relacionar y predecir", "¿La escala mide bien?",
     "fiabilidad alfa/ICC/Bland-Altman", "JASP Reliability; jamovi Factor",
     "solo_codigo_r", "pieza", "pieza", "¿Mide bien? (alfa)",
     "ICC y Bland-Altman: variantes suyas."),
    ("Proporciones y conteos", "¿Dependen dos categorías?", "chi-cuadrado/Fisher",
     "jamovi Frequencies; JASP Contingency", "pieza", "pieza", "pieza",
     "Tabla de contingencia", ""),
    ("Proporciones y conteos", "¿La proporción difiere de lo esperado?", "binomial",
     "JASP Binomial Test", "solo_codigo_r", "variante", "variante",
     "Frecuencias: proporción vs esperado", ""),
    ("Proporciones y conteos", "¿A/B cuál convierte más?", "",
     "JASP A/B Test", "solo_codigo_r", "variante", "variante",
     "Contingencia: A/B", ""),
    ("Proporciones y conteos", "¿Cambió la proporción antes/después?", "McNemar",
     "jamovi Frequencies", "solo_codigo_r", "variante", "variante",
     "Pareadas categóricas: McNemar", "Emparejar por clave."),
    ("Proporciones y conteos", "Intervalo de una proporción", "",
     "esci/JASP estimación", "solo_codigo_r", "variante", "variante",
     "Frecuencias: intervalo de proporción", ""),
    ("Tiempo y previsión", "¿Cómo evoluciona y qué viene?",
     "tendencia/estacional/previsión con intervalo", "R forecast; Power BI forecast",
     "pieza", "pieza", "pieza", "Serie temporal", ""),
    ("Tiempo y previsión", "¿ARIMA/estacionariedad/espectral?", "",
     "JASP Time Series", "solo_codigo_r", "variante", "variante",
     "Serie temporal: previsión ARIMA", "Intervalo siempre, nunca cifra única."),
    ("Tiempo y previsión", "¿Cuánto tardan en irse/fallar?",
     "supervivencia Kaplan-Meier/Cox", "JASP Survival; R survival",
     "solo_codigo_r", "pieza", "pieza", "Supervivencia (cuánto dura hasta que…)", ""),
    ("Tiempo y previsión", "¿Acumulado/media móvil/variación %?", "",
     "Tableau running total; Power BI DAX", "nodo_trabajo", "plantilla", "plantilla",
     "gen-acumulado-media-movil", ""),
    ("Calidad, auditoría y control", "¿El proceso está bajo control?",
     "gráficos de control/capacidad", "Minitab; JASP Quality Control",
     "solo_codigo_r", "pieza", "pieza", "Control de proceso", "Hueco hoy."),
    ("Calidad, auditoría y control", "¿Cifras inventadas?", "ley de Benford",
     "JASP Audit", "solo_codigo_r", "pieza", "pieza", "Auditoría de datos (Benford)",
     "Salida «revisar», nunca «fraude»."),
    ("Calidad, auditoría y control", "¿Muestra de auditoría y plan?",
     "acceptance sampling", "JASP Audit", "solo_codigo_r", "pieza", "pieza",
     "Muestra de auditoría", ""),
    ("Calidad, auditoría y control", "¿Cuántos necesito para detectar el efecto?",
     "potencia/tamaño muestral", "JASP Power; módulo jamovi",
     "solo_codigo_r", "variante", "variante", "Comparar grupos: potencia/tamaño", ""),
    ("Síntesis de estudios", "¿Qué dicen varios estudios juntos?",
     "meta-análisis, forest/funnel", "JASP Meta-Analysis",
     "solo_codigo_r", "pieza", "pieza", "Meta-análisis", "Paquete CRAN fijado: metafor."),
    ("Síntesis de estudios", "¿Evidencia bayesiana a favor/en contra?", "Bayes factor",
     "JASP Bayesian", "solo_codigo_r", "comodin", "comodin", "Mi código R",
     "Comodín declarado: la prior es la decisión, sin defecto seguro."),
    ("Informes y gráficos",
     "Gráfico barras/línea/dispersión/caja/histograma con tabla exacta detrás", "",
     "Tableau/Power BI/ggplot2", "pieza", "pieza", "pieza", "Gráfico", ""),
    ("Informes y gráficos", "Informe con cifras en texto que se actualizan", "",
     "Quarto; jamovi tablas APA vivas", "pieza", "pieza", "pieza", "Texto con huecos", ""),
    ("Informes y gráficos", "Dashboard que se refresca al recargar datos", "",
     "Power BI/Tableau/Metabase", "pieza", "pieza", "pieza", "Enviar a dashboard", ""),
    ("Informes y gráficos", "Mapa por zona", "",
     "Tableau/Power BI mapas; Alteryx spatial", "hueco_declarado", "comodin", "comodin",
     "Mi código R", "Hueco de datos: sin cartografía ni licencias hoy; no se promete."),
    ("Informes y gráficos", "Red de relaciones entre variables/personas", "",
     "JASP Network", "solo_codigo_r", "pieza", "pieza", "Gráfico de red",
     "Paquete CRAN fijado: igraph (fuera de los 17 del catálogo cerrado inicial)."),
    ("Preparación guiada que alimenta el análisis", "¿Qué filas faltan de las esperadas?",
     "anti-join/esperadas", "Alteryx Join unmatched; Power Query anti-join",
     "nodo_trabajo", "plantilla", "plantilla", "gen-combinaciones-esperadas",
     "También sec-sin-pareja."),
    ("Preparación guiada que alimenta el análisis",
     "¿Nombres casi iguales son el mismo?", "matching difuso",
     "SSIS Fuzzy Lookup; Talend tFuzzyMatch", "nodo_trabajo", "plantilla", "plantilla",
     "gen-buscar-parecidos", "El nodo propone, no fusiona solo."),
    ("Preparación guiada que alimenta el análisis", "¿Qué cambió entre dos meses?",
     "SCD2", "Pentaho Dimension Lookup; dbt snapshots",
     "nodo_trabajo", "plantilla", "plantilla", "gen-comparar-dos-archivos", ""),
    ("Preparación guiada que alimenta el análisis", "¿Precio que valía en la fecha?",
     "as-of", "Alteryx/KNIME fecha vigente", "nodo_trabajo", "plantilla", "plantilla",
     "gen-valor-vigente-fecha", ""),
    ("Preparación guiada que alimenta el análisis", "¿Repartir un total por peso?",
     "prorrateo", "Excel/Alteryx fórmula", "nodo_trabajo", "plantilla", "plantilla",
     "sec-prorrateo-reparto", ""),
    ("Preparación guiada que alimenta el análisis",
     "¿Repetir el cierre por cliente/sede?", "macro/parámetros",
     "Alteryx Batch Macro; KNIME componentes", "nodo_trabajo", "plantilla", "plantilla",
     "sec-repetir-por-grupo", ""),
]

PREGUNTAS_GUIADAS: tuple[dict, ...] = tuple(
    {
        "id": f"pregunta-{i:02d}",
        "numero": i,
        "familia": familia,
        "pregunta": pregunta,
        "detalle": detalle,
        "evidencia": evidencia,
        "estado_hoy": estado_hoy,
        "estado": estado,
        "destino_tipo": destino_tipo,
        "destino": destino,
        "plantilla_base_id": destino if destino in _BASE_POR_ID else None,
        "nota": nota,
        "sin_r": "Sin R no hay contraste ni intervalo inventado: parcial en ámbar.",
    }
    for i, (familia, pregunta, detalle, evidencia, estado_hoy, estado, destino_tipo,
            destino, nota) in enumerate(_PREGUNTAS, start=1)
)

# 16 problemas de análisis/informes: agrupan las 29 preguntas no nombradas
# ya por una base (ver derivación en el docstring del módulo).
_ANALISIS = [
    ("Más de dos grupos: ¿cuáles difieren?", "Comparar", [9], "variante"),
    ("Comparar ajustando, varias respuestas o grupos dentro de centros",
     "Comparar", [13, 14, 15], "variante_o_pieza"),
    ("Antes y después en los mismos", "Comparar", [10], "variante"),
    ("Contra un valor de referencia o equivalentes en un margen",
     "Comparar", [11, 12], "variante"),
    ("Qué hace probable que sí/no, y conteos o tasas",
     "Relacionar y predecir", [18, 19], "variante"),
    ("Efecto a través de otra variable o que depende de otra",
     "Relacionar y predecir", [20], "pieza_o_variante"),
    ("Segmentos naturales de clientes", "Relacionar y predecir", [21], "pieza"),
    ("Clasificar y predecir con reglas", "Relacionar y predecir", [22], "pieza"),
    ("Encuesta: dimensiones ocultas y si la escala mide bien",
     "Relacionar y predecir", [23, 24], "pieza"),
    ("Proporción contra lo esperado y su intervalo",
     "Proporciones y conteos", [26, 29], "variante"),
    ("A/B: cuál convierte más, y cambio de proporción antes/después",
     "Proporciones y conteos", [27, 28], "variante"),
    ("Evolución con previsión y serie avanzada", "Tiempo y previsión", [30, 31],
     "pieza_o_variante"),
    ("Cuánto tarda en irse o fallar", "Tiempo y previsión", [32], "pieza"),
    ("Proceso bajo control y capacidad", "Calidad, auditoría y control", [34], "pieza"),
    ("Auditoría de cifras, muestra y cuántos necesito",
     "Calidad, auditoría y control", [35, 36, 37], "pieza_o_variante"),
    ("Varios estudios juntos, Bayes, mapa por zona y red de relaciones",
     "Síntesis e informes", [38, 39, 43, 44], "pieza_y_comodin_declarado"),
]

PROBLEMAS_FASE2: tuple[dict, ...] = tuple(
    [
        {
            "id": f"prob-op-{p['numero_inventario']:02d}",
            "nombre": p["nombre"],
            "familia": p["familia"],
            "origen": "inventario_operaciones",
            "plantilla_base_id": p["id"],
            "pregunta_id": None,
            "pregunta_ids": [],
            "estado": p["estado"],
        }
        for p in PLANTILLAS_GENERALES
    ]
    + [
        {
            "id": f"prob-analisis-{i:02d}",
            "nombre": nombre,
            "familia": familia,
            "origen": "preguntas_guiadas_analisis_informes",
            "plantilla_base_id": "gen-estadistica-comparada",
            "pregunta_id": f"pregunta-{numeros[0]:02d}",
            "pregunta_ids": [f"pregunta-{n:02d}" for n in numeros],
            "estado": estado,
        }
        for i, (nombre, familia, numeros, estado) in enumerate(_ANALISIS, start=1)
    ]
)

# Catálogo cerrado R: 17 entradas CRAN (dos agrupan pareja de paquetes:
# lme4+lmerTest y sf+ggplot2, como en la tabla fuente) + 6 recomendados
# que viajan con R. Versión y SHA-256 NO se inventan: se fijan contra
# CRAN oficial al cerrar cada tanda.
_RIESGO_GPL = (
    "pendiente_dictamen_judicial: mayoría GPL; uso como proceso externo "
    "Rscript sin enlazar código en la app, avisos/licencias incluidos, "
    "descarga de CRAN oficial con consentimiento y sin redistribución "
    "propia; no afirmar compatibilidad EUPL-1.2 sin dictamen"
)
_RIESGO_MIT = (
    "licencia permisiva típica; registrar licencia exacta y avisos al "
    "fijar contra CRAN, dentro del mismo dictamen del catálogo"
)
_CRAN = [
    ("emmeans", ["emmeans"], ["post-hoc y medias ajustadas ANOVA/ANCOVA/mixtos"], "GPL-2/3"),
    ("lme4 + lmerTest", ["lme4", "lmerTest"], ["mixtos guiados con p"], "GPL-2/3"),
    ("psych", ["psych"], ["factorial exploratorio", "fiabilidad alfa/omega", "ICC"],
     "GPL-2/3"),
    ("forecast", ["forecast"], ["ARIMA/ETS automático con intervalo"], "GPL-3"),
    ("ranger", ["ranger"], ["random forest rápido"], "GPL-3"),
    ("pROC", ["pROC"], ["ROC/AUC logística"], "GPL-3"),
    ("mediation", ["mediation"], ["mediación/moderación guiada"], "GPL-2/3"),
    ("survey", ["survey"], ["encuestas con diseño declarado"], "GPL-2/3"),
    ("metafor", ["metafor"], ["meta-análisis forest/funnel"], "GPL-2/3"),
    ("qcc", ["qcc"], ["control de proceso y capacidad"], "GPL-2/3"),
    ("sf + ggplot2", ["sf", "ggplot2"], ["mapa coropletas", "gráficos"],
     "GPL-2/MIT (sf), MIT (ggplot2)"),
    ("BayesFactor", ["BayesFactor"], ["factor de Bayes simple, prior declarado"], "GPL-2"),
    ("TOSTER", ["TOSTER"], ["equivalencia guiada"], "GPL-3"),
    ("jfa", ["jfa"], ["muestreo de auditoría"], "GPL-3"),
    ("effectsize", ["effectsize"], ["tamaños de efecto unificados"], "MIT"),
    ("irr", ["irr"], ["acuerdo entre evaluadores kappa/ICC"], "GPL-2/3"),
    ("FactoMineR", ["FactoMineR"], ["PCA/factorial con gráficos"], "GPL-2/3"),
]
_RECOMENDADOS = [
    ("survival", ["supervivencia Kaplan-Meier/Cox"]),
    ("cluster", ["clustering"]),
    ("MASS", ["sobredispersión", "LDA"]),
    ("rpart", ["árbol de decisión"]),
    ("nnet", ["red neuronal simple / multinomial"]),
    ("boot", ["bootstrap (mediación)"]),
]

PAQUETES_R_CERRADO: tuple[dict, ...] = tuple(
    [
        {
            "nombre": nombre,
            "paquetes": paquetes,
            "origen": "cran",
            "piezas": piezas,
            "licencia_tipica": licencia,
            "version": None,
            "sha256": None,
            "estado": "pendiente_fijar_contra_cran",
            "riesgo_legal": _RIESGO_MIT if licencia == "MIT" else _RIESGO_GPL,
            "dictamen_pendiente": True,
            "nota": (
                "Alternativa declarada en la fuente: fable; se fija una al cerrar la tanda."
                if nombre == "forecast" else
                "Binario oficial CRAN Windows/macOS verificado al fijar; nunca fuente ni Rtools."
            ),
        }
        for nombre, paquetes, piezas, licencia in _CRAN
    ]
    + [
        {
            "nombre": nombre,
            "paquetes": [nombre],
            "origen": "recomendado_que_viaja_con_r",
            "piezas": piezas,
            "licencia_tipica": None,
            "version": None,
            "sha256": None,
            "estado": "viaja_con_r_sin_descarga",
            "riesgo_legal": (
                "viaja con la instalación oficial de R; licencia exacta a "
                "registrar con la versión de R fijada, sin descarga extra"
            ),
            "dictamen_pendiente": True,
            "nota": "Cero descarga extra; declararlo y probarlo en Windows.",
        }
        for nombre, piezas in _RECOMENDADOS
    ]
)

# fmt: on


def _sin_acentos(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto.lower()) if not unicodedata.combining(c)
    ).strip()


def filtros_catalogo(sectores=()) -> list[str]:
    """Filtros del catálogo: Todos, General segunda, después los sectores.

    ``sectores`` son los sectores existentes en su orden; se retiran
    duplicados y los antiguos «Todos», «General» y «Problemas frecuentes»
    (las secundarias pasan a General).
    """
    salida = ["Todos", "General"]
    for sector in sectores or ():
        if not isinstance(sector, str):
            raise TypeError(f"sector debe ser texto, no {type(sector).__name__}")
        limpio = sector.strip()
        if (
            limpio
            and _sin_acentos(limpio)
            not in {
                "todos",
                "general",
                "problemas frecuentes",
            }
            and limpio not in salida
        ):
            salida.append(limpio)
    return salida


def _preseleccionada(base: dict) -> dict:
    return next(v for v in base["variantes"] if v["preseleccionada"])


def _tarea_contextualizada(plantilla_id: str) -> dict | None:
    """Tarea del registro canónico si el id es contextualizada."""
    from etlmaster.registro_tareas import tarea_por_id

    return tarea_por_id(plantilla_id)


def metadatos_plantilla(plantilla_id: str) -> dict:
    """Metadatos de una base general, sectorial, secundaria o General actual.

    Las sectoriales contextualizadas del registro de tareas (id
    ``ctx-…``) llevan tipo ``sector_contextualizada``, sus preguntas
    simples y su mapeo de columnas, sobre la base de su patrón.
    """
    tarea = _tarea_contextualizada(plantilla_id)
    if tarea is not None:
        from etlmaster.plantillas import plantilla_por_id
        from etlmaster.registro_tareas import preguntas_tarea

        base = _BASE_POR_ID[tarea["base_id"]]
        variante = next(v for v in base["variantes"] if v["id"] == tarea["variante_id"])
        real = plantilla_por_id(plantilla_id) or {}
        return {
            "plantilla_id": plantilla_id,
            "nombre": tarea["nombre"],
            "tipo": "sector_contextualizada",
            "sector": tarea["sector"],
            "base_id": base["id"],
            "base_nombre": base["nombre"],
            "descripcion": real.get("descripcion", base["descripcion"]),
            "necesitas": real.get("necesitas", base["necesitas"]),
            "obtienes": real.get("obtienes", base["obtienes"]),
            "palabras": [
                tarea["nombre"],
                tarea["sector"],
                tarea["salida"],
                tarea["errores_tipicos"],
                *tarea["frases_intencion"],
            ],
            "selector_variantes": "visible",
            "variantes": deepcopy(base["variantes"]),
            "ajustes": [deepcopy(base["ajuste_columnas"])] if base["ajuste_columnas"] else [],
            "ajuste_columnas": deepcopy(base["ajuste_columnas"]),
            "variante_preseleccionada": tarea["variante_id"],
            "variante_preseleccionada_nombre": variante["nombre"],
            "preguntas": preguntas_tarea(tarea),
            "mapeo_columnas": real.get("mapeo_columnas", {}),
            "tarea_id": tarea["id"],
            "frecuencia": tarea["frecuencia"],
            "errores_tipicos": tarea["errores_tipicos"],
        }
    if plantilla_id in _BASE_POR_ID:
        base = _BASE_POR_ID[plantilla_id]
        tipo, sector, variante_id = "general", "General", _preseleccionada(base)["id"]
        nombre, palabras = base["nombre"], base["palabras"]
    elif plantilla_id in MAPA_SECTORIAL_BASE:
        mapa = MAPA_SECTORIAL_BASE[plantilla_id]
        base, tipo = _BASE_POR_ID[mapa["base_id"]], "sector"
        sector, variante_id = mapa["sector"], mapa["variante_preseleccionada"]
        nombre, palabras = mapa["nombre"], mapa["palabras"]
    elif plantilla_id in MAPA_SECUNDARIAS_GENERAL_BASE:
        mapa = MAPA_SECUNDARIAS_GENERAL_BASE[plantilla_id]
        base, tipo = _BASE_POR_ID[mapa["base_id"]], "general"
        sector, variante_id = "General", mapa["variante_preseleccionada"]
        nombre, palabras = mapa["nombre"], mapa["palabras"]
    else:
        raise KeyError(f"plantilla desconocida: {plantilla_id!r}")
    variante = next(v for v in base["variantes"] if v["id"] == variante_id)
    return {
        "plantilla_id": plantilla_id,
        "nombre": nombre,
        "tipo": tipo,
        "sector": sector,
        "base_id": base["id"],
        "base_nombre": base["nombre"],
        "descripcion": base["descripcion"],
        "necesitas": base["necesitas"],
        "obtienes": base["obtienes"],
        "palabras": list(palabras),
        "selector_variantes": "visible",
        "variantes": deepcopy(base["variantes"]),
        "ajustes": [deepcopy(base["ajuste_columnas"])] if base["ajuste_columnas"] else [],
        "ajuste_columnas": deepcopy(base["ajuste_columnas"]),
        "variante_preseleccionada": variante_id,
        "variante_preseleccionada_nombre": variante["nombre"],
        "preguntas": [],
        "mapeo_columnas": {},
        "tarea_id": None,
    }


# Palabras que no buscan nada por sí solas: «a» o «de» no pueden
# devolver medio catálogo por subcadena.
# Sinónimos de negocio que la gente escribe y el catálogo no nombra:
# «impagados», «conciliación bancaria» o «salarios» devolvían cero
# resultados. Van por id de plantilla o de base y solo buscan; no
# cambian la variante preseleccionada ni el nombre exacto.
_PALABRAS_EXTRA_BUSQUEDA: dict[str, tuple[str, ...]] = {
    "cobros-impagos": ("impagados", "morosos", "deudores", "sin pagar"),
    "sec-vencimientos-proximos": (
        "impagados",
        "morosos",
        "proveedores",
        "pagos a proveedores",
        "sin pagar",
        "caducidades",
        "caducidad",
        "fechas de caducidad",
    ),
    "conciliar-banco-facturas": (
        "conciliación bancaria",
        "conciliar banco",
        "extracto bancario",
        "movimientos del banco",
    ),
    "horas-rrhh": ("salarios", "sueldos", "nómina", "personal", "plantilla"),
    "sec-ratio-rendimiento": ("beneficio", "ganancia", "rentabilidad", "objetivos"),
    "sec-duplicados-calidad": (
        "teléfonos",
        "correos electrónicos",
        "datos de contacto",
        "limpiar la lista",
    ),
    "gen-juntar-dos-archivos": (
        "fusionar",
        "fusionar archivos",
        "unir tablas",
    ),
    # «Excel» a secas es Limpiar un Excel, no juntar archivos.
    "gen-limpiar-excel": ("hoja de cálculo", "excel", "xlsx", "archivo excel"),
    "sec-variantes-limpieza": ("tildes", "acentos", "mayúsculas y minúsculas"),
    "gen-calcular-fechas": ("cumpleaños", "edades", "edad", "antigüedad"),
    "sec-arqueo-parcial": ("proveedores", "pagos parciales a proveedores"),
    # Tareas que la gente nombra así y devolvían cero resultados.
    "sec-solapes": ("citas", "agenda", "turnos que se pisan"),
    "avisos-servicios-tecnicos": (
        "garantías",
        "incidencias",
        "tickets",
        "soporte técnico",
    ),
    "gen-columna-calculada": ("descuentos", "comisiones", "precio con descuento"),
    "ventas-stock-tienda": ("devoluciones",),
    "food-cost-restaurante": ("menús", "escandallos"),
    "gen-descriptivos-frecuencias": ("encuestas", "satisfacción"),
}

# Palabras que no buscan nada por sí solas: artículos, pronombres,
# auxiliares y muletillas de quien pide («quiero», «me», «han»,
# «no», «sin»…). No puntúan como token; la frase entera sí sigue
# casando en nombre y variantes («sin pareja», «quién no ha
# pagado»), que es donde «no»/«sin» significan algo.
_PALABRAS_VACIAS_BUSQUEDA = frozenset(
    {
        "a",
        "al",
        "algo",
        "alguien",
        "algun",
        "alguna",
        "algunas",
        "alguno",
        "algunos",
        "ante",
        "antes",
        "asi",
        "aun",
        "aunque",
        "bajo",
        "bien",
        "cada",
        "como",
        "con",
        "contra",
        "cual",
        "cuales",
        "cuando",
        "cuanta",
        "cuantas",
        "cuanto",
        "cuantos",
        "dame",
        "de",
        "del",
        "desde",
        "despues",
        "dime",
        "donde",
        "durante",
        "e",
        "el",
        "ella",
        "ellas",
        "ello",
        "ellos",
        "en",
        "entre",
        "es",
        "esa",
        "esas",
        "ese",
        "eso",
        "esos",
        "esta",
        "estan",
        "estas",
        "este",
        "esto",
        "estos",
        "estoy",
        "fue",
        "fueron",
        "ha",
        "habia",
        "habian",
        "han",
        "hasta",
        "hay",
        "he",
        "hemos",
        "hola",
        "hoy",
        "la",
        "las",
        "le",
        "les",
        "lo",
        "los",
        "mas",
        "me",
        "mi",
        "mis",
        "mucho",
        "mucha",
        "muchas",
        "muchos",
        "muy",
        "necesito",
        "ni",
        "no",
        "nos",
        "nosotros",
        "nuestro",
        "nuestra",
        "o",
        "os",
        "otra",
        "otras",
        "otro",
        "otros",
        "para",
        "pero",
        "poco",
        "poca",
        "por",
        "porque",
        "puedo",
        "que",
        "quien",
        "quienes",
        "quiero",
        "quieres",
        "quisiera",
        "saber",
        "se",
        "segun",
        "ser",
        "si",
        "sin",
        "sobre",
        "solo",
        "sola",
        "solamente",
        "son",
        "su",
        "sus",
        "tambien",
        "te",
        "tengo",
        "tiene",
        "tienen",
        "toda",
        "todas",
        "todo",
        "todos",
        "tras",
        "tu",
        "tus",
        "ultimamente",
        "un",
        "una",
        "unas",
        "uno",
        "unos",
        "ver",
        "vosotros",
        "vs",
        "y",
        "ya",
        "yo",
        "busco",
        "buscar",
        "busca",
        "gustaria",
        "mostrar",
        "muestra",
        "ensenar",
        "ensename",
        "ahora",
        "siempre",
        "nunca",
        "todavia",
        "puede",
        "pueden",
        "podria",
        "podrian",
        "deberia",
        "deberian",
        "nadie",
        "demas",
        "hace",
        "hacen",
    }
)

# Tope de palabras que puntúan: buscar es una frase, no un documento.
_MAX_TOKENS_BUSQUEDA = 24
# Corte de la cola: la interfaz pinta 10 y «ver más» despliega el
# resto; el backend no devuelve cientos de tarjetas de ruido.
_MAX_RESULTADOS_BUSQUEDA = 50


@lru_cache(maxsize=8192)
def _normalizar_busqueda(texto: str) -> str:
    """Sin acentos, puntuación a espacio y espacios colapsados."""
    sin_acentos = _sin_acentos(texto)
    limpio = "".join(c if c.isalnum() else " " for c in sin_acentos)
    return " ".join(limpio.split())


@lru_cache(maxsize=32768)
def _raiz_palabra(palabra: str) -> str:
    """Raíz ligera en español: faltan/faltas/falta -> falt.

    La persona habla con verbos y el catálogo nombra con sustantivos.
    Se recortan sufijos verbales y derivativos de más largo a más
    corto, sin bajar de tres letras. No es un lematizador: «archivo»
    y «archivado» comparten raíz, pero el acierto exacto pesa más
    que el de raíz, así que el nombre exacto sigue mandando.
    """
    raiz = palabra
    # Pronombre pegado al infinitivo/gerundio: «dejarlo», «tirarlo»,
    # «venderlas», «dejándolo» buscan como el verbo solo. La base ha
    # de parecer infinitivo de verdad («parte»/«suerte» no se tocan).
    for clitico in ("los", "las", "les", "nos", "lo", "la", "le", "me", "te", "se", "os"):
        if not raiz.endswith(clitico):
            continue
        base = raiz[: -len(clitico)]
        if (
            (len(base) >= 4 and base.endswith(("ar", "ir")))
            or (len(base) >= 5 and base.endswith("er"))
            or (len(base) >= 6 and base.endswith(("ando", "iendo")))
        ):
            raiz = base
        break
    if len(raiz) > 4 and raiz.endswith("ces"):
        raiz = raiz[:-3] + "z"
    for sufijo in (
        "aciones",
        "acion",
        "amientos",
        "amiento",
        "imientos",
        "imiento",
        "idades",
        "idad",
        "ables",
        "able",
        "ibles",
        "ible",
        "mente",
        "adores",
        "adoras",
        "ador",
        "adora",
        "ando",
        "iendo",
        "ados",
        "adas",
        "ado",
        "ada",
        "idos",
        "idas",
        "ido",
        "ida",
        "aron",
        "aban",
        "aste",
        "ar",
        "er",
        "ir",
        "an",
        "en",
    ):
        # «publicable»/«comparable» comparten raíz con el verbo;
        # «rentable»/«contable» no se fuerzan a «renta»/«contar».
        minimo = 5 if sufijo in ("ables", "able", "ibles", "ible") else 3
        if raiz.endswith(sufijo) and len(raiz) - len(sufijo) >= minimo:
            raiz = raiz[: -len(sufijo)]
            break
    if len(raiz) > 4 and raiz.endswith("es"):
        raiz = raiz[:-2]
    elif len(raiz) > 3 and raiz.endswith("s"):
        raiz = raiz[:-1]
    if len(raiz) > 3 and raiz[-1] in "aeo":
        raiz = raiz[:-1]
    # Ortografía c/qu ante e: «caduque» y «busque» son «caduc»/«busc».
    if raiz.endswith("qu"):
        raiz = raiz[:-2] + "c"
    return raiz


@lru_cache(maxsize=1)
def _conceptos_intencion() -> tuple[dict[str, frozenset[int]], dict[str, frozenset[int]]]:
    """Conceptos de sinónimos del registro, por palabra y por raíz.

    Una sola fuente: ``GRUPOS_SINONIMOS_INTENCION`` de
    ``registro_tareas``. «pagado» y «debe» comparten concepto;
    «faltan» y «ausencias» también.
    """
    from etlmaster.registro_tareas import GRUPOS_SINONIMOS_INTENCION

    por_palabra: dict[str, set[int]] = {}
    por_raiz: dict[str, set[int]] = {}
    for indice, grupo in enumerate(GRUPOS_SINONIMOS_INTENCION):
        for palabra in grupo:
            for token in _normalizar_busqueda(palabra).split():
                por_palabra.setdefault(token, set()).add(indice)
                por_raiz.setdefault(_raiz_palabra(token), set()).add(indice)
    return (
        {k: frozenset(v) for k, v in por_palabra.items()},
        {k: frozenset(v) for k, v in por_raiz.items()},
    )


@lru_cache(maxsize=32768)
def _conceptos_token(token: str) -> frozenset[int]:
    por_palabra, por_raiz = _conceptos_intencion()
    return por_palabra.get(token, frozenset()) | por_raiz.get(_raiz_palabra(token), frozenset())


def _recortar_busqueda(texto: str) -> str:
    """Tope de longitud sin partir la última palabra («fa» no busca)."""
    if len(texto) <= 2000:
        return texto
    return texto[:2000].rsplit(" ", 1)[0]


def _tokens_busqueda(frase_normalizada: str) -> list[str]:
    """Tokens que puntúan: sin vacías, sin repetir, con tope."""
    tokens: list[str] = []
    for token in frase_normalizada.split():
        if len(token) < 2 or token in _PALABRAS_VACIAS_BUSQUEDA:
            continue
        if token not in tokens:
            tokens.append(token[:64])
            if len(tokens) >= _MAX_TOKENS_BUSQUEDA:
                break
    return tokens


@lru_cache(maxsize=8192)
def _formas_palabra(palabra: str) -> frozenset[str]:
    """Formas singular/plural: cobro~cobros, mes~meses."""
    formas = {palabra}
    if len(palabra) > 3 and palabra.endswith("s"):
        formas.add(palabra[:-1])
    if len(palabra) > 4 and palabra.endswith("es"):
        formas.add(palabra[:-2])
    return frozenset(formas)


@lru_cache(maxsize=32768)
def _misma_palabra(a: str, b: str) -> bool:
    return bool(_formas_palabra(a) & _formas_palabra(b))


def _frase_en_texto(frase: str, texto_normalizado: str) -> bool:
    """La frase aparece como palabras enteras (singular/plural vale)."""
    buscadas = frase.split()
    palabras = texto_normalizado.split()
    if not buscadas or len(buscadas) > len(palabras):
        return False
    return any(
        all(_misma_palabra(b, palabras[i + j]) for j, b in enumerate(buscadas))
        for i in range(len(palabras) - len(buscadas) + 1)
    )


def _distancia_uno(a: str, b: str) -> bool:
    """Una edición: sustitución, inserción, borrado o transposición."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        distintas = [i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]
        if len(distintas) == 1:
            return True
        if len(distintas) == 2:
            i, j = distintas
            return j == i + 1 and a[i] == b[j] and a[j] == b[i]
        return False
    corta, larga = (a, b) if len(a) < len(b) else (b, a)
    i = j = 0
    saltada = False
    while i < len(corta) and j < len(larga):
        if corta[i] == larga[j]:
            i += 1
            j += 1
        elif not saltada:
            saltada = True
            j += 1
        else:
            return False
    return True


def _indexar_campos(campos: list[tuple[str, float, tuple[str, ...]]]) -> list[dict]:
    """Campos buscables indexados: tokens, raíces y conceptos.

    Cada campo es (etiqueta, peso, textos). La etiqueta manda en el
    motivo y en la penalización de «solo descripción».
    """
    indexados = []
    for etiqueta, peso, textos in campos:
        limpios = tuple(t for t in textos if t)
        if not limpios:
            continue
        tokens: set[str] = set()
        normalizados = []
        for texto in limpios:
            normalizado = _normalizar_busqueda(texto)
            normalizados.append(normalizado)
            tokens.update(t for t in normalizado.split() if t not in _PALABRAS_VACIAS_BUSQUEDA)
        conceptos: set[int] = set()
        for token in tokens:
            conceptos.update(_conceptos_token(token))
        indexados.append(
            {
                "etiqueta": etiqueta,
                "peso": peso,
                "textos": limpios,
                "normalizados": tuple(normalizados),
                "tokens": frozenset(tokens),
                "raices": frozenset(_raiz_palabra(t) for t in tokens),
                "conceptos": frozenset(conceptos),
            }
        )
    return indexados


# Rareza de cada raíz/concepto en el catálogo completo (368): una
# palabra que sale en media lista («informe», «cliente») pesa menos
# que una que solo nombra tu tarea («derrama», «escandallo»).
_RAREZA: dict | None = None


def _rareza() -> dict:
    global _RAREZA
    if _RAREZA is None:
        import math

        entradas = _entradas_busqueda()
        df_raiz: dict[str, int] = {}
        df_concepto: dict[int, int] = {}
        vocabulario: set[str] = set()
        for entrada in entradas:
            raices: set[str] = set()
            conceptos: set[int] = set()
            for campo in entrada["campos"]:
                raices.update(campo["raices"])
                conceptos.update(campo["conceptos"])
                vocabulario.update(campo["tokens"])
            for raiz in raices:
                df_raiz[raiz] = df_raiz.get(raiz, 0) + 1
            for concepto in conceptos:
                df_concepto[concepto] = df_concepto.get(concepto, 0) + 1
        total = len(entradas)
        _RAREZA = {
            "total": total,
            "idf_raiz": {r: math.log(1 + total / (1 + df)) for r, df in df_raiz.items()},
            "idf_concepto": {c: math.log(1 + total / (1 + df)) for c, df in df_concepto.items()},
            "vocabulario": frozenset(vocabulario),
        }
    return _RAREZA


@lru_cache(maxsize=32768)
def _idf_token(token: str, por_concepto: bool) -> float:
    import math

    rareza = _rareza()
    # La rareza es de la palabra que escribes: «impagados» es rara
    # aunque su concepto (pago/deuda) salga en muchas tareas. Solo
    # si tu raíz no sale en el catálogo se usa la del concepto.
    if _raiz_palabra(token) in rareza["idf_raiz"]:
        return rareza["idf_raiz"][_raiz_palabra(token)]
    if por_concepto:
        valores = [
            rareza["idf_concepto"][c]
            for c in _conceptos_token(token)
            if c in rareza["idf_concepto"]
        ]
        if valores:
            return max(valores)
    return math.log(1 + rareza["total"] / 2)


@lru_cache(maxsize=32768)
def _correccion_errata(token: str) -> tuple[frozenset, frozenset, str]:
    """Errata de una edición en una palabra que el catálogo no conoce.

    «bende» y «eletricidad» no casan con nada tal cual, pero están a
    una edición de «vende»/«electricidad», que sí nombran conceptos
    (rotación, energía). Se corrige contra el vocabulario del
    catálogo y las palabras de los grupos de sinónimos, solo si la
    palabra escrita no existe ni nombra concepto alguno: una palabra
    conocida nunca se «corrige» a otra. Antes esto solo se intentaba
    si salían pocos resultados, y con otros tokens acertados la
    errata quedaba sin corregir y la tarea esperada, fuera.
    """
    if len(token) < 5 or _conceptos_token(token):
        return frozenset(), frozenset(), ""
    rareza = _rareza()
    if _raiz_palabra(token) in rareza["idf_raiz"]:
        return frozenset(), frozenset(), ""
    from etlmaster.registro_tareas import GRUPOS_SINONIMOS_INTENCION

    conocidas = set(rareza["vocabulario"])
    for grupo in GRUPOS_SINONIMOS_INTENCION:
        for palabra in grupo:
            conocidas.update(_normalizar_busqueda(palabra).split())
    vecinas = [p for p in conocidas if _distancia_uno(token, p)]
    if not vecinas:
        return frozenset(), frozenset(), ""
    raices = frozenset(_raiz_palabra(p) for p in vecinas)
    conceptos: set[int] = set()
    for vecina in vecinas:
        conceptos.update(_conceptos_token(vecina))
    correccion = sorted(vecinas, key=lambda p: (abs(len(p) - len(token)), p))[0]
    return raices, frozenset(conceptos), correccion


def _puntuar_campos(
    tokens: list[str], campos: list[dict], con_errata: bool = False
) -> tuple[float, set[str], set[str]]:
    """Puntos sumando campos, con rareza y calidad de acierto.

    Por token: exacto > raíz verbal > sinónimo > errata de una
    edición. Los campos suman con rendimiento decreciente (el mejor
    entero, el resto a un quinto) para que repetir la misma palabra
    en nombre, descripción y salida no infle sin límite; si solo
    acierta la descripción, se penaliza: mencionar de pasada no es
    resolver tu tarea. Devuelve (puntos, tokens acertados, erratas
    corregidas como «escrito→corregido»).
    """
    puntos = 0.0
    acertados: set[str] = set()
    erratas: set[str] = set()
    for token in tokens:
        raiz = _raiz_palabra(token)
        conceptos = _conceptos_token(token)
        raices_errata, conceptos_errata, correccion = _correccion_errata(token)
        contribuciones: list[tuple[float, str]] = []
        mejor_calidad = 0.0
        for campo in campos:
            if token in campo["tokens"]:
                calidad = 1.0
            elif raiz in campo["raices"]:
                calidad = 0.92
            elif conceptos and conceptos & campo["conceptos"]:
                calidad = 0.68
            elif correccion and raices_errata & campo["raices"]:
                calidad = 0.55
                erratas.add(f"{token}→{correccion}")
            elif correccion and conceptos_errata & campo["conceptos"]:
                # Solo el concepto de la corrección («bende»->«vende»
                # encuentra «rota»): vale menos que la palabra misma,
                # para que «inbentario» no premie a todo el almacén.
                calidad = 0.42
                erratas.add(f"{token}→{correccion}")
            elif con_errata and len(token) >= 5:
                parecida = next(
                    (t for t in campo["tokens"] if len(t) >= 5 and _distancia_uno(token, t)),
                    None,
                )
                if parecida is None:
                    continue
                calidad = 0.55
                erratas.add(f"{token}→{parecida}")
            else:
                continue
            mejor_calidad = max(mejor_calidad, calidad)
            contribuciones.append((campo["peso"] * calidad, campo["etiqueta"]))
        if not contribuciones:
            continue
        acertados.add(token)
        contribuciones.sort(reverse=True)
        suma_campos = contribuciones[0][0] + 0.2 * sum(c for c, _ in contribuciones[1:])
        if all(etiqueta == "descripcion" for _, etiqueta in contribuciones):
            suma_campos *= 0.45
        por_concepto = mejor_calidad <= 0.68
        puntos += min(suma_campos, 14.0) * _idf_token(token, por_concepto)
    if tokens and acertados:
        # Cubrir todas tus palabras manda sobre acertar una suelta.
        puntos *= 0.55 + 0.45 * (len(acertados) / len(tokens))
    return puntos, acertados, erratas


def puntuar_busqueda(
    texto: str, campos: list[tuple[str, float, tuple[str, ...]]]
) -> tuple[int, str]:
    """La misma regla de búsqueda para otros buscadores del catálogo.

    ``plantillas.buscar_plantillas`` y el repuesto de la interfaz
    siguen esta regla (vacías, raíces, sinónimos, rareza, suma de
    campos) en vez de puntuar cada uno por su lado.
    """
    frase = _normalizar_busqueda(_recortar_busqueda(str(texto or "")))
    tokens = _tokens_busqueda(frase)
    if not tokens:
        return 0, ""
    puntos, acertados, _ = _puntuar_campos(tokens, _indexar_campos(campos))
    motivo = "encaja con lo que buscas: " + ", ".join(sorted(acertados)) if acertados else ""
    return round(puntos), motivo


def _coincide_frase_propia(frase: str, nombre: str, palabras) -> str:
    """Frase propia (nombre o palabra) que la búsqueda nombra entera."""
    for candidata in [nombre, *palabras]:
        normalizada = _normalizar_busqueda(candidata)
        if normalizada and _frase_en_texto(normalizada, frase):
            return candidata
    return ""


_REALES_POR_ID: dict | None = None


def _plantilla_real(plantilla_id: str) -> dict:
    """Plantilla real del catálogo (palabras clave, para quién…)."""
    global _REALES_POR_ID
    if _REALES_POR_ID is None:
        from etlmaster.plantillas import catalogo_contextualizadas, catalogo_plantillas

        _REALES_POR_ID = {p["id"]: p for p in catalogo_plantillas()}
        _REALES_POR_ID.update({p["id"]: p for p in catalogo_contextualizadas()})
    return _REALES_POR_ID.get(plantilla_id, {})


_ENTRADAS_BUSQUEDA: tuple[dict, ...] | None = None


def _entradas_busqueda() -> tuple[dict, ...]:
    """Las 368 entradas buscables con sus campos indexados, una vez.

    Generales y sectoriales de siempre (64) y contextualizadas del
    registro (304) con la misma estructura de campos, para que el
    ranking no premie a las generales solo por tener más texto: en
    las contextualizadas se indexan intención, salida, errores
    típicos y descripción, no solo el nombre.
    """
    global _ENTRADAS_BUSQUEDA
    if _ENTRADAS_BUSQUEDA is not None:
        return _ENTRADAS_BUSQUEDA
    from etlmaster.plantillas import categorias_de_sector
    from etlmaster.registro_tareas import TAREAS_ESTUDIADAS, preguntas_tarea

    entradas: list[dict] = []

    def campos_comunes(entrada: dict, real: dict) -> list[tuple[str, float, tuple]]:
        base = entrada["base"]
        return [
            ("nombre", 10.0, (entrada["nombre"],)),
            ("palabras", 9.0, tuple(entrada["palabras_propias"])),
            ("palabras", 9.0, tuple(real.get("palabras_clave") or ())),
            ("palabras", 10.0, _PALABRAS_EXTRA_BUSQUEDA.get(entrada["plantilla_id"], ())),
            ("palabras", 8.5, _PALABRAS_EXTRA_BUSQUEDA.get(base["id"], ())),
            ("sector", 4.0, (entrada["sector"],)),
            ("base", 4.0, (base["nombre"],) if base["nombre"] != entrada["nombre"] else ()),
            ("descripcion", 3.0, (real.get("descripcion") or base["descripcion"],)),
            ("descripcion", 2.5, (real.get("para_quien") or "", real.get("tarea_llano") or "")),
            ("descripcion", 2.5, (base["necesitas"], base["obtienes"])),
            ("sector", 4.0, tuple(real.get("tipos_negocio") or ())),
            (
                "variantes",
                5.0,
                tuple(texto for v in base["variantes"] for texto in (v["nombre"], *v["palabras"])),
            ),
            ("descripcion", 2.0, tuple(v["explicacion"] for v in base["variantes"])),
        ]

    for orden, base in enumerate(PLANTILLAS_GENERALES):
        entrada = {
            "orden": orden,
            "tipo": "general",
            "plantilla_id": base["id"],
            "nombre": base["nombre"],
            "sector": "General",
            "base": base,
            "variante_preseleccionada": _preseleccionada(base)["id"],
            "palabras_propias": base["palabras"],
            "tarea": None,
        }
        entrada["campos"] = _indexar_campos(campos_comunes(entrada, _plantilla_real(base["id"])))
        entradas.append(entrada)
    for orden, mapa in enumerate(MAPA_SECUNDARIAS_GENERAL_BASE.values()):
        if mapa["plantilla_id"] in _BASE_POR_ID:
            continue
        entrada = {
            "orden": 500 + orden,
            "tipo": "general",
            "plantilla_id": mapa["plantilla_id"],
            "nombre": mapa["nombre"],
            "sector": "General",
            "base": _BASE_POR_ID[mapa["base_id"]],
            "variante_preseleccionada": mapa["variante_preseleccionada"],
            "palabras_propias": mapa["palabras"],
            "tarea": None,
        }
        entrada["campos"] = _indexar_campos(
            campos_comunes(entrada, _plantilla_real(mapa["plantilla_id"]))
        )
        entradas.append(entrada)
    for orden, mapa in enumerate(MAPA_SECTORIAL_BASE.values()):
        entrada = {
            "orden": 1000 + orden,
            "tipo": "sector",
            "plantilla_id": mapa["plantilla_id"],
            "nombre": mapa["nombre"],
            "sector": mapa["sector"],
            "base": _BASE_POR_ID[mapa["base_id"]],
            "variante_preseleccionada": mapa["variante_preseleccionada"],
            "palabras_propias": mapa["palabras"],
            "tarea": None,
        }
        entrada["campos"] = _indexar_campos(
            campos_comunes(entrada, _plantilla_real(mapa["plantilla_id"]))
        )
        entradas.append(entrada)
    for orden, tarea in enumerate(TAREAS_ESTUDIADAS):
        base = _BASE_POR_ID[tarea["base_id"]]
        real = _plantilla_real(tarea["id"])
        variante = next(v for v in base["variantes"] if v["id"] == tarea["variante_id"])
        entrada = {
            "orden": 2000 + orden,
            "tipo": "sector_contextualizada",
            "plantilla_id": tarea["id"],
            "nombre": tarea["nombre"],
            "sector": tarea["sector"],
            "base": base,
            "variante_preseleccionada": tarea["variante_id"],
            "palabras_propias": [tarea["nombre"], tarea["sector"], tarea["salida"]],
            "tarea": tarea,
        }
        entrada["campos"] = _indexar_campos(
            [
                ("nombre", 10.0, (tarea["nombre"],)),
                ("intencion", 7.5, tuple(tarea["frases_intencion"])),
                ("salida", 6.5, (tarea["salida"],)),
                ("errores", 5.5, (tarea["errores_tipicos"],)),
                ("descripcion", 3.0, (real.get("descripcion") or "",)),
                ("sector", 4.0, (tarea["sector"], tarea["profesion"])),
                ("sector", 3.5, tuple(tarea["sinonimos_sector"])),
                ("frecuencia", 3.0, (tarea["frecuencia"],)),
                ("base", 3.5, (base["nombre"],)),
                ("descripcion", 2.0, (base["descripcion"], base["necesitas"], base["obtienes"])),
                ("variantes", 4.0, (variante["nombre"], *variante["palabras"])),
            ]
        )
        entradas.append(entrada)
    for entrada in entradas:
        entrada["categorias"] = categorias_de_sector(entrada["sector"])
        entrada["nombre_norm"] = _normalizar_busqueda(entrada["nombre"])
        if entrada["tarea"] is not None:
            entrada["preguntas"] = preguntas_tarea(entrada["tarea"])
    _ENTRADAS_BUSQUEDA = tuple(entradas)
    return _ENTRADAS_BUSQUEDA


def _bonus_frase(frase: str, entrada: dict) -> float:
    """La frase entera en un campo manda sobre palabras sueltas."""
    if not frase:
        return 0.0
    bonus = 0.0
    nombre_norm = entrada["nombre_norm"]
    if frase == nombre_norm:
        return 1000.0
    if len(nombre_norm.split()) >= 2 and _frase_en_texto(nombre_norm, frase):
        bonus += 220.0
    una_palabra = len(frase.split()) == 1
    for campo in entrada["campos"]:
        if any(_frase_en_texto(frase, texto) for texto in campo["normalizados"]):
            if campo["etiqueta"] == "nombre":
                bonus = max(bonus, 55.0 if una_palabra else 90.0)
            elif campo["etiqueta"] in ("palabras", "intencion"):
                bonus = max(bonus, 55.0 if una_palabra else 70.0)
            elif campo["etiqueta"] in ("salida", "errores", "variantes"):
                bonus = max(bonus, 30.0 if una_palabra else 35.0)
            elif campo["etiqueta"] == "descripcion":
                bonus = max(bonus, 15.0)
    return bonus


def buscar_catalogo(texto: str = "", sector: str = "") -> list[dict]:
    """Busca con tus palabras en generales, sectoriales y contextualizadas.

    Sin texto, ``sector`` es la categoría que se está mirando
    (``Todos``/vacío: las 64 de siempre, General primero; ``General``:
    43; un sector: sus sectoriales y contextualizadas). Con texto,
    el sector elegido es un impulso, no un filtro: lo de tu sector
    sube, pero una plantilla de otro sector que encaja mejor sigue
    saliendo. ``General`` y ``Todos`` no impulsan a nadie.

    La búsqueda entiende verbos y sinónimos («quién no ha pagado»,
    «alumnos que faltan»), indexa intención/salida/errores/
    descripción de las 304 contextualizadas, suma campos con rareza
    y, si salen pocos resultados, reintenta con errata de una
    edición («inbentario»). La cola se corta: como mucho 50, y la
    interfaz pinta 10 con «ver más».
    """
    if not isinstance(texto, str) or not isinstance(sector, str):
        raise TypeError("texto y sector deben ser texto")
    frase = _normalizar_busqueda(_recortar_busqueda(texto))
    tokens = _tokens_busqueda(frase)
    if frase and not tokens:
        # Solo vacías («a», «quiero», «no»…): no buscan nada.
        return []
    sector_norm = _sin_acentos(sector)
    entradas = _entradas_busqueda()

    if not frase:
        if sector_norm in ("", "todos"):
            visibles = [e for e in entradas if e["tipo"] != "sector_contextualizada"]
        elif sector_norm == "general":
            visibles = [e for e in entradas if e["tipo"] == "general"]
        else:
            visibles = [
                e
                for e in entradas
                if _sin_acentos(e["sector"]) == sector_norm
                or sector_norm in {_sin_acentos(c) for c in e["categorias"]}
            ]
        visibles.sort(
            key=lambda e: (
                0 if e["tipo"] == "general" else 1,
                e["orden"],
            )
        )
        return [
            {
                "plantilla_id": e["plantilla_id"],
                "nombre": e["nombre"],
                "tipo": e["tipo"],
                "sector": e["sector"],
                "categorias": e["categorias"],
                "base_id": e["base"]["id"],
                "base_nombre": e["base"]["nombre"],
                "variante_id": e["variante_preseleccionada"],
                "variante_nombre": next(
                    v["nombre"]
                    for v in e["base"]["variantes"]
                    if v["id"] == e["variante_preseleccionada"]
                ),
                "ajuste_id": None,
                "motivo": (
                    "General: la operación en llano"
                    if e["tipo"] == "general"
                    else f"Con el nombre de tu sector: es {e['base']['nombre'].lower()}"
                ),
                "puntos": 0,
                "preguntas": e.get("preguntas", []),
            }
            for e in visibles
        ]

    impulso_sector = sector_norm not in ("", "todos", "general")

    def puntuar(con_errata: bool) -> list[dict]:
        resultados: list[dict] = []
        for entrada in entradas:
            base = entrada["base"]
            puntos, acertados, erratas = _puntuar_campos(
                tokens, entrada["campos"], con_errata=con_errata
            )
            bonus = (
                _bonus_frase(frase, entrada)
                if acertados or frase == entrada["nombre_norm"]
                else 0.0
            )
            puntos += bonus
            if len(tokens) == 1 and entrada["tipo"] != "sector_contextualizada":
                # Una palabra suelta es ambigua entre sectores: la
                # general/sectorial de siempre va antes que una
                # contextualizada de un sector que no has elegido.
                # Con tu sector elegido, el impulso de abajo la
                # pone delante igual.
                puntos += 20.0
            if puntos <= 0 or (not acertados and bonus < 70):
                continue
            variante_id = entrada["variante_preseleccionada"]
            ajuste_id = None
            motivo = "Coincide con «" + ", ".join(sorted(acertados)) + "»" if acertados else ""
            if frase == entrada["nombre_norm"] or bonus >= 90:
                motivo = f"Coincide con su nombre «{entrada['nombre']}»"
            # La variante solo cambia si la búsqueda dice su frase
            # entera, y nunca buscando el nombre exacto. En las
            # contextualizadas la variante es la de su patrón.
            if entrada["tipo"] != "sector_contextualizada" and frase != entrada["nombre_norm"]:
                for variante in base["variantes"]:
                    if variante["id"] == variante_id:
                        continue
                    a_v = _coincide_frase_propia(frase, variante["nombre"], variante["palabras"])
                    if a_v:
                        variante_id = variante["id"]
                        cobertura = len(_normalizar_busqueda(a_v).split()) / max(
                            1, len(frase.split())
                        )
                        puntos += 120.0 * min(1.0, cobertura)
                        motivo = (
                            f"Coincide con la variante «{variante['nombre']}» "
                            f"de {base['nombre']} («{a_v}»)"
                        )
                        break
                ajuste = base["ajuste_columnas"]
                if ajuste:
                    a_a = _coincide_frase_propia(frase, ajuste["nombre"], ajuste["palabras"])
                    if a_a:
                        cobertura = len(_normalizar_busqueda(a_a).split()) / max(
                            1, len(frase.split())
                        )
                        puntos += 110.0 * min(1.0, cobertura)
                        ajuste_id = ajuste["id"]
                        motivo = (
                            f"Coincide con el ajuste aparte «{ajuste['nombre']}» "
                            f"de {base['nombre']} («{a_a}»); la variante no cambia"
                        )
            # Sector impulso, no filtro: tu sector sube; el resto
            # sigue saliendo si encaja. Nombrar el sector en la
            # búsqueda («… Clínica») impulsa igual.
            es_de_sector = impulso_sector and (
                _sin_acentos(entrada["sector"]) == sector_norm
                or sector_norm in {_sin_acentos(c) for c in entrada["categorias"]}
            )
            sector_nombrado = (
                _frase_en_texto(_normalizar_busqueda(entrada["sector"]), frase)
                and entrada["sector"] != "General"
            )
            if es_de_sector or sector_nombrado:
                puntos = puntos * 1.45 + 18.0
                if es_de_sector and entrada["sector"] != "General":
                    motivo = (motivo + f" y es de tu sector ({entrada['sector']})").strip()
            if erratas:
                motivo = (
                    motivo + " (errata parecida a «" + ", ".join(sorted(erratas)) + "»)"
                ).strip()
            resultados.append(
                {
                    "plantilla_id": entrada["plantilla_id"],
                    "nombre": entrada["nombre"],
                    "tipo": entrada["tipo"],
                    "sector": entrada["sector"],
                    "categorias": entrada["categorias"],
                    "base_id": base["id"],
                    "base_nombre": base["nombre"],
                    "variante_id": variante_id,
                    "variante_nombre": next(
                        v["nombre"] for v in base["variantes"] if v["id"] == variante_id
                    ),
                    "ajuste_id": ajuste_id,
                    "motivo": motivo,
                    "puntos": round(puntos),
                    "preguntas": entrada.get("preguntas", []),
                    "_orden": entrada["orden"],
                    "_exacto": 0 if frase == entrada["nombre_norm"] else 1,
                    "_acertados": acertados,
                }
            )
        return resultados

    resultados = puntuar(con_errata=False)
    acertados_totales: set[str] = set()
    for resultado in resultados:
        acertados_totales.update(resultado["_acertados"])
    if len(resultados) < 5 or (len(resultados) < 10 and len(acertados_totales) < len(tokens)):
        # Pocos resultados: quizá es una errata de una edición.
        con_errata = puntuar(con_errata=True)
        por_id = {r["plantilla_id"]: r for r in resultados}
        for resultado in con_errata:
            anterior = por_id.get(resultado["plantilla_id"])
            if anterior is None or resultado["puntos"] > anterior["puntos"]:
                por_id[resultado["plantilla_id"]] = resultado
        resultados = list(por_id.values())

    tipo_orden = {"general": 0, "sector": 1, "sector_contextualizada": 2}
    resultados.sort(key=lambda r: (r["_exacto"], -r["puntos"], tipo_orden[r["tipo"]], r["_orden"]))
    if resultados:
        # Corte de cola: fuera el ruido muy por debajo del primero.
        umbral = max(6.0, 0.36 * resultados[0]["puntos"])
        resultados = [r for r in resultados if r["puntos"] >= umbral][:_MAX_RESULTADOS_BUSQUEDA]
    for resultado in resultados:
        del resultado["_orden"]
        del resultado["_exacto"]
        del resultado["_acertados"]
    return resultados


def pregunta_busqueda(texto: str, resultados: list[dict]) -> dict | None:
    """Pregunta guiada cuando la búsqueda duda o no encuentra nada.

    Cero resultados no es un callejón: se pregunta qué se quiere
    conseguir, con chips de intenciones frecuentes. Si los dos
    primeros empatan casi, se pregunta cuál se parece más, con los
    nombres candidatos como chips. La interfaz pinta lo mismo con
    esta regla sobre los puntos que devuelve ``buscar_catalogo``.
    """
    if not resultados:
        return {
            "tipo": "cero",
            "pregunta": "¿Qué quieres conseguir con tus datos?",
            "chips": [
                "quién no ha pagado",
                "qué vence pronto",
                "quitar repetidos",
                "juntar dos archivos",
                "resumen por grupo",
                "qué falta",
            ],
        }
    if len(resultados) >= 2:
        primero, segundo = resultados[0], resultados[1]
        exacto = _normalizar_busqueda(texto) == _normalizar_busqueda(primero["nombre"])
        if not exacto and primero["puntos"] > 0 and segundo["puntos"] >= 0.88 * primero["puntos"]:
            return {
                "tipo": "duda",
                "pregunta": "¿Cuál se parece más a lo tuyo?",
                "chips": [r["nombre"] for r in resultados[:3]],
            }
    return None


def huella_codigo(texto: str) -> str:
    """SHA-256 hex del código tal cual (UTF-8, sin normalizar espacios)."""
    if not isinstance(texto, str):
        raise TypeError(f"codigo debe ser texto, no {type(texto).__name__}")
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def estado_cuarentena(codigo: str, huellas_aprobadas) -> dict:
    """Cuarentena de código importado: no se ejecuta hasta aprobación exacta.

    Solo la huella SHA-256 exacta del código tal cual lo saca de
    cuarentena; cualquier cambio, aunque sea un espacio, es otra huella
    y vuelve a cuarentena. Esta función no ejecuta nada.
    """
    huella = huella_codigo(codigo)
    aprobadas = set()
    for aprobada in huellas_aprobadas or ():
        if not isinstance(aprobada, str):
            raise TypeError("cada huella aprobada debe ser texto")
        aprobadas.add(aprobada.strip().lower())
    aprobado = huella in aprobadas
    return {
        "huella": huella,
        "estado": "aprobado" if aprobado else "en_cuarentena",
        "puede_ejecutar": aprobado,
        "motivo": (
            "Huella exacta aprobada: puede ejecutarse."
            if aprobado
            else "Código importado en cuarentena: no ejecutar hasta aprobar su huella exacta."
        ),
    }


def plan_medicion_sesion_r() -> dict:
    """Plan de medición arranque Rscript vs sesión persistente, SIN medir.

    Hoy cada pieza arranca un ``Rscript --vanilla`` nuevo y no está medido
    en el Windows de Angel cuánto tarda el arranque en frío. Esto es el
    plan y los umbrales de decisión propuestos; no afirma ninguna cifra.
    """
    return {
        "estado": "sin_medir",
        "mediciones_realizadas": False,
        "resultados": None,
        "pregunta": (
            "¿Duele el arranque de Rscript por pieza lo bastante para "
            "justificar una sesión R persistente por proyecto?"
        ),
        "entorno": "Windows de Angel, R guiado fijado, equipo y antivirus reales",
        "metricas": [
            {
                "id": "arranque_frio_ms",
                "nombre": "Arranque en frío de Rscript",
                "como": "primer proceso tras reiniciar sesión/equipo, hasta responder",
            },
            {
                "id": "arranque_caliente_ms",
                "nombre": "Arranque en caliente de Rscript",
                "como": "procesos siguientes, con caché del sistema ya caliente",
            },
            {
                "id": "tiempo_por_pieza_ms",
                "nombre": "Tiempo por pieza ejecutada",
                "como": "de pulsar ejecutar a resultado, por pieza representativa",
            },
            {
                "id": "sesion_persistente_ms",
                "nombre": "Respuesta en sesión persistente",
                "como": "misma pieza en sesión ya arrancada, sin rearranque",
            },
            {
                "id": "memoria_mb",
                "nombre": "Memoria del proceso/sesión",
                "como": "pico de memoria de Rscript y de la sesión persistente",
            },
            {
                "id": "reinicios_y_errores",
                "nombre": "Reinicios y errores de sesión",
                "como": "cuántas veces la sesión muere o hay que reiniciarla por error",
            },
        ],
        "protocolo": [
            "Medir frío y caliente por separado; nunca mezclarlos en una media.",
            "Al menos 10 arranques calientes y 3 fríos por pieza representativa.",
            "Resumir con mediana y p95, no solo media.",
            "Mismos datos y misma pieza en proceso nuevo y en sesión persistente.",
            "Anotar versión de R, equipo y si el antivirus inspecciona el proceso.",
        ],
        "umbrales_decision": [
            {
                "id": "seguir_proceso_por_pieza",
                "condicion": "p95 de arranque caliente <= 500 ms o ahorro de sesión < 30 % "
                "del tiempo por pieza",
                "decision": "seguir con un Rscript por pieza: aísla fallos y no guarda estado",
            },
            {
                "id": "evaluar_sesion_persistente",
                "condicion": "p95 de arranque caliente > 2000 ms y la sesión ahorra "
                ">= 50 % del tiempo por pieza en piezas frecuentes",
                "decision": "evaluar sesión persistente por proyecto, con reinicio ante "
                "error y sin estado compartido entre piezas sin declarar",
            },
            {
                "id": "zona_gris",
                "condicion": "entre ambos umbrales",
                "decision": "no optimizar todavía: medir con más piezas y en más equipos",
            },
        ],
        "riesgos_sesion_persistente": [
            "Estado entre piezas: variables o paquetes de una pieza contaminan la siguiente.",
            "Un cuelgue de la sesión afecta a todas las piezas del proyecto.",
            "Hay que definir reinicio ante error y limpieza de entorno por pieza.",
        ],
        "nota": "Umbrales propuestos para decidir tras medir; ninguna cifra está medida aún.",
    }
