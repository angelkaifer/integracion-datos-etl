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
4. En **4 · Salida**, recoge **«Pedidos por mes y canal»**:
   Pedidos e importe por mes y canal. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Pedidos ficticios de enero: 3 por web por 150 € y 2 por marketplace por 80 €.
- Sale: Enero · web: 3 pedidos, 150 €. Enero · marketplace: 2 pedidos, 80 €.

## El informe que obtienes

La plantilla deja preparado el informe **«Importe por canal»** en **5 · Informes**, agrupado por `canal` y sumando `importe_total`. Al exportarlo se congela con título y fecha.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No se conecta a tu tienda: trabaja con el archivo que exportes.
