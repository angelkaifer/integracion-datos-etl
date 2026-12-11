"""Configuración de ETLMaster desde variables de entorno con prefijo ETLMASTER_.

Sin variables definidas, la aplicación funciona en local con SQLite
(``etlmaster.db`` en el directorio de trabajo) en http://127.0.0.1:8103/.
Para usar Postgres basta definir ``ETLMASTER_DATABASE_URL`` con una URL de
SQLAlchemy, por ejemplo ``postgresql+psycopg://usuario:clave@host:5432/etlmaster``.
"""

from pydantic import Field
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
    """

    model_config = SettingsConfigDict(env_prefix="ETLMASTER_", extra="ignore")

    database_url: str = "sqlite:///etlmaster.db"
    puerto: int = 8103
    host: str = "127.0.0.1"
    retencion_cargas: int = Field(default=0, ge=0)


def obtener_config() -> Config:
    """Lee la configuración actual del entorno.

    Returns:
        Config con los valores de las variables ``ETLMASTER_*`` o los
        valores por defecto locales si no están definidas.
    """
    return Config()
