# Verificación

Fecha: 2026-12-09. Entorno: Python 3.12.3, venv en `.venv/`, instalación
con `pip install -e ".[dev]"` (sin errores salvo un aviso de setuptools
sobre el formato de la licencia EUPL-1.2 en `pyproject.toml`, sin efecto).

## Tests y lint

```bash
.venv/bin/ruff check src tests    # All checks passed!
.venv/bin/ruff format --check src tests   # 12 files already formatted
.venv/bin/python -m pytest -q     # 16 passed
```

16 tests en `tests/test_etl.py`: validación de email/DNI, fusión de
clientes, deduplicación por email y por DNI, conflictos email/DNI en
ambos sentidos, idempotencia de pedidos, errores que no bloquean el
resto, agregaciones de informes, generación de CSV/HTML, lectura de las
tres fuentes de ejemplo, API `/estado` y CLI `sincronizar` dos veces.

Dos defectos encontrados y corregidos durante la verificación:

1. `Cliente`/`Pedido` como `@dataclass` con propiedades: los valores por
   defecto del dataclass sobrescribían las propiedades y la validación
   no se ejecutaba. Pasaron a clases normales con `__init__` que asigna
   por propiedad.
2. `ruta_ejemplos()` subía un nivel de más (`parents[3]` en vez de
   `parents[2]`): los ejemplos no se encontraban.

## CLI sobre los ejemplos (dos veces)

```bash
rm -f datos.db
.venv/bin/etl sincronizar
.venv/bin/etl sincronizar
.venv/bin/etl informar --salida informes
```

Primera sincronización:

| fuente | leídos | insertados | duplicados | errores | conflictos |
| ------ | ------ | ---------- | ---------- | ------- | ---------- |
| csv    | 5      | 4          | 0          | 1       | 0          |
| json   | 6      | 5          | 0          | 1       | 0          |
| api    | 5      | 2          | 2          | 0       | 1          |

Segunda sincronización (misma base, sin borrarla):

| fuente | leídos | insertados | duplicados | errores | conflictos |
| ------ | ------ | ---------- | ---------- | ------- | ---------- |
| csv    | 5      | 0          | 4          | 1       | 0          |
| json   | 6      | 0          | 5          | 1       | 0          |
| api    | 5      | 0          | 4          | 0       | 1          |

Estado final tras las dos pasadas: **6 clientes, 6 pedidos,
6 ejecuciones auditadas, 4 errores registrados, 2 conflictos**.
La segunda pasada inserta 0 filas: la importación es idempotente.

Los errores son intencionados en los ejemplos: un email sin formato
en `clientes.csv` y un importe negativo en `pedidos.json`. El conflicto
intencionado es Lucía Fernández: la API simulada trae su email con un
DNI distinto (`34567890V` frente a `12345678Z`).

## Informes generados

`etl informar` genera en `informes/`: `ventas_mes_canal.csv`
(6 filas, total 621,39 €), `clientes_nuevos.csv`,
`errores_importacion.csv` e `informe.html` (con los tres cuadros).

## API (comprobada con TestClient contra la misma base)

- `GET /estado` -> 200, clientes 6, pedidos 6, ejecuciones 6.
- `GET /informes/ventas-mes` -> 200, 6 filas mes/canal.
- `GET /informes/clientes-nuevos` -> 200.
- `GET /ejecuciones` -> 200, 6 ejecuciones.
- `GET /conflictos` -> 200, 2 conflictos.

## Notas

- El conflicto de Lucía se vuelve a registrar en cada sincronización
  (una fila por ejecución): el cliente no se duplica, pero el registro
  de conflicto sí se repite. Si se quiere un único conflicto por
  pareja email/DNI, hay que deduplicar la tabla `conflictos`.
- Los artefactos generados en la verificación (`datos.db`, `informes/`)
  se borraron al final; se regeneran con los comandos de arriba.
- No se ha probado contra Postgres real (no hay servidor en esta VM);
  el mismo código SQLAlchemy Core sirve con
  `ETL_DATABASE_URL=postgresql+psycopg://...` (driver `psycopg` aparte).

## Revisión 2026-12-09: cliente asíncrono, monitor y exportación

Cambios: `ApiHttpFuenteAsync` en `fuentes.py` (httpx.AsyncClient,
Bearer, timeout 5 s, hasta 3 intentos ante 5xx o error de red con
espera 0,5 s/1 s/2 s), `monitor.py` nuevo (`MonitorTareas`: crear,
iniciar, avanzar, completar, fallar, estado con progreso y duración),
`Sincronizador.sincronizar_async` en `servicios.py` (clientes y
pedidos en paralelo con `asyncio.gather`, mismo resumen auditado que
la sincronización síncrona), `exportar_hoja_csv` en `informes.py`
(`clientes.csv` y `pedidos.csv` con cabeceras para hoja de cálculo) y
subcomandos CLI `exportar` y `sincronizar-api`. Tests nuevos en
`tests/test_async_monitor.py` (sin pytest-asyncio: `asyncio.run` en
tests síncronos; HTTP simulado con `httpx.MockTransport`, sin red).

```bash
.venv/bin/python -m pytest -q     # 26 passed, 1 warning (16 antes + 10 nuevos)
.venv/bin/ruff check src tests    # All checks passed!
.venv/bin/ruff format --check src tests   # 14 files already formatted
```

Los 10 tests nuevos cubren: cliente asíncrono que combina clientes y
pedidos con su tipo, reintento ante 500 (3 intentos y éxito),
fallo tras 3 intentos ante 500, sin reintento ante 404 (1 intento),
transiciones y progreso del monitor (0,5 a mitad, 1,0 al completar),
fallo del monitor con el motivo guardado, sincronización asíncrona
con progreso registrado (4 leídos, 4 insertados, monitor completada
al 100 %), idempotencia de la segunda pasada asíncrona (0 insertados,
4 duplicados) y exportación CSV con las cabeceras correctas.

## CLI sobre los ejemplos (revisión 2026-12-09)

```bash
rm -rf /tmp/etl-verif && mkdir /tmp/etl-verif && cd /tmp/etl-verif
ETL_DATABASE_URL="sqlite:////tmp/etl-verif/datos.db"
.venv/bin/etl sincronizar
.venv/bin/etl exportar --salida exportacion
.venv/bin/etl sincronizar-api   # sin credenciales: sale con código 1
```

`etl sincronizar` da los mismos contadores que en la verificación
original (csv 4 insertados, json 5, api 2 + 1 conflicto). `etl
exportar` genera `exportacion/clientes.csv` (6 clientes + cabecera
`nombre,email,dni,telefono,fecha_alta`) y `exportacion/pedidos.csv`
(6 pedidos + cabecera
`id_externo,cliente_email,fecha,importe,canal,estado`). Sin
`ETL_API_BASE_URL` ni `ETL_API_TOKEN`, `etl sincronizar-api` no llama
a ninguna API y termina con `Falta ETL_API_BASE_URL o ETL_API_TOKEN
(ver .env.example)`, código de salida 1. El cliente asíncrono contra
una API real solo se prueba con `MockTransport` en los tests; no hay
API real disponible en esta VM.
