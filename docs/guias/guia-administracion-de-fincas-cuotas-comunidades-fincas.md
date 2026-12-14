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
4. En **4 · Salida**, recoge **«Cuotas pendientes por comunidad»**:
   Recibos e importe pendientes por comunidad, ordenados por importe. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Recibos ficticios de «Portal A»: 2 pendientes de 50 € y 1 pagada.
- Sale: Portal A: 2 recibos pendientes, 100 €. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Importe pendiente por comunidad»** en **5 · Informes**, agrupado por `comunidad` y sumando `importe_pendiente`. Al exportarlo se congela con título y fecha.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No reclama a vecinos ni emite recibos: prepara la deuda por comunidad.
