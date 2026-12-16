# Comercio — Pedidos de tienda online

## Para quién

Para ver ventas por mes y canal sin pelear con la exportación. Tipos de negocio: tienda online, ecommerce, comercio.
Ritmo habitual: mensual.

## Qué archivos sueles traer

La exportación de pedidos de tu tienda online. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus pedidos**: columnas `id_pedido, fecha, canal, cliente, importe, estado`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «pedidos», «online», «ecommerce», «canal», «ventas». También está en «Ver las 24 plantillas por
sector», en Comercio, como **«Pedidos de tienda online»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Quitar filas vacías.
   2. Sacar el mes.
   3. Pedidos por mes y canal.
   Resume pedidos e importe por mes y canal. Espera columnas: id_pedido, fecha, canal, cliente, importe, estado.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Pedidos por mes y canal»**:
   Pedidos e importe por mes y canal. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Pedidos ficticios de enero: 3 por web por 150 € y 2 por marketplace por 80 €.
- Sale: Enero · web: 3 pedidos, 150 €. Enero · marketplace: 2 pedidos, 80 €.

## El informe que obtienes

La plantilla deja preparado el informe **«Importe por canal»** en **5 · Dashboard**, agrupado por `canal` y sumando `importe_total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **La exportación de pedidos es una lista enorme y no ves cuánto vendes por mes y canal.** La plantilla quita filas vacías, saca el mes de la fecha y resume pedidos e importe por mes y canal en «Pedidos por mes y canal».
2. **Los pedidos cancelados, devueltos o reembolsados inflan las ventas si sumas todo.** Con «Filtrar filas» por estado dejas fuera lo que no es venta firme, o con «Columna según condición» lo marcas y agrupas por estado para ver cuánto se cae después de vender. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
3. **Descargas el mes con días del anterior y los pedidos se cuentan dos veces.** «Quitar repetidos» por identificador de pedido limpia el solape, y «Histórico de cambios» te enseña qué pedidos cambiaron de estado entre una descarga y la siguiente. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
4. **No sabes si vendes a clientes nuevos o siempre a los mismos, ni cuánto gasta cada uno.** Con «Agrupar y resumir» por cliente sacas pedidos e importe por cliente y con «Calculadora» el ticket medio; «Quedarse con la última fila de cada grupo» te deja la compra más reciente de cada uno. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
5. **Cada canal escribe su nombre de una manera y los importes vienen como texto con símbolo de euro.** Con «Limpiar espacios», «Cambiar valores» y «Cambiar el tipo» unificas canales y dejas el importe como número, para que web y marketplace no salgan partidos en tres grupos. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
6. **Hay pedidos sin importe, sin cliente o sin estado que rompen las sumas.** «Quitar filas incompletas» y «Comprobar calidad» los apartan con cuentas reconciliadas (entraron · usadas · apartadas · salieron) y «Ver filas con errores» te los muestra para reclamarlos a la plataforma o corregirlos. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
7. **Quieres comparar canales y meses sin montar una tabla nueva cada vez.** La foto congelada de cada cierre alimenta el histórico mes a mes, y en Salida e informes «Comparar grupos», «Frecuencias y proporciones» y «Serie temporal» enfrentan importe y peso de cada canal en el tiempo. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
8. **El marketplace te ingresa menos de lo vendido y no sabes si son comisiones o pedidos que faltan.** Con «Buscar en otra tabla» cruzas pedidos con los pagos recibidos, «Filas sin pareja en la otra tabla» saca los pedidos no cobrados y «Comparar dos cantidades (arqueo)» enfrenta vendido frente a cobrado. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
9. **Vendes en varias tiendas o marketplaces y cada exportación viene por su lado.** Con «Apilar tablas» juntas todos los pedidos en una sola tabla y «Repetir pasos por cada…» repite el resumen por tienda o canal sin rehacer el lienzo. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
10. **Tienes que enseñar el mes a tu socio sin pasarle la exportación entera.** En Salida e informes montas el informe «Importe por canal» con «Gráfico» y «Texto con huecos», lo envías a dashboard con «Enviar a dashboard» y lo exportas congelado en PDF con título y fecha; «Programar» puede ejecutar el cierre a su hora con el archivo ya cargado. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
11. **Esperas que se conecte a tu tienda, descargue los pedidos o gestione los envíos.** Eso no lo hace: trabaja con el archivo que exportes de cada plataforma, y lo que sí prepara es el resumen por mes y canal, los pedidos que no cuadran con lo cobrado y la comparación entre canales.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No se conecta a tu tienda: trabaja con el archivo que exportes.

## Base general

Esta guía de sector es la base general [Evolución mes a mes: sube, baja o se dispara](guia-general-sec-serie-temporal.md) con los nombres de tu sector y su variante preseleccionada.
