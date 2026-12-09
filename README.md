# Integración y ETL de datos para pyme

## Probar con interfaz

1. Clona el repositorio y entra en la carpeta.
2. Haz doble clic en `iniciar.bat` (Windows) o ejecuta `./iniciar.sh` (Linux/macOS).
   La primera vez crea el entorno, instala las dependencias, copia
   `.env.example` a `.env` y sincroniza los ejemplos en una base de demo.
3. Se abre el navegador en <http://127.0.0.1:8103/>: desde ahí se
   sincroniza, se ve el estado, los informes, el historial y se descargan
   los CSV, sin comandos. Para parar el servidor, cierra la ventana
   «ETL API» (Windows) o pulsa Ctrl+C en la terminal (Linux/macOS).

Sincronizador de datos: lee clientes y pedidos desde CSV, JSON y una API
externa, los normaliza, deduplica por email/DNI, valida, carga en una base
relacional (SQLite por defecto, Postgres con la misma URL) y genera informes
de ventas por mes/canal, clientes nuevos y errores de importación, en CSV y
HTML. Cada sincronización queda auditada y es idempotente: reimportar los
mismos datos no duplica nada.

La API real tiene también cliente asíncrono (`ApiHttpFuenteAsync`, con
reintentos ante errores 5xx o de red) y un monitor de tareas
(`MonitorTareas`) que sigue el progreso de cada sincronización. Los datos
se pueden exportar en CSV listos para abrir en una hoja de cálculo.

## Instalación

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # opcional, revisa los valores
```

## Uso (CLI)

```bash
# Importar una fuente
etl importar --fuente csv --archivo examples/clientes.csv
etl importar --fuente json --archivo examples/pedidos.json
etl importar --fuente api --archivo examples/api_simulada.json

# Sincronizar todas las fuentes de examples/ de una vez
etl sincronizar

# Sincronizar desde la API real (ETL_API_BASE_URL y ETL_API_TOKEN en .env)
# Cliente asíncrono: clientes y pedidos en paralelo, con monitor de progreso
etl sincronizar-api

# Generar informes (CSV + HTML) en informes/
etl informar --salida informes

# Exportar clientes y pedidos en CSV para hoja de cálculo (exportacion/)
etl exportar --salida exportacion

# Ver el historial de ejecuciones
etl ejecuciones
```

La base por defecto es `datos.db` (SQLite) en el directorio de trabajo.
Para Postgres: `ETL_DATABASE_URL=postgresql+psycopg://usuario:clave@localhost:5432/etl`
(exporta la variable o ponla en `.env`; el driver `psycopg` se instala aparte).

## API

```bash
uvicorn integracion_etl.api:app --reload --port 8103
# GET /                    -> interfaz web (sincronizar, estado, informes, exportar)
# POST /sincronizar        -> sincroniza los ejemplos (o ?fuente=csv|json|api)
# GET /estado      -> resumen: clientes, pedidos, última ejecución
# GET /clientes / GET /pedidos / GET /errores
# GET /exportar/clientes.csv / GET /exportar/pedidos.csv
# GET /informes/ventas-mes        -> ventas por mes y canal (JSON)
# GET /informes/clientes-nuevos   -> clientes nuevos por mes (JSON)
# GET /ejecuciones                -> historial auditado
# GET /conflictos                 -> conflictos detectados
```

## Cliente API asíncrono y monitor de tareas

`ApiHttpFuenteAsync` (`fuentes.py`) es el equivalente asíncrono de
`ApiHttpFuente`: `httpx.AsyncClient` con `base_url`, token Bearer y
timeout corto (5 s). Reintenta hasta 3 veces ante errores 5xx o de red,
con espera creciente de 0,5 s, 1 s y 2 s; los errores 4xx no se
reintentan. `obtener_clientes()` y `obtener_pedidos()` se lanzan en
paralelo con `asyncio.gather` y `leer()` combina ambos con su tipo.

`MonitorTareas` (`monitor.py`) es lógica pura, sin dependencias: crea
tareas con `crear(tarea_id, descripcion, total)`, las mueve por
pendiente → en curso → completada o fallida (`iniciar`, `avanzar(n)`,
`completar`, `fallar(error)`) y `estado()` devuelve progreso (0..1),
estado actual, avanzados/total y duración en segundos. La
sincronización asíncrona (`Sincronizador.sincronizar_async` en
`servicios.py`) obtiene clientes y pedidos en paralelo, registra el
progreso en el monitor y devuelve la misma auditoría
(insertados/actualizados/conflictos) que la sincronización síncrona.

```python
import asyncio
from integracion_etl.fuentes import ApiHttpFuenteAsync
from integracion_etl.monitor import MonitorTareas
from integracion_etl.servicios import Sincronizador

fuente = ApiHttpFuenteAsync("https://api.example.com", "token")
monitor = MonitorTareas()
ejecucion = asyncio.run(
    Sincronizador(repo).sincronizar_async(fuente, monitor=monitor)
)
print(monitor.estado("sincronizacion"))
```

## Exportación para hoja de cálculo

`exportar_hoja_csv(ruta, clientes, pedidos)` (`informes.py`) genera en
el directorio indicado dos CSV con cabeceras claras, listos para abrir
en Excel o Google Sheets sin retoques:

- `clientes.csv`: `nombre, email, dni, telefono, fecha_alta`
- `pedidos.csv`: `id_externo, cliente_email, fecha, importe, canal, estado`

También disponible por CLI: `etl exportar --salida exportacion`.

## Reglas de negocio

- **Normalización:** email en minúsculas sin espacios, DNI en mayúsculas
  sin espacios ni guiones, nombres con espacios colapsados.
- **Deduplicación:** un cliente es el mismo si coincide el email o el DNI.
  El primer registro gana; los siguientes actualizan solo campos vacíos.
- **Conflictos:** mismo email con DNI distinto (o viceversa) no se fusiona:
  se registra en `conflictos` y el registro se rechaza.
- **Validación:** email con formato válido, DNI español con letra de
  control, importe > 0, fecha ISO válida, canal de la lista cerrada
  (`web`, `tienda`, `telefono`, `marketplace`).
- **Idempotencia:** cada pedido tiene `id_externo` único por fuente;
  reimportarlo se cuenta como duplicado y no se inserta de nuevo.
- **Auditoría:** cada ejecución guarda fuente, fechas, contadores
  (leídos, insertados, actualizados, duplicados, errores, conflictos).

## Estructura

```
src/integracion_etl/
  validaciones.py   Validación centralizada (una sola vez, aquí)
  dominio.py        Cliente, Pedido, Ejecucion (dataclasses validados)
  puertos.py        Protocol: FuenteDatos, ApiExterna, Repositorio
  fuentes.py        CSV, JSON, API simulada y API HTTP (síncrona y asíncrona)
  persistencia.py   SQLAlchemy Core: tablas y repositorio
  servicios.py      Sincronizador: normaliza, deduplica, audita (sync y async)
  monitor.py        MonitorTareas: progreso de tareas, lógica pura
  informes.py       Agregaciones + salida CSV, HTML y exportación para hojas
  config.py         Ajustes por entorno (pydantic-settings)
  cli.py            CLI: importar, sincronizar, sincronizar-api, informar,
                    exportar, ejecuciones
  api.py            FastAPI mínima de consulta
examples/           Datos ficticios: clientes.csv, pedidos.json, api_simulada.json
tests/              pytest (dominio, deduplicación, idempotencia, informes,
                    API, CLI, cliente asíncrono, monitor, exportación)
```

## Verificación

Ver `VERIFICACION.md`: venv, `pytest`, `ruff`, CLI ejecutada dos veces
sobre los ejemplos (sin duplicados), informe generado, exportación para
hoja de cálculo y pruebas del cliente asíncrono y el monitor.
