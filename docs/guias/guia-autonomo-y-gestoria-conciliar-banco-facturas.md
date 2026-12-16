# Autónomo y gestoría — Conciliar banco con facturas

## Para quién

Para quien cierra el mes cruzando el banco a mano. Tipos de negocio: autónomo, gestoría, pyme, asesoría.
Ritmo habitual: mensual.

## Qué archivos sueles traer

Extracto del banco + tus facturas emitidas y recibidas. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus facturas**: columnas `numero, cliente, tipo, fecha, total`.
- **Tu extracto del banco**: columnas `fecha, concepto, importe`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «banco», «conciliar», «cobros», «pagos», «descuadre», «cierre». También está en «Ver las 24 plantillas por
sector», en Autónomo y gestoría, como **«Conciliar banco con facturas»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Conciliar facturas con el banco.
   Cruza tus facturas con los movimientos del banco por importe, con el signo según el tipo de factura. Espera en facturas: numero, cliente, tipo (emitida/recibida), fecha, total; en banco: fecha, concepto, importe.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Conciliación banco y facturas»**:
   Cobros y pagos conciliados y descuadres por revisar. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Una factura emitida ficticia de 121 € y un ingreso del banco de 121 €, más un pago de 30 € sin factura.
- Sale: La factura y el ingreso quedan «conciliada»; el pago de 30 € queda «solo banco» para revisarlo.

## El informe que obtienes

La plantilla deja preparado el informe **«Resultado de la conciliación»** en **5 · Dashboard**, agrupado por `está en` y contando filas. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **No sabes qué facturas quedan sin cobrar o sin pagar a fin de mes.** La plantilla cruza tus facturas con el extracto por importe y signo según el tipo, y la salida «Conciliación banco y facturas» separa lo conciliado de lo que queda «solo banco» o sin pareja para revisarlo. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
2. **En el banco hay cargos que no son facturas: comisiones, intereses, seguros, impuestos.** Con «Filtrar filas» y «Columna según condición» los marcas por concepto y los apartas de la conciliación, para que no aparezcan como descuadres cada mes. Plantilla secundaria: «Pagos parciales: cuánto falta de verdad» (`sec-arqueo-parcial`), en «¿Qué quieres resolver?».
3. **Un cliente paga dos facturas en una sola transferencia, o paga solo una parte.** Con «Agrupar y resumir» sumas las facturas por cliente y con «Comparar dos cantidades (arqueo)» enfrentas ese total a lo cobrado; la diferencia queda a la vista en vez de esconderse en un descuadre genérico. Plantilla secundaria: «Pagos parciales: cuánto falta de verdad» (`sec-arqueo-parcial`), en «¿Qué quieres resolver?».
4. **Hay varias facturas del mismo importe y el cruce puede emparejar la que no es.** Las cuentas reconciliadas (entraron · usadas · apartadas · salieron) te dicen cuántas filas encajaron y cuántas quedaron apartadas, y con «Ver filas con errores» revisas las dudosas antes de dar el mes por cerrado. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
5. **El concepto del banco trae el nombre del cliente abreviado, con mayúsculas o con espacios de más, y no coincide con tu factura.** Con «Limpiar espacios», «Buscar y reemplazar» y «Buscar parecidos en otra tabla» acercas esos nombres sin reescribir el extracto a mano cada mes. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
6. **Descargas el extracto con días solapados del mes anterior y se duplican movimientos.** «Quitar repetidos» elimina las filas repetidas antes de cruzar, para que un mismo cobro no concilie dos veces. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
7. **Una factura de diciembre se cobra en enero y parece impagada en el cierre.** Con «Calcular con fechas» sacas los días entre fecha de factura y fecha de cobro, y con «Vencimientos y caducidades» ordenas lo pendiente por antigüedad para saber qué reclamar primero. Plantilla secundaria: «Vencimientos por urgencia: vencido, esta semana, próximo» (`sec-vencimientos-proximos`), en «¿Qué quieres resolver?».
8. **El banco exporta importes como texto, con coma decimal o con el signo al revés.** «Cambiar el tipo» y «Comprobar datos» dejan los importes como números comparables, y las filas que no encajan quedan apartadas con su cuenta, no borradas en silencio. Plantilla secundaria: «Importes y cantidades que vienen como texto» (`sec-texto-a-numeros`), en «¿Qué quieres resolver?».
9. **Una gestoría repite el mismo cierre para cada cliente.** Con «Repetir pasos por cada…» ejecutas la misma conciliación cliente a cliente sin montar un lienzo nuevo para cada uno, y «Programar» puede dejar la ejecución a su hora cuando los archivos ya están cargados. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
10. **Tienes que enseñar el cierre al cliente o a tu socio sin pasarle tus archivos de trabajo.** En Salida e informes, con «Agrupar y resumir», «Gráfico» y «Texto con huecos» montas el informe «Resultado de la conciliación», lo envías a dashboard con «Enviar a dashboard» y lo exportas congelado en PDF con título y fecha; la foto de cada cierre alimenta el histórico mes a mes. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
11. **Esperas que reclame al cliente que no paga o que se conecte solo a tu banco.** Eso no lo hace: trabaja con el extracto y las facturas que tú exportas, y lo que sí prepara es la lista exacta de qué cuadra, qué falta por cobrar y qué cargo no tiene factura detrás.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No reclama ni paga nada: solo señala qué cuadra y qué no.

## Base general

Esta guía de sector es la base general [Juntar dos archivos por una columna común](guia-general-gen-juntar-dos-archivos.md) con los nombres de tu sector y su variante preseleccionada.
