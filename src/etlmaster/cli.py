"""Arranque de ETLMaster desde la línea de comandos.

Lee la configuración del entorno (prefijo ETLMASTER_), crea el repositorio y
el servicio, y sirve la interfaz y la API con uvicorn. Con ``migrar`` solo
aplica las migraciones versionadas (Alembic) y termina: la app ya migra al
arrancar, así que el comando es para quien quiera hacerlo a mano antes.

Con ``ETLMASTER_MODO_SERVIDOR=1`` sirve el modo multi-cliente con
cuentas (cada una con su base y sus datos). En ese modo, además:
``etlmaster copia <correo> <destino.zip>`` y
``etlmaster restaurar <correo> <copia.zip>`` para administración local.
"""

import os
import secrets
import socket
import sys
from pathlib import Path

import uvicorn

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.config import obtener_config
from etlmaster.persistencia import crear_repositorio

_USO = """Uso: etlmaster                  arranca la aplicación
     etlmaster migrar           migra el esquema y termina
En modo servidor (ETLMASTER_MODO_SERVIDOR=1), además:
     etlmaster cuentas
     etlmaster copia <correo> <destino.zip>
     etlmaster restaurar <correo> <copia.zip>
     etlmaster desactivar-cuenta <correo>
     etlmaster activar-cuenta <correo>
     etlmaster hacer-admin <correo>
     etlmaster quitar-admin <correo>"""

_COMANDOS_SERVIDOR = (
    "copia",
    "restaurar",
    "desactivar-cuenta",
    "activar-cuenta",
    "cuentas",
    "hacer-admin",
    "quitar-admin",
)


def main() -> None:
    """Arranca el servidor web, o migra el esquema con ``etlmaster migrar``."""
    argumentos = sys.argv[1:]
    if argumentos in (["--help"], ["-h"], ["ayuda"]):
        print(_USO)
        return
    config = obtener_config()
    if argumentos == ["migrar"]:
        crear_repositorio(config.database_url).cerrar()
        print("Esquema migrado a la última versión. Tus datos se conservan.")
        return
    if argumentos and argumentos[0] in _COMANDOS_SERVIDOR and not config.modo_servidor:
        # Sin modo servidor no hay cuentas que copiar: explicarlo en
        # vez de arrancar el servidor como si nada se hubiera pedido.
        print(
            f"«etlmaster {argumentos[0]}» es de administración del modo "
            "servidor multi-cliente y no está activado "
            "(ETLMASTER_MODO_SERVIDOR=1)."
        )
        print(_USO)
        raise SystemExit(2)
    if config.modo_servidor and _comando_copia(argumentos):
        return
    if argumentos:
        # Un comando mal escrito no arranca el servidor en silencio.
        print(f"No se reconoce el comando «{' '.join(argumentos)}».")
        print(_USO)
        raise SystemExit(2)
    if config.modo_servidor:
        _arrancar_servidor(config)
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
    print(f"ETLMaster en {_url(host, config.puerto)}")
    uvicorn.run(crear_app(servicio), host=host, port=config.puerto, access_log=False)


def _url(host: str, puerto: int) -> str:
    """Dirección visible de escucha; una IPv6 va entre corchetes."""
    visible = f"[{host}]" if ":" in host and not host.startswith("[") else host
    return f"http://{visible}:{puerto}/"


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


def _comando_copia(argumentos: list[str]) -> bool:
    """Copia o restauración de una cuenta por CLI (administración).

    Returns:
        True si era un comando de copia/restauración (hecho o con
        error explicado), False si hay que arrancar el servidor.
    """
    if not argumentos or argumentos[0] not in _COMANDOS_SERVIDOR:
        return False
    from etlmaster.servidor import ErrorServidor, gestor_desde_config

    if argumentos[0] == "cuentas":
        if len(argumentos) != 1:
            print("Uso: etlmaster cuentas")
            raise SystemExit(2)
        gestor = gestor_desde_config()
        gestor.iniciar_programadores = False
        # CLI local de rescate: lista también sin admin activo, para
        # poder diagnosticar y nombrar uno con «hacer-admin».
        for fila in gestor.listar_cuentas_local():
            print(
                f"{fila['correo']}  rol={fila['rol']}  "
                f"{'activa' if fila['activa'] else 'desactivada'}  "
                f"uso={fila['uso_mb']} MB  cuota={fila['cuota_mb'] or 'sin límite'}"
            )
        return True
    if argumentos[0] in ("hacer-admin", "quitar-admin"):
        if len(argumentos) != 2:
            print(f"Uso: etlmaster {argumentos[0]} <correo>")
            raise SystemExit(2)
        gestor = gestor_desde_config()
        gestor.iniciar_programadores = False
        cuenta = gestor.cuenta_por_correo(argumentos[1])
        if cuenta is None:
            print(f"No hay ninguna cuenta con el correo {argumentos[1]} en este servidor.")
            raise SystemExit(1)
        # La CLI local es la vía de rescate: nombra admin aunque no
        # quede ninguno activo (antes exigía un actor admin y justo
        # en ese caso no había ninguno).
        try:
            gestor.fijar_rol_local(
                argumentos[1], "admin" if argumentos[0] == "hacer-admin" else "usuario"
            )
        except ErrorServidor as error:
            print(str(error))
            raise SystemExit(1) from None
        print(
            f"Cuenta {argumentos[1]}: rol "
            f"{'admin' if argumentos[0] == 'hacer-admin' else 'usuario'}."
        )
        return True
    if argumentos[0] in ("desactivar-cuenta", "activar-cuenta"):
        if len(argumentos) != 2:
            print(f"Uso: etlmaster {argumentos[0]} <correo>")
            raise SystemExit(2)
        gestor = gestor_desde_config()
        gestor.iniciar_programadores = False
        cuenta = gestor.cuenta_por_correo(argumentos[1])
        if cuenta is None:
            print(f"No hay ninguna cuenta con el correo {argumentos[1]} en este servidor.")
            raise SystemExit(1)
        activa = argumentos[0] == "activar-cuenta"
        try:
            gestor.fijar_cuenta_activa(cuenta, activa)
        except ErrorServidor as error:
            print(str(error))
            raise SystemExit(1) from None
        print(
            f"Cuenta {argumentos[1]} {'reactivada' if activa else 'desactivada'}: "
            + (
                "puede volver a entrar con su contraseña."
                if activa
                else "sesiones cerradas y datos intactos; se reactiva con "
                "«etlmaster activar-cuenta»."
            )
        )
        return True
    if len(argumentos) != 3:
        print("Uso: etlmaster copia <correo> <destino.zip>")
        print("     etlmaster restaurar <correo> <copia.zip>")
        raise SystemExit(2)
    comando, correo, ruta = argumentos
    gestor = gestor_desde_config()
    gestor.iniciar_programadores = False
    cuenta = gestor.cuenta_por_correo(correo)
    if cuenta is None:
        print(f"No hay ninguna cuenta con el correo {correo} en este servidor.")
        raise SystemExit(1)
    try:
        if comando == "copia":
            destino = Path(ruta)
            destino.write_bytes(gestor.copia_cuenta(cuenta))
            print(f"Copia de {correo} guardada en {destino}.")
        else:
            contenido = Path(ruta).read_bytes()
            config = obtener_config()
            resultado = gestor.restaurar_cuenta(
                cuenta, contenido, max_bytes=config.max_subida_mb * 1024 * 1024
            )
            print(f"Copia restaurada en la cuenta {correo}: {resultado['proyectos']} proyecto(s).")
    except (ErrorServidor, OSError) as error:
        print(str(error))
        raise SystemExit(1) from None
    return True


def _arrancar_servidor(config) -> None:
    """Sirve el modo multi-cliente: cuentas, sesiones y aislamiento."""
    from etlmaster.servidor import gestor_desde_config

    gestor = gestor_desde_config()
    cuentas = gestor.iniciar_todos_los_programadores()
    print("ETLMaster en modo servidor multi-cliente (cuentas con sesión).")
    print(f"Cuentas existentes: {cuentas}. Datos en {gestor.raiz}.")
    print("Registro de cuentas nuevas: " + ("abierto." if gestor.registro_abierto else "cerrado."))
    if config.host not in ("127.0.0.1", "localhost", "::1"):
        print(
            "AVISO: escuchando fuera de este equipo sin TLS propio. "
            "Para uso real pon un proxy HTTPS con dominio delante y "
            "añade el dominio a ETLMASTER_HOSTS_PERMITIDOS; sin HTTPS "
            "las contraseñas viajan en claro por la red."
        )
    print(f"ETLMaster en {_url(config.host, config.puerto)}")
    uvicorn.run(
        crear_app(servidor=gestor),
        host=config.host,
        port=config.puerto,
        access_log=False,
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1",
    )


if __name__ == "__main__":
    main()
