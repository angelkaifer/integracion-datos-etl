# Construcción — Control económico de obra

## Para quién

Para ver por capítulo cuánto queda de presupuesto. Tipos de negocio: constructora, obra, reformas.
Ritmo habitual: mensual.
En llano: «Soy una constructora y quiero ver cuánto queda por certificar en cada obra y capítulo.»


## Qué archivos sueles traer

Partidas con presupuesto y certificado hasta hoy. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus partidas**: columnas `capitulo, partida, presupuesto, certificado`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «obra», «construccion», «constructora», «capitulos», «certificacion», «certificaciones». También está en «Ver las 24 plantillas por
sector», en Construcción, como **«Control económico de obra»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Resumir por capítulo.
   2. Pendiente por capítulo.
   3. Porcentaje ejecutado.
   Resume por capítulo y calcula lo pendiente. Espera columnas: capitulo, partida, presupuesto, certificado.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Control económico por capítulo»**:
   Presupuesto, certificado, pendiente y porcentaje ejecutado por capítulo. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Partidas ficticias: capítulo «Cimentación», presupuesto 10.000 € y certificado 6.000 €.
- Sale: Cimentación: pendiente 4.000 €, ejecutado el 60 %. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Presupuesto por capítulo»** en **5 · Dashboard**, agrupado por `capitulo` y sumando `presupuesto_total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **No sabes cuánto queda por certificar en cada capítulo de la obra.** La plantilla resume por capítulo y calcula presupuesto, certificado, pendiente y porcentaje ejecutado en «Control económico por capítulo».
2. **Una partida certifica más de lo presupuestado y nadie lo ve hasta el final.** Con «Filtrar filas» y «Columna según condición» marcas las partidas y capítulos pasados de presupuesto, y con «Comprobar datos» señalas importes imposibles antes de certificar. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
3. **Llevas varias obras a la vez y cada una trae su archivo con sus capítulos.** Con «Apilar tablas» juntas las partidas de todas, «Repetir pasos por cada…» repite el control obra a obra y «Agrupar y resumir» da el total de la empresa sin mezclar capítulos de obras distintas. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
4. **Cada mes certificas y no sabes cuánto ha avanzado de verdad respecto al mes anterior.** La foto congelada de cada cierre alimenta el histórico mes a mes, «Histórico de cambios» enseña qué partidas se movieron y «Calculadora» saca el avance del mes por capítulo. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
5. **Aparecen partidas nuevas o un capítulo cambia de nombre y el control se descuadra.** Con «Repetir con archivo nuevo» la excepción se cuenta en llano sin romper lo guardado, y con «Buscar parecidos en otra tabla» y «Cambiar valores» casas el nombre nuevo con el de siempre. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
6. **Lo certificado no coincide con lo que llevas gastado en proveedores y subcontratas.** Con «Buscar en otra tabla» traes los costes reales por capítulo, «Filas sin pareja en la otra tabla» saca gastos sin partida y «Comparar dos cantidades (arqueo)» enfrenta certificado frente a gastado. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
7. **Las certificaciones se cobran a plazo y pierdes de vista qué vence y cuándo.** Si traes la fecha de vencimiento de cada certificación, «Vencimientos y caducidades» las ordena por urgencia y «Calcular con fechas» saca los días de retraso de las vencidas sin cobrar. Plantilla secundaria: «Vencimientos por urgencia: vencido, esta semana, próximo» (`sec-vencimientos-proximos`), en «¿Qué quieres resolver?».
8. **Los importes vienen como texto, hay partidas repetidas y presupuestos a cero que rompen el porcentaje.** Con «Cambiar el tipo», «Quitar repetidos» y «Comprobar calidad» dejas la tabla limpia, y lo apartado queda contado en las cuentas reconciliadas y visible en «Ver filas con errores». Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
9. **Los gastos generales de la obra no están repartidos y cada capítulo parece más rentable de lo que es.** Con «Repartir un total» distribuyes esos gastos entre capítulos según el criterio que traigas, para ver el pendiente real de cada uno. Plantilla secundaria: «Repartir un gasto entre socios, obras o platos» (`sec-prorrateo-reparto`), en «¿Qué quieres resolver?».
10. **Tienes que enseñar el estado de la obra a dirección o al cliente sin pasarle todas las partidas.** En Salida e informes montas el informe «Presupuesto por capítulo» con «Gráfico» de presupuesto frente a certificado y «Texto con huecos», lo envías a dashboard con «Enviar a dashboard» y lo exportas congelado en PDF con título y fecha. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
11. **Esperas que certifique, facture o planifique los plazos de la obra.** Eso no lo hace: trabaja con las partidas, presupuestos y certificados que tú traigas, y lo que sí prepara es el control por capítulo y obra, con lo pendiente, lo pasado de presupuesto y lo vencido sin cobrar.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No certifica ni factura: prepara el control para revisarlo.

## Base general

Esta guía de sector es la base general [Total por cliente, comunidad, sede o producto](guia-general-sec-agrupar-total.md) con los nombres de tu sector y su variante preseleccionada.
