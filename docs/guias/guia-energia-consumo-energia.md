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
4. En **4 · Salida e informes**, recoge **«Consumo por suministro y mes»**:
   kWh por suministro y mes. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Lecturas ficticias de un suministro: 10 kWh un día y 9,5 kWh al siguiente.
- Sale: Ese mes suma 19,5 kWh para ese suministro. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Consumo por suministro»** en **5 · Dashboard**, agrupado por `suministro` y sumando `kwh_total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **La curva de carga trae miles de filas por horas y sumar el mes a mano es imposible.** «Sacar parte de la fecha» obtiene el mes y «Agrupar y resumir» suma los kWh por suministro y mes en la salida «Consumo por suministro y mes». Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **El archivo trae lecturas acumuladas del contador, no el consumo de cada periodo.** «Consumo entre lecturas» resta cada lectura de la anterior y deja el consumo real entre una y otra. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
3. **Faltan horas en la curva o la misma hora viene dos veces y el total sale mal.** «Quitar repetidos» elimina la hora duplicada y «Comprobar calidad» señala los huecos, con cuentas reconciliadas (entraron · usadas · apartadas · salieron) para saber qué entró y qué se usó. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
4. **Los kWh llegan como texto, con coma decimal o con huecos.** «Cambiar el tipo» los pasa a número, «Quitar filas vacías» retira las filas sin dato y «Ver filas con errores» enseña las que no encajan. Plantilla secundaria: «Importes y cantidades que vienen como texto» (`sec-texto-a-numeros`), en «¿Qué quieres resolver?».
5. **Cada mes llega el archivo nuevo y se rehace el resumen desde cero.** «Repetir con archivo nuevo» ejecuta el flujo guardado; si aparece un suministro nuevo o desaparece uno, te lo cuenta en llano sin romper lo guardado. Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
6. **No se ve si un suministro gasta más que el mes pasado ni cuál se dispara.** La foto congelada de cada cierre y el histórico mes a mes comparan suministros, y «Serie temporal» con «Gráfico» en Salida e informes lo muestra de un vistazo. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
7. **Un consumo raro un día concreto pasa desapercibido entre miles de filas.** «Descriptivos» y «Filtrar filas» señalan los días que se salen de lo habitual de ese suministro para mirarlos antes de dar el mes por bueno. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
8. **El cliente quiere saber cuánto le cuesta ese consumo, no solo los kWh.** «Calculadora» multiplica los kWh por el precio que tú le pongas y «Texto con huecos» prepara el texto del informe con sus cifras; el precio lo pones tú, no sale de ninguna tarifa oficial. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
9. **Llevas muchos clientes y cada uno necesita su resumen mensual.** «Repetir pasos por cada…» repite el flujo por cliente o suministro y cada salida se descarga o se exporta a tu base de datos por separado. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
10. **Quieres relacionar el consumo con el frío o el calor del mes.** Cruzando tu archivo de temperaturas con «Buscar en otra tabla» y usando «Correlación» en Salida e informes, ves si el gasto sube cuando baja la temperatura. Plantilla secundaria: «Cruzar tu consumo con clima, precios u otra serie» (`sec-relacionar-externa`), en «¿Qué quieres resolver?».
11. **Quieres que se conecte a la distribuidora, descargue la curva y facture con la tarifa oficial.** Eso no lo hace: no se conecta a ninguna plataforma ni factura. Lo que sí prepara es el consumo por suministro y mes y el informe congelado con título y fecha en PDF a partir de los archivos que sueltes.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No factura ni aplica tarifas oficiales: suma tu consumo.

## Base general

Esta guía de sector es la base general [Evolución mes a mes: sube, baja o se dispara](guia-general-sec-serie-temporal.md) con los nombres de tu sector y su variante preseleccionada.
