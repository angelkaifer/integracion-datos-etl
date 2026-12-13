"""Arranque de ETLMaster desde la línea de comandos.

Lee la configuración del entorno (prefijo ETLMASTER_), crea el repositorio y
el servicio, y sirve la interfaz y la API con uvicorn. Con ``migrar`` solo
aplica las migraciones versionadas (Alembic) y termina: la app ya migra al
arrancar, así que el comando es para quien quiera hacerlo a mano antes.
"""

import sys

import uvicorn

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.config import obtener_config
from etlmaster.persistencia import crear_repositorio


def main() -> None:
    """Arranca el servidor web, o migra el esquema con ``etlmaster migrar``."""
    config = obtener_config()
    if sys.argv[1:] == ["migrar"]:
        crear_repositorio(config.database_url).cerrar()
        print("Esquema migrado a la última versión. Tus datos se conservan.")
        return
    servicio = Servicio(crear_repositorio(config.database_url))
    # Programación automática (0.10.55): el hilo revisa si toca alguna
    # mientras este proceso vive; al cerrarlo deja de ejecutarse, que
    # es el límite declarado en la pestaña «6 · Programar».
    servicio.iniciar_programador()
    print(f"ETLMaster en http://{config.host}:{config.puerto}/")
    uvicorn.run(crear_app(servicio), host=config.host, port=config.puerto, access_log=False)


if __name__ == "__main__":
    main()
