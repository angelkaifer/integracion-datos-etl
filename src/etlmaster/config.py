"""Configuración de ETLMaster desde variables de entorno con prefijo ETLMASTER_.

Sin variables definidas, la aplicación funciona en local con SQLite
(``etlmaster.db`` en el directorio de trabajo) en http://127.0.0.1:8103/.
Para usar Postgres basta definir ``ETLMASTER_DATABASE_URL`` con una URL de
SQLAlchemy, por ejemplo ``postgresql+psycopg://usuario:clave@host:5432/etlmaster``.
"""

from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """Ajustes de arranque leídos del entorno.

    Attributes:
        database_url: URL de SQLAlchemy de la base de datos. Por defecto,
            SQLite local; con ``ETLMASTER_DATABASE_URL`` se puede apuntar a
            Postgres sin tocar código.
        puerto: puerto HTTP del servidor (``ETLMASTER_PUERTO``).
        host: dirección de escucha (``ETLMASTER_HOST``); en contenedor se
            pone ``0.0.0.0`` para publicar el puerto.
        retencion_cargas: cargas que se conservan por fuente
            (``ETLMASTER_RETENCION_CARGAS``); 0 conserva todas, que es el
            valor por defecto, y N conserva las N más recientes purgando
            las antiguas al recargar.
        google_client_id: cliente OAuth «Desktop application» de Google
            (``ETLMASTER_GOOGLE_CLIENT_ID``); vacío = Sheets sin configurar.
        google_client_secret: secreto de ese cliente
            (``ETLMASTER_GOOGLE_CLIENT_SECRET``); solo en .env.
        google_token_path: dónde se guarda el token de Google; por defecto
            ``~/.etlmaster/google_token.json`` con permisos 0600.
        fuente_api_clave: clave para APIs web que la piden
            (``ETLMASTER_FUENTE_API_CLAVE``); solo en .env, nunca en la
            base de datos.
        fuente_api_destinos: destinos a los que la clave anterior
            puede viajar (``ETLMASTER_FUENTE_API_DESTINOS``, separados
            por comas: orígenes, anfitriones o ``*.dominio``). En modo
            servidor es obligatorio para usar la clave: ninguna cuenta
            puede hacer que la clave global viaje a un destino que
            administración no haya autorizado.
        rscript: ruta a ``Rscript`` si R no está en el PATH
            (``ETLMASTER_RSCRIPT``); vacío = se busca en el PATH, en la
            carpeta de datos de la app y, en Windows, en el registro.
        datos_dir: carpeta de datos de la app (``ETLMASTER_DATOS_DIR``);
            por defecto ``~/.etlmaster``. Ahí viven el R portable de la
            instalación guiada y la biblioteca de paquetes de R que
            gestiona la app.
        modo_servidor: servicio web multi-cliente con cuentas
            (``ETLMASTER_MODO_SERVIDOR=1``); apagado por defecto, el
            modo local de un solo usuario no cambia.
        servidor_dir: raíz de cuentas del modo servidor
            (``ETLMASTER_SERVIDOR_DIR``); por defecto
            ``~/.etlmaster-servidor``. Cada cuenta tiene ahí su propia
            base SQLite y su carpeta de datos.
        registro_abierto: registro público en modo servidor
            (``ETLMASTER_REGISTRO_ABIERTO``). Sin definir (None) solo
            se puede crear la primera cuenta, que administra; con
            ``=1`` cualquiera puede crear cuenta (apertura expresa) y
            con ``=0`` ni siquiera la primera.
        sesion_horas: duración máxima de la sesión en modo servidor
            (``ETLMASTER_SESION_HORAS``), aunque haya uso.
        sesion_inactividad_minutos: cierre de sesión sin uso en modo
            servidor (``ETLMASTER_SESION_INACTIVIDAD_MINUTOS``), 30
            por defecto; la interfaz avisa 2 minutos antes.
        proxies_confiables: IP o redes CIDR de proxies inversos de
            confianza (``ETLMASTER_PROXIES_CONFIABLES``, separadas por
            comas); solo desde ellos se creen ``X-Forwarded-For`` y
            ``X-Forwarded-Proto``. Vacío = solo el proxy de la misma
            máquina (loopback), como siempre.
        servidor_max_servicios: cota de servicios de cuenta en
            caché (``ETLMASTER_SERVIDOR_MAX_SERVICIOS``).
        servidor_max_sesiones: cota de sesiones vivas por cuenta
            (``ETLMASTER_SERVIDOR_MAX_SESIONES``); al entrar de nuevo
            se cierran las más antiguas.
        llave_maestra: clave maestra del servidor para cifrar en
            reposo las llaves guardadas de cada cuenta
            (``ETLMASTER_LLAVE_MAESTRA``, solo en .env, al menos 16
            caracteres; G4.1). Sin ella no se guardan llaves en el
            servidor y se declara en llano; nunca va a la base.
        servidor_max_pasadas: pasadas programadas a la vez en todo
            el servidor (``ETLMASTER_SERVIDOR_MAX_PASADAS``, 2 por
            defecto, G3.1); las demás cuentas esperan turno sin
            omitirse por esperar. La cota de servicios en caché no
            desaloja un programador vivo: con más cuentas activas
            que la cota, la caché crece hasta ellas para que cada
            cuenta siga programando sin ventana.
    """

    # El archivo .env junto a la aplicación sí se lee (fase 10: antes los
    # textos lo prometían y nadie lo cargaba). El entorno real manda.
    model_config = SettingsConfigDict(
        env_prefix="ETLMASTER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite:///etlmaster.db"
    puerto: int = Field(default=8103, ge=1, le=65535)
    host: str = "127.0.0.1"
    retencion_cargas: int = Field(default=0, ge=0)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_token_path: str = ""
    google_redirect_uri: str = ""
    fuente_api_clave: str = ""
    fuente_api_destinos: str = ""
    rscript: str = ""
    datos_dir: str = ""
    max_subida_mb: int = Field(default=100, ge=1)
    hosts_permitidos: str = ""
    # Acceso desde la red local (probar en el móvil): apagado por
    # defecto. Con ETLMASTER_RED_LOCAL=1 el servidor escucha también
    # en la red de casa y exige el código de sesión que se enseña en
    # la consola y en Ajustes; nunca se expone a internet.
    red_local: bool = False
    codigo_red_local: str = ""
    # Modo servidor multi-cliente (0.11.6): opt-in explícito. Sin
    # activarlo no hay cuentas ni registro y todo sigue como siempre.
    modo_servidor: bool = False
    servidor_dir: str = ""
    registro_abierto: bool | None = None
    sesion_horas: int = Field(default=24, ge=1, le=24 * 30)
    sesion_inactividad_minutos: int = Field(default=30, ge=1, le=24 * 60)
    proxies_confiables: str = ""
    servidor_max_servicios: int = Field(default=64, ge=1)
    servidor_max_sesiones: int = Field(default=10, ge=1)
    servidor_max_pasadas: int = Field(default=2, ge=1, le=16)
    # G4.1: maestra de entorno para cifrar llaves de fuentes por
    # cuenta en servidor. Vacía = no se guardan llaves (declarado).
    llave_maestra: str = ""

    @field_validator("red_local", "modo_servidor", mode="before")
    @classmethod
    def _vacio_es_apagado(cls, valor: Any) -> Any:
        # docker-compose pasa las variables vacías cuando no se
        # definen: vacío es apagado, no un error de arranque.
        return False if isinstance(valor, str) and not valor.strip() else valor

    @field_validator("registro_abierto", mode="before")
    @classmethod
    def _vacio_es_solo_primera(cls, valor: Any) -> Any:
        # Vacío (compose sin definir) = sin definir: solo la primera
        # cuenta. Abrir el registro a cualquiera exige un =1 expreso.
        return None if isinstance(valor, str) and not valor.strip() else valor

    @field_validator(
        "puerto",
        "retencion_cargas",
        "max_subida_mb",
        "sesion_horas",
        "sesion_inactividad_minutos",
        "servidor_max_servicios",
        "servidor_max_sesiones",
        "servidor_max_pasadas",
        mode="before",
    )
    @classmethod
    def _vacio_es_defecto(cls, valor: Any, info: Any) -> Any:
        # Igual que los sí/no: una variable vacía (compose sin
        # definir) es «sin definir», no un error de arranque.
        if isinstance(valor, str) and not valor.strip():
            return cls.model_fields[info.field_name].default
        return valor

    @field_validator("host", "database_url", mode="before")
    @classmethod
    def _obligatorio_no_vacio(cls, valor: Any, info: Any) -> Any:
        if isinstance(valor, str):
            valor = valor.strip()
            if not valor:
                raise ValueError(
                    f"ETLMASTER_{info.field_name.upper()} no puede estar vacío: "
                    "quita la variable para usar el valor por defecto."
                )
        return valor


def obtener_config() -> Config:
    """Lee la configuración actual del entorno.

    Returns:
        Config con los valores de las variables ``ETLMASTER_*`` o los
        valores por defecto locales si no están definidas.
    """
    return Config()
