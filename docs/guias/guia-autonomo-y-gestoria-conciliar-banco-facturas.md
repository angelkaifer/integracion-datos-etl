# Autónomo y gestoría — Conciliar banco con facturas

## Para quién

Para quien cierra el mes cruzando el banco a mano. Tipos de negocio: autónomo, gestoría, pyme, asesoría.
Ritmo habitual: mensual.

## Qué archivos sueles traer

Extracto del banco + tus facturas emitidas y recibidas. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus facturas**: columnas `numero, cliente, tipo, fecha, total`.
- **Tu extracto del banco**: columnas `fecha, concepto, importe`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «banco», «conciliar», «cobros», «pagos», «descuadre», «cierre». También está en «Ver las 24 plantillas por
sector», en Autónomo y gestoría, como **«Conciliar banco con facturas»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Conciliar facturas con el banco.
   Cruza tus facturas con los movimientos del banco por importe, con el signo según el tipo de factura. Espera en facturas: numero, cliente, tipo (emitida/recibida), fecha, total; en banco: fecha, concepto, importe.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Conciliación banco y facturas»**:
   Cobros y pagos conciliados y descuadres por revisar. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Una factura emitida ficticia de 121 € y un ingreso del banco de 121 €, más un pago de 30 € sin factura.
- Sale: La factura y el ingreso quedan «conciliada»; el pago de 30 € queda «solo banco» para revisarlo.

## El informe que obtienes

La plantilla deja preparado el informe **«Resultado de la conciliación»** en **5 · Informes**, agrupado por `está en` y contando filas. Al exportarlo se congela con título y fecha.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No reclama ni paga nada: solo señala qué cuadra y qué no.
