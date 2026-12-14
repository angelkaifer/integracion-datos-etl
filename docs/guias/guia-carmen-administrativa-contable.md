# Guía para Carmen — administrativa contable

Carmen cierra el mes cruzando el banco con las facturas y preparando
resúmenes para dirección. Hoy lo hace a mano en hojas de cálculo.
Con ETLMaster monta el camino una vez y cada mes solo suelta el
archivo nuevo.

## 1. Empezar (2 minutos)

1. Abre ETLMaster en tu equipo (`iniciar.bat` en Windows o
   `./iniciar.sh` en Linux/macOS) y entra en
   <http://127.0.0.1:8103/>. Arranca vacío: todo lo que veas lo
   habrás subido tú.
2. En **1 · Proyectos**, pulsa «Ver las 24 plantillas por sector» y
   escribe en «¿Qué quieres resolver?» lo que buscas, con tus
   palabras: por ejemplo, *conciliar el banco cobros pagos*.
3. La primera recomendada será «Conciliar banco con facturas». Mira
   su ejemplo guiado («Ver un ejemplo guiado, sin tus datos») para
   ver qué entra y qué sale, y pulsa «Usar esta plantilla».
4. Se crea el proyecto con el flujo montado y dos huecos para tus
   archivos. No te mueve de pantalla: sigue la guía de tres pasos y
   pulsa «Ir a Llegada» cuando quieras.

## 2. Soltar tus archivos

1. En **2 · Llegada de datos** suelta tus facturas (CSV o Excel con
   `numero, cliente, tipo, fecha, total`) en su hueco y el extracto
   del banco (`fecha, concepto, importe`) en el suyo.
2. Entran tal cual vienen, con todas sus filas. Si algún valor no
   encaja (una fecha rara, un importe con texto), verás un aviso en
   llano; no se ha tocado nada y nada queda fuera.
3. Si tus columnas se llaman distinto, no pasa nada: en Trabajo
   podrás renombrarlas o ajustar el paso a tus nombres.

## 3. Ver el cruce paso a paso

1. En **3 · Trabajo con los datos** verás el lienzo: tus dos fuentes,
   el paso «Conciliar facturas con el banco» y la salida.
2. Pulsa «▶ Ejecutar transformación». Cada paso enseña sus cuentas:
   entraron · usadas · apartadas · salieron. Si una fila no encaja,
   queda apartada y visible, nunca desaparece en silencio.
3. Haz clic en un paso para ver los datos que pasan por él en el
   panel de abajo.

## 4. Recoger el resultado

1. En **4 · Salida de datos** está «Conciliación banco y facturas»:
   qué cuadra, qué está solo en facturas y qué solo en el banco.
2. «Ver datos» para mirarlo; «Exportar» para descargarlo en Excel o
   CSV, guardarlo como foto congelada del cierre o llevarlo a una
   base de datos.
3. Debajo, en el banco de construcción, puedes agrupar por «está
   en» y enviar ese resumen al dashboard con «Enviar a dashboard».
   Solo llega a **5 · Informes** lo que tú envías.

## 5. El mes que viene, sin rehacerlo

1. En Proyectos, tu proyecto dirá «Repetir con archivo nuevo».
   Púlsalo y vuelve a cargar facturas y extracto encima de los
   mismos huecos (menú ⋯ de cada fuente → «Volver a cargar»).
2. Si el archivo nuevo trae una columna nueva, le falta una o
   aparece un cliente o un concepto nuevo, el mensaje de recarga te
   lo dice en llano y qué hacer, sin romper lo guardado. La carga
   anterior se conserva en el historial de la fuente.
3. Ejecuta otra vez y guarda la foto del cierre con su fecha: en la
   tarjeta de salida verás el histórico mes a mes, con filas y
   totales comparados contra el mes anterior.

## Si algo no encaja

- **Una columna se llama distinto**: en Trabajo, paso «Renombrar
  columnas» o ajusta el paso de conciliación a tus nombres.
- **Importes con signo al revés**: la plantilla ya trata emitidas y
  recibidas con su signo; si tu banco lo trae al contrario, se
  cambia en el paso, una vez.
- **Filas apartadas**: míralas en la salida de error del paso,
  corrige el origen o el paso y vuelve a ejecutar. Si una salida
  con tipos rechaza filas, verás un aviso pequeño con Deshacer u
  Omitir; tras Omitir no queda rastro.

ETLMaster no reclama ni paga nada: señala qué cuadra y qué no, y tú
decides. Tus datos no salen de tu equipo.
