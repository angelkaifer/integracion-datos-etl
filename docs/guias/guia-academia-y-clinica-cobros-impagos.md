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
4. En **4 · Salida**, recoge **«Cobros pendientes por urgencia»**:
   Impagos ordenados: vencidos primero, con días de retraso. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Cuotas ficticias: una pagada, una pendiente que venció ayer y otra que vence la semana que viene.
- Sale: La pagada no sale; la vencida va primero con sus días de retraso y después la próxima.

## El informe que obtienes

La plantilla deja preparado el informe **«Importe pendiente por estado»** en **5 · Informes**, agrupado por `estado del vencimiento` y sumando `cuota`. Al exportarlo se congela con título y fecha.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No reclama ni envía avisos: prepara la lista para que la revises.
