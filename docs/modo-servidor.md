# Modo servidor multi-cliente

ETLMaster funciona por defecto en local, para una sola persona y sin
cuentas. Con el modo servidor activado a propósito se convierte en un
servicio web con cuentas: cada cuenta tiene su propio espacio y
ninguna ve los proyectos de otra.

## Activarlo

En el archivo `.env` junto a la aplicación:

```ini
ETLMASTER_MODO_SERVIDOR=1
# Carpeta raíz de las cuentas (por defecto ~/.etlmaster-servidor)
ETLMASTER_SERVIDOR_DIR=/datos/etlmaster-servidor
# Escuchar fuera de este equipo solo tras un proxy HTTPS (ver abajo)
ETLMASTER_HOST=127.0.0.1
ETLMASTER_PUERTO=8103
# Dominio con el que se sirve, si no es 127.0.0.1/localhost
ETLMASTER_HOSTS_PERMITIDOS=datos.example.com
# Cerrar el registro tras crear las cuentas previstas
ETLMASTER_REGISTRO_ABIERTO=0
# Duración máxima de la sesión en horas (por defecto 24)
ETLMASTER_SESION_HORAS=24
```

Y arrancar como siempre (`etlmaster` o `iniciar.bat`). Al entrar, la
pantalla de acceso pide correo y contraseña; quien no tenga cuenta
puede crearla si el registro está abierto.

## Qué aísla cada cuenta

- Su propia base de datos SQLite (`cuentas/<id>/etlmaster.db`): los
  proyectos, fuentes, flujos, salidas, informes y programaciones de
  una cuenta no existen para otra.
- Su propia carpeta de datos (`cuentas/<id>/datos/`): token de Google,
  biblioteca de paquetes de R y temporales de ejecución de R propios.
- Su propio programador: las programaciones automáticas de cada
  cuenta corren mientras el servidor vive, aunque nadie haya iniciado
  sesión, y solo tocan los proyectos de esa cuenta.
- La copia de seguridad de una cuenta solo se puede restaurar en esa
  misma cuenta.

## Seguridad aplicada

- Contraseñas con huella scrypt salada (biblioteca estándar, sin
  dependencias nuevas); nunca se guardan en claro.
- Sesiones con token aleatorio en cookie `HttpOnly` y `SameSite=Lax`
  (`Secure` cuando la petición llega por HTTPS), guardado en el
  servidor solo como huella SHA-256 y con expiración.
- Token CSRF exigido en cada cambio (crear, guardar, ejecutar,
  borrar…), además de la guardia de origen de siempre.
- Límite de intentos de acceso por cuenta e IP, y mensajes que no
  dicen si una cuenta existe.
- Cabeceras de seguridad (CSP, `X-Frame-Options`, `nosniff`,
  `Referrer-Policy`, HSTS tras HTTPS), hosts permitidos explícitos y
  topes de tamaño de subida.
- R: la instalación automática queda desactivada en el servidor.
  Solo quien administra el servidor puede instalar R fuera de la
  aplicación; la aplicación lo detecta y lo dice en llano. Lo mismo
  con el extra Parquet.
- Los secretos (claves de Google, de API) siguen solo en el `.env`
  del servidor, nunca en las bases de las cuentas ni en las copias.

## Copia de seguridad por cuenta

Desde Ajustes y ayuda, «Tu cuenta y tu copia»: descargar la copia
(ZIP con la base SQLite consistente y los datos de la cuenta; sin
contraseña, sin token de Google y sin R) y restaurarla en la misma
cuenta, con validación antes de tocar nada.

Por línea de comandos, para administración local del servidor:

```bash
etlmaster copia nombre@empresa.es copia-nombre.zip
etlmaster restaurar nombre@empresa.es copia-nombre.zip
```

La restauración por CLI se hace con el servidor parado, para que no
quede ningún servicio de la cuenta trabajando sobre la base anterior.

## Límites honestos (todavía no es producción pública)

Probable en local y en una red controlada, sí. Para abrirlo a
internet como servicio público falta, como mínimo:

- **TLS con dominio propio**: poner un proxy HTTPS (por ejemplo
  Caddy) delante; sin HTTPS las contraseñas viajan en claro. La
  aplicación avisa al arrancar si escucha fuera del equipo.
- **Correo de recuperación de contraseña** y verificación de correo:
  hoy, si alguien olvida su contraseña, no hay autoservicio.
- **Administración**: no hay panel de administración (crear, pausar o
  borrar cuentas, cuotas de espacio); el registro se puede cerrar por
  configuración y las copias se hacen por CLI.
- **Escala**: un SQLite por cuenta va bien para un servicio modesto;
  con muchos clientes concurrentes tocaría valorar Postgres
  multi-tenant.
- **Google Sheets**: el token es de cada cuenta, pero la URI de
  redirección OAuth registrada en Google debe apuntar al dominio del
  servidor para que la conexión funcione fuera de local.
- **Salidas de red**: cargar desde una API web, una dirección o una
  base de datos externa sale desde el servidor; en un servicio
  público habría que acotar destinos internos antes de abrirlo.
- **Copia del servidor entero**: la copia por cuenta no sustituye a
  respaldar la carpeta raíz completa (`ETLMASTER_SERVIDOR_DIR`) con
  su `cuentas.db`.
