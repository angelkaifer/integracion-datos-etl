# Hostelería — Food cost de restaurante

## Para quién

Para saber qué plato gana dinero y cuál se lo come. Tipos de negocio: restaurante, bar, hostelería, cocina.
Ritmo habitual: mensual.

## Qué archivos sueles traer

Ventas por plato + coste de cada plato. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus ventas por plato**: columnas `plato, unidades, precio`.
- **El coste de cada plato**: columnas `plato, coste_unitario`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «restaurante», «food cost», «platos», «cocina», «margen». También está en «Ver las 24 plantillas por
sector», en Hostelería, como **«Food cost de restaurante»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Ventas por plato.
   2. Traer el coste de cada plato.
   3. Ingreso por plato.
   4. Coste por plato.
   5. Porcentaje de coste sobre ingreso.
   Cruza ventas con el coste unitario de cada plato. Espera en ventas: plato, unidades, precio; en costes: plato, coste_unitario.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Food cost por plato»**:
   Ingreso, coste y porcentaje de coste por plato. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Plato ficticio: 100 unidades a 12 €, coste unitario 3,60 €.
- Sale: Ingreso 1.200 €, coste 360 €, porcentaje de coste el 30 %.

## El informe que obtienes

La plantilla deja preparado el informe **«Coste total por plato»** en **5 · Dashboard**, agrupado por `plato` y sumando `coste_total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **No sabes qué plato gana dinero y cuál se lo come.** La plantilla cruza ventas por plato con su coste unitario y saca en «Food cost por plato» ingreso, coste y porcentaje de coste sobre ingreso de cada plato.
2. **Sube el precio de un ingrediente y el coste de media carta queda desactualizado.** Si traes los ingredientes de cada plato, «Coste de una receta o producto» recalcula el coste del plato con los precios nuevos, sin rehacer escandallo a escandallo a mano. Plantilla secundaria: «Rendimiento por unidad: coste, margen o conversión» (`sec-ratio-rendimiento`), en «¿Qué quieres resolver?».
3. **Se vende un plato que no tiene coste calculado, o tienes coste de platos que ya no están en carta.** Con «Filas sin pareja en la otra tabla» sacas ambas listas: platos vendidos sin coste, que salen del cálculo sin avisar, y costes de platos retirados que ya no pintan nada. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
4. **La caja nombra el plato de una manera y cocina de otra, y el cruce no los junta.** Con «Limpiar espacios», «Cambiar valores» y «Buscar parecidos en otra tabla» unificas los nombres una vez y el cruce queda hecho para los meses siguientes. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
5. **Hay género que caduca en la cámara y se tira sin que nadie lo vea venir.** Si tu inventario trae fechas, «Vencimientos y caducidades» ordena lo que caduca antes, y con «Qué necesito fabricar o comprar» ajustas la compra a lo que de verdad se vende. Plantilla secundaria: «Vencimientos por urgencia: vencido, esta semana, próximo» (`sec-vencimientos-proximos`), en «¿Qué quieres resolver?».
6. **El menú del día se vende a un precio único y no sabes cuánto coste lleva cada parte.** Con «Repartir un total» distribuyes el precio o el coste del menú entre sus platos, para que el porcentaje de coste del menú no esconda un primero o un segundo ruinoso. Plantilla secundaria: «Repartir un gasto entre socios, obras o platos» (`sec-prorrateo-reparto`), en «¿Qué quieres resolver?».
7. **Un plato estrella deja de vender o su coste sube mes a mes y te enteras tarde.** La foto congelada de cada mes alimenta el histórico, y «Serie temporal», «Acumulado y media móvil» y «Comparar grupos» muestran unidades y porcentaje de coste por plato en el tiempo. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
8. **Tienes varios locales y cada uno vende y compra por su lado.** Con «Apilar tablas» juntas las ventas de todos, «Repetir pasos por cada…» repite el food cost local a local y en Salida e informes comparas el mismo plato entre locales. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
9. **Las unidades vienen vacías, el precio como texto o hay devoluciones mezcladas con ventas.** Con «Cambiar el tipo», «Quitar filas incompletas» y «Comprobar calidad» dejas la tabla limpia, y las filas apartadas quedan contadas en las cuentas reconciliadas y visibles en «Ver filas con errores». Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
10. **Tienes que enseñar a tu socio o a cocina dónde se va el margen, sin pasar la hoja entera.** En Salida e informes, «Gráfico» enfrenta unidades vendidas y porcentaje de coste por plato, «Descriptivos» resume la carta y el informe «Coste total por plato» se exporta congelado en PDF con título y fecha o se envía a dashboard. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
11. **Esperas que ponga los precios de la carta, haga el pedido al proveedor o se conecte a tu caja.** Eso no lo hace: trabaja con las ventas y costes que tú exportes, y lo que sí prepara es el coste y el margen por plato para que decidas precios, carta y compras tú.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No calcula escandallos ni precios: usa el coste que ya tienes.

## Base general

Esta guía de sector es la base general [Qué hay que reponer o fabricar, y cuánto](guia-general-sec-reponer-fabricar.md) con los nombres de tu sector y su variante preseleccionada.
