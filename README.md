# ETLMaster

Herramienta web local para traer datos tal cual vienen, trabajarlos en un
lienzo visual, exportar el resultado y generar informes. Pensada para quien
hoy pelea con hojas de cálculo a mano: sin programar, en español llano y con
los datos en tu propio equipo.

La aplicación arranca vacía, sin proyectos ni datos precargados. Todo lo que
ves lo has subido tú.

## El flujo, en 4 etapas

1. **Llegada de datos.** Traes tus datos tal cual vienen: archivos
   (Excel, CSV, JSON, LibreOffice, texto, XML y muchos más; ver
   «Formatos de archivo»), una tabla de una de las 10 bases de datos
   (PostgreSQL, MySQL, MariaDB, SQLite, SQL Server, Oracle, IBM Db2,
   Firebird, Access y SAP ASE), una API web, la dirección web de un
   archivo o una hoja de Google Sheets. Aquí no se limpia nada: cada fila se guarda en bruto, con sus
   espacios, sus fechas raras y sus errores. Solo se detectan los tipos de
   cada columna y se avisa, a modo de resumen, de los valores que no encajan
   (por ejemplo un importe que dice «NO ES UN NÚMERO»). Si subes dos veces el
   mismo archivo, o uno con el mismo nombre, la app lo rechaza y te lo dice.
   Cada fuente guarda su historial de cargas: puedes volver a cargar una
   versión nueva sin perder la anterior.
2. **Trabajo con los datos.** Un lienzo donde conectas nodos: la fuente, las
   acciones (limpieza, uniones y operaciones) y la salida. Cada nodo separa
   las filas buenas de las filas con errores, para que veas exactamente qué
   falla y por qué, sin perder ninguna fila por el camino.
3. **Salida de datos.** Cada nodo de salida es una tabla resultado con su
   esquema (columnas y tipos). Puedes verla, buscar en ella y descargarla
   en los formatos de «Formatos de archivo».
4. **Informes.** Un dashboard con los totales del proyecto y los informes
   que añadas: agrupar por uno o más campos de una salida, sin máximo, con
   9 medidas (contar, sumar, media, mínimo, máximo, distintos, primero,
   último y mediana), gráfico de barras junto a la tabla y total que cuadra
   con los grupos. El informe se calcula al momento; al exportar una copia
   a archivo o a base de datos se congela con fecha y destino, para que
   quede constancia de lo que se entregó.

## Cómo probarlo

Elige **una** de las dos vías. No arranques las dos a la vez: ambas usan el
puerto **8103** y la segunda fallará porque el puerto ya estará ocupado.

### Con Docker (recomendado si ya lo tienes)

```bash
docker compose up --build
```

Y abre <http://127.0.0.1:8103/>. Los datos se guardan en el volumen de Docker
`datos`, así que sobreviven a parar y volver a arrancar el contenedor. Para
detenerlo, `Ctrl+C` y luego `docker compose down` (sin `-v`, que borraría el
volumen con tus datos).

### Sin Docker, en tu equipo

- **Windows:** doble clic en `iniciar.bat`. Detecta tu Python, crea el
  entorno virtual `.venv` si falta, instala el paquete, abre el navegador y
  arranca el servidor. Necesitas Python 3.12 o posterior instalado desde
  [python.org](https://www.python.org/downloads/); el propio script te
  explica qué hacer si solo tienes el alias de la Microsoft Store.
- **Linux o macOS:** `./iniciar.sh`, con el mismo comportamiento.

En ambos casos la app queda en <http://127.0.0.1:8103/> y se detiene con
`Ctrl+C` en su ventana.

### A mano (si ya tienes el paquete instalado)

```bash
etlmaster
# o, equivalente:
python -m etlmaster.cli
```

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

**Salida** (descarga de la tabla resultado, de las filas que no han pasado a la salida y
de la copia de un informe): CSV, Excel (`.xlsx`), LibreOffice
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
| `pedidos_nuevos.csv` | Pedidos nuevos con otras columnas, para mapear o apilar. |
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
6. En informes, añade un informe sobre esa salida (por ejemplo, ventas por
   canal sumando el importe), mira el gráfico junto a la tabla y exporta una
   copia congelada a CSV o a una base de datos.

## Estado de la versión 0.7

Esto es una primera versión usable, no el producto terminado. Siendo honestos:

**Incluye**

- Proyectos locales, con fuentes desde archivos (ver «Formatos de
  archivo»), bases
  de datos (las 10), API web, dirección web de un archivo y Google Sheets.
  Kit de servidores de prueba en `docker-compose.bd.yml` y `bd-pruebas/`.
- Carga en bruto con detección de tipos, aviso de valores que no encajan,
  rechazo de duplicados e historial de cargas por fuente.
- Lienzo de nodos con acciones de limpieza, uniones y operaciones, salida
  correcta y salida de error por nodo, y vista previa de cada paso.
- Salidas con esquema guardado, buscador, descarga en 14 formatos y
  exportación a base de datos.
- Dashboard con elementos por defecto e informes agrupados por uno o más
  campos con 9 medidas, gráfico de barras, edición y copias congeladas a
  archivo o base de datos con fecha y destino.
- Resumen estadístico de una columna numérica en Python (pandas/numpy):
  media, mediana, desviación típica, cuartiles y valores atípicos.
- Análisis con R en tiempo de ejecución por `Rscript` (mediana por grupo
  y valores atípicos): detección al primer uso, instalación guiada con
  consentimiento, biblioteca de paquetes propia con versiones fijadas y
  estado en lenguaje llano en Herramientas. El dashboard funciona
  perfecto sin R; si R falta o falla, solo falla ese elemento. Probado
  contra R real en Linux; en Windows queda por probar.
- Accesibilidad WCAG 2.2 AA verificada con axe-core, modo oscuro
  automático y lienzo por teclado.
- Migraciones versionadas con Alembic, aplicadas al arrancar conservando
  los datos (también a mano con `etlmaster migrar`).
- Arranque con Docker o con script, y configuración por entorno.

**Todavía no incluye**

- Programación automática de cargas o ejecuciones.

**Bases de datos probadas contra servidor real** (2026-12-11, lectura en
bruto con aviso resumen y escritura creando tabla, insertando y
actualizando por clave; tests en `tests/test_bd_reales.py`):

| Base de datos | Lectura | Escritura |
| --- | --- | --- |
| PostgreSQL 16 | Probada | Probada |
| MySQL (servidor MariaDB 10.11) | Probada | Probada |
| MariaDB 10.11 | Probada | Probada |
| Firebird 3.0 | Probada | Probada |
| SQLite | Probada | Probada |
| SQL Server 2025 | Probada | Probada |
| Oracle Database Free 23ai | Probada | Probada |
| IBM Db2 | Sin servidor real | Sin servidor real |
| SAP ASE | Sin servidor real | Sin servidor real |
| Access | Solo Windows | Solo Windows |

Db2 y SAP ASE siguen el mismo camino genérico con cita y tipos por
dialecto, pero no se han probado contra un servidor real: el instalador
de Db2 Community exige cuenta IBMid y la edición Developer de SAP ASE
se retiró en 2017 (la prueba actual exige registro en SAP), así que no
hay descarga sin cuenta (comprobado el 2026-12-11; el kit
`docker-compose.bd.yml` y `bd-pruebas/` sirve para probarlos con
Docker). Access necesita el controlador del fabricante, que solo existe
para Windows. En Firebird, el usuario que exporta creando tabla nueva
necesita permiso de crear tablas en esa base (`GRANT CREATE TABLE`).
En Oracle, el nombre de base de datos es el nombre de servicio
(FREEPDB1, XEPDB1…).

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

- [Modelo de datos](docs/modelo-de-datos.md): las tablas internas y cómo se
  relacionan, con un ejemplo.
- [CHANGELOG.md](CHANGELOG.md): qué trae cada versión.
- [CONTRIBUTING.md](CONTRIBUTING.md) y [SECURITY.md](SECURITY.md).

## Licencia

EUPL-1.2 (Licencia Pública de la Unión Europea). Ver [LICENSE](LICENSE).

Autor: Angel Kaifer Guzman.
