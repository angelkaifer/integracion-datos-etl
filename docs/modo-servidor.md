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
# Registro público: sin definir, solo se puede crear la primera
# cuenta (administradora) y después se cierra; =1 lo abre a
# cualquiera (apertura expresa), =0 lo cierra siempre
# ETLMASTER_REGISTRO_ABIERTO=1
# Duración máxima de la sesión en horas (por defecto 24), aunque
# haya uso; y cierre sin uso en minutos (por defecto 30, con aviso
# 2 minutos antes y «seguir dentro» para renovar)
ETLMASTER_SESION_HORAS=24
ETLMASTER_SESION_INACTIVIDAD_MINUTOS=30
# Sesiones vivas a la vez por cuenta (por defecto 10); al entrar de
# nuevo se cierran las más antiguas
ETLMASTER_SERVIDOR_MAX_SESIONES=10
# Pasadas programadas a la vez en todo el servidor (por defecto 2);
# las demás cuentas esperan turno, sin omitirse por esperar
ETLMASTER_SERVIDOR_MAX_PASADAS=2
# Clave global para APIs web y destinos a los que se puede enviar.
# En modo servidor la lista es obligatoria: sin ella la clave no se
# envía a ningún destino (una cuenta no puede exfiltrarla a su
# servidor). Origen u anfitrión, comodín «*.ejemplo.com» incluido.
ETLMASTER_FUENTE_API_CLAVE=
ETLMASTER_FUENTE_API_DESTINOS=https://api.ejemplo.com
```

Y arrancar como siempre (`etlmaster` o `iniciar.bat`). Al entrar, la
pantalla de acceso pide correo y contraseña y declara en llano el
modo, si la conexión llega cifrada y cómo recuperar la contraseña.
La primera cuenta se crea desde esa pantalla y administra; después
el registro público queda cerrado («pide a quien administra que te
cree una cuenta») salvo apertura expresa con
`ETLMASTER_REGISTRO_ABIERTO=1`. La sesión se cierra sola a los 30
minutos sin uso —solo el uso real de la interfaz renueva, no las
peticiones de fondo de una pestaña abierta—, con aviso 2 minutos
antes; al entrar de nuevo se vuelve al proyecto y al panel donde se
estaba, y lo no guardado se declara como no guardado.

## Qué aísla cada cuenta

- Su propia base de datos SQLite (`cuentas/<id>/etlmaster.db`): los
  proyectos, fuentes, flujos, salidas, informes y programaciones de
  una cuenta no existen para otra.
- Su propia carpeta de datos (`cuentas/<id>/datos/`): token de Google,
  llaves de fuentes cifradas por cuenta (con la maestra de entorno
  `ETLMASTER_LLAVE_MAESTRA`, sin ella no se guardan), biblioteca de
  paquetes de R y temporales de ejecución de R propios.
- Su propio programador: las programaciones automáticas de cada
  cuenta corren en el servidor sin ventana, aunque nadie haya
  iniciado sesión y aunque el equipo de la persona esté apagado,
  mientras el servidor viva y la cuenta siga activa; solo tocan los
  proyectos de esa cuenta. Si el servidor o su equipo se paran y
  vuelven cuando han pasado 2 minutos o menos desde su hora, la
  pasada se ejecuta entonces (margen de parada breve, como un
  reinicio rápido); si la parada fue más larga, la vez que tocaba
  queda omitida declarada en el historial al volver y no se
  ejecuta de golpe. El servidor revisa periódicamente que toda
  cuenta activa tenga su programador en marcha: reactivar una
  cuenta por la CLI local tras desactivarla por el panel vuelve a
  arrancar su programador sin esperar a que entre la persona ni a
  reiniciar el servidor, y desactivarla por la CLI lo para. La hora es la del sistema del servidor,
  y la ruta vigilada y la carpeta destino son del servidor, dentro
  de la carpeta de datos de la cuenta: no son del disco de la
  persona ni de otra cuenta.
- La copia de seguridad de una cuenta solo se puede restaurar en esa
  misma cuenta. El comando `etlmaster programador` es el segundo
  plano del modo local y en modo servidor se niega explicándolo: ahí
  el programador de cada cuenta ya corre con el servidor.

## Seguridad aplicada

- Contraseñas con huella scrypt salada (biblioteca estándar, sin
  dependencias nuevas); nunca se guardan en claro.
- Sesiones con token aleatorio en cookie `HttpOnly` y `SameSite=Lax`
  (`Secure` cuando la petición llega por HTTPS, también tras un proxy
  de confianza), guardado en el servidor solo como huella SHA-256,
  con expiración absoluta (24 h) y cierre tras 30 minutos sin uso
  comprobado en el servidor, no solo en la cookie. Cada cuenta
  tiene una cota de sesiones vivas a la vez
  (`ETLMASTER_SERVIDOR_MAX_SESIONES`, 10 por defecto): entrar de
  nuevo cierra las más antiguas en vez de acumular tokens válidos.
- Desactivar una cuenta la para de verdad también en el programador:
  antes de ejecutar cada programación se revalida en la base de
  cuentas que la cuenta sigue activa, así que desactivarla por CLI
  con el servidor en marcha impide las siguientes ejecuciones (y al
  reactivarla, la revisión siguiente vuelve a ejecutar lo que toque).
- Token CSRF exigido en cada cambio (crear, guardar, ejecutar,
  borrar…), además de la guardia de origen de siempre.
- Límite de intentos de acceso atómico (se cuenta antes de
  comprobar la contraseña, también con peticiones simultáneas) por
  cuenta+IP, por cuenta y por IP, y mensajes que no dicen si una
  cuenta existe. Tras un proxy se respeta `X-Forwarded-For` (y
  `X-Forwarded-Proto`) solo si el proxy es de la misma máquina o
  está declarado en `ETLMASTER_PROXIES_CONFIABLES` (IP o redes
  CIDR separadas por comas); sin declararlo, todas las visitas
  comparten la IP del proxy y mandan los límites por cuenta e IP.
- La caché de servicios por cuenta tiene cota
  (`ETLMASTER_SERVIDOR_MAX_SERVICIOS`, 64 por defecto) para los
  servicios sin programador vivo: el inactivo más antiguo se cierra
  y se recrea al volver a entrar. Un programador vivo nunca se
  desaloja en silencio, así que con más cuentas activas que la cota
  la caché crece hasta ellas: cada cuenta sigue programando sin
  ventana, a cambio de más memoria en el servidor.
- Pasadas a la misma hora sin pico sin control: como mucho
  `ETLMASTER_SERVIDOR_MAX_PASADAS` (2 por defecto) corren a la vez
  en todo el servidor y una por cuenta; las demás esperan turno en
  su programador. Esperar turno no omite la pasada, solo puede
  empezarla más tarde, y así se declara en «6 · Programar». Al
  llegar el turno se revalida que la cuenta sigue activa.
- La cuota de la cuenta manda también en la pasada programada: se
  comprueba antes de traer, antes de registrar las cargas traídas
  y antes de dejar el archivo de la carpeta destino, con el fallo
  declarado en el historial y el aviso en el proyecto. En el
  servidor no hay notificación del sistema para la persona ni
  correo de aviso: el aviso de un fallo espera en la tarjeta del
  proyecto al entrar en la cuenta, en el Dashboard y en
  «6 · Programar» hasta la próxima pasada buena.
- En la pasada mandan las mismas defensas del servidor: destinos
  internos bloqueados en fuentes web/API, base de datos de archivo
  sin conectar en el servidor, y ruta vigilada y carpeta destino
  contenidas en la carpeta de datos de la cuenta y fuera de su
  maquinaria interna (token de Google, R, copias), enlaces
  simbólicos incluidos. El archivo destino en el servidor queda
  solo para la dueña de la cuenta (permisos 0600).
- Cabeceras de seguridad (CSP, `X-Frame-Options`, `nosniff`,
  `Referrer-Policy`, HSTS tras HTTPS), hosts permitidos explícitos y
  topes de tamaño de subida.
- R: la instalación automática queda desactivada en el servidor.
  Solo quien administra el servidor puede instalar R fuera de la
  aplicación; la aplicación lo detecta y lo dice en llano. Lo mismo
  con el extra Parquet. El código R de una cuenta solo corre dentro
  del aislamiento de bubblewrap (sin red, sin `/etc/passwd`, sin las
  carpetas de otras cuentas, solo su carpeta temporal y su biblioteca
  de paquetes en lectura); si no hay aislamiento disponible, en modo
  servidor no se ejecuta y se dice en llano, nunca se reintenta sin
  aislar. En local, el R de la propia persona sigue como siempre.
- Fuentes API y dirección web: en modo servidor se bloquean los
  destinos de red interna (loopback, redes privadas, enlace local y
  metadatos de nube), también tras redirecciones y aunque el nombre
  resuelva dentro. En local no se bloquean: manda quien escribió la
  dirección en su propio equipo. Las bases de datos externas que
  configure cada cuenta siguen saliendo desde el servidor: acota la
  red del servidor si eso importa en tu despliegue.
- Los secretos (claves de Google, de API) siguen solo en el `.env`
  del servidor, nunca en las bases de las cuentas ni en las copias.
  La clave global de API solo viaja a los destinos de
  `ETLMASTER_FUENTE_API_DESTINOS`; a cualquier otro destino no se
  envía y se avisa en llano.
- Cada cuenta puede cambiar su contraseña desde Ajustes (exige la
  actual, cierra sus demás sesiones y queda registrado). Si la
  olvida, no hay correo de recuperación: administración la
  restablece desde el panel («Restablecer la contraseña de una
  cuenta») o con la CLI local `etlmaster restablecer-contrasena
  <correo>`; al restablecer se cierran las sesiones de esa cuenta y
  queda registrado quién lo hizo, sin enseñar la contraseña.
- **Roles**: la primera cuenta que se registra es administradora
  (en instalaciones anteriores a los roles, la cuenta activa más
  antigua). El resto son usuarias. Solo una cuenta administradora
  ve en Ajustes el panel «Administración del servidor»: crear
  cuentas aunque el registro esté cerrado, cambiar roles,
  desactivar/reactivar, fijar cuota de espacio en MB (0 = sin
  límite; se aplica a subidas de llegada, importar proyecto,
  restaurar copia —por el tamaño descomprimido, no por el del ZIP—
  y traer datos de API/URL/base de datos/Sheets, y también en la
  pasada programada y su archivo destino) y borrar cuentas con confirmación. Nunca se
  puede dejar el servidor sin una cuenta administradora activa, ni
  desactivar o borrar la propia. Una cuenta usuaria que llame a la
  API de administración recibe un 403 en llano.

## Copia de seguridad por cuenta

Desde Ajustes y ayuda, «Tu cuenta y tu copia»: descargar la copia
(ZIP con manifiesto de contenido y huellas, base SQLite consistente
y los datos de la cuenta; sin contraseña, sin token de Google, sin
llaves guardadas de fuentes y sin R), probarla sin tocar lo vivo y
restaurarla en la misma cuenta,
con validación entera antes de tocar nada y confirmación que enseña
la fecha y el contenido de la copia. Al abrir la app, si la última
copia automática de la cuenta tiene más de 24 horas se hace una en
la carpeta de copias de la cuenta (se conservan las 7 últimas y una
por semana hasta 4, con el sitio ocupado declarado en Ajustes); con
la aplicación cerrada no se hacen copias. La copia no va cifrada:
lleva los datos, incluidas personas si las hay, y se avisa al
descargarla de guardarla como una llave. En local sin cuentas, la
misma copia vive en Ajustes, «Copia de seguridad», para este equipo.

Por línea de comandos, para administración local del servidor:

```bash
etlmaster copia nombre@empresa.es copia-nombre.zip
etlmaster restaurar nombre@empresa.es copia-nombre.zip
etlmaster restablecer-contrasena nombre@empresa.es
etlmaster desactivar-cuenta nombre@empresa.es
etlmaster activar-cuenta nombre@empresa.es
etlmaster cuentas
etlmaster hacer-admin nombre@empresa.es
etlmaster quitar-admin nombre@empresa.es
```

La restauración por CLI se hace con el servidor parado, para que no
quede ningún servicio de la cuenta trabajando sobre la base anterior.
La CLI local es la vía de rescate: `cuentas` lista y `hacer-admin`
nombra una cuenta administradora aunque no quede ninguna activa, para
que el panel nunca quede inaccesible.

## Límites honestos (todavía no es producción pública)

Probable en local y en una red controlada, sí. Para abrirlo a
internet como servicio público falta, como mínimo:

- **TLS con dominio propio**: ETLMaster no trae cifrado propio y no
  lo finge. Fuera de casa, sin HTTPS delante no salgas: las
  contraseñas y los datos viajan en claro. La aplicación lo declara
  en la pantalla de acceso y en Ajustes, y avisa al arrancar si
  escucha fuera del equipo. Camino con un proxy HTTPS, paso a paso:
  1. Consigue un dominio (por ejemplo `datos.tuempresa.es`) que
     apunte al equipo del servidor. Esto puede costar dinero: no se
     compra nada sin decidirlo; en casa, sin dominio, quédate en
     este equipo o en tu wifi.
  2. Deja ETLMaster escuchando solo en el propio equipo
     (`ETLMASTER_HOST=127.0.0.1`, `ETLMASTER_PUERTO=8103`) y añade el
     dominio a `ETLMASTER_HOSTS_PERMITIDOS=datos.tuempresa.es`.
  3. Pon delante un proxy HTTPS (por ejemplo Caddy, gratuito) que
     escuche en el dominio con certificado y reenvíe a
     `127.0.0.1:8103`. Con Caddy, su archivo de configuración es:
     `datos.tuempresa.es { reverse_proxy 127.0.0.1:8103 }`.
  4. Si el proxy no está en la misma máquina, decláralo en
     `ETLMASTER_PROXIES_CONFIABLES` (su IP o red); si está en la
     misma, ya se le cree sin declarar nada.
  5. Entra por `https://datos.tuempresa.es` y comprueba en Ajustes,
     «Acceso y modo de uso», que dice que la conexión llega cifrada.
     Si dice que no, no lo uses fuera de casa hasta arreglarlo.
- **Correo de recuperación de contraseña** y verificación de correo:
  hoy no hay autoservicio; restablece administración desde el panel
  o la CLI local, como se declara en la pantalla de acceso.
- **Administración**: hay roles y panel (crear/borrar cuentas,
  roles, desactivar y cuotas de subida), pero no correo de
  recuperación ni verificación de correo, y la cuota no acota todo
  lo que crece dentro de la aplicación sin subir archivos (salidas
  e informes generados a mano; la pasada programada y su archivo
  destino sí la comprueban antes de gastar).
- **Escala**: un SQLite por cuenta va bien para un servicio modesto;
  con muchos clientes concurrentes tocaría valorar Postgres
  multi-tenant.
- **Google Sheets**: el token es de cada cuenta, pero la URI de
  redirección OAuth registrada en Google debe apuntar al dominio del
  servidor para que la conexión funcione fuera de local.
- **Salidas de red**: las fuentes API/dirección ya bloquean la red
  interna en modo servidor; las bases de datos externas de cada
  cuenta no, así que en un servicio público conviene acotar la red
  del servidor (cortafuegos de salida) antes de abrirlo.
- **Copia del servidor entero**: la copia por cuenta no sustituye a
  respaldar la carpeta raíz completa (`ETLMASTER_SERVIDOR_DIR`) con
  su `cuentas.db`.
