# Empresa y análisis — Consolidar ventas de varias sedes

## Para quién

Para consolidar exportaciones de varias sedes en un resumen mensual. Tipos de negocio: analista de datos, macroempresa, empresa, analista, integrador de datos, consultora de datos.
Ritmo habitual: mensual.

## Qué archivos sueles traer

Pedidos con sede, fecha e importe. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus pedidos**: columnas `sede, fecha, importe`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «sedes», «consolidar», «analista», «macroempresa», «mensual», «integrador». También está en «Ver las 24 plantillas por
sector», en Empresa y análisis, como **«Consolidar ventas de varias sedes»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Sacar el mes.
   2. Resumir por sede y mes.
   Resume pedidos e importe por sede y mes. Espera columnas: sede, fecha, importe.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Ventas por sede y mes»**:
   Pedidos e importe por sede y mes. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Pedidos ficticios de enero: sede Norte 10 pedidos por 1.000 € y sede Sur 6 por 540 €.
- Sale: Una fila por sede y mes con pedidos e importe; el informe suma el importe por sede.

## El informe que obtienes

La plantilla deja preparado el informe **«Importe por sede»** en **5 · Informes**, agrupado por `sede` y sumando `importe_total`. Al exportarlo se congela con título y fecha.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No se conecta a tus sistemas: trabaja con las exportaciones que sueltes.
