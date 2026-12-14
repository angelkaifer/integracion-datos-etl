# ETLMaster

**Prepara los archivos de cada mes viendo cada paso, sin programar y
sin que tus datos salgan de tu equipo — y el mes que viene repites
sin rehacerlo.**

ETLMaster es una herramienta web local para quien hoy pelea con hojas
de cálculo a mano: trae tus datos tal cual vienen, los trabajas en un
lienzo visual paso a paso, exportas el resultado limpio y construyes
informes y gráficos para enseñar. Nada mágico: tú montas los pasos,
ves los datos que pasan entre paso y paso y decides cuándo ejecutar.

La aplicación arranca vacía, sin proyectos ni datos precargados.
Todo lo que ves lo has subido tú. Tus datos no salen de este equipo:
sin cuentas y sin registro.

![Plantillas por sector: buscar con tus palabras](docs/capturas/377-plantillas-transporte-claro.png)

## Qué resuelve

- **El Excel de cada mes** que llega con repetidos, fechas que
  cambian de formato e importes con coma o punto: lo limpias paso a
  paso una vez y el camino queda guardado para el mes siguiente.
- **Juntar dos archivos** (banco y contabilidad, ventas e
  inventario, stock del programa y recuento): se cruzan por lo que
  tienen en común y ves qué no cuadra, fila a fila, antes de fiarte.
- **Un gráfico para enseñar**: de tu archivo a un informe con sus
  cifras, su tabla exacta, título y fecha, listo para enseñar o
  guardar en PDF sin retocar nada.
- **Lo mismo por cada sede, cliente o portal**: montas los pasos una
  sola vez dentro de una caja «Repetir pasos por cada…» y se hacen
  igual por cada valor; la salida se junta con su procedencia.
- **El mes siguiente sin rehacerlo**: recargas el archivo nuevo y
  las excepciones se ven en llano —columnas nuevas o que ya no
  vienen, valores nuevos, valores que no encajan— sin romper lo
  guardado. Cada cierre puede quedar como foto congelada y el
  histórico mes a mes compara sin perder los meses anteriores.

![Repetir pasos por cada sede, propuesto en el lienzo](docs/capturas/381-trabajo-repetir-sede-oscuro.png)

## Para quién

- **Administrativas y contables** que cierran el mes cruzando banco,
  facturas y hojas de cada departamento.
- **Autónomos y pymes** que preparan el trimestre, controlan cobros
  e impagos o resumen ventas y stock sin un programa de gestión.
- **Analistas** que consolidan exportaciones de varias sedes y
  necesitan resultados defendibles, con cada paso inspeccionable.
- **Negocios que hablan su propio idioma** —«camiones y gasoil»,
  «vecinos que no pagan», «nóminas y turnos»—, con 24 plantillas por
  tipo de negocio que se encuentran con esas mismas palabras: autónomo y
  gestoría, comercio, agencia, hostelería, construcción, academia y
  clínica, distribución, inmobiliaria, fábrica, seguros, energía,
  cooperativa, municipal, RRHH, transporte, alojamiento, servicios
  técnicos y administración de fincas, entre otras. Cada plantilla
  monta el flujo con huecos para tus archivos (sin datos
  precargados), guía de tres pasos, ejemplo guiado ficticio e
  informe preparado.

Guías paso a paso por tipo de usuario en
[`docs/guias/`](docs/guias/): administrativa contable, autónomo,
analista de macroempresa y los sectores de las plantillas nuevas.

## El flujo, en 6 etapas

1. **Proyectos.** «¿Qué quieres resolver hoy?»: tres caminos por
   tarea, las 24 plantillas por sector, proyecto en blanco, ejemplo
   con datos ficticios o importar un proyecto exportado.
2. **Llegada de datos.** Suelta tus archivos tal cual: Excel, CSV,
   JSON, LibreOffice, texto, XML y muchos más (ver «Formatos de
   archivo»), una tabla de base de datos, una API web, la dirección
   web de un archivo o una hoja de Google Sheets. Aquí no se limpia
   nada: cada fila se guarda en bruto, con sus espacios, sus fechas
   raras y sus errores; la detección de tipos solo avisa. Cada
   fuente guarda su historial de cargas.
3. **Trabajo con los datos.** Un lienzo donde conectas pasos:
   limpiar, unir, agrupar, calcular… Cada paso separa las filas
   buenas de las que no encajan, con cuentas reconciliadas
   (entraron · usadas · apartadas · salieron) para que ninguna fila
   desaparezca en silencio.
4. **Salida de datos + banco de construcción.** Tus resultados
   limpios, exportables a archivo, foto congelada o base de datos.
   Justo debajo construyes tu resultado pieza a pieza —resúmenes,
   gráficos, comparaciones— y envías al dashboard solo lo que tú
   decides. Las piezas que ejecutan R (Comparar grupos, Tabla de
   contingencia, Correlación, Regresión lineal, Serie temporal y
   Mi código R) se anuncian en llano; sin R, todo lo demás funciona
   igual y esas piezas quedan en espera, sin inventar resultados.

   ![El banco de construcción y qué piezas usan R](docs/capturas/380-salida-descubrimiento-r-claro.png)

5. **Informes.** Tu dashboard: solo llega lo que envías desde el
   banco o los informes que añades, cada tarjeta con su procedencia
   y su fecha. Al exportar (PDF, archivo o base de datos) se congela
   con título y fecha.
6. **Programar.** Deja el cierre hecho sin acordarte de él: el
   proyecto se ejecuta solo a la hora que digas (hora de tu equipo),
   el resultado queda listo para cuando llegues y cada ejecución
   queda en su historial, con sus avisos si algo cambió ese mes.

![Histórico mes a mes en la tarjeta de salida](docs/capturas/384-salida-historico-meses-oscuro.png)

## Formatos de archivo

**Entrada** (arrastrar a la Mesa de carga o seleccionar): Excel
(`.xlsx`, `.xls`, `.xlsm`), CSV (`.csv`), JSON (`.json`, `.jsonl`,
`.ndjson`), LibreOffice (`.ods`), texto delimitado (`.txt`, `.tsv`),
XML (`.xml`), YAML (`.yaml`, `.yml`), HTML con tablas (`.html`,
`.htm`), Avro (`.avro`), BC3 de construcción (`.bc3`),
EIAC de seguros (`.eiac`), SQLite (`.sqlite`, `.db`, `.sqlite3`),
texto de ancho fijo (`.dat` y `.txt` sin separador, definiendo las
columnas en pantalla) y comprimidos ZIP y `.gz` con un archivo de
datos dentro (si hay varios, eliges cuál). Todo llega en bruto, tal
cual viene; la detección de tipos solo avisa.

**Salida** (descarga de la tabla resultado y de la copia de un informe): CSV, Excel (`.xlsx`), LibreOffice
(`.ods`), JSON, JSON por líneas (`.jsonl`), XML, TSV, YAML, HTML,
SQLite (`.sqlite`) y Avro (`.avro`), además del PDF de informes.

**Parquet, Feather y ORC** (`.parquet`, `.feather`, `.arrow`, `.orc`)
son un **extra opcional**: necesitan la biblioteca `pyarrow`, pesada,
y no va en la instalación base. Para activarlos:

```bash
uv sync --extra parquet
# o, si instalaste con pip:
pip install "etlmaster[parquet]"
```

Sin el extra, soltar un `.parquet` no rompe nada: la aplicación lo
explica en llano y no carga nada a medias.


## Datos de ejemplo y orden de prueba sugerido

En `src/etlmaster/examples/` hay archivos de ejemplo para subir a mano desde
la etapa de llegada (la app no los carga sola):

| Archivo | Qué contiene |
| --- | --- |
| `clientes.csv` | 5 clientes limpios: nombre, email, DNI, teléfono y fecha de alta. |
| `ventas_sucias.csv` | Ventas con los fallos típicos: espacios de más, fechas en dos formatos, importes con coma decimal y valores claramente malos. |
| `pedidos.json` | Pedidos en JSON, para probar ese formato y las uniones. |
| `pedidos_nuevos.csv` | Pedidos nuevos con otras columnas, para «Volcar en otra tabla» o apilar. |
| `ventas_grandes.csv` | 300 ventas, para ver cómo se comporta con algo más de volumen. |

Orden sugerido para una primera prueba:

1. Crea un proyecto, por ejemplo «Cierre mensual».
2. Sube `clientes.csv`. Vuelve a subirlo: la app debe rechazarlo por
   duplicado y explicártelo.
3. Sube `ventas_sucias.csv`: entra en bruto, tal cual, y el aviso te señala
   los valores que no encajan con el tipo de su columna.
4. En el lienzo, conecta la fuente de ventas con acciones de limpieza
   (recortar espacios, cambiar tipo…) y termina en un nodo de salida. Mira
   la vista previa y las filas con errores de cada nodo.
5. En la etapa de salida, revisa la tabla resultado y descárgala en CSV.
6. En el banco de construcción de Salida, construye tu resultado pieza a
   pieza (por ejemplo, «Agrupar y resumir» ventas por canal sumando el
   importe), envíalo al dashboard y en Informes exporta una copia
   congelada a CSV o a una base de datos.

## Estado (0.10.88)

Salida: descargar el resultado de cada mes se llamaba siempre igual y sobrescribía el del mes anterior en descargas. Ahora el nombre lleva la fecha de la ejecución (Europe/Madrid); el resultado anterior confirmado sigue llevando su fecha y hora. Capturas 415-416.

Informes: la copia fija de cada mes se descargaba con el mismo nombre y sobrescribía la del mes anterior en descargas, justo la que había que conservar para comparar. Ahora el nombre lleva la fecha de la copia (Europe/Madrid), en informe y en tarjeta del banco. Capturas 413-414.

Recarga mensual: cabeceras en mayúsculas o con espacios («IMPORTE», « Importe ») avisaban de columnas nuevas y ausentes como si fuera otro archivo. Ahora se reconoce el mismo nombre con otra forma y se dice en llano qué hacer (los pasos buscan el nombre exacto), sin renombrar nada en silencio. Capturas 411-412.

Piezas del banco con R real y datos límite: todo se explica en llano, pero la tabla de correlación/regresión enseñaba la columna «valor p» en crudo en el panel (0,00 o notación científica). Ahora el panel la enseña «< 0,001» por debajo de 0,001, como las cifras y los supuestos. Capturas 409-410.

Accesibilidad a 320 px: la cabecera se apilaba en vertical y ocupaba toda la primera pantalla. Ahora las etapas van en una fila desplazable de lado con objetivos de 44 px, proyecto y tema comparten fila y «Sin avisos» queda fijo a la izquierda de la fila. Capturas 407-408.

Exportar/importar con datos: la foto viajaba pero apuntaba al id de salida del equipo de origen y el histórico importado salía vacío. Ahora viaja por clave de salida y se reengancha al importar; los archivos antiguos se rescatan por el nombre de salida. El diálogo declara que programaciones e historial no viajan. Capturas 405-406.

Programar: «Ejecutar ahora» lanzaba el hilo sin registrar nada, la respuesta volvía con el historial vacío y una revisión por horario en ese hueco chocaba con la prueba y quedaba con error. Ahora la prueba consta en curso antes del hilo, como la ejecución manual, y la vez por horario coincidente queda omitida con su motivo. Capturas 403-404.

Formatos de llegada: el extracto del banco con «1.234,56 €» y el pago contable «(250,00 €)» se detectaba como texto. Ahora la moneda en un extremo (€ o EUR) es adorno y el importe es número, con la llegada en bruto intacta; «12 €/mes» sigue sin ser un número. Capturas 401-402.

Volumen tipo analista (100.000 pedidos): listar Salida recargaba todas las filas de cada foto para sumar el histórico (1,5 s por foto). Ahora los totales se guardan con la foto al congelarla y el histórico los usa; las fotos antiguas sin totales se siguen sumando desde sus filas. Capturas 399-400.

Diagonal de entornos y banco con R real: un contraste muy claro devolvía p = 0 por redondeo y se enseñaba «valor p = 0». Ahora por debajo de 0,001 se enseña «< 0,001» en supuestos, avisos, texto con huecos y cifras. Sin R, la pieza queda en espera con sus descriptivos y sin p inventado. Capturas 397-398.

Simulación anual de servicios técnicos, administración de fincas, integrador de datos, cadena multisede y analista: «integrador datos migración clientes sistemas» y «asesoría fiscal nóminas clientes» ahora encuentran su plantilla la primera, sin romper las búsquedas de RRHH ni transporte. Capturas 395-396.

Simulación anual de cooperativa, municipal, RRHH, transporte y alojamiento: si el archivo del mes trae las mismas columnas en otro orden, se dice en llano y sin alarma («solo ha cambiado el orden, no rompe nada»), en vez del aviso de revisar el lienzo. Si falta una columna de verdad, el aviso serio sigue. Capturas 393-394.

Simulación anual de fábrica, constructora, agencia, correduría y energía: dos fotos con la misma fecha son una corrección de ese cierre (certificación corregida, factura refacturada, prima regularizada), no dos meses. El histórico de Salida las marca y explica que la comparación es contra la foto que corrige. Capturas 391-392.

Simulación anual de restaurante, distribuidora, inmobiliaria, clínica y academia: al recargar el mes siguiente se avisan también los valores que dejan de venir (la sede que cierra, el profesional que se va), en llano y sin tocar lo guardado. Presentación: el README deja por el momento las secciones «Cómo probarlo» y «Límites honestos», «Para quién» va por tipo de usuario sin nombres propios y el paso Programar se explica por su beneficio. Capturas 389-390.

Simulación anual de autónomo, gestoría, analista, tienda y ecommerce: el histórico de Salida enseña ahora, junto a la diferencia frente al cierre anterior, su variación en % y el acumulado de los cierres guardados por columna. Sin base honesta (primera foto o cierre anterior a cero) no se presenta %. Capturas 387-388.

Al recargar el archivo del mes siguiente, las excepciones se ven
  en llano y se tratan sin romper lo guardado: columnas nuevas y
  ausentes, valores nuevos por columna y valores que no encajan,
  con la carga anterior conservada en el historial. En Salida, cada
  salida enseña su histórico mes a mes: foto congelada por cierre,
  filas y totales con la diferencia frente al mes anterior, sin
  perder los meses anteriores. Capturas 383-385.


En Salida, bloque breve sobre el banco: qué piezas ejecutan R
  (Comparar grupos, Tabla de contingencia, Correlación, Regresión
  lineal, Serie temporal y Mi código R) y qué sigue funcionando sin
  R. En Trabajo, si una fuente trae columna sede, grupo o centro, el
  lienzo propone «Repetir pasos por cada…» con sus valores reales,
  sin crear nada hasta pulsar; la salida juntada lleva la procedencia
  por grupo y cuentas reconciliadas. Capturas 380-382.


Simulación de utilidad real: 9 de 24 perfiles no encontraron
  plantilla. Nuevas para transporte (coste por camión y ruta),
  alojamiento (ocupación por mes y canal), servicios técnicos
  (avisos por técnico) y administración de fincas (cuotas por
  comunidad); refuerzo de palabras y tarea en llano en distribuidora,
  constructora, energía, municipal y RRHH. Cada una lleva ejemplo
  guiado ficticio en su tarjeta, sin datos y sin crear nada.
  Catálogo de 24. Capturas 377-379.


Testeo 6, punto 19 (0.10.70): a zoom 200% o más la cabecera ya
no tapa el contenido; con poco ancho o altura deja de ser fija y
todo se alcanza con scroll. Capturas 375-376.

Testeo 6, punto 18 (0.10.69): acceso desde la red local para
probar en el móvil, opt-in con ETLMASTER_RED_LOCAL=1, apagado por
defecto, solo wifi de casa con código de sesión y nunca internet.
Captura 374.

Testeo 6, puntos 12 y 13 (0.10.68): Access incluido en
`iniciar.bat` sin pedir ayuda (sqlalchemy-access solo en Windows)
y aviso llano si falta el Access Database Engine; Db2 sin
arrancar en la VM de desarrollo con causa exacta y kit de PC.
Captura 373.

Testeo 6, puntos 9 y 10 (0.10.67): el aviso de que falta R se
explica en llano junto al aviso, en Ajustes y en la pieza del
banco que espera, y el botón «Instalación automática de R» se ve
desde el principio; en Docker no se ofrece y se dice el camino
(iniciar.bat). Capturas 371-372.

Semilla Firebird corregida (0.10.66): el comando de siembra usa
la ruta completa `/usr/local/firebird/bin/isql`, porque en la
imagen `jacobalberty/firebird:3.0` no existe `isql-fb` y ese
directorio no está en el PATH del contenedor. Cierre del testeo 5
(0.10.65, puntos 15 y 19): en «6 · Programar»
el título del campo es «Hora» a secas y el subtexto de debajo
explica que es la hora del sistema de este equipo con su zona
detectada (por ejemplo Europe/Madrid); la semántica de hora del
sistema no cambia. El Tema pasa a cuatro opciones en cabecera y
Ajustes, sincronizadas: Claro, Oscuro, Automático (de día claro
y de noche oscuro: claro de 07:00 a 21:00 y oscuro de 21:00 a
07:00, hora local del navegador, declarado en Ajustes y con
cambio solo al cruzar la franja sin recargar) e Igual que el
sistema (sigue el tema claro u oscuro del equipo, que es lo que
antes hacía «Automático»). Quien tuviera guardado el antiguo
«automático» pasa una sola vez a «Igual que el sistema», sin que
le cambie el aspecto de golpe. Las capturas 363-366 de la
entrega anterior (banco grande, 0.10.64), que quedaron fuera del
repo, entran ahora en docs/capturas/ con el mismo nombre.


Banco grande y fino del testeo 5 (0.10.64, puntos 10 y 12 y Extra):
todo el bloque del banco de construcción de Salida es el lienzo
(min(720px, 78vh) a todo el ancho), como en Trabajo, y las opciones
van arriba: buscador de piezas, grupos por familia que despliegan la
paleta superpuesta sin mover el lienzo, Ejecutar todo, guardar tu
conjunto de pasos, zoom, Volver al centro (encuadra todas las
piezas), modo enfoque, lista de pasos alternativa y letra A−/A+. El
panel «Datos que pasan aquí» vive debajo del lienzo, recogido al
entrar y desplegado al elegir una pieza o un cable, sin robar
lienzo; paleta y panel se recogen con su botón «Recoger»,
independientes de verdad y con el contenido recogido, no solo la
cabecera. La pieza nueva nace a la vista (debajo de la elegida si
ese hueco está libre) y la vista se encuadra en ella; arrastrar una
pieza al borde desplaza la vista sola, como en Trabajo, y arrastrar
en el vacío mueve la vista. Debajo del banco no queda nada: fuera
las tarjetas de calcular, programar e informes resumidos y los
textos largos bajo el lienzo (la explicación vive en el ⓘ del
banco); «Enviar a dashboard» sigue en la pieza y en el panel,
Informes en su pestaña 5 y Programar en su pestaña 6, sin
redirecciones automáticas. Sin pieza de errores en el banco R
(punto 12: no tiene sentido ahí). El paso de volcar una tabla en
otra se llama «Volcar en otra tabla» en todas partes (paso,
buscador, ayuda, plantillas y mensajes; id interno «mapear» por
compatibilidad de proyectos guardados y el buscador sigue
encontrándolo por «mapear»).

Trabajo del testeo 5 (0.10.63, puntos 5 y 7): «Unir dos tablas» se
explica en su propio editor, visible al abrirlo y sin pasar por el
ⓘ, con un ejemplo de pyme en llano —pedidos (pedido, cliente,
importe) completados con el nombre y el teléfono de clientes
(cliente, nombre, teléfono) porque las dos tablas comparten el
cliente, sin teclearlo ni copiarlo a mano— y con qué pasa si un
pedido no empareja con ningún cliente según «Qué filas se quedan»
(se queda con nombre y teléfono vacíos, no sale, o se quedan también
los clientes sin pedidos); la misma explicación, con JOIN solo como
alias secundario, va en la descripción y el ejemplo de la ayuda del
paso. La semántica de la unión no cambia. En el panel de datos, el
⚠ de la cabecera de una columna con valores que no encajan es ahora
un botón propio, hermano del de ordenar y nunca anidado: un clic (o
Enter/Espacio con el foco en él) activa «solo filas con errores» y
otro clic lo desactiva y vuelve a todas, sincronizado con el
conmutador «Todas / Solo filas con errores» y con el contador de la
misma consulta, con aria-pressed, etiqueta en llano, foco visible
que vuelve al mismo ⚠ tras repintar y objetivo táctil de 44 px.

Programar en hora del sistema (0.10.62, punto 21 del testeo 4):
«6 · Programar» ya no usa Hora Madrid, usa la zona horaria del
sistema operativo del equipo donde corre ETLMaster, detectada en
el servidor sin dependencias nuevas (variable TZ, registro de
Windows o /etc/localtime) y etiquetada con su nombre, por ejemplo
«Hora del sistema (Europe/Madrid)». Próxima vez, historial y
descripciones van en hora del sistema, con su cambio de hora
respetado; los instantes se guardan en UTC consciente. Lo guardado
antes era solo hora de pared: ahora se interpreta en hora del
sistema, así que en un equipo en Europe/Madrid no cambia nada.
Las demás fechas de negocio (tipos, informes) siguen en
Europe/Madrid: solo cambia Programar.

Salida y banco del testeo 4 (0.10.61, puntos 14, 15 y 17 y extra):
la tarjeta de salida ya no enseña el conteo de filas ni todas las
columnas por defecto; un botón pequeño «👁 Ver datos» (sustituye a
«Ver esta salida») abre el panel de datos como antes, y el aviso de
la tarjeta informa en tono suave y letra pequeña, sin el amarillo
que abrumaba (rojo solo si impide seguir; el ámbar «En espera:
falta R» se mantiene donde aplica). Los apartados laterales del
banco de construcción tienen mejor aspecto: paleta y «Datos que
pasan aquí» más anchos, con títulos y ayuda claros, plegado como
riel digno con su nombre en vertical y sin texto aplastado, en
claro, oscuro y móvil sin scroll horizontal. En el listado de
operaciones, «Mi código Python · paso avanzado» ya lleva su espacio
y su etiqueta. «Mi código R» se comporta como «Mi código Python»:
el código se escribe en su ventana de edición al crear o editar la
pieza, sin tener que conectarla primero ni ir después a «Ver código
R», con deshacer y vuelta a la plantilla y el sandbox y los límites
intactos. Clic derecho (o Mayús+F10) en una pieza del banco abre su
menú como en Trabajo con los datos: editar, ver datos, ayuda,
ejecutar hasta aquí, conectar desde aquí, ver código R, enviar a
dashboard si es apta y eliminar; en un cable, ver datos y quitarlo.
Decisión de Angel: «Unir dos tablas» es el JOIN de SQL (añade
valores de otra tabla que comparte clave) y el paso de volcar una
tabla en otra se llama «Volcar en otra tabla» en todas partes (id
interno «mapear» por compatibilidad; el buscador sigue
encontrándolo por «mapear»): el destino conserva sus filas y recibe
debajo las volcadas según el mapeo de columnas de dentro del paso,
descartando lo no especificado, sin nodo suelto de mapeo.

Errores y cambiar valores del testeo 4 (0.10.60): nuevo paso
«Ver filas con errores» en Limpiar (tipo Write-To-Log / «No hace
nada» de Spoon): clic derecho en un paso y «Dirigir errores a…»
crea o elige ese paso y le dirige su salida de error de forma
visible; las filas apartadas se ven tal cual con su motivo en una
columna final y pueden conectarse a una Salida para exportarlas,
también juntando los errores de varios pasos. Si nadie los recoge,
todo sigue como hasta ahora y el rechazo en salida tipada sigue sin
dejar rastro tras el aviso. «Modificar un único valor» pasa a
«Cambiar valores»: editor visual sobre la tabla que llega (pulsa la
celda, o elige columna y fila de las listas; la columna nunca se
escribe a mano), varios cambios en un paso y garantía atómica —si
una fila ya no existe, la celda ya no vale lo que valía al elegirla
o el valor nuevo no encaja, error en llano con cifras y ni una
celda cambiada—; los pasos guardados del antiguo siguen ejecutando
igual.

Trabajo del testeo 4 (0.10.59, puntos 8 a 11 y extra de columnas):
fuera el aviso «te quedas en…» (sin redirecciones automáticas, con
botón opcional «Ir a…»); «Eliminar columnas» marca una o varias;
la unión de tablas permite no elegir ninguna columna de la segunda
y su ayuda explica que añade valores de otra tabla que comparte
clave, frente a «Apilar tablas» para poner filas una debajo de
otra; el paso de volcado es «Volcar en otra tabla» (0.10.61), donde el
destino conserva sus filas y recibe debajo las importadas de la
original según la asignación. Una columna existente siempre se
elige de la lista de columnas reales, nunca se escribe a mano.

Piezas avanzadas abiertas en ambos bancos (0.10.58, decisión de
Angel), con control estricto: solo entra una tabla y sale una tabla,
sin archivos, red ni sistema operativo. En el banco de construcción,
«Mi código R» es un paso propio desde cero (entra «datos», sale
«resultado» tabla o cifra) con editor y aviso de paso avanzado,
semilla visible, deshacer y vuelta a la plantilla, inspección con
cuentas reconciliadas, «Enviar a dashboard» si es apto y espera en
ámbar si falta R; solo se ejecuta al pulsar ejecutar. En Trabajo,
«Mi código Python» (Operaciones → Avanzado) es el nodo script con
pandas: entra «datos» (DataFrame, «pd»/«np» cargados) y sale
«resultado» (DataFrame), en sandbox por capas (validación AST con
módulos cerrados, proceso hijo sin shell ni secretos, builtins
recortados y gancho de auditoría, bubblewrap sin red donde puede,
límites de tiempo/memoria y topes), nunca `eval` en el proceso
principal; la previa solo corre al pulsar «Probar mi código con la
muestra» y el aviso declara el aislamiento real de cada ejecución,
sin prometer aislamiento absoluto donde no hay bubblewrap
(Windows/macOS).

R, lenguaje del banco, familia 2 (0.10.57, punto 15 del testeo 3):
piezas nuevas «Correlación» (Pearson/Spearman con supuestos y n
usado; intervalo y valor p con R), «Regresión lineal» construible
por variables (simple o múltiple: coeficientes, R² y residuos fila
a fila inspeccionables; errores estándar y valores p con R),
«Serie temporal» (tendencia, media móvil, descomposición estacional
básica y previsión sencilla con intervalo de predicción de R, sin
prometer acierto) y «Gráfico de investigación» (dispersión con
recta, residuos, histograma/densidad, caja por grupo y serie con
previsión, cada uno con su tabla exacta detrás). Puertos tipados,
«Datos que pasan aquí» reconciliado, supuestos en llano, semilla
visible donde hay aleatoriedad y «Enviar a dashboard» en las aptas.
Código R visible y editable donde aplica, con la misma frontera
declarada de la familia 1 (descriptivos, frecuencias, contingencia
y comparar grupos con tamaño del efecto): sin plantillas, código
tocado marcado con deshacer y volver al generado, solo se ejecuta
al pulsar ejecutar y sin prometer aislamiento absoluto. Sin R, los
descriptivos y los gráficos de investigación calculan, lo que
contrasta espera en ámbar con sus salidas (su tabla ya calculada
alimenta la pieza siguiente) y el dashboard funciona perfecto.


Programar (0.10.55, punto 13 del testeo 3): pestaña aparte
«6 · Programar» después de Informes, incluida en las flechas
laterales y sin redirecciones automáticas. Horario en lenguaje llano
(cada día, cada semana un día concreto o cada mes un día concreto) a
la hora elegida en hora del sistema del equipo (0.10.62, punto 21;
antes Europe/Madrid), etiquetada con el nombre de la zona y con su
cambio de hora respetado y
el día 29, 30 o 31 cayendo el último día en los meses más cortos.
Activar o pausar, próxima vez visible, historial con resultado y
errores en llano y «Ejecutar ahora para probar». Cada vez ejecuta el
proyecto entero como «Ejecutar transformación», recalculando las
salidas guardadas sin enviar nada fuera, sin exportar y sin recargar
fuentes. Solo con ETLMaster en marcha, declarado en la propia
pestaña: lo que tocaba con la aplicación cerrada queda como no
ejecutado en el historial, sin fingir. Migración Alembic 0013;
proyectos existentes intactos.


Salida, banco e informes (0.10.54, puntos 10, 11, 12 y 14 del testeo
3): el extra opcional Parquet se instala desde Ajustes y ayuda como
R, con detección en llano, consentimiento expreso, progreso, error
con motivo y reintento que limpia parciales; gratis desde PyPI, sin
administrador, en la carpeta de datos de la app, con versión fijada,
huella SHA-256 comprobada y verificación de ida y vuelta antes de
darlo por instalado. En Docker no hay botón: se dice el camino
correcto (reconstruir la imagen con el extra o copia local). Una
pieza nueva del banco nace «Sin configurar», neutra y sin avisos de
error, y su ventana «Editar pieza» se comporta como la de los nodos
(borrador hasta Guardar, clic fuera cierra, aviso con cambios sin
guardar, primer clic selecciona y segundo abre). Las medidas que
calculaba el formulario de informes debajo del banco (contar filas,
máximo, mediana y las quince en total) son ahora la pieza «Agrupar y
resumir» del banco, inspeccionable con conteos reconciliados y
«Enviar a dashboard» en las aptas; los informes guardados de antes
siguen legibles y editables, y las piezas viejas calculan igual. En
Informes: Resumen general primero, después Tus informes y por último
el cierre.


Nodos: columna, unión y volcado (0.10.53, puntos 3, 5 y 8 del testeo
3): nuevo paso «Eliminar una columna» en Operaciones › Dar forma,
junto a «Seleccionar y renombrar columnas» y encontrable con el
buscador («eliminar columna», «borrar columna»…), con aviso en llano
y cuentas reconciliadas (columnas antes/después, filas intactas); si
la columna no existe, error en llano sin cambiar nada. «Unir dos
tablas» ya no añade todas las columnas sin elección: marcas qué
columnas de la otra tabla se añaden a la principal; una marcada con
el mismo nombre que una de la principal sale con sufijo («nombre
(2)») anunciado en la propia casilla, y la columna comparada por
igualdad no se duplica porque ya está representada por la de la
principal. Las uniones guardadas antes de poder elegir siguen
añadiendo todas como hasta ahora (vienen marcadas al editarlas), sin
romper proyectos existentes. «Volcar en otra tabla» no cambia el
formato de ninguna tabla: vuelca las filas de
origen en el formato de destino, que manda con sus columnas y tipos,
descartando las columnas de origen no especificadas y sin asignar
nada solo por llamarse igual; lo que no encaja en el tipo de destino
va apartado y no pasa, con el aviso pequeño Deshacer/Omitir al
conectar a Salida o ejecutar y sin rastro tras Omitir o cerrarse.


Lienzo: selección y franja sin hueco (0.10.52, puntos 2, 4, 6, 7 y 9
del testeo 3): la franja Proyecto/Etapa ya no se despega de la barra
«Sin avisos» al poner la letra mínima y alejarse (altura real medida
y recolocada al momento, en claro, oscuro y móvil). «Editar paso» se
cierra clicando fuera del cuadro, avisando si hay cambios sin
guardar. El primer clic en un nodo solo lo selecciona y, ya
seleccionado, un clic abre su edición o el vistazo de sus datos;
doble clic y teclado como estaban y arrastrar no abre. Las fuentes
de entrada no tienen «Editar» en el botón derecho, solo «Ver
datos». Ctrl+arrastrar en el lienzo en blanco selecciona varios
nodos con un marco para eliminarlos a la vez, con cuentas en llano,
confirmación y Ctrl+Z para deshacer, sin romper el arrastre de la
vista; Ctrl+clic, Ctrl+Espacio y Suprimir hacen lo mismo sin marco.

Proyectos arriba del todo (0.10.51, punto 1 del testeo 3): con al
menos un proyecto, la pestaña 1 · Proyectos abre con «Tu trabajo de
este mes» —visualización y elección de proyectos lo primero que se
ve— y los caminos por tarea, las 20 plantillas, soltar un archivo y
crear en blanco, ejemplo o importar quedan debajo, separados por una
línea, para empezar algo nuevo. Sin proyectos, la entrada «¿Qué
quieres resolver hoy?» queda tal cual, y la app sigue arrancando
vacía. El orden es del DOM (tabulación y lector de pantalla coinciden
con lo visual), los encabezados acompañan (h1/h2/h3 según el orden),
solo se reordena cuando el estado cambia para no perder el foco al
buscar, y no hay redirección automática. Solo papelera no cuenta:
sin proyecto que elegir, crear sigue primero.

Ajustes y ayuda «A tu manera» y cierre transversal (0.10.50): la
antigua pantalla Herramientas pasa a «Ajustes y ayuda» sin duplicar
pantallas, con apariencia claro/oscuro/automático, letra A−/A+ y
densidad cómoda o compacta persistentes (objetivos siempre de al
menos 44 px). R para análisis en espera en ámbar («El resto funciona
perfecto sin él») con «Instalar R con ayuda» con consentimiento,
huella y firma intactas, o listo con versión y origen reales. Ayuda
bajo demanda: ejemplo con datos ficticios etiquetados, qué significa
cada aviso y atajos de teclado reales, sin párrafos permanentes.
Cierre transversal: oscuro con la misma legibilidad en las cinco
pantallas, móvil en una columna sin desplazamiento horizontal salvo
tablas y lienzos, foco visible, zoom al 200 % sin desplazamiento
horizontal salvo tablas, movimiento reducido y estados con palabras.
NVDA y móvil real siguen pendientes: no se afirma nada sobre ellos.

Pantalla 5 · Informes/dashboard como escaparate y cierre (0.10.49):
«Listo para enseñar» con tarjetas limpias, chip «Añadido por ti»,
fecha y procedencia en llano y lo desactualizado etiquetado con su
fecha, nunca como actual; la edición (título, editar, quitar y demás
formatos) aparece solo tras «Editar» en cada tarjeta. Cada gráfico
lleva su resumen textual junto a la tabla exacta, con valores y
paleta distinguible por trama y etiqueta; comparar con el mes
anterior solo contra la copia fija real de ese mes, concretando la
cifra, sin porcentajes inventados. Modo presentación sin controles
de edición, «Imprimir o guardar foto» y «Descargar para enseñar
(PDF)» con título, fecha y procedencia; la copia fija de hoy queda
como estaba. Cierre con logro y un solo siguiente paso («Ya está.
Hoy: … filas preparadas y … informe listo para enseñar», «Repetir
con el archivo de {mes siguiente}» y «Guardar y cerrar» con guardado
registrado; «Casi está» si una pieza espera a R), sin confeti ni
aviso mensual prometido: no hay mecanismo de aviso y se declara.

Pantalla 1 · Proyectos como entrada (0.10.45): «¿Qué quieres resolver
hoy?» con la promesa de una frase y la confianza visible («Tus datos no
salen de este equipo. Sin cuentas y sin registro.»), tres caminos por
tarea accionables directos (Limpiar el Excel de cada mes, Juntar dos
archivos y Un gráfico para enseñar) que crean el proyecto desde la
plantilla más cercana con pasos visibles y huecos, sin redirección; las
20 plantillas por sector detrás, con tarjetas escaneables (problema,
Obtienes, Necesitas y detalle desplegable); zona para soltar un archivo
y empezar por ver qué trae; crear en blanco, ejemplo etiquetado con
datos ficticios e importar como puertas claras; y «Tu trabajo de este
mes» con última ejecución real, lo que falta para repetir («Te falta 1
archivo») y botón «Repetir con archivo nuevo». La app sigue arrancando
vacía, sin datos precargados.

Pantalla 2 · Llegada, Mesa de carga (0.10.46): «Suelta tus archivos
tal cual» con arrastrar y soltar protagonista y botón «Seleccionar
archivo» como alternativa de teclado; formatos con nombre amable y
ⓘ por formato bajo demanda (Excel, CSV, JSON, LibreOffice, Texto,
XML y también YAML, HTML con tablas, comprimidos, Avro, BC3, EIAC,
SEPA, SQLite, ancho fijo y Parquet/Feather/ORC con extra opcional),
sin párrafos permanentes. «Ya cargados» con filas reales y estado en
llano con palabras y símbolo («✓ Sin avisos» o «⚠ N valores no
encajan, míralos en Trabajo», solo el aviso real), original intacto
declarado e historial de cargas como estaba. Otras fuentes (base de
datos, Google Sheets, API/web) separadas con «solo salen datos de
este equipo si tú lo pides aquí» y permiso explícito antes de
cualquier envío fuera; bases de datos declaradas con honestidad
(7 de 10 probadas contra servidor real, sin afirmar Db2, Access ni
SAP ASE). Progreso con datos reales («Te falta 1 archivo: X» o
«✓ Todo cargado») y botón opcional «Ir a 3 · Trabajo», sin
redirección automática. La llegada en bruto no cambia: todas las
filas tal cual, la detección de tipos solo avisa y se corrige en
Trabajo.

Sistema visual único (0.10.44), dirección B «Mesa de trabajo clara»:
azul noche `#0f2233` en cabecera y franja, cian como acción principal,
fondo claro cálido, tarjetas de radio amplio y tema oscuro con la
misma legibilidad (contraste AA verificado en texto secundario y
chips). Confianza visible en cabecera («Guardado a las HH:MM · puedes
cerrar y seguir mañana» con hora real si la app la conoce; si no,
«Guardado en tu equipo»), deshacer visible donde ya existía (barra
pegajosa en Trabajo y aviso de filas), objetivos de al menos 44 px,
foco de teclado siempre visible, estados con palabras, R en espera en
ámbar con salida, respeto a reducir movimiento, sin desplazamiento
horizontal de página al ampliar y jerga traducida («tu conjunto de
pasos», «copia fija de hoy»). Las pantallas se rehacen por entregas:
Proyectos en la 0.10.45, Llegada en la 0.10.46, Trabajo con retoques
(sin rediseñar el lienzo) en la 0.10.47 y Salida con el banco en modo
enfoque en la 0.10.48 (panel plegable, paleta que se recoge, lista de
piezas con teclado, R en espera en ámbar con dos salidas y cierre
sobrio al exportar): letra A−/A+ recordada en el
navegador, lista de pasos alternativa al lienzo para seleccionar,
editar, ejecutar hasta un paso y conectar sin ratón («Conectar desde
aquí» y luego «Conectar aquí»), cuentas reconciliadas bajo el lienzo
solo con ejecución real, edición de paso con campos primero y ayuda ⓘ
bajo demanda, «Quitar paso» separado de las acciones normales y
estados explicados en llano (qué pasa si no ejecutas).

El detalle completo, con lo probado, lo pendiente y las decisiones que
esperan, está en [docs/estado-y-hoja-de-ruta.md](docs/estado-y-hoja-de-ruta.md).
Resumen honesto:

- Lienzo con **54 pasos** de limpieza, uniones y operaciones, incluido
  «Modificar un único valor» (0.10.38), que cambia una sola celda de la
  única fila identificada, y fechas/decimales en todo estilo habitual
  (0.10.39): «12/11» sin año vale el año en curso y los decimales con
  coma y con punto se mezclan en la misma columna. Modificar un único
  valor, si encuentra 0 o más de 1 filas, da error con la cifra y no
  cambia nada; la salida sin renombrar se presenta con el nombre de su
  origen sin extensión («nombre1 / nombre2» en una unión), exportar se
  resume en un desplegable junto a «Ver datos» (Archivo con icono
  y nombre de cada formato, Foto de los datos y Base de datos) y la
  sección «Informes» vive en la etapa Salida como resumen y acceso
  (0.10.40) y justo debajo de las salidas vive el banco de construcción
  de resultados paso a paso (0.10.42): piezas en llano con cables
  centro-lado, «Datos que pasan aquí» con cifras reconciliadas,
  resultado vivo en lo barato, Comparar grupos con R y supuestos,
  código R visible por pieza y componentes propios reutilizables, con
  botón «Enviar a dashboard» en los resultados aptos (0.10.43): solo
  llega a Informes lo que la persona envía, una tarjeta vinculada por
  pieza con procedencia y fecha, sin redirección automática;
  llegada en bruto, ejecución explícita, salida con esquema, foto congelada
  reutilizable como fuente e informes con copia congelada. Filas que no
  pasan: aviso de 10 segundos con Deshacer/Omitir y después sin rastro en
  Salida ni Informes.
- **Bases de datos: 7 de 10 probadas contra servidor real** (lectura y
  escritura, reverificadas el 2026-12-12): PostgreSQL 16, MySQL y MariaDB
  (servidor MariaDB 11.8), Firebird 3.0, SQLite, SQL Server 2022 y Oracle
  XE 21c. Db2 queda para probarlo con Docker y el kit `bd-pruebas/`;
  Access solo en Windows con el controlador del fabricante; SAP ASE no
  tiene servidor gratuito ni descarga sin registro.
- Parquet/Feather/ORC probados con el extra instalado (0.10.16). BC3/EIAC
  y SEPA (pain.001/pain.008/camt.053) probados solo con archivos
  sintéticos; falta la primera carga real.
- R en condiciones (0.10.34) e instalación guiada que instala o dice
  por qué no (0.10.41): detección portable/sistema/registro/carpetas
  habituales con origen y ruta visibles, paquetes solo en versión
  fijada exacta, instalador guiado Windows fijado a R 4.6.2 con huella
  y firma verificadas antes de ejecutar, `/CURRENTUSER` sin
  administrador, progreso visible y error con motivo y siguiente paso;
  en Docker no se ofrece el botón y se explica el camino correcto.
  Dashboard perfecto sin R. La prueba en Windows real queda para el PC
  de Angel.
- Auditoría de seguridad y accesibilidad en 0.10.17. La app escucha solo
  en tu equipo (`127.0.0.1`); exponerla fuera exigiría autenticación,
  decisión aún sin tomar.
- Programación de ejecuciones a su hora (etapa 6) con historial;
  la recarga automática de fuentes no está incluida. Plantillas por sector
  (opción C, 24 en el catálogo, con los perfiles de las
  simulaciones de utilidad real cubiertos) con cabecera fija y Cerrar visible, aviso al
  cerrarlas con clic fuera o Escape y flechas laterales entre etapas;
  la info de un nodo vuelve a donde estaba la persona sin cerrar lo de
  detrás. El lienzo se arrastra desde el vacío, se desplaza solo al
  llevar un nodo al borde y se encuadra con «Volver al centro»; el
  clic en un paso abre su edición («Ver datos» en el clic derecho y
  en la tarjeta) y Salida se arrastra al lienzo como los demás nodos. Caja «Repetir pasos por cada…», calendarios de dominio
  en híbrido por fases (mecanismo genérico editable, sin contenido
  oficial precargado) y recetas/necesidades/organigrama sobre un
  motor común ya están implementados.

## Configuración

Todo se configura por variables de entorno con el prefijo `ETLMASTER_`.
Sin tocar nada, la app escucha solo en tu equipo y guarda los datos en un
archivo SQLite local. Consulta [`.env.example`](.env.example) para la lista
comentada.

| Variable | Por defecto | Qué hace |
| --- | --- | --- |
| `ETLMASTER_HOST` | `127.0.0.1` | Dirección en la que escucha el servidor. En Docker es `0.0.0.0` dentro del contenedor y el puerto se publica solo en `127.0.0.1`. |
| `ETLMASTER_PUERTO` | `8103` | Puerto web de la aplicación. |
| `ETLMASTER_DATABASE_URL` | `sqlite:///etlmaster.db` | Dónde se guardan proyectos, fuentes, flujos e informes. |

Con Docker y PostgreSQL (opcional): el servicio `db` de
`docker-compose.yml` está bajo el perfil `postgres` y no arranca por defecto.
Para usarlo:

```bash
ETLMASTER_DATABASE_URL=postgresql+psycopg://etlmaster:etlmaster@db:5432/etlmaster \
  docker compose --profile postgres up --build
```

La contraseña `etlmaster` es solo un ejemplo para pruebas en local; fuera de
tu equipo, cámbiala y pásala por entorno.

## Documentación

- [Presentación del producto](docs/presentacion.html): página visual
  autocontenida con capturas reales.
- [Guías por tipo de usuario](docs/guias/): administrativa contable,
  autónomo, analista de macroempresa y los sectores de las
  plantillas nuevas, paso a paso en llano.
- [Estado y hoja de ruta](docs/estado-y-hoja-de-ruta.md): qué hay, qué
  está probado, qué falta y qué decisiones esperan.
- [Modelo de datos](docs/modelo-de-datos.md): las tablas internas y cómo se
  relacionan, con un ejemplo.
- [CHANGELOG.md](CHANGELOG.md): qué trae cada versión.
- [CONTRIBUTING.md](CONTRIBUTING.md) y [SECURITY.md](SECURITY.md).

## Licencia

EUPL-1.2 (Licencia Pública de la Unión Europea). Ver [LICENSE](LICENSE).

Autor: Angel Kaifer Guzman.
