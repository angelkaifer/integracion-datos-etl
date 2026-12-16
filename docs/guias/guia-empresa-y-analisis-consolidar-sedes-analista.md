# Empresa y análisis — Consolidar ventas de varias sedes

## Para quién

Para consolidar exportaciones de varias sedes en un resumen mensual. Tipos de negocio: analista de datos, macroempresa, empresa, analista, integrador de datos, consultora de datos.
Ritmo habitual: mensual.

## Qué archivos sueles traer

Pedidos con sede, fecha e importe. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus pedidos**: columnas `sede, fecha, importe`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «sedes», «consolidar», «analista», «macroempresa», «mensual», «integrador». También está en «Ver las 24 plantillas por
sector», en Empresa y análisis, como **«Consolidar ventas de varias sedes»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Sacar el mes.
   2. Resumir por sede y mes.
   Resume pedidos e importe por sede y mes. Espera columnas: sede, fecha, importe.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Ventas por sede y mes»**:
   Pedidos e importe por sede y mes. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Pedidos ficticios de enero: sede Norte 10 pedidos por 1.000 € y sede Sur 6 por 540 €.
- Sale: Una fila por sede y mes con pedidos e importe; el informe suma el importe por sede.

## El informe que obtienes

La plantilla deja preparado el informe **«Importe por sede»** en **5 · Dashboard**, agrupado por `sede` y sumando `importe_total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **Cada sede exporta sus pedidos y el resumen mensual se monta a mano.** Suelta los archivos en Llegada en bruto, júntalos con «Apilar tablas» y resume con «Agrupar y resumir» por sede y mes sacado con «Sacar parte de la fecha». La salida «Ventas por sede y mes» queda lista para descargar o exportar a tu base de datos. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **La misma sede viene escrita de tres maneras según el archivo.** «Limpiar espacios» y «Cambiar valores» dejan un solo nombre por sede antes de agrupar, para que no salgan dos filas de la misma sede en el resumen. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
3. **Los importes llegan como texto, con coma decimal o con el símbolo de moneda pegado.** «Cambiar el tipo» los pasa a número y las filas que no encajan quedan apartadas con cuentas reconciliadas (entraron · usadas · apartadas · salieron); con «Ver filas con errores» ves cuáles son sin perder ninguna en silencio. Plantilla secundaria: «Importes y cantidades que vienen como texto» (`sec-texto-a-numeros`), en «¿Qué quieres resolver?».
4. **Al recargar el mes se solapan días con la exportación anterior y algunos pedidos se cuentan dos veces.** «Quitar repetidos» elimina los pedidos duplicados antes de resumir, y «Repetir con archivo nuevo» reutiliza el flujo guardado sin rehacerlo. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
5. **Aparece una sede nueva o una columna cambiada en el archivo del mes.** Al repetir la carga te lo cuenta en llano sin romper lo guardado, y decides si esa sede entra en el resumen o queda apartada con «Filtrar filas». Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
6. **Hay pedidos sin sede o sin fecha que descuadran el total.** «Quitar filas incompletas» y «Comprobar datos» los separan del resumen y los dejan a la vista para pedir la corrección a la sede que los envió. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
7. **Dirección pide ver qué sede crece y cuál cae, no solo la tabla.** En Salida e informes, el banco de construcción añade «Gráfico» y «Serie temporal» sobre el resumen por sede y mes, y «Enviar a dashboard» deja la foto para enseñarla. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
8. **El total consolidado no cuadra con el que da contabilidad.** «Comparar dos cantidades (arqueo)» enfrenta tu suma de pedidos con la cifra de contabilidad y señala la diferencia por sede para buscar dónde está. Plantilla secundaria: «Pagos parciales: cuánto falta de verdad» (`sec-arqueo-parcial`), en «¿Qué quieres resolver?».
9. **Cada mes hay que repetir el mismo análisis sede a sede para enviarlo a cada responsable.** «Repetir pasos por cada…» ejecuta el mismo flujo por cada sede y «Texto con huecos» prepara el texto del informe con las cifras de cada una. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
10. **Comparar con meses anteriores obliga a rescatar hojas viejas.** Guardas la foto congelada de cada cierre y el histórico mes a mes compara sedes sin rehacer nada; «Programar» puede ejecutar el cierre solo a su hora. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
11. **Quieres que se conecte solo a los sistemas de cada sede y traiga los pedidos.** Eso no lo hace: trabaja con las exportaciones que sueltes en Llegada. Lo que sí prepara es el consolidado, el informe congelado con título y fecha en PDF y la exportación a tu base de datos.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No se conecta a tus sistemas: trabaja con las exportaciones que sueltes.

## Base general

Esta guía de sector es la base general [Juntar archivos de cada plataforma, conductor o centro](guia-general-sec-apilar-archivos.md) con los nombres de tu sector y su variante preseleccionada.
