# Registro de cambios

Todos los cambios relevantes de ETLMaster se anotan en este archivo.

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/)
y las versiones siguen [versionado semántico](https://semver.org/lang/es/).

## [0.11.214] - 2026-12-19

### Corregido

- Corrección 2 de F8 Grupo 4 tras la re-QA ciega entera de
  0.11.213 (9 cumple, 10 parcial, 1 defecto; sin declarar 0/0/0
  y con NVDA en Windows aún pendiente): el recorrido sigue la
  pantalla (centro de avisos sin salto y piezas del grid fila a
  fila), el foco vuelve visible al terminar o minimizar la guía
  y tras cruzar, la trampa de protección ya no pasa por BODY,
  la barra de guía minimizada va en el flujo con su espacio y
  no tapa contenido ni foco a 320 px ni al 200 %, el aviso «De
  la vez anterior» tampoco tapa el detalle, el chip de avisos
  envuelve entero a 320 px sin cortarse, el HTML congelado dice
  lo mismo que la app en dispersión (1.000 puntos y medias
  exactas en resumen, texto alternativo y tabla) y en el mapa
  según su nivel real, en la pieza estrecha de 197 px las
  acciones envuelven enteras y el título se lee sin truncar, el
  error de umbral de aviso va en llano sin «se ha recibido
  None», y la declaración de accesibilidad dice la verdad del
  alcance con sus huecos (NVDA y fuente tarde vencida sin
  ejercer).

## [0.11.213] - 2026-12-19

### Corregido

- Corrección 1 de F8 Grupo 4 tras la QA ciega de 0.11.212
  (8 cumple, 11 parcial, 1 defecto; sin declarar 0/0/0 y con
  NVDA en Windows aún pendiente): Enter activa los botones
  igual que Espacio, la pieza estrecha refluye sin cortar
  cifra ni buscador, sin paradas de foco invisibles ni en
  BODY (protección, Exportar, pantalla completa), Propuestas
  atrapa el foco y Escape devuelve al botón, nombres con
  contexto de pieza/propuesta/vista, resúmenes con empates
  completos y dispersión en llano, zoom 200 % y 320 px sin
  avisos tapando contenido ni etapas con scroll encubierto,
  objetivos de 24 px y principales de 44 px, error de rango
  visible/asociado/anunciado una sola vez con foco al error,
  anuncios sin goteo ni duplicados, Proyectos con H1 antes
  que H2 y ejemplos con contexto, y declaración de
  accesibilidad en el producto enlazada desde el Dashboard
  con alcance y huecos escritos.

## [0.11.212] - 2026-12-19

### Corregido

- F8 Grupo 4 (WCAG 2.2 AA recorrida: Dashboard, camino de
  entrada Proyectos→Dashboard y HTML congelado; NVDA en Windows
  queda como destino pendiente, sin declarar 0/0/0): nombres
  accesibles que coinciden con el texto visible y distinguen
  cada pieza («Ver filas detrás de «…»», «Abrir proyecto …»,
  comillas cerradas en «Avisarme cuando…»), regiones con nombre
  para la cabecera del panel y los filtros, tabla exacta con
  título, casillas y radios de 24 px y botones de la guía de
  44 px. Escape cierra menús y filtros de categoría y devuelve
  el foco aunque la guía esté minimizada, y tabular fuera de un
  menú abierto lo cierra sin que el foco quede tapado; la
  ventana «De dónde sale» nace bajo la cabecera fija y la tira
  de categorías del gráfico se recorta a su pieza. Exportar el
  panel de arranque «Resumen» sin guardar ya no falla con «Ese
  panel no existe en este proyecto» (se compone desde la
  definición viva sin persistirlo en silencio), abrir Exportar
  mientras el panel de otro proyecto carga se dice en llano sin
  preparar nada con el panel viejo, y el error de preparación
  recibe el foco. A 320/720 px el chip de alerta, «Avisarme
  cuando…» y los botones del mapa envuelven dentro de su hueco
  sin texto cortado. El HTML congelado lleva las piezas en H2
  tras el H1, la conclusión de cada gráfico como texto y en el
  texto alternativo de su imagen. Entrar a editar con la tecla
  E ya no deja el foco en el título de la guía minimizada.

## [0.11.211] - 2026-12-19

### Corregido

- Corrección 6 F8 Grupo 3 tras re-QA ciega 0.11.210 (16 cumple,
  2 parcial, 0 defecto), sin tocar Programar y sin declarar
  0/0/0: la casa «Qué promete ETLMaster» ya se enlaza desde
  cada aviso de límite en pantalla, no solo se menciona. La
  ventana de exportar (datos con su corte de 100.000 y detalle
  de PDF/imagen/HTML) lleva botón dentro; pulsarlo la cierra
  sin exportar, llega a la casa con el foco en su resumen y al
  volver al mismo panel «Exportar» conserva formato y título.
  Los rechazos de la pieza 61 y el panel 21, los del servidor
  que mencionan la casa, el histórico sin guardar y el anuncio
  de foto retirada también la enlazan en el propio aviso. Y
  una foto manual antigua ya no se etiqueta «foto manual, de
  hoy» junto a su fecha vieja: «de hoy» solo si la foto es de
  hoy por fecha de negocio Europe/Madrid; antigua, «foto
  manual · tomada el …».

## [0.11.210] - 2026-12-19

### Corregido

- Corrección 5 F8 Grupo 3 tras re-QA ciega 0.11.209 (17 cumple,
  1 parcial, 0 defecto), sin tocar Programar y sin declarar
  0/0/0: el panel de 60 piezas sobre 100.000 filas ya no queda
  en esqueleto al abrirlo desde su pestaña. El armazón sin
  cifras marca calculando las piezas de todos los paneles y
  solo se pedían las del panel activo al abrir; al cambiar de
  panel nadie pedía las cifras del nuevo y la espera no tenía
  petición, ni aviso de espera larga, ni aterrizaje. Ahora todo
  panel que se pinta calculando pide sus cifras (con guardia
  por panel para no duplicar la carga), el umbral
  anti-parpadeo de 400 ms también corre al cambiar de panel, y
  el esqueleto solo dice «El resto del panel ya está listo»
  cuando es verdad; si quedan piezas calculando dice «Cada
  pieza aparecerá en su hueco en cuanto esté calculada».

## [0.11.209] - 2026-12-19

### Corregido

- Corrección 4 F8 Grupo 3 tras re-QA ciega 0.11.208 (14 cumple,
  2 parcial, 2 defecto), sin tocar Programar y sin declarar
  0/0/0: «Agregar antes de pintar» con 1.000.001 filas aterriza
  en todas las piezas con el total conservado (5.500.001 € en la
  siembra) porque la salida se recorre en flujo una sola vez por
  resultado guardado y el agregado se comparte entre piezas,
  detalle y recargas, en vez de recorrer el millón por pieza sin
  llegar nunca; al volver dentro del límite (200.000 exactas) la
  elección hecha en la banda de límite caduca y las cifras
  enteras se restauran sin chip de volumen ni muestra atrapada,
  y la muestra elegida desde el aviso de espera larga dentro del
  límite sigue puesta declarada como espera, con banda y «Volver
  a las cifras enteras» para deshacerla en pantalla.

## [0.11.208] - 2026-12-19

### Corregido

- Corrección 3 F8 Grupo 3 tras re-QA ciega 0.11.207 (15 cumple,
  3 parcial, 0 defecto), sin tocar Programar y sin declarar
  0/0/0: el mapa con muestra declarada titula «(en la muestra)»
  también al cambiar de nivel y declara dentro de la pieza que
  sus cifras son de la muestra de 1.000 de las reales, no el
  total; el detalle separa la página que se enseña (100) de la
  muestra declarada (1.000) y de las filas reales en resumen,
  total visible y «Ver … filas de la muestra declarada»; la
  retirada de la foto histórica de más de 13 meses se anuncia
  concreta al abrir el Dashboard (y al ejecutar o actualizar) y
  se repite en el histórico con su fecha, en vez de purgarse en
  silencio antes de listar; con agregar elegido, la cabecera y
  la pieza alertas dicen «Volumen grande: agregado antes de
  pintar» como la banda, no «muestra declarada».

## [0.11.207] - 2026-12-19

### Corregido

- Corrección 2 F8 Grupo 3 tras re-QA ciega 0.11.206 (13 cumple,
  4 parcial, 1 defecto), sin tocar Programar y sin declarar
  0/0/0: la foto histórica que cumple exactamente 13 meses de
  calendario se conserva todo ese día y se retira desde el
  siguiente (la retención se mide por fecha de negocio, no por
  la hora); al agregar antes de pintar, los valores distintos de
  la columna que no forma grupo cuentan los grupos del recorte
  (48 en Todo) y su etiqueta lo dice, en vez de 0; con muestra
  guardada el título visible dice «en la muestra» y ninguna cifra
  se titula como total; la pieza 61 y el panel 21 se rechazan en
  llano al pedirlos en sesión (añadir, duplicar, propuesta y
  panel en blanco), no solo al guardar.

## [0.11.206] - 2026-12-19

### Corregido

- Corrección F8 Grupo 3 tras QA ciega 0.11.205 (8 cumple, 8
  parcial, 2 defecto), sin tocar Programar y sin declarar 0/0/0:
  por encima de 200.000 filas sin elección manda la muestra
  guardada declarada de 1.000 (matriz p.3), con banda desde el
  esqueleto antes del cálculo pesado; seguir con todas solo hasta
  500.000 filas y por encima se dice por qué no es seguro,
  quedando agregar (una pasada en flujo, total conservado) o
  muestra, y la salida grande no se carga entera para mirar el
  panel. Muestra repartida sin sesgo con datos cíclicos, indicador
  de filas contando la muestra y exportación declarando 1.000 de
  N reales con la suma de la muestra, no del recorte. Agregar
  declara distintos y comparación y su detalle no finge cliente.
  Casa enlazada desde el Dashboard sin banda, rechazos 61/21,
  corte de exportación e histórico, con el porqué de cada límite;
  foto caducada de 13 meses dice por qué ya no está; fuera
  bytes/KB y «armazón compuesto» de los avisos; casa y Ayuda dicen
  lo mismo de «6 · Programar».

## [0.11.205] - 2026-12-19

### Añadido

- F8 Grupo 3, límites honestos declarados con salida (visual C,
  D2/D4/D5), sin tocar Programar y sin declarar 0/0/0: casa de los
  límites en Ajustes y ayuda («Qué promete ETLMaster») enlazada
  desde el aviso en contexto y desde el Dashboard, con una sola
  fuente de verdad de números para Ayuda, aviso y archivo
  exportado. Se declara lo medido en G1: salida entera y total
  exacto hasta 200.000 filas prometidas; por encima (200.001 y
  1.000.000 medidos enteros y exactos, fuera de promesa de
  tiempo) aviso con la cifra real y las tres salidas D4
  funcionando y deshacibles: agregar antes de pintar
  (recomendada, suma total conservada), muestra declarada de
  1.000 filas repartidas (ninguna cifra es el total, sin
  comparación contra la muestra) y seguir con todas asumiendo la
  espera. La salida «muestra» entra también en el aviso de espera
  larga de 30 s (G2 p.9). Declarados además: datos exportables
  100.000, 60 piezas por panel, 20 paneles por proyecto,
  histórico 13 meses y dispersión 1.000 puntos, con lo que no se
  promete dicho con la misma claridad.

## [0.11.202] - 2026-12-19

### Añadido

- F8 Grupo 2, pieza lenta en su hueco (visual A, D3), sin tocar
  Programar y sin declarar límites (G3) ni 0/0/0: en la primera
  pintura, si la espera pasa de 400 ms, cada pieza enseña su
  esqueleto con su forma (indicador, gráfico, tabla, alerta) en su
  hueco guardado y texto llano con las filas verdaderas
  («Calculando con 100.000 filas… Puedes seguir usando el resto
  de la aplicación»), sin porcentaje inventado; la forma sale de
  un endpoint barato nuevo (`/dashboard/esqueleto`, definición
  guardada y metadatos, sin calcular ninguna cifra). En recálculo
  se conserva la cifra anterior marcada «Actualizando…» con
  anuncio de filas y «el resto del panel ya está listo», que ahí
  sí es verdad. A los 30 s sin respuesta, aviso en el hueco con
  salida («Seguir esperando» / «Reintentar» en carga; seguir o
  cambiar el filtro en recálculo) sin abortar en silencio; error
  de carga en su hueco con reintentar. Cancelar sigue solo donde
  aborta de verdad (exportación). Cuello de fondo /proteccion
  medido en G1 corregido: el asistente espera al panel pintado en
  vez de competir con la primera pintura, y el servidor lee la
  muestra de candidatas como muestra (páginas acotadas y nombres
  desde metadatos, sin cargar las 100.000 filas): con 100.000
  filas, /proteccion pasa de 1,83 s a 0,05 s en la VM y el
  esqueleto responde en 0,02 s. La candidata por forma de F7 se
  sigue proponiendo y ningún valor sale en el payload.

## [0.11.201] - 2026-12-19

### Corregido

- Corrección 2 F8 Grupo 1 tras re-QA ciega 0.11.200
  (9 cumple / 7 parcial / 0 defecto), sin cambiar cifras,
  límites ni el archivo exportado y sin tocar Programar:
  medición completada en navegador de la pintura de 60 piezas
  y de 200.000 filas + 60 piezas (heap de pestaña y repetición
  sin fuga), de la pintura de municipios de Sevilla
  (10.603 € en diciembre, solo su geometría) y de las cifras
  dentro de PDF/PNG (550.000 € leídos y mirados); exportaciones
  optimizadas en su cuello localizado —la foto ya no siembra
  valores personales recorriendo 100.000 filas sin columnas que
  sembrar, tapar personales memoiza por valor distinto, el CSV
  no reconstruye su cadena de despojo por celda—: con 100.000
  filas CSV 6,40→1,85 s, Excel 12,33→8,91 s (el resto es
  openpyxl escribiendo), PDF 1,02→0,38 s, PNG 1,16→0,70 s y
  HTML 1,03→0,37 s. Quedan con su destino el límite por encima
  de 200.000 (G2/G3) y la pasada en el Windows de Angel
  (promesa D2 sin cerrar); no se declara 0/0/0.

## [0.11.200] - 2026-12-19

### Corregido

- Corrección/optimización F8 Grupo 1 tras QA ciega 0.11.199
  (7 cumple / 9 parcial / 0 defecto), sin cambiar cifras ni
  límites y sin tocar Programar: el detalle buscar/ordenar deja
  de ser cuadrático (conjunto de con-valor creado por fila) y de
  re-normalizar texto por celda; filas y perfil de una salida se
  reutilizan entre peticiones solo con la misma huella del
  resultado guardado (caché acotada a 4 salidas y 250.000 filas,
  lo volátil de frescura se refresca siempre); piezas idénticas
  comparten cálculo dentro de la petición con copia por pieza;
  los avisos de salud ya no reparsean como número las columnas
  sin extremos. Medido antes/después con 100.000 filas en la VM:
  detalle 12,38→0,18 s, interacción 1,27–1,56→0,06–0,28 s,
  dashboard caliente 1,70→0,23 s y panel de 60 piezas
  13,35→0,27 s, con las mismas cifras y tamaños de respuesta.
  Quedan declarados para su grupo el límite real por encima de
  200.000 (G3), la pintura de 60 piezas y municipios en
  navegador y la pasada en el Windows de Angel (promesa D2 sin
  cerrar); no se declara 0/0/0.

## [0.11.199] - 2026-12-19

### Añadido

- F8 Grupo 1, medición honesta: siembra determinista de
  1.000 a 1.000.000 de filas con cuentas a mano y banco de
  medición repetible fuera del producto
  (`tests/f8_siembra_medicion.py`), que mide en la app real
  dashboard frío y caliente, recálculo, filtro, cruce,
  comparación, detalle, paneles de 10/30/60 piezas, mapa,
  exportaciones CSV/Excel/PDF/PNG/HTML, tamaños que viajan y
  memoria, juzgando los presupuestos D1 con su cifra y
  localizando cada incumplimiento por tramo. Sin optimizar,
  sin cambiar límites ni cifras y sin tocar Programar.

## [0.11.198] - 2026-12-19

### Corregido

- Corrección F7 Grupo 6 tras QA ciega 0.11.197 (10 cumple,
  6 parcial, 2 defecto): el paso Datos personales propone
  también las candidatas por nombre sospechoso o forma de los
  valores (teléfonos con nombre raro, documento) y el falso
  positivo de negocio a desmarcar, sin enseñar valores y sin
  decir «ninguna sin confirmar» omitiéndolas; repetir el
  asistente y saltarlo ya no degrada lo revisado ni deja
  «sin revisar» lo ya confirmado, y probar o descargar la
  copia actualiza la tarjeta Protección; la frase de copia
  ya no se rompe y se declara la copia a mano que falta
  aunque haya automática; Acceso dice intentos fallidos con
  fecha y Llaves/Acceso su fecha de estado, la tarjeta de
  copia en servidor se titula «Copia de seguridad», sin
  códigos internos en las tarjetas y con el foco devuelto a
  un control al cerrar con Escape la primera vez. Sin
  migración y sin tocar Programar.

## [0.11.197] - 2026-12-19

### Añadido

- Dashboard F7 Grupo 6, asistente de protección B + tarjetas
  de Ajustes A (matriz 18, D9 A): «Proteger tu panel, paso a
  paso» salta la primera vez que se abre el Dashboard de cada
  proyecto, una sola vez por proyecto y cuenta, saltable paso
  a paso y entero sin castigo (saltar no confirma nada y queda
  declarado qué quedó sin revisar), repetible desde Ajustes
  con «Revisar la protección» y corto cuando no hay personales
  ni llaves. Paso Acceso con la verdad del modo, paso Datos
  personales que propone y confirma las marcas sin enseñar
  valores, y paso Copia que deja la primera copia hecha y
  fechada o declara «sin copia todavía». En Ajustes y ayuda,
  tarjetas de estado Protección, Acceso, Llaves de fuentes,
  Copia de seguridad y Registro con el estado real de G1–G5,
  fechas verdaderas, pendientes en llano con siguiente paso,
  ayuda junto a cada tarjeta y acciones sin callejones, sin
  decir «protegido» a secas si algo falta. Migración 0023
  compatible. Sin tocar Programar.

## [0.11.196] - 2026-12-18

### Corregido

- Dashboard F7 Grupo 5, corrección 2 tras re-QA ciega 0.11.195
  (19 cumple + 1 parcial P18): el motivo del fallo de la copia
  automática por disco lleno ya no sale crudo en inglés
  («database or disk is full» de la API de copia de SQLite, que no
  es un error del sistema operativo): se traduce a llano («no
  queda espacio en el disco; libera espacio y vuelve a
  intentarlo.») en la tarjeta y en el registro, igual que solo
  lectura, sin permiso o carpeta no usable, con su punto final
  antes de «La última buena sigue siendo la de arriba». Un motivo
  guardado por la versión anterior se sanea al leer, y la copia
  manual, probar y restaurar registran sus fallos con la misma
  pieza en llano. Sin tocar Programar.

## [0.11.195] - 2026-12-18

### Corregido

- Dashboard F7 Grupo 5, corrección tras QA ciega 0.11.194
  (18 cumple + 2 parcial P11/P18): restaurar valida el contenido
  declarado del manifiesto igual que probar, en local y en cuenta,
  con una sola pieza compartida y antes de tocar nada vivo (una
  copia que declara 99 proyectos y abre con 1 se rechaza en llano
  también al restaurar); el fallo de la copia automática se
  declara en la tarjeta con motivo llano (solo lectura, sin
  permiso, disco lleno o carpeta no usable, sin errno ni rutas)
  aunque la carpeta de copias no deje apuntar el estado, sin
  repetir el mismo hecho en el registro en cada apertura y sin
  marcar como hecha una copia que no se escribió. Sin tocar
  Programar.

## [0.11.194] - 2026-12-18

### Añadido

- Dashboard F7 Grupo 5, copias y restauración real (matriz 20,
  D7/D8/D10): copia también en local sin cuentas con el mismo
  formato y validaciones que la de cuenta (manifiesto con
  contenido y huellas, sin llaves, aviso llano sin cifrar al
  descargar), copia automática perezosa al abrir si la última
  supera 24 horas con retención de 7 + una por semana hasta 4,
  permisos 0600/0700 donde el sistema los respeta y declaración
  en Windows, fechas verdaderas de última copia y última
  restauración probada en Ajustes, probar la restauración sin
  tocar lo vivo contrastando las cuentas declaradas, restaurar
  validando entero antes de tocar nada con confirmación que
  enseña fecha y contenido, y fallo de copia declarado sin
  fingir. El archivo `.etlmaster` lleva los paneles del
  Dashboard y las marcas de personales (versión 6 solo cuando
  viajan), sin historia ni resultados; importar crea proyecto
  nuevo, no ejecuta nada y queda registrado con qué traía. Sin
  tocar Programar.

## [0.11.193] - 2026-12-18

### Corregido

- Dashboard F7 Grupo 4, corrección tras QA ciega 0.11.192
  (11 cumple + 5 parcial P2/P3/P5/P7/P15): Oracle y Firebird
  refuerzan la lectura con transacción de solo lectura; probar
  el destino SQLite ya no crea el archivo vacío antes de la
  confirmación expresa; la redacción de secretos del registro
  tapa `Authorization: Bearer`, `token=`, `clave_api=` y
  `PWD={a}b}`; Access declara que puede llevar contraseña y la
  ofrece teclear en Llegada, Salida, copia y «Actualizar
  ahora» (vacía vale si no lleva), pedida en el momento y no
  guardada; actualizar que falla y conectar una dirección web
  dejan hecho en el registro sin llave, y el registro de
  SQLite ya no afirma una contraseña que no se pidió. Sin
  tocar Programar.

## [0.11.192] - 2026-12-18

### Añadido

- Dashboard F7 Grupo 4, llaves de fuentes de solo lectura
  (matriz 16, D5): traer datos de una base de datos solo lee,
  con la conexión en solo lectura donde el motor lo permite
  (PostgreSQL, MySQL/MariaDB, SQLite sin crear el archivo y
  Access) y declarado donde no (SQL Server, Oracle, Firebird,
  Db2 y SAP ASE, estos dos últimos sin guía verificada). Guía
  llana del usuario que solo mira por motor, estado de llaves
  en Ajustes sin enseñar ninguna llave, y registro de conectar,
  actualizar desde BD y desconectar Google sin credenciales.
  La contraseña de BD se pide en el momento y no se guarda, ni
  cifrada; escribir en BD es otra acción separada con
  confirmación expresa de tabla, crear o actualizar y filas, y
  su contraseña pedida otra vez. Sin tocar Programar.

## [0.11.191] - 2026-12-18

### Corregido

- Dashboard F7 Grupo 3, corrección 2 tras QA final ciega
  0.11.190 (17 cumple + 1 defecto P3): la franja de contexto
  del Dashboard ya no tapa el formulario de acceso cuando la
  sesión caduca estando en el Dashboard. La pantalla de acceso
  sube por encima de todas las capas del trabajo (contexto,
  guía de primera visita, desplegables, inspector y pieza en
  vista ampliada) sin bajar ninguna, y al aparecer cierra los
  diálogos modales abiertos, que viven en la capa superior del
  navegador y también la taparían. Al entrar de nuevo con la
  misma cuenta se sigue en el proyecto y el panel donde se
  estaba, con lo no guardado declarado sin guardar. Sin
  migración, sin tocar sesión ni Programar.

## [0.11.190] - 2026-12-18

### Corregido

- Dashboard F7 Grupo 3, corrección tras QA ciega 0.11.189
  (17 cumple + 1 parcial P13): la ayuda dentro de la app ya
  dice la verdad por modo. Las tarjetas genéricas de Ajustes
  («Qué es ETLMaster», «Qué viene después», subtítulo y aviso
  de guardado) salen de una sola fuente según el modo que
  declara el servidor: en servidor, todo queda en el servidor
  dentro de tu cuenta — no necesariamente en tu equipo — y
  cada cuenta ve solo lo suyo; en red local, todo queda en el
  equipo donde está abierto ETLMaster y viaja sin cifrar por
  tu wifi; en local, los textos de hoy intactos. Vecinos con
  la misma falsedad corregidos: la tarjeta de red local en
  servidor ya no dice «solo este equipo puede abrir» ni enseña
  el camino `.env`/`iniciar.bat` (manda tu cuenta, sin código),
  R y Parquet declaran dónde viven y en servidor no se ofrece
  descargar/instalar R en tu equipo (banda del Dashboard,
  cabecera, descubrimiento y tarjeta: si falta R en el
  servidor, lo instala allí quien administra), la promesa de
  entrada y la franja dicen lo mismo en red local, y el
  mensaje de cierre de Informes ya no dice «en tu equipo» en
  servidor. Sin migración, sin tocar permisos ni Programar.

## [0.11.189] - 2026-12-18

### Añadido

- Dashboard F7 Grupo 3, acceso y sesión honestos (matriz 18, D2/D3/D4):
  en servidor la sesión se cierra en el servidor a los 30 minutos sin
  uso (solo el uso real de la interfaz renueva, no las peticiones de
  fondo), con aviso en el flujo 2 minutos antes y «seguir dentro» sin
  recargar ni perder el trabajo; la expiración absoluta de 24 horas
  sigue cerrando aunque haya uso. Si caduca a mitad de una tarea, la
  pantalla de acceso aparece sobre la misma página y al entrar con la
  misma cuenta se sigue en el proyecto y el panel donde se estaba,
  declarando que lo no guardado sigue sin guardar. El registro
  público solo permite crear la primera cuenta, que administra;
  después se cierra salvo apertura expresa
  (`ETLMASTER_REGISTRO_ABIERTO=1`) y la pantalla lo dice en llano.
  Sin correo de recuperación: la pantalla de acceso lo declara y
  administración restablece desde el panel (botón nuevo) o la CLI
  local, cerrando las sesiones de esa cuenta y quedando registrado.
  Declaración de modos en la propia app (este equipo sin cuentas /
  red local solo tu wifi de casa sin cifrar / servidor con cuenta y
  si llega cifrado), sin fingir HTTPS fuera de casa: `SECURITY.md` y
  la guía del modo servidor dicen la verdad completa con el camino
  de proxy HTTPS paso a paso. Intentos repetidos con la espera
  declarada. El local sin cuentas de Carmen queda intacto. Migración
  de `cuentas.db` sin echar a nadie: el plazo sin uso de las sesiones
  vivas empieza al actualizar. Sin tocar Programar.

## [0.11.188] - 2026-12-18

### Corregido

- Dashboard F7 Grupo 2, corrección 4 tras re-QA ciega 0.11.187
  (16 cumple + 2 parcial P11/P15): la ejecución del historial
  del proyecto lleva ahora su «quién», heredado de su actividad
  gemela firmada consumida una a una sin repetirla (sin firma,
  «sin registrar quién»), y la interfaz lo pinta como en cargas
  y actividad. Un hecho del registro con el detalle corrupto
  (JSON roto, lista, escalar o vacío) ya no pasa en silencio
  como hecho normal: se enseña como aviso en su hueco con su
  fecha, sin enseñar su texto crudo, en la base de la cuenta y
  en el registro central, y el resto de la lista se lee entero.
  Sin migración y sin tocar Programar.

## [0.11.187] - 2026-12-18

### Corregido

- Dashboard F7 Grupo 2, corrección 3 tras re-QA ciega 0.11.186
  (15 cumple + 2 parcial P13/P17 + 1 defecto P10): el registro de
  administración ya no lista el registro central entero; quien
  administra ve lo suyo y, de las demás cuentas, solo accesos
  (entrada, salida y fallo) y administración de cuentas (crear
  por administración, rol, activa, cuota, borrado y
  restablecimiento), mientras copia, probar, restaurar y cambio
  de contraseña ajenos quedan solo en el registro de su dueña.
  La frase de retención de la vista fusionada de la cuenta se
  compone con el desde real (el más antiguo de propio y central)
  y los podados totales de la mirada, fiel a sus campos. Una
  copia con un hecho corrupto del registro dentro ya no se
  rechaza entera: restaura y devuelve el proyecto, con ese hecho
  enseñado como aviso en su hueco; cualquier otro JSON roto de
  la base sigue rechazando la copia. Sin migración y sin tocar
  Programar.

## [0.11.186] - 2026-12-18

### Corregido

- Dashboard F7 Grupo 2, corrección 2 tras re-QA ciega 0.11.185
  (17 cumple + 1 parcial P16): al borrar una cuenta se conserva
  también el hecho `contrasena_restablecida` firmado por quien
  administró (panel o CLI local), como el resto de hechos de
  administración que la nombran; los hechos propios de la cuenta
  borrada se siguen borrando con ella y la administración que
  ella firmó sobre otra cuenta queda en el historial de esa
  otra. La lista de tipos de administración que sobreviven al
  borrado es un conjunto cerrado único en el registro. Sin
  migración y sin tocar Programar.

## [0.11.185] - 2026-12-18

### Corregido

- Dashboard F7 Grupo 2, corrección tras QA ciega 0.11.184
  (12 cumple + 4 parcial + 2 defecto): la restauración cuenta una
  sola vez en el registro de la cuenta (un instante y clave de
  hecho compartida entre registro central y base restaurada,
  también en destino limpio); con actividad y registro llenos la
  exportación ya generada se entrega igual y el fallo de registro
  se declara al listar; la carga sale una sola vez en el historial
  del proyecto, firmada con su «quién». Productores que faltaban,
  camino mínimo real sin adelantar su grupo: probar la
  restauración sin tocar lo vivo (servidor y local, misma
  validación que restaurar, temporal borrado) y copia local
  descargable «este equipo» con el mismo formato, registrados y
  firmados (G5); administración restablece contraseña por API y
  CLI local sin eco, cerrando sesiones y firmado en la misma
  transacción (G3). Sin migración y sin tocar Programar.

## [0.11.184] - 2026-12-18

### Añadido

- Dashboard F7 Grupo 2, registro con «quién» (canónica Bloque 8,
  D6 A): hechos estructurados con tipo cerrado, fecha UTC guardada
  y Europe/Madrid enseñada, actor de verdad (cuenta de la sesión
  en servidor, «este equipo» en local, «administración local» en
  la CLI) y resultado, para entrar/salir/fallo de acceso,
  exportar/compartir, aviso visto/pospuesto (adoptando el
  registro F6 sin duplicar), copia hecha/descargada/restaurada,
  cambio de contraseña, administración de cuentas y marca de
  personales. Sin valores personales, sin secretos y sin IP;
  retención de 12 meses con poda declarada sin tocar la actividad
  ni el histórico de avisos F6; cada cuenta ve lo suyo y
  administración ve accesos y administración de todas; la
  actividad del proyecto va firmada y lo anterior se enseña «sin
  registrar quién». Migración 0022, lectura acotada declarada y
  sin tocar Programar. Probar la restauración y restablecer
  contraseña quedan para G5/G3, con su tipo de hecho preparado.

## [0.11.183] - 2026-12-18

### Corregido

- Dashboard F7 Grupo 1, corrección tras QA ciega 0.11.182
  (13 cumple + 4 parcial + 1 defecto, sin declarar cierre):
  P5 la declaración de enseñada por marca es fiel a la
  detección («parecía personal» solo si lo parecía) y nombra
  cada variante tapada; P6 preparar la exportación respeta el
  «incluir personales» ya pedido y declara las incluidas como
  la foto que se descargará, sin entregar valores en lo
  preparado; P9 marcar «Teléfono contacto» guarda el nombre
  confirmado y tapa y nombra también «TELEFONO-CONTACTO»;
  P11 la marca seguida al renombre ya no se declara a la vez
  «sin columna» con un aviso contradictorio, y foto y listado
  dicen la misma verdad; P12 un teléfono o correo incrustado
  en texto libre se tapa siempre al exportar y compartir sin
  inclusión, aunque esa columna no esté marcada, salvo los
  valores declarados enseñables. Sin migración, sin pantalla
  nueva y sin tocar Programar.

## [0.11.182] - 2026-12-18

### Añadido

- Dashboard F7 Grupo 1, marca persistente de personales (D1 A):
  por proyecto y nombre de columna normalizado, estado personal
  o se puede enseñar, origen y fecha; sin marca manda la
  detección F5 y con marca manda la marca en los dos sentidos
  en la foto de exportación (PDF, PNG, HTML, CSV y Excel), la
  frase de aviso F6 y el viaje en copia y archivo .etlmaster
  (versión 6 solo si viajan marcas). Desmarcar un falso
  positivo exige confirmación expresa, renombrar en el lienzo
  no destapa en silencio, marca corrupta tapa y se declara,
  límite de 200 marcas por proyecto. Migración 0021, sin
  pantalla nueva (el asistente es el Grupo 6) y sin tocar
  Programar.

## [0.11.181] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 6, corrección tras QA ciega 0.11.180
  (16 cumple + 1 parcial + 1 defecto, sin declarar cierre): P8
  la purga de retención de 13 meses llega también a las líneas
  de aviso de la actividad del proyecto —incluidas las
  huérfanas cuyo evento ya se purgó— con su cuenta declarada,
  sin tocar lo abierto ni la actividad ajena a los avisos; P13
  si la escritura de la actividad falla tras guardar el evento,
  el evento recién guardado se retira antes de avisar en llano,
  para que el histórico no afirme un hecho que no ocurrió ni se
  duplique al reintentar, y borrar regla, deshacer el borrado y
  marcar visto el resumen tampoco se dan por hechos si su
  registro no se pudo guardar. Sin migración y sin tocar
  Programar.

## [0.11.180] - 2026-12-18

### Añadido

- Dashboard F6 Grupo 6, registro, histórico y retención
  (desarrollo, pendiente de QA ciega contra la matriz de 18
  puntos, sin declarar cierre): un evento por hecho (crear,
  ajustar con umbral antes y después, pausar, reactivar, borrar
  y deshacer regla; episodio abierto, resuelto, visto y
  pospuesto con su fecha; resumen compuesto y visto; silencio)
  con fecha real, quién sin inventar personas («en este equipo»
  en local, la cuenta dueña en servidor) y línea en la
  actividad del proyecto sin valores personales. Histórico
  consultable desde el centro con filtros abiertos, resueltos
  y de fuente, frase y cifra de entonces que ajustar hoy no
  reescribe, resúmenes releídos tal como se compusieron,
  retención de 13 meses con purga declarada al listar o
  evaluar (lo abierto, pospuesto o sin poder comprobar no se
  purga nunca), límites declarados, historia de regla borrada
  declarada como tal, copia y exportación del proyecto que
  declaran que los avisos no viajan y registro que falla sin
  fingir la acción. Migración 0020. Sin tocar Programar.

## [0.11.179] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 5, corrección 3 tras QA ciega entera
  0.11.178 (16 cumple + 2 parcial + 0 defecto, sin declarar
  cierre): P4/P17 el nacimiento de la no evaluable huérfana se
  guarda también cuando la salida se borra en el lienzo sin
  ejecutar —al guardar el lienzo y, si aún no constaba, al
  declararla chip/centro por primera vez, antes de componer el
  resumen—, para que cuente como no evaluable en el tramo en
  que nació y el lector no anuncie 0; guardar el lienzo otro
  día o ejecutar después no mueve ese nacimiento ni la repite
  en el tramo siguiente. Tests anti-regresión sin ejecutar ni
  evaluar y capturas miradas claro, oscuro y 320. Sin tocar
  Programar.

## [0.11.178] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 5, corrección 2 tras QA ciega entera
  0.11.177 (12 cumple + 5 parcial + 1 defecto, sin declarar
  cierre): P5 una regla urgente activa cuya salida se borra ya
  no deja el resumen verde diciendo «nada urgente»: cuenta como
  urgente sin comprobar y se dice que no se sabe, también
  cuando es la única regla (P14, sin vacío «no está pasando»
  ni chip tranquilo) y en el lector (P17); P4 esa huérfana
  cuenta como no evaluable en el tramo en que nació; P13 la
  fuente tarde del resumen declara el bloqueo también cuando
  la urgente ciega nació antes del tramo; P8 la fila de la
  regla en el editor lee el silencio del proyecto guardado, no
  el de al crearla. Tests anti-regresión y capturas miradas
  claro, oscuro y 320. Sin tocar Programar.

## [0.11.177] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 5, corrección tras QA ciega 0.11.176
  (15 cumple + 3 parcial + 0 defecto, sin declarar cierre):
  P4 la fuente tarde y los avisos no evaluables solo entran en
  el resumen si nacieron dentro del tramo que el resumen
  declara —los de hoy van al de mañana y los ya resumidos y
  vistos no se repiten cada día— y un aviso menor que abre y
  se resuelve dentro del tramo cuenta como nuevo y como
  resuelto; P5 con una regla urgente sin poder comprobarse la
  tarjeta ya no dice «nada urgente», dice que no se sabe;
  P17 el lector anuncia también los menores pendientes del
  resumen anterior y los avisos que no se han podido
  comprobar, con su cuenta. Tests anti-regresión y capturas
  miradas claro, oscuro y 320. Sin tocar Programar.

## [0.11.176] - 2026-12-18

### Añadido

- Dashboard F6 Grupo 5, resumen diario y silencio (D8 A): lo
  menor se agrupa en el resumen del día en vez de gotear al aviso
  de la barra y el silencio del proyecto (22:00-08:00 de partida,
  configurable o sin silencio desde el centro y el editor, misma
  verdad) ordena qué sube al chip, salvo lo urgente y lo empeorado
  de forma declarada, que siempre se ven. El resumen se compone al
  primer acceso del día en Europe/Madrid hablando de los días
  completos desde el resumen anterior, con su fecha real declarada
  y sin fingir envío con la app cerrada; uno por proyecto y día,
  cuadrado con los episodios (menores nuevos, pendientes del
  anterior sin ver, fuente tarde conocida con su bloqueo de
  urgentes declarado, resueltos, no evaluables y urgentes aparte),
  tarjeta verde honesta cuando nada urgente y sin resumen fingido
  sin reglas activas. Marcarlo visto lo quita del chip sin reavisar
  y ningún aviso se pierde del centro, que enseña todo también en
  hora de silencio. Migración 0019. Sin tocar Programar.

## [0.11.175] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 4, corrección 3 tras QA ciega 0.11.174
  (17 cumple + 2 parcial + 1 defecto, sin declarar cierre):
  P3 «Ver en el panel» retira y declara en la banda todo filtro
  previo que no sea del recorte de la regla (rango, categoría de
  otra columna, periodo si el aviso es total, cruce, comparación
  y periodo exacto anterior), para que la cifra vista cuadre con
  la tarjeta y deshacer devuelva la vista anterior tal cual;
  P14 «Deshacer borrado» vive en el pie del centro, junto a la
  caja de resultado que lo promete, y el foco lo trae a la vista
  al borrar desde «Avisos que vigilas»; P17 la respuesta de
  ver-en-panel ya no lleva el valor personal exacto (recorte
  enmascarado como en el centro): en el panel solo queda la
  referencia al episodio y el servidor resuelve el recorte
  personal por dentro al recalcular, bajar al detalle y cargar,
  sin enseñarlo ni guardarlo. Sin tocar Programar.

## [0.11.174] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 4, corrección 2 tras QA ciega 0.11.173
  (16 cumple + 3 parcial + 1 defecto, sin declarar cierre):
  P3 «Ver en el panel» de una regla sin panel de origen reaplica
  el recorte en los datos y la cifra vista cuadra con la tarjeta
  (el filtro de categoría ya existente se degradaba a aviso al
  reaplicar y el panel prometía un recorte que no recortaba;
  también «el resto» y el filtro de rango recién creado recortan
  de verdad); P10 sin cifras alertables el centro declara qué
  falta (un indicador) y dónde se añade, sin botón que finge;
  P14 el botón de deshacer el borrado solo se ofrece en el
  proyecto donde se borró y pedirlo desde otro no lo consume;
  P19 a 320 px la caja de resultado del centro ya no se
  superpone al texto. Sin tocar Programar.

## [0.11.173] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 4, corrección tras QA ciega 0.11.172
  (13 cumple + 7 parcial + 0 defecto, sin declarar cierre):
  P2 las tarjetas menores se ordenan por «desde cuándo» pasa y
  no por cuándo se creó la regla; P5 el aviso pospuesto que
  empeora de forma declarada reaparece en la barra antes de
  vencer, como el visto; P7/P20 con la fuente tarde cuenta solo
  la tarjeta de la fuente (con su última llegada y cadencia) y
  la de cifra queda declarada no comprobable con datos viejos,
  sin contar ni negar la cadencia ya declarada; P12 la regla que
  ya no se puede vigilar no sigue contando con la comprobación
  vieja y su fila dice la última comprobación; P13 el chip se
  actualiza y anuncia un aviso nuevo con el panel abierto, sin
  mover el foco ni tapar controles; P14 deshacer el borrado
  devuelve la regla con sus episodios tal cual estaban (visto o
  pospuesto, «desde cuándo» y cuenta de la barra) y la
  confirmación declara antes que los episodios se borran con
  ella. Sin tocar Programar.

## [0.11.172] - 2026-12-18

### Añadido

- Dashboard F6 Grupo 4, centro de avisos B + chip (visual B
  elegida por Angel): chip en la barra con la cuenta verdadera de
  avisos sin ver («1 aviso: ticket medio», tranquilo sin avisos),
  centro con tarjetas semáforo ordenadas urgente primero y luego
  desde cuándo (qué ha pasado, cuánto vale, umbral, desde cuándo
  y frescura con última comprobación), «Ver en el panel»
  reaplicando el recorte fijo y el periodo del aviso declarados
  en llano con deshacer y sin guardarlo como si lo hubiera puesto
  la persona, «Visto» que no cierra ni reavisa por reevaluar lo
  mismo, «Posponer» hasta mañana 08:00 o una semana con la fecha
  escrita y reaparición al vencer o si empeora de forma declarada,
  ajustar desde el aviso reutilizando el editor A sin duplicar
  episodio ni perder el «desde cuándo», tarjeta de fuente tarde
  enlazando al detalle de fuentes sin contarse dos veces, «Avisos
  que vigilas» con pausar/editar/borrar y deshacer, nuevo aviso
  desde un indicador, estado vacío que enseña y no evaluable
  declarado sin esconderse. Personales fuera de tarjeta, chip y
  payload del centro. Sin resumen/silencio aplicado (G5), sin
  histórico (G6), sin correo y sin tocar Programar.

## [0.11.171] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 3, corrección tras QA ciega 0.11.170
  (13 cumple + 6 parcial + 2 defecto, sin declarar cierre):
  P11/P20 el primer aviso ya se puede crear en el panel de
  arranque sin guardar (el editor declara que al crear se guarda
  primero el panel tal cual se ve y el aviso nace ligado a él;
  cancelar no guarda ni panel ni aviso); P13/P12/P14 la lista de
  avisos de la cifra ya enseña las reglas con recorte personal
  (cruce o filtro), con editar, pausar y borrar desde el editor y
  el valor personal sigue tapado; P15 la duplicada ofrece ir al
  aviso que ya existe también con recorte personal y ya no promete
  una confirmación que no existe; P3 sin jerga visible («cada
  cuánto se mira», «los últimos 24 días ya cerrados», «la cifra»,
  en vez de ventana y umbral en etiqueta, propuesta, previa y
  errores); P21 cambiar a variación ya no arrastra la propuesta
  en euros como porcentaje (la propuesta de variación se declara
  no automática todavía y la cifra la pone la persona; lo escrito
  a mano se conserva). Sin tocar Programar.

## [0.11.170] - 2026-12-18

### Añadido

- Dashboard F6 Grupo 3, editor flotante A «Avisarme cuando…»
  (visual A elegida por Angel; sin centro todavía, que es G4):
  entrada a un gesto desde cada pieza, con declaración honesta
  en la no alertable; frase por piezas con las cuatro familias
  (umbral, variación frente al periodo anterior, fuente que deja
  de actualizar y entidad importante que deja de tener
  actividad) y pendientes de valor declarados; recorte fijo
  declarado antes de guardar (filtros y cruce que recortan la
  cifra, personales tapados); propuesta desde el histórico
  explicada y editable, o su motivo si no hay histórico; vista
  previa «con los datos de hoy» sin guardar ni crear episodio;
  errores junto al campo sin perder lo escrito; dónde avisar
  sin promesas falsas («dentro de ETLMaster al entrar», sin
  correo ni aviso con la app cerrada); urgencia y silencio
  22:00–08:00 salvo urgente recogidos en la regla guardada;
  guardar evalúa al momento y lo dice en el flotante y en la
  pieza; reglas de esta cifra a la vista con editar, pausar,
  reactivar y borrar con confirmación y deshacer inmediato;
  duplicada avisada con ir a ella. Foco y teclado completos,
  claro/oscuro/320. Sin tocar Programar.

## [0.11.169] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 2, corrección tras QA ciega 0.11.168
  (21 cumple + 3 parcial + 0 defecto, sin declarar cierre):
  P5 la declaración del episodio en histéresis ya no reinicia
  el «desde cuándo» en el texto (usa el del episodio abierto,
  igual que el campo, en umbral menor y mayor y en variación);
  P11 sin cadencia declarada ya no se dice «datos al día»: la
  declaración del episodio, el motivo de la comprobación, la
  frescura y la vista previa dicen en llano que no se puede
  saber si la fuente va tarde, sin inventar «tarde»; P18 un
  episodio que nace ya lejos del umbral (o con la ausencia ya
  larga) ya no nace marcado para reavisar sin visto previo: es
  el primer aviso, seguir lejos no marca y la marca nace al
  empeorar ya abierto. Sin tocar Programar.

## [0.11.168] - 2026-12-18

### Añadido

- Dashboard F6 Grupo 2, evaluación sin ruido con episodios
  (matriz de 24 puntos; pendiente de QA ciega del grupo, sin
  declarar 0/0/0): las reglas activas se comprueban en los
  momentos perezosos declarados D3 (al abrir el Dashboard, tras
  ejecutar completo, tras «Actualizar ahora» y al crear, ajustar o
  reactivar; nunca desde Programar ni con la aplicación cerrada)
  con la misma cifra que pinta el panel y el recorte fijo D1. Un
  episodio por problema (D4): abre una vez con su persistencia, se
  actualiza sin reavisar, se resuelve con histéresis del 2 % del
  umbral y reabre enlazado tras resolverse; empeorar un 10 % o más
  queda marcado para reavisar. Variación frente al periodo
  anterior equivalente con cobertura declarada (sin declarar con
  menos de medio periodo). Datos viejos no disparan cifra: con
  cadencia declarada vencida se abre episodio de fuente ámbar y al
  volver los datos se resuelve y la cifra se evalúa en la misma
  pasada. Ausencia por entidad: un episodio por entidad, resuelve
  al volver la actividad, importancia en la última actividad y
  personales fuera de episodios y comprobaciones. Migración 0018
  (episodios y comprobaciones, unicidad de abierto en la base).
  Sin editor (G3) ni centro (G4) todavía; sin tocar Programar.

## [0.11.165] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 1, corrección 3 tras QA entera 0.11.164
  (21 cumple + 3 parcial + 0 defecto, sin declarar cierre):
  P10 la vista previa de variación ya no salta una ventana sin
  cifra contando como seguidos los periodos separados por el
  hueco: el hueco rompe la racha y se declara por su etiqueta, y
  con persistencia 1 no se compara con un periodo más viejo
  llamándolo el anterior; P12 editar una regla pausada ya no la
  reactiva en silencio (sin decir estado se conserva el que
  tenía y el cambio declarado dice si sigue pausada, queda
  pausada o queda reactivada); P18 la regla cuya salida, medida,
  columna de recorte o de entidad ya no existe se lista como
  aviso en su hueco con el motivo en llano, no como sana, y no se
  mira, edita ni pausa/reactiva como si estuviera bien. De paso,
  «semanas seguidas» con su concordancia. Tests anti-regresión
  por parcial y vecinos. Sin tocar Programar. Pendiente de re-QA
  ciega entera; no se declara 0/0/0.

## [0.11.164] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 1, corrección 2 tras QA entera 0.11.163
  (16 cumple + 8 parcial + 0 defecto, sin declarar cierre):
  P2 el recorte personal excluyente («el resto») ya se frasea como
  excluyente en filtro y cruce; P10 la vista previa de variación
  cuenta las variaciones cerradas seguidas que pide la
  persistencia; P13 la misma vigilancia como cruce o con los
  valores en otro orden ya se detecta duplicada; P14 la regla
  huérfana de panel o pieza se declara sin origen y su previa y
  edición siguen mirando su cifra; P16/P24 el error de duplicada
  personal y el título de cifra en la previa ya no filtran el
  valor personal; P18 la regla corrupta por estado guardado no se
  mira ni se revive como si estuviera bien; P22 la ausencia ya no
  cuenta a quien volvió en la ventana en curso y sí cuenta la
  ausencia aunque la serie del recorte termine en la última
  actividad. Tests anti-regresión por parcial y vecinos. Sin tocar
  Programar. Pendiente de re-QA ciega entera; no se declara 0/0/0.

## [0.11.163] - 2026-12-18

### Corregido

- Dashboard F6 Grupo 1, corrección tras QA ciega 0.11.162
  (19 cumple + 5 parcial + 0 defecto, sin declarar cierre):
  P1 el cruce pulsado en el panel ya se guarda como cruce en el
  recorte fijo, se declara en la frase, se calcula con la cifra y
  su valor personal no sale en frase ni respuesta; P8 la
  propuesta sin columna de fecha responde que no hay histórico
  para proponer en vez de un error genérico; P10 la vista previa
  con datos viejos lo dice en su declaración principal antes del
  «saltaría» y el estado ya no dice «actual» con datos viejos;
  P22 la previa de entidad concreta ya no la llama importante sin
  importancia declarada y la redacción va acabada; P24 la frase
  de importante genérica sobre columna personal dice «un cliente
  (dato personal oculto)». Tests anti-regresión por parcial y
  vecinos. Sin tocar Programar. Pendiente de re-QA ciega; no se
  declara 0/0/0.

## [0.11.162] - 2026-12-18

### Añadido

- Dashboard F6 Grupo 1: regla de aviso guardada y frase llana, sin
  evaluar aún (episodios en G2, editor en G3, centro en G4). D1 solo
  fijo: el recorte (salida, receta de cifra, filtros/cruce y ventana)
  queda congelado al crear y mirar el panel de otra forma no lo
  cambia. D2 cuatro familias: umbral absoluto con persistencia,
  variación frente al periodo anterior equivalente, fuente que deja
  de actualizar solo con cadencia declarada y entidad/ausencia (un
  cliente importante que deja de tener actividad, con importancia
  declarada por la persona juzgada en su última ventana con
  actividad y ausencia de periodos cerrados). Propuesta de umbral e
  importancia desde el histórico con cuentas comprobables y vista
  previa «con los datos de hoy: saltaría / no saltaría» calculadas
  con el mismo productor que pinta el panel, sin crear episodio.
  Personales fuera de frase y respuesta; límite de 50 avisos activos
  por proyecto declarado; regla corrupta declarada en su hueco sin
  tumbar el resto. Migración 0017 con bajada. Sin tocar Programar,
  sin correo ni canales externos. Pendiente de QA ciega del grupo
  (matriz de 24 puntos); no se declara 0/0/0.

## [0.11.161] - 2026-12-18

### Corregido

- Dashboard F5, corrección tras QA entera3 0.11.160
  (106 cumple + 4 parcial, sin declarar cierre): G2-6,
  G2-14, G3-6 y G3-15, misma raíz — un panel normal con la
  alerta que genera la propia app «Caída fuerte de importe:
  −98 %» (signo menos tipográfico) no podía exportarse a PDF
  ni a PNG: la fuente de esos documentos no puede escribir
  ese signo y el mensaje pedía cambiarlo en la pieza, algo
  que el usuario no tecleó ni puede editar. Ahora lo que
  genera la app se dice en llano en el borde de exportación
  PDF/PNG (la cifra se lee «-98 %»; también los iconos de
  estado ✕/○/■ de la procedencia y las flechas ↑/↓), sin
  tocar la pantalla, la foto, el HTML ni el CSV/Excel, donde
  el signo viaja intacto. El emoji o el chino que siembra el
  usuario sigue rechazándose en llano igual que antes. Sin
  tocar Programar. Pendiente de re-QA de parciales y vecinos
  y de QA entera 4; no se declara 0/0/0.

## [0.11.160] - 2026-12-18

### Corregido

- Dashboard F5, corrección tras QA entera2 0.11.159
  (108 cumple + 2 parcial, sin declarar cierre): G3-16 y
  G4-6, misma raíz — en la captura del gráfico en claro del
  PNG y del HTML las etiquetas del eje salían largas,
  rotadas y recortadas en el borde (primera «semana del
  09/02» y la marca superior), aunque la leyenda exacta del
  servidor debajo llevaba todas las cifras. La captura
  clonaba la opción con JSON y perdía las etiquetas cortas
  de pantalla («09/02»), el reparto de etiquetas de la
  tendencia y el formato €/% de los ejes y las barras, y el
  margen de documento nunca se aplicaba porque la opción
  devuelve el grid como array. Ahora el clon conserva las
  funciones, el margen se aplica de verdad según la
  orientación del gráfico, solo rota la categoría horizontal
  sin nombre envuelto, los nombres envueltos no se pisan a
  letra de documento y el nombre del eje va centrado sin
  cortarse. La leyenda exacta no cambia. Sin tocar
  Programar. Pendiente de re-QA de parciales y vecinos y de
  QA final entera; no se declara 0/0/0.

## [0.11.159] - 2026-12-18

### Corregido

- Dashboard F5, corrección tras QA entera 0.11.158
  (107 cumple + 3 parcial, sin declarar cierre): P-A, una ruta
  del equipo escrita en texto libre salía entera en las filas
  del detalle completo CSV/Excel, aunque la foto, el PDF, el
  PNG y el HTML la omitían; ahora sale omitida como «[ruta del
  equipo omitida]» también en CSV/Excel —también con
  personales incluidos— y la declaración del archivo lo dice,
  mientras la URL de una celda sigue como dato inerte. P-B,
  el nombre de archivo compartido con acentos, «·» o el
  marcador de personal oculto caía en la descarga de la
  ventana a «download» sin extensión en Chromium; ahora el
  nombre sale ASCII seguro (sin acentos ni símbolos
  especiales, «·» como guion y el marcador como «(dato
  personal oculto)») por el mismo camino para nombre
  previsto, nombre real descargado, cabecera y registro, y
  la ventana declara que el previsto es exactamente el
  nombre real. El documento por dentro no cambia. Sin tocar
  Programar. Pendiente de re-QA de parciales y vecinos y de
  QA final entera; no se declara 0/0/0.

## [0.11.158] - 2026-12-18

### Corregido

- Dashboard F5 Grupo 6, corrección 3 tras QA final2 0.11.157
  (16 cumple + 2 parcial, sin declarar cierre): en el PNG sin
  inclusión la línea de cabecera «Proyecto · Panel · Exportado
  el…» se salía por la derecha con los marcadores de personal
  oculto y la fecha quedaba recortada; ahora se envuelve como
  el resto de la cabecera y la fecha entera, con «(hora de
  Madrid)», queda dentro de la imagen. Un valor de los datos o
  del contenido con forma de URL se sustituía por «[enlace
  omitido: la foto es un archivo local]» en HTML, PDF y PNG,
  perdiendo el dato; ahora viaja como texto inerte escapado,
  nunca como enlace (sin `<a>`/`href` en HTML, sin `/URI` en
  PDF, píxeles en PNG, como ya viajaba en CSV/Excel), con el
  personal dentro de la URL tapado sin inclusión y las rutas
  del equipo omitidas en todo el documento. La procedencia, el
  nombre de proyecto/panel, el nombre de archivo, la
  declaración de datos y la línea de registro siguen sin URLs.
  Sin tocar Programar. Pendiente de re-QA de parciales y
  vecinos y de QA final entera del grupo; no se declara 0/0/0.

## [0.11.157] - 2026-12-18

### Corregido

- Dashboard F5 Grupo 6, corrección 2 tras QA final 0.11.156
  (15 cumple + 3 parcial con raíz común, sin declarar cierre):
  un panel manual o de banco sin columnas personales en la foto
  dejaba salir un valor personal conocido del proyecto sembrado
  en el título, el panel o el proyecto entero en el nombre
  previsto y el real, en el archivo y en la línea de registro,
  declarando «ninguna columna personal detectada». Ahora en
  manual/banco se tapan los valores personales conocidos del
  proyecto entero (salidas, fuentes con su última carga,
  paneles y banco, misma red de nombres conocidos declarada) en
  la foto, el título, el nombre previsto y el real y el
  registro, en PDF, PNG y HTML y en el previsto de CSV y Excel
  (datos sigue sin detalle único en manual/banco); la ventana
  ofrece incluir y confirmar esas columnas y, con inclusión
  confirmada, el archivo lo declara y el registro sigue sin
  valores. Sin tocar Programar. Pendiente de re-QA de
  parciales y vecinos y de QA final entera del grupo; no se
  declara 0/0/0.

## [0.11.156] - 2026-12-18

### Corregido

- Dashboard F5 Grupo 6, corrección tras QA ciega 0.11.155
  (15 cumple + 3 parcial, sin declarar cierre): con proyecto y
  título personales sin incluir, el nombre previsto no coincidía
  con el real y el real perdía el prefijo de proyecto (el
  marcador de personal oculto se confundía con «el proyecto ya
  va en el título»). Ahora el prefijo va siempre que haya
  marcador y el nombre previsto lo compone el servidor con el
  mismo camino que el real, fiel en los cinco formatos también
  con inclusión confirmada. Cancelar durante la generación ya
  no apunta la línea de vista compartida: puerta de
  desconexión antes de registrar (el vigilante escucha
  `http.disconnect`; `is_disconnected` no se enteraba tras el
  middleware de la guardia) y la ventana declara el residual
  honesto si se cancela justo al terminar. Sin tocar Programar.
  Pendiente de re-QA de parciales y vecinos y de QA final
  entera del grupo; no se declara 0/0/0.

## [0.11.154] - 2026-12-18

### Corregido

- Dashboard F5, corrección 2: residual del título con valor
  personal en PDF/PNG/HTML (Grupos 2-4). La corrección 0.11.153
  tapó el título solo en datos CSV/Excel; en el PDF, la imagen
  PNG y el HTML congelado el título viajaba crudo en el documento
  y en el nombre de archivo. Ahora un solo camino tapa el título
  en todos los formatos de exportación con la misma red de
  personales de la foto (también si el valor es de fuera del
  recorte o va con separadores); con inclusión confirmada no se
  tapa y cada formato declara la inclusión. Sin tocar Programar.
  Pendiente de re-QA de parciales y vecinos y de cierre
  recorriendo los grupos enteros; no se declara 0/0/0.

## [0.11.153] - 2026-12-18

### Corregido

- Dashboard F5 Grupo 5, corrección tras QA ciega 0.11.152
  (13 cumple + 5 parcial, sin declarar cierre): un valor personal
  escrito en el título ya no viaja en la declaración ni en el
  nombre de archivo de los datos CSV/Excel (se tapa con la misma
  red de personales de la foto, también si el valor es de fuera
  del recorte o va con separadores; con inclusión confirmada no
  se tapa y el archivo lo declara); las líneas de declaración del
  CSV empiezan siempre por # en crudo, también con punto y coma o
  comillas dentro; la duración sale en Excel como celda de
  duración real operable y en CSV como «1h 30min»; y un valor que
  no encaja con el tipo de su columna sale vacío en ambos
  formatos, como promete la propia declaración. Sin tocar
  Programar. Pendiente de re-QA de parciales y vecinos y de
  cierre recorriendo los 18 puntos; no se declara 0/0/0.

## [0.11.152] - 2026-12-18

### Añadido

- Dashboard F5 Grupo 5: datos CSV/Excel del detalle visible desde
  la ventana «Exportar esta vista como documento» (visual A,
  D3 A). La cuarta salida deja de estar declarada «aún no» y
  dentro se elige CSV o Excel: salen todas las filas del recorte
  puesto (periodo, filtros, cruce y comparación) hasta el límite
  declarado de 100.000 filas, leídas por el mismo camino que
  bajar al detalle en pantalla y contrastadas contra la foto de
  exportación (total y suma cuadran con el indicador o no hay
  archivo). Al superar el límite, o si de la salida solo se
  guarda una muestra, la ventana y el propio archivo declaran
  cuántas salen, cuántas hay y cuántas quedan fuera: nunca se
  finge totalidad. La declaración de recorte, procedencia,
  frescura, personales y total va dentro del archivo (líneas
  que empiezan por # en el CSV español; hoja «Procedencia»
  junto a la hoja «Datos» en Excel), con columnas tipadas
  operables y texto que parece fórmula inerte. Personales
  ocultos y listados por defecto, con inclusión solo marcando y
  confirmando; datos viejos confirmando con aviso escrito;
  generando dice que trabaja y se puede cancelar sin descargar
  nada. Sin detalle único (panel manual/banco) se declara y no
  se genera archivo de datos. Sin registro de exportación
  todavía (G6) y sin tocar Programar. Pendiente de QA ciega del
  grupo; no se declara cierre.

## [0.11.151] - 2026-12-18

### Añadido

- Dashboard F5 Grupo 4: HTML congelado autónomo desde la ventana
  «Exportar esta vista como documento» (visual A, D6 A). Un solo
  archivo estático, sin JavaScript y sin red, que se abre en
  cualquier navegador sin ETLMaster: panel entero como documento
  en claro desde la foto G1 sin recalcular cifras, gráficos
  incrustados en claro con su leyenda de valores, detalle como
  tabla de la muestra con su total y su suma declarados, recorte,
  procedencia y frescura escritos en el pie. Todo texto escapado
  (un valor con código en los datos es texto inerte, nunca
  código), sin enlaces ni peticiones externas, personales ocultos
  y listados por defecto con inclusión solo marcando y
  confirmando, datos viejos confirmando con aviso impreso,
  generando dice que trabaja y se puede cancelar sin descargar
  nada. Sin registro de exportación todavía (G6) y sin tocar
  Programar. Pendiente de QA ciega del grupo; no se declara
  cierre.

## [0.11.150] - 2026-12-18

### Añadido

- Dashboard F5 Grupo 3: imagen PNG de la vista desde la ventana
  «Exportar esta vista como documento» (visual A, D5 A). No es una
  captura de la ventana: el panel entero se recompone en servidor
  como documento en claro de 1.600 px (fondo papel, todas las
  piezas aunque en pantalla haya scroll, también con la app en
  tema oscuro: los gráficos se capturan en claro), desde la foto
  G1 sin recalcular cifras, con cabecera de recorte, leyenda con
  valores junto a cada gráfico y pie de procedencia, frescura y
  recorte entero para pegar en un correo o una presentación.
  Personales ocultos y listados por defecto, inclusión solo
  marcando y confirmando, datos viejos confirmando con aviso
  impreso, generando dice que trabaja y se puede cancelar sin
  descargar nada; un carácter que la fuente del documento no
  puede escribir rechaza en llano y un panel demasiado largo para
  una imagen legible sugiere el PDF en vez de cortarse. Sin
  metadatos de texto en la imagen, sin registro de exportación
  todavía (G6) y sin tocar Programar. Pendiente de QA ciega del
  grupo; no se declara cierre.

## [0.11.149] - 2026-12-18

### Añadido

- Dashboard F5 Grupo 2: ventana flotante «Exportar esta vista como
  documento» (visual A) desde el botón «Exportar» de la barra del
  panel, con las cuatro salidas declaradas (PDF construido; PNG,
  HTML y CSV/Excel aún no, sin botón que finja), qué incluye con el
  recorte, la fuente y la frescura reales, título editable y
  confirmaciones en la ventana para datos viejos (D7) y para
  incluir personales (D2, ocultos y listados por defecto). El PDF
  A4 apaisado se compone en servidor desde la foto G1 sin
  recalcular cifras: resumen con indicadores, gráficos (imagen
  ECharts del cliente, D4; cifras y leyenda escritas desde la
  foto), alertas, textos y mapa con leyenda, y anexo de detalle
  con muestra y total declarados (D3), cifras exactas, procedencia
  y frescura completas y pie con procedencia/frescura/recorte en
  cada página. Generando dice que trabaja y se puede cancelar sin
  descargar nada; un carácter que la fuente del PDF no puede
  escribir rechaza en llano sin documento cambiado. Sin registro
  de exportación todavía (G6) y sin tocar Programar. Pendiente de
  QA ciega del grupo; no se declara cierre.

## [0.11.148] - 2026-12-18

### Corregido

- Dashboard F5 Grupo 1, corrección 3 tras QA ciega FINAL entera 2
  0.11.147 (15 cumple, 2 parcial, 1 defecto): P8 una columna
  personal llamada exactamente «Nombre» ya no desnuda la foto:
  la ocultación distingue la clave de dato (desaparece, valores
  tapados) de la clave «nombre» estructural del esquema
  (proyecto, panel, descriptores de columnas y fuentes se quedan
  con su nombre; su valor se tapa si coincide con un personal
  sembrado). P16 un periodo no ofrecido por la pantalla ya no
  devuelve error interno en inglés: se rechaza en llano nombrando
  los periodos ofrecidos, sin componer ninguna foto, también por
  API. P7 el subcaso «fuente sin cargar» con panel ya nacido
  queda sembrado y probado (rechazo sin confirmar, foto
  confirmada con aviso impreso y sin cifra inventada). Sin tocar
  Programar. Pendiente de re-QA de P8/P16/P7 y vecinos; no se
  declara cierre.

## [0.11.147] - 2026-12-18

### Corregido

- Dashboard F5 Grupo 1, corrección 2 tras QA ciega final
  0.11.146 (17 cumple, 1 defecto P8): la cabecera natural
  «Nombre y Apellidos» y «nombre completo» (y equivalentes en
  llano) ya se detectan como personales, entran en la lista de
  ocultadas y sus valores no viajan en la foto por defecto,
  sin falsos positivos de negocio («nombre_producto» sigue
  viajando). El teléfono/DNI escrito con separadores en título
  o texto («612 345 678», «612-345-678», «612.345.678»,
  «12.345.678-Z», con prefijo +34/0034) se tapa igual que el
  valor compacto sembrado, y al revés. Sin tocar Programar.
  Pendiente de re-QA de P8 y vecinos; no se declara cierre.

## [0.11.146] - 2026-12-18

### Corregido

- Dashboard F5 Grupo 1, corrección tras QA 0.11.145 (15 cumple,
  3 parciales): P6 la fecha del aviso de datos viejos (fuente
  tarde y cambios sin ejecutar) ya no va en ISO UTC crudo, va
  declarada en Europe/Madrid como el resto de la foto, y salidas
  y fuentes llevan su texto en Madrid junto al ISO estructurado.
  P8 la ocultación de valores personales es insensible a caja y
  acentos en toda la foto: la variante tecleada en un título o
  texto («MARIA GARCIA», «maria garcía») se tapa igual que el
  valor exacto. P10 el detalle declara el límite honesto y el
  total real: acotado a 100 filas, total del recorte, total real
  de la salida y filas que el recorte deja fuera, con miles en
  llano («100 de 10.000» de una salida de 60.000, no «100 de
  10000» sin explicar). Sin tocar Programar. Pendiente de re-QA
  del grupo; no se declara cierre.

## [0.11.145] - 2026-12-18

### Añadido

- Dashboard F5, Grupo 1 Foto de exportación (D1/D2/D7
  recomendadas): una sola foto, cuatro documentos. La verdad
  congelada del panel tal como se está viendo se compone en
  servidor desde el estado vivo (periodo, filtros de barra, cruce
  incluido «el resto», comparación incluida contra foto histórica
  F4) con el mismo productor que pinta la pantalla, para todo
  panel visible: arranque con recorte único declarado en llano,
  manual/banco con procedencia por pieza y declaración de que no
  hay recorte único. Lleva fecha de exportación (Europe/Madrid
  declarada), frescura F4 por salida/fuente (llegada manda la más
  antigua, ejecución aparte, fuente tarde), todas las piezas en su
  orden con pieza rota como aviso en su hueco, detalle con total
  y muestra declarados y suma sobre todas las filas filtradas.
  Personales por nombres conocidos declarados (dni/nie/pasaporte,
  correo/email, teléfono/móvil, iban/tarjeta,
  nombre/apellidos de persona, dirección, nacimiento) ocultos por
  defecto en la foto entera y listados; incluirlos exige pedirlo
  expresamente y queda declarado. Datos viejos (fuente tarde,
  cambios sin ejecutar, sin ejecutar o fuente sin cargar) no
  bloquean: sin confirmación se rechaza en llano y confirmada la
  foto lleva el aviso dentro para imprimirlo. Sin enlaces ni
  secretos: insumo de archivo local, nadie se conecta. Sin
  ventana ni formato todavía (G2-G5), sin registro (G6) y sin
  tocar Programar. Pendiente de QA ciega del grupo.

## [0.11.144] - 2026-12-18

### Corregido

- Dashboard F4, Grupo 5 Histórico, corrección tras QA de 0.11.143
  (18 cumple + 2 parciales de raíz común): la lista de fotos del
  panel ordenaba por orden de inserción y no por fecha real de
  toma, y «la más antigua se conserva hasta» se calculaba desde la
  primera insertada, con lo que podía mentir si una foto se
  insertaba después con toma anterior (reloj corregido,
  restauración). La lista ordena ahora por `tomada_en` descendente
  (el orden de inserción solo desempata a igual toma) y la fecha
  de conservación se calcula desde la toma más antigua real, que
  es la que la purga de 13 meses ya usaba. Sin tocar Programar.

## [0.11.143] - 2026-12-18

### Añadido

- Dashboard F4, Grupo 5 Histórico (D3 A): fotos fechadas e
  inmutables del panel para comparar tal como se vio, aunque el
  origen se corrija después. Foto automática al cerrar cada periodo
  de comparación (semana lunes–domingo, mes de calendario o año,
  según la granularidad existente) con comprobación perezosa al
  abrir el Dashboard, al ejecutar y al «Actualizar ahora», fecha
  real de toma declarada y límite honesto si la aplicación estaba
  cerrada en el cierre (nunca fechada atrás, sin Programar ni
  proceso de fondo nuevo), y botón «Guardar foto de hoy» en el
  detalle C nombrando el panel. La foto guarda definición +
  agregados ya calculados de cada pieza (detalle sin filas,
  declarado) + procedencia/frescura de ese momento, sin secretos
  ni ids técnicos; retención de 13 meses declarada en el propio
  histórico, límites acotados por panel y por foto también en
  servidor, migración 0016 con índice único parcial que hace la
  automática idempotente en la base. Comparar contra una foto
  enseña hoy, foto con su fecha y diferencia por pieza, declara
  sin pareja y no resta recortes distintos sin declararlo; la
  cabecera y el reloj siguen diciendo la frescura viva. Borrar un
  panel se lleva sus fotos (avisado antes) y copiarlo a otro
  proyecto no copia cifras ni fotos (declarado antes).

## [0.11.142] - 2026-12-18

### Corregido

- Dashboard F4, corrección 4 Grupo 4 tras la QA final2 de 0.11.141
  (17 cumple · 3 parcial · 0 defecto; parciales P15, P18 y P20):
  los paneles abiertos ya no se quedan con la verdad de antes al
  terminar «Actualizar ahora». Con «Fuentes e historial de cargas»
  abierto, el flotante se repinta en sitio con el contexto nuevo
  (última carga e historial al día), solo si sigue siendo la misma
  salida y conservando editor de cadencia sin guardar, foco y
  scroll; una «De dónde sale» de pieza no se pisa. Con «Filas
  detrás» abierto, el diálogo vuelve a pedir sus filas con el
  mismo contexto, buscador y orden, quita la cifra vieja del
  título y declara los filtros vigentes; el anuncio final compone
  resumen y detalle repintado en uno solo. Y el error del
  servicio/API sin ninguna fuente traíble ya nombra solo las
  clases presentes: una base de datos de archivo en el servicio
  web se declara como tal (no se conecta a archivos del servidor,
  queda como está) en vez de atribuirlo a archivos o a una foto
  fija, igual que su línea al solo recalcular. Sin tocar
  Programar. Sheets con éxito sigue sin verificarse por falta de
  cuenta Google de prueba (limitación P3 declarada, no
  disimulada).

## [0.11.141] - 2026-12-18

### Corregido

- Dashboard F4, corrección 3 Grupo 4 tras la QA final de 0.11.140
  (19 cumple · 1 parcial · 0 defecto; parcial P1): sin ninguna
  fuente traíble (solo archivo, solo foto o base de datos de
  archivo en el servicio web), la ayuda y el `aria-label` de
  «Actualizar ahora» prometían «Trae datos nuevos de las fuentes
  conectadas de esta salida ()…», con la lista vacía. Ahora
  `textoAyudaActualizar` declara honestamente que ninguna fuente
  de esa salida se puede traer desde ahí y que no traería datos
  nuevos, nombra por clase lo que hay (archivos a recargar en
  «2 · Llegada de datos», foto fija que no se actualiza, base de
  datos de archivo que en el servicio web no se conecta) y dice
  lo que sí se puede al pulsar: ir a Llegada si hay archivos o
  solo recalcular con lo ya cargado, sin mover la llegada. Con
  traíbles la promesa se conserva y la foto o la base de datos de
  archivo en servidor presentes también se declaran en la ayuda.
  Sin tocar Programar ni el diálogo al pulsar.

## [0.11.140] - 2026-12-18

### Corregido

- Dashboard F4, corrección 2 Grupo 4 tras la re-QA de 0.11.139
  (defecto P4): en la interfaz, la contraseña correcta de una base
  de datos de servidor tecleada en el diálogo de «Actualizar
  ahora» nunca llegaba al servidor, porque confirmar cerraba el
  diálogo —y cerrar borra los campos de contraseña— antes de
  ejecutar la acción que los lee, así que se enviaba vacía y la
  actualización fallaba siempre por esa vía (por API sí
  funcionaba). Ahora la acción lee las contraseñas antes de
  cerrar y el cierre, que borra los campos, va en `finally` en el
  mismo tick, también si la acción lanzara. La contraseña sigue
  sin guardarse en ningún sitio: solo viaja en la petición de esa
  actualización. Sin tocar Programar. Sheets con éxito sigue sin
  verificarse por falta de cuenta Google de prueba (parcial P3
  declarado, no disimulado).

## [0.11.139] - 2026-12-18

### Corregido

- Dashboard F4, corrección Grupo 4 tras QA ciega de 0.11.138
  (20 = 15 cumple + 5 parcial + 0 defecto): el resumen de una
  actualización detenida ya no dice «cuando la fuente caída
  vuelva» si ninguna fuente cayó (detenida no es caída; si hubo
  caída y detención a la vez, el resumen dice ambas verdades).
  Detener ya en la fase de recálculo habla de cortar entre pasos,
  como el Detener de siempre, y no de «la fuente que esté
  llegando»; si se pide detener cuando el recálculo ya está
  terminando y completa, el resumen lo declara en vez de callarlo
  o fingirlo detenido. El anuncio al detener es ese mismo resumen
  honesto por fase. Además, la devolución del foco al terminar de
  actualizar ya no sombrea la de los repintados del panel. Sin
  tocar Programar.

## [0.11.138] - 2026-12-18

### Añadido

- Dashboard F4, Grupo 4 («Actualizar ahora» manual y honesto,
  visual A): botón en la cabecera del panel de arranque que trae
  datos nuevos de las fuentes conectadas que alimentan la salida
  que se mira (base de datos, API, dirección web y Sheets, desde lo
  guardado y sin reteclear nada) y después recalcula; «▶ Ejecutar
  transformación» sigue siendo solo recalcular con lo ya cargado y
  así se declara. Los archivos se declaran por nombre con enlace a
  «2 · Llegada de datos» y una foto fija no se actualiza; sin
  ninguna fuente traíble no se promete frescura y se ofrece ir a
  Llegada o solo recalcular, declarado. La contraseña de una base
  de datos de servidor se pide en el momento, se usa solo para esa
  conexión y no se guarda ni queda en registros ni resúmenes;
  no darla deja esa fuente sin tocar y declarada. Cada fuente
  traída deja su carga en el historial (idéntica se declara «sin
  cambios», columnas cambiadas se avisan en llano) y la cadencia
  declarada se conserva. Si una fuente conectada falla, no se
  recalcula: las cifras siguen siendo las de la última ejecución
  completa y el aviso nombra la caída con su última hora buena
  (hora de Madrid); lo ya llegado queda como dato nuevo sin
  ejecutar. Dice en qué fuente va, se puede detener entre fuentes
  o entre pasos sin presentar resultados a medias como buenos, el
  doble clic no duplica cargas y filtros, cruce, comparación,
  detalle y foco quedan como estaban. Sin tocar Programar.

## [0.11.137] - 2026-12-18

### Añadido

- Dashboard F4, Grupo 3 (fuente tarde o caída sin fingir, visual
  A + C): cada fuente puede declarar en el detalle de fuentes
  «espero datos nuevos cada…» (cada día, cada semana, cada mes de
  30 días o cada N días), con propuesta desde su historial de
  cargas que la persona confirma antes de guardarla. Si pasa la
  cadencia sin carga nueva, la cabecera enseña un chip ámbar
  «⚠ «Ventas» llega tarde: última vez el … (hora de Madrid)» que
  abre el detalle de fuentes, y las piezas de esa salida lo dicen
  en su hueco con la última hora buena sin tapar la cifra; el
  resto del panel sigue vivo con los datos de la última llegada.
  Sin cadencia declarada no hay aviso de tarde (el reloj sigue
  diciendo la verdad), la foto fija no admite cadencia, y
  reejecutar no apaga el aviso: solo una carga nueva. Guardar una
  cadencia no recarga fuentes ni ejecuta nada. Sin tocar Programar.

## [0.11.136] - 2026-12-18

### Corregido

- Dashboard F4, corrección Grupo 2 tras QA ciega de 0.11.135
  (16 = 14 cumple + 2 parcial): el id técnico interno de cada
  fuente alimentadora ya no viaja en el payload del Dashboard
  (ni en el contexto ni en el reloj ni en el perfil), y en una
  salida sin ejecutar el panel de fuentes declara también por
  fuente que la salida aún no se ha ejecutado y que su carga aún
  no está en ninguna cifra, sin marcarla «la vigente» en el
  historial. Con ejecución, los textos no cambian. Sin tocar
  Programar.

## [0.11.135] - 2026-12-18

### Añadido

- Dashboard F4, Grupo 2 (detalle de fuentes e historial de cargas,
  visual C, solo lectura): al pulsar el reloj de cabecera —o «De
  dónde sale», que abre el mismo panel— se abre la ventana flotante
  con cada fuente que alimenta la salida: quién la trae y de dónde
  viene en lenguaje de negocio (archivo, tabla de base de datos,
  API, dirección web limpia, hoja y pestaña de Sheets o foto fija,
  sin secretos ni ids técnicos), cuándo llegó su última carga en
  hora de Madrid declarada con sus filas y avisos, y su historial de
  cargas anteriores de la más reciente a la más antigua (las 20 más
  recientes como máximo, con el total declarado si hay más). Sin
  cargar, con una sola carga, dato nuevo aún fuera de las cifras,
  recarga idéntica, fecha futura y foto fija se declaran por fuente
  como en la cabecera, y la retención de cargas configurada se dice
  en el panel. Sin chip de fuente tarde (Grupo 3, espera decisión),
  sin botón de actualizar (Grupo 4, espera decisión), sin borrar ni
  restaurar cargas y sin tocar Programar.

## [0.11.134] - 2026-12-18

### Corregido

- Dashboard F4, corrección del Grupo 1 tras la QA ciega de
  0.11.133 (16 = 12 cumple + 3 parcial + 1 defecto), solo los
  puntos 5, 6, 8 y 12 y sus vecinos. Sin ejecutar, el panel en
  blanco ya enseña el reloj en cabecera («datos llegados hace
  2 días · sin ejecutar todavía») con su procedencia, en vez de
  esconderlo hasta que hubiera filas. El dato nuevo sin ejecutar
  se mira por alimentadora: recargar una de dos declara que llegó
  dato nuevo de esa fuente y que lo enseñado es de la ejecución
  anterior, con ambas horas, aunque la otra siga siendo la más
  antigua del resumen. La recarga idéntica ya no dice «llegó dato
  nuevo» ni «Estos datos no están al día» cuando es lo único
  posterior a la ejecución: declara que los datos no han
  cambiado (si además cambió un paso, los cambios se siguen
  declarando). Una alimentadora con fecha futura se declara en
  cabecera, procedencia y alerta aunque otra vieja mande el
  resumen. Sin chip de fuente tarde (Grupo 3), sin botón nuevo
  (Grupo 4) y sin tocar Programar.

## [0.11.133] - 2026-12-18

### Añadido

- Dashboard F4, Grupo 1 (reloj de verdad de llegada, visual A en
  cabecera, sin chip todavía): la cabecera distingue cuándo llegó
  el dato de cuándo se ejecutó la salida. Antes «actualizado hace
  X» era solo la hora de ejecución, así que reejecutar hoy un
  archivo cargado hace un mes fingía frescura; ahora dice «datos
  llegados hace 30 días · ejecutado ahora mismo». Manda la fuente
  alimentadora más antigua (solo cuentan las conectadas a esa
  salida), sin cargar se dice sin cargar, carga nueva sin ejecutar
  declara que lo enseñado es de la ejecución anterior, la foto
  fija dice que es foto y una fecha futura se declara en vez de
  disfrazarse. La procedencia («De dónde sale») nombra cada
  fuente, su vía en llano (archivo, tabla de base de datos, API,
  dirección web, Sheets o foto) y su llegada en hora de Madrid
  declarada, y la recarga idéntica declara que los datos no han
  cambiado. El «hace X» avanza sin recargar. Sin tocar Programar,
  sin chip de fuente tarde (Grupo 3, espera decisión) y sin botón
  nuevo (Grupo 4).

## [0.11.132] - 2026-12-18

### Corregido

- Dashboard F3, corrección del Grupo 2 punto 4 tras la QA entera
  de 0.11.131 (95 = 94 cumple + 1 parcial), solo ese punto y sin
  elemento visual nuevo. El clic de ratón sobre un punto de la
  dispersión añadida desde el catálogo («¿Unidades frente a
  importe?») no filtraba el resto, aunque el teclado sí: esa
  pieza nace con rol `grafico_manual` y subtipo `dispersion`, y
  el manejador de clic del canvas solo entraba en la rama de
  dispersión con rol `dispersion` (la propuesta de arranque),
  así que el clic caía en la rama de columna por nombre de serie
  y no pasaba nada. Ahora la rama acepta también el tipo de
  gráfico `dispersion`, el mismo espejo que ya tenía tendencia
  con `linea`: clic en el punto pone el cruce por su valor
  horizontal, segundo clic lo quita y Mayús+clic baja a sus
  filas, igual que por teclado.

## [0.11.131] - 2026-12-18

### Corregido

- Dashboard F3, corrección 2 del Grupo 6 (Accesibilidad y
  respuesta) tras su QA final entera de 0.11.130 (16 = 14 cumple
  + 2 parcial + 0 defecto), solo G6 y sin elemento visual nuevo.
  Parcial 10: el valor del chip E1A («provincia = Sevilla») va
  en negrita dentro del contexto y heredaba el color de título,
  casi blanco en tema oscuro sobre el crema del chip, así que
  «Sevilla» no se veía; ahora hereda el marrón del chip en
  claro y oscuro, igual que la fila elegida ámbar. Parcial 6:
  la pastilla de la guía minimizada es fija y al tabular el
  desplazamiento que trae el foco a la vista lo metía bajo ella
  («De dónde sale» y «Pantalla completa» de «¿% pagado?» a
  1366×768); ahora, si el elemento enfocado queda bajo la
  pastilla, esta se recoloca apartándose de él (también si el
  foco es una tarjeta o un desplegable, con margen para su
  contorno), y si no lo tapa no se mueve. La guía expandida de
  primera visita no cambia.

## [0.11.130] - 2026-12-18

### Corregido

- Dashboard F3, corrección del Grupo 6 (Accesibilidad y respuesta)
  tras su primera QA ciega de 0.11.129 (16 = 10 cumple + 6 parcial
  + 0 defecto), solo G6 y sin elemento visual nuevo. Parciales
  1/5/16, foco a BODY: «Ver» del mapa al bajar de nivel deja el
  foco en la miga del nivel bajado y anuncia el nivel (provincias
  de Andalucía 780/600/480); Ctrl+S y Ctrl+Z con el foco en una
  tarjeta lo conservan tras repintar el lienzo, deshacer que
  retira la pieza enfocada deja el foco en la primera pieza, y
  entrar en edición desde el menú también. Mayús+Tab en el
  diálogo de Ayuda circula dentro sin pasar por BODY. Parcial 4:
  Ctrl+D y Supr actúan sobre la pieza enfocada, no la elegida del
  inspector, y Supr anuncia qué quitó (la bloqueada también).
  Parcial 8: cerrar el detalle se anuncia con su alcance y quitar
  el cruce dice lo que sigue puesto («Sigue puesto: periodo feb
  2026») en vez de «todo el dashboard» cuando quedaba periodo.
  Parcial 12: Mayús+F10 sale del banco General de Ayuda (en el
  Dashboard no hay menú de pieza que abrir) y queda en los bancos
  de Trabajo y de construcción, donde el menú existe; Ctrl+D/Supr
  se anuncian como «pieza enfocada».

## [0.11.129] - 2026-12-18

### Corregido

- Dashboard F3, corrección del Grupo 5 (Componer) tras su primera
  QA ciega de 0.11.128 (17 = 11 cumple + 5 parcial + 1 defecto),
  solo G5. Defecto 16, foco en BODY tras componer: añadir una
  propuesta enfoca la tarjeta nueva (y el recálculo ya no lo
  pierde), quitar deja el foco en la pieza que ocupa su sitio y
  Guardar y salir en el botón «Editar» visible. Parcial 3,
  mover: las flechas del asa mueven en la rejilla viva —la pieza
  aterriza donde manda la flecha y las que estorban se corren
  declarándolo, sin salto de fila ni hueco—; arrastrar ya no
  auto-desplaza la página (la copia soltada a +180 px aterriza
  junto a donde se soltó, no a 3.552 px), el asa de una pieza
  repintada por el recálculo vuelve a agarrar (la de canal no
  movía) y soltar sobre otra pieza aterriza ahí corriendo a las
  que estorban, en vez de revertir en silencio. Parciales 6 y
  17, modificar: aplicar repinta y recalcula solo la pieza
  modificada, sin repintar el lienzo entero; si la pieza origen
  del cruce deja de desglosar por su columna (provincia a canal
  con provincia = Sevilla), el cruce le aplica como a las demás
  (520/260, suma 780) y el anuncio declara el descasado, igual
  al volver a casar. Parcial 13: editando, ningún gesto de
  gráfico pone ni quita cruce; el clic en el mapa anuncia que
  editando no se filtra y «Filtrar» del mapa no aparece en
  edición («Ver» sigue bajando de nivel sin filtrar). Parcial
  15: guardar y copiar sin respuesta de la aplicación lo dicen
  en llano, sin «Failed to fetch», con la composición intacta y
  cómo reintentar; al guardar por fin, el aviso de error se va.

## [0.11.128] - 2026-12-17

### Corregido

- Dashboard F3, corrección 5 del Grupo 4 tras la QA final entera
  de 0.11.127 (18 = 17 cumple + 1 parcial + 0 defecto), solo G4.
  Parcial P17: en la ventana Comparar, modo «periodo anterior»
  sin chip en la barra, el select de modo medía 126 px y se leía
  «periodo ante» truncado; con chip u objetivo/otra categoría
  medía 346 px y se leía entero. Causa: las capas históricas de
  la barra fijan ese select con más especificidad CSS que la
  regla de la ventana flotante (controles a ancho completo), que
  solo ganaba en los estados con selector reforzado; con aviso
  de reentrada sin chip también quedaba truncado. Los controles
  de la ventana mandan ahora en todo estado de la barra: el
  select de modo se lee entero siempre, la ventana sigue
  flotante opaca de 380 px (esencia C) y la barra a 1366 no
  cambia de fila ni desplaza el lienzo.

## [0.11.127] - 2026-12-17

### Corregido

- Dashboard F3, corrección 4 del Grupo 4 tras la re-QA3 acotada
  de 0.11.126 (16 juzgados: 15 cumple + 1 parcial de vecino +
  0 defecto; los 3 parciales originales ya cumplen), solo G4 y
  vecinos tocados. Parcial orden del detalle con resto puesto:
  ordenar por importe ordenaba bien, pero el sufijo «· ordenado
  por importe de menor a mayor» hacía crecer el total a 3 líneas
  y en primera sesión la tabla volvía a quedar aplastada a solo
  la cabecera, con la nota de alcance y el total enteros. La
  tabla del detalle gana suelo de cabecera + 1 fila entera en
  cualquier estado de herramientas (buscar, ordenar, nota larga,
  primera sesión): si las herramientas crecen, la celda sube lo
  justo y el panel crece declarado largo en vez de aplastar la
  tabla o recortar nota/total, y al limpiar búsqueda u orden la
  celda vuelve a su tamaño. Sin comparación y con elegida la
  geometría no cambia. Esencia E3A, ventana C, chip E1A y
  detalle E2A intactos.

## [0.11.126] - 2026-12-17

### Corregido

- Dashboard F3, corrección 3 del Grupo 4 tras la re-QA2 acotada
  de 0.11.125 (12 juzgados: 9 cumple + 3 parcial de vecino +
  0 defecto; los 2 parciales originales ya cumplen), solo G4 y
  vecinos tocados. Parcial detalle con resto frente a otra
  categoría: «Ver todas las filas (16)» sumaba una fila más a
  las herramientas del detalle y la tabla volvía a quedar
  aplastada a solo la cabecera; con nota larga de alcance, el
  total visible encoge ahora dentro de la fila del buscador y
  «Ver todas» se queda en esa misma fila, así la tabla recupera
  cabecera y filas sin cambiar el detalle sin comparación.
  Parcial buscador del detalle con comparación: la nota de
  alcance desaparecía de la pieza al buscar y «Total de lo
  visible» quedaba semitapada por arriba; la nota ya no se
  esconde mientras se busca y el total va en la fila del
  buscador con alto de línea legible. Parcial vista ampliada:
  Escape no salía pese a «Salir de pantalla completa (Esc)»
  porque la guía de primera visita, visible, consumía la tecla;
  salir de la ampliada va ahora antes que la guía en Escape,
  con el mismo anuncio y vuelta de foco que el botón, y sin
  ampliada Escape sigue sin saltar la guía. Esencia E3A,
  ventana C, chip E1A y detalle E2A intactos.

## [0.11.125] - 2026-12-17

### Corregido

- Dashboard F3, corrección 2 del Grupo 4 tras la re-QA acotada
  de 0.11.124 (11 juzgados: 9 cumple + 2 parcial de vecino +
  0 defecto; los 5 parciales originales ya cumplen), solo G4 y
  vecinos tocados. Parcial detalle G3/punto 17: con otra
  categoría puesta, la nota larga de alcance del detalle se
  maquetaba en una columna de ~153 px dentro de la fila de
  herramientas y aplastaba la tabla de la pieza a ~3 px
  visibles; ahora la nota larga baja a su propia fila a ancho
  completo, se lee entera en 2-3 líneas y la tabla recupera su
  alto, sin cambiar las notas cortas ni el diálogo de filas.
  Parcial recarga/punto 14: con chip Sevilla y elegida Sevilla
  frente a Cádiz, el aviso al reentrar decía «comparar resto
  frente a Cádiz» mientras resumen y cifra decían «Sevilla
  frente a Cádiz»; resumen y aviso derivan ahora el lado de la
  cifra con la misma lógica (elegida guardada, resto elegido o
  propias del chip), sin cambiar qué se guarda: al quitar el
  chip sigue pasando a resto. Esencia E3A, ventana C, chip E1A
  y detalle E2A intactos.

## [0.11.124] - 2026-12-17

### Corregido

- Dashboard F3, corrección del Grupo 4 tras la primera QA de
  0.11.123 (18 puntos: 13 cumple + 5 parcial + 0 defecto),
  solo Grupo 4 de la pieza más chica a la más grande. Puntos
  8, 9 y 10 (parciales): comparar «otra categoría» ya no se
  limita a la categoría principal compuesta; la ventana
  flotante ofrece Columna (toda categórica, geográfica o
  booleana utilizable con 2–20 valores), «Cifra de» (el resto
  o una elegida) y «Frente a», para que Sevilla frente a
  Cádiz, resto frente a Cádiz y el aviso de misma categoría
  sean alcanzables en un gesto. La elegida se guarda como
  configuración, sin cifras; sin tocarla manda filtro/cruce
  como siempre y las definiciones guardadas se leen igual.
  Punto 11 (parcial): con otra categoría puesta, cada pieza
  que no recorta declara en su texto visible que sigue en el
  total (tendencia, desglose, apiladas, mapa de calor,
  dispersión, mapa de puntos y alertas); indicadores y
  detalle siguen declarando de quién es la cifra y el detalle
  cuadra con ella, también al bajar al detalle. Resumen de
  barra veraz con elegida o resto frente a valor. Esencia
  E3A y ventana C intactas.

## [0.11.123] - 2026-12-17

### Corregido

- `iniciar.bat` e `iniciar.sh` arrancan aunque el `.venv`
  existente se hubiera creado con uv sin pip (defecto real en
  Windows: «No module named pip»). Comprueban pip, lo siembran
  con `ensurepip` y, si ni así, instalan con uv sobre el mismo
  entorno; si nada funciona, mensaje llano con la salida de
  borrar `.venv` y reintentar.

## [0.11.122] - 2026-12-17

### Corregido

- Dashboard F3, corrección del Grupo 3 tras la primera QA de
  0.11.121 (14 puntos: 11 cumple + 3 parcial + 0 defecto),
  solo Grupo 3 de la pieza más chica a la más grande. Punto 12
  (parcial): el error al bajar al detalle ya no enseña texto
  técnico crudo («Failed to fetch» sin red ni el `detail` de
  un 500); solo se enseña el detalle llano de un rechazo del
  servidor y el diálogo trae «Volver a intentarlo» dentro,
  sin cerrar y reabrir, conservando buscador y orden. Punto 9
  (parcial): el diálogo declara los filtros vigentes que
  recortan esas filas (periodo, categoría, rango y cruce),
  espejo del servidor: no declara el cruce nacido en la
  propia pieza ni el periodo de la barra cuando la cifra
  trae el suyo. Punto 5 (parcial): clic fuera de la ventana
  E2A cierra y devuelve el foco al botón origen, como
  Escape, y el foco con Tab queda atrapado dentro sin
  escapar a «Saltar al contenido». Esencia E2A intacta.

## [0.11.121] - 2026-12-17

### Corregido

- Dashboard F3, corrección 2 del Grupo 2 tras la re-QA acotada
  de 0.11.120 (13 puntos: 10 cumple + 3 parcial + 0 defecto),
  solo Grupo 2 de la pieza más chica a la más grande. Punto 12
  (parcial): el banner de error de recálculo ya no enseña texto
  técnico crudo («Failed to fetch»); sin respuesta se dice en
  llano que la aplicación no ha respondido y qué comprobar, y
  solo se enseña el detalle llano que manda el servidor.
  Punto 1 (parcial): al cambiar de cruce desde otra pieza, la
  pieza pulsada nueva se recalcula y enseña su reparto completo
  con las cifras del estado nuevo, no el reparto recortado por
  el cruce anterior; simétrico barra/anillo. Punto 7 (parcial):
  las filas de barras y top 10 ya no desbordan en horizontal ni
  los botones «Filas» tapan las etiquetas siguientes a 1366; la
  fila encoge dentro de su columna. Esencia E1A intacta.

## [0.11.120] - 2026-12-17

### Corregido

- Dashboard F3, corrección del Grupo 2 tras la primera QA de
  0.11.119 (15 puntos: 11 cumple + 3 parcial + 1 defecto), solo
  Grupo 2 de la pieza más chica a la más grande. Punto 4
  (defecto): el clic en un punto de dispersión ya filtra; la
  etiqueta del cruce viaja siempre como texto (unidades = 3) y
  el servidor declara una etiqueta numérica guardada en vez de
  rechazar el recálculo con 400. Punto 7 (parcial): la fila
  «Otros» del top 10 entra en E1A como una fila más, atenuada
  con otra elegida y resaltada cuando es la elegida. Punto 6
  (parcial): «Otros» filtra de verdad el resto agrupado
  excluyendo las categorías nombradas del top 10 (lista acotada
  en la definición, sin guardar las restantes una a una), con
  su «Filas», por ratón, canvas y teclado; nunca silencio.
  Punto 5 (parcial): el primer clic en un territorio del mapa
  filtra y profundiza a la vez, como promete el resumen;
  «Ver» sigue bajando sin filtrar y «Filtrar» filtrando sin
  bajar. Esencia E1A intacta.

## [0.11.119] - 2026-12-17

### Corregido

- Dashboard F3, corrección 7 del Grupo 1 tras la re-QA acotada 6
  de 0.11.118 (5 puntos: 4 cumple + 1 parcial), solo la pieza del
  parcial 15. En modo edición, el asa de redimensión de la pieza
  de tendencia tapaba la franja central de «Siguiente» y
  «Minimizar» de la visita guiada en los pasos 2-3 y el clic
  central con ratón no avanzaba: GridStack crea cada asa con
  z-index 100 en línea, por encima de la guía (z 90), y la regla
  propia del asa perdía contra el estilo en línea. Ahora el asa
  en edición queda a z 20 con `!important`, sobre su pieza y bajo
  la guía, los desplegables y las ventanas de pieza, sin mover la
  guía, sin minimizarla sola y sin tocar barra ni avisos. Que la
  guía tape un momento en la primera visita sigue siendo la
  excepción decidida; lo contrario, un control tapando la guía,
  ya no pasa.

## [0.11.118] - 2026-12-17

### Corregido

- Dashboard F3, corrección 6 del Grupo 1 tras la QA final2 entera
  de 0.11.117 (15 puntos: 14 cumple + 1 parcial), solo el resto
  del parcial 15. En modo edición, la visita guiada expandida
  tapaba el texto del aviso ámbar «Falta R» y parte de la ayuda
  de edición: la banda de falta de R es un aviso fijo en flujo y
  al elegir sitio la guía solo la contaba como tarjeta blanda,
  mientras los avisos flotantes ya eran intocables. Ahora los
  avisos fijos (banda «Falta R» en vista y edición, aviso R de
  cabecera, ayuda y estado de sesión de la barra de edición,
  aviso de panel largo, texto de guardado y aviso dentro de
  pieza) son intocables enteros, texto incluido, como los
  flotantes y los controles, con la guía expandida y minimizada;
  si la banda aparece al refrescarse el estado de R, la guía se
  recoloca. Guía opaca sin «Saltar» y Escape sin saltar, como
  estaba.

## [0.11.117] - 2026-12-17

### Corregido

- Dashboard F3, corrección 5 del Grupo 1 tras la QA final entera
  de 0.11.116 (15 puntos: 14 cumple + 1 parcial), solo el parcial
  8. Con el rango vacío, Tab desde «Importe hasta» no avanzaba
  nunca: el siguiente control es el botón-resumen «Comparar: …»
  (sin «Sin filtrar» en pantalla) y el gesto del rango no sabía
  enfocarlo tras el repintado, así que el foco quedaba atrapado
  en «hasta» y comparar era inalcanzable por Tab hacia adelante.
  Con valor tecleado aplicaba y se quedaba, y solo el segundo Tab
  avanzaba. Ahora el destino del Tab y del clic al salir del
  rango conoce todos los controles de la barra (resumen y
  cancelar de comparar, «Quitar filtros», «Entendido» y las
  casillas de categoría), un solo Tab aplica el gesto entero y
  avanza, en vacío no recalcula nada, y si el rango es el último
  control de la barra el Tab sigue fuera de ella como haría el
  navegador. Enter y «Sin filtrar» intactos.

## [0.11.116] - 2026-12-17

### Corregido

- Dashboard F3, corrección 4 del Grupo 1 tras la re-QA acotada 3
  de 0.11.115 (14 puntos: 13 cumple + 1 parcial), solo el resto
  del parcial 15. La visita guiada ya no tapa el texto de los
  avisos flotantes: en la recarga con combo tapaba el texto
  central de «De la vez anterior» porque al elegir sitio solo
  contaban sus botones. Ahora los avisos flotantes enteros
  (ese aviso, el error de rango, el banner de mensajes, la
  ventana de comparar con su error, el panel de categorías y el
  aviso de filtro roto) son intocables como los controles, en la
  guía expandida y en la minimizada; si el banner aparece sin
  repintar la barra, la guía se recoloca igual. Sin esencia
  visual nueva: guía opaca adaptativa sin «Saltar», Escape sin
  saltarla, Minimizar/Mostrar en el mismo paso.

## [0.11.115] - 2026-12-17

### Corregido

- Dashboard F3, corrección 3 del Grupo 1 tras la re-QA acotada de
  0.11.114 (14 puntos: 13 cumple + 1 parcial), solo el parcial 15
  restante. La visita guiada expandida ya no tapa ningún control:
  antes tapaba entero el botón-resumen «Comparar: …» y parte del
  chip en primera visita, al recargar y en el combo duro, y el
  clic en el resumen caía sobre «Minimizar». Ahora la guía
  flotante opaca adaptativa puntúa todos los controles visibles
  por encima de piezas y contexto, adopta un ancho menor solo si
  con el de siempre no hay sitio libre, y se recoloca al repintar
  la barra también expandida; sin «Saltar» y Escape sin saltarla,
  como estaba decidido. Objetivo inválido («abc» o vacío) en la
  ventana de comparar se declara en llano dentro de la ventana,
  además del borde y el anuncio, sin aplicar ni cerrar ni perder
  lo escrito.

## [0.11.114] - 2026-12-17

### Corregido

- Dashboard F3, corrección 2 del Grupo 1 tras la re-QA acotada de
  0.11.113 (14 puntos: 11 cumple + 3 parcial), solo en lo que no
  exige decisión visual. Tab desde «Importe desde» ya no aplica
  el rango intermedio ni pierde el foco: va a «hasta» con lo
  tecleado conservado y el gesto se aplica al salir del grupo o
  con Enter. «Sin filtrar» se activa con Enter igual que con
  Espacio y ratón, y el foco va a «desde». La píldora minimizada
  de la visita guiada se recoloca al repintar la barra y busca un
  sitio libre sobre la zona de contexto, sin tapar «Aplicar» ni
  etiquetas con el chip puesto. Comparar contra objetivo u otra
  categoría ya no lleva la barra a dos filas ni baja el lienzo:
  la barra guarda un resumen veraz («Comparar: objetivo 700 €»)
  y el detalle se edita en ventana flotante opaca con foco
  atrapado, Escape y clic fuera devolviendo el foco al resumen.

## [0.11.113] - 2026-12-17

### Corregido

- Dashboard F3, corrección del Grupo 1 tras su primera QA ciega
  (15 puntos: 9 cumple + 6 parcial). El panel de categorías flota
  sobre las tarjetas y su casilla se pulsa con ratón. El rango se
  escribe como un solo gesto (desde/hasta no aplica a medias) y
  si es invertido o no es cifra, el aviso dice qué filtro sigue
  puesto tras las cifras. «Actualizando…» y su aria-busy duran
  todo el recálculo, también si la tarjeta se repinta con la
  petición en curso. El aviso de rango flota sin crecer la barra
  ni bajar el lienzo. El foco tras un error de rango se queda en
  el campo que confirmó y tras «Sin filtrar» va al «desde». Con
  el chip E1A a 1366×768 la barra se lee entera sin truncar
  periodo, comparar ni campos de rango, y la pastilla de la
  visita guiada elige sitio sin tapar «Aplicar».

## [0.11.112] - 2026-12-17

### Corregido

- Dashboard F3, corrección de la QA entera de 0.11.111 (1 defecto
  y 3 parciales). «Entendido» cierra el aviso «De la vez
  anterior» con ratón, Enter y Espacio, y el aviso flota opaco
  sin crecer la barra de filtros ni desplazar el lienzo al
  recargar con filtros puestos. El banner de error de recálculo
  desaparece con el primer recálculo correcto. La selección E1A
  se resalta y atenúa también en barras, dispersión y tendencia
  (punto del periodo elegido) y en su equivalente de teclado,
  con la pieza pulsada intacta. Comparar contra un objetivo u
  otra categoría cabe en la fila de filtros sin desplazar el
  lienzo y su nota envuelve entera, sin scroll horizontal.

## [0.11.111] - 2026-12-17

### Añadido

- Dashboard F3 grupos 2 a 6, con las esencias visuales E1A, E2A
  y E3A elegidas el 2026-12-17. Pulsar una barra, un tramo, un
  punto o un territorio filtra el resto y lo elegido queda
  resaltado en ámbar con el resto atenuado, también por teclado
  en los gráficos y con el chip en la barra sin alto nuevo;
  pulsar lo mismo otra vez lo quita. «Filas» junto a cualquier
  cifra baja a sus registros en un detalle flotante opaco con
  buscador, orden, total real y muestra declarada, y al cerrar
  el foco vuelve a la cifra. Comparar enseña el delta, el
  porcentaje, «Antes …» entero, la palabra mejor o peor y una
  mini-tendencia con los mismos filtros. Componer (añadir,
  quitar, mover, duplicar, deshacer de sesión y guardar) no
  pierde el filtro ni el cruce puestos, y copiar un panel a otro
  proyecto lleva solo la composición, sin cifras ni selección.
  Al terminar de cargar se anuncia «Dashboard listo» y la ayuda
  de atajos recoge filtrar, bajar a filas y comparar.
- Re-QA del grupo 1: el error de recálculo ya no reaparece la
  banda de filtros de la vez anterior ni desplaza el lienzo.

## [0.11.110] - 2026-12-17

### Corregido

- Dashboard F3 grupo 1, cuatro parciales de la QA ciega sobre la
  0.11.109. Enter y Espacio sobre la × del chip «Filtro activo»
  ya lo quitan (antes solo el ratón). Al filtrar desde el mapa
  por una comunidad, el anuncio dice lo pulsado («Solo provincia
  = Andalucía»), no la primera provincia que la compone. Tras
  pulsar «Filtrar» en el mapa o una barra del desglose, el foco
  vuelve a ese botón ya repintado, nunca a BODY. El mensaje de
  error de recálculo flota sobre el lienzo: aparecer ya no
  desplaza las piezas.

## [0.11.109] - 2026-12-17

### Corregido

- Dashboard F3 grupo 1, estado de filtros y recálculo de
  afectadas, auditado en app real sobre la 0.11.108. Filtrar dos
  veces seguidas ya no deja las cifras del primer filtro: solo
  la última respuesta de recálculo manda. Si el recálculo falla,
  el filtro no se aplica: estado y cifras vuelven a los de
  antes, también al recargar. El autosave de filtros ya no
  repinta el lienzo entero al llegar antes que el recálculo: el
  resto no parpadea y la pieza manual ni se toca. El foco del
  rango se conserva al aplicar con Enter («1000» se repinta
  «1.000» sin perderlo) y el anuncio dice «Sin datos con los
  filtros puestos: 0 filas» cuando el filtro deja el panel
  vacío. Chip de cruce E1A elegido por Angel: ámbar en la barra
  de filtros, «Filtro activo: canal = Online ×», quitable en un
  gesto con el foco devuelto al primer filtro.

## [0.11.108] - 2026-12-17

### Corregido

- Dashboard F2, 4 parciales de la re-QA entera sobre la 0.11.107
  (30 puntos = 26 cumple + 4 parcial + 0 no cumple). La guía C
  sigue opaca y sin salida antes de Terminar (decisión de
  Angel), pero ya no tapa piezas no enseñadas: tarjeta ancha y
  baja sobre la zona de contexto y botón «Minimizar» que la deja
  en pastilla sobre el contexto sin salir de la guía («Mostrar»
  vuelve al mismo paso). Los nombres largos se acortan por el
  medio conservando el final que los distingue («Categoría
  extraordin… número 3» frente a «… número 1») en desglose,
  resumen y detalle, con el nombre entero en title y tabla
  exacta; el resumen del gráfico se lee entero, sin scroll
  interno que lo corte. El menú Traer nace anclado a su botón
  (340 px; solo Calcular conserva el ancho de propuestas). Al
  ordenar, el detalle y el anuncio dicen «ordenado por importe»,
  nunca el nombre crudo de la columna.

## [0.11.107] - 2026-12-17

### Corregido

- Dashboard F2, 9 parciales de la re-QA entera sobre la 0.11.106
  (30 puntos = 21 cumple + 9 parcial + 0 no cumple). Un día con
  horas y su última hora presente (00-23) ya no se declara
  incompleto ni se compara como tramo equivalente. «Otros» del
  top 10 se ve siempre en fila fija con su barra y las barras
  nombradas escalan entre ellas. El menú de categoría usa
  casillas proporcionadas y no tapa media pantalla. Sin columna
  temporal, Comparar ya no ofrece «periodo anterior». La guía C
  sigue opaca y sin salida antes de Terminar (decisión de Angel)
  y tapa menos lo no enseñado. En edición la comparación se lee
  entera y el rombo no pisa el texto. Con extremos y nombres
  largos el desglose enseña sus categorías y el detalle varias
  filas, con el nombre entero en title y tabla exacta. Los
  menús se reanclan a su botón tras el pintado. Cabeceras y
  alertas nombran en lenguaje de negocio («importe», no
  «importe_eur»), el anuncio ya no dice «.:» y los resúmenes de
  gráfico se leen a tamaño legible también en compacto.

## [0.11.106] - 2026-12-17

### Corregido

- Dashboard F2, defectos D1-D10 de la QA ciega entera sobre la
  0.11.105 (30 puntos = 16 cumple + 12 parcial + 2 no cumple).
  Las propuestas se abren ancladas al botón que las pide y
  acotadas a la ventana —ya no nacen recortadas por la
  izquierda— y una sola capa desplegable vive cada vez: el
  panel de categorías no queda abierto bajo propuestas. Esc
  devuelve el foco a quien abrió cada capa (propuestas, menús,
  procedencia, inspector y filtro de categoría), nunca al
  cuerpo de la página. Un reparto con nombres de categoría muy
  largos nace en lista legible con el nombre entero y su
  cifra, y el resumen visible acorta el nombre con «…» sin
  pisar la leyenda; el nombre entero sigue en la tabla exacta
  y la procedencia. Una media ya calculada por fila
  («precio_medio_eur», coste medio, precio unitario) se
  promedia y no se suma en indicador, tendencia, reparto ni
  total del detalle. Una salida ya ejecutada que sale con
  0 filas se explica como tal —«Salida ejecutada, 0 filas»— y
  no manda a ejecutar lo ya ejecutado. El armazón cabe entero
  a 1366×768 también cuando la barra envuelve o la banda
  «Falta R» está puesta, con la cabecera del detalle sin
  partir. La guía de primera visita, opaca y sin «Saltar»,
  busca en rejilla fina el sitio que menos piezas no enseñadas
  tapa y es más estrecha. La barra de edición es opaca y el
  inspector nace debajo de ella, sin tapar «Guardar y salir».
  La procedencia de la tendencia cuenta las filas que pasan
  los filtros puestos en todo el rango (120 de 431 con
  canal=Web). A 1024×640 la cabecera envuelve con todas las
  etapas alcanzables, las flechas laterales no pisan los
  filtros y estos envuelven sin recorte.

## [0.11.105] - 2026-12-17

### Corregido

- Dashboard F2, 5 parciales de la re-QA entera sobre la
  0.11.104. El detalle abre ordenado por su columna temporal
  («por fecha ↑» en el total) y la tabla compacta reparte el
  ancho por rol: la nota larga se lee envuelta entera, sin
  scroll horizontal. Una columna vacía en las filas miradas se
  declara —«vacio · vacía» en la cabecera y aviso con el
  número de filas— en vez de enseñarse sin decir nada. Con un
  solo día de datos ya no se habla de periodo incompleto ni de
  comparación equivalente sin anterior: «solo hay un día de
  datos, sin día anterior», también en tendencia, desglose y
  guía. En edición el título de la pieza ocupa su fila entera
  y no se trunca en tarjetas anchas ni en el mapa añadido.
  «Quitar propuesta» fuera de edición ya no abre sesión ni
  deja cambios sin guardar: guarda solo esa elección y la
  propuesta no vuelve al recargar; dentro de edición sigue
  siendo un cambio deshacible de la sesión. Sin R, la celda
  del lienzo se calcula sobre la primera pantalla del armazón:
  las piezas añadidas debajo ya no encogen el panel ni empujan
  el detalle fuera de la pantalla con la banda «Falta R».

## [0.11.104] - 2026-12-17

### Corregido

- Dashboard F2, defectos D1-D12 de la re-QA entera sobre la
  0.11.103. Si el panel ya trae «Mapa por comunidades» ninguna
  propuesta añade otro mapa, sea de la columna geográfica que
  sea. La guía de primera visita ya no recorta su progreso
  («Primera visita» entero) ni tapa la pieza de alerta: taparla
  pesa casi como tapar la destacada. La diferencia entre dos
  porcentajes se dice en puntos porcentuales («+1,8 pp
  (2,3 %)»), no como otro %. Con «otra categoría», «De dónde
  sale» declara las filas del resto y el detalle totaliza ese
  mismo resto, cuadrando con la cifra grande. El aviso de
  extremo y el de negativos siguen el filtro: fuera de lo
  mirado ya no se afirma que entran en las cifras. El catálogo
  dice «Mapa de calor: cómo cruzan dos categorías», que es lo
  que crea. La constante con una sola categoría trae su
  desglose declarado y no deja media pantalla vacía. En
  pantalla completa «Ver filas detrás» ya no se solapa con la
  etiqueta de la cifra. Añadir una propuesta o pieza lleva la
  vista a ella y la marca, en vez de nacer bajo el pliegue sin
  verse. Las categorías ausentes de lo mirado se declaran sin
  datos por nombre (Tienda y Teléfono en el último periodo de
  100.000 filas). En Dashboard la banda «Falta R» es el único
  aviso de R —el contador de cabecera no lo duplica— y cabe en
  una línea baja sin empujar el panel a largo. En edición el
  título de la pieza manda en su fila y la nota deja hueco al
  rombo de redimensionar.

## [0.11.103] - 2026-12-17

### Corregido

- Dashboard F2, defectos D1-D10 de la re-QA entera sobre la
  0.11.102. La propuesta «¿Mayor importe?» nace con agregación
  máximo: en la constante de 40 filas de 100 enseña 100, no la
  suma de 4.000. «Borrar todo», panel blanco con cambios,
  cambiar de pestaña editando, borrar panel y restaurar versión
  confirman con diálogo propio opaco, sin `confirm()` nativo,
  que bloqueaba el hilo principal en Chromium sin gestor de
  diálogos. El anuncio de aplicar ya no dice «comparando» con
  «Todo (sin comparación)» y concuerda «1 pieza recalculada».
  El resumen del reparto cuenta también las categorías sin
  datos («20 categorías (1 sin datos)») y una sola comunidad se
  declara única, no mayor y menor a la vez. «De dónde sale»
  declara las filas de la cifra («La cifra sale de 23 filas de
  las 283 de la salida»). El icono de pantalla completa entra
  y sale sin cambiar de pieza. La guía elige el sitio que
  menos tapa —la destacada pesa diez veces— sin cubrir la
  tendencia, y los títulos compactos ya no se recortan por
  arriba. La banda sin R cabe en una pantalla a 1366×768
  también con 100.000 filas, su enlace oficial CRAN sigue el
  sistema del servidor (Windows, macOS o Linux) y «Comprobar
  R» avisa una sola vez junto al botón. En oscuro «Oscuro» se
  lee entero y el texto inferior de indicador y alerta no se
  corta; las notas largas del detalle llevan su texto completo
  en el título de la celda. El perfil separa utilizable de
  sana: una columna con filas descartadas al ejecutar ya no
  figura sana —la alerta nombra «fecha» (13) e «importe» (13)
  en la rota de 26 de 80—, pero sus cifras del resto se
  siguen enseñando declaradas en rojo.

## [0.11.102] - 2026-12-17

### Corregido

- Dashboard F2, defectos válidos de la QA entera sobre la
  0.11.101. El periodo incompleto se compara con el tramo
  equivalente del anterior (1-16 dic contra 1-16 nov; lunes
  contra lunes), nunca contra el periodo completo: el recorte
  ya no declara «Caída fuerte −73 %» ni en el indicador ni en
  la alerta, y si el anterior está recortado por el inicio de
  los datos se declara sin comparación fiable. Los datos por
  horas tienden por hora (día por horas) y se comparan día
  contra día equivalente. La dimensión principal es la que más
  varianza de la medida explica (eta² ajustado), no un canal de
  valores parecidos. Salud: huecos ≥20 % avisan en cualquier
  columna que alimenta o se propone, las filas repetidas
  exactas y los negativos en dinero/volumen avisan contando tal
  cual, y no se propone el mayor de una fila sobre una medida
  con huecos o negativos. La guía avanza con Enter/Espacio
  (opaca, sin «Saltar», como decidió Angel), los títulos de
  propuestas ya no quedan tras la guía cuando la persona abre
  el desplegable, y «Ver filas detrás» flota en flujo sin tapar
  la nota del indicador a 1366×768. Velocidad con 100.000
  filas: listar salidas ya no carga las filas para metadatos,
  vías rápidas de número/booleano y de fila guardada; abrir el
  Dashboard baja de ~5,5 s a ~3,1 s medidos en local.

## [0.11.101] - 2026-12-17

### Corregido

- Dashboard F2, parciales F2-4 y Extra de la QA entera sobre
  la 0.11.100: con la banda de persistencia larga en 2 líneas
  (periodo Todo; categoria = Hogar; importe desde 150;
  buscador del detalle «Sevilla»; comparar con Alimentación)
  la tarjeta ¿% pagado? medía 70 px de alto útil frente a 76
  de contenido y la segunda línea de la nota se cortaba. El
  texto de la banda era texto suelto en el flex y «Entendido»
  envolvía a una segunda fila de botones (banda de 58 px);
  ahora el texto envuelve en su hueco flexible y los botones
  quedan en su fila sea cual sea el largo de la banda (36 px
  en el caso QA, panel en una pantalla a 1366×768). La nota
  compacta lleva su propio tamaño e interlineado en vez de
  heredar los 16 px del cuerpo. Y como red para cualquier
  banda o combinación de filtros: si una tarjeta compacta
  recorta su contenido, la celda sube lo justo y el panel
  crece declarado largo en vez de esconder texto.

## [0.11.100] - 2026-12-17

### Corregido

- Dashboard F2, parciales F2-4 y Extra de la re-QA entera sobre
  la 0.11.99 (28 cumple + 2 parcial + 0 no cumple): con la banda
  de persistencia «De la vez anterior» puesta y comparación
  contra otra categoría, la tarjeta indicador bajaba a 76 px y
  la tercera línea de la nota («Cifra de categoria = Hogar.»)
  se cortaba a mitad. La comparación por categoría ya no repite
  «categoria = Hogar frente a categoria = …» (de quién es la
  cifra lo dice la nota y la frase entera sigue en title y
  procedencia), comparación y nota fluyen como un solo párrafo
  en compacto en vez de nota en tercera línea, y la banda de
  persistencia va como última fila de filtros a todo ancho en
  vez de envolver a dos filas con sus botones robando alto al
  lienzo; controles de filtro a 26 px en pantalla baja, sobre
  el mínimo de 24.

## [0.11.99] - 2026-12-17

### Corregido

- Dashboard F2, 9 parciales de la re-QA entera sobre la
  0.11.98 y 2 observados: el lienzo compacto entra siempre
  que la pantalla no da la celda completa (a 1366×768 sin
  banda de falta de R la celda salía a 57 px, no compacta, y
  cortaba nota del indicador, mapa, detalle, top 10 y pocas
  filas; la página además medía 777-778 px de alto), con
  reserva de pie y top absoluto al salir de edición, sin
  aviso «Panel largo» heredado; desglose de más de 6 filas
  en dos columnas también fuera de compacto; leyenda,
  desglose, mapa y botones pequeños a 24 px como mínimo
  (WCAG 2.2 AA); ayuda ⓘ visible en la barra del Dashboard
  con su tema, no el de Proyectos; al volver al Dashboard
  se re-anuncia lo que sigue puesto (periodo, filtros,
  comparación y buscador del detalle) como guardado
  automático, el estado lo dice («Guardado automático de
  filtros») y «Quitar filtros» limpia también buscador y
  orden; separador de miles en Proyectos («100.000 filas»)
  y Escape cierra el catálogo de piezas.

## [0.11.98] - 2026-12-17

### Corregido

- Dashboard F2, 15 parciales de la re-QA entera sobre la
  0.11.97: los resúmenes visibles nacen cortos del productor
  (la frase entera sigue en aria, procedencia y vista
  ampliada) y ningún max-height recorta comparación, resumen,
  mapa, alerta ni top 10 en la tarjeta compacta; la celda de
  la rejilla se recalcula con el alto real al asentarse
  contexto, filtros y banda de falta de R, que ahora va en
  una fila; el mapa crece, su lista de territorios enseña
  Ver/Filtrar sin recorte y el top 10 enseña sus 11 filas en
  dos columnas; con 5 filas la tabla se ve entera; el orden
  y el buscador del detalle sobreviven a aplicar filtros y a
  volver; un solo nombre para el mapa («¿Dónde pasa? Mapa
  por comunidades») en pieza, propuestas, guía y catálogo, y
  títulos-pregunta en todas las piezas; la columna rota ya
  no es medida ni se suma en el detalle; contraste AA en
  marca de actualización, leyenda y paleta de gráficos en
  claro y oscuro; al volver se anuncian los filtros de la
  vez anterior con «Quitar filtros» y el objetivo se
  selecciona al enfocar para no concatenarse; salir sin
  guardar confirma en diálogo propio sin bloquear la página.

## [0.11.97] - 2026-12-17

### Corregido

- Dashboard F2, defectos de la QA entera sobre la 0.11.96:
  comparar contra un objetivo aplica al indicador de la medida
  y declara que el resto sigue frente al periodo anterior; la
  comparación del indicador ya no desaparece por el aviso de
  extremo, y ese aviso se acota a las piezas y subconjuntos
  donde el extremo está de verdad; el desglose mira el mismo
  subconjunto de categoría y rango que el total; la cabecera de
  cada pieza reserva sitio a «De dónde sale» y pantalla
  completa sin tapar leyenda, primera barra ni alerta; Enter
  ordena el detalle una sola vez; el mapa de calor sigue
  propuesto tras añadir el mapa y las propuestas aceptadas se
  recalculan con periodo y filtros vigentes; la guía ya no
  habla de periodo anterior sin fecha ni con todo el periodo;
  «notas» casi vacía es texto de detalle y «Modificar» no
  ofrece columnas rotas; 100.000 filas se escribe con separador
  de miles y el arranque perfila por valores distintos; el mapa
  titula el nivel que enseña y usa un solo nombre por
  territorio; la procedencia dice el estado vigente en llano
  sin «ultimo» ni «None»; periodo, comparación, objetivo y
  categoría llevan etiqueta accesible; cambiar solo filtros ya
  no crea versiones duplicadas en el historial ni una
  comparación incompleta envenena el guardado; el icono de
  pantalla completa sale de la vista ampliada; una pieza de
  tipo inventado se pinta como aviso en su hueco sin rechazar
  el panel; y el resumen del top 10 ya no trata «Otros» como
  una categoría. La guía C flotante sin «Saltar» y los
  desplegables opacos se mantienen por decisión de Angel.
  Parcial no es corregido: la QA ciega decide el cierre.

## [0.11.96] - 2026-12-17

### Corregido

- Dashboard F2, parciales QA grupo 6 sobre la 0.11.95: al
  teclear en «Importe desde» y pulsar «Importe hasta» el primer
  clic ya no se pierde ni el foco cae en el cuerpo de la página,
  y Tab desde «desde» llega a «hasta» también con el rango
  invertido para poder corregirlo (el error se sigue anunciando
  junto al campo); recalcular en edición con un mapa de calor
  vacío o de una sola cifra ya no da el error de gradiente de
  canvas, y la escala Menos/Más del calor ya no tapa las
  etiquetas de columna; sin R, el propio dashboard enseña la
  banda ámbar «En espera: falta R» con el enlace oficial de
  CRAN y «Comprobar R» y la cabecera ya no dice «Sin avisos» a
  secas, y la pieza en espera de R se puede añadir desde el
  catálogo «Añadir una pieza» (ámbar, sin cifra inventada); y
  con latitud/longitud el tercer indicador ya no es «Media de
  latitud», vuelve a la medida que manda. Esc de pantalla
  completa en headless y un equipo limpio sin R siguen sin
  verificar: huecos declarados, no dados por buenos.

## [0.11.95] - 2026-12-17

### Corregido

- Dashboard F2, parciales QA grupo 6: al tabular dentro de «De
  dónde sale» el foco circula en el diálogo y al cerrar vuelve a
  un control vivo, nunca cae en el cuerpo de la página; latitud y
  longitud proponen «Dónde pasa: mapa de puntos» con su resumen y
  tabla exacta, y dos dimensiones legibles proponen el mapa de
  calor, cuya conclusión ya nombra la celda mayor y la menor con
  sus cifras; la pieza en espera de R se ve en ámbar en el
  dashboard con el enlace oficial de CRAN y «Comprobar R» (también
  el aviso sin contraste dentro de la pieza); y la frase de
  periodo incompleto se lee entera en el indicador y la
  tendencia, también en semana («la semana termina») y año («el
  año termina»), sin depender de que haya caída.

## [0.11.94] - 2026-12-17

### Añadido

- Dashboard F2, grupo 6 accesibilidad y verificación (G6A):
  foco visible grueso ámbar en todo el dashboard, nunca
  recortado por las tarjetas; títulos sin saltos (H1 etapa,
  H2 panel, H3 pieza, H4 detalle); cada gráfico enseña su
  resumen textual visible con la conclusión en llano y el
  botón «Ver cifras exactas en tabla»; el canvas de cada
  gráfico lleva rol y etiqueta con título, resumen y dónde
  están las cifras exactas; las etiquetas «desde/hasta» del
  filtro de rango nombran la medida; y el aviso de periodo
  incompleto concuerda («la semana termina», «el mes»,
  «el año»). El estado sin R se verifica en entorno separado
  simulando la detección por PATH/entorno, sin desinstalar R:
  tarjeta breve con enlace oficial de CRAN y «Comprobar R»,
  y el dashboard funciona sin R.

## [0.11.93] - 2026-12-17

### Corregido

- Dashboard F2, parciales QA grupo 5: «Nuevo panel en blanco» ya
  no se crea en el servidor al abrirlo —vive solo en la sesión,
  se crea al pulsar «Guardar» y «Salir sin guardar» lo retira y
  vuelve al panel anterior—; el inspector de procedencia entra
  entero a 1366 px; el icono de pantalla completa de los
  indicadores entra (ratón, Enter y Espacio) y sale devolviendo
  foco y hueco; y al cambiar la medida en «Modificar» el formato
  se ajusta a la nueva cifra con aviso (unidades ya no heredan
  el € de importe).

## [0.11.92] - 2026-12-17

### Añadido

- Dashboard F2, grupo 5 edición y procedencia (G5A decidida por
  Angel): inspector flotante opaco adaptativo, coherente con la
  propuesta C, con medida, agregación (suma, media, conteo, mayor
  y menor), formato, comparación (periodo anterior, objetivo o
  ninguna), título automático o manual y procedencia en un solo
  sitio. Aplicar recalcula solo la pieza y queda como cambio sin
  guardar de la sesión; guardar el panel es explícito, sin
  guardado automático, y deshacer sigue valiendo en la sesión.
- «De dónde sale» como botón en cada pieza (ratón, Enter y
  Espacio) que abre la procedencia regenerada con la receta y los
  filtros de hoy, con su tabla exacta, sin mover la pieza.
- «Nuevo panel en blanco» y «Borrar todo y empezar en blanco» a la
  vista en el menú Editar y en el inspector; borrar todo se hace
  dentro de la sesión, se deshace y no toca el servidor hasta
  guardar.
- Pantalla completa: salir con el icono, con el botón o con Esc
  devuelve la pieza a su hueco y el foco al icono.

## [0.11.89] - 2026-12-16

### Corregido

- Grupo 4 visual, parciales QA: comparación y resumen del
  indicador enteros sin elipsis, botón de filas sin recorte y
  guía recolocada junto a la pieza al nacer el panel.

## [0.11.88] - 2026-12-16

### Corregido

- Dashboard F2, grupo 4 visual (propuesta C decidida por Angel):
  visita guiada en ventana flotante opaca que se mueve y adopta
  forma según el paso y la pieza señalada, serie breve con
  Siguiente y sin saltar inmediato ni con Escape; texto con las
  fechas reales o sin periodo inventado; desplegables y ayuda
  pedida en ventanas flotantes opacas acotadas; títulos,
  comparación y contexto sin truncar.

## [0.11.87] - 2026-12-16

### Corregido

- Dashboard F2, grupo 3 parciales QA: mapa legible en tarjeta con
  nombres, profundizar/filtrar con ratón y teclado, cruce por
  territorio agregado válido al guardar, todas las piezas siguen
  rango/categoría/periodo también tras aceptar propuestas o crear
  desde catálogo, aviso de extremo primero y alerta legible.
- Dashboard F2, grupo 3 semántica/salud: valores extremos e
  imposibles de negocio (p. ej. −999) se avisan incluidos tal cual
  sin marcar negativos normales; notas de texto libre van a detalle
  sin alerta roja; mapa geográfico real de España por comunidad,
  provincia y municipio con límites IGN CC BY 4.0 versionados,
  códigos INE, no reconocidos visibles y tabla accesible; catálogo
  manual con línea, barras, anillo, apiladas, dispersión, mapa y
  mapa de calor desde columnas compatibles; top 10 y dispersión
  dicen la verdad al filtrar.
- Dashboard F2, grupo 2 (2 parciales de teclado): salir del rango
  de importe con Tab ya no pierde el foco al recalcular —se guarda
  y el foco pasa al siguiente control, y con rango inválido queda
  en el campo con el error— y aplicar con Enter conserva campo,
  valor y cursor; Enter sobre la cabecera de columna del detalle
  ordena igual que Espacio y ratón, sin ordenar dos veces.

## [0.11.69] - 2026-12-16

### Corregido

- Dashboard F2, grupo 2 cifras/filtros: el filtro de categoría abre
  con ratón, Enter y Espacio y no se cierra al marcar; el rango de
  importe acepta formato español y un solo lado, conserva lo tecleado
  y explica lo inválido sin filtrar; Filas y el resto de indicadores
  siguen de verdad categoría/rango; comparar con otra categoría es
  la elegida (o el resto, si no hay elegida) frente a ella en todos
  los indicadores, nunca el total que la incluye; el buscador del
  detalle busca en todas las filas filtradas (no en la muestra) con
  total coherente y las columnas se ordenan por tipo con aria-sort;
  con pocas filas el panel nace en «Todo» con la tabla completa y
  cualquier recorte por filtros se declara con cómo quitarlo.

## [0.11.68] - 2026-12-16

### Corregido

- Dashboard F2, grupo 1 guardado/estado: cambiar de proyecto limpia
  lienzo, contexto, propuestas y guía y descarta respuestas viejas;
  aceptar o quitar propuestas entra en sesión de edición sin guardar
  solo, y el historial no duplica versiones idénticas ni habla de
  guardado automático.

## [0.11.67] - 2026-12-16

### Corregido

- Dashboard F2, corrección de la QA ciega sobre 0.11.66
  (30 = 12 cumple + 15 parcial + 3 no cumple, 18 defectos; F3
  sin avanzar; cierre pendiente de nueva QA ciega): pantalla
  completa limpia sin solapes ni procedencia flotante, periodo
  y objetivo recordados al ir a Proyectos y volver, indicadores
  sin botones encima del texto, desglose compacto de una línea
  por nombre, «Otros» siempre al final, total de lo filtrado
  entero (no de lo que cabe en pantalla), caída fuerte con
  alerta y «ámbar» con tilde, comparación que no salta el mes
  vacío, detalle con nota, porcentaje y año en formato español,
  ciudad geográfica como mapa (barras ordenadas, sin fingir el
  mapa), propuestas de nota, porcentaje y año junto al importe,
  guía pegada a la pieza que señala, foco de Tab que no se
  pierde, sin «Guardando…» encubierto al abrir o saltar la guía
  y estado de R coherente entre cabecera y Ajustes.

## [0.11.66] - 2026-12-16

### Corregido

- Dashboard F2, arreglos de la QA ciega última vuelta sobre
  0.11.65 (30 = 8 cumple + 19 parcial + 3 no cumple, defectos
  D1-D12; F3 pausada, sin avanzar): nota, porcentaje y año ya no
  se suman (media, % y año más reciente), el dinero lleva €, el
  último periodo incompleto avisa, sin % de variación con
  anterior cero o negativo, tendencia sin recorte silencioso y
  con formato español, propuestas sin duplicar la geográfica ni
  dispersión inútil, fecha con huecos que avisa, total visible
  solo con medidas sumables y alertas coherentes entre cabecera
  y pieza (caída y semáforos, también «% devuelto»). Desglose
  legible en lista con nombre entero a 1366×768 (9 y 20
  categorías, «Otros» en su sitio), filtros sin scroll
  horizontal con Comparar visible, detalle con más filas,
  procedencia flotante sin tapar la cifra, guía en el flujo con
  el foco dentro y sin tapar «Que me avise», y los modales ya no
  dejan menús abiertos detrás. Edición: quitar sin confirmación
  si hay deshacer, mover y redimensionar con el teclado,
  «Modificar» sin guardar todo el panel ni cerrar el deshacer,
  guardar conserva el periodo y cambiar un filtro no
  autoguardada el panel; el objetivo de comparación ya no se
  convierte en 0. Cabecera con «actualizado hace…», lenguaje de
  negocio sin columnas crudas y apertura que dice «Trabajando»
  en el momento. Parcial no es corregido: el cierre lo da la
  QA ciega posterior hasta 0/0/0.

## [0.11.65] - 2026-12-16

### Corregido

- Dashboard F2, última vuelta sobre los 16 parciales de la re-QA
  ciega final4 (F3 pausada, sin avanzar): perfilado en raíz —la
  nota libre de un solo valor ya no es categórica útil, el
  producto largo repetido sí es dimensión top 10 con sitio
  (6×4) e `id_venta` ya no es dinero—; salud mínima —el importe
  roto encabeza la alerta y la cabecera diciendo que no hay
  total, y la categoría exactamente 50 % vacía ya no es sana ni
  manda como desglose—; detalle que pinta las filas que caben y
  cuenta las visibles reales; guía con foco visual en cada paso
  (también el último) colocada sin tapar lo que explica;
  objetivos de 44 px en menús flotantes, propuestas, filtros y
  summaries de pieza, enlace de R de 44 en cualquier contexto y
  atajos por bancos con summary de 44; marca «Actualizando…»
  visible sin tapar el botón de pantalla completa. Parcial no
  es corregido: el cierre lo da la QA ciega posterior.

## [0.11.64] - 2026-12-16

### Añadido

- Dashboard F3, interacción (Bloque 5): el armazón trae filtro de
  categoría (la dimensión que más explica) y de rango (la medida)
  junto al de periodo, cada uno declarando sus piezas afectadas.
  Cambiar un filtro recalcula solo las afectadas, marcadas
  «Actualizando…» con aria-busy mientras el productor responde; el
  resto del lienzo no se repinta ni parpadea. Pulsar una barra, un
  tramo del anillo o un punto de la tendencia filtra el resto (la
  pieza pulsada sigue enseñando su reparto; chip «Solo …» para
  quitarlo). «Ver los registros detrás» baja de cualquier indicador
  a sus filas con los mismos filtros, y la suma del detalle cuadra
  con la cifra. Comparar en un gesto: contra el periodo anterior,
  contra un objetivo (solo la cifra principal) o contra otra
  categoría. Modificar desde el productor (diferido de F1): la
  pieza enviada del banco se edita en el banco o se actualiza desde
  él sin teclear la cifra. El estado de interacción se guarda con
  el panel; ninguna cifra pintada se guarda.

## [0.11.63] - 2026-12-16

### Corregido

- Re-QA ciega final4 F2 + testeo sobre la 0.11.62 (30 puntos =
  14 cumple + 16 parcial + 0 no; D8 móvil fuera de la definición
  canónica). El detalle se lee: la celda de lectura usa el alto
  disponible de la pantalla (gráficos con alto útil, no 93 px con
  medio lienzo en blanco), filas con aire y buscador coherente
  («se enseñan N» cuenta las visibles reales). Etiquetas enteras:
  anillo con leyenda de nombre completo, cifra y %, y top 10 en
  barras horizontales siempre, sin «Producto 00 edi…». El top 10
  con «sin valor» nombra 10 valores con nombre (el cubo va aparte)
  o se titula veraz si el periodo trae menos, y las categorías de
  nombre largo que se repiten son dimensión con desglose y
  propuesta top 10 en 8×4. La tendencia rellena el mes sin filas
  con hueco nulo avisado por su nombre y la línea no lo puentea.
  Objetivos de 44 px: buscar en el detalle, «Saltar al contenido»
  y descargar R en la cabecera. Deshacer revierte el
  redimensionado entero (un gesto, una foto de antes de empezar).
  La alerta del hueco dice que entra como «sin <columna>» para que
  el total cuadre, sin contradecir el desglose, y la guía resalta
  la pieza por dentro, donde la rejilla no lo recorta.

## [0.11.62] - 2026-12-16

### Corregido

- Re-QA ciega final3 F2 + testeo sobre la 0.11.61 (30 puntos =
  21 cumple + 9 parcial + 0 no). El desglose ya no omite los
  vacíos en silencio: cubo «sin <columna>» con su suma, para que
  el reparto cuadre con el indicador y el % salga sobre el total.
  La tendencia etiqueta siempre el primer y el último punto. El
  detalle cuenta las filas visibles reales medidas en la pieza,
  no las pintadas bajo el recorte. El top 10 (y las etiquetas
  largas) se pinta en barras horizontales: en Todo ya no queda
  un gráfico vacío. Sin truncados ni solapes: selector de
  proyecto con sitio para el nombre entero, título de pieza en
  edición con ancho y título completo, etiquetas del modal
  Modificar en su línea y tabla completa en pantalla completa en
  el flujo, sin columnas partidas. Botones de edición de 44 px,
  también en densidad compacta. Redimensionar o mover marca
  «Cambios sin guardar» de verdad, y los modales del dashboard
  ya no se apilan: abrir uno cierra los demás.

## [0.11.61] - 2026-12-16

### Corregido

- Re-QA ciega final2 F2 + testeo sobre la 0.11.60 (30 puntos =
  18 cumple + 12 parcial + 0 no). Categoría única con más de 20
  valores (Cat01…Cat25, una fila por categoría) es dimensión de
  alta cardinalidad con desglose top 10 y «Otros» en ancho
  legible, no identificador ni texto sin desglose. El detalle
  pinta las filas que caben y su total cuenta esas filas
  pintadas; «Ver todas» vive en la fila de herramientas sin
  tapar la columna de notas, que se lee entera. La guía de
  primera visita es una tarjeta clara en la esquina, sin fondo
  atenuado sobre la pantalla compuesta. Visual sin truncar:
  etiquetas de barras enteras, anillo con letra legible y la
  comparación del indicador en su línea. La propuesta aceptada
  compacta en pantalla (celda menor con letra legible) en vez
  de nacer debajo con aviso de panel largo, y ese aviso ya no
  estrecha la barra. Botones parejos de 44 px, incluido el icono
  de pantalla completa. En edición la barra de cada pieza es
  compacta y la celda crece: cifra y botones enteros. El modal
  de versiones se cierra al salir de edición y no tapa la vista
  ampliada; el aviso de copia creada desaparece al deshacer o
  salir sin guardar. Con R listo la tarjeta dice solo eso, en
  breve, sin el texto de falta de R debajo. El desglose con
  periodo caducado ya no se contradice nombrando ese periodo.

## [0.11.60] - 2026-12-16

### Corregido

- QA ciega final F2 + testeo sobre la 0.11.59 (30 puntos = 13 cumple
  + 17 parcial + 0 no; 14 defectos). 1: redimensionar funciona, el
  asa se ve siempre editando (sin autoHide, que la dejaba en 0×0) y
  agarra por esquina, lado y base. 2: semana por días y día por
  horas nacen con tendencia, y la comparación de rangos cortos va
  semana a semana. 3: fecha e importe rotos dan alerta roja; el
  perfilado los declara temporal y medida rotas, no texto sano ni
  identificador que contar, y «cliente» con códigos C00–C29 es
  identificador. 4: cardinalidad mayor de 20 es top 10 con «otros»
  en barras según la columna entera, nunca anillo. 5: las propuestas
  se calculan con todo el periodo y su motivo lo declara; al
  añadirlas siguen el filtro. 6: compactar refluye sin truncar
  comparaciones, alerta ni detalle (suelo de celda legible y panel
  largo declarado si no cabe), y el detalle trae buscador y total de
  lo visible. 7: en edición las cifras y su comparación se ven sin
  scroll interno. 8: R dice lo mismo en el banner y en Ajustes, con
  una sola secuencia de comprobación. 9: botón «▶ Ejecutar
  transformación» en el propio Dashboard cuando falta ejecutar.
  10: procedencia de cabecera entera, fechas en llano y hora de
  Europe/Madrid también en «Guardado». 11: el aviso de «sin guardar»
  desaparece al guardar. 12: la pestaña «Resumen» no se duplica tras
  terminar la guía. 14: plurales («1 fila», «1 hueco»), media con
  denominador declarado y proporción booleana con semáforo y sus
  umbrales en la pieza.

## [0.11.59] - 2026-12-16

### Corregido

- Testeo de Angel en Windows sobre la 0.11.56, antes de F3. Extra:
  en los tres caminos, el botón principal y «Partir con un ejemplo»
  van al mismo nivel visual (parejos, ninguno sobresale), y en el
  proyecto activo «Abrir proyecto» y «Repetir con archivo nuevo»
  también. Punto 1 (aviso de ejecutar y disponibles tras ejecutar):
  correcto, sin cambio. 2: la primera visita es ahora la guía
  superpuesta típica —fondo atenuado, pieza destacada en cada paso,
  «Paso X de 4» con Anterior/Siguiente/Saltar y texto corto— en vez
  de la barra en el flujo que confundía. 3: al editar aparece una
  barra de edición visible (nombre, vista, zoom, añadir, propuestas,
  restaurar versión, guardar) y «Modificar» cambia las cifras desde
  la edición: indicador, gráfico, tabla, texto y alerta propios, y
  en las piezas del arranque otra medida u otra columna con
  recálculo real desde la salida al aplicar. 4: las propuestas se
  ven sin abrir menús, con botón «✦ Propuestas según tus datos (n)»
  en la barra principal y en la de edición. 5: arrastrar y
  redimensionar confirman en la barra («sin guardar» hasta Guardar);
  duplicar crea la copia debajo de la original, seleccionada,
  resaltada y con aviso de dónde quedó; deshacer solo vale dentro
  de la sesión de edición actual, sin guardado automático mientras
  se edita, al guardar se cierra el deshacer y para volver atrás
  está «Restaurar una versión pasada»; salir de editar guarda y la
  vista normal no deja la sesión abierta (también «Salir sin
  guardar», con confirmación). 6: pantalla completa entra y sale
  con el mismo icono, con botón «Salir de pantalla completa (Esc)»
  y vista ampliada detallada con texto («En detalle»); atajos de
  teclado por bancos (General, Trabajo, banco de construcción y
  Dashboard, con Ctrl+S para guardar la sesión) en Ajustes y ayuda.
  7: R funciona y su tarjeta de instalación queda breve y clara
  —estado, tres pasos y botones, sin el texto largo— también en el
  aviso del banco, manteniendo enlace oficial de CRAN y «Comprobar
  R» y sin instalación automática.

## [0.11.58] - 2026-12-16

### Corregido

- Re-QA ciega F2 iter4 del Dashboard (parciales 4, 8, 18 y 19): el
  select de periodo marca su caducado («ene 1999 (caducado)») con
  las opciones vivas regeneradas desde los datos, y una selección
  guardada fuera de las opciones conserva el filtro y su receta
  declarando que se enseña todo, sin degradarse a aviso «mal
  formada»; la frase del detalle con periodo caducado dice «filas
  de todo el periodo» y la alerta menciona el caducado; a
  1366×768 con 9 piezas la comparación va en una línea, la
  tendencia enseña unas seis etiquetas enteras, el top 10 lleva la
  cifra encima de cada barra con el plot entero, el detalle
  muestra 3 filas y la pestaña del panel y «De dónde sale» se leen
  enteros; y el menú Editar en edición cabe sin scroll interno,
  con Repetir visita, Borrar todo y Borrar panel visibles.

## [0.11.57] - 2026-12-16

### Corregido

- Re-QA ciega F2 iter3 del Dashboard (D1-D8): el contexto, la guía
  y las propuestas siguen a la salida del panel que se mira (el
  servidor manda el arranque de cada salida) y la guía no reaparece
  al volver a un panel que ya la hizo ni tras borrarlo todo; un
  periodo guardado que ya no existe se declara caducado en filtro,
  indicadores, desglose y detalle en vez de caer en silencio a
  «todo», y «Sin filtrar» ya no duplica a «Todo»; el texto corto
  que se repite con más de 20 valores es dimensión de alta
  cardinalidad con top 10 y «otros», no identificador; «Deshacer»
  vive visible en la barra también en lectura; a 1366×768 el eje Y
  no se solapa, el botón de pantalla completa no tapa la cabecera
  del detalle, la alerta se lee entera sin scroll interno y la
  nota del mapa no se corta; con 9 piezas la rejilla compacta
  descontando su margen y cabe en una pantalla; las frases son
  veraces y con su plural («1 fila», sin «del periodo» sin columna
  temporal, verde que solo nombra lo que existe, huecos de una
  dimensión propuesta avisados); y la salida mínima fecha+importe
  propone «Mayor importe» para que la guía tenga acción real.

## [0.11.56] - 2026-12-16

### Corregido

- Re-QA ciega F2 iter2 del Dashboard (D1-D9): con muestra guardada
  la comparación ya no se inventa contra la muestra; un periodo sin
  valores se declara «Sin datos» (indicador, desglose y tendencia
  con hueco, no cero ni −100 %); el perfilado no suma lo que no es
  medida (identificador repetido se cuenta distinto, año es
  dimensión y porcentaje se promedia, sin dispersión contra un id);
  la propuesta de cambiar desaparece al aplicarla; a 1366×768 la
  cabecera compacta, el contexto y el filtro enteros, la pestaña
  legible y el menú Calcular con las propuestas a la vista; la
  columna temporal rota se declara rota (contexto, comparación y
  guía), no inexistente; con varias salidas finales todas se
  mencionan y se puede componer desde cualquiera en «Calcular»; la
  tendencia declara en su pieza que enseña todo el rango y el
  filtro no la recorta; y el camino completo con 20.000 filas baja
  de 8,5 s a menos de 1 s sin BD ni red (fechas ISO y números por
  vía rápida, parseado una vez por perfil y sin recargar filas ni
  reperfilar al pintar).

## [0.11.55] - 2026-12-16

### Corregido

- QA ciega F2 del Dashboard (D1-D9): el vacío ya no suma 1 en
  tendencia ni desglose; el detalle de volumen declara muestra y
  total; los datos rotos alertan (filas descartadas al ejecutar y
  columnas casi vacías) y el contexto lo dice; la comparación no
  inventa anterior (sin temporal, un solo periodo o todo el
  periodo lo declaran, y la variación 0 es neutra); las propuestas
  no duplican columnas y siguen las reglas (geográfica a mapa,
  más de 20 valores a top 10 con «otros», identificador a contar
  distintos), con la aceptada en pantalla compactando; cabeceras
  más bajas a 1366×768, procedencia sin solapar, detalle con más
  filas, guía en el flujo con texto según los datos y acción final
  siempre, menú Calcular acotado a la pantalla y anillo con
  cifras; compactación completa al borrar; desactivar una cuenta
  durante una revisión del programador sin ejecución ya no da 409
  según el instante.

## [0.11.54] - 2026-12-16

### Añadido

- Dashboard F2, arranque dinámico: la primera pantalla nace compuesta
  desde las salidas finales del proyecto. Se perfila cada columna
  (temporal, categórica, numérica, booleana, geográfica, identificador
  o texto libre, con cardinalidad, rango de tiempo, salud mínima y
  volumen) y se compone el armazón siempre presente: contexto con
  periodo y frescura, filtro de tiempo con comparación, indicadores,
  tendencia (o desglose principal sin columna temporal), desglose por
  la dimensión que más explica, tabla de detalle y alertas, más
  propuestas según los datos aceptables, quitables o cambiables.
  Primera visita guiada sobre la pantalla ya compuesta, sin preguntas
  previas, saltable y repetible, que construye el primer resultado;
  libertad total de borrarlo todo y empezar en blanco. Sin datos, el
  estado vacío enseña el primer paso y no finge cifras. Las piezas del
  arranque guardan solo su receta y la cifra se recalcula al cargar
  desde la salida, con su procedencia a un clic.

### Cambiado

- Dashboard como mapa visual de la información: lo visual prima sobre
  lo textual, los datos valiosos en la primera pantalla sin scroll de
  cabeceras y Editar, Calcular y Traer en desplegables flotantes
  translúcidos sobre el mapa.

### Corregido

- Pendientes del punto 9 de F1: duplicar una pieza ya no empuja a las
  demás (busca hueco libre) y al borrar se compacta el hueco; las
  pestañas de paneles y las plantillas caben a 1366×768; el mensaje
  con el título del panel anterior ya no se hereda al cambiar de
  panel o de proyecto.

## [0.11.53] - 2026-12-16

### Corregido

- QA ciega del Dashboard F1 (iteración 4): las plantillas Resumen,
  Historia y Centro de mando caben en una pantalla también a
  1366×768, con cabeceras y celdas compactas y la cifra, su
  comparación y las alertas visibles sin scroll; el panel libre
  largo sigue declarándolo. El aviso de «Panel largo» ya no se
  hereda al pasar a un panel en blanco o corto. Al modificar un
  indicador a porcentaje la cifra se lee con separador de miles
  («1.234,5 %») desde el primer momento y el lienzo se repinta con
  lo normalizado por el servidor al guardar.

## [0.11.52] - 2026-12-16

### Corregido

- QA ciega del Dashboard F1 (iteración 3): modificar un indicador en
  formato número o porcentaje ya no lo destruye (la moneda solo viaja
  con formato moneda). La barra de filtros pinta cada filtro según su
  tipo: rango con desde/hasta y límites, categoría con casillas para
  varias selecciones y aviso visible si el filtro está roto. El
  gráfico sigue el zoom y el hueco de su pieza. Las plantillas de
  panel traen lo que promete su descripción (resumen con cifras,
  tendencia y detalle en una pantalla; historia con su capítulo de
  detalle; mando con alertas y semáforos primero) y un panel libre
  que crece más de una pantalla lo declara en la barra. Una pieza
  bloqueada tampoco se puede borrar sin desbloquearla primero.

## [0.11.51] - 2026-12-16

### Corregido

- QA ciega del Dashboard F1 (iteración 2): el panel activo queda
  ligado a su proyecto, así el panel por defecto de un proyecto ya
  no contamina otro al cambiar en pleno guardado automático. Editar
  mientras «Duplicar pieza» espera un guardado en curso ya no pierde
  la edición: el vaciado guarda también lo editado durante la espera
  y la respuesta del servidor se fusiona con las ediciones hechas
  mientras tanto. La plantilla historia enseña en lectura sus tres
  capítulos, también los que no llevan piezas detrás. Un filtro que
  declara a qué piezas afecta se guarda con su tipo, opciones y
  selección, validado contra las piezas del panel. El gráfico sigue
  el cambio de tema de la app sin esperar a repintar el panel. El
  inspector del taller solo aparece al editar: en lectura no hay
  controles de composición. Copiar un panel a otro proyecto regenera
  también los identificadores de piezas y filtros.

## [0.11.50] - 2026-12-16

### Corregido

- QA ciega del Dashboard F1 (iteración 1): el guardado automático
  lleva temporizador y cola por panel y proyecto, así editar otro
  panel u otro proyecto ya no pierde lo pendiente, y duplicar,
  copiar, borrar o restaurar espera a que lo pendiente se guarde.
  Ctrl+Z dentro de un campo deshace el texto, no la composición.
  Copiar un panel a otro proyecto ya no filtra títulos con cifras
  ni opciones o selecciones de filtros. El servidor no mueve piezas
  bloqueadas (ni dos bloqueadas solapadas ni un guardado que la
  desplace) y el inspector las enseña deshabilitadas. Las
  propiedades del proyecto viajan en su propio payload ligero para
  Proyectos, sin duplicar paneles ni informes, y el Dashboard ya no
  las descarga. El gráfico del centro de mando sigue el tema de la
  app. El indicador del catálogo nace 4×3 con su comparación
  visible. El resumen de una pantalla pliega la tabla exacta y la
  exportación en el detalle. La historia se lee en capítulos
  también sobre piezas genéricas y el inspector del taller se ve en
  lectura con título, tipo, origen, modificar y duplicar al editar.
  Modificar desde el productor declara que llega en la fase de
  interacción (F3), como ya declaraba el recálculo de filtros.

## [0.11.49] - 2026-12-16

### Corregido

- Cierre de la QA ciega del Dashboard F1: la migración de paneles
  repara tablas preexistentes con el esquema roto (añade las
  columnas que faltan; si falta la clave primaria o el enlace,
  recrea la tabla preservando las filas compatibles o falla en
  llano sin tocar nada, nunca en silencio). Un informe cuyo id
  lleva caracteres raros ya no rompe el primer panel ni el catálogo:
  la referencia se guarda tal cual y el id de la pieza va saneado y
  único. El zoom del lienzo también escala la cifra del indicador,
  y editando la rejilla crece para que la barra de edición de cada
  pieza no tape ni recorte su contenido.

## [0.11.47] - 2026-12-16

### Añadido

- Dashboard F1 «Panel guiado»: la pestaña «Informes de datos» pasa a
  «Dashboard», un lienzo libre en rejilla de 12 columnas con imán
  suave (GridStack vendorizado) y gráficos ECharts vendorizados, sin
  CDN. Se lee como un informe terminado y «Editar panel» revela
  catálogo emergente por tareas, asas y acciones de pieza (título
  editable, modificar, duplicar, bloquear, pantalla completa,
  quitar), con deshacer, atajos y guardado automático con historial
  de versiones. Varios paneles por proyecto desde plantillas, cada
  uno resumen de una pantalla con el detalle en su tabla, copiables
  a otro proyecto sin cifras ajenas. Los puntos fuertes de las otras
  propuestas entran como modos de vista del mismo panel: Historia
  para leer y compartir, Centro de mando con alertas primero y
  Taller con inspector al editar. Filtros arriba, zoom ajustable y
  tema de la aplicación. Las propiedades del proyecto salen del
  Dashboard: viven en Proyectos como dashboard de calidad de datos
  del proyecto activo.

## [0.11.46] - 2026-12-16

### Añadido

- Contrato productor-lienzo del dashboard (F0): pieza JSON
  versionada con tipos indicador, gráfico, tabla, texto, alerta y
  filtro, validación estricta y pieza aviso en su hueco cuando algo
  viene mal formado, sin tumbar el resto. Las 49 piezas del banco
  quedan mapeadas como datos (44 directo, 2 con adaptador —
  comparar grupos a tabla e indicador y «Mi código R» a tabla
  validada— y los 3 comodines fuera con aviso explícito), con
  productores nuevos en Python para indicador, alerta y filtro.
  Todavía no se pinta ningún lienzo nuevo: la interfaz no cambia.
  Cada celda se contrasta contra el tipo cerrado declarado de su
  columna (también en «Mi código R»); el indicador lleva siempre
  comparación (ocultable en opciones) con la variación porcentual
  sobre el valor absoluto del anterior, para que el signo no se dé
  la vuelta con anteriores negativos; un filtro que afecta a piezas
  que no están en el lote sale como aviso en su hueco; y el subtipo
  de gráfico es el catálogo cerrado (línea, barras, barras
  apiladas, anillo de dos a seis categorías, dispersión, mapa y
  mapa de calor), con los tipos del banco traducidos a ese catálogo
  y declarados, y lo de fuera (tarta con muchas porciones, 3D,
  doble eje, inventado) como aviso.

## [0.11.45] - 2026-12-15

### Cambiado

- La etapa 4 pasa a llamarse «Salida e informes» en la navegación,
  la cabecera, la ayuda, el README, la presentación y las guías de
  sector. Su nombre ya no menciona el banco de construcción: ahí
  están tus resultados limpios y, debajo, construyes informes,
  gráficos y resultados pieza a pieza.

## [0.11.44] - 2026-12-15

### Añadido

- Buscar plantillas con tus palabras encuentra la tarea sin saber
  su nombre: verbos y sinónimos («quién no ha pagado», «alumnos que
  faltan mucho»), erratas de una letra, el sector elegido como
  impulso (no esconde lo de otros sectores) y, si hay duda o nada
  encaja, una pregunta con opciones para afinar. Se enseñan las 10
  que mejor encajan, con «ver más» para el resto.
- Gráficos de presentación nuevos en la pieza «Gráfico»: tarta y
  rosquilla, pirámide, área, embudo, cascada, mapa de calor,
  barras horizontales, apiladas y agrupadas (13 tipos en total),
  cada uno con su tabla exacta detrás.
- Violín por grupo en «Gráfico de investigación» (7 tipos), con
  mediana y cuartiles dentro de cada violín.
- Pieza «Palabras más repetidas»: cuenta las palabras de tus
  respuestas, con las palabras vacías a la vista y editables, y
  declara lo que no hace (no junta «casa» con «casas»).
- Pieza «Curva ROC y AUC»: curva, tabla de umbrales con
  sensibilidad y especificidad, y el intervalo de confianza con R.
  Sin R, la curva y el AUC se calculan igual y el intervalo queda
  en espera, sin inventar ninguna cifra.

## [0.11.43] - 2026-12-15

### Añadido

- «Comprobar datos» admite 1 o más comprobaciones para 1 o más
  datos, con marca y cuentas por comprobación; el formato libre
  lleva su subtexto de expresión y la guía «Cómo se anota un
  formato libre (expresión regular)» en Ajustes y Ayuda. Fuera la
  casilla de formato específico: sus opciones, con presentación
  mejorada (paréntesis y ejemplo), viven en el cajón de su tipo.
- Botón «Comprobar R» en Salida con respuesta visible junto al
  botón, con R y sin R (enlace oficial de la última versión y
  «Comprobar R», sin instalación automática en ningún texto).
- Plantillas sectoriales contextualizadas: las 304 tareas de 24
  sectores en su categoría y al buscar con tus palabras, sin
  inflar «Todos» (sigue en 64; General segunda tras Todos).
  Categorías fusionadas sin duplicados: la sectorial de sector
  compuesto aparece en las dos categorías que nombra. Al elegir
  una de tu sector, unas preguntas simples (máx. 5, saltables sin
  castigo) la dejan con tus nombres: archivo anotado en su hueco,
  columnas renombradas en huecos y pasos, días o cuántos en su
  paso, ritmo anotado y apartar o marcar donde el flujo lo
  permite. Su variante preseleccionada se aplica siempre al crear.
- Banco de R contrastado con 294 ejecuciones por perfiles
  (descubrimiento, datos limpios, datos sucios y sin R); la serie
  temporal y ARIMA aceptan tiempo numérico (año o índice) sin
  error en inglés.

## [0.11.42] - 2026-12-15

### Cambiado

- «Comprobar datos» y «Comprobar calidad» vuelven a ser dos pasos
  diferenciados, cada uno con su explicación: el primero comprueba
  el tipo o formato elegido (texto, entero, número, fecha, hora,
  sí/no, DNI, correo, teléfono, teléfono español y demás documentos
  con su forma visible y ejemplo, o tu formato libre); el segundo,
  reglas de negocio dinámicas según el tipo, incluidas comparar con
  otra columna, obligatoria según otra columna y severidad por
  regla (apartar la fila o solo avisar).
- En Proyectos, la tarjeta «Partir desde una plantilla» abre el
  cuadro de plantillas (categorías a la izquierda, General
  resaltada, información en cada plantilla); fuera el enlace azul.
  Cada una de las tres propuestas lleva botón «Partir con un
  ejemplo», que crea su plantilla con datos ficticios.
- Borrado el instalador automático de R del motor y sus textos:
  solo enlace oficial de CRAN a la última versión y «Comprobar R».

## [0.11.41] - 2026-12-15

### Corregido

- La muestra del editor «Comprobar datos y calidad» juzga con la
  misma vara que la ejecución: un teléfono con espacios
  («654 987 321») ya no cuenta como incumplido en la muestra
  mientras la vista previa del impacto lo dejaba pasar. Igualadas
  también matrícula, CIF, NIF/NIE, IBAN, ISBN-13, IP, URL y correo.

## [0.11.40] - 2026-12-15

### Cambiado

- R ya no se instala automáticamente desde ETLMaster: cada aviso de
  que falta R lleva el enlace oficial de CRAN para descargar la
  última versión de R y el botón «Comprobar R». La guía manual de
  Ajustes se queda como camino único para R.

## [0.11.39] - 2026-12-15

### Cambiado

- «Comprobar datos» y «Comprobar calidad» se fusionan en un solo paso,
  «Comprobar datos y calidad»: los documentos (NIF, NIE, CIF, IBAN,
  correo…) son una regla más junto a obligatorio, rango, lista, patrón,
  formatos y único. El paso antiguo sigue ejecutándose en proyectos
  guardados. Reglas para todos los tipos (formato de hora, rango de
  duración, lista y único en fecha, hora, duración y sí/no) y, en el
  editor, resultado real sobre la muestra que llega: cuántas filas
  incumplen y ejemplos que no pasan.

## [0.11.38] - 2026-12-15

### Corregido

- **Reauditoría, segunda pasada**: Limpiar convierte la fecha y
  aparta imposibles/sin fecha y se encuentra por «xlsx»; el informe
  de Gráfico va de mayor a menor, `filas` cuenta también importes
  vacíos y el grupo se recorta y sin grupo se aparta; Partir recorta
  espacios antes de cortar; las redirecciones de descarga R se
  validan antes de pedirlas, el parcial de paquete se borra siempre
  y su motivo de seguridad no se traga, y un firmante con CN
  duplicado o organización distinta bloquea.

## [0.11.37] - 2026-12-15

### Corregido

- **Reauditoría puntos 2-5 del testeo**: el criterio visible de
  calidad y del banco ya dice lo que la ejecución hace (obligatoria
  sin formato inventado, documentos sin control declarados, regla
  incompatible al cambiar de columna, repintado al escribir, todas
  las piezas con caja y código editado que manda). Duración admite
  «mayor que cero».
- **Plantillas**: «Partir o unir» une entidad y ciudad, no el
  importe; «Limpiar un Excel» solo quita repetidos exactos en todas
  las columnas; la variante «Informe en texto» de «Hacer un gráfico»
  ya no deja una pieza Gráfico ni cuenta totales ya sumados.

## [0.11.36] - 2026-12-15

### Corregido

- **Proyectos**: el catálogo de plantillas ya no se abre solo al entrar;
  se abre cuando la persona pulsa «Ver las plantillas».
- **Tipos, formatos y estadística**: cada regla de calidad y cada pieza
  estadística enseña donde se elige el tipo de columna, el formato
  exigido y el criterio aplicado, sin abrir ayuda oculta.
- **R**: Ajustes y ayuda enseña qué se comprueba antes de ejecutar la
  descarga guiada (dirección oficial, huellas MD5 y SHA-256 fijadas,
  firmante exacto) y las opciones guiadas. El firmante se acepta por
  nombre exacto, no por subcadena; los paquetes solo bajan por HTTPS
  desde CRAN con tope de tamaño y su SHA-256 fijado, y todo el camino
  de redirecciones se comprueba.
- **Plantillas**: la tarjeta de «Partir o unir columnas de texto»
  enseña su ejemplo en azul («Ana García» → nombre/apellidos) y el
  catálogo crece a 64 plantillas (43 generales) con «Limpiar un Excel»
  y «Hacer un gráfico de tus datos» en General, buscables y con su
  proyecto funcionando; los caminos de Proyectos empiezan con ellas.

## [0.11.35] - 2026-12-15

### Corregido

- **Formatos**: JSONL y ancho fijo ya no parten por separadores Unicode dentro del valor; YAML conserva NEL; cabecera CSV/TSV `sep=` vuelve como columna; duración enorme exacta o rechazo llano sin cifras inventadas; `\r` se conserva en XML/XLSX/ODS.
- **Banco**: ARIMA con fecha sin hora ejecuta en R real; filas vacías de una columna llegan a R; agrupar contar sin grupos fantasma; sí/no fase 2 canonicaliza escrituras; comparar grupos pequeño o constante en llano.
- **Servidor**: patrón de calidad sin ReDoS por repeticiones adyacentes; desactivar cuenta por CLI para su programador; cota de sesiones por cuenta.

## [0.11.34] - 2026-12-15

### Corregido

- **Banco**: el código R generado agrupa y compara según el tipo de
  la columna, como la pieza: comparar grupos, contingencia, caja,
  agrupar, descriptivos y frecuencias funden la misma fecha o el
  mismo número escrito de otra manera (con la etiqueta de la primera
  escritura), filtrar fecha y hora compara por instante con su zona
  (y fecha, hora, porcentaje, duración, sí/no y correo según su
  tipo), y el valor porcentaje o duración llega a R en puntos o
  minutos en vez de perderse como no-número. Sin tipo conocido, el
  código va en «auto» y solo funde lo que la forma declara sin
  ambigüedad; los códigos «001»/«1» no se funden ni en auto ni en
  texto. Guardar el generado con tipos o en auto no marca la pieza
  como código tocado.
- **Formatos**: las columnas vacías finales de XLSX (solo en la
  dimensión declarada o solo con estilo) y de ODS (repetidas o tal
  cual) avisan con sus cuentas y no se inventan como «columna N»;
  una dimensión XLSX desbocada en columnas se declara sin cargarla,
  y el resto de hoja que LibreOffice repite en cada ODS no avisa.
  Un ciclo en las descomposiciones BC3 (un concepto que se contiene
  a sí mismo) avisa con sus códigos.
- **Servidor**: el control de seguridad R cierra la red y el disco
  que aún pasaban (`curlGetHeaders`, `make.socket`, `dir.exists`,
  `assignInNamespace`, `Rprof`, portapapeles, diálogos y código
  diferido con `reg.finalizer`/`setHook`/`addTaskCallback`).

## [0.11.33] - 2026-12-15

### Corregido

- **Formatos**: un importe XLSX con código de moneda sin comillas
  (USD, CHF, JPY, SEK) ya no llega como fecha de 1903; las filas
  vacías finales que solo existen en la dimensión o como filas sin
  celdas avisan con sus cuentas, y una dimensión desbocada se
  declara sin cargarla ni rechazar la hoja; un entero de más de
  15 dígitos en columna número, porcentaje o duración se rechaza
  en llano al descargar en Avro u ODS en vez de guardarse cambiado;
  en BC3 el importe redondea mitad hacia arriba y las referencias a
  conceptos no definidos y las mediciones sin fila que las reciba
  avisan con sus códigos; un infinito SQLite llega como texto
  avisado; CSV y TSV rechazan al escribir caracteres de control; y
  lo oculto en HTML por grupo de filas (thead, tbody, tfoot) o por
  columna (col) avisa con sus cuentas.
- **Banco**: filtrar fecha y hora compara por instante con su zona;
  comparar grupos, contingencia y caja agrupan por el valor según
  su tipo (la misma fecha o el mismo número escrito de otra manera
  es un grupo, también en el contraste con R y al elegir el grupo);
  la serie y su previsión conservan el tipo duración o porcentaje
  y el gráfico de serie con previsión los lee según su tipo; el
  código R de texto con huecos escapa el «%» literal y pone las
  cifras en el orden de la plantilla; la tabla de McNemar ya no
  cruza los que cambian en cada sentido; y los parámetros enteros
  de la fase 2 rechazan fracciones en vez de truncarlas.
- **Servidor**: desactivar desde la acción combinada del panel
  respeta que la cuenta esté en uso o copiándose (409, sin aplicar
  rol ni cuota a medias); la IP tras proxy de confianza es el
  último salto no confiable de `X-Forwarded-For`, no el primero
  falsificable; un JSON anidado demasiado profundo se rechaza con
  422 en llano; el control de seguridad R cierra dispositivos
  gráficos y archivos comprimidos (`capture.output`, `bitmap`,
  `cairo_pdf`, `tar`, `zip`, `savePlot`…); y la zona `TZ` POSIX
  respeta el salto de primavera (las 02:30 caen a las 03:30) y la
  hora repetida de otoño.

## [0.11.32] - 2026-12-15

### Corregido

- **Formatos**: descargar en SQLite con columnas «A» y «a» se
  rechaza en llano (SQLite las considera la misma); las filas
  vacías finales de XLSX avisan también si solo queda la cabecera;
  lo oculto en XLSX, ODS y HTML (filas, columnas, celdas, hoja)
  llega igual pero avisado con sus cuentas; en columnas tipadas,
  «05/02/2026», «7:30», «1.234,56» y «28,5 %» salen a XLSX y ODS
  como celdas operables de fecha, hora, número y porcentaje, no
  como texto; un XML de un solo registro con los datos en
  atributos llega con esos atributos como columnas. Avisos con
  las cuentas y la concordancia correctas en HTML (filas de datos
  y pie), JSONL (líneas en blanco), vistas SQLite y moneda XLSX.
- **Banco**: ARIMA ordena por fecha también escrita en español
  con hora; las constantes que sí se calculan ya no se rechazan
  (todo éxito en binomial y A/B, conteo fijo en Poisson, efecto o
  error fijos en meta-análisis, nadie cambia en McNemar y cambio
  fijo en pareadas, con su intervalo y valor p sin NaN); el código
  R generado de descriptivos se puede tocar y ejecutar tal cual
  (sin `do.call` ni variable `q`) y el código tocado de una pieza
  de fase 2 conserva su paquete del catálogo cerrado; los grupos
  se ordenan según el tipo de su columna en informes, banco y
  Trabajo («7:30» antes que «10:00» en duración); el histórico
  reconoce la misma clave escrita de otra manera según su tipo; y
  el control de seguridad R cierra `namespaceImportFrom`,
  `list2env` y las cadenas crudas `r"(...)"` que escondían código.
- **Servidor**: desactivar una cuenta respeta que esté en uso o
  copiándose y la copia de una desactivada no resucita su
  programador; una programación pausada, borrada o editada
  durante la revisión ya no se ejecuta desde la foto anterior; el
  límite de intentos de acceso también cuenta por IP; las claves
  JSON repetidas se rechazan también con BOM o en UTF-16/32; la
  zona `TZ` en formato POSIX (`CET-1CEST,M3.5.0,M10.5.0/3`) se
  respeta en Programar; un Host con puerto basura se rechaza; el
  proxy inverso de confianza se declara con
  `ETLMASTER_PROXIES_CONFIABLES` y la caché de servicios por
  cuenta tiene cota (`ETLMASTER_SERVIDOR_MAX_SERVICIOS`).

## [0.11.31] - 2026-12-15

### Corregido

- **«Mi código Python»**: las columnas llegan convertidas con el
  mismo lector que el resto de la app: «1.234,56 €», «28,5 %»,
  «7:30» y «05/02/2026» (5 de febrero) ya no se leen mal ni se
  pierden; lo que no encaja llega vacío y contado.
- **Banco de construcción**: descriptivos, comparar grupos,
  correlación, regresión, serie temporal, gráficos y las piezas de
  fase 2 (también su código R) leen porcentaje y duración según su
  tipo; frecuencias, descriptivos por grupo y filtrar agrupan y
  comparan por el valor según el tipo (la misma fecha en dos
  formatos es un grupo, el correo no distingue mayúsculas y la ruta
  de una dirección web sí); comparar grupos con R encuentra el grupo
  que en los datos dice literalmente «sin valor».
- **Caja «Repetir por cada…»**: las filas descartadas por pasos
  intermedios cuentan en la caja, también si un valor no completa.
- **Informes**: ningún redondeo cambia importes grandes ni crea
  atípicos falsos en el resumen; el porcentaje usa solo filas con
  numerador y denominador; el resumen respeta porcentaje y duración;
  el nombre de la medida no choca con un campo de agrupación.
- **PDF**: un carácter que la fuente no puede escribir se rechaza en
  llano nombrando la columna y ofreciendo CSV o JSON, en vez de salir
  «?»; las cifras salen exactas (porcentajes sin redondear, valores
  diminutos sin convertirse en cero) y la copia lleva los avisos del
  cálculo.
- **XLSX, ODS y Avro**: una fecha y hora con zona horaria sale como
  texto entero con su zona, sin descartarla en silencio; una fecha
  anterior a 1900 en XLSX y un entero demasiado grande en Avro se
  rechazan en llano ofreciendo otro formato.
- **Bases de datos**: actualizar reconoce la misma clave escrita de
  otra manera (1 y 1.0, correo con otra capitalización, fecha como
  objeto o texto); si la clave está duplicada en destino se cuentan
  las filas reales actualizadas y se avisa; la duración se guarda
  como número (minutos) en cada motor.
- **Servidor**: si restaurar falla, el token de Google y los
  paquetes se conservan; la copia se valida en profundidad (todo el
  JSON y la lectura completa) antes de tocar la cuenta; con la base
  de la cuenta dañada se puede entrar y restaurar por la interfaz;
  el cambio de contraseña es atómico y no se pisa con otro; probar
  una programación no bloquea el proyecto si falla al arrancar; el
  correo con la ñ descompuesta es el mismo correo y la contraseña
  no puede empezar ni terminar con espacios.

## [0.11.30] - 2026-12-15

### Corregido

- **Resumen estadístico exacto**: el resumen de una columna se
  calcula en Decimal; los valores diminutos ya no salen cero, los
  enteros de más de 53 bits no se redondean y la media de dos valores
  enormes no desborda a infinito ni marca atípicos falsos.
- **Informes y panel**: el mínimo y el máximo de fecha y hora
  comparan el instante real con su zona, no el texto; los grupos con
  enteros enormes ordenan sin desbordar; el panel ordena la hora por
  su fracción de segundo, busca la ñ descompuesta como ñ y la fecha
  visible de un instante con zona, y sus totales no enseñan una
  cifra redondeada cuando el total exacto no cabe en un número JSON.
- **Asistencia**: una fila repetida con 1 y 1.0 se detecta como
  repetida, los espacios Unicode (duro, eme…) se sugieren limpiar y
  quitar acentos conserva la ñ descompuesta.
- **Arranque**: una variable de entorno vacía es «sin definir» también
  en los números, el puerto fuera de rango y el host o la base
  vacíos se rechazan al arrancar, y un comando mal escrito en la
  línea de comandos ya no arranca el servidor en silencio (con
  `--help` se enseña el uso y los comandos de cuentas sin modo
  servidor se explican).
- **API web y Sheets**: el JSON de una API se lee con el mismo
  control estricto de la llegada (clave repetida, Infinity/NaN y
  números que no caben se rechazan en llano; el de más precisión
  llega como texto exacto), un objeto con enlaces y datos trae los
  datos y con varias listas desconocidas no elige a ciegas, una
  página HTML tras un comentario se reconoce como HTML, y el
  identificador de hoja solo se acepta de una dirección de Google
  de Sheets o Drive.
- **Recetas y jerarquías**: coste, explosión de necesidades y
  cantidad con merma se calculan con precisión según los operandos,
  sin redondear a 28 dígitos.

## [0.11.29] - 2026-12-15

### Corregido

- **Llegada sin pérdidas mudas**: en XLSX, enlaces y comentarios que
  apuntan fuera de la rejilla de celdas se avisan; en YAML y ODS, los
  números con más precisión de la que cabe y los infinitos/no-números
  llegan como texto avisado, sin redondear; en BC3, los registros
  incompletos y los valores que no son un número se avisan con su
  código; en HTML, los contadores del pie de tabla ya no cuentan como
  cargados y las imágenes sin texto alternativo se avisan; las
  cuentas de enlaces, comentarios y moneda cuentan lo repetido por
  fusión o repetición en ODS y XLSX; el contador JSON solo cuenta lo
  que de verdad se carga; y en XML, hijos con el mismo nombre en
  espacios de nombres distintos salen en columnas separadas.
- **Cifras exactas y errores en llano**: la duración conserva su
  fracción de segundo; los enteros de más de 28 dígitos suman exactos
  en modificar valor, agrupar/resumir, banco y acumulado, y repartir
  un total demasiado grande se rechaza en llano en vez de filtrar un
  error técnico; filtrar en el banco con valores que no encajan
  bloquea en llano; y la regla de longitud de calidad mide «sí»/«no»
  visibles.
- **Banco de construcción**: ARIMA ordena por fecha real y avisa de
  los huecos de tiempo; el árbol con la muestra mínima puede dividir
  y, si no divide, se avisa; ANCOVA con covariable colineal con el
  grupo y las columnas constantes se rechazan en llano antes de R; la
  separación perfecta en logística se avisa; la densidad de la red
  excluye los autobucles, que van en su propia cifra y aviso; y
  Benford dice el motivo de cada importe excluido.
- **Servidor y programación**: el programador y restaurar/desactivar
  una cuenta se excluyen sin hueco; las acciones de administración
  reverifican al actor dentro de la transacción que aplica; las
  claves JSON repetidas se detectan también con Content-Type en otra
  caja o «+json»; X-Forwarded-Proto solo se cree desde un proxy en la
  misma máquina y el host de pruebas ya no vale en producción; crear
  el proyecto de ejemplo o desde plantilla respeta la cuota; y un
  fallo al avanzar una programación ya ejecutada no inventa una vez
  falsa en su historial.

## [0.11.28] - 2026-12-15

### Corregido

- **Llegada de archivos**: XLSX ya no se fía de las dimensiones que
  declara la hoja (mide las celdas reales); la moneda respeta los
  decimales opcionales `#`, las secciones positivo/negativo/cero del
  formato, los tres decimales de ODS y el formato moneda de XLS;
  HTML `rowspan="0"` abarca hasta el final de su grupo de filas; un
  ZIP con nombres repetidos se rechaza en llano; en BC3 las
  descomposiciones repetidas se acumulan y los registros repetidos
  se avisan; las listas de ODS llegan enteras; y un número JSON con
  más precisión de la que cabe llega como texto avisado, sin
  redondear en silencio.
- **Cuentas que cuadran**: calidad en modo marcar cuenta buenas,
  marcadas y apartadas sobre la salida final y «tipo correcto» usa
  la misma vara que particiona; comparar grupos cuenta solo las
  filas de los grupos elegidos; el porcentaje por grupo usa filas
  completas y avisa por su motivo real; y en un diamante la fila
  apartada común no se cuenta dos veces como error previo.
- **Servidor**: desactivar una cuenta ejecutando devuelve 409
  también desde la acción combinada del panel; Content-Type
  repetida se rechaza; subir y recargar comprueban la cuota después
  de guardar y deshacen si se pasa; y la copia de una cuenta
  recreada con el mismo correo se puede restaurar.
- **Programación y catálogo**: un fallo inesperado en una
  programación no bloquea a las demás y las veces omitidas se
  cuentan; al buscar, la relevancia exacta va primero en plantillas,
  pasos, piezas del banco y preguntas guiadas.

## [0.11.27] - 2026-12-15

### Corregido

- **Caracteres de control en salida**: XML, ODS, XLSX, HTML y PDF
  rechazan en llano lo que no pueden guardar tal cual (antes salía
  «�», «?» o un error técnico) y ofrecen JSON, donde llega escapado
  y entero; CSV neutraliza la fórmula escondida tras un control.
- **Enlace, comentario y moneda en la llegada**: XLSX, ODS y HTML
  conservan la dirección del enlace junto al texto, el comentario
  al final de su celda y la moneda escrita en el importe, todo
  avisado; las monedas distintas se avisan para no sumarlas.
- **SQLite**: el aviso de binario solo cuenta BLOB de verdad
  (`typeof`), no todo el texto de la tabla.
- **BD externas en servidor**: la IP pública validada se fija y la
  conexión no vuelve a resolver el nombre (DNS rebinding).
- **Copia de cuenta**: las carpetas reservadas se excluyen sin
  distinguir mayúsculas (Windows/macOS) y restaurar rechaza nombres
  reservados de Windows y entradas que chocarían por mayúsculas o
  acentos compuestos/descompuestos.
- **Gráfico de barras con muchas categorías**: el gráfico del banco
  crece a lo ancho con desplazamiento y etiquetas giradas, el de
  informe desplaza su lista, y ambos avisan de cuántas hay; la tabla
  exacta sigue llevando todas.

### Pendiente para vueltas siguientes

- R en el Windows de Angel y BD reales 7/10.

## [0.11.26] - 2026-12-15

### Corregido

- **Cuota con contenedores comprimidos**: ZIP, XLSX, XLSM y ODS
  cuentan su tamaño descomprimido para la cuota de cuenta.
- **Salida fiel**: los valores diminutos ya no salen como cero y
  SQLite no convierte texto numérico ni enteros enormes por afinidad.
- **Desbordes sin infinito**: agrupar/resumir calcula en Decimal,
  la suma que no cabe queda vacía con aviso y el banco aísla el
  desborde a la pieza en llano.
- **Plantillas**: el informe y el banco preparados apuntan a las
  columnas que la salida de la variante sí trae.
- **Servidor**: el login toma la cuenta en uso y el servicio se
  reverifica dentro del cerrojo; desactivar con ejecución en curso
  se rechaza y el programador se detiene entre programaciones si
  la cuenta se suspende.

### Pendiente para vueltas siguientes

- R en el Windows de Angel y BD reales 7/10.

## [0.11.25] - 2026-12-15

### Corregido

- **Restaurar sin pisar trabajo en curso**: restaurar o borrar una
  cuenta se rechaza en llano si la cuenta está en uso o ejecutando una
  transformación, y el programador queda suspendido durante la
  operación; el uso normal también se rechaza mientras se restaura.
- **Cuota al traer datos**: BD, API, URL y Google Sheets comprueban el
  tamaño real de la carga antes de guardarla, no 1 byte; duplicar e
  importar se deshacen si dejan la cuenta sobre su cuota.
- **Google Sheets en servidor**: la dirección de vuelta se configura
  con `ETLMASTER_GOOGLE_REDIRECT_URI` (https fuera de local) y es
  obligatoria en modo servidor; respuestas y pestañas enormes se
  rechazan en llano sin cargar nada.

### Pendiente para vueltas siguientes

- R en el Windows de Angel y BD reales 7/10.

## [0.11.24] - 2026-12-15

### Corregido

- **Llegada sin pérdidas silenciosas**: Parquet/Feather/ORC con
  columnas duplicadas las traen todas renombradas y avisadas (también
  Feather en flujo y V1, y todo error de pyarrow en llano); en Avro el
  nombre original en colisión ya no tapa a otra columna; si el
  separador CSV empata entre dos candidatos se pide elegir en vez de
  partir mal; las conversiones de YAML se avisan también en formato
  flow, en claves y en valores anidados; un JSON con `1e400`/`1e-400`
  llega como texto avisado, no como infinito/cero ni como `Infinity`
  inválido anidado; el resto de claves de la raíz JSON/YAML no
  cargadas se nombra en un aviso; una tabla HTML dentro de una celda
  llega como texto sin romper la fila, los bloques no se pegan y
  select/input/imagen llegan con su valor; el binario anidado ya no
  llega como representación de Python, el binario que es texto se
  avisa y el conjunto `!!set` llega como lista ordenada avisada; el
  texto fuera de la definición de ancho fijo se avisa con un ejemplo;
  y en CSV las líneas en blanco y el texto tras la comilla de cierre
  se avisan.
- **Informes sin desbordar**: el porcentaje del total y el total en
  porcentaje se calculan sin desbordar a infinito (dos grupos de
  1e308 dan 50 % y total 100 %, no 0 % y total vacío sin aviso); la
  media, la mediana, los percentiles y la media ponderada tampoco
  desbordan, y un total que no cabe queda vacío con aviso en vez de
  ser parcial o desaparecer en silencio.

### Pendiente para vueltas siguientes

- R en el Windows de Angel y BD reales 7/10.

## [0.11.23] - 2026-12-15

### Corregido

- **XML sin pérdidas silenciosas**: atributos de namespaces distintos
  con el mismo nombre y contra hijos homónimos salen en columnas
  únicas; en el JSON anidado ni el atributo ni el texto mixto tapan a
  un hijo «texto»; atributos, texto y colas de la raíz llegan como
  columnas de cabecera; una codificación inventada en la cabecera es
  error llano, no un fallo sin traducir; los extras de la tabla XML
  exportada se avisan, y el aviso de valores anidados ya no promete
  «sin perder nada».
- **EIAC sin pérdidas silenciosas**: un registro de un solo campo ya
  es fila; atributos y textos mixtos repetidos se acumulan como
  lista; colas y texto del registro se conservan; atributos de la
  raíz y los envoltorios llegan como cabecera; otros grupos repetidos
  no cargados como filas se avisan; y la cabecera se precalcula, sin
  coste cuadrático con miles de registros.
- **SEPA sin pérdidas silenciosas**: cada detalle camt usa su signo
  propio, el detalle sin importe entra vacío y avisado, y la suma de
  detalles se contrasta con el apunte; los totales y saldos no se
  contrastan sumando monedas distintas; estado «Sts/Cd» y reversión
  «RvslInd» visibles; el identificador de acreedor de la operación
  manda sobre el del lote; varios «Strd»/«AddtlRmtInf» no se pierden;
  fechas «ReqdColltnDt/Dt» y «ValDt/DtTm»; segundo cuerpo del
  Document avisado y datos esenciales ausentes avisados.

### Pendiente para vueltas siguientes

- Restaurar durante ejecución, cuota al traer datos, Google Sheets en
  servidor, R en el Windows de Angel y BD reales 7/10.

## [0.11.22] - 2026-12-15

### Corregido

- **Gráficos R del banco con número español**: las 9 variantes caían
  con «1.234,56 €» character; ahora convierten con .numero, caja con
  etiquetas de grupo de la pieza, histograma con los intervalos de la
  pieza y serie con previsión sin inventar columna y con banda.
- **Filtrar y serie temporal en R cuadran con la pieza**: mayúsculas
  y acentos en igual/distinto/contiene, número español comparado como
  número, serie ordenada por fecha real, ventana automática, condición
  estacional, duplicados rechazados y mismas columnas de salida.
- **Buscar en otra tabla avisa con cuentas que cuadran**: usadas,
  repetidas no traídas y sin pareja (clave vacía incluida) suman la
  otra tabla; porcentaje empareja con número y sí/no ya no iguala a 1.
- **SSRF sin DNS rebinding**: la conexión se fija a la IP validada
  con Host y SNI originales, sin proxy en saltos protegidos y con
  fallo de DNS cerrado.

### Pendiente para vueltas siguientes

- XML/EIAC/SEPA pérdidas silenciosas, restaurar durante ejecución,
  cuota al traer datos, Google Sheets en servidor, R en el Windows
  de Angel y BD reales 7/10.

## [0.11.21] - 2026-12-15

### Corregido

- **Plantillas que prometían y no hacían**: conciliar activa el reparto
  agrupado, tres secundarias ordenan descendente y food cost suma el
  ingreso real por venta, no unidades por precio medio.
- **BC3 factor cero o ilegible** ya no se convierte en 1 en silencio.
- **XLSX con prefijo de namespace** repite fusionadas y cuenta
  fórmulas; «%» literal entre comillas no multiplica por cien.
- **Quitar duplicados** usa la clave canónica por tipo (correo y
  número entre representaciones).
- **Servidor**: hosts y tope de subida leen el .env, el tope de
  cuerpo también corta envíos chunked y una cuenta corrupta no
  impide arrancar las demás.

### Pendiente para vueltas siguientes

- Gráficos R del banco, buscar en otra sin aviso de secundaria,
  SSRF por DNS rebinding, restaurar durante ejecución, R en el
  Windows de Angel y BD reales 7/10.

## [0.11.20] - 2026-12-15

### Corregido

- **Un libro con varias hojas pide elegir hoja** (XLSX/XLSM/ODS/XLS),
  como prometía la ayuda: antes se leía la primera y con una portada
  delante los datos quedaban inaccesibles sin editar el archivo.
- **CSV de Excel con directiva «sep=;»** ya no entra desplazado: la
  directiva fija el separador, se avisa y la cabecera real es cabecera.
- **YAML avisa de la hora sexagesimal y de .inf/.nan**: «7:30» llega
  como 450 minutos y ahora se dice, igual que yes/no y el octal.
- **El pie de tabla HTML (tfoot) no es una fila de datos**: el total
  ya no se suma dos veces; se avisa de las filas de pie no cargadas.
- **XML de un solo registro envuelto es tabla**: «<datos><fila>…»
  llega con sus columnas, no como una columna JSON.
- **Fecha, fecha-hora y hora salen como celda real en XLSX/ODS**, no
  como texto: en Excel/Calc se pueden filtrar y operar con ellas.

### Pendiente para vueltas siguientes

- Código R de las piezas de gráfico del banco sin barrer; Parquet/
  Feather/ORC sin probar en esta máquina por falta de pyarrow; R en
  el Windows de Angel y BD reales 7/10.

## [0.11.19] - 2026-12-15

### Corregido

- **El CSV «ANSI» de Excel en español ya entra**: un CSV/TSV/HTML o
  ancho fijo guardado en Windows-1252 («Lucía;1.234,56 €») se
  rechazaba entero por no ser UTF-8. Ahora se lee con sus acentos,
  eñes y euros, con aviso de la codificación usada. Un binario
  renombrado sigue rechazado (controles NUL incluidos) y JSON/YAML
  siguen exigiendo UTF-8, como manda su formato.
- **Excel antiguo (.xls) con duración, porcentaje, hora y
  fusionadas**: la duración «[h]:mm» llegaba como número crudo, el
  porcentaje sin su «%», la hora del día como fecha de 1899 y las
  celdas fusionadas dejaban huecos en silencio. Ahora llegan como
  en XLSX/ODS («25h 30min», «28,5 %», «7:30», valor repetido con
  aviso); si los formatos no se pueden leer, se avisa en llano.
- **XML ajeno con forma de tabla ya no pierde columnas ni texto**:
  «<tabla><fila><ciudad>…» se confundía con el XML propio y
  «no traía ninguna columna»; «<item id="1">Ana</item>» perdía
  «Ana», el texto tras un hijo («cola») se perdía y el aviso de
  valores anidados contaba el doble. Todo llega, con el aviso en
  singular/plural correcto.
- **La duración en CSV/TSV/XML/HTML ya no vuelve como hora**: salía
  «7:30» (se re-detectaba hora del día) y la negativa con apóstrofo
  anti-fórmula («'-1:30»). Ahora viaja escrita como duración
  («7h 30min», «-1h 30min») y se re-detecta duración; un texto que
  sí parece fórmula sigue neutralizado.
- **NaN en SQLite no se funde con el vacío** (viaja como texto
  «nan», igual que «inf»), **el entero grande en ODS llega exacto**
  (9007199254740993 perdía el último dígito al leerlo) y **XLSX
  rechaza en llano** el entero de más de 15 dígitos que Excel
  cambiaría en silencio, ofreciendo CSV u ODS.
- **El código R del banco entiende el número español**: «10 €»,
  «€ 123», contable «(250,00 €)», «1.234,56», «1,234.56» y miles
  «1.250.000» se tiraban como NA en R (la pieza los contaba usados
  y ANOVA/una muestra fallaban en inglés). Ahora el R generado
  —fase 1 y fase 2— convierte igual que la pieza, con la misma
  regla ambigua («1.234» es 1,234) y «28,5 %» sin ser número.
  Verificado ejecutando el código en R. El código generado pasa a
  v3: las piezas guardadas se marcan desactualizadas.
- **Copia, restauración y borrado de la misma cuenta no se mezclan
  en servidor**: copiar mientras se restauraba podía mezclar base
  nueva con datos viejos, y copiar/restaurar una cuenta ya borrada
  la recreaba zombi con base vacía. Las copias van en paralelo
  entre sí; restaurar o borrar es exclusivo y lo que choca se
  rechaza en llano (409) sin tocar nada. Otra cuenta no espera.
- **Coordenadas NaN/inf rechazadas en llano**: una posición así se
  guardaba como NULL o salía como JSON inválido al navegador.
- **El catálogo encuentra tareas nombradas como la gente**:
  «caducidades», «citas», «garantías», «incidencias»,
  «descuentos», «devoluciones», «menús» o «encuestas» devolvían
  cero resultados.

### Pendiente para vueltas siguientes

- Código R de las piezas de gráfico del banco sin barrer en esta
  vuelta (número español y grupo vacío sí en las numéricas y en la
  fase 2); Parquet/Feather/ORC sin probar en esta máquina por
  falta de pyarrow.

## [0.11.18] - 2026-12-15

### Corregido

- **Pausar, editar o borrar una programación durante su ejecución
  manda**: al terminar, la programación pausada resucitaba activa, la
  edición se pisaba con el horario anterior y la borrada reaparecía
  (y su historial podía reventar en el hilo programador). Ahora se
  respeta lo que hiciste mientras corría.
- **Restaurar la misma cuenta dos veces a la vez ya no se pisa**:
  las dos restauraciones compartían carpeta temporal y podían
  mezclarse; la segunda se rechaza en llano hasta que termine la
  primera. Otra cuenta restaura en paralelo sin esperar.
- **La duración sobrevive a XLSX y ODS**: en Excel volvía como
  «1 day, 1:00:00» y se detectaba como texto; en ODS salía como
  texto (Calc no podía sumarla) y un ODS externo llegaba como
  «PT07H30M00S» crudo. Ahora ida y vuelta como duración («7h
  30min», también 25 h y negativas), en ODS como tiempo de Calc de
  verdad, y la hora del día sigue siendo hora.
- **Celdas fusionadas en XLSX y ODS**: el valor solo venía en la
  esquina y las celdas cubiertas llegaban vacías en silencio
  («Sevilla» fusionada sobre dos filas dejaba la segunda sin
  ciudad). Ahora se repite en las que cubre, con aviso, como ya
  hacía el HTML.
- **«Sin valor» escrito en los datos no se funde con el vacío**:
  una categoría que dice literalmente «sin valor» se mezclaba con
  el grupo de huecos en frecuencias, descriptivos y demás piezas
  del banco. Ahora sale como «sin valor (escrito así en los
  datos)» y el vacío sigue siendo «sin valor».
- **El nodo de agrupar avisa del grupo sin valores**: sumar o
  promediar un grupo donde la columna medida está vacía quedaba
  vacío sin decir nada; ahora avisa de cuántos grupos y qué medida
  queda vacía, sin avisar de un cero que sí es resultado.
- **El código R del banco no pierde el grupo vacío**: agrupar,
  contar y descriptivos tiraban las filas sin grupo (los NA de R)
  y frecuencias no enseñaba la fila «sin valor» ni fallaba si la
  columna estaba toda vacía. Ahora el R reproduce la pieza,
  incluida la categoría escrita «sin valor» distinguida del hueco.
  Verificado ejecutando el código en R.

### Pendiente para vueltas siguientes

- Duración y celdas fusionadas en el Excel antiguo (.xls); copia de
  cuenta a la vez que una restauración de la misma cuenta; grupo
  vacío en el código R de las piezas de la fase 2 del banco.

## [0.11.17] - 2026-12-15

### Corregido

- **En servidor, una base de datos IPv6 interna entre corchetes ya no
  cuela**: «[::1]», «[::ffff:127.0.0.1]» o «[fe80::1]» no se
  reconocían como red interna y una cuenta podía conectar ahí.
- **Los secretos en camelCase no viajan en el archivo exportado**:
  `accessToken`, `clientSecret`, `refreshToken`, `claveApi` y `pwd`
  se retiran igual que sus formas con guion bajo, también dentro de
  una cadena de conexión (`;accessToken=…`).
- **CSV español con coma en el nombre de columna**: «Apellidos,
  nombre;Importe» con importes «100,50» se rechazaba porque el
  separador se decidía solo con la cabecera; ahora se miran también
  las filas de datos. Igual en texto con «|», y el CSV con coma real
  sigue como siempre.
- **YAML con claves que colisionan al leerlas**: `yes` y `true`, o
  `true` y `1`, son la misma clave y un valor tapaba al otro en
  silencio; ahora se rechaza en llano pidiendo dejar una sola.
- **Fecha y hora con zona imposible**: «+99:99» rompía la detección
  de tipos con un error en inglés y «+01:99» inventaba una zona;
  ahora ese valor es texto que no encaja, sin romper nada.
- **Excel grande con cabecera que empieza por «=»**: con más de
  5.000 filas salía como fórmula ejecutable; ahora es texto, como en
  las descargas pequeñas.
- **El código R generado del banco reproduce la pieza**: el
  porcentaje del total dividía por el grupo (y un comentario rompía
  el código), distintos/primero/último/percentiles fallaban en R
  por un argumento de más, y filtrar un número comparaba como texto
  («9» mayor que «100»). Verificado ejecutando el código en R.
- **Unir tablas compara según el tipo de la clave**: el mismo
  instante con otra zona, la misma fecha en otro formato y el mismo
  correo con otras mayúsculas emparejan; en texto, «001» y «1»
  siguen siendo códigos distintos.
- **Contar distintos cuenta valores, no escrituras**: en una columna
  número «1», «1.0» y «01» son un solo valor, en el nodo de agrupar
  y en los informes.
- **Buscar en otra tabla avisa si la clave está repetida** en la otra
  tabla, con cuántas claves y filas, en vez de traer la primera en
  silencio.
- **La cuota de cuenta cuenta el `.csv.gz` descomprimido**, no solo
  el archivo comprimido que se sube.
- **Buscar plantillas tiene tope**: puntúan como mucho 24 palabras
  distintas y los textos buscables se preparan una vez; mil palabras
  ya no inflan los puntos ni hacen la búsqueda lenta.

### Pendiente para vueltas siguientes

- Programación: pausar, editar o borrar durante una ejecución;
  restauraciones concurrentes; duración en XLSX/ODS; celdas
  fusionadas; colisión de la categoría «sin valor»; aviso de grupo
  sin valores en el nodo; grupo vacío y frecuencias sin valor en R.

## [0.11.16] - 2026-12-15

### Corregido

- **Filtrar y ordenar fecha y hora por instante**: una hora con zona
  (10:00+02:00, que son las 08:00Z) se comparaba por el texto escrito
  y quedaba después de las 09:00Z; «es igual a» tampoco reconocía el
  mismo instante escrito con otra zona. Ahora se compara en UTC, como
  en las uniones y el panel. La hora con fracción de segundo
  (09:30:00.5) ya no se recorta a 09:30 al convertirla, y ordenar
  horas pone 09:30:01 antes que 09:31.
- **Calcular con fechas fuera del calendario**: sumar un día al
  31/12/9999, restarlo al 01/01/0001 o pedir una cantidad enorme
  reventaba el paso; ahora la fila va a la salida de error en llano.
- **Unir columnas en llano**: un sí/no salía «True», un 45,0 salía
  «45.0» y una duración de 450 minutos salía «450»; ahora «sí», «45»
  y «7:30», como se lee en la tabla.
- **Redondear es comercial**: la mitad sube (2,675 con dos decimales
  es 2,68 y 2,5 sin decimales es 3), como en el reparto, en vez del
  redondeo bancario sobre el binario (2,67 y 2).
- **«Quedarse con una parte» avisa de la parte vacía**: si el
  separador está al principio o al final la parte quedaba vacía sin
  contar en el aviso; ahora el aviso cuadra con las celdas vacías.

## [0.11.15] - 2026-12-15

### Corregido

- **Descargar sin filas no pierde las columnas en silencio**: en
  JSON, JSONL, YAML y XML una tabla sin filas salía vacía, perdía
  las columnas y al releerla se rechazaba. Ahora se rechaza en
  llano al descargar ofreciendo CSV, HTML o Excel, que conservan
  la cabecera.
- **HTML conserva los espacios extremos**: al descargar en HTML las
  celdas piden conservar espacios (`white-space: pre-wrap`) y al
  releerlo llegan tal cual; un HTML externo sin eso sigue avisando
  del recorte como antes.
- **Cuerpos JSON de la API sin claves repetidas**: una clave
  duplicada en el cuerpo de una petición ya no se queda con el
  último valor tapando al otro; se rechaza en llano sin guardar nada.
- **«Excel» encuentra en el catálogo**: buscar «excel», «hoja de
  cálculo» o «xlsx» lleva primero a «Juntar dos archivos por una
  columna común» en General.

## [0.11.14] - 2026-12-15

### Corregido

- **Claves JSON duplicadas fuera de la llegada**: importar un
  proyecto `.etlmaster`, el manifiesto de una copia de cuenta, las
  opciones de lectura de una subida y los parámetros estructurados
  del nodo «Modificar valor» ya no se quedan con el último valor de
  una clave repetida tapando al otro: se rechazan en llano nombrando
  la clave, sin crear ni restaurar nada, con el mismo control que la
  llegada de datos.
- **«Sumar» sin valores no inventa un cero**: un grupo donde la
  columna medida no tiene valores queda vacío con aviso, igual que
  media o porcentaje; un grupo que suma cero de verdad sigue siendo
  0 y el total general solo suma los grupos con valores.
- **Límites de Excel al descargar XLSX**: una celda de más de 32.767
  caracteres ya no se recorta en silencio, y una salida con más de
  1.048.576 filas o 16.384 columnas ya no produce un libro que Excel
  no abre entero: se rechaza en llano ofreciendo CSV.
- **PDF de informe**: una fila más alta que una página (una celda de
  miles de caracteres) se parte entre páginas con la cabecera
  repetida; antes se dibujaba por debajo del margen y ese texto no
  se veía en ninguna página.

## [0.11.13] - 2026-12-15

### Corregido

- **Llegada sin pérdida silenciosa**: una clave repetida en un objeto
  JSON, JSONL o YAML ya no se queda con el último valor tapando al
  otro: se rechaza en llano sin cargar nada, igual que una columna
  repetida en el XML propio y dos claves YAML que colisionan como
  columna (1 y «1»). Las cabeceras repetidas o vacías se siguen
  renombrando para no perder ninguna columna («nombre (2)»,
  «columna 2»), pero ahora se avisa de cada renombre en CSV/TSV,
  Excel, HTML, JSON/YAML, SQLite, Avro y Parquet. En HTML, las
  celdas con espacios al principio o al final que se recortan al
  leer se cuentan y se avisan.
- **Cuota al restaurar**: la cuota de espacio manda sobre la copia
  descomprimida, no sobre el ZIP comprimido; una copia de ceros que
  comprime a casi nada ya no deja la cuenta por encima de su cuota.
  Cuenta lo que se restaura más lo que se conserva (R, token).
- **Catálogo**: buscar «impagados», «morosos», «conciliación
  bancaria», «salarios», «beneficio», «teléfonos», «fusionar»,
  «tildes», «cumpleaños», «edades» o «proveedores» ya no devuelve
  cero resultados; el nombre exacto sigue mandando.

## [0.11.12] - 2026-12-15

### Corregido

- **Administración servidor**: la acción combinada del panel (rol,
  activa y cuota) se valida entera y se aplica en una transacción;
  antes una parte prohibida dejaba las anteriores aplicadas (demotarse
  y desactivarse a la vez demotaba y luego fallaba). Borrar combinado
  con cuota/activa se rechaza en vez de ignorarlo. La protección del
  último admin solo cuenta admins activos: una cuenta admin inactiva
  ya se puede demotar o borrar. La CLI local rescata de verdad:
  `hacer-admin` y `cuentas` funcionan aunque no quede ningún admin
  activo, y desactivar al único admin responde en llano sin traceback.
  La cuota también se comprueba al traer Google Sheets, como en
  API/URL/base de datos.
- **Código en servidor**: «Mi código Python» detecta el modo servidor
  como el resto (`1`/`true`/`sí` o configuración); con `=true` antes
  caía a proceso separado sin aislamiento del sistema. Si bubblewrap
  no arranca en servidor, falla cerrado con el motivo en llano.
- **Paquetes R**: sin huella SHA-256 fijada en código no se descarga
  ni se instala ningún paquete de CRAN; con huella, se descarga el
  tarball, se verifica y se instala el archivo local verificado, no
  la URL. Hoy no hace falta ningún paquete (R base), así que ninguna
  huella está fijada todavía.
- **Catálogo**: buscar en singular encuentra el plural («cobro»,
  «impago», «duplicado», «factura vencida»); antes devolvía cero
  resultados. El nombre exacto sigue mandando.
- **Comprobar calidad**: «único» y «lista» tratan -0 y 0 como el
  mismo número; los decimales cuentan la notación científica
  (1e-05 son 5); los límites rechazan «2_0»; un valor permitido de
  lista que no encaja con el tipo de la columna se rechaza al
  preparar la regla en vez de hacerla imposible en silencio.
- **Modificar valor**: un resultado que no cabe en un número finito
  (1e308 × 1e308) es error llano atómico, no un entero de 616 cifras
  en una columna de número; el aviso ya no escribe cifras enormes.
- **Llegada y plantillas**: cada carga guarda sus columnas
  (migración 0014) y las filas vuelven al formato compacto sin
  repetir nombres, sin reinterpretar el historial al recargar
  reordenado; subir un archivo respeta el bloqueo
  durante una ejecución y el cerrojo de mutaciones; recargar es
  atómico (carga y fuente, o nada) y crear desde plantilla retira el
  proyecto entero si guardar falla a mitad.

## [0.11.11] - 2026-12-15

### Añadido

- **Roles y panel de administración** en modo servidor: primera
  cuenta administradora (en instalaciones anteriores, la activa más
  antigua al migrar), panel en Ajustes solo para admin —crear
  cuentas con registro cerrado, roles, desactivar/reactivar, cuota
  de subida y borrar con confirmación— y CLI `cuentas`,
  `hacer-admin` y `quitar-admin`. Nunca se deja el servidor sin
  admin activo ni se desactiva/borra la propia cuenta.

### Corregido

- **Seguridad servidor**: una cuenta ya no puede conectar a
  archivos de base de datos del servidor ni a bases de su red
  interna (antes podía leer/escribir `cuentas.db` y apropiarse de
  la administración); «Mi código Python» en servidor no se ejecuta
  sin aislamiento del sistema, igual que R. La promoción a admin
  solo ocurre en la migración de roles, no en cada arranque.
- **Plantillas**: el ajuste de columnas finales ya no rompe en
  sectoriales con variante preseleccionada; columnas duplicadas o
  ajuste vacío se rechazan en llano. Soltar un archivo con huecos
  de plantilla sin cargar pregunta destino en vez de crear una
  fuente desconectada.
- **Llegada**: el historial guarda cada carga con sus nombres de
  columna; recargar con columnas reordenadas ya no reinterpreta
  las cargas antiguas.

## [0.11.10] - 2026-12-15

### Corregido

- **Modo servidor, copias**: restaurar rechaza rutas absolutas,
  `..`, enlaces y cualquier entrada fuera de la copia; el manifiesto
  se valida (correo, cuenta y versión) y la base se comprueba entera
  antes de sustituir nada. Si algo falla, la cuenta queda como
  estaba. La copia ya no lleva el token de Google anidado ni
  instaladores, y restaurar conserva R, sus paquetes y Parquet.
- **Modo servidor, R y red**: el código R ya no escapa por
  `getAnywhere`, `cat(file=)`, `read.dcf` y similares; en servidor
  solo corre aislado con bubblewrap (sin red ni carpetas ajenas) y
  sin aislamiento no se ejecuta. La clave global de API solo viaja
  a destinos autorizados (`ETLMASTER_FUENTE_API_DESTINOS`) y las
  fuentes API/dirección bloquean la red interna en servidor.
- **Modo servidor, cuentas**: el límite de intentos es atómico con
  peticiones simultáneas; cada cuenta puede cambiar su contraseña y
  administración puede desactivar/reactivar cuentas por CLI. La
  guardia de origen compara también el puerto, incluido IPv6.
- **R**: entorno UTF-8 forzado; «sí» ya no cuenta 0 en silencio con
  locale POSIX.
- **Plantillas**: cada variante cambia el flujo de verdad (también
  en sectoriales, con sus columnas y medidas propias) y ninguna
  rompe con los huecos declarados. La búsqueda usa el backend:
  nombre exacto primero sea general o de sector, puntuación y
  espacios no rompen, una palabra suelta no cambia la variante
  preseleccionada y «a»/«de» no devuelven medio catálogo.
- **Ajuste de columnas**: las columnas finales se validan contra las
  que el flujo produce; una desconocida se rechaza en llano sin
  crear nada.

## [0.11.9] - 2026-12-15

### Corregido

- **Programar**: probar una programación con el proyecto archivado
  ya no deja la vez en curso para siempre ni bloquea el proyecto
  tras desarchivarlo; queda omitida con su motivo, una sola vez.
- **Tipos**: un número ya guardado sin decimales (45.0) encaja en
  una columna entero, igual que el texto «45,0»; 46.5 sigue fuera.
- **Informes**: la copia congelada admite de verdad los formatos
  que la tarjeta ofrece (JSONL, YAML, HTML, SQLite, Avro y, con el
  extra opcional, Parquet, Feather y ORC); antes siempre fallaban.
- **PDF de informe**: la duración se lee en horas y minutos
  (37:45) como en el CSV, no en minutos crudos; con muchas
  columnas el PDF sale apaisado y cabeceras y valores se parten en
  líneas en vez de recortarse.

## [0.11.8] - 2026-12-14

### Corregido

- **Catálogo**: buscar el nombre exacto de una plantilla de sector
  la devuelve primera, no una general que la menciona.
- **Modificar valor**: el porcentaje de cambio mezclando un
  porcentaje con un número se rechaza por ambiguo, como sumar.
- **Modo servidor**: una copia con manifiesto que no es un objeto o
  con archivos repetidos dentro se rechaza en llano sin tocar nada;
  el límite de registro cuenta también los intentos fallidos, y al
  restaurar bien no queda la base anterior en la carpeta.
- **Formatos**: el CSV y el TSV propios conservan un espacio
  inicial de dato al volver a subirlos.
- **Comprobar calidad**: el resumen por regla habla en llano
  («sin repetidos»), no con el identificador interno.

## [0.11.7] - 2026-12-14

### Corregido

- **Formatos**: la fila final vacía de XLSX, ODS y HTML ya no se
  pierde en silencio: se avisa en llano de que no se ha cargado.
- **Catálogo**: buscar encuentra las 62 plantillas (las tres
  heredadas General incluidas) y el nombre propio manda en el
  ranking («juntar» es Juntar dos archivos primero).
- **Modificar valor**: sumar/restar/media/mínimo/máximo mezclando
  porcentaje con número se rechaza por ambiguo; multiplicar sigue
  aplicando el porcentaje a la cantidad. Plural de apartadas.

## [0.11.6] - 2026-12-14

### Añadido

- **Modo servidor multi-cliente** (opt-in con
  `ETLMASTER_MODO_SERVIDOR=1`; el modo local sin cuentas no cambia):
  registro, inicio y cierre de sesión con contraseña scrypt salada,
  cookie HttpOnly/SameSite con expiración, token CSRF en cada cambio,
  límite de intentos y mensajes que no dicen si una cuenta existe.
  Cada cuenta tiene su propia base SQLite y su carpeta de datos
  (proyectos, token de Google, paquetes de R y programaciones no se
  comparten; sin sesión la API responde 401). Pantalla de acceso y
  cuenta con cerrar sesión en la interfaz.
- **Copia de seguridad por cuenta**: descargar y restaurar el ZIP de
  la propia cuenta desde Ajustes (validado antes de tocar nada; la
  copia de otra cuenta no se restaura) y por CLI con
  `etlmaster copia|restaurar <correo> <archivo>`. No viajan la
  contraseña ni el token de Google.
- **R en servidor**: instalación automática desactivada (solo quien
  administra el servidor puede instalarlo fuera de la aplicación, con
  aviso claro), ejecución con temporales, HOME y biblioteca de
  paquetes dentro de la carpeta de cada cuenta.
- **Matriz contrastada de formatos y bases de datos**
  (`docs/formatos-y-bases-de-datos.md`), comprobada con tests contra
  el código: entrada y salida completas y 10 bases de datos con
  estado honesto (7 probadas; Db2, Access y SAP ASE con su límite).
- Guía del modo servidor (`docs/modo-servidor.md`) con sus límites
  antes de producción pública: TLS con dominio, correo de
  recuperación, administración y escala.

## [0.11.5] - 2026-12-14

### Corregido

- **Catálogo primera pantalla**: ⭐ General primera y activa al abrir
  el cuadro emergente, tarjetas compactas con las variantes en la
  ayuda (ⓘ) y búsqueda con palabras en todo el catálogo.
- **Modificar valor**: un porcentaje multiplica y divide como
  fracción (10 % de 200 son 20); sumar y promediar sigue en puntos.
- **Comprobar calidad**: las reglas de signo y decimales solo valen
  en columnas de número (antes podían reventar en fecha/texto), los
  decimales cuentan con miles español e inglés, único y lista
  comparan por tipo (1, 1.0 y «01» son el mismo número) y el aviso
  de cuentas cuadra con la salida final.
- **Aislamiento por proyecto**: guardar el lienzo o el banco ya no
  acepta apuntar a la fuente o la salida de otro proyecto.
- **Código R tocado**: la referencia indirecta a funciones
  prohibidas («f <- scan») y «:::» quedan rechazadas, con más
  funciones de sistema tapadas en el entorno de ejecución.
- **Copias de proyecto**: las programaciones viajan en el archivo
  .etlmaster y al importar entran pausadas, con aviso en la revisión.
- **Formatos**: el CSV de una sola columna con decimales se puede
  volver a subir, XLSX conserva inf/nan como texto fiel y SQLite
  guarda enteros fuera de su rango como texto sin aproximarlos.

## [0.11.4] - 2026-12-14

### Corregido

- **Primera pantalla = catálogo**: al entrar en Proyectos se abre el
  cuadro emergente del modelo; el atajo «Juntar dos archivos» usa la
  plantilla general, no «Conciliar banco con facturas».
- **Firma R**: se exigen MD5 publicado por CRAN y SHA-256 fijado del
  mismo instalador; certificado ilegible ya no bloquea si ambas
  huellas coinciden, firmante legible distinto sigue bloqueando.
- **Honestidad del banco**: bosque y meta-análisis declaran su
  implementación sin paquete CRAN en el propio texto de la pieza.

## [0.11.3] - 2026-12-14

### Corregido

- **Banco 30/33 de verdad**: mixtos (`nlme`), bosque aleatorio
  (`rpart` por remuestreo), meta-análisis y red de relaciones (R
  base) ya no dependen de paquetes CRAN sin fijar; ninguna pieza
  queda «no disponible». 3 comodines declarados por «Mi código R».
- **Catálogo como modelo**: cuadro emergente en Proyectos con menú
  cuadrado de categorías a la izquierda (⭐ General destacada),
  tarjetas a la derecha con botón de información a su detalle y
  variantes visibles con explicación; clic fuera pide confirmación.
- **Aviso R en cabecera**: en la fila Proyecto/Etapa, a la derecha y
  en ámbar si falta R, con explicación breve al pasar el ratón e
  instalación automática en un clic en el propio aviso, como en el
  banco. La huella oficial de CRAN decide la instalación en Windows
  aunque el certificado sea ilegible.
- **«Modificar valor» usable**: editor por clave (valor de la clave
  y columna, con sugerencias de claves reales), destino por clave y
  operaciones que se ajustan a los tipos elegidos; sin JSON a mano.
- **Validaciones por tipo y formato**: las reglas de «Comprobar
  calidad» cambian según el tipo de columna (fecha, número, texto,
  sí/no, documentos…) con formato concreto, longitud, decimales,
  único, signo y tipo correcto, cada una con su explicación.

## [0.11.0] - 2026-12-14

### Añadido

- **Catálogo general por operación**: 62 plantillas (41 General,
  segunda tras Todos, y 21 con el nombre de cada sector declarando su
  base), variantes con selector visible y explicaciones —«Todo lo
  del primer archivo», «Lo que no tiene pareja»— y «Elegir columnas
  finales» como ajuste aparte. Botón de información arriba a la
  derecha de cada tarjeta a su detalle. 54 problemas y 50 preguntas
  guiadas catalogados sin inventar.
- **Banco híbrido**: «¿Qué quieres saber?» con las 50 preguntas crea
  piezas reales; formulario guiado por campos, lista accesible y
  lienzo sobre el mismo grafo. 12 piezas nuevas y 18 variantes
  cubren 30 de 33 huecos estadísticos con R como motor principal
  externo guiado; 3 comodines declarados por «Mi código R». Paquetes
  CRAN sin versión y huella fijadas se declaran no disponibles, sin
  compilar ni fingir el cálculo.
- **Nodo «Modificar valor»** por clave estable: dos o más valores,
  operación según tipos y destino por clave o columna nueva, todo o
  nada con cuentas reconciliadas.
- **Cuarentena de código importado**: R/Python importado no se
  ejecuta hasta aprobar su huella SHA-256 exacta; si cambia, vuelve
  a cuarentena. Catálogo cerrado de paquetes R y plan de medición
  de sesión persistente sin afirmar medición.

## [0.10.90] - 2026-12-14

### Cambiado

- **Todos los avisos de que falta R llevan instalación en un clic**:
  R es una dependencia externa guiada, no viene incluido en
  ETLMaster. Mientras falte, el aviso es permanente en el banco y
  en Ajustes, claro y orientativo (qué falta, qué sigue
  funcionando, qué espera en ámbar y qué hacer), y cada aviso de
  falta de R —pieza, «Mi código R», editor, enviar a dashboard,
  Informes, ayuda, mensajes del servidor y Ajustes— lleva en el
  propio aviso «Instalación automática de R», que arranca la
  instalación con permiso expreso sin limitarse a llevar a
  Ajustes. «Seguir sin esta pieza» recoge la explicación pero
  deja la acción. En Docker y desde el móvil el botón explica el
  camino bueno (iniciar.bat / propio equipo). Al instalar,
  banco e Informes se repintan y los avisos desaparecen.

## [0.10.89] - 2026-12-14

### Corregido

- **Instalación automática de R en Windows**: la comprobación de firma
  exigía firmante «R Foundation», pero el instalador oficial de R para
  Windows lo firma Martyn Plummer con su certificado personal de
  Sectigo, así que rechazaba siempre el instalador bueno (en el equipo
  de Angel: «UnknownError, sin firmante»). Ahora se aceptan los
  firmantes reales, el certificado embebido se lee aunque Windows no
  complete la cadena de certificados y, si la huella coincide con la
  oficial de CRAN, la instalación sigue con un clic.

## [0.10.88] - 2026-12-14

### Añadido

- **La descarga de salida lleva la fecha de ejecución (nocturna ciclo 15)**:
Salida: descargar el resultado de cada mes se llamaba siempre igual y sobrescribía el del mes anterior en descargas. Ahora el nombre lleva la fecha de la ejecución (Europe/Madrid); el resultado anterior confirmado sigue llevando su fecha y hora. Capturas 415-416.

## [0.10.87] - 2026-12-14

### Añadido

- **La copia congelada lleva su fecha en el nombre (nocturna ciclo 14)**:
Informes: la copia fija de cada mes se descargaba con el mismo nombre y sobrescribía la del mes anterior en descargas, justo la que había que conservar para comparar. Ahora el nombre lleva la fecha de la copia (Europe/Madrid), en informe y en tarjeta del banco. Capturas 413-414.

## [0.10.86] - 2026-12-14

### Añadido

- **Mismo nombre de columna, otra forma, sin alarma (nocturna ciclo 13)**:
Recarga mensual: cabeceras en mayúsculas o con espacios («IMPORTE», « Importe ») avisaban de columnas nuevas y ausentes como si fuera otro archivo. Ahora se reconoce el mismo nombre con otra forma y se dice en llano qué hacer (los pasos buscan el nombre exacto), sin renombrar nada en silencio. Capturas 411-412.

## [0.10.85] - 2026-12-14

### Añadido

- **Valor p sin cero también en la tabla del banco (nocturna ciclo 12)**:
Piezas del banco con R real y datos límite: todo se explica en llano, pero la tabla de correlación/regresión enseñaba la columna «valor p» en crudo en el panel (0,00 o notación científica). Ahora el panel la enseña «< 0,001» por debajo de 0,001, como las cifras y los supuestos. Capturas 409-410.

## [0.10.84] - 2026-12-14

### Añadido

- **Cabecera compacta en móvil estrecho (nocturna ciclo 11)**:
Accesibilidad a 320 px: la cabecera se apilaba en vertical y ocupaba toda la primera pantalla. Ahora las etapas van en una fila desplazable de lado con objetivos de 44 px, proyecto y tema comparten fila y «Sin avisos» queda fijo a la izquierda de la fila. Capturas 407-408.

## [0.10.83] - 2026-12-14

### Añadido

- **La foto exportada no queda huérfana al importar (nocturna ciclo 10)**:
Exportar/importar con datos: la foto viajaba pero apuntaba al id de salida del equipo de origen y el histórico importado salía vacío. Ahora viaja por clave de salida y se reengancha al importar; los archivos antiguos se rescatan por el nombre de salida. El diálogo declara que programaciones e historial no viajan. Capturas 405-406.

## [0.10.82] - 2026-12-14

### Añadido

- **La prueba programada consta en curso (nocturna ciclo 9)**:
Programar: «Ejecutar ahora» lanzaba el hilo sin registrar nada, la respuesta volvía con el historial vacío y una revisión por horario en ese hueco chocaba con la prueba y quedaba con error. Ahora la prueba consta en curso antes del hilo, como la ejecución manual, y la vez por horario coincidente queda omitida con su motivo. Capturas 403-404.

## [0.10.81] - 2026-12-14

### Añadido

- **Importes en euros detectados como número (nocturna ciclo 8)**:
Formatos de llegada: el extracto del banco con «1.234,56 €» y el pago contable «(250,00 €)» se detectaba como texto. Ahora la moneda en un extremo (€ o EUR) es adorno y el importe es número, con la llegada en bruto intacta; «12 €/mes» sigue sin ser un número. Capturas 401-402.

## [0.10.80] - 2026-12-14

### Añadido

- **Histórico sin recargar las filas de cada foto (nocturna ciclo 7)**:
Volumen tipo analista (100.000 pedidos): listar Salida recargaba todas las filas de cada foto para sumar el histórico (1,5 s por foto). Ahora los totales se guardan con la foto al congelarla y el histórico los usa; las fotos antiguas sin totales se siguen sumando desde sus filas. Capturas 399-400.

## [0.10.79] - 2026-12-14

### Añadido

- **Valor p sin cero imposible en el banco (nocturna ciclo 6)**:
Diagonal de entornos y banco con R real: un contraste muy claro devolvía p = 0 por redondeo y se enseñaba «valor p = 0». Ahora por debajo de 0,001 se enseña «< 0,001» en supuestos, avisos, texto con huecos y cifras. Sin R, la pieza queda en espera con sus descriptivos y sin p inventado. Capturas 397-398.

## [0.10.78] - 2026-12-14

### Añadido

- **Plantillas con las palabras del integrador y la asesoría (nocturna ciclo 5)**:
Simulación anual de servicios técnicos, administración de fincas, integrador de datos, cadena multisede y analista: «integrador datos migración clientes sistemas» y «asesoría fiscal nóminas clientes» ahora encuentran su plantilla la primera, sin romper las búsquedas de RRHH ni transporte. Capturas 395-396.

## [0.10.77] - 2026-12-14

### Añadido

- **Columnas reordenadas sin alarma en el mes nuevo (nocturna ciclo 4)**:
Simulación anual de cooperativa, municipal, RRHH, transporte y alojamiento: si el archivo del mes trae las mismas columnas en otro orden, se dice en llano y sin alarma («solo ha cambiado el orden, no rompe nada»), en vez del aviso de revisar el lienzo. Si falta una columna de verdad, el aviso serio sigue. Capturas 393-394.

## [0.10.76] - 2026-12-14

### Añadido

- **Corrección de un cierre marcada en el histórico (nocturna ciclo 3)**:
Simulación anual de fábrica, constructora, agencia, correduría y energía: dos fotos con la misma fecha son una corrección de ese cierre (certificación corregida, factura refacturada, prima regularizada), no dos meses. El histórico de Salida las marca y explica que la comparación es contra la foto que corrige. Capturas 391-392.

## [0.10.75] - 2026-12-14

### Añadido

- **Valores que dejan de venir en el mes nuevo y ajustes de presentación (nocturna ciclo 2)**:
Simulación anual de restaurante, distribuidora, inmobiliaria, clínica y academia: al recargar el mes siguiente se avisan también los valores que dejan de venir (la sede que cierra, el profesional que se va), en llano y sin tocar lo guardado. Presentación: el README deja por el momento las secciones «Cómo probarlo» y «Límites honestos», «Para quién» va por tipo de usuario sin nombres propios y el paso Programar se explica por su beneficio. Capturas 389-390.

## [0.10.74] - 2026-12-14

### Añadido

- **Histórico mes a mes con variación en % y acumulado (nocturna ciclo 1)**:
Simulación anual de autónomo, gestoría, analista, tienda y ecommerce: el histórico de Salida enseña ahora, junto a la diferencia frente al cierre anterior, su variación en % y el acumulado de los cierres guardados por columna. Sin base honesta (primera foto o cierre anterior a cero) no se presenta %. Capturas 387-388.

## [0.10.73] - 2026-12-14

### Añadido

- **Excepciones del mes nuevo e histórico mes a mes (simulaciones)**:
Al recargar el archivo del mes siguiente, las excepciones se ven
  en llano y se tratan sin romper lo guardado: columnas nuevas y
  ausentes, valores nuevos por columna y valores que no encajan,
  con la carga anterior conservada en el historial. En Salida, cada
  salida enseña su histórico mes a mes: foto congelada por cierre,
  filas y totales con la diferencia frente al mes anterior, sin
  perder los meses anteriores. Capturas 383-385.

## [0.10.72] - 2026-12-14

### Añadido

- **Descubrimiento de R en Salida y de repetir por sede/grupo (simulaciones)**:
En Salida, bloque breve sobre el banco: qué piezas ejecutan R
  (Comparar grupos, Tabla de contingencia, Correlación, Regresión
  lineal, Serie temporal y Mi código R) y qué sigue funcionando sin
  R. En Trabajo, si una fuente trae columna sede, grupo o centro, el
  lienzo propone «Repetir pasos por cada…» con sus valores reales,
  sin crear nada hasta pulsar; la salida juntada lleva la procedencia
  por grupo y cuentas reconciliadas. Capturas 380-382.

## [0.10.71] - 2026-12-14

### Añadido

- **Plantillas que se encuentran con las palabras de cada perfil (simulaciones)**:
Simulación de utilidad real: 9 de 24 perfiles no encontraron
  plantilla. Nuevas para transporte (coste por camión y ruta),
  alojamiento (ocupación por mes y canal), servicios técnicos
  (avisos por técnico) y administración de fincas (cuotas por
  comunidad); refuerzo de palabras y tarea en llano en distribuidora,
  constructora, energía, municipal y RRHH. Cada una lleva ejemplo
  guiado ficticio en su tarjeta, sin datos y sin crear nada.
  Catálogo de 24. Capturas 377-379.

## [0.10.70] - 2026-12-13

### Corregido

- **Cabecera que tapaba a zoom 200% o más (testeo 6, punto 19)**:
  reproducido —a 200% la barra y la franja fijas ocupaban más de
  media pantalla y a 300% toda—. Con poco ancho o poca altura
  (zoom alto o ventana estrecha) la barra y la franja dejan de ser
  fijas y se desplazan con la página: todo alcanzable con scroll,
  sin scroll horizontal. Capturas a 200% y 300%.

## [0.10.69] - 2026-12-13

### Añadido

- **Probar en el móvil por la red local (testeo 6, punto 18)**: la
  guardia local impedía la prueba en el móvil. Ahora hay opt-in
  explícito y seguro, apagado por defecto: con
  `ETLMASTER_RED_LOCAL=1` en el `.env` el servidor escucha también
  en la red de casa y exige el código de sesión generado en cada
  arranque (URL completa en consola y en la tarjeta «Probar en el
  móvil (red local)» de Ajustes; cookie HttpOnly tras abrirla).
  Solo IP privada de casa: una IP pública se rechaza siempre, nunca
  internet. Instalar R o Parquet y conectar Google siguen siendo
  solo desde el propio equipo, aunque el móvil tenga el código.

## [0.10.68] - 2026-12-13

### Corregido

- **Access incluido y Db2 comprobado (testeo 6, puntos 12 y 13)**:
  «sqlalchemy-access» va incluido en el extra `access` y en
  `todas-bd` solo en Windows (arrastra pywin32), así que
  `iniciar.bat` lo instala sin pedir ayuda; en Linux/Docker se
  omite y la instalación no se rompe. Si falta el controlador ODBC
  de Microsoft, el aviso lo nombra en llano (Access Database
  Engine, 64 bits) en vez de decir que Access solo va en Windows
  estando ya en Windows. Db2 no arranca en la VM de desarrollo
  (sin demonio Docker, podman sin overlay y la imagen exige
  privilegios): causa exacta y kit de PC actualizados, sin
  presentarlo como probado aquí.

## [0.10.67] - 2026-12-13

### Corregido

- **Aviso de R explicado y botón de instalación automática visible
  (testeo 6, puntos 9 y 10)**: junto al aviso «En espera: falta R» de
  Ajustes y ayuda va ahora la explicación en llano —qué falta, para
  qué sirve R, qué sigue funcionando sin él y cómo instalarlo— y la
  pieza del banco que espera a R explica lo mismo donde salta el
  aviso. El botón pasa a llamarse «Instalación automática de R» y se
  ve desde el principio, no solo tras comprobar; solo se oculta con
  R listo o en Docker, donde no puede cumplir y la explicación dice
  el camino correcto (arrancar la copia de iniciar.bat y pulsar ahí
  el botón). Consentimiento, progreso y error con motivo intactos.

## [0.10.66] - 2026-12-13

### Corregido

- **Semilla Firebird con la ruta real de isql**: el comando
  documentado usaba `isql-fb`, que no existe en la imagen
  `jacobalberty/firebird:3.0` y fallaba en el PC de Angel. El
  cliente se llama `isql` y vive en `/usr/local/firebird/bin`,
  fuera del PATH del contenedor; el comando de
  `bd-pruebas/README.md` y de la propia semilla lleva ahora la
  ruta completa `/usr/local/firebird/bin/isql`. Verificado
  sembrando contra el servidor de la imagen: `clientes` con
  3 filas y `clientes_destino` vacía.

## [0.10.65] - 2026-12-13

### Cambiado

- **Programar: título «Hora» a secas (testeo 5, punto 15)**: el
  campo de «6 · Programar» se titula «Hora» y el subtexto de debajo
  explica que es la hora del sistema de este equipo con su zona
  detectada (por ejemplo Europe/Madrid); la ayuda dice que la zona
  se enseña debajo de la hora. La semántica de hora del sistema
  (0.10.62) no cambia.
- **Tema con cuatro opciones (testeo 5, punto 19)**: Claro, Oscuro,
  Automático e Igual que el sistema, en cabecera y Ajustes,
  sincronizados y persistentes en este navegador. Automático es
  ahora de día claro y de noche oscuro: claro de 07:00 a 21:00 y
  oscuro de 21:00 a 07:00, hora local del navegador, declarado en
  Ajustes; se reevalúa al cargar (sin parpadeo, desde el script de
  cabecera) y cambia solo al cruzar la franja sin recargar, con
  temporizador hasta el siguiente cambio y revisión al volver a la
  pestaña. Igual que el sistema es el antiguo Automático: sigue el
  tema claro u oscuro del equipo (prefers-color-scheme) y reacciona
  si el equipo cambia. Migración declarada: quien tuviera guardado
  el antiguo «automático» pasa una sola vez a «Igual que el
  sistema», sin que le cambie el aspecto de golpe. El aviso de
  equipo en oscuro para quien nunca eligió sigue como estaba e
  imprimir sigue en claro también de noche.
- **Capturas 363-366 en el repo**: las capturas de la entrega
  anterior (banco grande, 0.10.64), que quedaron fuera del repo,
  entran ahora en docs/capturas/ con el mismo nombre
  (363-banco-lienzo-completo-pieza-nueva-visible,
  364-banco-laterales-recogidas-independientes, 365-banco-movil-390
  y 366-banco-oscuro). Tal como quedaron en origen, 363 y 364 son
  el mismo archivo byte a byte; se copian tal cual, sin inventar
  una captura distinta.

## [0.10.64] - 2026-12-13

### Cambiado

- **El banco es el lienzo y las opciones van arriba (testeo 5,
  punto 10 y Extra)**: el banco de construcción de Salida deja de
  ser una rejilla paleta/lienzo/panel con el lienzo pequeño en el
  centro. Todo el bloque es el lienzo, a todo el ancho y
  min(720px, 78vh) de alto, como en Trabajo, y arriba van el
  buscador de piezas, los grupos por familia (chips que despliegan
  la paleta superpuesta sin mover el lienzo), Ejecutar todo,
  guardar tu conjunto de pasos, el zoom, Volver al centro
  (encuadra todas las piezas), el modo enfoque, la lista de pasos
  alternativa y la letra A−/A+. El panel «Datos que pasan aquí»
  vive debajo del lienzo, recogido al entrar y desplegado al
  elegir una pieza o un cable, sin robar lienzo. Paleta y panel se
  recogen con su botón «Recoger» (fuera «Plegar» como etiqueta),
  independientes de verdad: recoger una no cambia la otra y el
  contenido se recoge, no solo la cabecera. La pieza nueva nace a
  la vista, debajo de la elegida si ese hueco está libre, y la
  vista se encuadra en ella; arrastrar una pieza al borde desplaza
  la vista sola, como en Trabajo, y arrastrar en el vacío mueve la
  vista. Cables centro-lado, clic derecho/Mayús+F10, primer clic
  selecciona y segundo abre, y la lista alternativa quedan como
  estaban.
- **Debajo del banco no queda nada (testeo 5, Extra)**: fuera las
  tarjetas y secciones bajo el banco en Salida (calcular sobre
  esta salida, programar e informes resumidos, y los textos largos
  bajo el lienzo; la explicación vive en el ⓘ del banco).
  «Enviar a dashboard» sigue en la pieza y en el panel, Informes
  en su pestaña 5 y Programar en su pestaña 6, sin duplicar y sin
  redirecciones automáticas. Sin pieza de errores en el banco R
  (punto 12: no tiene sentido ahí).
- **«Volcar en otra tabla» en todas partes**: el paso se llama así
  en el paso, el buscador, la ayuda, las plantillas y los
  mensajes, sin ningún otro nombre visible. El id interno sigue
  siendo «mapear» por compatibilidad de proyectos guardados y el
  buscador sigue encontrándolo por «mapear» (alias oculto).

## [0.10.63] - 2026-12-13

### Cambiado

- **Para qué sirve unir dos tablas, en su editor (testeo 5, punto
  5)**: Angel seguía sin ver para qué se usa realmente la unión, así
  que el editor de «Unir dos tablas» enseña el ejemplo al abrirlo,
  sin esconderlo tras el ⓘ: pedidos (pedido, cliente, importe) más
  clientes (cliente, nombre, teléfono) dan los pedidos completados
  con el nombre y el teléfono de cada cliente, porque las dos tablas
  comparten el cliente, sin teclearlo ni copiarlo a mano pedido a
  pedido. Las tres mini-tablas enseñan también el pedido que no
  empareja con ningún cliente y el texto dice en llano qué pasa con
  él según «Qué filas se quedan»: con «todas las de la principal» se
  queda con el nombre y el teléfono vacíos, con «solo las que
  coinciden en las dos» no sale, con «todas las de las dos» se quedan
  también los clientes sin pedidos, y las opciones «solo las… sin
  coincidencia» dejan justo las que no emparejan. La descripción, el
  ejemplo de la ayuda del paso y la ayuda de «Qué filas se quedan»
  cuentan lo mismo, con JOIN solo como alias secundario y sin jerga
  SQL como protagonista. La semántica de la unión no cambia.
- **El ⚠ de una columna alterna «solo filas con errores» (testeo 5,
  punto 7)**: en el panel de datos, la cabecera de una columna con
  valores que no encajan ya no lleva el ⚠ dentro del botón de
  ordenar: ordenar y el ⚠ son dos botones hermanos, nunca anidados.
  Un clic en el ⚠ activa «solo filas con errores» y otro clic lo
  desactiva y vuelve a todas, además del conmutador «Todas / Solo
  filas con errores» que ya había, con el estado sincronizado entre
  los tres (aria-pressed al momento y al repintar) y el contador
  saliendo de la misma consulta, así las cifras que se ven son las
  filas que llegan. El botón ⚠ lleva etiqueta en llano («Ver solo
  las filas con errores: hay valores que no encajan en «importe»»),
  objetivo táctil de 44 px, foco visible y, tras repintar, el foco
  vuelve al mismo ⚠ para poder desactivarlo con el teclado sin
  perder el sitio. La ayuda de Trabajo lo dice también.

## [0.10.62] - 2026-12-13

### Cambiado

- **Programar en hora del sistema (testeo 4, punto 21)**: «que no
  sea Hora Madrid que sea hora sistema». La pestaña «6 · Programar»
  usa la zona horaria del sistema operativo del equipo donde corre
  ETLMaster, detectada en el servidor sin dependencias nuevas
  (variable TZ si nombra una zona IANA, registro de Windows con su
  equivalencia IANA —«Romance Standard Time» es Europe/Madrid— o
  /etc/localtime en Linux/macOS, con la zona de
  `astimezone().tzinfo` como último recurso) y etiquetada con su
  nombre en interfaz, ayudas, resumen, descripción, próxima vez e
  historial: «Hora del sistema (Europe/Madrid)» o la que sea,
  nunca «hora de Madrid» como norma. Cálculo de próxima vez en hora
  de pared del sistema con su cambio de hora de primavera y otoño
  respetado igual que antes (hora inexistente justo después del
  salto, repetida a la primera; mensual 29/30/31 el último día en
  meses cortos); instantes guardados en UTC consciente, sin
  mezclar naive/aware. Compatibilidad: las programaciones
  guardadas solo tenían hora de pared, sin zona; ahora se
  interpretan en hora del sistema —en un equipo cuya zona sea
  Europe/Madrid no cambia nada; en otro, el instante guardado se
  enseña en la nueva hora y la próxima se recalcula al crear,
  editar, activar o tras tocar—. Las demás fechas de negocio de
  la app (tipos, informes) siguen en Europe/Madrid: solo cambia
  Programar.

## [0.10.61] - 2026-12-13

### Cambiado

- **Salida breve (testeo 4, punto 14)**: la tarjeta de salida ya no
  enseña el conteo de filas («11 filas») ni todas las columnas por
  defecto. Un botón pequeño «👁 Ver datos» sustituye a «Ver esta
  salida» y abre el panel de datos como antes; si las columnas
  cambiaron desde la ejecución, quedan en un desplegable cerrado.
  La advertencia amarilla que abrumaba pasa a aviso que informa:
  tono neutro, letra pequeña y texto en llano («Todavía sin
  ejecutar…», «Esto es el resultado anterior…»); rojo solo si impide
  seguir y el ámbar «En espera: falta R» se mantiene donde aplica.
  Ayudas actualizadas.
- **Laterales del banco con mejor aspecto (punto 15)**: paleta de
  piezas y panel «Datos que pasan aquí» más anchos (248/368 px),
  con cabecera, título claro y ayuda breve; al plegarse quedan como
  riel digno con su nombre en vertical y objetivo táctil amplio, sin
  texto aplastado. Claro, oscuro y móvil sin scroll horizontal y
  objetivos de 44 px o más.
- **«Mi código Python · paso avanzado» (punto 17)**: corregido el
  «Pythonpaso» sin espacio del listado de operaciones; la etiqueta
  «· paso avanzado» se ve como chip en todo el listado.
- **«Mi código R» como «Mi código Python» (punto 17)**: el código se
  escribe en su ventana de edición al crear o editar la pieza, con
  la plantilla ya dentro, sin tener que conectarla primero ni ir
  después a un apartado «Ver código R». Deshacer y vuelta a la
  plantilla dentro del editor; sandbox, límites, semilla visible y
  ámbar «En espera: falta R» intactos; solo se ejecuta al pulsar
  ejecutar.
- **«Volcar en otra tabla» (decisión de Angel)**: el paso de mapear
  se llama así (antes «Añadir filas a otra tabla»; id interno
  «mapear» por compatibilidad y el buscador sigue encontrándolo por
  «mapear» y «añadir filas»). El mapeo de columnas es una función
  dentro del paso, sin nodo «mapear» suelto: la tabla de destino
  conserva sus filas y recibe debajo las volcadas de la original
  según el mapeo, descartando lo no especificado. «Unir dos tablas»
  queda como el JOIN de SQL: añade valores de otra tabla que
  comparte clave con la principal.

### Añadido

- **Clic derecho en el banco (extra)**: como en Trabajo con los
  datos, clic derecho o Mayús+F10 en una pieza abre su menú
  (editar, ver datos, ayuda, ejecutar hasta aquí, conectar desde
  aquí, ver código R, enviar a dashboard si es apta —deshabilitado
  con su motivo si no— y eliminar), también desde la lista de
  piezas; en un cable, ver los datos que pasan y quitarlo. Menú con
  flechas, Inicio/Fin, Escape con vuelta de foco y objetivos de
  44 px.

## [0.10.60] - 2026-12-13

### Añadido

- **«Ver filas con errores» (testeo 4)**: paso nuevo en Limpiar,
  tipo Write-To-Log / «No hace nada» de Spoon. Recibe las filas
  apartadas que la persona dirija explícitamente en el lienzo, las
  enseña tal cual con su motivo en una columna final «motivo del
  error» y puede conectarse a una Salida para exportarlas como
  cualquier tabla. Admite dirigirle los errores de varios pasos: se
  juntan uno debajo de otro uniendo columnas (una columna con tipos
  distintos según el origen sale como texto, dicho en el aviso).
  Cuentas reconciliadas en el aviso: entraron = salen, ninguna
  descartada. El panel de datos sugiere el paso cuando hay filas
  apartadas.
- **Error Handling descubrible**: clic derecho (o Mayús+F10) en un
  paso o fuente y «Dirigir errores a…» crea un «Ver filas con
  errores» nuevo o elige uno existente y le dirige la salida de
  error, visible en el lienzo; el selector al arrastrar la flecha
  dice que a ese paso las filas llegan con su motivo. Sin atajos
  ocultos como única vía (Mayús+botón derecho sigue valiendo). Si
  nadie recoge los errores, el comportamiento es el de siempre y el
  rechazo de filas que no encajan en una salida tipada sigue sin
  dejar rastro tras Omitir o expirar el aviso: recogerlas es una
  elección explícita en el lienzo, declarada en la ayuda.

### Cambiado

- **«Cambiar valores» sustituye a «Modificar un único valor»**
  (mismo id interno): editor visual sobre la tabla que llega —se
  pulsa la celda concreta en la tabla (primeras 15 filas visibles,
  lista de filas hasta la 100) o se eligen columna y fila en las
  listas, con la columna siempre elegida de la lista real, nunca
  escrita a mano— y admite varios cambios en un paso. Cada cambio
  guarda la fila elegida y el valor que la celda tenía al elegirla
  como guarda. Atómico: si una fila ya no existe, la celda ya no
  vale lo que valía, el valor nuevo no encaja con el tipo o la
  misma celda aparece dos veces, error en llano con las cifras y ni
  una celda cambiada. Cuentas reconciliadas en el aviso (celdas y
  filas cambiadas; entraron = correctas + error). Los pasos
  guardados del antiguo siguen ejecutando igual por su columna y
  valor de referencia, y al editarlos ese cambio se ve ya en la
  lista nueva.

## [0.10.59] - 2026-12-13

### Cambiado

- **Trabajo, testeo 4 (puntos 8, 9, 10, 11 y extra de columnas)**:
  retirado el aviso «te quedas en…» de todos los mensajes (era
  depuración); sin redirecciones automáticas y con el botón
  opcional «Ir a…» que ya existía. «Eliminar una columna» pasa a
  «Eliminar columnas»: se marcan una o varias columnas de la tabla,
  las filas quedan intactas, las cuentas se reconcilian
  (columnas antes - eliminadas = después) y los pasos guardados
  con el parámetro antiguo de una sola columna siguen ejecutando.
  La unión de tablas permite no elegir ninguna columna de la
  segunda tabla: el resultado es la principal con las filas
  emparejadas según la clave y el tipo de unión, sin columnas
  añadidas; su ayuda responde la duda en llano (añade valores de
  otra tabla que comparte clave —mismos clientes, pedidos o
  fechas—, la unión que en SQL se llama JOIN; juntar tablas
  distintas poniendo filas una debajo de otra es «Apilar tablas»).
  «Mapear tabla» pasa a llamarse «Añadir filas a otra tabla» (id
  interno «mapear» por compatibilidad) con semántica nueva: la
  tabla de destino conserva sus filas tal cual y se le añaden
  debajo las importadas de la original según la asignación de
  columnas, descartando las de origen no especificadas y dejando
  vacías en las importadas las de destino sin asignación; cuentas
  filas de destino antes + importadas = resultado, y las
  importadas que no encajan en el tipo de destino van apartadas
  como hasta ahora. Los pasos guardados antiguos ejecutan con la
  semántica nueva declarada, sin migración destructiva.
- **Columna existente nunca a mano (extra del testeo 4)**: auditoría
  de todos los pasos del lienzo y piezas del banco; donde se
  referencia una columna existente se elige de la lista de
  columnas reales. Corregidos los campos de texto que quedaban sin
  conectar (columna única, lista de columnas y editores de
  condiciones/claves/orden/calidad): ahora selector vacío con la
  elección guardada y aviso de conectar el paso. Siguen siendo
  texto la columna nueva, el nombre nuevo al renombrar, los
  valores, las expresiones y el código avanzado.

## [0.10.58] - 2026-12-13

### Añadido

- **Piezas avanzadas abiertas en ambos bancos** (decisión de Angel):
  control estricto en los dos, solo entra una tabla y sale una
  tabla, sin archivos, red ni sistema operativo, con aviso de paso
  avanzado y cuentas reconciliadas de filas que entran y salen.
- **«Mi código R» en el banco de construcción**: paso propio desde
  cero con el contrato del código tocado (entra «datos», sale
  «resultado» tabla o cifra), editor con aviso avanzado, semilla
  visible, deshacer y vuelta a la plantilla, inspección con cuentas
  (entraron/salieron; lo de dentro no se inventa), «Enviar a
  dashboard» si el resultado es apto y espera en ámbar si falta R.
  Solo se ejecuta al pulsar ejecutar. En Linux, si bubblewrap puede,
  R corre además sin red (namespaces) y en solo lectura, con límites
  de tiempo y memoria; en Windows no hay bubblewrap y así se declara.
- **«Mi código Python» en Trabajo** (Operaciones → Avanzado): nodo
  como el script de Spoon/Kettle, la persona escribe su
  transformación con pandas (entran «datos» DataFrame con «pd»/«np»
  cargados, sale «resultado» DataFrame). Sandbox por capas:
  validación AST con lista cerrada de módulos (pandas, numpy y
  biblioteca segura; sin `os`/`sys`/`subprocess`/`socket`/`open`/
  `eval` ni atributos peligrosos, nombrados en llano), proceso hijo
  separado sin shell con entorno mínimo sin secretos y cwd temporal,
  builtins recortados, `__import__` vigilado y gancho de auditoría
  no retirable contra archivos/red/subprocesos, bubblewrap sin red y
  con sistema de archivos mínimo en solo lectura donde puede
  (verificado en Linux), límites de tiempo de pared y CPU, memoria,
  archivo y topes de filas/columnas. Nunca `eval` en el proceso
  principal. La previa del editor no corre al teclear: «Probar mi
  código con la muestra» la ejecuta sobre la muestra etiquetada, y
  la ejecución completa da las mismas cuentas sobre todas las filas.
  El aviso del paso declara qué aislamiento se usó de verdad; en
  Windows/macOS no hay bubblewrap y no se promete aislamiento del
  sistema operativo.

## [0.10.57] - 2026-12-13

### Añadido

- **R, lenguaje del banco, familia 2 (punto 15 del testeo 3)**:
  piezas nuevas construibles con puertos tipados e inspección
  «Datos que pasan aquí» reconciliada. «Correlación» Pearson/Spearman
  con supuestos en llano y n usado (intervalo de Pearson y valor p
  con R; Spearman sin intervalo inventado). «Regresión lineal»
  simple o múltiple eligiendo variables: coeficientes, R² y residuos
  fila a fila inspeccionables en la tabla que pasa (errores estándar,
  t y valores p con R), avisos calculados de colinealidad (VIF),
  residuos extremos y extrapolación. «Serie temporal»: tendencia,
  media móvil centrada, descomposición estacional aditiva básica y
  previsión sencilla con intervalo de predicción de R, declarado sin
  prometer acierto. «Gráfico de investigación»: dispersión con
  recta, residuos, histograma/densidad, caja por grupo y serie con
  previsión y banda, cada uno con su tabla exacta detrás. Paleta por
  familias en llano («Relación entre dos columnas», «Explicar con
  otras columnas», «Series en el tiempo», «Gráficos de
  investigación») y «Enviar a dashboard» en las aptas.
- **Código R visible y editable** también en correlación, regresión
  y serie temporal, con el mismo contrato y frontera declarada de la
  familia 1 (entra «datos», sale «resultado», validación estática,
  entorno propio, `Rscript --vanilla`, tiempo límite y topes,
  bubblewrap en solo lectura si puede, límites honestos sin seguro
  absoluto); los gráficos de investigación enseñan su código sin
  editarlo, como «Gráfico». Semilla visible donde hay aleatoriedad.

### Cambiado

- **Sin R**: descriptivos, frecuencias y gráficos de investigación
  calculan igual y el dashboard funciona perfecto; correlación,
  regresión y el intervalo de la serie quedan «En espera: falta R»
  en ámbar con «Instalar R con ayuda» o «Seguir sin esta pieza»,
  enviables sin intervalo ni valor p inventado. La tabla ya
  calculada de una pieza en espera (residuos, serie) alimenta la
  pieza siguiente, con aviso, en vez de bloquear la cadena.

## [0.10.56] - 2026-12-13

### Añadido

- **R, lenguaje del banco, familia 1 (punto 15 del testeo 3)**: no hay
  plantillas de script de R; R es el lenguaje del banco de
  construcción y el usuario construye con él. Piezas nuevas
  «Descriptivos» (media, mediana, desviación, cuartiles, atípicos
  contados y asimetría, en total o por grupo) y «Frecuencias y
  proporciones» (porcentaje con denominador dicho y ausentes como
  «sin valor»), que calculan también sin R; «Tabla de contingencia»
  (cruce con conteos, esperados, chi-cuadrado/Fisher con supuestos en
  llano, V de Cramér, p simulado con semilla visible cuando toca);
  «Comparar grupos» gana diferencia de medianas y tamaño del efecto
  (d de Cohen y g de Hedges). Puertos tipados, «Datos que pasan aquí»
  reconciliado y «Enviar a dashboard» en las aptas, también sin
  contraste y sin valor p inventado.
- **Código R visible y editable donde aplica**: filtrar, agrupar,
  descriptivos, frecuencias, comparar y contingencia enseñan su
  código generado y la persona experta lo toca; editar marca la pieza
  como «código tocado», con deshacer y «volver al código generado»
  siempre disponibles. El código tocado solo se ejecuta al pulsar
  ejecutar (nunca al abrir, guardar o insertar un componente) y por
  el mismo control estricto: entra una tabla («datos») y sale una
  tabla o resultado («resultado»), sin archivos, red ni sistema, con
  validación previa que nombra lo prohibido, entorno R propio con lo
  peligroso tapado, proceso sin shell con tiempo límite y entorno
  mínimo, y en Linux solo lectura con bubblewrap si puede. Frontera
  honesta declarada en la propia pieza: R no es una caja de arena
  absoluta. Error de R en llano y aislado a la pieza; cuentas
  reconciliadas sin inventar qué filas usó el código tocado.

### Cambiado

- **Mensajes de R corregidos a la nueva realidad**: fuera «los
  elementos Análisis con R y Comparar grupos pueden calcularse» de
  Ajustes y ayuda y del estado de R; ahora R es el lenguaje del
  banco, sin R los descriptivos calculan y lo que contrasta queda
  «En espera: falta R» en ámbar con sus salidas, y el dashboard
  funciona perfecto sin R. El elemento guardado de mediana por grupo
  pasa a llamarse «Mediana por grupo y atípicos (con R)».

## [0.10.55] - 2026-12-13

### Añadido

- **Pestaña «6 · Programar» después de Informes (punto 13 del testeo
  3)**: programación automática en pestaña aparte, con las flechas
  laterales incluyéndola en su orden y sin redirecciones automáticas.
  Horario en lenguaje llano —cada día, cada semana un día concreto o
  cada mes un día concreto, a la hora elegida en hora de Madrid
  (Europe/Madrid, también con el cambio de hora; el día 29, 30 o 31
  cae el último día en los meses más cortos)—, activar o pausar,
  próxima vez visible con su fecha, historial de cada vez con
  resultado y errores en llano, y «Ejecutar ahora para probar» sin
  mover la próxima por horario. Cada vez ejecuta el proyecto entero
  igual que «Ejecutar transformación»: recalcula las salidas
  guardadas con los datos ya cargados, sin enviar nada fuera, sin
  exportar a ningún sitio y sin recargar fuentes, así que respeta
  los permisos ya dados. Límite declarado en la propia pestaña: solo
  se ejecuta con ETLMaster en marcha en este equipo; si la
  aplicación estaba cerrada a su hora, la vez queda en el historial
  como no ejecutada con su motivo, sin fingir y sin ejecutarse de
  golpe al volver. Proyecto archivado, en la papelera o ya
  ejecutándose: también omitido en llano. Migración Alembic 0013 con
  dos tablas nuevas; los proyectos existentes quedan intactos.

## [0.10.54] - 2026-12-13

### Añadido

- **Extra opcional Parquet en Ajustes y ayuda (punto 10 del testeo
  3)**: tarjeta «Parquet, Feather y ORC» como la de R, con detección
  en llano («Parquet listo» con versión y origen, o «En espera: falta
  el extra Parquet» en ámbar con palabras), instalación solo con
  consentimiento expreso, progreso visible con segundos y error con
  el motivo en llano (sin red, huella que no coincide, sin rueda
  para este Python, sin pip o sin permiso de escritura), con
  «Reintentar» que limpia los parciales. Gratis desde PyPI y sin
  permisos de administrador: pyarrow en su versión fijada exacta se
  instala en la carpeta de datos de la app, nunca en el Python del
  sistema, comprobando la huella SHA-256 fijada de lo descargado
  (todas las ruedas oficiales de esa versión) y que escribe y lee un
  Parquet de verdad antes de darlo por instalado. En Docker no se
  ofrece el botón: la tarjeta dice el camino correcto (reconstruir
  la imagen con el extra «parquet» o usar la copia local), sin
  prometer lo imposible. El error al leer o escribir Parquet sin el
  extra ahora apunta a Ajustes y ayuda.

### Cambiado

- **Pieza nueva del banco sin error de entrada (punto 11)**: una
  pieza recién añadida nace «Sin configurar», neutra y con palabras,
  sin errores rojos de campo ni caja ámbar de aviso; los errores
  junto al campo aparecen solo en campos que ya has tocado. Su
  ventana de edición se comporta como la de los nodos: «Editar
  pieza» con borrador hasta Guardar, clic fuera cierra, Escape y
  Cancelar igual, y con cambios sin guardar pregunta antes de
  tirarlos. Primer clic en una pieza la selecciona y segundo clic
  sobre la ya seleccionada abre su edición (teclado igual; arrastrar
  no abre). Guardar admite configuración parcial: queda «Sin
  configurar» hasta terminarla.
- **Las medidas de informes son piezas del banco (punto 12)**: fuera
  el formulario de informe debajo del banco que calculaba contar
  filas, máximo, mediana y demás, y fuera crear informes desde
  Informes. Todo eso es ahora la pieza «Agrupar y resumir» del banco
  de arriba, con las quince medidas (contar filas, sumar, media,
  mínimo, máximo, distintos, primero, último, mediana, percentiles,
  media ponderada y porcentajes), agrupando por uno o más campos,
  inspeccionable en «Datos que pasan aquí» con conteos reconciliados
  (entraron = usadas + ausentes) y «Enviar a dashboard» en las
  aptas. Mismo cálculo que el informe de antes, para que la cifra
  coincida. Compatibilidad declarada: los informes guardados de
  antes siguen legibles y editables en Informes, y las piezas
  guardadas con las medidas viejas («total», «cuenta», una sola
  columna) siguen calculando igual; no hace falta migración.
- **Orden en Informes (punto 14)**: primero el Resumen general,
  después Tus informes y por último el cierre.

## [0.10.53] - 2026-12-13

### Añadido

- **«Eliminar una columna» (punto 3 del testeo 3)**: nuevo paso en
  Operaciones › Dar forma, junto a «Seleccionar y renombrar
  columnas» y encontrable con el buscador («eliminar columna»,
  «borrar una columna», «quitar columna»…). Elimina solo la columna
  elegida, con aviso en llano y cuentas reconciliadas (columnas de
  N a N−1 y las mismas filas, buenas más apartadas). Si la columna
  ya no existe, error en llano con las disponibles y sin cambiar
  nada; la única columna de una tabla no se puede eliminar.

### Cambiado

- **«Unir dos tablas» elige columnas (punto 5)**: ya no se añaden
  todas las columnas de la otra tabla sin elección; se marcan las
  que se añaden a la principal y las no marcadas no salen, con
  cuentas reconciliadas de columnas (añadidas, no elegidas y
  comparadas por igualdad) y de filas (principal, otra tabla,
  parejas y salida correcta más apartadas). Columnas coincidentes:
  una marcada con el mismo nombre que una de la principal se añade
  con sufijo («nombre (2)»), anunciado en la propia casilla antes de
  guardar; la columna de la otra tabla comparada por igualdad no se
  duplica aunque se marque, porque ya está representada por la
  columna principal de la condición. Compatibilidad: una unión
  guardada antes de poder elegir (sin el parámetro nuevo) sigue
  añadiendo todas como hasta ahora y al editarla vienen marcadas
  todas para desmarcar; no hace falta migración y ningún proyecto
  existente cambia de resultado. En modo conciliar no aplica.
- **«Mapear tabla» vuelca, no reformatea (punto 8)**: antes «Mapear
  a otra tabla». No cambia el formato de ninguna tabla: vuelca las
  filas de la tabla de origen (primera entrada) en la de destino
  (segunda entrada), cuyo formato manda con sus columnas y tipos.
  Se elige dónde va cada columna de origen y la no especificada se
  descarta; nada se asigna solo por llamarse igual (fuera la
  autoasignación por mismo nombre y el lenguaje viajera/receptora).
  Cuentas reconciliadas en el editor y en el aviso (origen usadas/
  descartadas, destino desde origen/fijo/vacías, filas correctas más
  apartadas). Lo que no encaja en el tipo de destino va apartado y
  no pasa: al conectar a Salida o al ejecutar, el aviso pequeño
  ofrece Deshacer u Omitir y tras Omitir o cerrarse no queda rastro
  en la salida, como el resto de rechazos por tipo.

## [0.10.52] - 2026-12-13

### Corregido

- **Franja blanca bajo «Sin avisos» (punto 2 del testeo 3)**: al
  poner la letra lo más pequeña posible y alejarse, entre la barra
  superior y la franja Proyecto/Etapa aparecía una franja blanca. La
  altura guardada de la barra quedaba desfasada (entero) al cambiar
  la letra; ahora se mide la altura real con decimales, cualquier
  cambio de alto de la cabecera (letra A−/A+, zoom, giro, ventana
  estrecha) recoloca lo pegajoso al momento y la franja se solapa un
  píxel bajo la barra para que el redondeo subpíxel no deje hueco.
  Vale en claro, oscuro y móvil, con los mismos tokens.

### Cambiado

- **«Editar paso» se cierra clicando fuera (punto 4)**: clic fuera
  del cuadro lo cierra igual que los diálogos ya corregidos. Sin
  cambios cierra directo; con cambios sin guardar, Cancelar, Escape
  y el clic fuera preguntan antes de tirar el borrador, que no toca
  el paso hasta Guardar.
- **Primer clic selecciona (punto 6)**: el primer clic en un nodo
  solo lo selecciona y lo anuncia («Pulsa otra vez para editarlo /
  para ver sus datos»); una vez seleccionado, un clic abre su
  edición si es un paso o el vistazo de sus datos si es fuente,
  salida o caja. El doble clic sigue como estaba (fuente en grande,
  caja abierta, paso en edición), Enter/Espacio sigue abriendo el
  vistazo y arrastrar mueve sin abrir nada. Con varios
  seleccionados, arrastrar uno mueve todos y un clic deja solo ese.
- **Fuentes de entrada sin «Editar» (punto 7)**: en el menú de botón
  derecho de un nodo de entrada de ficheros/datos ya no hay
  «Editar» —no se edita, llevaba a ver los datos—; queda «Ver
  datos». Los pasos normales conservan «Editar» y «Ver datos».
- **Selección múltiple con marco (punto 9)**: Ctrl+clic izquierdo
  arrastrado en el lienzo en blanco dibuja el marco típico y
  selecciona varios nodos a la vez (suma a lo ya seleccionado) sin
  mover la vista; sin Ctrl, arrastrar en el vacío sigue moviendo la
  vista y el clic en el vacío quita la selección. La barra de
  selección dice las cuentas en llano (pasos, salidas, cajas con sus
  pasos de dentro, conexiones que se quitan y fuentes de entrada
  que se quedan, porque no se quitan desde el lienzo) y «Eliminar
  seleccionados» confirma con esas cuentas y se puede deshacer con
  Ctrl+Z. Ctrl+clic en un nodo y Ctrl+Espacio con el teclado lo
  añaden o lo quitan de la selección, y Suprimir elimina lo
  seleccionado tras confirmar.

## [0.10.51] - 2026-12-13

### Cambiado

- **Proyectos arriba del todo (punto 1 del testeo 3)**: con al menos
  un proyecto, la pestaña 1 · Proyectos abre con «Tu trabajo de este
  mes» —la visualización y elección de proyectos es lo primero que
  se ve, con buscar, ordenar y vista— y debajo, separados por una
  línea, quedan los caminos por tarea, las 20 plantillas, soltar un
  archivo y crear en blanco, ejemplo o importar para empezar algo
  nuevo. Sin proyectos, la entrada «¿Qué quieres resolver hoy?»
  queda tal cual y la app sigue arrancando vacía, sin datos
  precargados y sin redirección automática.
- **Orden real y accesible**: se reordena el DOM, no solo lo visual,
  para que tabulación y lector de pantalla sigan el mismo orden;
  «Tu trabajo de este mes» pasa a encabezado principal y «¿Qué
  quieres resolver hoy?» a segundo nivel con sus apartados en
  tercero. Solo se reordena cuando el estado cambia (de cero a un
  proyecto o al revés), así buscar u ordenar no pierde el foco. El
  aviso de estado va arriba del todo en ambos órdenes. Solo
  papelera no cuenta como proyecto que elegir: crear sigue primero
  y la papelera queda debajo para restaurar.

## [0.10.50] - 2026-12-13

### Cambiado

- **Ajustes y ayuda «A tu manera», cierre de la cadena de interfaz**:
  la antigua pantalla Herramientas pasa a llamarse «Ajustes y ayuda»
  sin duplicar pantallas. Apariencia claro/oscuro/automático y letra
  A−/A+ (los mismos ajustes de cabecera y Trabajo/Salida) y densidad
  cómoda o compacta, persistentes en el navegador; en compacta los
  objetivos siguen midiendo al menos 44 px.
- **R para análisis**: en espera en ámbar con palabras («⏳ En espera:
  falta R. El resto funciona perfecto sin él») y botón «Instalar R
  con ayuda» con consentimiento explícito, huella y firma intactas y
  progreso y errores en llano; si R está, estado listo con su versión
  y origen reales. Los mensajes del servidor ya apuntan a «Ajustes y
  ayuda».
- **Ayuda bajo demanda**: ver el ejemplo con datos ficticios
  etiquetados, qué significa cada aviso y atajos de teclado reales,
  en desplegables, sin párrafos permanentes; el detalle de instalación
  de R también espera tras su ⓘ. Qué es ETLMaster, la retención del
  historial y «Qué viene después» (programación automática todavía no
  usable) quedan en la misma pantalla.
- **Transversal de cierre**: tema oscuro con la misma legibilidad en
  las cinco pantallas, móvil en una columna sin desplazamiento
  horizontal salvo tablas y lienzos, objetivos de al menos 44 px,
  foco visible, zoom al 200 % sin desplazamiento horizontal salvo
  tablas, movimiento reducido respetado y estados con palabras.

## [0.10.49] - 2026-12-13

### Cambiado

- **Pantalla 5 · Informes/dashboard, escaparate y cierre**: pastilla
  «5 · Informes y dashboard» y «Listo para enseñar» con las cifras
  reales de hoy; tarjetas limpias con chip «Añadido por ti», fecha y
  procedencia en llano (nombre comprensible, pieza o salida y
  proyecto, nunca «desde ventas_limpias») y lo desactualizado
  etiquetado con su fecha, nunca como actual. Los controles de
  edición (título editable, editar informe, ver la pieza, demás
  formatos, copias y quitar) aparecen solo tras pulsar «Editar» en
  cada tarjeta; el formulario de añadir también espera a su gesto.
  «Tus informes» primero y «Resumen general» debajo, como estaba; el
  dashboard solo recibe lo enviado.
- **Resumen textual y comparación honesta**: cada gráfico lleva su
  resumen en palabras junto a la tabla exacta («Online 38 · Tienda
  31», las mismas cifras), valores en el gráfico y paleta
  distinguible por trama y etiqueta, sin depender solo del color.
  Comparar con el mes anterior, en la misma tarjeta, solo contra la
  copia fija real de ese mes y concretando de qué cifra es la
  variación; sin copia comparable no hay porcentaje inventado.
- **Presentación e impresión**: modo presentación sin controles de
  edición ni de gestión, «Imprimir o guardar foto» con solo las
  tarjetas, su título, fecha y procedencia, y «Descargar para
  enseñar (PDF)» con título, fecha y procedencia en llano. La copia
  fija de hoy (congelada) queda como estaba y el PDF sigue siendo
  copia congelada intacta.
- **Cierre con logro y un solo siguiente paso**: «Ya está. Hoy:
  {filas} filas preparadas y {informes} informe listo para enseñar.
  Nada se ha perdido por el camino: lo apartado sigue visible cuando
  quieras mirarlo», con cifras reales del proyecto, «Repetir con el
  archivo de {mes siguiente}» y «Guardar y cerrar» con guardado
  registrado y su hora. Variante «Casi está» si una pieza espera a
  R. Sin confeti, rachas ni presión; no hay mecanismo de aviso
  mensual y el cierre lo declara en vez de prometerlo.

## [0.10.48] - 2026-12-13

### Cambiado

- **Pantalla 4 · Salida + banco en modo enfoque**: «Tus resultados
  limpios» con las salidas con nombre de origen, filas reales,
  Exportar desplegable (archivo, foto de los datos y base de datos)
  y «Ver esta salida» como estaban; justo debajo, el banco de
  construcción paso a paso, nada mágico.
- **Banco en modo enfoque**: panel «Datos que pasan aquí» plegable,
  paleta que se recoge tras elegir pieza, densidad cómoda, letra
  A−/A+ (la global de la 0.10.47, también en el banco) y lista de
  piezas alternativa al lienzo para seleccionar y ver datos, editar,
  ejecutar hasta una pieza y conectar con teclado («Conectar desde
  aquí» y luego «Conectar aquí», Escape cancela). Cuentas
  reconciliadas visibles con cifras reales y estados con palabras
  explicados donde aparecen.
- **R en espera en ámbar en la pieza**: «En espera: falta R», una
  frase y dos salidas («Instalar R con ayuda» / «Seguir sin esta
  pieza»), sin chip rojo ni párrafo dentro de la pieza; rojo solo si
  impide seguir. Comparar sin R sigue enviable al dashboard con
  «Sin contraste: falta R» y sin valor p inventado; el dashboard
  funciona perfecto sin R. «Enviar a dashboard» como estaba: apto
  solo al día y presentable, sin redirección y con tarjeta vinculada.
- **Cierre sobrio al exportar**: qué se generó, dónde está y el
  siguiente paso sugerido («Dejarlo listo para el mes que viene» o
  «Repetir con archivo nuevo»), sin confeti; permiso explícito antes
  de enviar filas fuera a una base de datos. Errores de configuración
  del banco junto al campo, en llano y con qué hacer.

## [0.10.47] - 2026-12-13

### Cambiado

- **Pantalla 3 · Trabajo, con retoques y sin rediseñar el lienzo**:
  panel de pasos por grupos arriba, ejecutar, «Ver datos» inferior
  único, deshacer siempre a la vista, flechas centro-lado y
  pan/auto-pan/centro y clic-edita como estaban. Letra A−/A+ de la
  interfaz en Trabajo, recordada en el navegador; objetivos de al
  menos 44 px verificados en lienzo (chips, conectores, letra y
  botones de lista).
- **Lista de pasos alternativa al lienzo**: los mismos pasos en orden
  de conexiones para seleccionar y ver datos, editar, ejecutar hasta
  un paso y conectar sin ratón («Conectar desde aquí» y luego
  «Conectar aquí», con el selector de salida de siempre), con foco
  visible, orden lógico y avisos en regiones vivas. El lienzo sigue
  ahí y «Ver lienzo» vuelve a él sin cambiar nada.
- **Cuentas reconciliadas bajo el lienzo** solo cuando hay ejecución
  real: entraron, usadas, apartadas y salieron con cifras reales; sin
  ejecución no se inventa ninguna. Las apartadas siguen visibles en
  la salida de error de su paso.
- **Edición de paso**: campos antes que la explicación larga (ayuda ⓘ
  bajo demanda junto al título), Guardar como acción principal,
  «Quitar paso» separado visualmente con su aviso y deshacer, y
  errores junto al campo en llano con qué hacer, anunciados.
- **Jerga en llano**: estados explicados donde aparecen (al día,
  cambios sin ejecutar, sin ejecutar todavía, error y «Ejecutar todo»
  del banco), incluido qué pasa si no ejecutas; micro-respuesta en
  las flechas solo mientras la ejecución real está en curso,
  respetando movimiento reducido y sin progreso inventado.

## [0.10.46] - 2026-12-13

### Cambiado

- **Pantalla 2 · Llegada (Mesa de carga)**: pastilla «2 · Llegada de
  datos — Mesa de carga», «Suelta tus archivos tal cual» y «El
  original no se toca. Si algo no encaja, te avisamos en llano y lo
  corriges en Trabajo». Arrastrar y soltar protagonista con botón
  «Seleccionar archivo» como alternativa de teclado. Formatos con
  nombre amable y ⓘ por formato bajo demanda (Excel, CSV, JSON,
  LibreOffice, Texto y XML en tarjeta; YAML, HTML con tablas,
  comprimidos ZIP y .gz, Avro, BC3, EIAC, SEPA, SQLite, texto de
  ancho fijo y Parquet/Feather/ORC con extra opcional en chips de
  al menos 44 px), sin párrafos permanentes de formatos.
- **«Ya cargados»** (antes «Fuentes de este proyecto»): nombre,
  filas reales cargadas tal cual y estado en llano con palabras y
  símbolo reconciliado con el aviso real («✓ Sin avisos», «⚠ N
  valores no encajan con el tipo de su columna, míralos en Trabajo»
  o «⚠ Todavía sin archivo» en los huecos de plantilla), original
  intacto declarado e historial de cargas como estaba. Al cargar,
  el aviso dice las filas reales y el estado, y ofrece el botón
  opcional «Ir a 3 · Trabajo» sin redirección automática.
- **Progreso hacia el resultado con datos reales**: «Te falta 1
  archivo: X» / «Te faltan N archivos: …» según los huecos sin
  cargar que ahora expone el detalle de fuente (`sin_cargar`), o
  «✓ Todo cargado» con botón opcional «Ir a 3 · Trabajo» solo
  cuando no falta ninguno y hay algo cargado; nunca se promete
  «listo para ejecutar», que depende del lienzo.
- **Otras fuentes claras y separadas** (base de datos, Google
  Sheets, API/web y dirección web): «solo salen datos de este
  equipo si tú lo pides aquí» y permiso explícito antes de
  cualquier envío fuera (conectar Google, pedir pestañas de una
  hoja, vista previa o carga de API, descargar de una dirección
  web y conectar con un servidor de base de datos que no sea este
  equipo); sin permiso no se envía nada y el aviso lo dice. Bases
  de datos declaradas con honestidad: 7 de 10 probadas contra
  servidor real (PostgreSQL, MySQL, MariaDB, SQLite, SQL Server,
  Oracle y Firebird); IBM Db2, Microsoft Access y SAP ASE en la
  lista pero aún sin probar contra servidor real, y Access solo en
  Windows.
- **Errores junto al campo y en llano** en base de datos, API,
  dirección web y Sheets: mensaje con qué hacer ahora, campo
  marcado (`aria-invalid`) y foco en el campo, nunca solo color.
  La llegada en bruto no cambia: todas las filas tal cual, la
  detección de tipos solo avisa en resumen y se corrige en Trabajo;
  nada se rechaza ni se limpia al cargar salvo archivo ilegible.

## [0.10.45] - 2026-12-13

### Cambiado

- **Pantalla 1 · Proyectos (entrada)**: «¿Qué quieres resolver hoy?»
  con la promesa de una frase («Prepara los archivos de cada mes
  viendo cada paso, sin programar y sin que tus datos salgan de tu
  equipo — y el mes que viene repites sin rehacerlo») y debajo «Tus
  datos no salen de este equipo. Sin cuentas y sin registro.». Tres
  caminos por tarea accionables directos, sin clic extra: «Limpiar el
  Excel de cada mes» («Limpiar mi archivo», plantilla más cercana
  «Preparar la lista de clientes sin repetidos»), «Juntar dos
  archivos» («Juntar mis archivos», «Conciliar banco con facturas») y
  «Un gráfico para enseñar» («Crear mi gráfico», plantilla más cercana
  «Pedidos de tienda online»); cada tarjeta dice con qué plantilla
  empieza, monta pasos visibles y huecos de archivo, y la persona se
  queda en Proyectos con aviso y botón opcional «Ir a 2 · Llegada de
  datos». Detrás, «Ver las 20 plantillas por sector» abre el cuadro
  «¿Qué quieres resolver?» con tarjetas escaneables cortas (problema,
  Obtienes y Necesitas a la vista; «Qué no hace», huecos y pasos en
  detalle desplegable); cerrar con el botón no pide confirmación y el
  clic fuera o Escape mantiene el aviso «¿Seguro que quieres cerrar?»
  con «No volver a mostrar este aviso». Zona «O suelta aquí tu archivo
  y empezamos por ver qué trae» que de verdad carga: crea un proyecto
  con el nombre del archivo y lo sube tal cual con la misma subida de
  Llegada (elección incluida si trae varias cosas), sin redirección;
  si se cancela, el proyecto queda vacío y el aviso lo dice. Crear
  proyecto en blanco, ejemplo etiquetado como ejemplo con datos
  ficticios e importar quedan como tarjetas claras. «Tu trabajo de
  este mes» lista los proyectos con última ejecución y actividad
  reales, progreso hacia repetir solo con datos reales («Te falta 1
  archivo: …» según los huecos sin cargar; «Listo para repetir…» si
  ya ejecutó y no falta ninguno) y botón «Repetir con archivo nuevo»,
  que al pulsarlo abre ese proyecto en Llegada para recargar sin
  rehacer (es la acción pedida; ninguna otra redirige). Sin proyectos,
  estado vacío con una sola acción sugerida y arranque vacío sin
  datos precargados, como siempre. Sin promesas de minutos ni de
  ahorro; flujo 1-5, nada mágico, flechas centro-lado, rechazo de
  filas sin rastro, llegada en bruto y dashboard solo con lo enviado,
  intactos.

## [0.10.44] - 2026-12-13

### Cambiado

- **Sistema visual único y cabecera** (dirección B «Mesa de trabajo
  clara», sin rehacer pantallas): tokens transversales con azul noche
  `#0f2233` en cabecera y franja de estado, cian como acción principal,
  fondo claro cálido, tarjetas de radio amplio y tipografía legible; el
  tema oscuro redefine las mismas variables con contraste verificado
  (AA) en texto secundario, chips, avisos, errores y botón principal en
  ambos temas. Confianza visible en cabecera y franja: «Guardado a las
  HH:MM · puedes cerrar y seguir mañana ✓» con la hora real cuando la
  app la conoce (guardado del flujo o del banco en la sesión) y, si no,
  «Guardado en tu equipo ✓» sin inventar hora; sin proyecto, «Tus datos
  no salen de este equipo». Deshacer siempre visible donde ya existía:
  la barra de ejecución de Trabajo (Deshacer/Rehacer) queda pegajosa
  bajo la cabecera, y el Deshacer del aviso de filas sigue en su aviso;
  no se inventa deshacer donde no lo hay. Objetivos de al menos 44 px
  en botones, campos, flechas laterales ‹ › (también en móvil), zoom
  −/+ del banco, chips de grupo y conectores (área táctil de 44 px sin
  mover el centro del lado de la pieza); foco de teclado siempre
  visible, también sobre el azul noche; estados con palabras, no solo
  color; R ausente pasa a ámbar «En espera: falta R» con salida («seguir
  sin esta parte o instalar R desde aquí») en Herramientas, y el rojo
  queda para lo que impide seguir; respeto a «reducir movimiento» y
  página sin desplazamiento horizontal al ampliar (las tablas de datos
  y los lienzos conservan el suyo interno). Jerga transversal traducida
  de cara a la usuaria: «tu conjunto de pasos» por componente y «copia
  fija de hoy» por congelada, con el término técnico entre paréntesis la
  primera vez donde cabe; API y dominio interno sin renombrar. Flujo
  1-5, nada mágico, sin redirecciones automáticas, flechas centro-lado,
  rechazo de filas sin rastro tras Omitir o expirar, llegada en bruto
  intacta, arranque vacío y dashboard solo con lo enviado, intactos.

## [0.10.43] - 2026-12-13

### Añadido

- **Botón «Enviar a dashboard» en el banco de construcción** (punto 12
  del testeo de Angel, propuesta A): solo llega a Informes lo que la
  persona envía, una tarjeta por pieza y reenviar actualiza la suya,
  sin redirección automática (aviso en llano «Enviado al dashboard»
  con botón opcional «Ir a Informes»). Criterio de aptitud, el mismo
  en botón, servidor y tests: pieza al día con resultado presentable
  (gráfico con puntos, texto con huecos rellenos, agrupar y resumir
  con grupos, comparar grupos con resultado, elegir tabla o filtrar
  con filas); sin configurar, desactualizada sin ejecutar, en error o
  vacío no se envía y el botón queda deshabilitado con el motivo en
  llano. La única excepción es Comparar grupos sin R o con fallo de
  R: sus medias descriptivas y supuestos sí van al dashboard, marcados
  sin contraste y sin cifra inferencial inventada; un freno de
  supuestos no es un resultado y no se envía. Título en llano editable
  al enviar y después en la propia tarjeta. La tarjeta sabe de qué
  pieza y construcción viene, con su fecha: al reejecutar con datos
  nuevos se actualiza, y si la pieza queda desactualizada o en error
  lo dice y no enseña cifras viejas como actuales (lo último guardado
  solo etiquetado como antiguo con su fecha). «Ver la pieza en el
  banco» devuelve a Salida con la pieza seleccionada, solo si la
  persona lo pulsa. Exportar copia congelada (archivo o base de
  datos) incluye estas tarjetas con procedencia y fecha. Quitar la
  tarjeta no borra la pieza; borrar la pieza avisa antes y la tarjeta
  queda marcada sin origen, sin cifras, nada silencioso. Técnica:
  fuente alternativa «pieza de análisis» en el elemento del panel con
  exactamente una fuente (salida o pieza), migración 0012 compatible
  e idempotente, informes actuales intactos y elemento R anterior
  conviviendo; exportar/importar incluye las tarjetas vinculadas solo
  si existen (formato versión 4; sin tarjetas, el formato de siempre,
  y una versión antigua ante la 4 falla en llano en vez de importar a
  medias).

## [0.10.42] - 2026-12-13

### Añadido

- **Banco de construcción de resultados paso a paso** (punto 12 del
  testeo de Angel, propuesta A aprobada): justo debajo de las salidas
  en la etapa Salida, «Construye tu resultado paso a paso» con paleta
  de piezas en llano (Elegir tabla, Filtrar, Agrupar y resumir con
  media/total/mediana/cuenta, Comparar grupos, Gráfico de
  barras/línea/dispersión con su tabla exacta al lado y Texto con
  huecos ligados a cifras), lienzo con cables y flechas centro-lado
  como el lienzo ETL, pan y zoom, y semáforo de estado por pieza con
  texto (sin configurar, al día, desactualizada, error). Clic en una
  pieza o un cable y el panel «Datos que pasan aquí» enseña sus datos
  intermedios paginados, con avisos en llano en ese punto y cifras
  reconciliadas (entraron, usadas, ausentes, salieron). Resultado vivo
  en las piezas baratas al cambiar parámetros y «Ejecutar hasta aquí»
  o ejecutar todo en la cara: Comparar grupos va por Rscript externo
  con plantilla cerrada de R base, supuestos comprobados y frenos en
  llano (filas usadas, ausentes, grupos desiguales, qué no se puede
  concluir; el valor p nunca es un veredicto) y, sin R, avisa en llano
  con las medias descriptivas mientras el resto del banco y el
  dashboard funcionan perfectos. Cada pieza enseña su código R
  copiable, generado desde plantilla cerrada versionada. El trozo se
  guarda como componente propio con nombre («mi análisis mensual») y
  se reutiliza desde la paleta del proyecto. Grafo de análisis propio
  con tablas nuevas y puertos tipados (tabla/cifra/gráfico/texto),
  migración 0011 compatible e idempotente; informes actuales intactos
  y el elemento R anterior convive. Exportar/importar incluye el banco
  solo si existe (formato versión 3; sin banco, el formato de siempre,
  y una versión antigua ante la 3 falla en llano en vez de importar a
  medias). Sin salidas, estado vacío en llano: primero hacen falta
  salidas. En esta entrega el banco construye y la sección Informes
  presenta; enviar resultados al dashboard llega en la siguiente.

## [0.10.41] - 2026-12-13

### Corregido

- **«Instalar R con ayuda guiada» instala de verdad o dice por qué no**
  (punto 13 del testeo de Angel: pulsaba, concedía el permiso y no se
  instalaba por más que repitiera y comprobara). Causas encontradas en
  el código y corregidas: en Docker el botón prometía lo imposible
  (desde el contenedor no se puede instalar en el Windows del usuario;
  devolvía pasos de apt en verde y el botón seguía ahí), así que ahora
  Herramientas lo dice en llano, sin botón, con el camino correcto
  (arrancar con `iniciar.bat` e instalar desde esa copia); en Windows
  el instalador se lanzaba sin `/CURRENTUSER` (con cuenta con
  privilegios entraba en modo administrativo y pedía elevación o
  fallaba sin instalar para el usuario) y con un entorno sin las
  carpetas del usuario. La instalación va ahora en segundo plano con
  progreso visible (fase, MB y porcentaje de la descarga de unos
  91 MB, segundos), un segundo clic no lanza otra encima, recargar la
  página retoma el progreso, y cada fallo se dice con su motivo: red,
  código HTTP de CRAN, huella MD5 que no coincide (con ambas huellas),
  firma Authenticode (con su estado y firmante), código del instalador
  con su significado y la cola de su registro, o Rscript que no aparece
  donde se buscó. Reintentar limpia los parciales y no vuelve a
  descargar lo ya verificado. La detección de un R instalado a mano
  también se corrige: el registro guarda la ruta en
  `R\<versión>\InstallPath` (se leía de `R` a secas y nunca se
  encontraba) y se miran las carpetas habituales
  (`%LOCALAPPDATA%\Programs\R`, `Program Files\R`). Se mantienen la
  huella fijada y la firma de la R Foundation antes de ejecutar, el
  consentimiento expreso, sin administrador, y el dashboard perfecto
  sin R. La prueba en Windows real queda para el PC de Angel.

## [0.10.40] - 2026-12-13

### Añadido

- **La salida se presenta con el nombre de su origen** (punto 9 del
  testeo de Angel): si no renombraste el nodo Salida, ya no aparece
  como «Salida 1» sino con el nombre del archivo de donde viene, sin
  extensión («pedidos noviembre», «clientes_zaragoza»); si viene de
  una unión de dos o más fuentes, «nombre1 / nombre2 / nombre3» en
  orden de llegada al flujo y sin duplicados. Si la renombraste, tu
  nombre manda en todas partes: etapa Salida, lienzo, selector de
  salida en informes, nombre del archivo al descargar y nombre por
  defecto de la foto. «Salida N» solo queda si no hay origen conocido.
  Fuentes que no son archivo (base de datos, web, Sheets, foto,
  ejemplo): manda su nombre visible (la tabla, el título de la hoja…),
  al que solo se le quita una extensión de archivo conocida si la
  lleva. La marca de «nombre puesto por la persona» se guarda
  (migración 0010): lo existente llamado «Salida N» sin renombrar pasa
  a nombre de origen y cualquier otro nombre se respeta.
- **Exportar resumido en un desplegable** (punto 10): junto a «Ver
  esta salida», un botón «Exportar» con tres opciones —Archivo (cuadro
  con icono y nombre de cada formato: los 14 de siempre), Foto de los
  datos y Base de datos (el cuadro de siempre, con probar conexión,
  vista previa y todo-o-nada)—. Ninguna acción de exportación se
  pierde; el desplegable se maneja con teclado y Escape devuelve el
  foco.
- **Informes en la etapa Salida** (punto 11): el espacio liberado deja
  ahí la sección «Informes» con el resumen de los informes del
  proyecto (nombre, salida de la que viene y última actualización de
  sus datos si existe), estado vacío en llano si no hay ninguno y
  botón opcional «Ir a Informes», sin redirección automática. Crear un
  informe desde Salida sigue donde estaba. La estructura queda
  preparada para que el banco de construcción de resultados se añada
  debajo de las salidas sin duplicar esta sección.

## [0.10.39] - 2026-12-12

### Corregido

- **Fechas y decimales en todo estilo habitual** (punto 8 del testeo
  de Angel): un Excel con fechas «dd/mm» ya no se queda en texto sin
  poder pasar a fecha. La conversión central acepta «12/11» y «5/2»
  (sin año vale el año en curso en Europe/Madrid, declarado en la
  ayuda de «Cambiar el tipo»), año de dos cifras (00–49 → 2000–2049,
  50–99 → 1950–1999), guiones y puntos, año primero, mes en texto
  español («12 nov 2026», «12 de noviembre de 2026»,
  «noviembre 12, 2026»), día de semana delante y fecha con hora en
  esos estilos e ISO con zona. En español manda día/mes siempre.
  Decimales con coma y con punto mezclados en la misma columna,
  miles con el otro signo («1.234,56», «1,234.56») o con espacio
  normal o fino («1 234,56»), contable «(1.234,56)», «,5», «5.» y
  porcentajes en ambos estilos. Regla ambigua de siempre, declarada:
  «1.234» y «1,234» con un solo signo son decimales. Lo imposible
  («31/02», «1.23,45») da error en llano, nunca se inventa ni se
  trunca; la detección en llegada solo avisa y el bruto queda intacto.

## [0.10.38] - 2026-12-12

### Añadido

- **Nodo «Modificar un único valor»** (punto 5 del testeo de Angel),
  en Limpiar, junto a «Buscar y reemplazar». Cambia una sola celda:
  se elige la columna que se modifica, la columna que identifica la
  fila (por ejemplo «codigo»; vacía, la fila se localiza por el valor
  actual de la misma columna), el valor exacto que la identifica (por
  ejemplo «A-123»; vacío localiza la celda vacía) y el valor nuevo,
  que se convierte al tipo de la columna (número con coma o con
  punto, fecha, sí/no; vacío deja la celda vacía). La garantía es
  atómica: si se encuentran 0 filas o más de 1, el paso da un error
  en llano diciendo cuántas ha encontrado y no cambia nada, ni una
  celda; si se encuentra exactamente 1, cambia solo esa celda y el
  resto de la fila y de la tabla queda igual. El menú pasa a 54
  pasos (14 + 9 + 31).

## [0.10.37] - 2026-12-12

### Corregido

- **Lienzo que se arrastra, clic que edita y Salida arrastrable**
  (puntos 3, 4 y 7 del testeo de Angel). Arrastrar en el lienzo vacío
  mueve la vista (cursor de agarre; con tacto, el desplazamiento
  nativo, que conserva el zoom de pinza) y al llevar un nodo o una
  flecha de conexión al borde visible la vista se desplaza sola para
  poder seguir llevándolo; el botón «Volver al centro», flotante
  sobre el lienzo, encuadra todos los nodos. En los nodos de trabajo
  el clic sin arrastrar abre la tarjeta de edición, con «Ver datos»
  en el clic derecho y dentro de la propia tarjeta; fuente, salida y
  caja conservan el vistazo al clic y el doble clic no cambia.
  «＋ Salida» se arrastra al lienzo como los demás nodos y se suelta
  donde se quiera, además de añadirse con clic: las dos vías crean la
  misma salida normal, conectable y visible en la etapa Salida.

## [0.10.36] - 2026-12-12

### Corregido

- **Flechas laterales entre pestañas y cuadros que vuelven a su sitio**
  (puntos 1, 2 y 6 del testeo de Angel). Flechas discretas centradas
  en vertical a izquierda y derecha para ir a la etapa anterior o
  siguiente en el orden de la navegación superior, Herramientas
  incluida; en los extremos se ocultan y en estrecho se encogen sin
  tapar controles. El cuadro de plantillas lleva cabecera fija con
  Cerrar visible sin bajar; el clic fuera y Escape piden
  confirmación («¿Seguro que quieres cerrar?») con casilla «No volver
  a mostrar este aviso» guardada en el equipo, y cancelar deja a la
  persona en el cuadro donde estaba; el botón Cerrar, acción
  explícita, cierra directo. La info de un nodo se cierra con clic
  fuera, Escape o Cerrar y vuelve a donde estaba la persona (misma
  pestaña, cuadro de edición o paleta de pasos detrás intactos,
  desplazamiento y foco devueltos): cerrar la info solo cierra la
  info.

## [0.10.35] - 2026-12-12

### Añadido

- **Plantillas para los 18 tipos de negocio simulados.** El catálogo
  como datos pasa de 11 a 20 plantillas (17 de sector y 3 genéricas):
  analista de macroempresa, distribuidora, inmobiliaria, fábrica,
  correduría, energía, cooperativa, municipal y RRHH se suman a las
  existentes. Cada una declara su entorno simulado, flujo montado,
  huecos sin datos, guía de tres pasos e informe; el asistente C y
  Proyectos no cambian.

## [0.10.34] - 2026-12-12

### Corregido

- **R en condiciones.** La detección prueba en orden la ruta
  configurada, el R portable de ETLMaster, el del sistema y el del
  registro de Windows, solo candidatos ejecutables y sin que uno roto
  tape a otro que responde; Herramientas dice el origen. Un paquete
  solo cuenta si está en la versión fijada exacta (antes bastaba que
  existiera en cualquier versión) y tras instalar se comprueba que
  quedó fijado. La instalación guiada de Windows ya no apunta a la
  ruta caducada de R 4.5.1: descarga R 4.6.2 desde el archivo de CRAN,
  verifica su huella MD5 fijada en código y exige firma Authenticode
  válida de la R Foundation antes de ejecutar el instalador, sin
  permisos de administrador y solo con consentimiento. El análisis
  tiene límites de filas, tiempo y salida, mata el árbol de procesos
  al agotar el tiempo y sigue fallando solo en su elemento: el
  dashboard funciona perfecto sin R. En Linux/macOS se dan los pasos
  del sistema sin pedir contraseña. Windows queda por probar en el
  PC de Angel.

## [0.10.33] - 2026-12-12

### Corregido

- **Sin redirecciones entre pestañas.** Crear un proyecto, crear el
  ejemplo, usar una plantilla, abrir un proyecto o cambiarlo en el
  selector superior ya no mueve de etapa: la persona se queda donde
  está, ve la tarjeta activa en Proyectos cuando toca y recibe un
  botón opcional «Ir a…» solo si quiere moverse. Conectar a una
  salida se queda en Trabajo con botón opcional a Salida; corregir
  desde una fuente añade el paso sin salir de Llegada; y «Deshacer»
  en el aviso de filas que no encajan quita la conexión sin arrastrar
  a Trabajo. Al elegir una plantilla el modal se cierra en el acto,
  antes de crear el proyecto, y ningún diálogo sobrevive a un cambio
  de etapa. Solo navegan los botones que lo dicen («Ir a…», la
  navegación de etapas, «Enviar a exportar», «Corregir en Trabajo» y
  el contador de avisos), el arranque que restaura la etapa guardada
  y la guarda que devuelve a Proyectos si no hay proyecto activo.

## [0.10.32] - 2026-12-12

### Corregido

- **Flechas del lienzo ancladas al centro de un lado.** Las conexiones
  siempre salían del centro inferior y llegaban al centro superior en
  línea recta, así que con el destino a un lado o encima acababan en
  posiciones raras cruzando las tarjetas; además se medían antes de
  rellenar el estado del nodo, con una altura vieja. Ahora cada flecha
  sale del centro del lado que marca la dirección dominante entre
  tarjetas y llega con su punta al centro del lado destino, con una
  curva que abandona y entra perpendicular sin rozar esquinas. Vale
  para la caja «Repetir por cada…» desplegada o recogida y para la
  flecha temporal al arrastrar, que encaja en el centro del lado al
  pasar sobre la tarjeta destino. Al cambiar el estado, el tamaño de
  ventana o la fuente se vuelve a medir.

## [0.10.31] - 2026-12-12

### Corregido

- **Docker no recibía las credenciales de Google.** `docker-compose.yml`
  no pasaba `ETLMASTER_GOOGLE_CLIENT_ID` ni
  `ETLMASTER_GOOGLE_CLIENT_SECRET` al contenedor, así que Google Sheets
  aparecía sin configurar en Docker aunque el `.env` las tuviera. Ahora
  se pasan por interpolación `${VAR:-}`, igual que el resto de
  variables de `.env.example` que faltaban (clave de API web, tamaño
  máximo de subida, hosts permitidos y retención de cargas, esta
  última añadida también a `.env.example`). Host y puerto quedan fijos
  dentro del contenedor. El token de Google y la carpeta de datos de
  la app viven por defecto en el volumen `/datos`, para que la sesión
  de Google sobreviva al recrear el contenedor. Ningún secreto va
  escrito en el compose.

## [0.10.30] - 2026-12-12

### Añadido

- **Recetas, necesidades y jerarquías (opción B).** Tres pasos de
  tarea sobre un mismo motor (menú 53, subgrupo «Recetas y
  jerarquías» en Operaciones): «Coste de una receta o producto»
  suma todo lo que cuelga de un plato o producto con sub-recetas,
  merma y coste propio declarados y precio comprado frente a
  calculado sin doble conteo; «Qué necesito fabricar o comprar»
  explota la lista de materiales de un pedido hasta pieza comprada
  con neto contra almacén en cada nivel (explosión sí, MRP
  completo no: sin plazos, capacidad ni lote mínimo); y
  «Organigrama y categorías» da ruta, nivel, dependientes directos
  y totales y la suma de lo que cuelga. El componente compartido
  (rombo) se cuenta por cada uso, un ciclo va a la salida de error
  con su camino en llano, el huérfano queda marcado sin inventar
  raíz, cantidad cero o negativa y unidades mezcladas sin declarar
  van a error con motivo, y el coste sin precio sale parcial y
  declarado, nunca como total bueno. Trazabilidad de lote fuera
  hasta que un caso real la pida.

## [0.10.29] - 2026-12-12

### Añadido

- **Calendarios de dominio, híbrido por fases.** Dos pasos nuevos
  (menú 50): «Crear un calendario», sin tabla de entrada, genera el
  calendario como tabla visible con procedencia en cada fila
  (nombre, ámbito, vigencia, fuente y versión) en cinco estructuras
  como datos editables —laboral con festivos y cierres por tramo,
  turnos que se repiten con minutos planificados para el tiempo de
  planta, periodos tarifarios P1–P6 por hora como ejemplo ilustrativo
  no normativo, escolar por trimestres y ejercicio que no empieza en
  enero— y «Aplicar un calendario» cruza los datos con ese calendario
  o con uno importado en CSV/Excel: marca laborable, nombre, tipo y
  periodo, excluye no laborables solo si se pide, desplaza a una
  fecha ajustada sin tocar la original y cuenta días laborables
  entre dos fechas. Sin contenido oficial precargado: los festivos
  los declara la persona con su fuente («sin fuente declarada» si no
  la dice), lo fuera de vigencia queda sin comprobar, los solapes se
  cuentan y una contradicción entre filas o ámbitos sale como
  conflicto visible, nunca elegida en silencio. El contenido real
  versionado con fuente citada queda para la segunda fase.

## [0.10.28] - 2026-12-12

### Añadido

- **«Repetir pasos por cada…», caja en el lienzo (opción A).** Paso
  nuevo en Operaciones (menú 48): monta una caja de borde punteado
  sobre el propio lienzo con los pasos de dentro visibles; doble clic
  o «Abrir caja» la abre dentro del lienzo (Volver o Escape sale),
  se puede recoger a tarjeta resumen y arrastrarla mueve sus pasos.
  Cada tabla que entra se declara repartida por la columna (cada
  cliente, portal u obra recibe solo sus filas) o compartida entera
  (referencia igual para todos), y se dice a qué paso de dentro llega
  y de qué paso sale el resultado. La salida es una tabla juntada en
  orden estable, con la columna de repetición repuesta si la rama la
  quitó; las filas sin valor forman su grupo visible, nunca
  desaparecen. Las apartadas de dentro llevan su procedencia (valor y
  paso) en Trabajo y, tras omitir el aviso, sin rastro en Salida ni
  Informes. Si un valor no puede completarse, los demás terminan y la
  caja queda en estado parcial («Completado para X de Y valores»),
  heredado aguas abajo: nunca un parcial disfrazado de bueno. De
  momento no se puede repetir dentro de otra repetición. Migración
  0009 (`nodos.padre_id`, sin tocar datos existentes) y archivo
  .etlmaster versión 2 solo si el proyecto tiene cajas; sin cajas
  sigue la versión 1.

## [0.10.27] - 2026-12-12

### Añadido

- **Plantillas por tipo de negocio, opción C.** Proyectos queda con
  tres tarjetas (crear nuevo proyecto, importar o empezar con un
  ejemplo, y «Empieza con una plantilla» con botón Seleccionar) y la
  plantilla abre la ventana flotante «¿Qué quieres resolver?»:
  buscador, tipo de negocio, ritmo y recomendadas con el motivo.
  Catálogo como datos extensible con 8 plantillas de sector
  (conciliar banco con facturas, resumen trimestral del autónomo,
  ventas y stock de tienda, pedidos de tienda online, informe
  mensual de agencia, food cost de restaurante, control económico
  de obra y cobros e impagos) más las 3 genéricas de preparación.
  Al elegir se crea el proyecto con el flujo montado, huecos que
  dicen qué archivo soltar, guía de tres pasos, salida e informe
  preparados y sin datos precargados.

## [0.10.26] - 2026-12-12

### Añadido

- **Consumo entre lecturas.** Paso nuevo en Operaciones (menú 47)
  para contadores acumulados (luz, agua, gas): ordena cada
  contador por fecha y añade consumo del periodo, días, consumo
  por día y estado. La primera lectura no tiene consumo. Lectura
  que baja va a error con motivo salvo reinicio o vuelta de
  dígitos declarados (con tope); huecos de más de 45 días
  contados en el aviso, sin inventar filas.

## [0.10.25] - 2026-12-12

### Añadido

- **Lectura SEPA bancaria.** Un XML pain.008 (adeudos), pain.001
  (transferencias) o camt.053 (extracto) —también con extensión
  `.sepa` o dentro de ZIP/.gz— se reconoce por su cuerpo ISO 20022 y
  se carga como una fila por operación: deudor y acreedor con su
  IBAN, importe y moneda, fecha de cobro/ejecución/apunte, mandato,
  fecha de firma, tipo de adeudo (FRST/RCUR…), identificador del
  acreedor, referencias y concepto. En el extracto el importe lleva
  signo (abono positivo, cargo negativo) para conciliar como un CSV.
  Los totales declarados en cabecera, lotes, resumen y saldos se
  contrastan con lo leído y cualquier descuadre se avisa con la
  diferencia, nunca se corrige en silencio. Solo lectura: no se
  valida el esquema oficial SEPA ni se envía nada al banco; valores
  tal cual y entidades XML peligrosas rechazadas por seguridad.

## [0.10.24] - 2026-12-12

### Añadido

- **Foto congelada de una salida.** En «4 · Salida», «Guardar foto de
  estos datos» congela el resultado tal como está, con nombre y fecha
  de cierre (hoy en España si no se escribe). Queda como fuente
  inmutable en «2 · Llegada» y como nodo en el lienzo, para apilarla
  con fotos de otros cierres, cruzarla o meterla en «Histórico de
  cambios»; cada fila lleva la columna «fecha de la foto». No cambia
  aunque se recargue y reejecute el origen, y no se puede volver a
  cargar encima. Si ya había otra foto de la misma salida, el mensaje
  compara filas y totales numéricos frente a la anterior. Con cambios
  sin ejecutar solo congela el resultado anterior si se confirma
  expresamente. Cierra el hueco de foto congelada de cierre de la
  tabla de cierre; la copia congelada de informe ya existía.

## [0.10.23] - 2026-12-12

### Añadido

- **«Vencimientos y caducidades».** Paso nuevo en Operaciones
  (menú de 45 a 46), buscable por «caducidad», «vencimientos»,
  «renovación» o «documentos caducados». Añade los días que
  quedan y el estado de cada fila: «vencido», «vence hoy»,
  «vence muy pronto» (7 días por defecto), «próximo» (30),
  «vigente» o «sin fecha», con umbrales configurables. La fecha
  de referencia es hoy en España (Europe/Madrid) o la que se
  escriba, por ejemplo para preparar el cierre del mes. La lista
  sale ordenada por urgencia salvo que se pida respetar el orden.
  Es una lista para mirar o exportar: no envía correos ni alertas
  a nadie. Sin fecha queda marcada sin inventar ninguna; fecha
  que no vale va a la salida de error con su motivo.

## [0.10.22] - 2026-12-12

### Añadido

- **«Convertir unidades».** Paso nuevo en Operaciones (menú de 44 a
  45), buscable por «unidades», «gramos a kilos», «kwh» o «cajas a
  unidades». Convierte dentro de la misma familia con factor exacto:
  masa (mg/g/kg/t), volumen (ml/cl/l/m³), longitud (mm/cm/m/km),
  superficie (cm²/m²/ha/km²), energía (Wh/kWh/MWh) y tiempo
  (s/min/h/días/semanas). La unidad de origen puede ser fija o venir
  en una columna fila a fila («g», «Kilos», «toneladas»…), para
  proveedores que mandan cada uno en su unidad. Para lo que no está
  en la lista (cajas a unidades, docenas) se declara el factor
  propio por el que se multiplica; sin factor no se inventa. La
  convertida sale en columna nueva «cantidad (destino)» y la
  original se conserva salvo que se pida lo contrario. Unidad
  desconocida, de otra familia o vacía, y cantidad vacía o no
  numérica, van a la salida de error con su motivo.

## [0.10.21] - 2026-12-12

### Añadido

- **«Comparar dos cantidades (arqueo)» con tolerancia de redondeo.**
  Paso nuevo en Operaciones (menú de 43 a 44), buscable por
  «arqueo», «caja diaria», «tolerancia redondeo» o «descuadre».
  Compara lo esperado con lo real de cada fila y añade la
  diferencia (real menos esperada), la diferencia en porcentaje y
  el estado: «cuadra», «cuadra con diferencia de redondeo» o «no
  cuadra». La tolerancia se declara en céntimos (1 por defecto) o
  en porcentaje de lo esperado; basta entrar en una. La diferencia
  nunca se esconde: queda en su columna y el aviso suma las
  diferencias aceptadas como redondeo, con signo y en valor
  absoluto, y también las que no cuadran. Si lo esperado es cero,
  la tolerancia en porcentaje no perdona nada. Cantidad vacía o
  no numérica va a la salida de error con su motivo. Cierra el
  hueco de caja diaria/arqueo de la tabla de cierre; conciliar ya
  tenía su tolerancia de céntimos.

## [0.10.20] - 2026-12-12

### Añadido

- **«Quedarse con la última fila de cada grupo».** Paso nuevo en
  Operaciones (menú de 42 a 43), buscable por «último registro»,
  «último de cada», «más reciente» o «una fila por grupo». Grupo de
  una o varias columnas (vacío: toda la tabla es un grupo), orden
  por fecha, fecha con hora, hora, número, porcentaje o duración, y
  modo última (valor más alto) o primera (más bajo). Si varias
  filas empatan en el valor ganador, por defecto se conservan todas
  las empatadas y el aviso lo cuenta: nunca se elige una en
  silencio. Quedarse con la primera o la última que llegó es
  elección expresa y también queda dicha en el aviso. Las filas
  que no ganan se cuentan como descartadas; fila sin grupo o sin
  valor válido en la columna de orden va a la salida de error con
  su motivo y no compite. La salida conserva el orden de llegada
  de las filas que se quedan.

## [0.10.19] - 2026-12-12

### Cambiado

- **Documentación de estado al día.** El README seguía describiendo la
  0.7 (cuatro etapas, 9 medidas, tabla de bases de 2026-12-11): ahora
  cuenta las cinco pestañas, las medidas actuales y las 7 de 10 bases
  reverificadas. Nuevo `docs/estado-y-hoja-de-ruta.md` con lo que hay
  de verdad a 0.10.19 (menú de 42 pasos, formatos con Parquet probado
  y BC3/EIAC solo sintéticos, seguridad de la 0.10.17), lo pendiente
  de probar en Windows y las decisiones que esperan en la puerta G2
  (plantillas, calendarios de dominio, sublienzo repetir-rama,
  programación automática y 1.0), sin implementar ninguna.

## [0.10.18] - 2026-12-12

### Corregido

- **Actualizar por clave en Oracle con la columna destino de texto.**
  Reintentando los servidores reales, Oracle XE 21 rechazaba con
  ORA-00932 actualizar una tabla existente que guarda el importe
  como VARCHAR: el CASE por lotes mezclaba NUMBER (valor nuevo) y
  CHAR (valor guardado). Ahora ambas ramas van con TO_CHAR en
  columnas numéricas y Oracle convierte al asignar, sirva la
  columna destino numérica o de texto. La prueba de servidores
  reales gana además el parámetro Db2 (puerto 50000, base demo,
  usuario db2inst1 del kit), que se salta con motivo si no hay
  servidor Db2 levantado.

## [0.10.17] - 2026-12-12

### Corregido

- **Auditoría integral de seguridad y accesibilidad.** Una dirección
  web pública ya no puede redirigir a la red interna (loopback, red
  privada, metadatos, también en formas enteras/hexadecimales y
  nombres que resuelven dentro); la clave de API solo viaja por
  https y se retira si la redirección cambia de origen. Otra página
  servida desde localhost en otro puerto ya no puede cambiar nada
  (Origin exacto y Sec-Fetch), y los GET sensibles tampoco se
  disparan desde otra web. Cabeceras completas (CSP, CORP,
  Permissions-Policy, no-store también en /auth/) y tope de cuerpo
  antes de parsear. El patrón de calidad rechaza repeticiones dentro
  de repeticiones que colgaban la ejecución; JSON/XML/EIAC muy
  anidados, ODS con espacios repetidos sin tope, BC3 con exponentes
  absurdos y columnas distintas sin fin salen en llano sin agotar la
  memoria; Parquet/Feather/ORC comprueban filas y columnas en los
  metadatos antes de desplegarse. Secretos fuera del registro y de
  la exportación (parámetros firmados incluidos), token de Google
  con escritura atómica y revocación al desconectar, instalador de
  R con entorno mínimo y tope de descarga, paquetes de R con
  consentimiento expreso. En la interfaz: ids sin clave cruda de
  pasos retirados, coordenadas numéricas, «(opcional)» visible,
  ayuda/error asociados en grupos y editores, foco de error en la
  primera casilla y diálogos a una columna en pantallas estrechas.

## [0.10.16] - 2026-12-12

### Corregido

- **Extra «parquet» probado de verdad (pyarrow 26.0.1) y duración
  externa legible.** Parquet, Feather y ORC se han probado con el extra
  instalado en un entorno desechable, sin tocar la instalación base:
  ida y vuelta de los tres formatos y subida/descarga en la app con
  fecha, importe, porcentaje, duración y vacíos. Al hacerlo apareció
  un fallo: una columna de duración de un Parquet/Feather externo
  (tipo duration de Arrow) llegaba como texto JSON entrecomillado
  («"7:30:00"», «"1 day, 6:15:00"»), ilegible para el tipo duración.
  Ahora llega «7:30» y «30:15» —con signo si es negativa y segundos si
  los hay— y un UUID llega como su texto sin comillas. ORC no admite
  el tipo duration en pyarrow; la salida ORC propia ya salía como
  número de minutos y no cambia.

## [0.10.15] - 2026-12-12

### Añadido

- **«Acumulado y media móvil» en «Operaciones».** Para series en el
  tiempo: grupo opcional, fecha y valor; la salida sale ordenada por
  grupo y fecha (misma fecha, orden de llegada) y cada fila lleva el
  acumulado hasta ella, la suma y la media de la ventana reciente
  —últimas filas, últimos días o últimos meses calendario, incluida
  la fila actual—, cuántas filas lleva la ventana y la variación
  desde la fila anterior del grupo, también en porcentaje. Ventas
  100, 120, 90 y 150 por meses con ventana de 3 meses: acumulado
  460 y media de febrero a abril 120. Los huecos se declaran y no
  se inventan: si falta marzo no aparece a cero y la ventana cuenta
  solo las filas presentes, con aviso de cuántos periodos faltan.
  Fila sin grupo, sin fecha válida o sin valor válido va a la
  salida de error con su motivo; la variación en porcentaje desde
  un cero queda vacía, nunca un porcentaje inventado. Menú de 41 a
  42 pasos.

### Corregido

- **Unión explosiva para contando, no creando.** Con condiciones de
  igualdad (o una sola de rango), las parejas se cuentan exactas
  antes de crearlas: una unión que pasaría de 2.000.000 de filas se
  para en llano sin materializar millones de parejas. Era la baja de
  QA en la 0.10.14: el test de tiempo de la unión explosiva fallaba
  bajo carga (2,03 s frente a 2 s) aunque la unión paraba bien; la
  protección queda determinista y el test solo acota el tiempo
  holgado contra un cuelgue.

## [0.10.14] - 2026-12-12

### Añadido

- **Mediana en «Agrupar/resumir», percentiles y media ponderada.**
  El paso de agrupar gana la mediana que ya tenían los informes, y
  ambos sitios ganan «Percentil 25 (valor bajo típico)», «Percentil
  75 (valor alto típico)», «Percentil 90 (casi el máximo)» y «Media
  ponderada (según otra columna)»: precio medio según unidades,
  nota media según créditos. El percentil usa interpolación lineal
  (como Excel PERCENTILE.INC; de 1 a 10, el 25 da 3,25 y el 90 da
  9,1) y el 50 coincide con la mediana. En la ponderada, la fila
  sin valor o sin peso no entra; si el peso suma cero en un grupo,
  queda vacío con aviso, nunca un cero engañoso, y un peso negativo
  bloquea con error en llano. El resultado conserva el tipo: el
  percentil de duraciones es una duración y la media ponderada de
  porcentajes, un porcentaje. En informes, el total general de
  media, mediana, percentiles y ponderada se recalcula sobre todas
  las filas, nunca promediando los grupos.

## [0.10.13] - 2026-12-12

### Añadido

- **«Repartir un total» en «Operaciones».** Prorrateo proporcional
  en llano: reparte un importe total entre las filas según el peso
  de cada una (coste común entre centros según metros, descuento
  global entre líneas según importe). El total puede ser un importe
  fijo escrito (también negativo, para un abono) o venir en una
  columna con el total de cada grupo repetido en sus filas, para
  repartir por grupo; si el total está en otra tabla se trae antes
  con «Buscar en otra tabla». Añade «parte del total», su porcentaje
  y «cómo se ha repartido» fila a fila. El reparto cuadra al
  céntimo por el método del mayor resto, determinista: 100,00 entre
  tres pesos iguales da 33,34, 33,33 y 33,33, y el ajuste de un
  céntimo viene dicho en la explicación de la fila que lo recibe.
  Peso cero recibe cero; peso vacío, negativo o no numérico, grupo
  vacío y total vacío o distinto dentro del grupo van a la salida
  de error con su motivo y no entran en el reparto. Si los pesos de
  un grupo suman cero y el total no es cero, el grupo va a error:
  no se inventa un reparto a partes iguales. Menú de 40 a 41 pasos.

## [0.10.12] - 2026-12-12

### Añadido

- **«Detectar solapes» en «Operaciones».** Encuentra filas que se
  pisan en el tiempo dentro del mismo grupo (turnos de una persona,
  reservas de la misma sala, contratos del mismo cliente): grupo,
  inicio y fin como fecha, fecha con hora u hora del día, o inicio
  más duración. Marca cada fila con «nº de solapes», «solapa con» y
  el solape total, o saca solo las parejas en conflicto con desde y
  hasta cuándo se pisan y el solape en minutos y en días. Tocarse en
  un extremo no es solape (un turno que termina a las 15:00 y otro
  que empieza a las 15:00 están bien); si el fin es el último día
  incluido se puede decir. Con horas del día, un fin anterior al
  inicio es del día siguiente (turno de noche). Inicio o fin vacío o
  inválido, fin antes que inicio y grupo vacío van a la salida de
  error con su motivo en llano. Barrido por grupo con tope de
  parejas que para en llano antes de materializar millones de filas.
  Menú de 39 a 40 pasos.

## [0.10.11] - 2026-12-12

### Añadido

- **«Valor vigente en la fecha» en «Unir tablas» (join as-of en
  llano).** Trae de la otra tabla el valor que valía en la fecha de
  cada fila (el precio del día de cada pedido, aunque cambiara a
  mitad de mes): clave en las dos tablas, fecha de cada fila, desde
  cuándo vale cada valor y hasta cuándo opcional — la salida de
  «Histórico de cambios» encaja tal cual con su «válido desde» y su
  «válido hasta» —. Sin fecha de fin vale el último cambio anterior
  o del mismo día. Añade las columnas elegidas, «valor vigente
  desde» y un «estado vigencia» en llano. Sin valor vigente en esa
  fecha las columnas quedan vacías y el aviso lo cuenta; dos valores
  distintos vigentes a la vez son conflicto y no se elige ninguno en
  silencio (las duplicadas que traen lo mismo no cuentan como
  conflicto). Antigüedad máxima opcional en días: un valor que
  empezó a valer hace más días no se trae. Vigencias con clave o
  fecha inválida se ignoran contadas en el aviso. Menú de 38 a 39
  pasos.

### Corregido

- **El aviso de 10 segundos ya no redacta un conflicto del
  histórico como tipado** (observación baja QA 0.10.10: «valores que
  no son texto: Leon»). El informe separa tipado, calidad y motivo
  propio del paso, y el aviso enseña el motivo real en llano
  («En «ciudad» no ha pasado: Conflicto: la misma clave tiene dos
  valores distintos el mismo día…»).

## [0.10.10] - 2026-12-12

### Añadido

- **«Histórico de cambios» en «Operaciones» (SCD2 en llano).**
  Convierte fotos repetidas apiladas (clientes de enero, febrero y
  marzo con la fecha de cada foto) en una fila por versión: clave,
  columnas vigiladas, «válido desde», «válido hasta» (día anterior
  al cambio; vacío si sigue vigente), «vigente» sí o no y «cambios»
  en llano («ciudad: Madrid → Valencia»). Sin cambios en lo
  vigilado no crea versión nueva. Dos valores distintos para la
  misma clave el mismo día van a la salida de error como conflicto,
  nunca se elige uno en silencio; clave o fecha vacía también.
  Si una clave desaparece de una foto, por defecto su versión
  queda vigente; opcionalmente se cierra como baja en esa fecha y
  si vuelve a aparecer abre versión nueva. Menú de 37 a 38 pasos.

## [0.10.9] - 2026-12-12

### Añadido

- **«Buscar parecidos en otra tabla» en «Unir tablas» (matching
  difuso).** Propone la pareja más parecida de cada nombre o texto
  aunque venga con acentos, mayúsculas, abreviaturas («Mª», «Hnos.»,
  «Cía.»), formas jurídicas («S.L.») o alguna letra cambiada, con el
  parecido en % y un estado: «seguro», «revisar» o «sin pareja».
  Nunca fusiona ni asigna en silencio: las columnas a traer solo se
  rellenan en «seguro» (90 % o más y ningún otro candidato cerca:
  a menos de 5 puntos, o por encima del 90 % a 10 puntos o menos); si otro candidato queda cerca sale también para
  decidir a mano, y un nombre repetido en la otra tabla con datos
  distintos baja a «revisar». Parecido mínimo configurable en llano
  (85 por defecto) y tope de comparaciones con error en llano en
  vez de cuelgue en tablas grandes. Menú de 36 a 37 pasos.

## [0.10.8] - 2026-12-12

### Añadido

- **BC3 de construcción (.bc3) y EIAC de seguros (.eiac) de entrada.**
  El BC3 (FIEBDC-3) entra por niveles —obra, capítulo, partida y
  componente— con código, padre, unidad, resumen, descripción,
  cantidad, precio, importe exacto y medición total; el importe es
  cantidad × precio sin aplicar coeficientes (costes indirectos,
  gastos generales, beneficio ni IVA), y pliegos y demás registros no
  cargados se cuentan en el aviso. El EIAC es XML: sus registros
  repetidos (recibos, pólizas…) entran como filas aplanadas por ruta
  con la cabecera repetida, sin validar el esquema EIAC ni interpretar
  códigos de proceso o de ramo. Sin dependencias nuevas.

## [0.10.7] - 2026-12-12

### Añadido

- **Tipo «duración (horas:minutos)».** «7:30» se puede convertir en
  «Cambiar el tipo» a duración, a horas decimales (7,5) o a minutos
  (450), sin los cinco pasos que costaba en el entorno de RRHH. La
  duración se guarda en minutos y se enseña «7:30»; puede pasar de
  24 horas y ser negativa, y se suma y promedia en «Agrupar» y en
  informes. «7:30» a secas sigue detectándose como hora del día,
  porque es ambiguo: duración automática solo si no puede ser hora
  («30:15», «-1:30», «7h 30min»).

## [0.10.6] - 2026-12-12

### Añadido

- **«Comprobar calidad» en «Limpiar»: varias reglas a la vez con
  motivo.** Hueco de la segunda ronda de entornos: no había reglas de
  calidad con motivo ni validación de formatos en conjunto. Cada
  regla va en su columna —que no esté vacía, que esté en un rango de
  número o fecha, que sea uno de los valores permitidos, que cumpla
  un patrón o que sea un NIF, NIE, CIF, IBAN, correo, teléfono
  (español o internacional con prefijo) o código postal válido, con
  su letra o dígito de control real cuando lo tiene—. Las filas que
  incumplen van a la salida de error con el motivo de cada regla que
  fallan, o quedan marcadas con su motivo en una columna nueva; el
  aviso resume cuántas incumplen cada regla. Una celda vacía solo
  incumple la regla de obligatoria. La comprobación es de formato y
  control, sin consultar ningún registro oficial. El menú pasa de
  35 a 36 pasos.

## [0.10.5] - 2026-12-12

### Añadido

- **«Filas sin pareja en la otra tabla» y «Generar combinaciones
  esperadas» en «Unir tablas».** Hueco de la segunda ronda de
  entornos: «lo esperado que falta» solo se podía montar con Buscar
  + Filtrar vacío y no se descubría en el menú. El primer paso se
  queda solo con las filas de un lado que no cumplen las condiciones
  con ninguna del otro (claves compuestas y condiciones de rango,
  opción inversa incluida), con aviso de cuántas no tienen pareja y
  de cuántas salen por tener la clave vacía. El segundo combina
  cada valor distinto de una tabla con cada valor de la otra (cada
  cliente × cada mes); cruzado con el primero dice qué pagos
  faltan. El menú pasa de 33 a 35 pasos.

## [0.10.4] - 2026-12-12

### Corregido

- **La ejecución consta en curso desde que se pide, también bajo
  carga.** Al iniciar se esperaba hasta 1 segundo a que el hilo de
  ejecución se registrara; con la máquina cargada ese plazo vencía y
  se devolvía el estado anterior como si ya hubiera terminado, así
  que el error de disco lleno podía leerse antes de existir (test
  inestable visto por QA en la 0.10.2). Ahora la ejecución se
  registra antes de lanzar el hilo y el estado dice «ejecutando»
  hasta que termina de verdad, con su error en llano si lo hay.

## [0.10.3] - 2026-12-12

### Añadido

- **Cobro agrupado y pago parcial con reparto en «Conciliar».** Hueco
  del entorno Javier: un cobro que pagaba 2 facturas no se emparejaba
  y el cobro parcial no tenía estado propio. Con la opción «Un cobro
  puede pagar varias facturas y una factura puede pagarse en partes»
  el importe se reparte dentro de cada grupo y signo: primero cuadran
  las parejas exactas y después se asigna por orden de fecha hasta
  agotar cobro o factura. Sale una fila por asignación con «estado
  del cobro» («pagada del todo», «pagada en parte: faltan 100,00»,
  «sobran 150,00 sin asignar»), «importe asignado» e «importe
  pendiente», al céntimo. Si había varias formas de repartir igual de
  válidas, el aviso lo dice. Sin la opción, el uno a uno de siempre.

## [0.10.2] - 2026-12-12

### Añadido

- **Medida porcentaje en «Agrupar y resumir» y en informes.** Hueco de
  los entornos restaurante (food cost) y ocupación: no había
  porcentaje directo. Dos cálculos en llano: «Porcentaje de otra
  columna» (por ejemplo, coste como % de ventas de cada grupo) y
  «Porcentaje del total» (qué parte del total suma cada grupo, y los
  grupos suman 100). El resultado es una columna de tipo porcentaje
  que se lee «28,5 %» en pantalla, gráfico, PDF y descargas; en
  Excel/Calc sale como porcentaje de verdad y en JSON/BD como número
  en puntos porcentuales. Si el denominador suma cero o no tiene
  valores, el porcentaje queda vacío con aviso en llano, nunca un
  0 % engañoso; los negativos se calculan tal cual (coste con ventas
  negativas da porcentaje negativo). El total del informe es el
  porcentaje general, nunca la suma de porcentajes de grupo. Un valor
  «28,5 %» que llega en un archivo se detecta como porcentaje.

### Corregido

- **El aviso de filas que no han pasado ya no se contradice tras
  apilar y rescatar** (observación baja de QA 0.10.1). «Apilar» lleva
  las apartadas de cada tabla a su propia salida de error, pero el
  aviso seguía contando también la tabla de origen: tras rescatarlas
  con «Cambiar el tipo» decía «1 fila no ha pasado» con la rescatada
  ya en la salida. Ahora cuenta solo lo que de verdad no llega; si
  no falta ninguna, no hay aviso.

## [0.10.1] - 2026-12-12

### Añadido

- **Apilar N tablas de una vez.** Hueco de los entornos correduría e
  inmobiliaria: las tres compañías o los portales se apilaban en
  cadena, de dos en dos, porque el lienzo solo dejaba conectar dos
  entradas a «Apilar tablas». Ahora se conectan hasta 12 tablas al
  mismo paso, una detrás de otra, y el editor pone un nombre de
  origen por tabla conectada para la columna de origen. Quitar una
  tabla renumera el resto y los nombres siguen a su tabla, sin perder
  nada. Las filas apartadas de cada tabla atraviesan el apilado en su
  salida de error, así que apilar primero y limpiar una sola vez
  sobre la junta rescata también las apartadas de cada fuente. Si una
  columna viene con tipos distintos según la tabla, el paso lo avisa
  en llano y dice cómo recuperar los valores que no encajan.

## [0.10.0] - 2026-12-12

### Añadido

- **Unión por rangos/condiciones.** Hueco del entorno inmobiliaria:
  el cruce cartera↔demanda no se podía elaborar porque «Unir dos
  tablas» solo igualaba claves. Ahora cada condición compara una
  columna de cada tabla con un operador en palabras (es igual a, es
  distinto de, es menor que, es menor o igual que, es mayor que, es
  mayor o igual que, contiene) y deben cumplirse todas: zona igual,
  precio menor o igual que el presupuesto y habitaciones mayor o
  igual que las pedidas, en un solo paso. Cada pareja que cumple crea
  una fila y el paso avisa de cuántas parejas hay y cuántas filas
  quedan sin pareja. Los valores vacíos nunca emparejan y comparar
  tipos que no encajan (número contra texto) da error en llano. Si
  las parejas pasarían de 2.000.000 de filas, o sin una igualdad que
  reparta habría que comparar cada fila con cada fila, se para en
  llano antes de colgar, diciendo qué condición añadir.

## [0.9.9] - 2026-12-12

### Corregido

- **Presentación: primero tu informe.** Hueco de los entornos de
  simulación: en Informes, «Tus informes» sale antes que las tarjetas
  por defecto, que pasan a «Resumen general» debajo, sin borrarse. El
  orden guardado de los informes no cambia.
- **Sin artefactos float en las descargas.** Sumar importes dejaba
  colas binarias tipo 89719.660000000000406 en el CSV. El cálculo y
  la presentación redondean el ruido binario a 10 decimales (la misma
  regla que informes) en todos los formatos de descarga, el PDF y la
  pantalla, sin tocar el valor guardado ni los totales.
- **Negativos sin apóstrofo en CSV/TSV.** Un importe negativo
  legítimo sale «-123,45», no «'-123,45». La protección anti-fórmula
  sigue para el texto que sí puede ejecutarse («=HYPERLINK…», «-2+3»).
- Columnas técnicas: conciliar ya no crea signo/importe_contable
  desde la 0.9.7 y ninguna otra columna interna aparece en salida,
  descarga o informe; una columna del usuario con ese nombre se
  conserva tal cual.

## [0.9.8] - 2026-12-12

### Corregido

- **Rendimiento y almacenamiento a 100.000 filas.** Hueco del entorno
  Sofía analista: ejecutar tardaba 33–48 s en la VM, la base crecía
  ~221 MB por tanda y con el disco lleno la ejecución moría por
  «database or disk is full» con la descarga en 500. Medido en esta VM
  con el flujo de Sofía (100.500 pedidos, 7 pasos, 2 salidas): subir
  8,7 → 6,5 s, ejecutar 46,0 → 23,6 s, re-ejecutar sin cambios
  37,3 → 0,1 s y base de datos 431 MB (con el WAL sin truncar) →
  155 MB. Re-ejecutar sin cambios ya no lee las filas de cada paso
  reutilizado ni las vuelve a serializar; las filas se guardan sin
  repetir los nombres de columna (lo guardado antes se sigue leyendo);
  el WAL se trunca tras guardar y las bases nuevas devuelven las
  páginas podadas al disco.
- **Disco lleno en llano, siempre.** Al cargar, ejecutar o descargar
  sin espacio: «No hay espacio suficiente en el disco para guardar
  esto. Libera espacio en el disco y vuelve a intentarlo; lo que ya
  tenías guardado no se ha tocado» (507 en la API, resumen en la
  interfaz), sin 500 con traza, sin fuente huérfana a medias y con el
  resultado anterior intacto y descargable. Si el disco va justo
  antes de ejecutar, el registro avisa sin bloquear.
- **Detalle del aviso sin doble conteo** (observación baja QA 0.9.6):
  una fila mala en dos columnas cuenta una vez en el detalle, que
  suma el titular, y el solape se explica en llano («2 de ellas
  también trae otro valor que no encaja»).

## [0.9.7] - 2026-12-12

### Añadido

- **Signo en conciliar.** Hueco del entorno Javier autónomo: facturas
  emitidas y recibidas con el total siempre positivo contra un banco
  con cobros positivos y pagos negativos costaba 3 nodos (condición +
  tipo + calculadora) y dejaba columnas técnicas `signo` e
  `importe_contable` en la salida. El modo conciliar de «Unir dos
  tablas» pregunta ahora «Cómo vienen los importes»: con el signo
  contrario en la otra tabla (defecto, como siempre), con el mismo
  signo en las dos, o según un valor de la principal (columna «tipo»,
  valor «emitida» con el signo cambiado). Compone con conciliar por
  grupo y con las tolerancias, sin crear columnas de signo. Si con el
  otro signo cuadrarían más parejas, el aviso del paso lo sugiere en
  llano sin cambiar nada solo.

## [0.9.6] - 2026-12-12

### Añadido

- **Conciliar por grupo.** Hueco del entorno Carmen gestoría: repetir
  filtrar+filtrar+conciliar por cliente costaba 24 pasos para 5
  clientes. El modo conciliar de «Unir dos tablas» admite ahora una
  columna de grupo en cada tabla («Conciliar por separado para cada
  valor de…», por ejemplo el cliente): cada valor se concilia por
  separado, un importe repetido entre clientes nunca se cruza, el
  grupo vacío no empareja con nada y el aviso del paso resume las
  conciliadas por grupo. Sin grupo, el comportamiento es el de
  siempre. La ayuda de «Apilar tablas» explica el camino para la
  limpieza repetida por fuente: apilar con columna de origen y
  limpiar una sola vez.

### Corregido

- **El aviso de 10 segundos ya no cuenta doble las rescatadas**
  (observación media de QA sobre la 0.9.5). Con el rescate hecho
  decía «116 filas no han pasado» cuando a la salida solo le
  faltaban 9: sumaba las apartadas de la fuente y las del paso sin
  descontar las recuperadas. Ahora cuenta solo las filas que de
  verdad no llegan a la salida, por su columna real, tanto en la
  muestra al conectar como tras ejecutar.

## [0.9.5] - 2026-12-12

### Corregido

- **«Cambiar el tipo» rescata las filas apartadas.** Hueco del entorno
  inmobiliaria: presupuesto detectado como número con texto («hasta
  200 mil») apartaba 100 de 368 leads en la fuente y cambiar el tipo
  a Texto sobre la rama buena no los rescataba, pese al aviso. Ahora
  el paso recibe también las apartadas del paso anterior y las que
  con el tipo nuevo ya encajan vuelven con las buenas, con aviso de
  cuántas ha recuperado. Las apartadas por otro motivo o por una
  columna que no cambia siguen en la salida de error. Las sugerencias
  y el botón de Llegada conectan «Cambiar el tipo» tras la rama buena.

## [0.9.4] - 2026-12-12

### Cambiado

- **Sin rastro tras el aviso.** Corrección de Angel: «si no pasan no
  pasaron ya esta olvidalas no las menciones mas». El aviso de 10
  segundos con «Deshacer»/«Omitir» es la única mención de las filas
  que no encajan; al omitir o expirar no queda registro en la tarjeta
  de Salida ni en la actividad, no hay descarga de las que no han
  pasado y los informes no declaran filas fuera. El panel de la
  salida cuenta solo las filas que lleva la salida.

## [0.9.3] - 2026-12-12

Rechazo sí o sí de las filas que no encajan en el tipado (decisión de
Angel tras la investigación: ningún contexto gana metiendo el valor
inválido en la tabla tipada; la llegada en bruto y la descarga de
rechazadas ya cubren conservarlo).

### Cambiado

- **Fuera «Incluirlas tal cual en la salida» y el diálogo de la
  0.9.1.** Una salida tipada lleva solo filas buenas, siempre. Al
  conectar a Salida y al ejecutar, las filas con valores que no
  encajan no pasan, sin preguntar.
- **Aviso pequeño no modal de 10 segundos** con «Deshacer» (deshace
  la conexión y vuelve a Trabajo con todas las filas) y «Omitir»
  (confirma y cierra sin esperar). No bloquea el trabajo: es la red
  para quien se salta eliminar registros inválidos llevándolos
  directo a Salida, sin frenar a quien ya sabe lo que hace.
- **Registro permanente** en la tarjeta de Salida y en la actividad,
  con ver/descargar las filas que no han pasado y su motivo, en
  todos los formatos de salida. Texto en llano: «filas que no han
  pasado a la salida», recuperables corrigiendo en Trabajo,
  cambiando la columna a Texto o descargándolas.
- **Ningún cálculo parcial**: informes, resumen estadístico, R,
  totales del panel, agrupar/resumir y pivotar sumando ya no obvian
  valores que no encajan presentando un total que no es el total;
  bloquean con error en llano, sin cifra. Sin opción de cálculo
  parcial.

### Migración

- Bases y proyectos de la 0.9.1/0.9.2 con la opción «incluir tal
  cual» migran a rechazo automático (migración 0008 retira la
  columna de decisión): no se pierden filas buenas, informes ni el
  registro de las que no pasan.

## [0.9.2] - 2026-12-12

Formatos de archivo, tandas 1 y 2 con Parquet opcional (decisión de
Angel: admitir todos los formatos válidos para estos procesos).

### Añadido

- **Entrada**: TSV, texto delimitado (también con `|`), JSONL/NDJSON,
  XML seguro, ODS, XLS, XLSM (macros nunca ejecutadas), YAML seguro,
  HTML con tablas, `.gz`, Avro, SQLite arrastrado con elección de
  tabla, ZIP con elección de archivo (nunca se extrae a disco, topes
  anti zip-bomb), texto de ancho fijo definiendo columnas (nombre,
  desde, hasta) con vista previa, y JSON objeto raíz con lista.
  Todo llega en bruto; la detección de tipos solo avisa. La dirección
  web de un archivo admite los mismos formatos de texto.
- **Salida**: JSONL, YAML, HTML, SQLite archivo y Avro, además de los
  seis de antes (CSV, XLSX, ODS, JSON, XML, TSV).
- **Parquet, Feather y ORC como extra opcional** (`pyarrow`, fuera de
  la instalación base): `uv sync --extra parquet` o
  `pip install "etlmaster[parquet]"`. Sin el extra, la aplicación lo
  explica en llano y no carga nada a medias.
- **Presentación Variante A en la Mesa de carga**: seis tarjetas con
  icono de color (Excel, CSV, JSON, LibreOffice, Texto, XML), nombre
  amable y extensión subordinada en gris pequeño, y subtexto con el
  resto admitido. Nada de «Excel .xlsx» en la misma línea.

### Seguridad

- XML solo con `defusedxml` (sin entidades externas ni expansión),
  YAML solo con `safe_load`, ZIP/gz con topes de entradas, tamaño
  descomprimido y ratio, HTML sin ejecutar scripts, SQLite en solo
  lectura desde memoria. Dependencias ligeras nuevas: `defusedxml`,
  `xlrd`, `PyYAML`, `fastavro`.

## [0.9.1] - 2026-12-12

Corrección de diseño pedida por Angel tras la fase 10: las filas con
valores que no encajan en el tipo de su columna ya no se apartan en
silencio camino de la salida.

### Añadido

- **Aviso con informe al conectar a Salida y al ejecutar**: si hay
  valores que no encajan en el tipo de su columna, se enseña en ese
  momento cuántas filas son, en qué columnas y con ejemplos, y qué
  pasará según la opción. Acciones abajo: «Omitir esas filas» e
  «Incluirlas tal cual en la salida». Al conectar el informe es de la
  muestra de preparación y lo dice; al ejecutar se confirma con los
  números reales. Escape o «Decidir luego» no inventan decisión.
- **Opción por salida «Incluir las filas apartadas tal cual»**: la
  elección queda registrada en la salida (migración 0007; las salidas
  existentes nacen sin decidir), sobrevive a recargar, duplicar y
  exportar/importar el proyecto, y se ve en la tarjeta y en el nodo.
  Activada, esas filas llegan a la salida y se descargan con sus
  valores originales en los seis formatos. La descarga aparte con
  motivo sigue en ambos modos. Cambiar la opción no exige re-ejecutar:
  se compone de los resultados guardados; la vigencia del flujo sigue
  mandando sobre el resultado de partida.

### Cambiado

- **Informes, totales y copia congelada declaran sus filas**: con las
  filas incluidas tal cual, los agregados dicen qué valores no
  pudieron entrar en la cuenta («1 valor que no encaja no ha entrado»)
  y nunca convierten en silencio; el PDF declara el modo en el origen
  de las cifras. Los totales del panel dicen sobre cuántos valores
  numéricos suman y cuántos no suman.
- **Base de datos honesta**: una columna con tipo no puede guardar un
  valor de otro tipo; con la opción activada, la vista previa cuenta
  esas filas como rechazadas con su motivo y no se escribe nada hasta
  omitirlas o corregirlas. Nunca conversión silenciosa.

## [0.9.0] - 2026-12-12

Rediseño, fase 10 y última: accesibilidad completa, tema oscuro y
cierre de las observaciones bajas acumuladas de QA. Con esta versión
queda cerrado el rediseño por fases 0–10.

### Cambiado

- **Accesibilidad**: conexiones quitables desde el menú del nodo con
  teclado, nombres accesibles de nodo con tipo, detalle, estado y
  conexiones, foco no tapado por la barra ni el panel de datos,
  errores anunciados como alerta, mensajes de éxito que caducan y se
  limpian al cambiar de etapa o proyecto, grupos de parámetros con
  `fieldset`, botones repetidos con nombre propio, tablas de informe
  enfocables con cabeceras de columna y cinta de pasos que se reparte
  en ventana estrecha sin desplazamiento horizontal de página.
- **Tema oscuro** completo desde las variables de la dirección B, con
  interruptor Claro/Oscuro/Automático persistente en todas las
  pestañas; contraste de texto AA calculado en claro y oscuro.
- **Observaciones de QA cerradas**: nodos nuevos sin tapar a los
  existentes, panel de datos que se refresca al conectar o
  desconectar, mismo conteo de pasos en tarjeta y Trabajo, historial
  sin duplicar ejecución y actividad, una sola hora en pantalla
  (Europe/Madrid), miles con punto en la web como en el PDF, chips de
  esquema etiquetadas al cambiar, previa de exportación sin convivir
  con el resultado anterior, barra del panel sin solape en estrecho y
  textos de Sheets y API en lenguaje llano. El archivo `.env` junto a
  la aplicación ahora sí se lee.

## [0.8.9] - 2026-12-12

Llegada: mesa de carga (propuesta A elegida por Angel).

### Cambiado

- **Pestaña 2 · Llegada de datos** con zona de arrastrar y soltar
  protagonista (estados al pasar y al arrastrar encima, botón
  «Seleccionar archivo», chips CSV · JSON · Excel .xlsx, estado de
  carga con nombre y tamaño y error en lenguaje llano). El selector
  nativo sin estilar desaparece de la vista.
- **Otras formas de traer datos** (base de datos, API web, dirección
  web y Google Sheets) en lista compacta a la derecha, cada una
  desplegable en su sitio con icono y chevron dentro de la tarjeta;
  el triángulo que salía de la tarjeta ya no existe.
- **Fuentes cargadas** como filas con distintivo de avisos, botón
  «Ver datos» y menú ⋯ accesible por teclado (Ver datos, Volver a
  cargar desde el archivo, Historial de cargas y Eliminar fuente).
  Los avisos de llegada en bruto se mantienen, jerarquizados bajo la
  fuente sin tapar los datos.
- Sin cambios de datos: la llegada en bruto, las fuentes y los
  contratos son los mismos; soltar un archivo carga por el mismo
  camino que seleccionarlo.

## [0.8.8] - 2026-12-12

Rediseño, fase 9: Salida e Informes reforzados.

### Añadido

- **Filas apartadas con descarga aparte**: la tarjeta de Salida dice
  «filas buenas» y cuántas quedaron apartadas por errores antes de la
  salida (no están en la descarga). Esas filas se descargan aparte en
  los seis formatos, con su motivo y el paso que las apartó, o se
  vuelve a Trabajo a corregirlas. Nada se pierde en silencio.
- **Vista previa antes de exportar a base de datos**: cuántas filas
  se insertarían, cuántas se actualizarían y cuántas se rechazarían
  por clave vacía o repetida, sin escribir nada. No se borra ninguna
  fila en destino, el lote sigue siendo todo-o-nada y reexportar
  actualizando por clave no duplica. Exportar se activa tras la
  vista previa.
- **Copia congelada en PDF** para entregar, con el origen de las
  cifras (salida, fecha de la ejecución y fecha de la copia), aviso
  si al congelar había cambios sin ejecutar y decimales con coma.
  Queda registrada como las demás copias.
- **Informe roto con estado propio**: si la columna que agrupa o
  mide desaparece de la salida o cambia a un tipo que la medida no
  admite, el elemento lo dice con el arreglo a un clic (editar el
  informe o corregir en Trabajo), sin bloquear el dashboard. Cada
  informe dice de qué salida y de qué ejecución son sus cifras.
- **Aviso de esquema cambiado**: si el flujo ahora produce columnas
  distintas de las del resultado guardado, la tarjeta de Salida lo
  dice y viaja en la confirmación al descargar el resultado
  anterior, en la vista previa de base de datos y en la copia PDF.

### Cambiado

- **Decimales con coma en Informes** (tabla, gráfico, total y
  resumen estadístico), igual que en el panel de datos. Los datos no
  cambian: JSON y XML siguen numéricos.
- **CSV español**: separador punto y coma y coma decimal, como
  guarda Excel en español. Se puede volver a subir tal cual.

## [0.8.7] - 2026-12-11

Rediseño, fase 8: Proyectos completo e historial.

### Añadido

- **Historial del proyecto** desde el menú «⋯» de su tarjeta: línea
  de tiempo en lenguaje llano con las ejecuciones (estado, alcance
  completa o parcial, filas, errores y duración), las cargas de
  cada fuente y la actividad registrada (descargas, exportaciones
  a base de datos, copias de informe…). La descarga de una salida
  queda registrada desde esta versión; nada se inventa para lo
  anterior.
- **Empezar desde una plantilla**, tercera puerta al crear: tres
  plantillas con pasos hechos y sin datos (preparar facturas
  vencidas, preparar clientes sin repetidos y preparar
  inventario), cada una diciendo qué columnas espera y qué no
  hace. La fuente queda registrada sin cargar y nada se ejecuta.
- **Exportar e importar proyecto como archivo `.etlmaster`** para
  compartir, copia de seguridad y cambio de equipo. Exportar, solo
  con los pasos por defecto o con los datos cargados si se elige,
  nunca con credenciales ni resultados ejecutados. Importar
  enseña antes una revisión en lenguaje llano, nunca sobrescribe
  un proyecto existente y nada se ejecuta al abrir lo importado.
- La tarjeta enseña el alcance cuando la última ejecución fue
  parcial y la papelera destaca la fecha de borrado definitivo.

## [0.8.6] - 2026-12-11

Rediseño, fase 7: muestra configurable y ejecuciones parciales.

### Añadido

- **Muestra para preparar configurable** junto a «▶ Ejecutar
  transformación»: primeras 100, 500, 1.000 (por defecto), 5.000 o
  10.000 filas de cada fuente, recordada en el navegador. Siempre
  etiquetada con su tamaño («◐ Muestra para preparar · primeras
  1.000 filas de cada fuente») en el panel de datos y en la vista
  previa del impacto de un paso. La muestra nunca alimenta Salida
  ni Informes, nunca marca nada como ejecutado y nunca desbloquea
  exportar a base de datos.
- **Ejecutar hasta aquí** desde el menú de un paso (botón derecho
  o Mayús+F10): ejecuta con los datos completos ese paso y los
  anteriores, y guarda sus resultados. Si el objetivo es una
  salida, esa salida queda al día y exportable; las demás ramas
  conservan su estado, nunca quedan al día por arrastre.
- **Ejecutar desde aquí**: ejecuta ese paso y los siguientes
  reutilizando los resultados guardados de los pasos anteriores,
  solo si están ejecutados y al día; si no, la opción sale
  desactivada con el motivo («Antes ejecuta los pasos anteriores:
  deben estar al día») y el servidor lo rechaza igual en llano.
- Progreso y «■ Detener» también en las parciales, con el total de
  pasos del alcance. El resumen y el registro dicen el alcance
  («✓ Ejecutado hasta «X»: … Las demás ramas no se han
  ejecutado.») y las salidas al día se cuentan de verdad, incluidas
  las que ya lo estaban fuera del alcance. La tarjeta de proyecto
  y el estado de ejecución exponen el alcance de la última
  ejecución; las ejecuciones anteriores a esta versión se leen
  como completas.

## [0.8.5] - 2026-12-11

Rediseño, fase 6: catálogo de pasos 35 → 33 en tandas.

### Añadido

- Menú final aprobado: **Limpiar (12) · Unir tablas (4) ·
  Operaciones (17)**. Siete pasos nuevos: Comprobar datos
  (NIF/NIE/IBAN/correo/teléfono/código postal, marca o aparta, nunca
  borra), Columna según condición, Añadir columna con valor fijo,
  Quedarse con una parte del texto, Calcular con fechas, Columnas a
  filas (despivotar) y Filas a columnas (pivotar).
- Fusiones: Limpiar espacios (extremos/dobles/ambos), Poner
  mayúsculas o minúsculas (con capitalizar), Sacar parte de la fecha
  (año/mes/día/trimestre/mes y año, sin destruir la fecha) y Numerar
  filas (Id o número de fila).
- Diálogo de paso con patrón común y **vista previa del impacto
  antes de guardar** sobre muestra etiquetada («Se quedan X de Y
  filas»), sin guardar ni ejecutar nada. Nada se aplica hasta
  Guardar; Cancelar no toca el paso.
- Mejoras de diálogo: filtrar y condición contra otra columna,
  contra «hoy» y contra vacío, con varias condiciones; unir por
  varias claves con modos en palabras y modo conciliar uno a uno
  (signo contrario, tolerancia de días y céntimos, columna «está
  en»); apilar varias tablas de una vez con columna de origen;
  varias columnas por diálogo; agrupar cuenta distintos y junta
  textos; ordenar por varias columnas. Los vacíos no coinciden
  entre sí al unir, agrupar ni quitar repetidos.

### Cambiado

- Retirados del menú: Eliminar filas por número, Invertir sí/no,
  Columna por ejemplos y Valor absoluto (la Calculadora admite
  `abs(…)`). Los flujos guardados que los usan se abren con aviso y
  distintivo «Paso retirado», siguen funcionando igual y la
  equivalencia está demostrada contra la red de seguridad de la
  fase 0, también tras convertir las fusiones automáticamente.
- Quitar filas incompletas sin columnas marcadas no quita nada y
  avisa (nunca destructivo por defecto).
- La versión de acciones sube: los resultados anteriores quedan
  «cambios sin ejecutar», nunca presentados como actuales.

## [0.8.4] - 2026-12-11

Rediseño, fase 5: panel superior de pasos por grupos.

### Añadido

- Cinta superior en Trabajo con buscador «Buscar un paso…» (atajo
  Ctrl+K), grupos Limpiar (14) · Unir tablas (3) · Operaciones (18),
  «＋ Salida» y «▶ Ejecutar transformación» siempre a la derecha. El
  lienzo ocupa todo el ancho: desaparece el panel lateral fijo.
- Al pulsar un grupo se despliega solo ese grupo como panel
  superpuesto que no mueve el lienzo, con columnas por subgrupo
  (Limpiar: Filas/Valores/Texto; Operaciones: Crear columnas/Dar
  forma/Resumir) y cada paso con icono, nombre y línea de ayuda.
  «Fijar abierto» lo convierte en bandeja que empuja el lienzo y no
  se cierra al añadir, para arrastrar varios pasos viendo el destino.
- Buscador con sinónimos de tarea y de Excel («duplicados»,
  «BUSCARV», «iva», «juntar meses», «total por»…), sin acentos, con
  grupo y línea de ayuda en cada resultado y motivo cuando la palabra
  no está en el nombre («coincide con «buscarv»»). Lo ambiguo no se
  elige en silencio: «unir» enseña las tres cosas que puede ser.
- Ayuda de cada paso accesible desde el panel con su botón ⓘ (y con
  botón derecho), sin añadirlo al lienzo.
- Añadir un paso: clic lo coloca en la primera posición libre
  visible, seleccionado y con el foco, sin auto-conexión; arrastrarlo
  desde el panel lo coloca donde se suelta. Teclado completo: flechas
  dentro del panel y en los resultados, Enter añade, Escape cierra
  devolviendo el foco al grupo o al buscador.
- Ventana estrecha: la cinta no se envuelve; los grupos pierden el
  contador, el buscador se encoge y se expande al enfocarlo y
  «Ejecutar transformación» pasa a «Ejecutar», pero nunca se esconde.

El catálogo sigue siendo el de 35 opciones; el menú de 33 es la
fase 6.

## [0.8.3] - 2026-12-11

Rediseño, fase 4: motor de ejecución «▶ Ejecutar transformación».

### Añadido

- Ejecución explícita estilo Spoon híbrido: al construir el flujo se
  trabaja con una muestra etiquetada («◐ Muestra para preparar»,
  primeras 1.000 filas de cada fuente) y el resultado completo existe
  solo tras pulsar «▶ Ejecutar transformación» en Trabajo, siempre
  visible, con progreso por paso, botón «■ Detener», resumen en una
  línea y registro paso a paso en lenguaje llano.
- Cinco estados con icono, color y texto en botón, nodos, salidas,
  panel e informes: sin ejecutar, ejecutando, ejecutado y al día,
  cambios sin ejecutar y error. El pie de cada nodo enseña filas que
  entraron → salieron, errores y hora del último resultado.
- Huella de vigencia encadenada por paso (acción, parámetros, huellas
  de entrada y carga vigente de cada fuente): cualquier cambio que
  afecte a una salida la marca «cambios sin ejecutar» con el motivo en
  llano; mover o renombrar no invalida y deshacer hasta el estado
  ejecutado devuelve el verde sin ejecutar.
- Almacén de resultados por paso en la misma base de datos: salidas
  siempre enteras; pasos intermedios enteros hasta 200.000 filas y
  32 MiB, y el proyecto hasta 512 MiB con prioridad a las salidas; por
  encima, conteos exactos y muestra de 1.000 filas etiquetada. Se
  conservan las últimas 2 huellas por paso y el registro de
  ejecuciones mientras viva el proyecto. Panel, descarga, exportación
  a base de datos e informes leen el resultado guardado, nunca
  re-ejecutan en silencio.
- Bloqueo por salida y destino: guardar en base de datos exige
  resultado al día; descargar con cambios pendientes solo baja el
  resultado anterior confirmado y con su fecha en el nombre; sin
  ejecutar no se descarga nada.
- Detener entre pasos deja el estado coherente: lo terminado queda
  guardado, lo demás conserva su resultado anterior etiquetado y nada
  a medias se presenta como bueno. Una rama que falla no pisa su
  resultado anterior ni bloquea las demás.
- La tarjeta de proyecto enseña la última ejecución con su resultado
  (estado, fecha, filas y errores).
- Migración 0006 conservando datos: los proyectos existentes nacen
  «sin ejecutar todavía», sin resultados inventados.
- Costuras de la programación automática: ejecutar es una operación de
  la aplicación invocable sin interfaz.

### Cambiado

- Guardar el lienzo ya no ejecuta la transformación: el esquema de
  cada salida se deduce de la muestra y la vigencia, de la huella.
- El panel de un nodo enseña el resultado guardado (antiguo etiquetado
  si hay cambios) con conmutador «Ver muestra»; el de una salida nunca
  se alimenta de la muestra.

## [0.8.2] - 2026-12-11

Rediseño, fase 3: panel inferior único de datos.

### Añadido

- Panel de datos pegado a la parte baja de la ventana en Llegada,
  Trabajo y Salida, con tres estados: recogido (barra con resumen y
  «Ver datos»), vistazo (15 filas al pulsar una fuente, un nodo o una
  salida) y amplio (100 filas por página). Altura ajustable
  arrastrando o con teclado y recordada; Escape baja un nivel y
  devuelve el foco.
- Cabecera con nombre, origen, distintivo de estado («Datos
  actuales»; el contrato de frescura ya viaja en la API y el motor de
  ejecución de la fase 4 le dará valores reales), contador «Viendo
  1–100 de N filas», buscador en servidor sobre todas las filas sin
  acentos y conmutador «Todas / Solo filas con errores (N)».
- Tabla con cabecera fija (nombre, tipo y aviso si hay valores que no
  encajan), número de fila fijo al desplazar en horizontal, ordenación
  en servidor por columna, números a la derecha con coma decimal,
  fechas dd/mm/aaaa, filas con error con fondo, celda mala marcada y
  columna Motivo escrito.
- Pie en amplio: filas por página 15/50/100/500, paginación con ir a
  página y totales cuenta/suma/media de la columna elegida calculados
  en servidor sobre el conjunto buscado o filtrado, como Excel.
- Los tres endpoints de datos (fuente, nodo y salida) comparten
  contrato: nombre, origen, estado_datos, columnas con aviso,
  filas_panel con número estable, error y motivo, totales generales y
  tras buscar, paginación y totales de columna.

### Eliminado

- La tarjeta aparte de «Ver datos», el panel de nodo del lienzo y la
  tabla propia del detalle de salida: todo se ve en el panel inferior,
  que nunca queda fuera de pantalla.

## [0.8.1] - 2026-12-11

Rediseño, fase 2: carcasa de Proyectos y renumeración 1–5.

### Añadido

- Pestaña «1 · Proyectos» y recorrido 1 · Proyectos, 2 · Llegada,
  3 · Trabajo, 4 · Salida, 5 · Informes (Herramientas aparte), con
  todos los textos renumerados de una vez.
- Tarjetas de proyecto con descripción, distintivos Activo / Con
  avisos / Archivado, línea fuentes · pasos · salidas · informes,
  hasta 3 fuentes con icono de tipo, salida principal, última
  actividad y «Sin ejecutar todavía» (la última ejecución llega con
  el motor de la fase 4). Buscador sin acentos, orden y vista
  tarjetas/lista recordada.
- Menú «⋯» por proyecto: Abrir, Renombrar (con descripción),
  Duplicar (con datos o solo los pasos), Archivar/Desarchivar y
  Eliminar con confirmación por números a una papelera recuperable
  30 días, con restaurar y borrar del todo.
- Primera vez con dos puertas viables (crear proyecto y probar con
  un ejemplo guiado bajo demanda); la app sigue naciendo vacía.
- Migración 0005: descripción, archivado y papelera en proyectos,
  conservando proyectos, fuentes, flujos e informes existentes.

## [0.8.0] - 2026-12-11

Rediseño, fase 1: sistema visual B «Mesa de trabajo clara» sobre la
estructura actual, sin mover pantallas ni cambiar comportamiento.
Ojo: esta 0.8.0 no es la programación automática que la hoja de ruta
llamaba 0.8; el rediseño va antes y la programación automática sigue
esperando a que el flujo esté resuelto a gusto de Angel.

### Cambiado

- Fondo blanco cálido, lienzo claro con puntos cada 28 px, azul noche
  solo en la franja de pestañas y en los títulos, y cian de acción
  corregido #0e7490 (blanco encima: 5,36:1).
- Familias de nodos con fondo suave: Limpieza cian, Uniones morado y
  Operaciones naranja, con icono en círculo de su familia; fuente en
  azul y salida en verde.
- Tipografía Inter servida por la propia aplicación (subconjunto
  latino de 43 KB, pesos 400-600, licencia OFL incluida), sin CDN ni
  internet.
- Densidad cómoda: controles de 40 px, botón principal de 44 px en
  píldora, filas de tabla de 40 px, radios de 14/10 px y sombras
  cálidas.
- Tema elegible en la cabecera: Claro (el de partida), Oscuro y
  Automático según el equipo. Si el equipo va en oscuro y nunca se
  eligió, un aviso único ofrece cambiar; la elección se guarda en el
  navegador. Imprimir sale siempre en claro.
- Los párrafos explicativos permanentes de cabecera pasan al botón
  ⓘ junto al título, sin perder el texto. Las ayudas pegadas a cada
  campo de formulario se quedan donde están en esta fase.

### Añadido

- Red de seguridad del rediseño: flujos guardados de prueba que
  ejecutan el catálogo completo de 35 acciones, incluidos los tres
  nodos que se retirarán en la fase 6 (eliminar filas por número,
  invertir sí/no y columna por ejemplos) encadenados y con rama de
  error, fijando su resultado esperado para demostrar equivalencia o
  migración cuando se retiren.

## [0.7.5] - 2026-12-11

Correcciones tras probar la 0.7.4 en Windows y tres pasadas de
auditoría (frontend, backend e informes/asistencia/persistencia).

### Corregido

- Aviso de valores que no encajan resumido por columna: cuántos de
  cuántos, tipo detectado y solo unos pocos ejemplos distintos con
  «y N más». Si la mayoría de una columna no encaja, lo dice en llano
  y sugiere cambiar el tipo en el lienzo. La llegada sigue en bruto.
- Renombrar un archivo y resubirlo ya no falla en silencio: si el
  contenido es el mismo, el mensaje lo explica y ofrece «Volver a
  cargar» sobre la fuente existente. «Volver a cargar» con el mismo
  archivo carga de verdad, deja constancia en el historial y el
  mensaje aparece junto a la tarjeta de la fuente.
- Herramientas: «Comprobar de nuevo» (R) responde siempre al instante
  («Comprobando…»), con límite de espera y mensaje llano si tarda o
  falla; la detección en Windows es defensiva ante el registro.
- «Volver a cargar» alcanzable con teclado; paneles de datos que se
  abren a la vista con foco; nombres y valores largos ya no rompen
  la página; bordes de controles con contraste 3:1; nodos que no se
  salen del lienzo ni se solapan; plurales correctos; doble envío
  bloqueado en formularios; foco que no se pierde al deshacer/rehacer.
- Un Excel con una celda perdida en la esquina ya no cuelga la subida.
- NaN/Infinity y «1e309» ya no entran como número ni rompen ordenar,
  agrupar o descargar; JSON muy profundo o con caracteres no
  guardables da error llano, no 500.
- Una unión con claves muy repetidas para en llano antes de generar
  millones de filas.
- Caracteres de control no corrompen las descargas XML/ODS/XLSX.
- Exportar un entero demasiado grande a base de datos se rechaza
  antes de crear la tabla destino.
- Una dirección web que redirige a la dirección interna de metadatos
  no se sigue; la clave de API no viaja a otro servidor.
- Diez subidas simultáneas ya no pierden nodos del lienzo.
- Un informe que desborda al calcular avisa en su tarjeta y no
  bloquea el dashboard; una copia que falla al generarse no queda
  registrada como exportada.
- La calculadora acepta la coma decimal («[importe] * 1,21»).
- Las sugerencias de vacíos apuntan a la columna con más casos y
  reconocen identificadores tipo «id_cliente».

### Rendimiento

- Contar fórmulas de un XLSX de 50.000 filas sin reabrir el libro:
  lectura 6,79 s → 4,18 s.
- Listar copias de informes sin cargar sus datos congelados.

## [0.7.4] - 2026-12-11

Guion de pruebas ejecutado paso a paso en la máquina de desarrollo.

### Corregido

- «Columna por ejemplos»: al guardar el nodo se perdían los ejemplos
  escritos y la deducción no se aplicaba.
- Un nodo sin configurar ya no contamina el resto del lienzo: avisa en
  su rama y las demás salidas e informes siguen calculando.
- Eliminar un informe conserva el registro de sus copias congeladas
  (fecha y destino) en el dashboard, con migración 0004.
- Nodos nuevos en rejilla visible sin solaparse; el lienzo ya no
  desborda la página con scroll horizontal.
- Eliminar desde el menú contextual pide confirmación, como Suprimir.
- Clic simple en una fuente abre su panel con sugerencias; ayuda con
  clic derecho también en el menú de acciones.
- La barra del grupo sin valor se etiqueta «sin valor» y el total de
  filas en error de una salida cuenta las apartadas aguas arriba.

## [0.7.3] - 2026-12-11

Segunda y tercera pasadas de la auditoría: seguridad, concurrencia,
codificaciones y 1.000.000 de filas.

### Corregido

- Guardia local: la aplicación solo responde a Host de la propia
  máquina y rechaza peticiones que cambian algo con Origin ajeno
  (una web visitada en el navegador ya no puede operar la app local
  ni pedir la instalación de R). `/docs` y `/openapi.json` cerrados.
  Cabeceras contra clickjacking y sniffing.
- Subidas con tope de tamaño en trozos (`ETLMASTER_MAX_SUBIDA_MB`,
  100 MB por defecto) y topes de 2.000.000 de filas y 1.000 columnas
  al leer, con error en lenguaje llano.
- El servidor de una conexión a base de datos debe ser nombre o IP:
  un «@» dentro ya no desvía las credenciales a otro anfitrión.
  Valores ODBC (Access) escapados con llaves contra inyección por «;».
- La contraseña se quita de los errores también en su forma
  codificada en URL; el registro de acceso HTTP se apaga (el callback
  de Google lleva el código en la URL); el proceso R hereda solo un
  entorno mínimo, sin los secretos de la aplicación.
- La calculadora rechaza potencias anidadas que crearían enteros con
  millones de dígitos y colgarían la aplicación; la fila va a la
  salida de error con motivo llano.
- El CSV «Texto Unicode» de Excel (UTF-16 con tabuladores) se lee.
- XLSX: la subida avisa de las hojas no leídas y de las celdas con
  fórmula; descargas de API/URL con el mismo tope de tamaño que las
  subidas; arranque con la base de datos corrupta o sin permiso con
  explicación en lenguaje llano en vez de traza técnica.
- Exportar ODS de 100.000 filas pasa de ~33 s a ~0,7 s generando el
  XML directamente; arranque más rápido (pandas/numpy perezosos,
  interfaz cacheada y gzip); XLSX grande en modo solo-escritura;
  insertar en base de datos por lotes y actualizar leyendo las claves
  una vez con UPDATE…CASE por lotes.

## [0.7.2] - 2026-12-11

Auditoría completa de todas las funcionalidades y optimización medida
con 100.000 filas. Detalle en el documento de auditoría de la entrega.

### Corregido

- Exportar CSV/TSV/XLSX ya no convierte un texto que empieza por «=»,
  «+», «-» o «@» en fórmula ejecutable al abrirlo en Excel/LibreOffice.
- El CSV con punto y coma (el que guarda Excel en español) y el de
  tabulador se leen detectando el separador en la cabecera.
- Un lienzo mal formado (nodo incompleto, parámetros que no son un
  objeto, posición no numérica o NaN) devuelve un error en lenguaje
  llano, nunca un 500.
- Actualizar por clave al exportar a base de datos avisa antes de
  escribir si la clave se repite o viene vacía en las filas a exportar.
- La vista previa de un nodo avisa de las filas apartadas en la salida
  de error de nodos anteriores que no han llegado hasta él.
- Recargar una fuente con columnas distintas avisa de que el esquema
  ha cambiado y de revisar lienzo e informes.
- Las medidas «primer valor» y «último valor» salen convertidas al
  tipo declarado de la columna, como mínimo y máximo.
- Las rutas inexistentes responden en lenguaje llano.

### Optimizado

- «Ver datos» pagina en SQL: ver 100 filas de 100.000 pasa de ~1,2 s a
  ~0,04 s.
- La tabla en bruto y el aviso de tipos de cada carga se calculan una
  vez y se reutilizan (la carga es inmutable): el detalle del proyecto
  pasa de ~2 s a instantáneo con 100.000 filas.
- Guardar el lienzo sin cambios ejecutables (mover o renombrar un
  nodo) ya no re-ejecuta el flujo: de ~3,3 s a ~0,01 s.
- El dashboard ejecuta el flujo una sola vez para salidas e informes:
  de ~11,4 s a ~2,5 s con 100.000 filas y tres informes.
- Clasificación de valores con caché y análisis de sugerencias en una
  pasada: la vista previa de un nodo sobre 100.000 filas pasa de
  ~3,9 s a ~2,5 s.
- SQLite en modo WAL con synchronous NORMAL para cargas grandes.

## [0.7.1] - 2026-12-11

SQL Server y Oracle probados contra servidor real, y dos fallos que esa
prueba encontró, corregidos.

### Corregido

- Firebird/Oracle/Db2: leer y escribir en una tabla existente creada
  sin citar (guardada en mayúsculas, listada en minúsculas) fallaba
  porque el nombre listado se citaba tal cual y un identificador citado
  es sensible a mayúsculas. Ahora el nombre real se resuelve desde el
  catálogo del motor y se cita ese; las tablas nuevas se crean sin
  citar si el nombre es simple, como hace cualquier otra herramienta.
  El destino pedido en mayúsculas también casa con la tabla existente
  (en SQL Server igual).
- Oracle: el nombre de base de datos se enviaba como SID y el listener
  lo rechazaba; ahora va como nombre de servicio (FREEPDB1, XEPDB1…).

### Verificado

- Contra servidor real (lectura en bruto y escritura creando tabla,
  insertando y actualizando por clave): SQL Server 2025 y Oracle
  Database Free 23ai, además de PostgreSQL, MySQL/MariaDB, Firebird y
  SQLite. Db2 y SAP ASE siguen sin servidor real: sus descargas exigen
  cuenta (IBMid / registro en SAP). Access sigue solo en Windows.

## [0.7.0] - 2026-12-11

Estadística: Python y R. El dashboard gana dos elementos añadidos sobre
una salida —resumen estadístico en Python y análisis con R— y el esquema
pasa a migraciones versionadas con Alembic.

### Añadido

- Elemento «Resumen estadístico» del dashboard: media, mediana,
  desviación típica, mínimo, cuartiles, máximo y valores atípicos de una
  columna numérica, calculado con pandas/numpy. Funciona siempre, sin R.
  Los valores vacíos y no numéricos se dejan fuera contados, sin tocar
  ninguno.
- Elemento «Análisis con R» del dashboard: mediana por grupo y valores
  atípicos calculados con R en tiempo de ejecución por `Rscript` como
  proceso externo, sin empaquetar R en el instalador. Detección al
  primer uso (ruta configurada, PATH, carpeta de datos de la app y
  registro de Windows), instalación guiada con consentimiento (en
  Windows, instalador oficial de CRAN en la carpeta de datos, sin
  permisos de administrador), biblioteca de paquetes propia con
  versiones fijadas y estado en lenguaje llano en Herramientas («R
  listo» / «R no encontrado» / «falta el paquete X») con arreglo en un
  clic. El dashboard funciona perfecto sin R: si R falta o falla, solo
  falla ese elemento. El script R lo genera la app desde una plantilla
  cerrada; nunca se ejecuta código libre del usuario.
- pandas y numpy como dependencias base (núcleo estadístico en Python).
  scipy, statsmodels y Polars no entran: ningún caso de uso de esta fase
  los pide.
- Migraciones versionadas con Alembic (`src/etlmaster/migraciones/`),
  aplicadas al arrancar conservando los datos; sustituyen a la antigua
  migración suave manual. Una base de la 0.1 o de la 0.2–0.6 se reconoce
  por su esquema, se marca su revisión y se migra. A mano:
  `etlmaster migrar` o `alembic upgrade head` desde el repo.

## [0.6.0] - 2026-12-11

Accesibilidad y pulido: la aplicación se puede usar con teclado, se ve
en claro y en oscuro según el sistema, y los mensajes dicen qué ha
pasado y qué hacer, sin códigos ni jerga.

### Añadido

- Modo oscuro automático (`prefers-color-scheme`) con la identidad azul
  noche/cian adaptada y contraste AA también en oscuro.
- Navegación por teclado en el lienzo: Tab llega al menú, a cada nodo y
  al panel; Enter o Espacio edita el nodo (en una fuente, ve sus datos);
  las flechas lo mueven (Mayús, de 50 en 50) y la posición se guarda;
  Suprimir elimina con confirmación; Mayús+F10 abre el menú del nodo;
  conectar sin ratón con Enter en la flecha ↓, Tab hasta el destino y
  Enter para elegir salida correcta o de error; Escape cierra de uno en
  uno (menú, selector de salida, conexión en curso, panel, conexión
  seleccionada) y el foco vuelve al nodo.
- Enlace «Saltar al contenido», etapa actual marcada para lector de
  pantalla (`aria-current`), avisos anunciados en región viva, foco
  siempre visible, texto base de 16 px, objetivos de al menos 24 px y
  respeto a `prefers-reduced-motion`.
- Estado vacío del lienzo con explicación y siguiente paso.

### Cambiado

- Contraste AA: el botón principal y la etapa activa pasan del cian de
  marca (blanco sobre `#0891b2`, 3,68:1) a `#0e7490` (5,36:1); los tipos
  de columna en cabeceras de tabla ya se leen sobre el azul noche.
- Los nodos ya no son un botón con botones dentro: son un grupo
  enfocable con nombre que incluye lo que se ve y cómo se usa.
- Catálogo de errores en lenguaje llano: sin códigos de servidor ni de
  Google en pantalla (van al registro del servidor), sin detalle crudo
  del controlador de base de datos, tipos con nombre visible («fecha y
  hora», «sí o no», «número sin decimales», «correo»), motivos con el
  formato esperado y ejemplo, duplicados que dicen qué hacer y que no
  se ha subido nada, unión sin coincidencias con la pista de espacios y
  ceros, plurales de verdad y «Quitar repetidos» en vez de «Quitar
  duplicados». «Esquema» deja de verse: se dice «columnas y tipos».
- Nada de desplazamiento automático salvo tras clic directo, y los
  avisos no tapan la ayuda.

### Notas

- Verificación con axe-core 4.14.1 sobre las 6 pantallas (proyectos,
  llegada, trabajo, salida, informes, herramientas) en claro y en
  oscuro: de 2–4 violaciones por pantalla a **0 violaciones** en las 12
  combinaciones. Quedan «incompletas» solo en el lienzo: glifos
  decorativos (iconos del menú y flecha ↓) que axe no puede juzgar por
  no ser texto; su contraste se comprobó a mano (5,36:1 en claro,
  10,67:1 en oscuro). Axe no prueba todo el WCAG 2.2 AA: falta la
  pasada con lector de pantalla (NVDA) en Windows.

## [0.5.1] - 2026-12-11

Verificación contra servidores reales de bases de datos (PostgreSQL 16,
MariaDB 10.11 como MySQL y como MariaDB, Firebird 3.0 y SQLite):
listar tablas, cargar en bruto con aviso resumen y exportar creando la
tabla, insertando y actualizando por clave, con tests en
`tests/test_bd_reales.py` que se saltan si el servidor no está.

### Corregido

- Firebird: leer una tabla guardada en minúsculas fallaba («no se ha
  podido conectar») porque el inspector buscaba el nombre en mayúsculas
  y la lectura no citaba los identificadores. Ahora el nombre se pide
  citado y la lectura cita tabla y columnas con su nombre exacto.
- Firebird: exportar creando la tabla destino fallaba («Table
  unknown») porque Firebird no ve una tabla creada en la misma
  transacción. La tabla se crea y confirma primero y el lote va
  después; si el lote falla puede quedar la tabla nueva vacía, nunca
  filas a medias.

## [0.5.0] - 2026-12-11

Informes completos: el dashboard es dinámico mientras está en la
aplicación y solo se congela al exportar una copia.

### Añadido

- Dashboard pulido: elementos generales por defecto (filas en salidas,
  fuentes, salidas, avisos y actividad reciente), informes del usuario
  como tarjetas «añadido por ti» y «＋ Añadir informe» visible.
- Añadir y editar informes sobre una Salida agrupando por uno o más
  campos, sin máximo, con las 9 medidas: contar, sumar, media, mínimo,
  máximo, distintos, primero, último y mediana. Una medida por informe.
  Sumar, media y mediana solo admiten columnas numéricas, con
  explicación en lenguaje llano si se elige una de texto.
- Gráfico de barras que acompaña a la tabla cuando la medida es
  numérica, sin bibliotecas externas; la tabla sigue presente con los
  números exactos y copiables.
- Totales coherentes al contar o sumar: los grupos cuadran con el
  total. Si hay filas apartadas en una salida de error del flujo, el
  informe lo dice en lenguaje llano en vez de cuadrar en silencio.
- Copias congeladas a archivo en los 6 formatos (CSV, XLSX, ODS, JSON,
  XML y TSV) o a base de datos reutilizando la exportación de la
  Salida: probar conexión, tabla destino existente o nueva e insertar
  o actualizar por clave. Cada copia queda registrada con fecha y
  destino; la contraseña nunca se guarda.

### Notas

- Copia a base de datos probada de verdad contra SQLite real
  (insertar y actualizar por clave). El resto de motores sigue el
  mismo camino que la exportación de la Salida, pendiente de prueba
  contra servidor real; Access solo en Windows y SAP ASE sin servidor
  de pruebas.
- Actualizar desde la 0.4 conserva los datos: no hay migración de
  esquema; los informes y copias anteriores siguen valiendo.

## [0.4.0] - 2026-12-11

Salida completa: la Salida es el punto de llegada con acciones juntas
(descargar, exportar a base de datos, añadir informe al dashboard). Nada
se limpia solo: los valores salen tal como están.

### Añadido

- Descarga en los 6 formatos: CSV, XLSX, JSON, ODS, XML y TSV. Un
  importe guardado como texto «20.00» sale «20.00» en los seis; un
  número 20.0 sale como número. Nombre de descarga seguro con acentos.
- Exportar a base de datos (las 10) desde la Salida: probar conexión
  antes de escribir, tabla destino existente o nueva (se crea con los
  tipos del esquema guardado), añadir filas o actualizar por clave
  elegida en la exportación (una o varias columnas; la clave que no
  existe se inserta) y resultado contado en lenguaje llano. Contraseña
  nunca guardada; consultas parametrizadas; escritura en transacción.
- Kit `bd-pruebas`: tabla destino `clientes_destino` en las semillas y
  en `demo-sqlite.db`, con orden de prueba insertar → actualizar.

### Notas

- Escritura probada de verdad contra SQLite real. El resto de motores
  sigue el mismo camino con cita y tipos por dialecto, pendiente de
  prueba contra servidor real con el kit; Access solo en Windows y
  SAP ASE sin servidor de pruebas.

## [0.3.0] - 2026-12-11

Lienzo completo: el menú llega a sus 35 opciones y el panel inferior ayuda
a decidir el siguiente paso. La llegada en bruto no cambia: nada se limpia
solo.

### Añadido

- 14 nodos nuevos hasta completar 14 de Limpieza, 3 de Uniones y 18 de
  Operaciones: quitar espacios dobles, quitar acentos (la ñ se conserva),
  buscar y reemplazar, eliminar filas por número, filtrar filas, extraer
  año/mes/día de una fecha, redondear, valor absoluto, invertir sí/no,
  dividir una columna en dos, unir dos columnas y columna por ejemplos.
- Ayuda en las 35 opciones: descripción y ejemplo en lenguaje llano,
  visibles en el menú y en el diálogo de cada nodo. Las columnas de los
  parámetros se filtran por tipo detectado cuando aplica.
- Sugerencias de siguiente paso en el panel inferior («¿Qué quieres hacer
  ahora?»): hasta 4, con su motivo, según los datos del nodo visto. El
  botón añade el nodo ya conectado tras el nodo visto.
- Corrección con un clic desde el aviso de tipos de la llegada y desde el
  panel de errores: «Quitar las filas con errores» y «Cambiar el tipo de
  «columna»» crean el nodo configurado desde la salida de errores, sin
  perder la rama buena.
- Columna por ejemplos: das 2 o 3 ejemplos de la columna nueva y la
  herramienta deduce la transformación (copiar, mayúsculas, concatenar,
  año/mes/día, prefijo/sufijo…); si no puede, lo dice en lenguaje llano.
  Botón «Deducir la transformación» en el diálogo.
- Deshacer y rehacer en el lienzo: 50 estados, botones y Ctrl+Z,
  Ctrl+Mayús+Z o Ctrl+Y, sin interferir al escribir en campos.

## [0.2.0] - 2026-12-11

Llegada completa: ya no solo archivos. Todo lo nuevo carga en bruto, con
aviso resumen de tipos e historial de cargas, y rechaza duplicados.

### Añadido

- Bases de datos (10): PostgreSQL, MySQL, MariaDB, SQLite, SQL Server,
  Oracle, IBM Db2, Firebird, Access y SAP ASE. Probar conexión, listar
  tablas y cargar una tabla tal cual. La contraseña nunca se guarda.
  Controladores como extras opcionales; Docker y el lanzador los instalan
  todos. Kit de servidores de prueba en `docker-compose.bd.yml` y
  `bd-pruebas/`.
- API web guiada: dirección del servicio, vista previa y clave opcional
  leída de `ETLMASTER_FUENTE_API_CLAVE` en el .env.
- Dirección web de un archivo: enlace directo a un CSV o JSON publicado,
  con autodetección de formato.
- Google Sheets con OAuth 2.0 (PKCE): conectar cuenta, «Mis hojas» o
  pegar dirección, elegir pestaña; el nombre guardado es el título real.
- Nodo de limpieza «Quitar filas con celdas vacías», distinto de «Quitar
  filas vacías»: retira las filas con al menos una celda vacía en las
  columnas comprobadas.

## [0.1.0] - 2026-12-11

Primera versión usable. La aplicación arranca vacía; los datos de ejemplo de
`src/etlmaster/examples/` se suben a mano.

### Añadido

- Proyectos locales: crear, abrir y eliminar, cada uno con sus fuentes,
  su lienzo, sus salidas y sus informes.
- Etapa de llegada: subida de archivos CSV, JSON y Excel (`.xlsx`) en bruto,
  sin limpiar ni reescribir ningún valor. Detección de tipos por columna y
  aviso resumen de los valores que no encajan con su tipo.
- Rechazo de fuentes duplicadas por nombre o por contenido dentro del mismo
  proyecto, con mensaje en lenguaje llano.
- Historial de cargas por fuente: volver a cargar una versión nueva no borra
  la anterior, y recargar el archivo idéntico a la última carga se rechaza.
- Etapa de trabajo: lienzo libre de nodos con conexiones de salida correcta
  y de error. Catálogo de acciones de limpieza (recortar espacios,
  mayúsculas y minúsculas, quitar duplicados, quitar filas vacías o con
  errores, cambiar tipo, rellenar vacíos), uniones (unir tablas, apilar,
  buscar en otra, mapear) y operaciones (seleccionar y renombrar columnas,
  calculadora, agrupar y resumir, ordenar, duplicar tabla, añadir id, añadir
  número de fila, tomar muestra). Vista previa por nodo con filas buenas,
  filas con errores y avisos.
- Etapa de salida: tablas resultado con esquema guardado (columnas y tipos),
  buscador, contador de filas y descarga en CSV, Excel y JSON.
- Etapa de informes: dashboard con elementos por defecto del proyecto e
  informes propios agrupando por uno o dos campos (contar filas o sumar un
  campo), calculados al momento y con copia congelada al exportar a CSV o
  Excel.
- Persistencia en SQLite por defecto y PostgreSQL opcional, con el flujo
  guardado en tablas normalizadas de nodos y conexiones.
- Arranque con Docker (`docker compose up --build`), con `iniciar.bat` en
  Windows o `iniciar.sh` en Linux y macOS, y con el comando `etlmaster`.
  Puerto 8103 y configuración por variables de entorno `ETLMASTER_*`.
- Datos de ejemplo para probar a mano: `clientes.csv`, `ventas_sucias.csv`,
  `pedidos.json`, `pedidos_nuevos.csv` y `ventas_grandes.csv`.

### Todavía no incluido

- Fuentes desde base de datos, API web, dirección web o Google Sheets.
- Exportación del resultado a una base de datos.
- R en tiempo de ejecución y programación automática.
