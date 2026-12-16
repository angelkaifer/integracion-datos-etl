# Alojamiento y turismo — Ocupación e ingresos por mes y canal

## Para quién

Para ver qué canal trae reservas y a qué precio por noche. Tipos de negocio: hotel, hostal, alojamiento, casa rural, apartamento turístico.
Ritmo habitual: mensual.
En llano: «Llevo un alojamiento y quiero ver reservas, noches e ingresos por mes y canal.»


## Qué archivos sueles traer

Reservas con habitación, fecha de entrada, noches, importe y canal. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus reservas**: columnas `habitacion, fecha_entrada, noches, importe, canal`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «alojamiento», «hotel», «hostal», «apartamento turistico», «casa rural», «pension». También está en «Ver las 24 plantillas por
sector», en Alojamiento y turismo, como **«Ocupación e ingresos por mes y canal»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Sacar el mes de entrada.
   2. Reservas por mes y canal.
   3. Importe por noche.
   Resume reservas por mes de entrada y canal. Espera columnas: habitacion, fecha_entrada, noches, importe, canal.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Ocupación por mes y canal»**:
   Reservas, noches, ingresos e importe por noche por mes y canal. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Reservas ficticias de enero por web: 2 reservas, 5 noches, 400 €.
- Sale: Enero · web: 80 € por noche. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Ingresos por canal»** en **5 · Dashboard**, agrupado por `canal` y sumando `importe_total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **No sabes qué canal trae reservas ni a qué precio por noche.** «Sacar parte de la fecha» obtiene el mes de `fecha_entrada` y «Agrupar y resumir» por mes y `canal` da reservas, noches, ingresos e importe por noche desde `habitacion, fecha_entrada, noches, importe, canal`. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **Cada plataforma exporta sus reservas en un archivo distinto.** «Apilar tablas» junta las exportaciones antes de resumir, siempre que traigan las mismas columnas. Plantilla secundaria: «Juntar archivos de cada plataforma, conductor o centro» (`sec-apilar-archivos`), en «¿Qué quieres resolver?».
3. **Una reserva cancelada sigue en la exportación y suma ingresos que no hubo.** «Filtrar filas» la deja fuera del resumen y las cuentas reconciliadas (entraron · usadas · apartadas · salieron) muestran cuántas se apartaron. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
4. **El mismo canal viene escrito de varias formas y se parte en tres.** «Limpiar espacios» y «Cambiar valores» unifican el nombre del canal antes de agrupar. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
5. **Hay reservas sin importe o sin noches.** «Quitar filas incompletas» las aparta y «Ver filas con errores» te enseña cuáles corregir en la exportación. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
6. **Quieres comparar esta temporada con la anterior.** Guardas la foto congelada de cada cierre y el histórico mes a mes compara ocupación e ingresos por canal. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
7. **Te piden un informe de ingresos por canal para el propietario.** El informe «Ingresos por canal» se congela con título y fecha en PDF, y puedes añadir un «Gráfico» en Salida e informes y «Enviar a dashboard». Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
8. **Necesitas el resumen separado por habitación o por canal.** «Repetir pasos por cada…» repite el flujo por cada valor sin copiar pasos a mano. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
9. **El archivo del mes nuevo trae un canal nuevo.** «Repetir con archivo nuevo» te lo cuenta en llano sin romper lo guardado, y decides si ese canal entra en la comparación. Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
10. **Quieres ver si el precio por noche sube cuando sube la ocupación.** En el banco de construcción, «Correlación» entre noches e importe por noche y «Serie temporal» por mes lo muestran con tus propios cierres. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
11. **Esperas que se conecte a la plataforma de reservas y actualice precios o disponibilidad.** Eso no lo hace: no se conecta a ninguna plataforma ni a tu programa de gestión, pero sí trabaja con la exportación que sueltes en Llegada en bruto.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No se conecta a ninguna plataforma de reservas ni a tu programa de gestión: trabaja con la exportación que sueltes.

## Base general

Esta guía de sector es la base general [Rendimiento por unidad: coste, margen o conversión](guia-general-sec-ratio-rendimiento.md) con los nombres de tu sector y su variante preseleccionada.
