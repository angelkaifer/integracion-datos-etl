# Servicios técnicos — Avisos y reparaciones por técnico

## Para quién

Para ver avisos, horas e importe por técnico y estado, sin contar a mano. Tipos de negocio: servicios técnicos, servicio técnico, mantenimiento, instalaciones.
Ritmo habitual: semanal.
En llano: «Tenemos técnicos en la calle y quiero ver avisos pendientes y horas por técnico.»


## Qué archivos sueles traer

Avisos u órdenes con técnico, fecha, estado, horas e importe. La plantilla monta el flujo con huecos para tus
archivos, sin datos precargados:

- **Tus avisos**: columnas `tecnico, cliente, fecha, estado, horas, importe`.

Si tu archivo trae otros nombres de columna, ajústalos al soltarlo:
lo que espera la plantilla es lo de arriba.

## Encuentra la plantilla con tus palabras

En **1 · Proyectos**, abre «¿Qué quieres resolver?» y busca con tus
palabras: «servicios tecnicos», «servicio tecnico», «avisos», «reparaciones», «tecnicos», «ordenes de trabajo». También está en «Ver las 24 plantillas por
sector», en Servicios técnicos, como **«Avisos y reparaciones por técnico»**. Pulsa «Usar
esta plantilla» y el proyecto queda creado con el flujo montado.

## Paso a paso

1. En **2 · Llegada**, suelta cada archivo en su hueco. Llega en
   bruto, tal cual viene: nada se limpia ni se rechaza al cargar.
2. En **3 · Trabajo**, mira el lienzo ya montado. Los pasos son:
   1. Avisos por técnico y estado.
   Resume avisos por técnico y estado. Espera columnas: tecnico, cliente, fecha, estado, horas, importe.
3. Pulsa «▶ Ejecutar transformación». Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron): ninguna fila
   desaparece en silencio.
4. En **4 · Salida**, recoge **«Avisos por técnico y estado»**:
   Avisos, horas e importe por técnico y estado (pendiente, hecho…). Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Avisos ficticios: Una técnica, 2 hechos (3 h, 180 €) y 1 pendiente.
- Sale: Esa técnica · hecho: 2 avisos, 3 horas, 180 €; Esa técnica · pendiente: 1 aviso. Sin tus datos.

## El informe que obtienes

La plantilla deja preparado el informe **«Avisos por estado»** en **5 · Informes**, agrupado por `estado` y sumando `avisos`. Al exportarlo se congela con título y fecha.

## La próxima vez

La semana siguiente no rehaces nada: en Llegada, «Repetir con archivo nuevo» con el archivo de la semana y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No asigna avisos ni avisa a clientes: resume tus partes para revisarlos.
