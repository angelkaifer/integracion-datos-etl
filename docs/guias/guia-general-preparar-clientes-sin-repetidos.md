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
4. En **4 · Salida**, recoge **«Clientes sin repetidos»**:
   Un cliente por correo, ordenado por nombre. Descárgalo en el formato que necesites o
   expórtalo a tu base de datos.

## Ejemplo guiado ficticio

Datos inventados, solo para ver el recorrido; no son tus datos.

- Entra: Lista ficticia con el mismo correo dos veces, una fila sin correo y otro cliente distinto.
- Sale: Queda un cliente por correo, ordenado por nombre; la fila sin correo queda apartada.

## El informe que obtienes

Esta plantilla no deja informe preparado: el resultado queda en **4 · Salida**, listo para descargar o para construir encima en el banco de construcción y enviar al dashboard solo lo que decidas.

## La próxima vez

Cuando lo necesites otra vez, no rehaces nada: en Llegada, «Repetir con archivo nuevo» con la lista actualizada y ejecutas otra vez. Si trae columnas o valores nuevos, te lo cuenta en llano sin romper lo guardado.

## Lo que no hace

No fusiona clientes parecidos ni borra nada de tu programa de clientes: solo prepara una lista sin repetidos exactos por correo.
