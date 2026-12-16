# Administración de fincas — Cuotas pendientes por comunidad

## Para quién

Para ver qué comunidad debe cuánto, sin repasar recibo a recibo. Tipos de negocio: administración de fincas, administrador de fincas, comunidades.
Ritmo habitual: mensual.
En llano: «Administro fincas y quiero saber qué vecinos no pagan y cuánto debe cada comunidad.»


## Qué archivos sueles traer

Recibos con comunidad, propietario, concepto, cuota, vencimiento y estado. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus recibos**: columnas `comunidad, propietario, concepto, cuota, vencimiento, estado`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «administracion de fincas», «administrador de fincas», «fincas», «comunidad de propietarios», «comunidades», «vecinos». También está en «Ver las 24 plantillas por
sector», en Administración de fincas, como **«Cuotas pendientes por comunidad»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Quedarse con lo no pagado.
   2. Pendiente por comunidad.
   3. Ordenar por importe pendiente.
   Se queda con lo no pagado y lo resume por comunidad. Espera columnas: comunidad, propietario, concepto, cuota, vencimiento, estado (en estado, «pagada» para las cobradas).
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Cuotas pendientes por comunidad»**:
   Recibos e importe pendientes por comunidad, ordenados por importe. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Recibos ficticios de «Portal A»: 2 pendientes de 50 € y 1 pagada.
- Sale: Portal A: 2 recibos pendientes, 100 €. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Importe pendiente por comunidad»** en **5 · Dashboard**, agrupado por `comunidad` y sumando `importe_pendiente`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **No sabes qué comunidad debe cuánto sin repasar recibo a recibo.** «Filtrar filas» se queda con lo no pagado y «Agrupar y resumir» por `comunidad` da recibos e importe pendiente desde `comunidad, propietario, concepto, cuota, vencimiento, estado`. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **Quieres empezar por la comunidad que más debe.** «Ordenar» por importe pendiente pone la mayor deuda primero en «Cuotas pendientes por comunidad». Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
3. **Necesitas saber qué propietarios deben dentro de una comunidad.** Filtrando por esa comunidad y agrupando por `propietario` ves la deuda persona a persona sin tocar el resto. Plantilla secundaria: «Rendimiento por unidad: coste, margen o conversión» (`sec-ratio-rendimiento`), en «¿Qué quieres resolver?».
4. **Hay cuotas vencidas hace meses mezcladas con las de este mes.** «Vencimientos y caducidades» sobre `vencimiento` separa lo vencido de lo que aún no vence. Plantilla secundaria: «Vencimientos por urgencia: vencido, esta semana, próximo» (`sec-vencimientos-proximos`), en «¿Qué quieres resolver?».
5. **El estado viene escrito de varias formas y una pagada parece pendiente.** «Limpiar espacios» y «Cambiar valores» unifican `estado` antes de filtrar, recordando que «pagada» marca las cobradas. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
6. **Un recibo viene sin cuota o sin propietario.** «Quitar filas incompletas» lo aparta y «Ver filas con errores» lo enseña; las cuentas reconciliadas (entraron · usadas · apartadas · salieron) evitan que desaparezca en silencio. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
7. **El mes nuevo trae una comunidad o un concepto nuevo.** «Repetir con archivo nuevo» te lo cuenta en llano sin romper lo guardado, y decides si entra en el resumen. Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
8. **Te piden el estado de deuda para una junta.** El informe «Importe pendiente por comunidad» se congela con título y fecha en PDF, listo para enseñar sin retocar la hoja. Plantilla secundaria: «Rendimiento por unidad: coste, margen o conversión» (`sec-ratio-rendimiento`), en «¿Qué quieres resolver?».
9. **Quieres ver si la deuda de una comunidad baja mes a mes.** Guardas la foto congelada de cada cierre y el histórico mes a mes compara el pendiente por comunidad. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
10. **Necesitas la lista separada por comunidad para cada presidente.** «Repetir pasos por cada…» repite el flujo por comunidad y descargas cada salida en el formato que necesites. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
11. **Esperas que reclame a los vecinos o emita los recibos.** Eso no lo hace: no reclama ni emite recibos, pero sí prepara la deuda por comunidad y propietario para que reclames con la lista clara.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No reclama a vecinos ni emite recibos: prepara la deuda por comunidad.

## Base general

Esta guía de sector es la base general [Total por cliente, comunidad, sede o producto](guia-general-sec-agrupar-total.md) con los nombres de tu sector y su variante preseleccionada.
