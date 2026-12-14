# Distribución y almacén — Descuadres de almacén

## Para quién

Para cruzar el stock del programa con el recuento de estanterías. Tipos de negocio: distribuidora, almacén, distribución, logística.
Ritmo habitual: semanal.
En llano: «Somos una distribuidora y lo que dice el programa no cuadra con las estanterías.»


## Qué archivos sueles traer

Stock del programa + recuento físico por referencia. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **El stock del programa**: columnas `referencia, stock_sistema`.
- **Tu recuento**: columnas `referencia, stock_contado`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «distribuidora», «distribucion», «mayorista», «almacen», «recuento», «descuadre». También está en «Ver las 24 plantillas por
sector», en Distribución y almacén, como **«Descuadres de almacén»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Traer lo contado de cada referencia.
   2. Diferencia contado menos programa.
   3. Marcar si cuadra.
   Cruza por referencia el stock del programa con el contado. Espera en programa: referencia, stock_sistema; en recuento: referencia, stock_contado.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Descuadres por referencia»**:
   Diferencia por referencia y qué cuadra o no. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Recuento ficticio: referencia A1, programa 10, contado 8.
- Sale: A1: diferencia −2, marcada «descuadre» para revisarla. Sin tus datos: solo para ver el recorrido.

## El informe que obtienes

La plantilla deja preparado el informe **«Referencias por situación»** en **5 · Informes**, agrupado por `situacion` y contando filas. Al exportarlo se congela con título y fecha.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No ajusta tu almacén ni tu programa: señala los descuadres.
