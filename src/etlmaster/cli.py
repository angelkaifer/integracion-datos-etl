"""Arranque de ETLMaster desde la línea de comandos.

Lee la configuración del entorno (prefijo ETLMASTER_), crea el repositorio y
el servicio, y sirve la interfaz y la API con uvicorn. Con ``migrar`` solo
aplica las migraciones versionadas (Alembic) y termina: la app ya migra al
arrancar, así que el comando es para quien quiera hacerlo a mano antes.
"""

import os
import secrets
import socket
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
    host = config.host
    if config.red_local:
        # Opt-in explícito para probar en el móvil: escuchar en la
        # red de casa con código de sesión. Sin código definido se
        # genera uno nuevo en cada arranque.
        if host in ("127.0.0.1", "localhost", "::1"):
            host = "0.0.0.0"
        codigo = config.codigo_red_local or secrets.token_urlsafe(6)
        os.environ["ETLMASTER_CODIGO_RED_LOCAL"] = codigo
        print("Acceso desde la red local ACTIVADO (solo tu red de casa,")
        print("nunca internet). En el móvil, conectado a tu wifi, abre:")
        for direccion in _direcciones_red_local():
            print(f"  http://{direccion}:{config.puerto}/?codigo={codigo}")
        print(f"Código de sesión: {codigo}")
        print("Quien tenga el código y esté en tu wifi puede usar la app:")
        print("apágalo quitando ETLMASTER_RED_LOCAL y reiniciando.")
    print(f"ETLMaster en http://{config.host}:{config.puerto}/")
    uvicorn.run(crear_app(servicio), host=host, port=config.puerto, access_log=False)


def _direcciones_red_local() -> list[str]:
    """IP privadas de este equipo para enseñar la URL del móvil."""
    direcciones: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sonda:
            sonda.connect(("192.168.1.1", 80))
            direcciones.append(sonda.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            direccion = info[4][0]
            if direccion not in direcciones and not direccion.startswith("127."):
                direcciones.append(direccion)
    except OSError:
        pass
    return direcciones or ["<la IP de este equipo en tu wifi>"]


if __name__ == "__main__":
    main()
