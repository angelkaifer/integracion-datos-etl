# Transporte y flota — Coste por camión y ruta

## Para quién

Para ver qué camión gasta más por kilómetro, sin sumar partes a mano. Tipos de negocio: transporte, empresa de transporte, flota, mensajería.
Ritmo habitual: mensual.
En llano: «Tengo camiones y quiero saber cuánto me cuesta cada ruta y cada vehículo.»


## Qué archivos sueles traer

Viajes o partes con matrícula, fecha, kilómetros, litros e importe. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus viajes**: columnas `matricula, conductor, fecha, kilometros, litros, importe`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «transporte», «camiones», «camion», «flota», «conductores», «conductor». También está en «Ver las 24 plantillas por
sector», en Transporte y flota, como **«Coste por camión y ruta»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Resumir por vehículo.
   2. Coste por kilómetro.
   3. Litros a los 100 kilómetros.
   Resume por matrícula y calcula coste por kilómetro y litros a los 100. Espera columnas: matricula, conductor, fecha, kilometros, litros, importe.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Coste por vehículo»**:
   Viajes, kilómetros, litros, coste por kilómetro y consumo a los 100. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Viajes ficticios: camión 1234ABC, 200 km, 60 litros, 90 €.
- Sale: 1234ABC: 0,45 €/km y 30 litros a los 100. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Kilómetros por vehículo»** en **5 · Informes**, agrupado por `matricula` y sumando `kilometros_total`. Al exportarlo se congela con título y fecha.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No planifica rutas ni controla tacógrafos: resume tus partes de viaje.
