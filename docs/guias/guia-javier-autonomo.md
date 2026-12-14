# Guía para Javier — autónomo

Javier trabaja solo: emite facturas, cobra cuando puede y cada
trimestre suma a mano base e IVA para su gestoría. Con ETLMaster
prepara el trimestre y la lista de cobros pendientes sin pelear con
la hoja de cálculo.

## 1. Empezar (2 minutos)

1. Abre ETLMaster en tu equipo (`iniciar.bat` en Windows o
   `./iniciar.sh` en Linux/macOS) y entra en
   <http://127.0.0.1:8103/>. Arranca vacío, sin cuentas ni registro:
   tus datos no salen de tu equipo.
2. En **1 · Proyectos**, pulsa «Ver las 24 plantillas por sector» y
   escribe *trimestre iva autonomo* en «¿Qué quieres resolver?».
3. Usa la plantilla «Resumen trimestral del autónomo». Antes, si
   quieres, abre su ejemplo guiado para ver qué entra y qué sale
   con datos ficticios.

## 2. Soltar tus facturas

1. En **2 · Llegada de datos** suelta tu archivo de facturas (CSV o
   Excel con `numero, tipo, fecha, base, iva, total`; en `tipo`,
   «emitida» o «recibida»).
2. Entra tal cual viene. Si una fecha viene en otro formato o un
   importe trae texto, verás el aviso en llano y la fila seguirá
   ahí para corregirla en Trabajo.

## 3. Ver tu trimestre

1. En **3 · Trabajo con los datos** están los pasos ya montados:
   sacar el trimestre y resumir por trimestre y tipo.
2. Pulsa «▶ Ejecutar transformación» y mira las cuentas de cada
   paso: entraron · usadas · apartadas · salieron.
3. En **4 · Salida de datos**, «Resumen trimestral» te da base, IVA
   y total por trimestre y tipo. Expórtalo a Excel o PDF y
   mándaselo a tu gestoría.

## 4. Y los cobros que se resisten

1. Crea otro proyecto desde la plantilla «Preparar facturas
   vencidas» (búscala con *facturas vencidas cobros*).
2. Suelta tu lista de facturas con vencimiento y estado («pagada»
   para las cobradas).
3. La salida es la lista de vencidas sin pagar, ordenada por
   vencimiento, para que reclames tú: la herramienta no envía nada
   a nadie.

## 5. Cada trimestre, repetir

1. «Repetir con archivo nuevo» en tu proyecto y vuelve a cargar el
   archivo de facturas encima del mismo hueco.
2. Si tu programa de facturación cambia una columna o aparece un
   tipo nuevo, el mensaje de recarga te lo cuenta en llano y qué
   hacer, sin romper lo guardado. La carga anterior queda en el
   historial.
3. Ejecuta, exporta y, si quieres, guarda la foto del trimestre:
   el histórico mes a mes de la salida compara sin perder los
   cierres anteriores.

## Si algo no encaja

- **Tus columnas se llaman distinto**: renómbralas en Trabajo una
  vez; el camino queda guardado.
- **Quieres verlo por cliente**: en el banco de construcción de
  Salida añade «Agrupar y resumir» por cliente y envíalo al
  dashboard. Solo llega a Informes lo que tú envías.
- **Sin R no pasa nada**: resúmenes, gráficos e informes funcionan
  igual; R solo hace falta para comparar grupos o correlacionar.

ETLMaster no presenta impuestos ni calcula el modelo oficial:
prepara las cifras para que tú o tu gestoría decidáis.
