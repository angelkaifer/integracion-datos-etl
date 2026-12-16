# Academia y clínica — Cobros e impagos

## Para quién

Para tener la lista de cuotas pendientes ordenada por urgencia. Tipos de negocio: academia, clínica, escuela, consulta.
Ritmo habitual: semanal.

## Qué archivos sueles traer

Cuotas con cliente, importe, vencimiento y estado. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus cuotas**: columnas `cliente, concepto, cuota, vencimiento, estado`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «impagos», «cobros», «cuotas», «academia», «clinica», «vencidas». También está en «Ver las 24 plantillas por
sector», en Academia y clínica, como **«Cobros e impagos»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Quedarse con lo no pagado.
   2. Ordenar por urgencia de vencimiento.
   Se queda con lo no pagado y lo ordena por vencimiento. Espera columnas: cliente, concepto, cuota, vencimiento, estado (en estado, «pagada» para las cobradas).
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Cobros pendientes por urgencia»**:
   Impagos ordenados: vencidos primero, con días de retraso. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Cuotas ficticias: una pagada, una pendiente que venció ayer y otra que vence la semana que viene.
- Sale: La pagada no sale; la vencida va primero con sus días de retraso y después la próxima.

## El informe que obtienes

La plantilla deja preparado el informe **«Importe pendiente por estado»** en **5 · Dashboard**, agrupado por `estado del vencimiento` y sumando `cuota`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **La lista de cuotas pendientes está desordenada y no sabes por dónde empezar a reclamar.** La plantilla se queda con lo no pagado y lo ordena por vencimiento en «Cobros pendientes por urgencia», con los vencidos primero y sus días de retraso.
2. **Alguien paga una parte de la cuota o paga un importe distinto y sigue saliendo como impago entero.** Con «Buscar en otra tabla» cruzas las cuotas con los cobros del banco y «Comparar dos cantidades (arqueo)» enfrenta cuota frente a cobrado, para ver cuánto falta de verdad. Plantilla secundaria: «Pagos parciales: cuánto falta de verdad» (`sec-arqueo-parcial`), en «¿Qué quieres resolver?».
3. **Un cliente acumula varias cuotas y nadie suma su deuda total.** Con «Agrupar y resumir» por cliente sacas importe pendiente y número de cuotas de cada uno, y con «Ordenar» pones arriba a quien más debe o más tiempo lleva sin pagar. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
4. **Quieres avisar antes de que venza la cuota, no cuando ya es impago.** Con «Vencimientos y caducidades» y «Filtrar filas» por fecha sacas lo que vence esta semana, separado de lo ya vencido, para preparar los avisos con tiempo. Plantilla secundaria: «Vencimientos por urgencia: vencido, esta semana, próximo» (`sec-vencimientos-proximos`), en «¿Qué quieres resolver?».
5. **El estado se escribe de cinco maneras —pagada, pagado, pendiente, PENDIENTE— y el filtro deja fuera cuotas.** Con «Limpiar espacios» y «Cambiar valores» unificas los estados una vez, y con «Buscar parecidos en otra tabla» detectas clientes escritos con variantes que parten su deuda en dos. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
6. **Se siguen generando cuotas de clientes dados de baja, o hay clientes activos sin cuota.** Con «Filas sin pareja en la otra tabla» cruzas cuotas con tu lista de clientes activos y sacas ambas listas para corregirlas en origen. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
7. **Tienes varios grupos, actividades o sedes y la morosidad no se reparte igual.** Con «Repetir pasos por cada…» repites la lista de impagos grupo a grupo o sede a sede, y en Salida e informes «Comparar grupos» enfrenta importe pendiente y proporción de impago de cada uno. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
8. **No sabes si la morosidad sube o baja mes a mes.** La foto congelada de cada semana o mes alimenta el histórico, y «Serie temporal» y «Frecuencias y proporciones» muestran el importe pendiente por estado en el tiempo. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
9. **Al generar las cuotas del mes se duplican algunas, y hay cuotas sin vencimiento o a cero.** Con «Quitar repetidos» y «Comprobar calidad» limpias la lista, y lo apartado queda contado en las cuentas reconciliadas (entraron · usadas · apartadas · salieron) y visible en «Ver filas con errores». Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
10. **Dirección pide el importe pendiente sin querer la lista entera de clientes.** En Salida e informes montas el informe «Importe pendiente por estado» con «Agrupar y resumir», «Gráfico» y «Texto con huecos», lo envías a dashboard con «Enviar a dashboard» y lo exportas congelado en PDF con título y fecha; «Programar» puede ejecutar la lista semanal a su hora con el archivo ya cargado. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
11. **Esperas que reclame a los clientes, envíe avisos o cobre las cuotas por tarjeta.** Eso no lo hace: trabaja con el archivo de cuotas que tú exportes, y lo que sí prepara es la lista ordenada por urgencia, con deuda por cliente y vencimientos próximos, para que reclames tú.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No reclama ni envía avisos: prepara la lista para que la revises.

## Base general

Esta guía de sector es la base general [Vencimientos por urgencia: vencido, esta semana, próximo](guia-general-sec-vencimientos-proximos.md) con los nombres de tu sector y su variante preseleccionada.
