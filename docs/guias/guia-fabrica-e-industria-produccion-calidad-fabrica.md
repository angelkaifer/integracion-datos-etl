# Fábrica e industria — Producción y calidad por orden

## Para quién

Para ver por orden cuánto se fabricó bien y cuánto se desechó. Tipos de negocio: fábrica, industria, producción.
Ritmo habitual: semanal.

## Qué archivos sueles traer

Partes de turno con orden, piezas buenas y malas. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus partes de turno**: columnas `orden, turno, piezas_buenas, piezas_malas`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «fabrica», «produccion», «calidad», «orden», «turno», «piezas». También está en «Ver las 24 plantillas por
sector», en Fábrica e industria, como **«Producción y calidad por orden»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Resumir por orden.
   2. Total de piezas.
   3. Porcentaje de piezas buenas.
   Resume los partes por orden y calcula el porcentaje bueno. Espera columnas: orden, turno, piezas_buenas, piezas_malas.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Producción por orden»**:
   Piezas buenas, malas, total y porcentaje bueno por orden. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Orden ficticia con dos turnos: 900 piezas buenas y 100 malas en total.
- Sale: Total 1.000 piezas, porcentaje de piezas buenas el 90 %.

## El informe que obtienes

La plantilla deja preparado el informe **«Piezas buenas por orden»** en **5 · Informes**, agrupado por `orden` y sumando `buenas`. Al exportarlo se congela con título y fecha.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No para máquinas ni planifica producción: resume tus partes.
