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
4. En **4 · Salida e informes**, recoge **«Coste por vehículo»**:
   Viajes, kilómetros, litros, coste por kilómetro y consumo a los 100. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Viajes ficticios: camión 1234ABC, 200 km, 60 litros, 90 €.
- Sale: 1234ABC: 0,45 €/km y 30 litros a los 100. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Kilómetros por vehículo»** en **5 · Dashboard**, agrupado por `matricula` y sumando `kilometros_total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **No sabes qué camión gasta más por kilómetro.** «Agrupar y resumir» por `matricula` y «Calculadora» para coste por kilómetro y litros a los 100 salen de `matricula, conductor, fecha, kilometros, litros, importe`. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **Los partes de cada conductor llegan en archivos separados.** «Apilar tablas» los junta en una sola tabla antes de resumir por vehículo, sin pegar hojas a mano. Plantilla secundaria: «Juntar archivos de cada plataforma, conductor o centro» (`sec-apilar-archivos`), en «¿Qué quieres resolver?».
3. **Un parte viene sin litros o sin importe y descuadra el mes.** «Quitar filas incompletas» lo aparta y «Ver filas con errores» lo enseña; las cuentas reconciliadas (entraron · usadas · apartadas · salieron) dejan claro qué entró en el cálculo. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
4. **La misma matrícula viene escrita de dos maneras y parece dos camiones.** «Limpiar espacios» y «Buscar y reemplazar» unifican la escritura antes de agrupar. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
5. **Quieres cruzar los viajes con tu lista de vehículos y su tipo.** «Buscar en otra tabla» trae el dato del vehículo a cada viaje por matrícula, y «Filas sin pareja en la otra tabla» señala matrículas que no están en tu lista. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
6. **El mes nuevo trae un conductor o un vehículo nuevo.** «Repetir con archivo nuevo» te lo cuenta en llano sin romper lo guardado, y el resumen incluye lo nuevo si tú lo aceptas. Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
7. **Necesitas ver si el consumo de un camión empeora con los meses.** Guardas la foto congelada de cada cierre y el histórico mes a mes compara coste por kilómetro y litros a los 100 por matrícula. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
8. **Te piden un informe de kilómetros por vehículo para enseñar.** El informe «Kilómetros por vehículo» se congela con título y fecha en PDF, y en Salida e informes puedes añadir un «Gráfico» y «Enviar a dashboard». Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
9. **Quieres el coste separado por conductor, no solo por camión.** «Repetir pasos por cada…» repite el resumen por conductor sin montar un flujo nuevo para cada uno. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
10. **Los importes vienen con coma decimal y como texto.** «Cambiar el tipo» los pasa a número; lo que no encaje queda apartado y contado, no sumado como cero. Plantilla secundaria: «Importes y cantidades que vienen como texto» (`sec-texto-a-numeros`), en «¿Qué quieres resolver?».
11. **Esperas que planifique rutas o controle los tacógrafos.** Eso no lo hace: no decide rutas ni lee tacógrafos, pero sí resume tus partes en coste por vehículo para decidir con datos.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No planifica rutas ni controla tacógrafos: resume tus partes de viaje.

## Base general

Esta guía de sector es la base general [Rendimiento por unidad: coste, margen o conversión](guia-general-sec-ratio-rendimiento.md) con los nombres de tu sector y su variante preseleccionada.
