# Seguros — Renovaciones de pólizas

## Para quién

Para que ninguna renovación se escape por fecha. Tipos de negocio: correduría, seguros, corredor de seguros.
Ritmo habitual: mensual.

## Qué archivos sueles traer

Pólizas con cliente, ramo, prima, vencimiento y estado. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus pólizas**: columnas `cliente, ramo, prima, vencimiento, estado`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «correduria», «seguros», «polizas», «renovaciones», «cartera». También está en «Ver las 24 plantillas por
sector», en Seguros, como **«Renovaciones de pólizas»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Quedarse con las no anuladas.
   2. Ordenar por urgencia de vencimiento.
   Aparta las anuladas y ordena por vencimiento. Espera columnas: cliente, ramo, prima, vencimiento, estado (en estado, «anulada» para las canceladas).
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Renovaciones por urgencia»**:
   Pólizas no anuladas ordenadas por urgencia de vencimiento. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Pólizas ficticias: una anulada, una que venció ayer y otra que vence dentro de un mes.
- Sale: La anulada no sale; la vencida va primera por urgencia y después la próxima.

## El informe que obtienes

La plantilla deja preparado el informe **«Prima por estado del vencimiento»** en **5 · Dashboard**, agrupado por `estado del vencimiento` y sumando `prima`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **Las renovaciones se escapan porque nadie mira la lista completa de vencimientos.** «Filtrar filas» aparta las pólizas anuladas y «Ordenar» por vencimiento deja la salida «Renovaciones por urgencia» empezando por la que vence antes. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **Hay pólizas ya vencidas mezcladas con las que vencen dentro de meses.** «Vencimientos y caducidades» separa vencidas, próximas y lejanas, y «Calcular con fechas» saca los días que quedan para cada una. Plantilla secundaria: «Vencimientos por urgencia: vencido, esta semana, próximo» (`sec-vencimientos-proximos`), en «¿Qué quieres resolver?».
3. **La misma póliza aparece dos veces porque se exportó de dos compañías o dos veces del programa.** «Quitar repetidos» deja una fila por póliza antes de ordenar la lista de trabajo. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
4. **El estado viene escrito de varias maneras y las anuladas no se apartan bien.** «Limpiar espacios» y «Cambiar valores» unifican los estados para que «anulada» sea siempre «anulada» y el filtro no deje escapar ninguna. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
5. **Las primas llegan como texto y no se puede sumar la cartera.** «Cambiar el tipo» las pasa a número y las filas que no encajan quedan apartadas con cuentas reconciliadas (entraron · usadas · apartadas · salieron), visibles con «Ver filas con errores». Plantilla secundaria: «Importes y cantidades que vienen como texto» (`sec-texto-a-numeros`), en «¿Qué quieres resolver?».
6. **No sabes cuánta prima vence este mes ni por qué ramo.** «Agrupar y resumir» suma la prima por ramo y por estado del vencimiento, y el informe «Prima por estado del vencimiento» lo deja listo para enseñar. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
7. **Un cliente tiene dos pólizas del mismo ramo que se pisan en fechas y paga dos veces por lo mismo.** «Detectar solapes» señala las pólizas del mismo cliente y ramo cuyas fechas se solapan para revisarlas con el cliente. Plantilla secundaria: «Fechas que se pisan: pólizas, reservas o turnos solapados» (`sec-solapes`), en «¿Qué quieres resolver?».
8. **Los recibos devueltos no se cruzan con la cartera y el impago se descubre tarde.** Cruzando tu archivo de recibos con «Buscar en otra tabla» y sacando los que no tienen pareja con «Filas sin pareja en la otra tabla», la lista de impagos sale junto a la póliza que los originó. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
9. **Cada comercial o ramo necesita su lista de renovaciones del mes.** «Repetir pasos por cada…» repite el flujo por comercial o ramo y cada salida se descarga por separado; «Programar» puede preparar la lista solo a su hora. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
10. **Comparar la cartera con el mes anterior obliga a guardar hojas sueltas.** «Repetir con archivo nuevo» reutiliza el flujo, la foto congelada de cada cierre alimenta el histórico mes a mes y «Histórico de cambios» muestra qué pólizas entraron, salieron o cambiaron de prima. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
11. **Quieres que avise a cada cliente y renueve la póliza con la compañía.** Eso no lo hace: no envía avisos ni renueva nada. Lo que sí prepara es la lista por urgencia con la prima de cada vencimiento, y el informe congelado con título y fecha en PDF para trabajar sobre ella.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No renueva ni avisa a clientes: prepara la lista por urgencia.

## Base general

Esta guía de sector es la base general [Vencimientos por urgencia: vencido, esta semana, próximo](guia-general-sec-vencimientos-proximos.md) con los nombres de tu sector y su variante preseleccionada.
