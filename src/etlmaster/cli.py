"""Arranque de ETLMaster desde la línea de comandos.

Lee la configuración del entorno (prefijo ETLMASTER_), crea el repositorio y
el servicio, y sirve la interfaz y la API con uvicorn.
"""

import uvicorn

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.config import obtener_config
from etlmaster.persistencia import crear_repositorio


def main() -> None:
    """Arranca el servidor web de ETLMaster con la configuración del entorno."""
    config = obtener_config()
    servicio = Servicio(crear_repositorio(config.database_url))
    print(f"ETLMaster en http://{config.host}:{config.puerto}/")
    uvicorn.run(crear_app(servicio), host=config.host, port=config.puerto)


if __name__ == "__main__":
    main()
