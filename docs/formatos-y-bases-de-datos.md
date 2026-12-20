# Formatos y bases de datos: matriz contrastada

Contraste final de la 0.11.6 entre lo que ETLMaster dice admitir y lo
que el código admite de verdad. Esta matriz se comprueba con tests
(`tests/test_servidor_01106.py`): las extensiones de entrada coinciden
con `EXTENSIONES_DATOS` de `formatos.py` más el ZIP contenedor, los
formatos de salida con `FORMATOS_SALIDA` de `aplicacion.py` más el PDF
de informe, y los tipos de base de datos con `TIPOS_BD` de
`bases_datos.py`. Si el código cambia y esta página no, el test falla.

## Formatos de entrada (archivo)

Todo llega en bruto, tal cual viene; la detección de tipos solo avisa.
Además de archivos se puede cargar desde una dirección web, una API
web, Google Sheets y una base de datos (abajo).

| Formato | Extensiones | Notas |
| --- | --- | --- |
| CSV | `.csv` | Separador y decimales detectados, español incluido |
| TSV | `.tsv` | Texto separado por tabuladores |
| Texto delimitado | `.txt` | Con separador, o ancho fijo definiendo columnas |
| Ancho fijo | `.dat` | Columnas definidas en pantalla |
| JSON | `.json` | Lista de objetos u objeto con una lista dentro |
| JSON por líneas | `.jsonl`, `.ndjson` | Un objeto por línea |
| XML | `.xml` | También SEPA bancario en XML |
| Excel | `.xlsx`, `.xlsm`, `.xls` | El antiguo también; varias hojas, eliges |
| LibreOffice | `.ods` | Varias hojas, eliges |
| YAML | `.yaml`, `.yml` | Lista de objetos |
| HTML | `.html`, `.htm` | Tablas de la página |
| Avro | `.avro` | Con su esquema |
| SQLite | `.sqlite`, `.db`, `.sqlite3` | Varias tablas, eliges |
| BC3 de construcción | `.bc3` | FIEBDC-3 |
| EIAC de seguros | `.eiac` | XML de mediación de seguros |
| SEPA bancario | `.sepa` | pain.001, pain.008 y camt.053 |
| Parquet | `.parquet` | Extra opcional |
| Feather / Arrow | `.feather`, `.arrow` | Extra opcional |
| ORC | `.orc` | Extra opcional |
| ZIP | `.zip` | Contenedor: eliges el archivo de datos de dentro |
| Texto comprimido | `.gz` | Formatos de texto comprimidos |

Parquet, Feather y ORC necesitan el extra opcional `parquet`
(pyarrow, pesado, fuera de la instalación base). Sin el extra, soltar
uno de esos archivos no rompe nada: la aplicación lo explica en llano
y no carga nada a medias.

## Formatos de salida

Descarga de la tabla resultado de una salida y copia congelada de un
informe. La salida lleva solo filas buenas; las que no encajan se
descargan aparte con su motivo.

| Formato | Identificador | Notas |
| --- | --- | --- |
| CSV | `csv` | Español con punto y coma, o máquina |
| Excel | `xlsx` | |
| LibreOffice | `ods` | |
| JSON | `json` | |
| XML | `xml` | |
| TSV | `tsv` | |
| JSON por líneas | `jsonl` | |
| YAML | `yaml` | |
| HTML | `html` | Tabla lista para abrir |
| SQLite | `sqlite` | Archivo con la tabla |
| Avro | `avro` | |
| Parquet | `parquet` | Extra opcional |
| Feather | `feather` | Extra opcional |
| ORC | `orc` | Extra opcional |
| PDF | `pdf` | Solo copia congelada de informe, con el origen de las cifras |

También se puede exportar una salida o una copia de informe a una
base de datos de las de abajo, con previa de impacto antes de escribir.

## Bases de datos (10 tipos, 7 probadas)

Lectura y escritura con el controlador de cada tipo, que es una
dependencia aparte: solo hace falta el del tipo que se use, y si falta
el error dice qué paquete instalar. La contraseña tecleada no se guarda
salvo que al cargar se marque guardarla como llave de la fuente (o se
guarde en Ajustes, «Llaves de fuentes»): entonces vive en el llavero del
sistema en local o cifrada por cuenta en servidor, nunca en el proyecto.
La tecleada al actualizar y la de escribir no se guardan.

Estado honesto a la 0.11.6: **7 de 10 probadas** contra servidor o
archivo real. Las otras 3 tienen el camino implementado pero un
límite declarado, sin fingir la prueba.

| Tipo | Identificador | Estado |
| --- | --- | --- |
| PostgreSQL | `postgres` | Probada contra servidor real |
| MySQL | `mysql` | Probada contra servidor real |
| MariaDB | `mariadb` | Probada contra servidor real |
| SQLite | `sqlite` | Probada (archivo) |
| Microsoft SQL Server | `sqlserver` | Probada contra servidor real, por ODBC |
| Oracle | `oracle` | Probada contra servidor real |
| Firebird | `firebird` | Probada contra servidor real |
| IBM Db2 | `db2` | **Sin probar contra servidor real**: Db2 no arranca en el entorno de desarrollo; queda el kit de prueba en un equipo con Db2. Controlador `ibm-db-sa` |
| Microsoft Access | `access` | **Límite de plataforma**: solo Windows con el Access Database Engine de Microsoft y ODBC; fuera de Windows no se puede abrir |
| SAP ASE | `sybase` | **Sin probar contra servidor real**: no hay servidor SAP ASE libre para probarlo. Va por ODBC directo, sin dialecto de SQLAlchemy |
