# Cooperativa y campo — Entregas por socio y parcela

## Para quién

Para cerrar la campaña por socio sin sumar entregas a mano. Tipos de negocio: cooperativa, agrícola, campo.
Ritmo habitual: mensual.

## Qué archivos sueles traer

Entregas con socio, parcela, kilos e importe. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus entregas**: columnas `socio, parcela, kilos, importe`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «cooperativa», «socios», «parcela», «entregas», «campana». También está en «Ver las 24 plantillas por
sector», en Cooperativa y campo, como **«Entregas por socio y parcela»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Resumir por socio y parcela.
   2. Precio medio por kilo.
   Resume entregas por socio y parcela. Espera columnas: socio, parcela, kilos, importe.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Entregas por socio y parcela»**:
   Kilos, importe y precio medio por kilo por socio y parcela. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Entregas ficticias de una parcela: 1.000 kilos por 450 € en total.
- Sale: Kilos e importe sumados y precio medio 0,45 € por kilo.

## El informe que obtienes

La plantilla deja preparado el informe **«Kilos por socio»** en **5 · Informes**, agrupado por `socio` y sumando `kilos_total`. Al exportarlo se congela con título y fecha.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No liquida ni paga a socios: prepara las cifras de campaña.
