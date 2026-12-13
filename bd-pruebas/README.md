# Bases de datos de pruebas

Servidores de demostración para probar que la app conecta de verdad
a cada tipo de base de datos. Cada uno lleva la tabla `clientes` con
3 filas (Ana Ruiz, Bruno Gil, Carmen Paz) para la llegada y la tabla
`clientes_destino` vacía (mismas columnas `id`, `nombre`, `email`,
con `email` único) para probar la exportación desde la Salida. Las
credenciales son solo para pruebas en local, no son secretos.

## Arrancar

Desde la carpeta del proyecto, junto al compose principal:

```powershell
docker compose -f docker-compose.yml -f docker-compose.bd.yml up -d --build
```

Cada servicio se puede arrancar por separado, por ejemplo solo
MariaDB y Firebird:

```powershell
docker compose -f docker-compose.yml -f docker-compose.bd.yml up -d mariadb firebird
```

Oracle y Db2 descargan imágenes grandes y tardan varios minutos la
primera vez; arráncalos solo cuando los vayas a probar. Para parar
todo: `docker compose -f docker-compose.yml -f docker-compose.bd.yml down`
(los datos se guardan en volúmenes; para borrarlos, añade `-v`).

## Qué poner en el formulario de la app

La app corre dentro de Docker, así que el **servidor es el nombre
del servicio** (no `localhost`). Si corres la app con `iniciar.bat`
en Windows, el servidor es `localhost` y el puerto es el publicado
(columna «Puerto en el PC»).

| Tipo | Servidor (app en Docker) | Puerto | Base de datos | Usuario | Contraseña |
|---|---|---|---|---|---|
| PostgreSQL | `postgres` | 5432 (5433 en el PC) | `etl` | `etl` | `etl` |
| MySQL | el tuyo | 3306 | la tuya | el tuyo | la tuya |
| MariaDB | `mariadb` | 3306 (3307 en el PC) | `demo` | `demo` | `demo` |
| SQLite | archivo: ruta de `demo-sqlite.db` en tu PC (tarjeta Base de datos) | — | la ruta | — | — |
| SQL Server | `sqlserver` | 1433 | `demo` | `sa` | `Demo1234!` |
| Oracle | `oracle` | 1521 | `XEPDB1` | `demo` | `demo` |
| IBM Db2 | `db2` | 50000 | `demo` | `db2inst1` | `demo1234` |
| Firebird | `firebird` | 3050 | `/firebird/data/demo.fdb` | `demo` | `demo` |
| Access | solo en Windows, con un archivo `.accdb` o `.mdb` | — | — | — | — |
| SAP ASE | sin servidor de pruebas (ver abajo) | 5000 | `demo` | `sa` | la que pongas |

MySQL no está en el compose porque Angel ya tiene uno para probar.
Si tu MySQL corre en tu PC (no en Docker), desde la app en Docker
el servidor es `host.docker.internal` con el puerto 3306.

## Sembrar las tablas `clientes` y `clientes_destino`

PostgreSQL y MariaDB la siembran solas al arrancar (script en
`/docker-entrypoint-initdb.d`). Para las demás, una vez el servicio
esté en marcha:

```powershell

# SQL Server
docker compose -f docker-compose.yml -f docker-compose.bd.yml exec sqlserver /opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "Demo1234!" -C -i /semilla/semilla-sqlserver.sql

# Oracle (espera 2-3 minutos a que arranque; la semilla va como SYSDBA)
docker compose -f docker-compose.yml -f docker-compose.bd.yml exec oracle sqlplus -S sys/demo1234@//localhost:1521/XE as sysdba @/semilla/semilla-oracle.sql

# Firebird (ruta completa: en la imagen jacobalberty/firebird:3.0
# el cliente se llama isql, vive en /usr/local/firebird/bin y ese
# directorio no está en el PATH del contenedor; no existe isql-fb)
docker compose -f docker-compose.yml -f docker-compose.bd.yml exec firebird /usr/local/firebird/bin/isql -user sysdba -password masterkey localhost:/firebird/data/demo.fdb -i /semilla/semilla-firebird.sql

# Db2 (espera varios minutos a que arranque)
docker compose -f docker-compose.yml -f docker-compose.bd.yml exec db2 su - db2inst1 -c "db2 -tvf /semilla/semilla-db2.sql"
```

## Probar la exportación a base de datos (etapa Salida)

En la pantalla de Salida, «Exportar a base de datos» usa los mismos
valores de conexión de la tabla de arriba (tipo, servidor, puerto,
base de datos, usuario y contraseña de demo de cada servidor; en
SQLite, la ruta de `demo-sqlite.db`). La tabla destino de prueba es
`clientes_destino` y la clave sugerida es `email`. La salida que
exportes debe tener las columnas `id`, `nombre` y `email`: por
ejemplo, carga `clientes` en la llegada y lleva esa tabla a una
salida sin cambiar las columnas.

Orden de prueba, primero insertar y después actualizar:

1. **Añadir filas.** En la Salida, rellena la conexión, pulsa
   «Probar conexión», elige la tabla destino `clientes_destino`,
   deja marcado «Añadir filas» y pulsa «Exportar». Como la tabla
   destino empieza vacía, lo esperado es que se inserten las 3
   filas de `clientes` y no se actualice ninguna.
2. **Actualizar por clave.** Exporta otra vez a la misma tabla,
   ahora con «Actualizar por clave» y la columna `email` marcada
   como clave. Con la misma salida, lo esperado es 0 filas
   insertadas y 3 actualizadas. Para ver las dos cosas a la vez,
   añade antes una fila nueva a la salida (o borra una fila de
   `clientes_destino` en la base de datos): la fila nueva se
   insertará y las demás se actualizarán.

Cosas a tener en cuenta:

- Repetir «Añadir filas» sobre una `clientes_destino` que ya tiene
  esas filas puede dar error por `id` o `email` repetidos; para
  repetir la exportación usa «Actualizar por clave».
- También puedes probar la opción «Crear una tabla nueva…» del
  desplegable de tabla destino, con el nombre que quieras.
- PostgreSQL y MariaDB solo ejecutan la semilla la primera vez que
  se crea el volumen. Si tu volumen ya existía de antes, la tabla
  `clientes_destino` no aparecerá sola: créala a mano con la
  semilla o borra el volumen y vuelve a arrancar. **Ojo:** borrar
  el volumen (`down -v`) borra también los datos de prueba que
  hubiera en ese servidor.
- En SQLite la exportación escribe dentro de `demo-sqlite.db`, así
  que `clientes_destino` dejará de estar vacía. Haz una copia del
  archivo antes si quieres repetir la prueba desde cero.
- Que la tabla destino esté en las semillas no significa que la
  escritura esté probada en cada servidor: la exportación se
  comprueba servidor a servidor al hacer esta prueba. Access y
  SAP ASE siguen sin servidor de pruebas (ver abajo) y MySQL es
  el tuyo.

## Casos especiales

- **SQLite**: no necesita servidor. En la tarjeta «Base de datos»
  elige SQLite, pon la ruta de `bd-pruebas/demo-sqlite.db` en tu PC
  (con `iniciar.bat`; en Docker la ruta tendría que estar dentro del
  contenedor) y elige la tabla `clientes`. Ese mismo archivo lleva
  `clientes_destino` vacía para probar la exportación.
- **Access**: no hay controlador ODBC de Access en Linux, así que en
  Docker no se puede probar. En Windows, con `iniciar.bat`, sí: en la
  tarjeta «Base de datos» elige Access y pon la ruta de tu archivo
  `.accdb` o `.mdb`; hace
  falta el Access Database Engine instalado (viene con Office o se
  descarga gratis de Microsoft).
- **SAP ASE**: no hay imagen oficial gratuita y sencilla para
  pruebas, así que no lleva servidor en el compose. La app usa
  FreeTDS en Linux (y el controlador de SAP en Windows); para
  probarlo hace falta un servidor ASE real.
- **Oracle**: la base de datos en el formulario es `XEPDB1` (el
  nombre del servicio, no el SID `XE`).
- **Firebird**: la base de datos en el formulario es la ruta del
  fichero *dentro del contenedor*: `/firebird/data/demo.fdb`.
