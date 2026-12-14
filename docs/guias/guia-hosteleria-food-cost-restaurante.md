# Hostelería — Food cost de restaurante

## Para quién

Para saber qué plato gana dinero y cuál se lo come. Tipos de negocio: restaurante, bar, hostelería, cocina.
Ritmo habitual: mensual.

## Qué archivos sueles traer

Ventas por plato + coste de cada plato. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus ventas por plato**: columnas `plato, unidades, precio`.
- **El coste de cada plato**: columnas `plato, coste_unitario`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «restaurante», «food cost», «platos», «cocina», «margen». También está en «Ver las 24 plantillas por
sector», en Hostelería, como **«Food cost de restaurante»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Ventas por plato.
   2. Traer el coste de cada plato.
   3. Ingreso por plato.
   4. Coste por plato.
   5. Porcentaje de coste sobre ingreso.
   Cruza ventas con el coste unitario de cada plato. Espera en ventas: plato, unidades, precio; en costes: plato, coste_unitario.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Food cost por plato»**:
   Ingreso, coste y porcentaje de coste por plato. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Plato ficticio: 100 unidades a 12 €, coste unitario 3,60 €.
- Sale: Ingreso 1.200 €, coste 360 €, porcentaje de coste el 30 %.

## El informe que obtienes

La plantilla deja preparado el informe **«Coste total por plato»** en **5 · Informes**, agrupado por `plato` y sumando `coste_total`. Al exportarlo se congela con título y fecha.

## La próxima vez

El mes siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo del mes y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado; guarda la foto congelada de cada cierre y el histórico comparará mes a mes.

## Lo que no hace

No calcula escandallos ni precios: usa el coste que ya tienes.
