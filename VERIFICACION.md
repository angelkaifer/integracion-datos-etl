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

## Revisión 2026-12-09: interfaz web, lanzadores y puerto 8103

Cambios: `src/integracion_etl/interfaz.html` nuevo (una sola página
HTML/CSS/JS sin build ni dependencias externas, servida por la propia
API en `GET /`), endpoints mínimos nuevos en `api.py` y lanzadores
`iniciar.bat` (Windows) e `iniciar.sh` (Linux/macOS) en la raíz, con
puerto fijo 8103. Sin cambios en la lógica de dominio.

La interfaz permite probar todo sin comandos: botón «Sincronizar todo»
y botones por fuente (CSV, JSON, API simulada), tarjetas de estado
(clientes, pedidos, ejecuciones, conflictos, errores, última
ejecución), tablas de ventas por mes/canal, clientes nuevos por mes,
clientes, pedidos, historial de ejecuciones, conflictos y errores de
importación, y descarga de `clientes.csv` y `pedidos.csv`.

Endpoints nuevos (los demás ya existían):

- `POST /sincronizar` — sincroniza los ejemplos (las tres fuentes en
  orden, igual que `etl sincronizar`); con `?fuente=csv|json|api`
  sincroniza una sola. Devuelve el resumen por fuente. Idempotente.
- `GET /clientes`, `GET /pedidos`, `GET /errores` — listados para las
  tablas de la interfaz.
- `GET /exportar/clientes.csv`, `GET /exportar/pedidos.csv` — descarga
  CSV generado con la misma `exportar_hoja_csv` que usa la CLI.
- `GET /` — sirve `interfaz.html` (declarado en `package-data` de
  `pyproject.toml` para que viaje con el paquete).

Tests nuevos en `tests/test_interfaz.py` (8 tests, sin red, base
SQLite temporal): `GET /` sirve el HTML, `POST /sincronizar` carga
los ejemplos (csv 4, json 5, api 2 insertados; 6 clientes, 6 pedidos,
3 ejecuciones), una sola fuente, fuente desconocida da 400 sin
ejecuciones, segunda sincronización con 0 insertados, listados y
errores, informes y exportación CSV con cabeceras y 6 filas + cabecera.

```bash
.venv/bin/python -m pytest -q     # 34 passed, 1 warning (26 antes + 8 nuevos)
.venv/bin/ruff check src tests    # All checks passed!
.venv/bin/ruff format --check src tests   # 15 files already formatted
```

## Interfaz en vivo (2026-12-09, puerto 8103)

Servidor arrancado con una base vacía en `/tmp/etl-ui-verif`
(`ETL_DATABASE_URL=sqlite:////tmp/etl-ui-verif/datos.db`,
`.venv/bin/python -m uvicorn integracion_etl.api:app --host 127.0.0.1
--port 8103`) y comprobado con curl:

- `GET /` -> 200, 10230 bytes, contiene «Sincronizar todo (CSV + JSON + API)».
- `GET /estado` con la base vacía -> 200, 0 clientes, 0 pedidos, 0 ejecuciones.
- `POST /sincronizar` -> 200: csv leídos 5 insertados 4 errores 1;
  json leídos 6 insertados 5 errores 1; api leídos 5 insertados 2
  duplicados 2 conflictos 1 (los mismos contadores que la CLI).
- `GET /estado` tras sincronizar -> 200: 6 clientes, 6 pedidos,
  3 ejecuciones, 1 conflicto, 2 errores.
- `GET /informes/ventas-mes` -> 200, 6 filas (total 621,39 €).
- `GET /informes/clientes-nuevos` -> 200: 2026-01: 2, 2026-02: 2,
  2026-03: 1, sin fecha: 1.
- `GET /ejecuciones` -> 3; `GET /clientes` -> 6; `GET /pedidos` -> 6;
  `GET /errores` -> 2; `GET /conflictos` -> 1.
- `GET /exportar/clientes.csv` -> 200, cabecera
  `nombre,email,dni,telefono,fecha_alta` + 6 filas;
  `GET /exportar/pedidos.csv` -> 200, cabecera
  `id_externo,cliente_email,fecha,importe,canal,estado` + 6 filas.
- `POST /sincronizar?fuente=csv` por segunda vez -> 200, 0 insertados,
  4 duplicados, 1 error: idempotente también desde la API.

## Lanzador en vivo (2026-12-09)

`./iniciar.sh` ejecutado en el repo con `datos.db` y `.env` borrados
antes: creó la copia `.env` desde `.env.example`, instaló con
`pip install -e ".[dev]"` (todo ya satisfecho, solo el aviso
preexistente de setuptools sobre el formato de la licencia EUPL-1.2),
sincronizó los ejemplos en `datos.db` (mismos contadores que arriba)
y arrancó el servidor en el puerto 8103; `GET /` -> 200 y
`GET /estado` -> 6 clientes, 6 pedidos, 3 ejecuciones. Después de la
prueba se borraron `datos.db` y `.env` y se paró el servidor (puerto
8103 libre). `iniciar.bat` no se ha podido probar en esta VM Linux:
su lógica es la misma que `iniciar.sh` (prueba `python` y si falla
`py`, crea `.venv`, instala, copia `.env`, sincroniza solo si no
existe `datos.db`, arranca uvicorn en 8103 y abre el navegador), pero
queda pendiente probarlo con doble clic en Windows.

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

## Rediseño de la interfaz (2026-12-09)

Identidad propia: sala de control de datos. Barra de consola oscura
(azul noche #0f2233) con navegación por anclas; tira de flujo
CSV → JSON → API → base única como pieza protagonista, con los
contadores de la última pasada por fuente; cifras y datos en
monoespaciada; acento cian de flujo (#0891b2); verde solo para
"todo al día", ámbar para avisos, rojo para errores. Distinta del
proyecto 1 (azul petróleo + ámbar, serif), del 2 (papel + tinta +
sello rojo) y del 3 (pizarra oscura + naranja de cierre). Sin
dependencias externas ni CDNs; CSS/JS propios, sin build.

Qué cambió, sección por sección:
- Flujo: nodos CSV / JSON / API / base única con flechas y contadores
  de la última ejecución por fuente.
- Estado: banner de salud ("Sin sincronizar todavía" / "Todo al día" /
  "Sincronizado, con avisos que revisar") y 5 contadores; las tarjetas
  de conflictos y errores se marcan en ámbar/rojo y enlazan a Avisos.
- Sincronizar: botón grande "Sincronizar todo", botones por fuente y
  tabla de resultado; si la pasada inserta 0, el mensaje explica que
  es "Nada nuevo: todo ya estaba cargado", no un fallo.
- Datos: tablas de clientes y pedidos con buscador por texto.
- Informes: total vendido destacado (621,39 € con los ejemplos),
  ventas por mes/canal y clientes nuevos por mes.
- Avisos: explicación en lenguaje normal de qué es un conflicto
  ("no es un error tuyo") y qué es un error de importación; el
  historial de ejecuciones se mueve aquí, junto a los avisos.
- Sin cambios de endpoints ni de dominio. El test de la interfaz
  comprueba las marcas del rediseño (Centro de control, flujo,
  explicación de conflictos, mensaje "Nada nuevo").

Verificación en vivo (puerto 8143, base temporal /tmp/rediseno4.db,
servidor parado y base eliminada tras la prueba):
- `GET /` 200 con el HTML nuevo (Centro de control, Cómo fluyen los
  datos, Base única, Un conflicto no es un error tuyo, Todo al día).
- `POST /sincronizar`: csv 4 / json 5 / api 2 insertados.
- `GET /estado`: 6 clientes, 6 pedidos, 3 ejecuciones, 1 conflicto,
  2 errores.
- `GET /informes/ventas-mes`: 6 filas que suman 621,39 €.
- `GET /exportar/clientes.csv`: 200, 7 líneas (cabecera + 6 clientes).
- 2ª `POST /sincronizar`: 0 insertados en las tres fuentes
  (idempotente); el conflicto de Lucía se vuelve a registrar, como
  ya estaba documentado en las limitaciones conocidas.
- Tests: 34 passed, 0 fallos; ruff check y ruff format limpios.

Pendiente (sin probar): clic real en un navegador (verificado HTML +
endpoints con curl y TestClient); `iniciar.bat` con doble clic real
en Windows; Postgres real y Docker, como antes.

## Versión 0.2.0: ETL genérico (2026-12-09)

Cambio pedido por Angel: el ETL ya no es solo para clientes y pedidos.
Ahora el usuario configura su tabla destino, sube archivos CSV, JSON o
Excel, mapea sus columnas, une por la clave que elija y construye sus
propios informes. Plan en `workspace/your_files/plan-etl-generico.md`,
aprobado por Angel ("Adelante") con las 4 decisiones: informes guardados
con nombre sí, ambas reglas de fusión sí, solo archivos en esta fase
(la API simulada se conserva como fuente del ejemplo), ejemplo
precargado sí.

Qué cambió:
- Dominio genérico (`dominio.py`): Proyecto, TablaDestino, Campo
  (texto/numero/fecha/booleano, formato email/DNI, mínimo para numero),
  Fuente, RutaFuente (mapeo + filtro opcional por columna), InformeGuardado.
- Persistencia (`persistencia.py`): definiciones en tablas fijas
  `etl_*`; datos de cada tabla destino en una tabla real propia
  (`datos_p<proyecto>_<tabla>`), creada dinámicamente con SQLAlchemy
  Core. SQLite por defecto, Postgres con la misma URL.
- Motor genérico (`servicios.py`): mismo ciclo que antes (normalizar,
  validar por tipos, deduplicar por clave, conflictos, errores por
  fila, auditoría, idempotencia) sobre registros genéricos. Dos reglas
  de fusión: rellenar_huecos (con conflictos) y ultimo_manda.
- Fuentes por bytes (`fuentes.py`): CSV, JSON, Excel (openpyxl) y API
  simulada, con vista previa de columnas. Dependencias nuevas:
  openpyxl y python-multipart (ambas gratuitas).
- Constructor de informes (`informes.py`): agrupar por 0-2 campos
  (fechas por mes), medir (recuento, suma, media, min, max), filtrar
  (igual, distinto, mayor/menor que, entre, contiene), exportar CSV y
  guardar con nombre. Sin SQL escrito por el usuario.
- API nueva (`api.py`): proyectos, tablas, fuentes (subida multipart +
  vista previa), rutas de mapeo, ejecutar, registros, ejecuciones,
  conflictos, errores, informes (crear, ejecutar ad hoc y guardado,
  exportar, borrar). Se conserva `POST /sincronizar` como atajo del
  ejemplo. La interfaz conserva la identidad de sala de control de
  datos y se reorganiza en Proyectos → Tabla destino → Fuentes y
  mapeo → Ejecutar → Datos → Constructor de informes → Avisos.
- CLI nueva (`cli.py`): sincronizar, proyectos, ejecutar, exportar,
  ejecuciones. Se retiran importar, informar y sincronizar-api.
- Ejemplo precargado (`servicios.sembrar_ejemplo`): clientes (clave
  email) y pedidos (clave id_externo), 3 fuentes y 2 informes
  guardados (ventas por mes y canal, clientes nuevos por mes).

Cambios de comportamiento documentados (deliberados):
- Las tablas son independientes: un pedido ya no crea un cliente
  mínimo. Por eso `examples/api_simulada.json` incluye ahora
  explícitamente a "Nueva Cliente" (nueva.cliente@example.com), que
  antes solo existía como cliente mínimo creado por el pedido PED-006.
  Los resultados totales no cambian: 6 clientes, 6 pedidos, 621,39 €.
- La API simulada inserta ahora 3 registros (2 clientes + 1 pedido)
  en vez de 2 (antes el cliente de PED-006 no contaba ahí).
- La detección de conflictos es solo por clave: mismo email con DNI
  distinto sigue siendo conflicto (la clave es el email), pero mismo
  DNI con email distinto ya no se detecta como conflicto (son dos
  claves distintas). Si hace falta, el DNI puede formar parte de una
  clave compuesta.
- La sincronización asíncrona desde API real (`sincronizar_async`)
  no está conectada al motor genérico en 0.2.0; el adaptador
  `ApiHttpFuenteAsync` y `MonitorTareas` siguen en el proyecto y
  probados.
- Los informes se calculan en Python sobre las filas de la tabla
  destino (portable SQLite/Postgres); para volúmenes muy grandes, el
  siguiente paso sería agregar en SQL.

Verificación del motor (base temporal, sin interfaz):
- `POST /sincronizar` equivalente (ejecutar proyecto de ejemplo):
  CSV 4 / JSON 5 / API 3 insertados; 6 clientes, 6 pedidos,
  1 conflicto, 2 errores; informe de ventas 6 filas que suman
  621,39 €; 2ª pasada 0 insertados (idempotente).

Verificación en vivo 0.2.0 (puerto 8143, base temporal /tmp/vivo-etl.db,
servidor parado y base eliminada tras la prueba):
- `GET /` 200 con el HTML nuevo (Centro de control, Cómo fluyen los
  datos, Proyectos, Constructor de informes, Un conflicto no es un
  error tuyo).
- `GET /api/proyectos` 200: proyecto de ejemplo id 1 con tablas
  clientes y pedidos.
- `POST /sincronizar`: CSV 4 / JSON 5 / API 3 insertados; estado 6
  clientes, 6 pedidos, 3 ejecuciones, 1 conflicto, 2 errores.
- Informe guardado "Ventas por mes y canal": 6 filas que suman
  621,39 €. 2ª `POST /sincronizar`: 0 insertados.
- Proyecto nuevo "Inventario de tiendas" creado SOLO con la API (como
  haría la interfaz): tabla productos con clave compuesta
  (tienda, codigo) y regla rellenar_huecos; 3 archivos subidos (CSV
  con columna "nota" no mapeada, JSON con columna "cod" mapeada a
  "codigo", Excel con stock/disponible); ejecución: CSV 2 insertados
  (columna ignorada: nota), JSON 2 insertados, Excel 0 insertados y
  3 actualizados (rellenó los huecos de stock y disponible).
  Datos unidos: 4 productos (Sevilla A1/A2, Madrid A1/A3; Sevilla A1
  y Madrid A1 son distintos por la clave compuesta). Informe guardado
  "Precio medio por tienda": Madrid 1,05 €, Sevilla 1,15 €; exportar
  CSV 200. 2ª ejecución: 0 insertados, 7 duplicados.
- CLI: `etl sincronizar` dos veces sobre base temporal (2ª vez 0
  insertados), `etl proyectos` lista el ejemplo, `etl exportar
  --tabla pedidos` genera el CSV (6 filas).
- Tests: 28 passed, 0 fallos; ruff check y ruff format limpios.
- Interfaz verificada con TestClient (todos los literales del
  rediseño presentes) y con curl en vivo; clic real en navegador y
  doble clic real de `iniciar.bat` en Windows siguen sin probarse
  (no hay Windows en la VM), igual que Postgres real y Docker.
- Incidencia en la verificación: el primer PUT de rutas del proyecto
  de inventario se envió con el cuerpo envuelto en {"rutas": [...]}
  y devolvió 422 (el endpoint espera la lista directamente); con el
  cuerpo correcto, el mapeo se guardó. No es un fallo de la API, es
  un error en la llamada de prueba; la interfaz envía la lista.
- Limpieza: se paró un uvicorn antiguo (PID 4838, puerto 8143) que
  servía la versión 0.1.0 anterior a esta tarea; el servidor de la
  prueba en vivo se paró y se borraron las bases temporales.

Pendiente / no verificado (0.2.0):
- `docker compose up` y Postgres real, como antes.
- `iniciar.bat` con doble clic real en Windows.
- Clic real en el navegador sobre la interfaz nueva (verificados HTML
  + todos los endpoints que usa la UI, con curl y TestClient).

## Corrección 2026-12-09: editar y borrar proyectos y tablas destino

Problema reportado por Angel: la interfaz no tenía opción a editar ni
eliminar, ni las tablas destino ni los proyectos.

Qué se añadió:

- **Proyectos**: botón Editar en cada tarjeta (cambia nombre y
  descripción con el mismo formulario de creación, con Cancelar) y
  botón Borrar, que pide confirmación explicando qué se borra con él:
  sus tablas destino y sus datos, sus fuentes y mapeos, sus informes
  guardados y su historial de ejecuciones.
- **Tablas destino**: botones Editar y Borrar en cada ficha. Editar
  reutiliza el formulario de añadir tabla rellenado con la definición
  actual: cambia el nombre, añade o quita campos y cambia la clave y
  la regla de fusión. Si se quita un campo con datos o se cambia la
  clave, la interfaz avisa antes de confirmar (qué datos se pierden y
  que la nueva clave solo se aplica en las próximas ejecuciones). No se
  puede dejar la tabla sin campos ni sin clave: la API lo rechaza
  con 400. Borrar pide confirmación explicando que se borran la tabla,
  sus datos, las rutas de mapeo que la alimentan y los informes
  guardados sobre ella. Los botones de borrar van en rojo, distintos
  de los de editar.
- **API**: `PUT /api/proyectos/{id}` (nombre y descripción),
  `PUT /api/proyectos/{id}/tablas/{tabla_id}` (definición completa;
  devuelve la tabla y los avisos de lo perdido) y
  `DELETE /api/proyectos/{id}/tablas/{tabla_id}`. Errores claros: 404
  si el proyecto o la tabla no existen, 400 si la edición dejaría la
  tabla inválida (sin campos, sin clave, clave con campo inexistente,
  nombre repetido con otra tabla). Sin SQL escrito por el usuario.
- **Borrado en cascada**: al borrar una tabla se borra su tabla física
  de datos, las rutas que la alimentaban (y las fuentes que se quedan
  sin rutas) y los informes guardados sobre ella; el historial de
  ejecuciones del proyecto se conserva. Al editar una tabla, la tabla
  física se renombra si cambió el nombre, se añaden columnas para los
  campos nuevos y se eliminan las de los campos quitados; las rutas
  pierden las entradas de esos campos y los informes que los usaban se
  borran. Si se borra el proyecto de ejemplo, la interfaz queda en un
  estado válido (sin proyecto seleccionado roto, con opción de crear
  uno nuevo); el ejemplo se puede borrar como cualquier otro proyecto.

Verificación:

- Tests: 37 passed, 0 fallos (28 anteriores + 9 nuevos en
  `tests/test_edicion.py`: editar proyecto, errores 404/400, editar
  tabla con renombrado y campos, cambio de clave, tabla inválida,
  nombre repetido, borrado en cascada de tabla y de proyecto, botones
  en la interfaz); ruff check y ruff format limpios.
- En vivo (puerto 8150, base temporal, servidor parado y base borrada
  tras la prueba): proyecto de prueba creado solo con la API, CSV con
  2 registros ejecutado (2 insertados); `PUT /api/proyectos/2` cambia
  el nombre a "Prueba edición 2"; `PUT .../tablas/3` renombra la tabla
  a "articulos", añade el campo `stock`, quita `precio` y cambia la
  regla a `ultimo_manda`, con el aviso "El campo 'precio' se ha
  eliminado y se han perdido 2 valor(es)"; los 2 registros siguen ahí
  con `stock` vacío y sin `precio`; la ruta de mapeo perdió la entrada
  de `precio`. Editar una tabla inexistente da 404 y dejarla sin clave
  da 400. `DELETE /api/proyectos/2` borra el proyecto (404 después) y
  el proyecto de ejemplo sigue intacto: 6 clientes y 6 pedidos tras
  `POST /sincronizar`. La interfaz sirve los botones
  `data-editar-proyecto`, `data-editar-tabla` y `data-borrar-tabla`.
- Incidencia en la verificación: tras el primer renombrado, la caché
  de tablas físicas devolvía la tabla vieja (`no such table:
  datos_p1_productos`); se corrigió refrescando la caché con la
  definición nueva tras la transacción.
