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
- **64 plantillas en «Todos» (43 generales por operación en llano y
  21 con el nombre de cada sector) y 304 tareas de sector
  contextualizadas** en su categoría (24 sectores), que se
  encuentran con las palabras de cada
  trabajo —«juntar dos archivos», «sin pareja», «camiones y gasoil»,
  «vecinos que no pagan», «nóminas y turnos»—: autónomo y gestoría, comercio,
  agencia, hostelería, construcción, academia y clínica,
  distribución, inmobiliaria, fábrica, seguros, energía,
  cooperativa, municipal, RRHH, transporte, alojamiento, servicios
  técnicos y administración de fincas, entre otras. Cada plantilla
  monta el flujo con huecos para tus archivos (sin datos
  precargados), guía de tres pasos e informe preparado; las de
  sector llevan además unas preguntas simples al elegirlas para
  dejarlas con tus nombres (puedes saltarlas).

Una guía paso a paso por cada sector en
[`docs/guias/`](docs/guias/README.md): las 64 plantillas base, cada
una con sus archivos, sus palabras y su informe.

## El flujo, en 6 etapas

1. **Proyectos.** «¿Qué quieres resolver hoy?»: tres caminos por
   tarea, las plantillas (Todos con las 64 base, General segunda y
   después cada sector con sus tareas), proyecto en blanco, ejemplo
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
4. **Salida e informes.** Tus resultados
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
   Corre con la aplicación abierta o con el programador en segundo
   plano sin ventana (`etlmaster programador`, hoy se arranca a mano;
   el arranque automático al iniciar sesión llegará con el
   instalador): cerrar la ventana no para las pasadas si el segundo
   plano sigue, pero hace falta el equipo encendido y tu sesión
   abierta; si a su hora no estaba en marcha ninguno de los dos y al
   volver han pasado más de 2 minutos, la vez queda omitida declarada
   en el historial, sin ejecutarse de golpe. Nunca envía correo.
   Nunca corren dos programadores a la vez sobre la misma base en
   este equipo y con tu usuario del sistema, se escriba la base
   como se escriba (también como URI `file:` de SQLite, y con base
   remota aunque cambie la credencial o la carpeta de datos); con
   base remota, desde otro equipo o con otro usuario del sistema
   esa exclusión no llega: para correr sin tu equipo está el modo
   servidor.

![Histórico mes a mes en la tarjeta de salida](docs/capturas/384-salida-historico-meses-oscuro.png)

## Formatos de archivo

**Entrada** (arrastrar a la Mesa de carga o seleccionar): Excel
(`.xlsx`, `.xls`, `.xlsm`), CSV (`.csv`), JSON (`.json`, `.jsonl`,
`.ndjson`), LibreOffice (`.ods`), texto delimitado (`.txt`, `.tsv`),
XML (`.xml`), YAML (`.yaml`, `.yml`), HTML con tablas (`.html`,
`.htm`), Avro (`.avro`), BC3 de construcción (`.bc3`),
EIAC de seguros (`.eiac`),
SEPA bancario (`.sepa`), SQLite (`.sqlite`, `.db`, `.sqlite3`),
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

La matriz completa y contrastada con el código —formatos de entrada y
salida y las 10 bases de datos con su estado honesto (7 probadas;
Db2, Access y SAP ASE con su límite declarado)— está en
[docs/formatos-y-bases-de-datos.md](docs/formatos-y-bases-de-datos.md).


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
6. En el banco de construcción de Salida e informes, construye tu resultado pieza a
   pieza (por ejemplo, «Agrupar y resumir» ventas por canal sumando el
   importe), envíalo al dashboard y en Informes exporta una copia
   congelada a CSV o a una base de datos.

## Configuración

Todo se configura por variables de entorno con el prefijo `ETLMASTER_`.
Sin tocar nada, la app escucha solo en tu equipo y guarda los datos en un
archivo SQLite local. Consulta [`.env.example`](.env.example) para la lista
comentada.

| Variable | Por defecto | Qué hace |
| --- | --- | --- |
| `ETLMASTER_HOST` | `127.0.0.1` | Dirección en la que escucha el servidor. En Docker es `0.0.0.0` dentro del contenedor y el puerto se publica solo en `127.0.0.1`. |
| `ETLMASTER_PUERTO` | `8103` | Puerto web de la aplicación. |
| `ETLMASTER_MODO_SERVIDOR` | apagado | Servicio web multi-cliente con cuentas y espacio aislado por cuenta. Ver [docs/modo-servidor.md](docs/modo-servidor.md). |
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
- [Guías por sector](docs/guias/README.md): una guía por cada una
  de las 64 plantillas base, paso a paso en llano.
- [Modelo de datos](docs/modelo-de-datos.md): las tablas internas y cómo se
  relacionan, con un ejemplo.
- [Formatos y bases de datos](docs/formatos-y-bases-de-datos.md): matriz
  contrastada con el código y estado honesto de las 10 bases de datos.
- [Modo servidor multi-cliente](docs/modo-servidor.md): cuentas,
  aislamiento, copia por cuenta y límites antes de producción pública.
- [CHANGELOG.md](CHANGELOG.md): qué trae cada versión.
- [CONTRIBUTING.md](CONTRIBUTING.md) y [SECURITY.md](SECURITY.md).

## Licencia

EUPL-1.2 (Licencia Pública de la Unión Europea). Ver [LICENSE](LICENSE).

Autor: Angel Kaifer Guzman.
