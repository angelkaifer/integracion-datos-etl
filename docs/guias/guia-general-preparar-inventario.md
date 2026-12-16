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
4. En **4 · Salida e informes**, recoge **«Inventario para revisar»**:
   Productos señalados y valor en almacén. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Inventario ficticio: un producto sin stock, otro bajo el mínimo y otro con stock de sobra.
- Sale: Cada producto sale señalado por su situación y con el valor de lo que hay en almacén.

## El informe que obtienes

La plantilla deja preparado el informe **«Valor en almacén por situación»** en **5 · Dashboard**, agrupado por `situacion` y sumando `valor_en_almacen`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **No sabes qué productos están sin stock o por debajo del mínimo.** «Columna según condición» marca la situación de cada producto comparando `stock` con `stock_minimo`, desde `producto, stock, stock_minimo, precio`.
2. **Quieres saber cuánto vale lo que hay en el almacén.** «Calculadora» multiplica stock por `precio` y «Agrupar y resumir» suma el valor total en «Inventario para revisar». Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
3. **Hay filas vacías de productos dados de baja.** «Quitar filas vacías» las aparta y las cuentas reconciliadas (entraron · usadas · apartadas · salieron) muestran cuántas salieron del recuento. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
4. **El stock viene como texto y no se puede comparar con el mínimo.** «Cambiar el tipo» lo pasa a número; lo que no encaje queda apartado y contado, no tratado como cero. Plantilla secundaria: «Importes y cantidades que vienen como texto» (`sec-texto-a-numeros`), en «¿Qué quieres resolver?».
5. **Quieres revisar solo lo que falta, sin el resto del catálogo.** «Filtrar filas» por situación deja solo productos sin stock o bajo el mínimo. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
6. **El mismo producto aparece en dos almacenes con filas separadas.** «Agrupar y resumir» por `producto` junta su stock total antes de compararlo con el mínimo. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
7. **Cruzas el inventario con tu lista de proveedores para saber a quién pedir.** «Buscar en otra tabla» trae el proveedor de cada producto, y «Filas sin pareja en la otra tabla» señala productos sin proveedor asignado. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
8. **Cada recuento repites la misma revisión.** «Repetir con archivo nuevo» rehace la revisión con el inventario actualizado, y si trae productos nuevos te lo cuenta en llano sin romper lo guardado. Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
9. **Te piden enseñar el valor en almacén por situación.** El informe «Valor en almacén por situación» se congela con título y fecha en PDF, y un «Gráfico» en Salida e informes puede ir a «Enviar a dashboard». Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
10. **Quieres ver si el valor en almacén crece mes a mes.** Guardas la foto congelada de cada recuento y el histórico mes a mes compara valor y productos bajo el mínimo. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
11. **Esperas que haga los pedidos o actualice tu almacén.** Eso no lo hace: no pide ni cambia tu almacén, pero sí señala qué conviene revisar y cuánto vale lo que hay.

## La próxima vez

Cuando lo necesites otra vez, no rehaces nada: en Llegada, «Repetir con archivo nuevo» con la lista actualizada y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No hace pedidos ni cambia tu almacén: solo señala qué conviene revisar.
