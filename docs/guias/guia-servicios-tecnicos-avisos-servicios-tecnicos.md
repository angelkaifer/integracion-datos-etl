# Servicios técnicos — Avisos y reparaciones por técnico

## Para quién

Para ver avisos, horas e importe por técnico y estado, sin contar a mano. Tipos de negocio: servicios técnicos, servicio técnico, mantenimiento, instalaciones.
Ritmo habitual: semanal.
En llano: «Tenemos técnicos en la calle y quiero ver avisos pendientes y horas por técnico.»


## Qué archivos sueles traer

Avisos u órdenes con técnico, fecha, estado, horas e importe. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus avisos**: columnas `tecnico, cliente, fecha, estado, horas, importe`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «servicios tecnicos», «servicio tecnico», «avisos», «reparaciones», «tecnicos», «ordenes de trabajo». También está en «Ver las 24 plantillas por
sector», en Servicios técnicos, como **«Avisos y reparaciones por técnico»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Avisos por técnico y estado.
   Resume avisos por técnico y estado. Espera columnas: tecnico, cliente, fecha, estado, horas, importe.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Avisos por técnico y estado»**:
   Avisos, horas e importe por técnico y estado (pendiente, hecho…). Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Avisos ficticios: Una técnica, 2 hechos (3 h, 180 €) y 1 pendiente.
- Sale: Esa técnica · hecho: 2 avisos, 3 horas, 180 €; Esa técnica · pendiente: 1 aviso. Sin tus datos.

## El informe que obtienes

La plantilla deja preparado el informe **«Avisos por estado»** en **5 · Dashboard**, agrupado por `estado` y sumando `avisos`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **Cada semana cuentas avisos pendientes a mano.** «Agrupar y resumir» por `tecnico` y `estado` da avisos, horas e importe desde `tecnico, cliente, fecha, estado, horas, importe`. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **No sabes qué técnico lleva más carga pendiente.** Ordenando la salida «Avisos por técnico y estado» con «Ordenar» ves quién acumula pendientes y horas sin repasar parte a parte. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
3. **El mismo estado viene escrito de varias maneras y se cuenta por separado.** «Limpiar espacios» y «Cambiar valores» unifican `estado` antes de agrupar, para que pendiente sea siempre pendiente. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
4. **Hay avisos repetidos porque se exportó dos veces la misma semana.** «Quitar repetidos» deja un aviso por fila repetida y las cuentas reconciliadas (entraron · usadas · apartadas · salieron) muestran lo apartado. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
5. **Faltan horas o importe en avisos ya hechos.** «Quitar filas incompletas» los aparta y «Ver filas con errores» señala cuáles completar antes de cerrar la semana. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
6. **Quieres saber qué clientes repiten aviso.** En Salida e informes, «Agrupar y resumir» por `cliente` y «Frecuencias y proporciones» muestran qué clientes concentran avisos. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
7. **Necesitas el resumen separado por técnico para repartirlo.** «Repetir pasos por cada…» repite el flujo por técnico y descargas cada salida en el formato que necesites. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
8. **La semana nueva trae un técnico o un estado nuevo.** «Repetir con archivo nuevo» te lo cuenta en llano sin romper lo guardado, y decides si entra en el resumen. Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
9. **Te piden enseñar cómo va el servicio en una reunión.** El informe «Avisos por estado» se congela con título y fecha en PDF, y un «Gráfico» en Salida e informes puede ir a «Enviar a dashboard». Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
10. **Quieres comparar semanas y ver si los pendientes bajan.** Guardas la foto congelada de cada cierre y el histórico compara avisos, horas e importe semana a semana. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
11. **Esperas que asigne avisos a técnicos o avise a los clientes.** Eso no lo hace: no asigna ni envía avisos, pero sí deja pendientes, horas e importe por técnico preparados para repartir el trabajo.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No asigna avisos ni avisa a clientes: resume tus partes para revisarlos.

## Base general

Esta guía de sector es la base general [Total por cliente, comunidad, sede o producto](guia-general-sec-agrupar-total.md) con los nombres de tu sector y su variante preseleccionada.
