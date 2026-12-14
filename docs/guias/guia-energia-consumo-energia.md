# Energía — Consumo por suministro y mes

## Para quién

Para resumir la curva de carga por suministro sin sumar horas a mano. Tipos de negocio: energía, asesoría energética, electricidad.
Ritmo habitual: mensual.
En llano: «Quiero saber cuánto gasto de luz (o genero con placas) cada mes y por suministro.»


## Qué archivos sueles traer

Lecturas o curva con suministro, fecha y kWh. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tu curva o lecturas**: columnas `suministro, fecha, kwh`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «energia», «consumo», «kwh», «cups», «curva», «suministro». También está en «Ver las 24 plantillas por
sector», en Energía, como **«Consumo por suministro y mes»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Sacar el mes.
   2. Consumo por suministro y mes.
   Suma los kWh por suministro y mes. Espera columnas: suministro, fecha, kwh.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Consumo por suministro y mes»**:
   kWh por suministro y mes. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Lecturas ficticias de un suministro: 10 kWh un día y 9,5 kWh al siguiente.
- Sale: Ese mes suma 19,5 kWh para ese suministro. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Consumo por suministro»** en **5 · Informes**, agrupado por `suministro` y sumando `kwh_total`. Al exportarlo se congela con título y fecha.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No factura ni aplica tarifas oficiales: suma tu consumo.
