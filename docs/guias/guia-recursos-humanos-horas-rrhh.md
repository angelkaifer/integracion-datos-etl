# Recursos humanos — Horas por empleado y centro

## Para quién

Para preparar la prenómina con horas por persona y centro. Tipos de negocio: rrhh, recursos humanos, personal.
Ritmo habitual: mensual.
En llano: «Llevo RRHH y necesito las horas de cada empleado y centro para preparar la nómina.»


## Qué archivos sueles traer

Fichajes o jornadas con empleado, centro, fecha y horas. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus fichajes**: columnas `empleado, centro, fecha, horas`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «rrhh», «recursos humanos», «horas», «fichajes», «fichar», «jornada». También está en «Ver las 24 plantillas por
sector», en Recursos humanos, como **«Horas por empleado y centro»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Horas por empleado y centro.
   Resume jornadas y horas por empleado y centro. Espera columnas: empleado, centro, fecha, horas. Usa códigos, sin nombres, si lo prefieres.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Horas por empleado y centro»**:
   Jornadas y horas por empleado y centro. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Fichajes ficticios: E1 en Norte, 8 h un día y 7,5 h al siguiente.
- Sale: E1 · Norte: 2 jornadas, 15,5 horas. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Horas por centro»** en **5 · Dashboard**, agrupado por `centro` y sumando `horas_total`. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **Cada mes sumas fichajes a mano para la prenómina.** Con «Agrupar y resumir» por `empleado` y `centro` obtienes jornadas y `horas_total` desde `empleado, centro, fecha, horas`, sin rehacer la hoja. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
2. **Una persona trabaja en dos centros y sus horas quedan mezcladas.** Agrupando por empleado y centro a la vez, cada centro recibe solo sus jornadas y sus horas.
3. **El archivo del mes nuevo trae un centro o un empleado que no existía.** «Repetir con archivo nuevo» te lo cuenta en llano sin romper lo guardado, y decides si entra en el resumen. Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
4. **Hay fichajes repetidos porque el archivo se exportó dos veces.** «Quitar repetidos» deja una fila por fichaje antes de sumar, y las cuentas reconciliadas (entraron · usadas · apartadas · salieron) muestran cuántas se apartaron. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
5. **Algunas filas vienen sin horas o sin centro.** «Quitar filas incompletas» las aparta y «Ver filas con errores» te enseña cuáles son, para corregirlas en origen en vez de sumar un cero en silencio. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
6. **Las horas vienen como texto y no suman.** «Cambiar el tipo» las pasa a número en el lienzo; lo que no encaje queda apartado y contado, no perdido. Plantilla secundaria: «Importes y cantidades que vienen como texto» (`sec-texto-a-numeros`), en «¿Qué quieres resolver?».
7. **Quieres saber si un centro hace más horas extra que otro.** En el banco de construcción de Salida e informes, «Agrupar y resumir» y «Gráfico» por `centro` dejan la comparación lista para «Enviar a dashboard». Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
8. **Necesitas el mismo resumen separado por cada centro para enviarlo a cada responsable.** «Repetir pasos por cada…» repite el flujo por centro y descargas cada salida en el formato que necesites. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
9. **Te piden comparar este mes con el anterior.** Guardas la foto congelada de cada cierre y el histórico mes a mes compara jornadas y horas por centro sin volver a cargar archivos viejos. Plantilla secundaria: «Evolución mes a mes: sube, baja o se dispara» (`sec-serie-temporal`), en «¿Qué quieres resolver?».
10. **La gestoría te pide el cierre en un formato concreto y a una hora fija.** Descargas «Horas por empleado y centro» en el formato que necesites o lo exportas a tu base de datos, y con «Programar» se ejecuta solo a su hora. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
11. **Esperas que haga las nóminas o juzgue si una ausencia está justificada.** Eso no lo hace: no calcula nóminas ni decide incidencias, pero sí deja las horas por empleado y centro preparadas y reconciliadas para quien las haga.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No hace nóminas ni juzga incidencias: suma las horas que traes.

## Base general

Esta guía de sector es la base general [Total por cliente, comunidad, sede o producto](guia-general-sec-agrupar-total.md) con los nombres de tu sector y su variante preseleccionada.
