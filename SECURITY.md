# Seguridad

ETLMaster es una herramienta web **local**: está pensada para correr en tu
equipo y trabajar con tus datos sin que salgan de él. Ten en cuenta lo
siguiente antes de exponerla de cualquier otra forma.

## Modelo de uso seguro

- Por defecto escucha solo en `127.0.0.1` (puerto 8103): nadie más en tu red
  puede entrar. Con Docker, el contenedor escucha en `0.0.0.0` por dentro,
  pero `docker-compose.yml` publica el puerto solo en `127.0.0.1`.
- La aplicación **no tiene cuentas de usuario ni contraseña**: quien pueda
  abrir la página puede ver y borrar los proyectos. No la publiques en
  internet ni en una red compartida sin poner delante tu propio control de
  acceso (por ejemplo, un proxy inverso con autenticación y HTTPS).
- Tus datos se guardan en la base de datos que configures con
  `ETLMASTER_DATABASE_URL` (por defecto, un archivo SQLite local o el volumen
  de Docker). Haz copia de ese archivo o volumen si los datos te importan:
  eliminar un proyecto borra también sus fuentes, su flujo y sus informes.
- La contraseña de PostgreSQL de `docker-compose.yml` es un ejemplo para
  pruebas en local. Si usas PostgreSQL fuera de tu equipo, cámbiala y pásala
  por variables de entorno. Nunca subas un `.env` real a un repositorio.
- Los archivos que subes se leen tal cual y se guardan en bruto, incluidos
  valores que parezcan fórmulas o código: se tratan siempre como datos, nunca
  se ejecutan. Aun así, trata los archivos de origen desconocido con la
  prudencia habitual.

## Versiones con soporte

| Versión | Soporte |
| --- | --- |
| 0.1.x | Sí, es la versión actual. |

## Cómo avisar de un problema de seguridad

Si encuentras un fallo de seguridad, no lo publiques en un issue abierto:
avisa en privado al autor, Angel Kaifer Guzman, describiendo el problema, la
versión afectada y cómo reproducirlo. Se confirmará la recepción y se
publicará la corrección antes de hacer público el detalle.
