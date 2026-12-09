# Integración y ETL de datos para pyme

## Probar con interfaz

1. Clona el repositorio y entra en la carpeta.
2. Haz doble clic en `iniciar.bat` (Windows) o ejecuta `./iniciar.sh` (Linux/macOS).
   La primera vez crea el entorno, instala las dependencias, copia
   `.env.example` a `.env` y sincroniza el proyecto de ejemplo en una
   base de demo.
3. Se abre el navegador en <http://127.0.0.1:8103/>: desde ahí se crean
   proyectos, se suben archivos, se mapean sus columnas, se ejecuta la
   sincronización, se ven los datos y se construyen informes, sin
   comandos. Para parar el servidor, cierra la ventana «ETL API»
   (Windows) o pulsa Ctrl+C en la terminal (Linux/macOS).

ETL genérico: el usuario configura su tabla destino (campos con tipo,
clave de unión y regla de fusión), sube archivos CSV, JSON o Excel,
mapea sus columnas a los campos, une los datos por la clave que elija
y construye sus propios informes con un constructor (agrupar, medir,
filtrar, guardar). Los datos van a una base relacional (SQLite por
defecto, Postgres con la misma URL). Cada ejecución queda auditada y
es idempotente: reimportar los mismos datos no duplica nada.

El proyecto de ejemplo (clientes y pedidos) viene precargado para ver
cómo se configura todo: 6 clientes, 6 pedidos y 621,39 € en ventas,
con los informes de ejemplo guardados.

## Cómo funciona: el flujo

1. **Crear un proyecto y su tabla destino**: nombre y campos, cada uno
   con tipo (texto, número, fecha, sí/no), si es obligatorio, y para
   texto, formato (ninguno, email o DNI español) y para número, valor
   mínimo (por ejemplo, un importe mayor que 0). La **clave** es el
   campo (o campos) por el que se unen y deduplican los registros.
2. **Añadir archivos**: sube uno o varios archivos (CSV, JSON, Excel).
   Cada archivo muestra sus columnas y las primeras filas.
3. **Mapear columnas**: por cada archivo, elige a qué campo de la
   tabla destino va cada columna. Las columnas que no se mapean se
   ignoran y se avisa de ello. Un mismo archivo puede alimentar dos
   tablas: con un filtro (por ejemplo, la columna "tipo" = "cliente"
   o "pedido"), cada fila va a su tabla.
4. **Ejecutar**: se procesan todos los archivos en orden. El motor
   normaliza (email en minúsculas, fechas a formato único, números
   con coma decimal), valida por tipos, deduplica por la clave,
   detecta conflictos y registra los errores por fila sin bloquear
   el resto.
5. **Revisar y exportar**: tabla destino con buscador, avisos
   explicados en lenguaje normal y descarga a CSV.
6. **Informes a medida**: elige tabla, agrupa por uno o dos campos
   (las fechas se agrupan por mes), mide (recuento, suma, media,
   mínimo o máximo), filtra (igual, mayor que, entre fechas, contiene
   texto) y guarda el informe con un nombre para volver a ejecutarlo.

## Reglas de negocio

- **Normalización:** texto con espacios colapsados, email en
  minúsculas, DNI en mayúsculas sin espacios ni guiones, números con
  coma decimal, fechas ISO o DD/MM/AAAA.
- **Deduplicación:** un registro es el mismo si coincide su clave
  (uno o varios campos). La segunda vez se cuenta como duplicado y
  no se inserta de nuevo.
- **Fusión:** con "rellenar huecos" (el primer registro manda, solo
  se rellenan huecos; si un dato guardado contradice al nuevo, es un
  conflicto y no se fusiona). Con "último manda", los datos nuevos no
  vacíos sobrescriben y nunca hay conflicto por valores distintos.
- **Conflictos:** misma clave con datos distintos (con "rellenar
  huecos") no se fusiona: se registra en `conflictos` para que lo
  decida el usuario.
- **Validación:** tipos por campo (texto, número, fecha, sí/no),
  formato email o DNI, número mayor que el mínimo, campo obligatorio.
- **Idempotencia:** reimportar los mismos archivos inserta 0.
- **Auditoría:** cada ejecución guarda fuente, fechas y contadores
  (leídos, insertados, actualizados, duplicados, errores, conflictos).
- **Informes seguros:** el constructor solo genera consultas a partir
  de las elecciones del usuario (campos y operadores validados
  contra la tabla). El usuario nunca escribe SQL.

## Instalación

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # opcional, revisa los valores
```

## Uso (CLI)

```bash
# Sincronizar el proyecto de ejemplo (clientes y pedidos)
etl sincronizar

# Listar los proyectos
etl proyectos

# Ejecutar las fuentes de un proyecto (o una sola)
etl ejecutar --proyecto 1
etl ejecutar --proyecto 1 --fuente 2

# Exportar una tabla destino en CSV para hoja de cálculo
etl exportar --proyecto 1 --tabla pedidos --salida exportacion

# Ver el historial de ejecuciones
etl ejecuciones --proyecto 1
```

La base por defecto es `datos.db` (SQLite) en el directorio de trabajo.
Para Postgres: `ETL_DATABASE_URL=postgresql+psycopg://usuario:clave@localhost:5432/etl`
(exporta la variable o ponla en `.env`; el driver `psycopg` se instala aparte).

## API

```bash
uvicorn integracion_etl.api:app --reload --port 8103
# GET /                                  -> interfaz web
# POST /sincronizar                      -> atajo: ejecuta el proyecto de ejemplo
# GET /api/proyectos                     -> proyectos con sus tablas destino
# POST /api/proyectos                    -> crear un proyecto con sus tablas
# DELETE /api/proyectos/{id}             -> borrar un proyecto con sus datos
# POST /api/proyectos/{id}/tablas        -> añadir una tabla destino
# GET /api/proyectos/{id}/estado         -> resumen: registros, ejecuciones, avisos
# POST /api/proyectos/{id}/fuentes       -> subir un archivo (multipart)
# GET /api/proyectos/{id}/fuentes        -> fuentes con columnas y rutas
# PUT /api/proyectos/{id}/fuentes/{fid}/rutas -> guardar el mapeo
# POST /api/proyectos/{id}/ejecutar      -> ejecutar (o ?fuente=id)
# GET /api/proyectos/{id}/tablas/{tid}/registros  -> registros (?q=buscar)
# GET /api/proyectos/{id}/tablas/{tid}/exportar.csv
# GET /api/proyectos/{id}/ejecuciones | /conflictos | /errores
# GET /api/proyectos/{id}/informes       -> informes guardados
# POST /api/proyectos/{id}/informes      -> guardar un informe
# POST /api/proyectos/{id}/informes/ejecutar -> ejecutar sin guardar
# POST /api/proyectos/{id}/informes/{iid}/ejecutar
# GET /api/proyectos/{id}/informes/{iid}/exportar.csv
```

## Cliente API asíncrono y monitor de tareas

`ApiHttpFuenteAsync` (`fuentes.py`) es el equivalente asíncrono de
`ApiHttpFuente`: `httpx.AsyncClient` con `base_url`, token Bearer y
timeout corto (5 s). Reintenta hasta 3 veces ante errores 5xx o de red,
con espera creciente de 0,5 s, 1 s y 2 s; los errores 4xx no se
reintentan. `obtener_clientes()` y `obtener_pedidos()` se lanzan en
paralelo con `asyncio.gather` y `leer()` combina ambos con su tipo.

En 0.2.0 este adaptador no está conectado al motor genérico (esta fase
solo usa archivos y la API simulada del ejemplo); sigue en `fuentes.py`
y probado, para conectarlo cuando una fuente API real lo pida.

`MonitorTareas` (`monitor.py`) es lógica pura, sin dependencias: crea
tareas con `crear(tarea_id, descripcion, total)`, las mueve por
pendiente → en curso → completada o fallida (`iniciar`, `avanzar(n)`,
`completar`, `fallar(error)`) y `estado()` devuelve progreso (0..1),
estado actual, avanzados/total y duración en segundos.

## Exportación para hoja de cálculo

`exportar_tabla_csv(repositorio, proyecto_id, tabla, ruta)`
(`informes.py`) genera un CSV con los campos de la tabla destino,
listo para abrir en Excel o Google Sheets sin retoques. También
disponible por CLI (`etl exportar`) y por la interfaz.

## Estructura

```
src/integracion_etl/
  validaciones.py   Validación centralizada (una sola vez, aquí)
  dominio.py        Proyecto, TablaDestino, Campo, Fuente, RutaFuente,
                    InformeGuardado, Ejecucion (validados)
  puertos.py        Protocol: FuenteDatos, ApiExterna, Repositorio
  fuentes.py        Lectores CSV, JSON, Excel y API simulada (por bytes),
                    API HTTP (síncrona y asíncrona)
  persistencia.py   SQLAlchemy Core: metadatos + tablas de datos dinámicas
  servicios.py      Sincronizador genérico + proyecto de ejemplo
  monitor.py        MonitorTareas: progreso de tareas, lógica pura
  informes.py       Constructor de informes + exportación CSV
  config.py         Ajustes por entorno (pydantic-settings)
  cli.py            CLI: sincronizar, proyectos, ejecutar, exportar,
                    ejecuciones
  api.py            FastAPI + interfaz web
examples/           Datos ficticios: clientes.csv, pedidos.json, api_simulada.json
tests/              pytest (dominio genérico, mapeo, tipos, deduplicación,
                    fusión, conflictos, informes, API, CLI, cliente
                    asíncrono, monitor, exportación)
```

## Verificación

Ver `VERIFICACION.md`: venv, `pytest`, `ruff`, CLI ejecutada dos veces
sobre el ejemplo (sin duplicados), informe generado, exportación para
hoja de cálculo y pruebas del cliente asíncrono y el monitor.

## Límites conocidos

- Las fuentes son solo archivos subidos (CSV, JSON, Excel) y la API
  simulada del ejemplo. Una API real o Google Sheets serían otra
  fuente, sin tocar el motor.
- La clave de unión es la única identidad de un registro: dos filas
  con claves distintas no se detectan como el mismo aunque compartan
  otro dato (por ejemplo, mismo DNI con email distinto). Si hace falta,
  ese otro dato puede ser parte de la clave compuesta.
- El conflicto se vuelve a registrar en cada sincronización (una fila
  por ejecución); el registro no se duplica, pero el aviso sí se repite.
- Sin programación periódica: la ejecución es manual (botón o CLI).
- Los informes se calculan en Python sobre las filas de la tabla
  destino (portable entre SQLite y Postgres); para volúmenes muy
  grandes, el siguiente paso sería agregar en SQL.
