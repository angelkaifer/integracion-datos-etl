# Guía para Sofía — analista en una macroempresa

Sofía consolida exportaciones de varias sedes, repite el mismo
análisis por grupo y tiene que defender cada cifra: de dónde viene,
qué filas entraron y cuáles se apartaron y por qué. ETLMaster le da
el lienzo inspeccionable y el banco de construcción con R cuando
hace falta contrastar.

## 1. Empezar

1. Abre ETLMaster en tu equipo y entra en <http://127.0.0.1:8103/>.
   Arranca vacío; los datos no salen de tu equipo.
2. En **1 · Proyectos**, busca en las plantillas *sedes consolidar
   mensual* y usa «Consolidar ventas de varias sedes», o crea un
   proyecto en blanco si tu flujo es propio.
3. En **2 · Llegada de datos** suelta las exportaciones tal cual
   vienen (archivos, tabla de base de datos, API web o Google
   Sheets). La llegada es en bruto: todas las filas, detección de
   tipos solo como aviso e historial de cargas por fuente.

## 2. Trabajar con cuentas que cuadran

1. En **3 · Trabajo con los datos** conecta pasos: limpiar, unir,
   agrupar, calcular. Cada paso enseña entraron · usadas ·
   apartadas · salieron, y las apartadas quedan visibles en su
   salida de error con el motivo.
2. Si una fuente trae columna `sede`, `grupo` o `centro`, el lienzo
   te propone «¿Lo mismo por cada sede?»: la caja «Repetir pasos
   por cada…» ejecuta los pasos de dentro una vez por valor y junta
   la salida con la columna como procedencia de cada fila. Si un
   valor no puede completarse, la caja queda parcial y lo dice:
   nunca un resultado a medias disfrazado de bueno.
3. Ejecuta cuando tú digas («▶ Ejecutar transformación» o hasta un
   paso). Guardar el lienzo no ejecuta nada en silencio.

## 3. Construir el resultado y contrastar con R

1. En **4 · Salida de datos**, bajo tus tablas limpias, el banco de
   construcción monta el resultado pieza a pieza: elegir tabla,
   descriptivos, frecuencias, gráficos, agrupar…
2. El bloque sobre el banco anuncia qué piezas ejecutan R:
   Comparar grupos, Tabla de contingencia, Correlación, Regresión
   lineal, Serie temporal y Mi código R. Cada pieza enseña su
   código R, comprueba supuestos y se ejecuta solo cuando pulsas.
3. Sin R, descriptivos, frecuencias y gráficos calculan igual; lo
   que contrasta queda en espera en ámbar, sin valor p ni intervalo
   inventado, y puedes enviarlo así al dashboard si te basta.
4. «Enviar a dashboard» lleva a **5 · Informes** solo lo que tú
   envías, una tarjeta por pieza con procedencia y fecha. Reenviar
   actualiza la tarjeta.

## 4. Repetir el mes siguiente y crecer el histórico

1. Recarga cada fuente con el archivo nuevo encima del mismo hueco.
   Las excepciones —columnas nuevas o ausentes, valores nuevos por
   columna, valores que no encajan— se anuncian en llano con qué
   hacer, sin romper lo guardado ni perder la carga anterior.
2. Guarda la foto congelada de cada cierre con su fecha. La tarjeta
   de salida enseña el histórico mes a mes: filas y totales con la
   diferencia frente al mes anterior, sin perder ninguno.
3. En **6 · Programar** puedes dejar la ejecución a su hora, en hora
   del sistema, con historial de ejecuciones.

## Límites que debes conocer

- Bases de datos probadas contra servidor real: 7 de 10
  (PostgreSQL, MySQL, MariaDB, SQLite, SQL Server, Oracle y
  Firebird). Db2 y Access están pendientes de prueba en el equipo
  de Angel; SAP ASE no tiene servidor gratuito.
- El código avanzado (Mi código Python / Mi código R) corre en
  sandbox: sin archivos, red ni sistema, y solo al pulsar ejecutar.
- La app es local y monousuario; el acceso desde la red de casa es
  opt-in con código de sesión. No es un servicio multiusuario.
