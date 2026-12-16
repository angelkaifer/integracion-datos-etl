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
4. En **4 · Salida e informes**, recoge **«Ventas y stock por producto»**:
   Unidades e importe vendidos, stock y aviso de reposición. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Ventas ficticias de un producto: 40 unidades por 200 €; inventario: stock 5, mínimo 10.
- Sale: El producto sale con sus ventas, su stock y marcado para reponer por estar bajo el mínimo.

## El informe que obtienes

La plantilla deja preparado el informe **«Productos por situación de stock»** en **5 · Dashboard**, agrupado por `situacion` y contando filas. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **No sabes qué productos están bajo el stock mínimo hasta que se acaban en la tienda.** La plantilla cruza ventas con inventario y marca en «Ventas y stock por producto» qué hay que reponer, con unidades vendidas, stock y mínimo en la misma fila. Plantilla secundaria: «Qué hay que reponer o fabricar, y cuánto» (`sec-reponer-fabricar`), en «¿Qué quieres resolver?».
2. **Se vende un producto que no está en el inventario, o hay stock de algo que no se vende nunca.** Con «Filas sin pareja en la otra tabla» sacas ambas listas: referencias vendidas sin ficha y referencias con stock y cero ventas, que es donde se queda el dinero parado. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
3. **El mismo producto aparece con nombres distintos en ventas y en inventario, y el cruce no lo encuentra.** Con «Limpiar espacios», «Cambiar valores» y «Buscar parecidos en otra tabla» unificas las variantes una vez y el cruce queda hecho para las semanas siguientes. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
4. **El stock sale negativo o no coincide con lo que hay en la estantería.** Con «Comprobar calidad» señalas stocks imposibles y con «Comparar dos cantidades (arqueo)» enfrentas el stock del archivo con el recuento que traigas, para ver el descuadre producto a producto. Plantilla secundaria: «Pagos parciales: cuánto falta de verdad» (`sec-arqueo-parcial`), en «¿Qué quieres resolver?».
5. **El archivo de ventas trae líneas repetidas porque exportaste dos veces el mismo periodo.** «Quitar repetidos» limpia las líneas duplicadas antes de «Agrupar y resumir» por producto, para no inflar unidades ni importe. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
6. **Hay producto parado: mucho stock y ventas flojas, ocupando sitio y dinero.** Con «Columna según condición» marcas los que superan cierto stock con pocas ventas y con «Ordenar» los pones arriba de la lista para decidir rebaja, devolución o dejar de pedirlos. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
7. **Tienes varias tiendas y cada una exporta su archivo con su formato.** Con «Apilar tablas» juntas las ventas de todas, «Repetir pasos por cada…» repite el control tienda a tienda y en Salida e informes «Comparar grupos» enfrenta el stock y las ventas de cada una. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
8. **Hay lotes que caducan y te enteras cuando ya no se pueden vender.** Si tu inventario trae fecha de caducidad, «Vencimientos y caducidades» ordena los lotes por lo que caduca antes para sacarlos o rebajarlos a tiempo. Plantilla secundaria: «Vencimientos por urgencia: vencido, esta semana, próximo» (`sec-vencimientos-proximos`), en «¿Qué quieres resolver?».
9. **No sabes si un producto vende cada vez más o se está apagando.** Guardas la foto congelada de cada semana y el histórico compara semana a semana; «Acumulado y media móvil» suaviza los picos y «Serie temporal» muestra la tendencia por producto. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
10. **Pides al proveedor de memoria y unas veces te quedas corto y otras te sobra.** Con «Qué necesito fabricar o comprar» calculas cuánto pedir según stock actual, mínimo y ritmo de ventas, y la lista sale en la salida para descargarla o exportarla a tu base de datos. Plantilla secundaria: «Qué hay que reponer o fabricar, y cuánto» (`sec-reponer-fabricar`), en «¿Qué quieres resolver?».
11. **Esperas que haga el pedido al proveedor o que se conecte a tu caja.** Eso no lo hace: trabaja con los archivos de ventas e inventario que exportes, y lo que sí prepara es la lista de qué reponer, cuánto y qué está parado o descuadrado.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No hace pedidos al proveedor: señala qué conviene reponer.

## Base general

Esta guía de sector es la base general [Total por cliente, comunidad, sede o producto](guia-general-sec-agrupar-total.md) con los nombres de tu sector y su variante preseleccionada.
