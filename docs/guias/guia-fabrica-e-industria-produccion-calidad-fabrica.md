# Fábrica e industria — Producción y calidad por orden

## Para quién

Para ver por orden cuánto se fabricó bien y cuánto se desechó. Tipos de negocio: fábrica, industria, producción.
Ritmo habitual: semanal.

## Qué archivos sueles traer

Partes de turno con orden, piezas buenas y malas. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus partes de turno**: columnas `orden, turno, piezas_buenas, piezas_malas`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «fabrica», «produccion», «calidad», «orden», «turno», «piezas». También está en «Ver las 24 plantillas por
sector», en Fábrica e industria, como **«Producción y calidad por orden»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Resumir por orden.
   2. Total de piezas.
   3. Porcentaje de piezas buenas.
   Resume los partes por orden y calcula el porcentaje bueno. Espera columnas: orden, turno, piezas_buenas, piezas_malas.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Producción por orden»**:
   Piezas buenas, malas, total y porcentaje bueno por orden. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Orden ficticia con dos turnos: 900 piezas buenas y 100 malas en total.
- Sale: Total 1.000 piezas, porcentaje de piezas buenas el 90 %.

## El informe que obtienes

La plantilla deja preparado el informe **«Piezas buenas por orden»** en **5 · Dashboard**, agrupado por `orden` y sumando `buenas`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **Los partes de turno se suman a mano para saber cómo fue cada orden.** «Agrupar y resumir» junta los partes por orden y «Calculadora» saca el total de piezas y el porcentaje de piezas buenas de la salida «Producción por orden». Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **Un turno rinde peor que otro y nadie lo ve hasta fin de mes.** Agrupando también por turno y usando «Comparar grupos» en Salida e informes, el porcentaje de piezas buenas de cada turno queda uno junto a otro. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
3. **El mismo parte se entrega dos veces y la orden sale inflada.** «Quitar repetidos» elimina el parte duplicado antes de resumir, y las cuentas reconciliadas (entraron · usadas · apartadas · salieron) confirman cuántas filas entraron y cuántas salieron. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
4. **Faltan partes de algún turno o vienen con casillas en blanco.** «Quitar filas incompletas» y «Comprobar calidad» apartan esos partes y los dejan a la vista para reclamarlos al turno que no los entregó. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
5. **Las piezas vienen como texto o con cantidades imposibles, como más malas que fabricadas.** «Cambiar el tipo» pasa las cantidades a número y «Comprobar datos» señala las filas que no pueden ser, sin que desaparezcan en silencio. Plantilla secundaria: «Importes y cantidades que vienen como texto» (`sec-texto-a-numeros`), en «¿Qué quieres resolver?».
6. **La calidad de una orden empeora poco a poco y se nota tarde.** «Serie temporal» y «Acumulado y media móvil» en Salida e informes muestran la tendencia del porcentaje bueno semana a semana sobre la foto congelada de cada cierre. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
7. **Cada semana se repite el mismo resumen y se rehace la hoja.** «Repetir con archivo nuevo» ejecuta el flujo guardado con los partes de la semana y «Programar» puede lanzarlo solo a su hora. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
8. **Hay varias líneas o plantas y cada responsable quiere solo lo suyo.** «Repetir pasos por cada…» repite el resumen por línea o planta y cada salida se descarga por separado. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
9. **Saber las piezas buenas no basta: hace falta el coste de lo desechado.** Cruzando con tu archivo de costes con «Buscar en otra tabla» o con «Coste de una receta o producto», el desperdicio de cada orden sale también en euros. Plantilla secundaria: «Rendimiento por unidad: coste, margen o conversión» (`sec-ratio-rendimiento`), en «¿Qué quieres resolver?».
10. **Para la orden siguiente hay que saber qué material falta.** «Qué necesito fabricar o comprar» compara lo que pide la orden con el stock que traigas y prepara la lista de lo que hay que fabricar o comprar. Plantilla secundaria: «Qué hay que reponer o fabricar, y cuánto» (`sec-reponer-fabricar`), en «¿Qué quieres resolver?».
11. **Quieres que pare la máquina cuando la calidad cae o que planifique la producción.** Eso no lo hace: no se conecta a las máquinas ni planifica. Lo que sí prepara es el resumen por orden y turno y el informe congelado con título y fecha en PDF para decidir con las cifras delante.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No para máquinas ni planifica producción: resume tus partes.

## Base general

Esta guía de sector es la base general [Rendimiento por unidad: coste, margen o conversión](guia-general-sec-ratio-rendimiento.md) con los nombres de tu sector y su variante preseleccionada.
