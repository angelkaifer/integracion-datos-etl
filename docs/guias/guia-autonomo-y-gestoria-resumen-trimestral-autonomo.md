# Autónomo y gestoría — Resumen trimestral del autónomo

## Para quién

Para preparar el trimestre sin sumar facturas a mano. Tipos de negocio: autónomo, gestoría, asesoría.
Ritmo habitual: trimestral.

## Qué archivos sueles traer

Tus facturas emitidas y recibidas del trimestre. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus facturas**: columnas `numero, tipo, fecha, base, iva, total`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «trimestre», «iva», «autonomo», «impuestos», «modelo», «asesoria». También está en «Ver las 24 plantillas por
sector», en Autónomo y gestoría, como **«Resumen trimestral del autónomo»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Sacar el trimestre.
   2. Resumir por trimestre y tipo.
   Agrupa base, IVA y total por trimestre y tipo. Espera columnas: numero, tipo (emitida/recibida), fecha, base, iva, total.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Resumen trimestral»**:
   Base, IVA y total por trimestre y tipo de factura. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Facturas ficticias de un trimestre: emitidas con total 1.210 € y recibidas con total 242 €.
- Sale: Dos filas, una por tipo, con base, IVA y total sumados de ese trimestre.

## El informe que obtienes

La plantilla deja preparado el informe **«Total por tipo de factura»** en **5 · Dashboard**, agrupado por `tipo` y sumando `total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **Sumar base, IVA y total de tres meses de facturas a mano, separando emitidas y recibidas.** La plantilla saca el trimestre de la fecha y agrupa base, IVA y total por trimestre y tipo; la salida «Resumen trimestral» trae las dos filas listas para revisar.
2. **Se cuela una factura de otro trimestre porque la exportaste con un rango de fechas más amplio.** Con «Sacar parte de la fecha» y «Filtrar filas» dejas solo el trimestre que toca, y las de fuera quedan apartadas con su cuenta reconciliada, no mezcladas en la suma. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
3. **Hay rectificativas y abonos con importe negativo que no sabes si restan.** Con «Columna según condición» las marcas como tales y «Agrupar y resumir» las resta dentro de su tipo, para ver el neto del trimestre y también cuánto suman los abonos por separado. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
4. **Mezclas tipos de IVA distintos y el total no te dice cuánto va a cada tipo.** Con «Calculadora» sacas el porcentaje que representa el IVA sobre la base de cada factura y agrupas por ese porcentaje, así ves base e IVA separados por tipo sin clasificar factura a factura. Plantilla secundaria: «Rendimiento por unidad: coste, margen o conversión» (`sec-ratio-rendimiento`), en «¿Qué quieres resolver?».
5. **La misma factura entra dos veces porque exportaste dos veces o juntaste dos archivos.** «Quitar repetidos» por número de factura evita que una emitida se sume dos veces y te infle el trimestre. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
6. **Hay facturas con base más IVA distinto del total, por redondeo o por un error al emitirla.** Con «Calculadora» calculas la diferencia y con «Comprobar datos» señalas las que no cuadran; «Ver filas con errores» te las enseña para corregirlas en origen antes de cerrar. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
7. **Faltan facturas incompletas: sin fecha, sin base o sin tipo.** «Quitar filas incompletas» las aparta y las cuentas (entraron · usadas · apartadas · salieron) te dicen cuántas son, para que ninguna desaparezca de la suma sin que lo sepas. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
8. **Quieres saber si este trimestre vendes más o gastas más que el anterior.** Guardas la foto congelada de cada trimestre y el histórico compara trimestre a trimestre; en Salida e informes, «Serie temporal» y «Comparar grupos» muestran la evolución de emitidas frente a recibidas. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
9. **Una gestoría prepara el trimestre de muchos autónomos con el mismo criterio.** Si el archivo trae la columna de cliente, «Repetir pasos por cada…» repite el resumen para cada uno sin rehacer el lienzo, y cada salida se descarga o se exporta a base de datos por separado. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
10. **Tienes que pasar las cifras a tu gestoría en un documento claro, no en una hoja suelta.** Con «Texto con huecos» y «Gráfico» montas el informe «Total por tipo de factura» y lo exportas congelado en PDF con título y fecha, para que quede constancia de qué cifras entregaste y cuándo. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
11. **Esperas que presente el modelo trimestral o que decida qué gasto es deducible.** Eso no lo hace ni calcula el modelo oficial: prepara base, IVA y total por tipo y trimestre, señala las facturas que no cuadran y deja las cifras listas para que tú o tu gestoría las presentéis.

## La próxima vez

El trimestre siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del trimestre y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre para comparar trimestres.

## Lo que no hace

No presenta impuestos ni calcula el modelo oficial: prepara las cifras.

## Base general

Esta guía de sector es la base general [Evolución mes a mes: sube, baja o se dispara](guia-general-sec-serie-temporal.md) con los nombres de tu sector y su variante preseleccionada.
