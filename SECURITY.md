# Seguridad

ETLMaster tiene tres modos de uso. Cada uno protege unas cosas y no
otras; la propia aplicación dice en Ajustes y ayuda, en «Acceso y modo
de uso», en cuál estás. Ningún modo se vende como lo que no es.

## 1. Este equipo (por defecto, sin cuentas)

- Escucha solo en `127.0.0.1` (puerto 8103): nadie más en tu red puede
  entrar. Con Docker, el contenedor escucha en `0.0.0.0` por dentro,
  pero `docker-compose.yml` publica el puerto solo en `127.0.0.1`.
- En este modo **no hay cuentas ni contraseña**: quien pueda abrir la
  página en este equipo puede ver y borrar los proyectos. Es el modo
  de Carmen en su equipo y no pide nada al arrancar.
- Una web ajena visitada en el navegador no puede operar la aplicación
  (guardia de origen y cabeceras de seguridad), pero eso no sustituye
  a cuidar quién usa el equipo.

## 2. Red local con código (para probar en el móvil)

- Solo si se activa a propósito con `ETLMASTER_RED_LOCAL=1`. Escucha
  en tu red de casa y exige el código de sesión que se genera en cada
  arranque y se enseña en la consola y en Ajustes.
- **Viaja sin cifrar (HTTP) por tu wifi**: solo tu wifi de casa, nunca
  una wifi pública ni internet. Quien tenga el código y esté en tu
  wifi puede usar la app.
- Instalar R o Parquet y conectar Google siguen siendo solo desde el
  propio equipo, aunque el móvil tenga el código.

## 3. Servidor con cuentas (opt-in, `ETLMASTER_MODO_SERVIDOR=1`)

- Cada cuenta tiene su propio espacio aislado (base y datos) y ninguna
  ve los proyectos de otra. Roles `usuario` y `admin`; nunca se puede
  dejar el servidor sin una cuenta administradora activa.
- **Registro público solo hasta la primera cuenta**: la primera que se
  crea administra; después el registro se cierra y las demás cuentas
  las crea administración desde el panel. Solo se reabre a cualquiera
  con la apertura expresa `ETLMASTER_REGISTRO_ABIERTO=1`
  (`=0` lo cierra siempre, ni siquiera la primera).
- Contraseñas nunca en claro: huella scrypt salada, mínimo 10
  caracteres. No aparecen en la base en claro, ni en el registro, ni
  en la copia de la cuenta, ni en pantalla.
- Sesión que se cierra sola: **30 minutos sin uso** (aviso 2 minutos
  antes, con «seguir dentro» para renovar sin perder el trabajo; solo
  el uso real renueva, no las peticiones de fondo) y **24 horas como
  máximo** aunque haya uso
  (`ETLMASTER_SESION_INACTIVIDAD_MINUTOS`, `ETLMASTER_SESION_HORAS`).
  Máximo 10 sesiones vivas por cuenta; cerrar sesión, cambiar la
  contraseña o desactivar la cuenta invalida las sesiones en el
  servidor al momento.
- Intentos repetidos frenados con espera declarada; el mensaje no dice
  si la cuenta existe. Los fallos quedan en el registro de
  administración sin la contraseña probada.
- **Recuperación sin correo**: no hay correo de recuperación ni
  verificación de correo. Si alguien olvida su contraseña, quien
  administra la restablece desde el panel de Ajustes o con la CLI
  local `etlmaster restablecer-contrasena <correo>` (la pide sin eco,
  nunca como argumento). Al restablecer se cierran las sesiones de
  esa cuenta y queda registrado quién lo hizo.
- Cookie de sesión `HttpOnly`, `SameSite=Lax` y `Secure` cuando la
  petición llega por HTTPS; cada acción que cambia algo exige la
  confirmación de seguridad de la sesión.

### HTTPS: no se finge

ETLMaster no trae cifrado propio. En este equipo no hace falta porque
nada sale del equipo; en red local viaja sin cifrar por tu wifi, y se
declara así. **Fuera de casa, sin HTTPS delante no salgas**: la
contraseña y los datos viajarían a la vista por la red. El camino es
un proxy HTTPS con dominio delante, paso a paso en
[docs/modo-servidor.md](docs/modo-servidor.md). Hasta tener eso y
correo de recuperación, el modo servidor no es un servicio público de
producción, y la pantalla de acceso lo dice en llano.

## Llaves de fuentes: solo lectura

- Traer datos de una base de datos es **solo lectura**: probar,
  listar, cargar y «Actualizar ahora» solo leen, con la conexión en
  solo lectura donde el motor lo permite (PostgreSQL, MySQL/MariaDB,
  Oracle y Firebird con transacción de solo lectura, SQLite y
  Access; en SQL Server manda el usuario de solo lectura de la guía
  de la propia app, y en Db2 y SAP ASE se declara que no hay guía
  verificada). Probar el destino de escritura no crea el archivo
  SQLite destino: se crea solo al confirmar la escritura. Un
  archivo Access puede llevar contraseña: se pide en el momento
  (también al actualizar) si no tiene llave guardada. La guía llana
  para crear el usuario que solo mira está junto al formulario de
  conexión.
- La contraseña tecleada al cargar **no se guarda** salvo que la
  persona marque en ese formulario «Guardar la contraseña como
  llave de esta fuente» o guarde la llave de la fuente en
  Ajustes, «Llaves de fuentes»; el token de una API igual, con su
  casilla «Guardar el token como llave de esta fuente» al cargar.
  La contraseña tecleada al actualizar («Actualizar ahora») no se
  guarda: ahí o se teclea en el momento o se usa la llave ya
  guardada. Guardarla es para que la pasada automática la traiga
  sola: en local vive en el **llavero del
  sistema operativo** (Windows Credential Manager, macOS Keychain o
  Linux Secret Service) y en servidor **cifrada en reposo por
  cuenta** (AES-256-GCM con clave derivada de la maestra de entorno
  `ETLMASTER_LLAVE_MAESTRA`, nunca guardada junto al cifrado). Sin
  llavero utilizable o sin clave maestra no se guarda en claro como
  apaño: se declara en llano. El valor nunca va a la base de la
  app, ni al detalle de la fuente (solo «guardada» y cuándo), ni al
  registro, ni a exportaciones, copias o archivos `.etlmaster`, y
  los errores lo tapan; ningún endpoint lo devuelve y
  administración no puede leerlo en claro. Al restaurar una copia o
  importar un proyecto hay que volver a meter cada llave, porque no
  viajan. Si la llave falta, el llavero está bloqueado o el destino
  la rechaza, la pasada es completa o nada: avisa qué fuente y por
  qué, sin pisar las últimas cifras y sin reintentar una llave
  rechazada como si fuera un corte de conexión. Borrar una fuente
  borra su llave del almacén y purgar un proyecto borra las de
  todas sus fuentes: si alguna no se puede borrar, la purga se
  detiene y lo declara (solo una confirmación expresa la fuerza
  dejando la llave declarada en el almacén). Un token de API con
  caracteres no ASCII se rechaza al guardarlo, porque la cabecera
  `Authorization: Bearer` no los admite.
- Escribir en una base de datos (Salida o copia de informe) es **otra
  acción, separada**: exige confirmación expresa de tabla, crear o
  actualizar y filas, y su contraseña pedida otra vez; no
  reutiliza la llave guardada para leer y esa contraseña de
  escritura no se guarda.
- Google se conecta en solo lectura; su conexión se guarda en un
  archivo con permisos `0600`, no viaja en la copia de seguridad y
  desconectar la borra, quedando registrado. La clave de API vive
  solo en la variable de entorno `ETLMASTER_FUENTE_API_CLAVE` como
  respaldo si la fuente API no tiene token propio guardado, y en
  modo servidor solo viaja a los destinos autorizados por
  administración. Las direcciones con credenciales se guardan limpias.

## Datos y copias

- Tus datos se guardan en la base que configures con
  `ETLMASTER_DATABASE_URL` (por defecto, un archivo SQLite local o el
  volumen de Docker; en modo servidor, una base por cuenta en
  `ETLMASTER_SERVIDOR_DIR`). Eliminar un proyecto borra también sus
  fuentes, su flujo y sus informes.
- Copia de seguridad también en local, sin cuentas: en Ajustes,
  «Copia de seguridad» descarga, prueba sin tocar lo vivo y
  restaura la copia de este equipo; en modo servidor, la de tu
  cuenta en «Tu cuenta y tu copia». Mismo formato: ZIP con
  manifiesto (contenido declarado y huellas SHA-256), base SQLite
  consistente y datos, con proyectos, fuentes e historial, flujo,
  salidas, informes, banco, paneles y versiones, fotos históricas,
  marcas de personales y registro. No lleva contraseñas de cuenta,
  llaves guardadas de fuentes, token de Google ni clave de API: al
  restaurar hay que volver a conectar Google y volver a meter cada
  llave guardada en Ajustes, «Llaves de fuentes».
- Copia automática perezosa: al abrir ETLMaster, si la última
  automática tiene más de 24 horas se hace una en la carpeta de
  copias de los datos (local) o de la cuenta (servidor), sin
  bloquear el trabajo. Con la aplicación cerrada no se hacen
  copias. Se conservan las 7 últimas y una por semana hasta 4; el
  sitio ocupado y la fecha de la última copia y de la última
  restauración probada se declaran en Ajustes, y un fallo (disco
  lleno, carpeta sin permiso) se declara sin marcar como hecha una
  copia que no se escribió entera.
- La copia no va cifrada: lleva los datos, incluidas personas si
  las hay, y al descargarla se avisa de guardarla como una llave.
  Las automáticas y su carpeta quedan con permisos `0600`/`0700`
  donde el sistema los respeta (Linux/macOS); en Windows manda tu
  usuario del equipo y no se promete cifrado. Tus datos viven en
  este equipo, protegidos por tu usuario; si el equipo se comparte,
  usa cuentas.
- El archivo `.etlmaster` de un proyecto lleva los paneles del
  Dashboard (definición) y las marcas de personales; no lleva
  fotos históricas, actividad, registro ni resultados, ni
  credenciales. Los datos cargados solo viajan si se pide,
  declarando que llevan personales si los hay; las programaciones
  entran pausadas e importar crea un proyecto nuevo sin ejecutar
  nada.
- La contraseña de PostgreSQL de `docker-compose.yml` es un ejemplo
  para pruebas en local. Si usas PostgreSQL fuera de tu equipo,
  cámbiala y pásala por variables de entorno. Nunca subas un `.env`
  real a un repositorio; los secretos viven solo en variables de
  entorno.
- Los archivos que subes se leen tal cual y se guardan en bruto,
  incluidos valores que parezcan fórmulas o código: se tratan siempre
  como datos, nunca se ejecutan. Aun así, trata los archivos de origen
  desconocido con la prudencia habitual.

## Versiones con soporte

| Versión | Soporte |
| --- | --- |
| 0.11.x | Sí, es la versión actual. |

## Cómo avisar de un problema de seguridad

Si encuentras un fallo de seguridad, no lo publiques en un issue
abierto: avisa en privado al autor, Angel Kaifer Guzman, describiendo
el problema, la versión afectada y cómo reproducirlo. Se confirmará
la recepción y se publicará la corrección antes de hacer público el
detalle.
