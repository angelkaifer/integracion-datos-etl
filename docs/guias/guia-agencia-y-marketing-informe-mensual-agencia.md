# Agencia y marketing — Informe mensual de agencia

## Para quién

Para cerrar el mes de cada cliente con coste por conversión y retorno. Tipos de negocio: agencia, marketing, publicidad.
Ritmo habitual: mensual.

## Qué archivos sueles traer

Resultados de campañas por cliente y canal. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus campañas**: columnas `cliente, mes, canal, inversion, conversiones, ingresos`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «agencia», «campanas», «marketing», «cpa», «roas», «clientes». También está en «Ver las 24 plantillas por
sector», en Agencia y marketing, como **«Informe mensual de agencia»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Resumir por cliente, mes y canal.
   2. Coste por conversión.
   3. Retorno de la inversión.
   Calcula coste por conversión y retorno por cliente y canal. Espera columnas: cliente, mes, canal, inversion, conversiones, ingresos.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Informe mensual por cliente»**:
   Inversión, conversiones, ingresos, coste por conversión y retorno. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Campaña ficticia de un cliente en un canal: inversión 500 €, 25 conversiones, ingresos 2.000 €.
- Sale: Coste por conversión 20 € y retorno 4 (2.000 € de ingresos por 500 € invertidos).

## El informe que obtienes

La plantilla deja preparado el informe **«Inversión por cliente»** en **5 · Dashboard**, agrupado por `cliente` y sumando `inversion_total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **Cerrar el mes de cada cliente calculando a mano coste por conversión y retorno por canal.** La plantilla resume por cliente, mes y canal y calcula inversión, conversiones, ingresos, coste por conversión y retorno en «Informe mensual por cliente». Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **Cada plataforma exporta con sus nombres de columna y sus nombres de canal, y juntarlas es un lío.** Con «Apilar tablas» unes las exportaciones y con «Cambiar valores» y «Limpiar espacios» dejas un solo nombre por canal, para que el mismo canal no salga tres veces en el informe. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
3. **Hay campañas con inversión y cero conversiones que rompen el coste por conversión.** Con «Comprobar datos» y «Columna según condición» las marcas como «sin conversiones» en vez de dejar un error o un hueco, y quedan visibles para decidir si se paran. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
4. **Cada mes entra un cliente nuevo o un canal nuevo y el informe se rompe.** Con «Repetir con archivo nuevo» la excepción del mes se cuenta en llano sin romper lo guardado, y «Repetir pasos por cada…» repite el mismo informe cliente a cliente sin montar uno nuevo por cada alta. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
5. **El cliente pregunta si este mes ha ido mejor que el anterior y no tienes la comparación hecha.** La foto congelada de cada cierre alimenta el histórico mes a mes, y en Salida e informes «Serie temporal», «Comparar grupos» y «Acumulado y media móvil» muestran coste y retorno en el tiempo. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
6. **No sabes cuánto presupuesto pactado queda por gastar en cada cliente.** Con «Buscar en otra tabla» traes el presupuesto acordado, «Comparar dos cantidades (arqueo)» enfrenta pactado frente a invertido y «Calculadora» saca el porcentaje consumido. Plantilla secundaria: «Pagos parciales: cuánto falta de verdad» (`sec-arqueo-parcial`), en «¿Qué quieres resolver?».
7. **Descargas el mes dos veces con rangos solapados, o la plataforma reasigna conversiones días después.** «Quitar repetidos» evita contar dos veces lo mismo y «Histórico de cambios» enseña qué cifras cambiaron entre la primera descarga y la definitiva. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
8. **Tienes que enseñar a cada cliente solo lo suyo, sin que vea datos de otros.** Con «Filtrar» en Salida e informes dejas el informe de un cliente, lo montas con «Gráfico» y «Texto con huecos», lo envías a dashboard con «Enviar a dashboard» y lo exportas congelado en PDF con título y fecha. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
9. **No sabes qué canal trae conversiones baratas y cuál trae ingresos de verdad.** En Salida e informes, «Comparar grupos» enfrenta canales por coste y retorno, y «Correlación» y «Regresión lineal» muestran cómo se mueven inversión e ingresos juntos, sin prometer que uno cause lo otro. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
10. **La inversión viene como texto con símbolo de euro y el mes en formatos distintos según la plataforma.** Con «Buscar y reemplazar», «Cambiar el tipo» y «Comprobar calidad» dejas números y meses comparables, y las filas que no encajan quedan apartadas con cuentas reconciliadas y visibles en «Ver filas con errores». Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
11. **Esperas que descargue los datos de las plataformas o que ajuste pujas y presupuestos por ti.** Eso no lo hace: usa la exportación que tú traigas de cada plataforma, y lo que sí prepara es el informe mensual por cliente y canal con coste, retorno y comparación con meses anteriores para decidir tú.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No descarga datos de las plataformas: usa tu exportación.

## Base general

Esta guía de sector es la base general [Rendimiento por unidad: coste, margen o conversión](guia-general-sec-ratio-rendimiento.md) con los nombres de tu sector y su variante preseleccionada.
