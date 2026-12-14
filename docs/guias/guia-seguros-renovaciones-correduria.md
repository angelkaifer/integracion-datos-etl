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
4. En **4 · Salida**, recoge **«Renovaciones por urgencia»**:
   Pólizas no anuladas ordenadas por urgencia de vencimiento. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Pólizas ficticias: una anulada, una que venció ayer y otra que vence dentro de un mes.
- Sale: La anulada no sale; la vencida va primera por urgencia y después la próxima.

## El informe que obtienes

La plantilla deja preparado el informe **«Prima por estado del vencimiento»** en **5 · Informes**, agrupado por `estado del vencimiento` y sumando `prima`. Al exportarlo se congela con título y fecha.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No renueva ni avisa a clientes: prepara la lista por urgencia.
