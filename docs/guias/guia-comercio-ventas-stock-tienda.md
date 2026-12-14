# Comercio — Ventas y stock de tienda

## Para quién

Para ver qué se vende y qué está a punto de acabarse. Tipos de negocio: tienda, comercio, retail.
Ritmo habitual: semanal.

## Qué archivos sueles traer

Ventas por producto + tu inventario actual. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus ventas**: columnas `producto, unidades, importe`.
- **Tu inventario**: columnas `producto, stock, stock_minimo, precio`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «tienda», «ventas», «stock», «inventario», «reposicion». También está en «Ver las 24 plantillas por
sector», en Comercio, como **«Ventas y stock de tienda»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Ventas por producto.
   2. Traer el stock de cada producto.
   3. Marcar qué hay que reponer.
   Resume ventas por producto y las cruza con el inventario. Espera en ventas: producto, unidades, importe; en inventario: producto, stock, stock_minimo, precio.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Ventas y stock por producto»**:
   Unidades e importe vendidos, stock y aviso de reposición. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Ventas ficticias de un producto: 40 unidades por 200 €; inventario: stock 5, mínimo 10.
- Sale: El producto sale con sus ventas, su stock y marcado para reponer por estar bajo el mínimo.

## El informe que obtienes

La plantilla deja preparado el informe **«Productos por situación de stock»** en **5 · Informes**, agrupado por `situacion` y contando filas. Al exportarlo se congela con título y fecha.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No hace pedidos al proveedor: señala qué conviene reponer.
