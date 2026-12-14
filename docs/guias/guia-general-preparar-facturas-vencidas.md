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

## La próxima vez

Cuando lo necesites otra vez, no rehaces nada: en Llegada, «Repetir con archivo nuevo» con la lista actualizada y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No reclama el pago ni envía nada a nadie: solo prepara la lista para que la revises.
