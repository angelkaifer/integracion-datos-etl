"""Versión de la declaración de destino (corrección G2.2 0.11.244).

El aviso persistente de «resultado no dejado en la carpeta» queda
atado a la declaración de destino que falló: quitar el destino y
redeclarar uno nuevo ya no resucita el aviso viejo con su texto y
ruta antiguos. ``programaciones.destino_version`` sube al declarar,
quitar o cambiar la carpeta o la salida, y cada ejecución guarda
con qué versión se intentó la entrega. Las filas anteriores quedan
a nulo: el historial viejo se lee como hasta ahora y la primera
redeclaración ya sube la versión. Compatible e idempotente, como
la 0026.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

_COLUMNAS = {
    "programaciones": (("destino_version", sa.Integer()),),
    "ejecuciones_programadas": (("destino_version", sa.Integer()),),
}


def upgrade() -> None:
    """Añade las columnas de versión de destino si aún no están."""
    conexion = op.get_bind()
    inspector = sa.inspect(conexion)
    tablas = set(inspector.get_table_names())
    for tabla, columnas in _COLUMNAS.items():
        if tabla not in tablas:
            continue
        existentes = {
            columna["name"]
            for columna in inspector.get_columns(tabla)}
        for nombre, tipo in columnas:
            if nombre not in existentes:
                op.add_column(
                    tabla, sa.Column(nombre, tipo, nullable=True))


def downgrade() -> None:
    """Quita las columnas de versión; el aviso vuelve a lo de antes."""
    conexion = op.get_bind()
    inspector = sa.inspect(conexion)
    tablas = set(inspector.get_table_names())
    for tabla, columnas in _COLUMNAS.items():
        if tabla not in tablas:
            continue
        existentes = {
            columna["name"]
            for columna in inspector.get_columns(tabla)}
        presentes = [
            nombre for nombre, _tipo in columnas
            if nombre in existentes]
        if presentes:
            with op.batch_alter_table(tabla) as lote:
                for nombre in presentes:
                    lote.drop_column(nombre)
