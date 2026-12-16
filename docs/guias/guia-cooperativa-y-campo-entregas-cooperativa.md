# Cooperativa y campo — Entregas por socio y parcela

## Para quién

Para cerrar la campaña por socio sin sumar entregas a mano. Tipos de negocio: cooperativa, agrícola, campo.
Ritmo habitual: mensual.

## Qué archivos sueles traer

Entregas con socio, parcela, kilos e importe. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus entregas**: columnas `socio, parcela, kilos, importe`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «cooperativa», «socios», «parcela», «entregas», «campana». También está en «Ver las 24 plantillas por
sector», en Cooperativa y campo, como **«Entregas por socio y parcela»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Resumir por socio y parcela.
   2. Precio medio por kilo.
   Resume entregas por socio y parcela. Espera columnas: socio, parcela, kilos, importe.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Entregas por socio y parcela»**:
   Kilos, importe y precio medio por kilo por socio y parcela. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Entregas ficticias de una parcela: 1.000 kilos por 450 € en total.
- Sale: Kilos e importe sumados y precio medio 0,45 € por kilo.

## El informe que obtienes

La plantilla deja preparado el informe **«Kilos por socio»** en **5 · Dashboard**, agrupado por `socio` y sumando `kilos_total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **Cerrar la campaña por socio obliga a sumar entrega a entrega a mano.** «Agrupar y resumir» suma kilos e importe por socio y parcela y «Calculadora» saca el precio medio por kilo en la salida «Entregas por socio y parcela». Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **La misma entrega de báscula se apunta dos veces y el socio sale con kilos de más.** «Quitar repetidos» elimina la entrega duplicada antes de resumir, con cuentas reconciliadas (entraron · usadas · apartadas · salieron) para comprobar el total. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
3. **El mismo socio o la misma parcela vienen escritos de varias maneras según quién apuntó.** «Limpiar espacios» y «Cambiar valores» dejan un solo nombre por socio y parcela, y «Buscar parecidos en otra tabla» propone las parejas dudosas para confirmarlas. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
4. **Hay entregas sin kilos, sin importe o con cantidades imposibles.** «Quitar filas incompletas» y «Comprobar datos» las apartan y quedan a la vista con «Ver filas con errores» para corregirlas con el socio antes de cerrar. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
5. **Cada mes llegan entregas nuevas y el resumen de campaña se rehace.** «Repetir con archivo nuevo» aplica el flujo guardado al archivo del mes; si entra un socio nuevo, te lo cuenta en llano sin romper lo guardado. Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
6. **La junta pide kilos por socio y la evolución de la campaña, no la tabla entera.** El informe «Kilos por socio» agrupa por socio, y «Gráfico» con «Enviar a dashboard» en Salida e informes lo deja listo para enseñar en la reunión. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
7. **Hay que repartir un gasto o un anticipo entre los socios según los kilos entregados.** «Repartir un total» distribuye la cantidad que marques en proporción a los kilos de cada socio, sin hacer las cuentas uno a uno. Plantilla secundaria: «Repartir un gasto entre socios, obras o platos» (`sec-prorrateo-reparto`), en «¿Qué quieres resolver?».
8. **Cada socio quiere su resumen de entregas sin ver el de los demás.** «Repetir pasos por cada…» repite el flujo por socio y «Texto con huecos» prepara el texto de su resumen con sus kilos, su importe y su precio medio. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
9. **No se sabe qué parcela rinde más por superficie.** Cruzando tu archivo de parcelas con «Buscar en otra tabla» y dividiendo con «Calculadora», los kilos por hectárea de cada parcela salen junto a los kilos totales. Plantilla secundaria: «Rendimiento por unidad: coste, margen o conversión» (`sec-ratio-rendimiento`), en «¿Qué quieres resolver?».
10. **Comparar esta campaña con la anterior obliga a rescatar papeles viejos.** La foto congelada de cada cierre y el histórico mes a mes comparan kilos e importe por socio entre campañas sin rehacer nada. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
11. **Quieres que liquide y pague a cada socio y presente los papeles oficiales de la campaña.** Eso no lo hace: no paga ni presenta nada ante ninguna administración. Lo que sí prepara son las cifras por socio y parcela y el informe congelado con título y fecha en PDF para que la liquidación la hagáis vosotros con los números claros.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No liquida ni paga a socios: prepara las cifras de campaña.

## Base general

Esta guía de sector es la base general [Total por cliente, comunidad, sede o producto](guia-general-sec-agrupar-total.md) con los nombres de tu sector y su variante preseleccionada.
