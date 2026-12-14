# Modelo de datos

Cómo guarda ETLMaster la información por dentro. La base de datos es SQLite
por defecto (un archivo local) y puede ser PostgreSQL con la variable
`ETLMASTER_DATABASE_URL`; las tablas son las mismas en ambos casos.

Dos ideas mandan en el diseño:

- **El flujo se guarda en tablas normalizadas** — una fila por nodo y una por
  conexión —, nunca como un único documento JSON. Así cada pieza se puede
  consultar, validar y migrar por separado.
- **JSON solo donde el contenido es libre por naturaleza**: los parámetros de
  un nodo (cada acción pide los suyos), el esquema de una salida, las columnas
  detectadas de una fuente y los datos de cada fila cargada, cuyas columnas
  dependen del archivo que subió el usuario.

Las fechas se guardan como texto ISO en UTC y se muestran en hora de negocio
(Europe/Madrid). Los identificadores son texto único generado por la
aplicación, salvo donde se indica autoincremental.

## Tablas

### `proyectos`

Cada proyecto es un espacio de trabajo independiente: sus fuentes, su lienzo,
sus salidas y sus informes no se mezclan con los de otro.

| Columna | Tipo | Qué es |
| --- | --- | --- |
| `id` | texto, clave primaria | Identificador del proyecto. |
| `nombre` | texto | Nombre visible, por ejemplo «Cierre mensual». |
| `creado_en` | texto ISO UTC | Cuándo se creó. |

### `fuentes`

Una fuente es un archivo que el usuario trajo a un proyecto. Guarda su
identidad y el esquema detectado, pero no las filas: esas viven en las cargas.

| Columna | Tipo | Qué es |
| --- | --- | --- |
| `id` | texto, clave primaria | Identificador de la fuente. |
| `proyecto_id` | texto, clave ajena → `proyectos.id` | Proyecto al que pertenece. |
| `nombre` | texto | Nombre del archivo, por ejemplo `clientes.csv`. Único dentro del proyecto. |
| `tipo_archivo` | texto | `csv`, `json` o `xlsx`. |
| `huella_sha256` | texto | Huella del contenido; detecta el mismo archivo subido con otro nombre. |
| `columnas_json` | JSON | Columnas detectadas: lista de `{nombre, tipo}`. Tipos: `texto`, `entero`, `numero`, `fecha`, `fecha_hora`, `hora`, `si_no`, `email`, `url`. |
| `creado_en` | texto ISO UTC | Cuándo se subió por primera vez. |

### `cargas`

Cada vez que una fuente se carga (la primera subida y cada recarga) queda una
carga en su historial. La carga vigente es la más reciente; las anteriores se
conservan y no se borran al recargar.

| Columna | Tipo | Qué es |
| --- | --- | --- |
| `id` | texto, clave primaria | Identificador de la carga. |
| `fuente_id` | texto, clave ajena → `fuentes.id` | Fuente cargada. |
| `fecha` | texto ISO UTC | Cuándo se hizo esta carga. |
| `num_filas` | entero | Filas que trajo el archivo. |
| `aviso_total` | entero | Valores que no encajan con el tipo detectado de su columna. Es un aviso, no un error: las filas se guardan igual, en bruto. |

### `filas_cargadas`

Las filas de cada carga, tal cual llegaron: sin recortar espacios, sin
convertir tipos y sin descartar ninguna. La corrección ocurre después, en el
lienzo.

| Columna | Tipo | Qué es |
| --- | --- | --- |
| `id` | entero autoincremental, clave primaria | Identificador de la fila guardada. |
| `carga_id` | texto, clave ajena → `cargas.id` | Carga a la que pertenece. |
| `orden` | entero | Posición de la fila en el archivo original. |
| `datos_json` | JSON | La fila como objeto columna → valor en bruto (`texto`, número, sí/no o vacío). |

### `nodos`

Los nodos del lienzo de un proyecto. Hay tres tipos: `fuente` (trae los datos
de una fuente), `accion` (limpieza, unión u operación) y `salida` (tabla
resultado).

| Columna | Tipo | Qué es |
| --- | --- | --- |
| `id` | texto, clave primaria | Identificador del nodo. |
| `proyecto_id` | texto, clave ajena → `proyectos.id` | Proyecto del lienzo. |
| `tipo` | texto | `fuente`, `accion` o `salida`. |
| `accion` | texto, puede ser nulo | Acción del catálogo si `tipo` es `accion` (por ejemplo `recortar_espacios`); nulo en los demás. |
| `fuente_id` | texto, clave ajena → `fuentes.id`, puede ser nulo | Fuente que alimenta el nodo si `tipo` es `fuente`; nulo en los demás. |
| `nombre` | texto | Nombre visible en el lienzo. En las salidas es único dentro del proyecto. |
| `parametros_json` | JSON | Parámetros de la acción, según su esquema (columna elegida, modo, asignaciones…). |
| `x`, `y` | número | Posición del nodo en el lienzo. |

### `conexiones`

Las flechas del lienzo. Cada conexión lleva la salida correcta (las filas
buenas) o la salida de error (las filas con errores) de un nodo a una entrada
de otro. Las acciones de unión tienen dos entradas: el puerto `0` es la
principal y el `1` la secundaria.

| Columna | Tipo | Qué es |
| --- | --- | --- |
| `id` | texto, clave primaria | Identificador de la conexión. |
| `proyecto_id` | texto, clave ajena → `proyectos.id` | Proyecto del lienzo. |
| `origen_id` | texto, clave ajena → `nodos.id` | Nodo del que sale. |
| `destino_id` | texto, clave ajena → `nodos.id` | Nodo al que entra. |
| `salida` | texto | `correcta` o `error`. |
| `puerto` | entero | Entrada del destino: `0` principal, `1` secundaria. |

### `salidas`

La tabla resultado de cada nodo de salida, con su esquema guardado para poder
mostrarlo y usarlo (por ejemplo, al crear un informe) sin ejecutar el flujo.
Las filas resultado no se guardan: se calculan ejecutando el flujo, así
siempre reflejan los datos y las acciones actuales.

| Columna | Tipo | Qué es |
| --- | --- | --- |
| `id` | texto, clave primaria | Identificador de la salida. |
| `proyecto_id` | texto, clave ajena → `proyectos.id` | Proyecto al que pertenece. |
| `nodo_id` | texto | Nodo de salida del lienzo que la produce. |
| `nombre` | texto | Nombre visible de la tabla resultado. |
| `esquema_json` | JSON | Columnas y tipos resultantes: lista de `{nombre, tipo}`. Se refresca al guardar el flujo. |

### `informes`

Un elemento del dashboard sobre una salida. Hay tres tipos: `informe`
agrupa por uno o más campos y calcula una de las 9 medidas (contar, sumar,
media, mínimo, máximo, distintos, primero, último o mediana);
`estadistica` resume una columna numérica en Python (media, mediana,
desviación, cuartiles, atípicos); `r` calcula mediana por grupo y atípicos
con R en tiempo de ejecución. No guarda su tabla: se calcula al momento
cada vez que se ve el dashboard, para que siempre esté al día. El esquema
se versiona con Alembic (`src/etlmaster/migraciones/`): la app migra al
arrancar conservando los datos.

| Columna | Tipo | Qué es |
| --- | --- | --- |
| `id` | texto, clave primaria | Identificador del informe. |
| `proyecto_id` | texto, clave ajena → `proyectos.id` | Proyecto del dashboard. |
| `salida_id` | texto, clave ajena → `salidas.id` | Salida sobre la que se calcula. |
| `nombre` | texto | Nombre visible en el dashboard. |
| `agrupar_json` | JSON | Campos de agrupación: uno o más en `informe`, el campo de grupo en `r`, ninguno en `estadistica`. |
| `medida` | texto | Una de las 9 medidas, `resumen` o `analisis_r` según el tipo. |
| `campo_medida` | texto, puede ser nulo | Campo medido; nulo solo si `medida` es `contar`. |
| `creado_en` | texto ISO UTC | Cuándo se añadió al dashboard. |
| `tipo` | texto | `informe`, `estadistica` o `r`. |
| `parametros_json` | JSON | Parámetros extra del elemento. |

### `copias_informe`

Al exportar un informe, su tabla se congela en una copia con fecha y destino:
es la constancia de lo que se entregó, aunque después cambien los datos o el
flujo.

| Columna | Tipo | Qué es |
| --- | --- | --- |
| `id` | texto, clave primaria | Identificador de la copia. |
| `informe_id` | texto, clave ajena → `informes.id` | Informe exportado. |
| `fecha` | texto ISO UTC | Cuándo se exportó. |
| `destino` | texto | A dónde fue, por ejemplo «archivo CSV» o «base de datos SQLite · tabla «ventas»». |
| `formato` | texto | Uno de los formatos de archivo de la copia (PDF, CSV, XLSX, ODS, JSON, XML, TSV, JSONL, YAML, HTML, SQLite, Avro, Parquet, Feather u ORC) o `base_datos`. |
| `datos_json` | JSON | La tabla del informe tal como se exportó. |

### `actividad`

Registro breve de lo que ha pasado en el proyecto (fuente subida, informe
creado…), para mostrar la actividad reciente en el dashboard.

| Columna | Tipo | Qué es |
| --- | --- | --- |
| `id` | entero autoincremental, clave primaria | Identificador del apunte. |
| `proyecto_id` | texto, clave ajena → `proyectos.id` | Proyecto del apunte. |
| `fecha` | texto ISO UTC | Cuándo ocurrió. |
| `texto` | texto | Qué ocurrió, en lenguaje llano. |

## Relaciones

```text
proyectos 1 ──< fuentes 1 ──< cargas 1 ──< filas_cargadas
proyectos 1 ──< nodos ──< conexiones >── nodos        (origen y destino)
fuentes   1 ──< nodos                                (nodos de tipo fuente)
proyectos 1 ──< salidas                              (cada una, de un nodo salida)
proyectos 1 ──< informes >── 1 salidas
informes  1 ──< copias_informe
proyectos 1 ──< actividad
```

Borrar un proyecto borra todo lo suyo en una sola transacción. Borrar una
fuente borra sus cargas y filas, y también su nodo del lienzo con las
conexiones que lo tocaban. Las claves ajenas llevan borrado en cascada donde
aplica, para que no queden filas huérfanas.

## Ejemplo concreto

Proyecto «Cierre mensual». El usuario sube `clientes.csv` (5 clientes) y, una
semana después, vuelve a cargar la misma fuente con el archivo actualizado
(6 clientes). Esto es lo que queda guardado:

- `proyectos`: una fila, «Cierre mensual».
- `fuentes`: una fila, `clientes.csv`, tipo `csv`, con su huella y las
  columnas detectadas: `nombre` (texto), `email` (email), `dni` (texto),
  `telefono` (texto) y `fecha_alta` (fecha).
- `cargas`: **dos** filas para esa fuente — el historial completo. La primera
  con 5 filas y la segunda con 6; la vigente es la segunda. Si el usuario
  intentara recargar exactamente el mismo archivo que la última carga, la app
  lo rechazaría por idéntico, y si subiera `clientes.csv` como fuente nueva,
  lo rechazaría por nombre duplicado.
- `filas_cargadas`: 5 filas colgando de la primera carga y 6 de la segunda,
  cada una en bruto y en su orden original. Nada se ha limpiado al cargar.
- `nodos`: un nodo de tipo `fuente` apuntando a `clientes.csv`, creado al
  subirla. El usuario añade una acción «recortar espacios», un nodo de salida
  «Clientes limpios» y las conexiones entre ellos: tres nodos y dos conexiones
  más en sus tablas.
- `salidas`: una fila, «Clientes limpios», con el esquema resultante guardado.
  Sus filas no se almacenan: se calculan al ejecutar el flujo sobre la carga
  vigente.
- `informes`: el usuario añade «Clientes por mes de alta» agrupando la salida
  por `fecha_alta` y contando filas. Al exportarlo a CSV queda una fila en
  `copias_informe` con la fecha, el destino «archivo CSV» y la tabla
  congelada.
- `actividad`: apuntes como «Se ha subido la fuente clientes.csv» y «Se ha
  creado el informe Clientes por mes de alta», con sus fechas.
