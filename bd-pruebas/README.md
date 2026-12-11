# Bases de datos de pruebas

Servidores de demostración para probar que la app conecta de verdad
a cada tipo de base de datos. Cada uno lleva la tabla `clientes` con
3 filas (Ana Ruiz, Bruno Gil, Carmen Paz). Las credenciales son solo
para pruebas en local, no son secretos.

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

## Sembrar la tabla `clientes`

PostgreSQL y MariaDB la siembran solas al arrancar (script en
`/docker-entrypoint-initdb.d`). Para las demás, una vez el servicio
esté en marcha:

```powershell

# SQL Server
docker compose -f docker-compose.yml -f docker-compose.bd.yml exec sqlserver /opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "Demo1234!" -C -i /semilla/semilla-sqlserver.sql

# Oracle (espera 2-3 minutos a que arranque; la semilla va como SYSDBA)
docker compose -f docker-compose.yml -f docker-compose.bd.yml exec oracle sqlplus -S sys/demo1234@//localhost:1521/XE as sysdba @/semilla/semilla-oracle.sql

# Firebird
docker compose -f docker-compose.yml -f docker-compose.bd.yml exec firebird isql-fb -user sysdba -password masterkey localhost:/firebird/data/demo.fdb -i /semilla/semilla-firebird.sql

# Db2 (espera varios minutos a que arranque)
docker compose -f docker-compose.yml -f docker-compose.bd.yml exec db2 su - db2inst1 -c "db2 -tvf /semilla/semilla-db2.sql"
```

## Casos especiales

- **SQLite**: no necesita servidor. En la tarjeta «Base de datos»
  elige SQLite, pon la ruta de `bd-pruebas/demo-sqlite.db` en tu PC
  (con `iniciar.bat`; en Docker la ruta tendría que estar dentro del
  contenedor) y elige la tabla `clientes`.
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
