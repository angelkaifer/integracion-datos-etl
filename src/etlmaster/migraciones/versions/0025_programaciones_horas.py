"""Varias horas el mismo día en una programación (G2.1).

Una columna nueva y anulable, ``horas_json``, con la lista de horas
«HH:MM» del día. Las programaciones guardadas antes no la tienen:
quedan a nulo y valen por su única hora de siempre (hora/minuto,
que siguen siendo la primera). Compatible e idempotente: si la
columna ya existe (base creada con el esquema nuevo), no se toca;
si la tabla aún no existe, tampoco (la creará su migración y esta
columna llegará al pasar por aquí en orden).

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Añade horas_json a programaciones si aún no está."""
    conexion = op.get_bind()
    inspector = sa.inspect(conexion)
    if "programaciones" not in set(inspector.get_table_names()):
        return
    columnas = {columna["name"] for columna in inspector.get_columns("programaciones")}
    if "horas_json" not in columnas:
        op.add_column("programaciones", sa.Column("horas_json", sa.Text(), nullable=True))


def downgrade() -> None:
    """Quita horas_json; cada programación vuelve a su primera hora."""
    conexion = op.get_bind()
    inspector = sa.inspect(conexion)
    if "programaciones" not in set(inspector.get_table_names()):
        return
    columnas = {columna["name"] for columna in inspector.get_columns("programaciones")}
    if "horas_json" in columnas:
        with op.batch_alter_table("programaciones") as lote:
            lote.drop_column("horas_json")
