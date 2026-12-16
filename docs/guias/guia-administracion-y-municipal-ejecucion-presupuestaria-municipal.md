# Administración y municipal — Ejecución presupuestaria por capítulo

## Para quién

Para publicar la ejecución por capítulo con lo pendiente a la vista. Tipos de negocio: municipal, ayuntamiento, administración.
Ritmo habitual: trimestral.
En llano: «Trabajo en un ayuntamiento y quiero publicar cuánto presupuesto queda por capítulo.»


## Qué archivos sueles traer

Partidas con capítulo, crédito y obligaciones. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tu ejecución**: columnas `capitulo, partida, credito, obligaciones`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «municipal», «ayuntamiento», «presupuesto», «ejecucion», «transparencia», «intervencion». También está en «Ver las 24 plantillas por
sector», en Administración y municipal, como **«Ejecución presupuestaria por capítulo»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Resumir por capítulo.
   2. Pendiente por capítulo.
   3. Porcentaje ejecutado.
   Resume por capítulo y calcula lo pendiente. Espera columnas: capitulo, partida, credito, obligaciones.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Ejecución por capítulo»**:
   Crédito, obligaciones, pendiente y porcentaje ejecutado por capítulo. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Partidas ficticias: capítulo 1, crédito 1.500 € y obligaciones 1.300 €.
- Sale: Capítulo 1: pendiente 200 €, ejecutado el 86,7 %. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Crédito por capítulo»** en **5 · Dashboard**, agrupado por `capitulo` y sumando `credito_total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **Publicar cuánto presupuesto queda por capítulo obliga a sumar partidas a mano.** «Agrupar y resumir» junta las partidas por capítulo y «Calculadora» saca lo pendiente y el porcentaje ejecutado en la salida «Ejecución por capítulo». Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **Hay partidas donde las obligaciones superan el crédito y nadie lo ve hasta la revisión.** «Filtrar filas» y «Columna según condición» señalan los capítulos y partidas que se pasan, para mirarlos antes de publicar. Plantilla secundaria: «Excepciones que rompen la regla, apartadas con motivo» (`sec-excepciones-reglas`), en «¿Qué quieres resolver?».
3. **La misma partida viene repetida en la exportación y el capítulo sale inflado.** «Quitar repetidos» deja una fila por partida, con cuentas reconciliadas (entraron · usadas · apartadas · salieron) para comprobar que ninguna fila desaparece en silencio. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
4. **Crédito y obligaciones llegan como texto, con puntos de miles y coma decimal.** «Cambiar el tipo» los pasa a número y las filas que no encajan quedan apartadas y visibles con «Ver filas con errores». Plantilla secundaria: «Importes y cantidades que vienen como texto» (`sec-texto-a-numeros`), en «¿Qué quieres resolver?».
5. **Cada trimestre llega la exportación nueva y se rehace la tabla de transparencia.** «Repetir con archivo nuevo» ejecuta el flujo guardado; si aparece un capítulo o una partida nueva, te lo cuenta en llano sin romper lo guardado. Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
6. **Las modificaciones de crédito cambian las cifras entre trimestres y no se sabe qué cambió.** «Histórico de cambios» compara la foto congelada de cada trimestre con la anterior y muestra qué partidas cambiaron de crédito u obligaciones. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
7. **Intervención da un total y tu tabla da otro.** «Comparar dos cantidades (arqueo)» enfrenta tu suma por capítulo con la cifra de intervención y señala dónde está la diferencia. Plantilla secundaria: «Pagos parciales: cuánto falta de verdad» (`sec-arqueo-parcial`), en «¿Qué quieres resolver?».
8. **Cada concejalía o capítulo necesita su foto sin ver la de los demás.** «Repetir pasos por cada…» repite el flujo por capítulo o concejalía y cada salida se descarga por separado; «Programar» puede preparar la foto trimestral solo a su hora. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
9. **Las facturas pendientes de pago no se cruzan con las partidas y algún vencimiento se escapa.** Cruzando tu archivo de facturas con «Buscar en otra tabla» y usando «Vencimientos y caducidades», las facturas próximas a vencer salen junto a su partida. Plantilla secundaria: «Vencimientos por urgencia: vencido, esta semana, próximo» (`sec-vencimientos-proximos`), en «¿Qué quieres resolver?».
10. **La foto para publicar tiene que quedar fija, con su fecha, y no cambiar si luego se toca el archivo.** El informe «Crédito por capítulo» se congela al exportarlo con título y fecha en PDF, y esa foto es la que se publica y se compara el trimestre siguiente.
11. **Quieres que certifique la contabilidad oficial y publique la ejecución en el portal de transparencia.** Eso no lo hace: no certifica cuentas ni publica nada. Lo que sí prepara es la ejecución por capítulo con lo pendiente y el porcentaje, lista para revisarla y publicarla vosotros.

## La próxima vez

El trimestre siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del trimestre y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre para comparar trimestres.

## Lo que no hace

No certifica la contabilidad oficial: prepara la foto para revisarla.

## Base general

Esta guía de sector es la base general [Total por cliente, comunidad, sede o producto](guia-general-sec-agrupar-total.md) con los nombres de tu sector y su variante preseleccionada.
