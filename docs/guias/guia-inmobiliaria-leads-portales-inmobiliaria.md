# Inmobiliaria — Leads de portales sin repetidos

## Para quién

Para juntar leads de portales sin contar dos veces a la misma persona. Tipos de negocio: inmobiliaria, agencia inmobiliaria.
Ritmo habitual: semanal.

## Qué archivos sueles traer

Leads con portal, cliente, correo y fecha. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus leads**: columnas `portal, cliente, correo, fecha`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «inmobiliaria», «leads», «portales», «clientes», «demanda». También está en «Ver las 24 plantillas por
sector», en Inmobiliaria, como **«Leads de portales sin repetidos»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Quitar repetidos por correo.
   2. Ordenar por fecha.
   Quita repetidos exactos por correo y ordena por fecha. Espera columnas: portal, cliente, correo, fecha.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Leads sin repetidos»**:
   Un lead por correo, ordenado por fecha, y conteo por portal. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Tres leads ficticios: el mismo correo llega de dos portales y otro correo distinto de un tercero.
- Sale: Quedan dos leads, uno por correo, ordenados por fecha; el informe cuenta por portal.

## El informe que obtienes

La plantilla deja preparado el informe **«Leads por portal»** en **5 · Dashboard**, agrupado por `portal` y contando filas. Al exportarlo se congela con título y fecha.

## Problemas que resuelve

1. **El mismo interesado llega por dos o tres portales y se le llama dos veces.** «Quitar repetidos» por correo deja un lead por persona y «Ordenar» por fecha pone primero al que llegó antes. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
2. **Los correos vienen con mayúsculas y espacios y el repetido no se detecta.** «Limpiar espacios» y «Cambiar valores» normalizan el correo antes de quitar repetidos, para que la misma dirección escrita de dos maneras cuente una sola vez. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
3. **Hay leads sin correo o sin fecha que ensucian la lista de trabajo.** «Quitar filas incompletas» los aparta con cuentas reconciliadas (entraron · usadas · apartadas · salieron) y «Ver filas con errores» te enseña cuáles hay que completar a mano. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
4. **Cada semana llegan leads nuevos y se mezclan con los de la semana pasada.** «Repetir con archivo nuevo» aplica el mismo flujo al archivo nuevo; si un portal cambia sus columnas, te lo cuenta en llano sin romper lo guardado. Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
5. **No sabes qué portal trae demanda de verdad y cuál solo trae ruido.** El informe «Leads por portal» cuenta por portal y, cruzando con tu archivo de visitas con «Buscar en otra tabla», ves qué portal acaba en visita y cuál no. Plantilla secundaria: «Rendimiento por unidad: coste, margen o conversión» (`sec-ratio-rendimiento`), en «¿Qué quieres resolver?».
6. **Dos leads parecen la misma persona pero el correo no es idéntico, por una letra cambiada.** «Buscar parecidos en otra tabla» propone las parejas parecidas para que decidas tú; no fusiona nada por su cuenta. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
7. **Los leads viejos sin atender se quedan al fondo de la lista.** «Calcular con fechas» saca los días desde que llegó cada lead y «Ordenar» pone arriba los que llevan más tiempo esperando. Plantilla secundaria: «Total por cliente, comunidad, sede o producto» (`sec-agrupar-total`), en «¿Qué quieres resolver?».
8. **Cada agente o zona necesita su propia lista sin ver la de los demás.** «Repetir pasos por cada…» repite el flujo por agente o zona y cada salida se descarga por separado. Plantilla secundaria: «El mismo resumen separado por sede, cliente o responsable» (`sec-repetir-por-grupo`), en «¿Qué quieres resolver?».
9. **Dirección pide la evolución de la demanda mes a mes para decidir dónde anunciar.** La foto congelada de cada cierre y el histórico mes a mes comparan leads por portal, y en Salida e informes «Gráfico» y «Enviar a dashboard» lo dejan listo para enseñar. Plantilla secundaria: «Informe para enseñar, sin pasar la tabla entera» (`sec-informe-direccion`), en «¿Qué quieres resolver?».
10. **Las visitas concertadas se solapan en la agenda del mismo agente.** Si traes tu archivo de visitas, «Detectar solapes» señala las citas que pisan la misma hora para moverlas antes de que el cliente aparezca. Plantilla secundaria: «Fechas que se pisan: pólizas, reservas o turnos solapados» (`sec-solapes`), en «¿Qué quieres resolver?».
11. **Quieres que entre en los portales, descargue los leads y escriba a cada interesado.** Eso no lo hace: no se conecta a los portales ni contacta con nadie. Lo que sí prepara es la lista limpia sin repetidos, ordenada por fecha, para que el contacto lo hagáis vosotros.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No contacta con nadie ni fusiona parecidos: solo repetidos exactos.

## Base general

Esta guía de sector es la base general [Quitar repetidos y filas imposibles](guia-general-sec-duplicados-calidad.md) con los nombres de tu sector y su variante preseleccionada.
