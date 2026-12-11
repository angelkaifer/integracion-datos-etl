"""Entorno de Alembic de ETLMaster.

Dos caminos: la app pasa una conexión ya abierta en
``config.attributes["connection"]`` al migrar al arrancar, y la CLI de
Alembic usa la URL de ``ETLMASTER_DATABASE_URL`` (o el SQLite local por
defecto).
"""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from etlmaster.persistencia import metadatos

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = metadatos


def _url() -> str:
    """URL de la base a migrar desde el entorno, como la app."""
    return os.environ.get("ETLMASTER_DATABASE_URL", "sqlite:///etlmaster.db")


def run_migrations_offline() -> None:
    """Migra sin conexión (genera SQL) con la URL del entorno."""
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Migra con conexión: la de la app si viene, o una nueva por URL."""
    conexion = config.attributes.get("connection")
    if conexion is not None:
        context.configure(connection=conexion, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
        return
    motor = create_engine(_url())
    with motor.connect() as conexion_nueva:
        context.configure(connection=conexion_nueva, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    motor.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
