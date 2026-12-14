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
4. En **4 · Salida**, recoge **«Ocupación por mes y canal»**:
   Reservas, noches, ingresos e importe por noche por mes y canal. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Reservas ficticias de enero por web: 2 reservas, 5 noches, 400 €.
- Sale: Enero · web: 80 € por noche. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Ingresos por canal»** en **5 · Informes**, agrupado por `canal` y sumando `importe_total`. Al exportarlo se congela con título y fecha.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No se conecta a ninguna plataforma de reservas ni a tu programa de gestión: trabaja con la exportación que sueltes.
