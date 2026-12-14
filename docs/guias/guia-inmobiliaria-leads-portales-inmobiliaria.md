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
4. En **4 · Salida**, recoge **«Leads sin repetidos»**:
   Un lead por correo, ordenado por fecha, y conteo por portal. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Tres leads ficticios: el mismo correo llega de dos portales y otro correo distinto de un tercero.
- Sale: Quedan dos leads, uno por correo, ordenados por fecha; el informe cuenta por portal.

## El informe que obtienes

La plantilla deja preparado el informe **«Leads por portal»** en **5 · Informes**, agrupado por `portal` y contando filas. Al exportarlo se congela con título y fecha.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No contacta con nadie ni fusiona parecidos: solo repetidos exactos.
