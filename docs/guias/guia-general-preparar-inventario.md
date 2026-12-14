# General — Preparar el inventario para revisar

## Para quién

Para revisar qué falta en el almacén y cuánto vale.
Ritmo habitual: cuando lo necesites.

## Qué archivos sueles traer

Tu inventario con stock, mínimo y precio. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tu inventario**: columnas `producto, stock, stock_minimo, precio`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «inventario», «stock», «almacen». También está en «Ver las 24 plantillas por
sector», en General, como **«Preparar el inventario para revisar»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Quitar filas vacías.
   2. Marcar la situación de cada producto.
   3. Calcular el valor en almacén.
   4. Ordenar por producto.
   Señala qué productos están sin stock o por debajo del mínimo y calcula el valor de lo que hay en almacén. Espera columnas: producto, stock, stock_minimo, precio.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Inventario para revisar»**:
   Productos señalados y valor en almacén. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Inventario ficticio: un producto sin stock, otro bajo el mínimo y otro con stock de sobra.
- Sale: Cada producto sale señalado por su situación y con el valor de lo que hay en almacén.

## El informe que obtienes

La plantilla deja preparado el informe **«Valor en almacén por situación»** en **5 · Informes**, agrupado por `situacion` y sumando `valor_en_almacen`. Al exportarlo se congela con título y fecha.

## La próxima vez

Cuando lo necesites otra vez, no rehaces nada: en Llegada, «Repetir con archivo nuevo» con la lista actualizada y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No hace pedidos ni cambia tu almacén: solo señala qué conviene revisar.
