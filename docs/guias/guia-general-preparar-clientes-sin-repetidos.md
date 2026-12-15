# General — Preparar la lista de clientes sin repetidos

## Para quién

Para dejar tu lista de clientes limpia de repetidos exactos.
Ritmo habitual: cuando lo necesites.

## Qué archivos sueles traer

Tu lista de clientes con correo. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus clientes**: columnas `nombre, correo, telefono`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «clientes», «duplicados», «correo», «limpiar». También está en «Ver las 24 plantillas por
sector», en General, como **«Preparar la lista de clientes sin repetidos»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Limpiar espacios.
   2. Quitar filas sin correo.
   3. Quitar repetidos por correo.
   4. Ordenar por nombre.
   Limpia espacios, aparta las filas sin correo y deja un cliente por correo, ordenado por nombre. Espera columnas: nombre, correo, telefono.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida e informes**, recoge **«Clientes sin repetidos»**:
   Un cliente por correo, ordenado por nombre. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Lista ficticia con el mismo correo dos veces, una fila sin correo y otro cliente distinto.
- Sale: Queda un cliente por correo, ordenado por nombre; la fila sin correo queda apartada.

## El informe que obtienes

Esta plantilla no deja informe preparado: el resultado queda en **4 · Salida e informes**, listo para descargar o para construir encima en el banco de construcción y enviar al dashboard solo lo que decidas.

## Problemas que resuelve

1. **El mismo cliente aparece varias veces con el mismo correo.** «Quitar repetidos» por `correo` deja un cliente por correo desde `nombre, correo, telefono`. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
2. **Los correos vienen con espacios y parecen distintos.** «Limpiar espacios» los iguala antes de quitar repetidos, para que el mismo correo no pase dos veces. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
3. **Hay filas sin correo que no sirven para contactar.** «Quitar filas incompletas» las aparta y «Ver filas con errores» enseña cuáles son, sin borrarlas en silencio. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
4. **Quieres la lista ordenada para buscar a alguien rápido.** «Ordenar» por `nombre` deja «Clientes sin repetidos» en orden alfabético. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
5. **Juntas clientes de dos listas y se duplican entre ellas.** «Apilar tablas» une las listas y después «Quitar repetidos» por correo deja una sola fila por cliente. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
6. **Quieres saber qué clientes de una lista no están en la otra.** «Filas sin pareja en la otra tabla» por correo señala los que solo están en una de las dos. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
7. **Hay clientes parecidos con correos casi iguales y sospechas que son la misma persona.** «Buscar parecidos en otra tabla» los pone uno junto a otro para que decidas tú si son el mismo. Plantilla secundaria: «Unificar nombres y estados escritos de varias formas» (`sec-variantes-limpieza`), en «¿Qué quieres resolver?».
8. **Faltan teléfonos en parte de la lista.** «Comprobar calidad» cuenta cuántas filas tienen cada columna completa, para saber qué tan usable queda la lista. Plantilla secundaria: «Filas que no tienen pareja en la otra lista» (`sec-sin-pareja`), en «¿Qué quieres resolver?».
9. **Cada mes llega una lista actualizada y repites la limpieza.** «Repetir con archivo nuevo» rehace la limpieza sin montar el flujo otra vez, y si trae columnas nuevas te lo cuenta en llano sin romper lo guardado. Plantilla secundaria: «Repetir el cierre con el archivo del mes nuevo» (`sec-mes-nuevo-repetir`), en «¿Qué quieres resolver?».
10. **Necesitas llevar la lista limpia a otro programa.** Descargas «Clientes sin repetidos» en el formato que necesites o la exportas a tu base de datos. Plantilla secundaria: «Quitar repetidos y filas imposibles» (`sec-duplicados-calidad`), en «¿Qué quieres resolver?».
11. **Esperas que fusione clientes parecidos o borre duplicados de tu programa de clientes.** Eso no lo hace: no fusiona parecidos ni toca tu programa, pero sí prepara una lista sin repetidos exactos por correo para importarla o revisarla.

## La próxima vez

Cuando lo necesites otra vez, no rehaces nada: en Llegada, «Repetir con archivo nuevo» con la lista actualizada y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No fusiona clientes parecidos ni borra nada de tu programa de clientes: solo prepara una lista sin repetidos exactos por correo.
