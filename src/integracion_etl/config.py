"""Configuración por entorno (pydantic-settings).

Prefijo ETL_. La URL de base de datos admite SQLite (por defecto) y
Postgres; las credenciales de la API real solo llegan por entorno.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    """Ajustes de la aplicación, leídos de entorno o de .env."""

    model_config = SettingsConfigDict(env_prefix="ETL_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./datos.db"
    api_base_url: str = ""
    api_token: str = ""


def cargar_ajustes() -> Ajustes:
    """Devuelve los ajustes efectivos."""
    return Ajustes()
