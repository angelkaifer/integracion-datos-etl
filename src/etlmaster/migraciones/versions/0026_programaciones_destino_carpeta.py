"""Destino carpeta de la programación automática (G2.2, D1).

Columnas nuevas y anulables en ``programaciones`` (carpeta, salida,
formato CSV/Excel/HTML e incluir personales solo si se declaró) y
en ``ejecuciones_programadas`` (dónde quedó el archivo fechado o
por qué no se dejó). Las programaciones guardadas antes quedan a
nulo: sin destino, como hasta ahora, y su historial sin archivo.
Compatible e idempotente: si una columna ya existe (base creada
con el esquema nuevo), no se toca; si una tabla aún no existe,
tampoco (la creará su migración y estas columnas llegarán al
pasar por aquí en orden).

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

_COLUMNAS = {
    "programaciones": (
        ("destino_carpeta", sa.Text()),
        ("destino_salida_id", sa.String()),
        ("destino_formato", sa.String()),
        ("destino_personales", sa.Integer()),
    ),
    "ejecuciones_programadas": (
        ("destino_archivo", sa.Text()),
        ("destino_error", sa.Text()),
    ),
}


def upgrade() -> None:
    """Añade las columnas de destino si aún no están."""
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
    """Quita las columnas de destino; sin destino, como antes."""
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
