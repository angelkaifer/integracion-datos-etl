# Distribución y almacén — Descuadres de almacén

## Para quién

Para cruzar el stock del programa con el recuento de estanterías. Tipos de negocio: distribuidora, almacén, distribución, logística.
Ritmo habitual: semanal.
En llano: «Somos una distribuidora y lo que dice el programa no cuadra con las estanterías.»


## Qué archivos sueles traer

Stock del programa + recuento físico por referencia. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **El stock del programa**: columnas `referencia, stock_sistema`.
- **Tu recuento**: columnas `referencia, stock_contado`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «distribuidora», «distribucion», «mayorista», «almacen», «recuento», «descuadre». También está en «Ver las 24 plantillas por
sector», en Distribución y almacén, como **«Descuadres de almacén»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Traer lo contado de cada referencia.
   2. Diferencia contado menos programa.
   3. Marcar si cuadra.
   Cruza por referencia el stock del programa con el contado. Espera en programa: referencia, stock_sistema; en recuento: referencia, stock_contado.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Descuadres por referencia»**:
   Diferencia por referencia y qué cuadra o no. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Recuento ficticio: referencia A1, programa 10, contado 8.
- Sale: A1: diferencia −2, marcada «descuadre» para revisarla. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Referencias por situación»** en **5 · Dashboard**, agrupado por `situacion` y contando filas. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **Lo que dice el programa no cuadra con las estanterías y el cruce se hace a ojo.** «Buscar en otra tabla» trae lo contado de cada referencia junto al stock del programa y «Calculadora» saca la diferencia; «Columna según condición» marca qué cuadra y qué es descuadre. Plantilla secundaria: «Pagos parciales: cuánto falta de verdad» (`sec-arqueo-parcial`), en «¿Qué quieres resolver?».
2. **Hay referencias en el programa que nadie contó y referencias contadas que no están en el programa.** «Filas sin pareja en la otra tabla» saca las dos listas por separado, que es donde suelen estar los errores de alta y las referencias olvidadas en el recuento. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
3. **La misma referencia viene con espacios, guiones o mayúsculas distintas en cada archivo.** «Limpiar espacios» y «Buscar y reemplazar» unifican el código antes de cruzar, y «Buscar parecidos en otra tabla» propone las parejas dudosas para que las confirmes. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
4. **El recuento trae la misma referencia dos veces porque la contaron dos personas.** «Quitar repetidos» deja una fila por referencia o «Agrupar y resumir» suma lo contado por partes, según cómo se hizo el recuento. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
5. **Aparecen stocks negativos o cantidades imposibles que nadie detecta hasta que falta género.** «Comprobar datos» y «Filtrar filas» apartan esas referencias con cuentas reconciliadas (entraron · usadas · apartadas · salieron) para revisarlas antes de dar el stock por bueno. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
6. **No todos los descuadres importan igual: falta saber cuáles valen más dinero.** Cruzando con tu archivo de precios mediante «Buscar en otra tabla» y ordenando con «Ordenar», la lista de descuadres sale empezando por los de mayor importe. Plantilla secundaria: «Pagos parciales: cuánto falta de verdad» (`sec-arqueo-parcial`), en «¿Qué quieres resolver?».
7. **Cada semana se repite el recuento y no se sabe si el almacén mejora o empeora.** Con «Repetir con archivo nuevo» ejecutas el mismo cruce y la foto congelada de cada semana alimenta el histórico para comparar descuadres semana a semana. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
8. **Hay que repetir el cruce por almacén o por pasillo y entregar cada lista a su encargado.** «Repetir pasos por cada…» repite el flujo por cada almacén y la salida se descarga en el formato que necesites para repartirla. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
9. **Además del descuadre, hay género que caduca en la estantería sin que nadie lo vea.** Si tu archivo trae lote y fecha, «Vencimientos y caducidades» lista lo que caduca pronto junto al stock contado para sacarlo antes. Plantilla secundaria: «Pagos parciales: cuánto falta de verdad» (`sec-arqueo-parcial`), en «¿Qué quieres resolver?».
10. **Del recuento sale también qué hay que reponer.** «Qué necesito fabricar o comprar» compara el stock contado con el mínimo que tú marques y prepara la lista de referencias a pedir. Plantilla secundaria: «Qué hay que reponer o fabricar, y cuánto» (`sec-reponer-fabricar`), en «¿Qué quieres resolver?».
11. **Quieres que ajuste el stock en tu programa de almacén y haga el pedido al proveedor.** Eso no lo hace: no se conecta a tu programa ni pide nada. Lo que sí prepara es la lista de descuadres por referencia y el informe congelado con título y fecha en PDF para que el ajuste lo hagas tú con la lista delante.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No ajusta tu almacén ni tu programa: señala los descuadres.

## Base general

Esta guía de sector es la base general [Traer datos de otra lista](guia-general-gen-traer-datos-otra-lista.md) con los nombres de tu sector y su variante preseleccionada.
