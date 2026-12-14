# General — Preparar facturas vencidas

## Para quién

Para revisar qué facturas han vencido sin pagar.
Ritmo habitual: cuando lo necesites.

## Qué archivos sueles traer

Tu lista de facturas con vencimiento y estado. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus facturas**: columnas `numero, cliente, fecha_vencimiento, importe, estado`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «facturas», «vencidas», «cobros». También está en «Ver las 24 plantillas por
sector», en General, como **«Preparar facturas vencidas»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Quitar filas vacías.
   2. Marcar la situación de cada factura.
   3. Quedarse con las vencidas.
   4. Ordenar por vencimiento.
   Deja la lista de facturas vencidas y sin pagar lista para revisar, ordenada por vencimiento. Espera columnas: numero, cliente, fecha_vencimiento, importe, estado (en estado, «pagada» para las cobradas).
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Facturas vencidas»**:
   Facturas vencidas ordenadas por vencimiento. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Facturas ficticias: una pagada, una vencida sin pagar y otra sin vencer.
- Sale: Solo queda la vencida sin pagar, ordenada por vencimiento para revisarla.

## El informe que obtienes

La plantilla deja preparado el informe **«Importe vencido por cliente»** en **5 · Informes**, agrupado por `cliente` y sumando `importe`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **No sabes qué facturas han vencido sin pagar entre todas las emitidas.** «Columna según condición» marca la situación de cada factura y «Filtrar filas» se queda con las vencidas desde `numero, cliente, fecha_vencimiento, importe, estado`.
2. **Quieres revisar primero la que venció antes.** «Ordenar» por `fecha_vencimiento` deja «Facturas vencidas» de la más antigua a la más reciente.
3. **Un cliente debe varias facturas y quieres el total que te debe.** En Salida, «Agrupar y resumir» por `cliente` suma el importe vencido por cliente.
4. **Hay facturas pagadas mezcladas con las pendientes.** Filtrando por `estado`, con «pagada» para las cobradas, las pagadas quedan fuera y las cuentas reconciliadas (entraron · usadas · apartadas · salieron) muestran cuántas se apartaron.
5. **El estado viene escrito de varias maneras.** «Limpiar espacios» y «Cambiar valores» lo unifican antes de marcar la situación, para que ninguna pagada se cuele como vencida.
6. **Algunas filas vienen vacías o sin fecha de vencimiento.** «Quitar filas vacías» y «Quitar filas incompletas» las apartan, y «Ver filas con errores» enseña cuáles corregir.
7. **Quieres separar lo vencido esta semana de lo vencido hace meses.** «Vencimientos y caducidades» sobre `fecha_vencimiento` clasifica cada factura por su vencimiento.
8. **Cada semana repites la misma revisión con la lista actualizada.** «Repetir con archivo nuevo» rehace la lista sin montar el flujo otra vez, y si trae valores nuevos te lo cuenta en llano sin romper lo guardado.
9. **Te piden enseñar cuánto hay vencido por cliente.** El informe «Importe vencido por cliente» se congela con título y fecha en PDF, y puedes añadir un «Gráfico» y «Enviar a dashboard».
10. **Quieres la lista separada por cliente para tratar cada caso.** «Repetir pasos por cada…» repite el flujo por cliente y descargas cada salida en el formato que necesites.
11. **Esperas que reclame el pago o envíe recordatorios a los clientes.** Eso no lo hace: no reclama ni envía nada a nadie, pero sí deja la lista de vencidas ordenada y reconciliada para que reclames tú.

## La próxima vez

Cuando lo necesites otra vez, no rehaces nada: en Llegada, «Repetir con archivo nuevo» con la lista actualizada y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No reclama el pago ni envía nada a nadie: solo prepara la lista para que la revises.
