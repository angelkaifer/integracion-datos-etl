"""Arranque de ETLMaster desde la línea de comandos.

Lee la configuración del entorno (prefijo ETLMASTER_), crea el repositorio y
el servicio, y sirve la interfaz y la API con uvicorn. Con ``migrar`` solo
aplica las migraciones versionadas (Alembic) y termina: la app ya migra al
arrancar, así que el comando es para quien quiera hacerlo a mano antes.
Con ``programador`` corre solo el programador de pasadas en segundo plano
sin ventana ni servidor web (G3.2): cerrar la ventana de la aplicación no
para las pasadas mientras ese proceso siga y el equipo esté encendido.
Un solo programador por base de datos, con cerrojo del sistema operativo:
si ya corre uno (la app abierta o el segundo plano), el otro no arranca
otro y lo declara, para no duplicar pasadas.

Con ``ETLMASTER_MODO_SERVIDOR=1`` sirve el modo multi-cliente con
cuentas (cada una con su base y sus datos). En ese modo, además:
``etlmaster copia <correo> <destino.zip>`` y
``etlmaster restaurar <correo> <copia.zip>`` para administración local.
"""

import contextlib
import os
import secrets
import signal
import socket
import sys
import threading
from pathlib import Path

import uvicorn

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.cerrojo_programador import (
    ErrorCerrojoProgramador,
    intentar_cerrojo_programador,
)
from etlmaster.config import obtener_config
from etlmaster.persistencia import crear_repositorio

_USO = """Uso: etlmaster                  arranca la aplicación
     etlmaster programador      programador en segundo plano, sin ventana
     etlmaster migrar           migra el esquema y termina
En modo servidor (ETLMASTER_MODO_SERVIDOR=1), además:
     etlmaster cuentas
     etlmaster copia <correo> <destino.zip>
     etlmaster restaurar <correo> <copia.zip>
     etlmaster desactivar-cuenta <correo>
     etlmaster activar-cuenta <correo>
     etlmaster hacer-admin <correo>
     etlmaster quitar-admin <correo>
     etlmaster restablecer-contrasena <correo>"""

_COMANDOS_SERVIDOR = (
    "copia",
    "restaurar",
    "desactivar-cuenta",
    "activar-cuenta",
    "cuentas",
    "hacer-admin",
    "quitar-admin",
    "restablecer-contrasena",
)


def main() -> None:
    """Arranca el servidor web, o migra el esquema con ``etlmaster migrar``."""
    argumentos = sys.argv[1:]
    if argumentos in (["--help"], ["-h"], ["ayuda"]):
        print(_USO)
        return
    config = obtener_config()
    if argumentos and argumentos[0] == "programador":
        if len(argumentos) != 1:
            print("Uso: etlmaster programador")
            print(_USO)
            raise SystemExit(2)
        if config.modo_servidor:
            # G3.1: en servidor el programador de cada cuenta ya
            # corre con el servidor; este comando es del modo local.
            print(
                "«etlmaster programador» es el segundo plano del modo "
                "local y no hace falta en modo servidor: con "
                "ETLMASTER_MODO_SERVIDOR=1 el programador de cada "
                "cuenta ya corre con el servidor, sin ventana y con "
                "el equipo de la persona apagado mientras el servidor "
                "esté en marcha y la cuenta activa. No se ha "
                "arrancado nada."
            )
            raise SystemExit(1)
        _arrancar_programador_segundo_plano(config)
        return
    if argumentos == ["migrar"]:
        try:
            crear_repositorio(config.database_url).cerrar()
        except Exception as error:
            _salir_base_inalcanzable("No se ha migrado", error)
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
    # G3.2: un solo programador por base. El cerrojo se intenta
    # antes de crear el servicio: si otro proceso lo tiene (segundo
    # plano u otra copia de la app), este servicio nace sin cerrar
    # como interrumpido lo que ese proceso vivo tenga en curso y sin
    # arrancar un segundo programador que duplicaría pasadas.
    titular: dict = {"cerrojo": None}
    parar_vigilancia = threading.Event()
    servicio = None
    restaurar_senales = None
    try:
        cerrojo, externo = _intentar_cerrojo_local(config)
        titular["cerrojo"] = cerrojo
        servicio = _abrir_servicio_local(
            config, externo, "la aplicación")
        if cerrojo is not None:
            servicio.iniciar_programador()
        else:
            _vigilar_relevo_programador(
                servicio, config, titular, parar_vigilancia)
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
        print(f"ETLMaster en {_url(host, config.puerto)}", flush=True)
        servidor_web = uvicorn.Server(uvicorn.Config(
            crear_app(servicio), host=host, port=config.puerto,
            access_log=False))
        # Parada limpia de la aplicación dueña (G3.2): uvicorn
        # instala sus manejadores y al salir restaura los anteriores
        # y relanza la señal capturada; con el manejador por defecto
        # SIGTERM mataba el proceso sin pasar por el finally que
        # espera la pasada entera. Con manejador propio instalado
        # antes, la señal relanzada declara la parada, el servidor
        # web para limpio y el finally espera la pasada, igual que
        # con Ctrl+C y que en el segundo plano. El manejador se
        # mantiene durante esa espera: una segunda señal declara
        # que ya se está parando y no corta ni corrompe nada.
        restaurar_senales = _instalar_parada_limpia_local(servidor_web)
        servidor_web.run()
    finally:
        parar_vigilancia.set()
        if servicio is not None:
            # Parada limpia también aquí: la pasada en curso termina
            # entera antes de soltar el cerrojo para el siguiente.
            servicio.detener_programador(timeout=None)
        if titular["cerrojo"] is not None:
            titular["cerrojo"].liberar()
        if restaurar_senales is not None:
            restaurar_senales()


def _salir_base_inalcanzable(que: str, error: Exception) -> None:
    """Sale con mensaje llano si la base no se puede abrir (G3.2).

    Qué pasó y qué revisar, sin traceback y sin escribir la URL de
    la base, que puede llevar credenciales: del error solo se
    enseña su texto llano ya redactado sin URL o, si no, su tipo.
    """
    print(
        f"{que}: no se ha podido abrir la base de datos. Revisa "
        "que, si la base es remota, su servidor esté en marcha y "
        "alcanzable desde este equipo; que ETLMASTER_DATABASE_URL "
        "en el .env apunte a la base correcta; y que la carpeta "
        "de la base local exista y tenga permiso de escritura. "
        "No queda ningún programador en marcha ni se ha creado "
        "estado a medias: corrige eso y vuelve a arrancar.")
    detalle = str(error)
    if isinstance(error, ValueError) and "://" not in detalle:
        print(detalle)
    else:
        print(f"Detalle para soporte: {type(error).__name__}.")
    raise SystemExit(1) from None


def _abrir_servicio_local(config, externo: bool, que: str) -> Servicio:
    """Servicio local sobre la base configurada, o salida en llano.

    Base inalcanzable, corrupta o sin permiso al arrancar la
    aplicación o el segundo plano: mensaje llano y salida 1, sin
    traceback y sin dejar estado a medias (el cerrojo lo suelta
    quien llama en su finally).
    """
    try:
        repo = crear_repositorio(config.database_url)
    except Exception as error:
        _salir_base_inalcanzable(f"No se ha arrancado {que}", error)
    try:
        return Servicio(repo, programador_externo=externo)
    except Exception as error:
        with contextlib.suppress(Exception):
            repo.cerrar()
        _salir_base_inalcanzable(f"No se ha arrancado {que}", error)
    raise AssertionError("inalcanzable")  # pragma: no cover


def _instalar_parada_limpia_local(servidor_web):
    """Manejador de parada de la aplicación local (G3.2).

    Declara la parada en llano y pide al servidor web que pare; la
    pasada en curso la espera el finally de ``main`` entera antes
    de salir. Segunda señal durante la espera: declara que ya se
    está parando y no corta nada. Devuelve cómo restaurar los
    manejadores anteriores al terminar del todo.
    """
    parada = {"pedida": False}

    def _pedir_parada(_senal, _marco) -> None:
        if parada["pedida"]:
            print(
                "Ya se está parando: si hay una pasada en curso, "
                "termina entera antes de salir.", flush=True)
        else:
            parada["pedida"] = True
            print(
                "Parando la aplicación: si hay una pasada en curso, "
                "termina entera antes de salir; no se corta a "
                "mitad.", flush=True)
        servidor_web.should_exit = True

    anteriores = {}
    for nombre in ("SIGINT", "SIGTERM", "SIGBREAK"):
        senal = getattr(signal, nombre, None)
        if senal is None:
            continue
        with contextlib.suppress(ValueError, OSError):
            anteriores[senal] = signal.signal(senal, _pedir_parada)

    def restaurar() -> None:
        for senal, anterior in anteriores.items():
            with contextlib.suppress(ValueError, OSError):
                signal.signal(senal, anterior)

    return restaurar


def _intentar_cerrojo_local(config):
    """Cerrojo del programador para la aplicación abierta (G3.2).

    Returns:
        (cerrojo, externo): cerrojo tomado y externo False si esta
        aplicación lleva el programador; (None, True) si ya lo lleva
        otro proceso o no se pudo crear el cerrojo, declarado en
        consola sin asustar. La aplicación abre igual en los dos
        casos; solo cambia quién hace las pasadas.
    """
    try:
        cerrojo = intentar_cerrojo_programador(
            config.database_url, config.datos_dir or None)
    except ErrorCerrojoProgramador as error:
        print(f"Aviso: {error}", flush=True)
        print(
            "La aplicación abre igual, pero sin arrancar su "
            "programador para no duplicar pasadas; se seguirá "
            "intentando tomar el cerrojo mientras esté abierta.",
            flush=True)
        return None, True
    if cerrojo is None:
        print(
            "Programación automática: ya hay un programador en "
            "marcha para esta base de datos (el segundo plano sin "
            "ventana u otra copia de la aplicación), así que esta "
            "ventana no arranca otro y no se duplican pasadas. "
            "Cerrar esta ventana no para las pasadas mientras ese "
            "programador siga; si se para, esta aplicación tomará "
            "el relevo.", flush=True)
        return None, True
    return cerrojo, False


def _vigilar_relevo_programador(servicio, config, titular,
                                parar_vigilancia) -> None:
    """Toma el relevo si el programador externo muere (G3.2).

    Sin esto, cerrar el segundo plano con la aplicación abierta
    dejaría las pasadas paradas en silencio hasta reabrirla, y la
    verdad declarada es «con la aplicación abierta corre». Al tomar
    el cerrojo se cierra en llano lo que quedara a medias y la
    primera revisión declara omitida lo vencido hace más de
    2 minutos, como al arrancar.
    """

    def vigilar() -> None:
        while not parar_vigilancia.wait(5):
            try:
                cerrojo = intentar_cerrojo_programador(
                    config.database_url, config.datos_dir or None)
            except ErrorCerrojoProgramador:
                continue
            if cerrojo is None:
                continue
            if parar_vigilancia.is_set():
                cerrojo.liberar()
                return
            titular["cerrojo"] = cerrojo
            # Si cerrar lo interrumpido falla, el relevo no se queda
            # a medias con el cerrojo tomado y sin programador: la
            # primera revisión declara lo vencido igualmente.
            with contextlib.suppress(Exception):
                servicio.cerrar_interrumpidas()
            servicio.programador_externo = False
            servicio.iniciar_programador()
            print(
                "Programación automática: el programador que corría "
                "en otro proceso se ha parado y esta aplicación ha "
                "tomado el relevo; las pasadas siguen con la "
                "aplicación abierta.",
                flush=True)
            return

    threading.Thread(
        target=vigilar, name="relevo-programador-etlmaster",
        daemon=True).start()


def _arrancar_programador_segundo_plano(config) -> None:
    """Programador en segundo plano sin ventana ni puerto (G3.2).

    Solo el programador de pasadas sobre la misma base local. Si ya
    hay un programador para esta base (la aplicación abierta u otro
    segundo plano) se niega sin tocar nada: el cerrojo se intenta
    antes de crear el repositorio y el servicio, así que ni migra
    ni cierra interrumpidas ajenas. Parada limpia con Ctrl+C o
    SIGTERM: la pasada en curso termina entera antes de salir.
    """
    try:
        cerrojo = intentar_cerrojo_programador(
            config.database_url, config.datos_dir or None)
    except ErrorCerrojoProgramador as error:
        print(f"No se ha arrancado: {error}")
        raise SystemExit(1) from None
    if cerrojo is None:
        print(
            "No se ha arrancado: ya hay un programador en marcha "
            "para esta base de datos (la aplicación abierta u otro "
            "segundo plano) y nunca corren dos a la vez, para no "
            "duplicar pasadas. No se ha tocado nada. Si quieres que "
            "las pasadas las lleve el segundo plano, cierra antes la "
            "aplicación (o para el otro segundo plano) y vuelve a "
            "lanzar «etlmaster programador».")
        raise SystemExit(1)
    servicio = None
    try:
        servicio = _abrir_servicio_local(
            config, False, "el programador en segundo plano")
        # Señales antes de arrancar el hilo: una parada pedida en
        # cuanto arranca también es limpia, no un corte a mitad.
        parar = threading.Event()

        def _pedir_parada(_senal, _marco) -> None:
            if parar.is_set():
                print(
                    "Ya se está parando: la pasada en curso termina "
                    "entera antes de salir.", flush=True)
            parar.set()

        for nombre in ("SIGINT", "SIGTERM", "SIGBREAK"):
            senal = getattr(signal, nombre, None)
            if senal is not None:
                signal.signal(senal, _pedir_parada)
        print(
            "Programador de ETLMaster en segundo plano en marcha, "
            "sin ventana y sin abrir ningún puerto: ejecuta las "
            "pasadas programadas a su hora mientras este proceso "
            "siga en marcha, el equipo esté encendido y tu sesión "
            "abierta. Cerrar la ventana de la aplicación no lo "
            "para, y abrirla no arranca otro programador.",
            flush=True)
        print(
            "Si este proceso se para (o el equipo se apaga o cierras "
            "sesión) y vuelve cuando han pasado 2 minutos o menos "
            "desde la hora de una pasada, la pasada se ejecuta "
            "entonces; si la parada fue más larga, la vez queda "
            "omitida declarada al volver, sin ejecutarse de golpe. "
            "Nunca se avisa por correo.",
            flush=True)
        print(
            "El arranque automático al iniciar sesión llegará con "
            "el instalador: hoy el segundo plano se arranca a mano "
            "con «etlmaster programador».",
            flush=True)
        print(
            "Para pararlo, pulsa Ctrl+C en esta terminal: si hay "
            "una pasada en curso, termina entera antes de salir.",
            flush=True)
        servicio.iniciar_programador()
        parar.wait()
        print(
            "Parando el programador en segundo plano: si hay una "
            "pasada en curso, termina entera antes de salir.",
            flush=True)
    finally:
        if servicio is not None:
            servicio.detener_programador(timeout=None)
        cerrojo.liberar()
    print(
        "Programador en segundo plano parado. Con la aplicación "
        "cerrada y sin segundo plano, las pasadas no se ejecutarán "
        "a su hora y quedarán omitidas declaradas al volver.",
        flush=True)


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
    from etlmaster.registro import ACTOR_ADMINISTRACION_LOCAL_OBJ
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
    if argumentos[0] == "restablecer-contrasena":
        if len(argumentos) != 2:
            print("Uso: etlmaster restablecer-contrasena <correo>")
            raise SystemExit(2)
        gestor = gestor_desde_config()
        gestor.iniciar_programadores = False
        if gestor.cuenta_por_correo(argumentos[1]) is None:
            print(f"No hay ninguna cuenta con el correo {argumentos[1]} en este servidor.")
            raise SystemExit(1)
        # Nunca como argumento: quedaría en el historial del
        # terminal. Se pide por terminal, sin eco, dos veces.
        import getpass

        nueva = getpass.getpass("Contraseña nueva (mínimo 10 caracteres): ")
        if nueva != getpass.getpass("Repite la contraseña nueva: "):
            print("Las dos contraseñas no coinciden; no se ha cambiado nada.")
            raise SystemExit(1)
        try:
            gestor.restablecer_contrasena_local(argumentos[1], nueva)
        except ErrorServidor as error:
            print(str(error))
            raise SystemExit(1) from None
        print(
            f"Contraseña restablecida para {argumentos[1]}; sus "
            "sesiones se han cerrado. Dísela por un camino seguro."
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
            destino.write_bytes(gestor.copia_cuenta(
                cuenta, actor=ACTOR_ADMINISTRACION_LOCAL_OBJ,
                descargada=False))
            print(f"Copia de {correo} guardada en {destino}.")
        else:
            contenido = Path(ruta).read_bytes()
            config = obtener_config()
            resultado = gestor.restaurar_cuenta(
                cuenta, contenido,
                max_bytes=config.max_subida_mb * 1024 * 1024,
                actor=ACTOR_ADMINISTRACION_LOCAL_OBJ,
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
    print(
        f"Cuentas activas con programador arrancado: {cuentas}. "
        f"Datos en {gestor.raiz}.")
    print(
        "Programación automática en el servidor: corre sin "
        "ventana mientras el servidor esté en marcha y la cuenta "
        "activa; si el servidor se para y vuelve cuando han "
        "pasado 2 minutos o menos desde su hora, la pasada se "
        "ejecuta entonces, y si la parada fue más larga la vez "
        "queda omitida declarada al volver. Como mucho "
        f"{gestor.max_pasadas_simultaneas} pasadas a la vez en "
        "todo el servidor y una por cuenta: las demás esperan "
        "turno sin omitirse por esperar.")
    estado_registro = gestor.estado_registro()
    if estado_registro["registro_expreso"]:
        texto_registro = (
            "abierto a cualquiera (ETLMASTER_REGISTRO_ABIERTO=1).")
    elif estado_registro["primera_cuenta_pendiente"] and \
            estado_registro["registro_abierto"]:
        texto_registro = (
            "solo para crear la primera cuenta, que administrará; "
            "después se cierra.")
    else:
        texto_registro = (
            "cerrado; las cuentas nuevas las crea administración.")
    print("Registro de cuentas nuevas: " + texto_registro)
    if len((config.llave_maestra or "").strip()) < 16:
        print(
            "AVISO llaves guardadas: sin ETLMASTER_LLAVE_MAESTRA "
            "(al menos 16 caracteres, solo en el entorno del "
            "servidor) no se pueden guardar llaves de fuentes "
            "cifradas por cuenta; las pasadas de fuentes que "
            "necesitan llave avisarán sin pisar cifras hasta "
            "configurarla y guardar cada llave.")
    print(
        "Sesión: se cierra a los "
        f"{gestor.sesion_inactividad_minutos:g} minutos sin uso "
        "(aviso 2 minutos antes) y como máximo a las "
        f"{gestor.sesion_horas} horas.")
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
