"""Columnas por carga: historial fiel y filas compactas (0.11.12).

Cada carga guarda los nombres de columna con los que llegó
(``cargas.columnas_json``): al recargar con las columnas reordenadas,
las cargas antiguas se leen con su propio orden y no con el esquema
nuevo de la fuente, y las filas vuelven a guardarse como lista de
valores sin repetir los nombres por fila. Las cargas anteriores a
esta migración quedan con NULL y se leen como hasta ahora (dict con
nombres, o lista con las columnas actuales de la fuente).
Compatible e idempotente.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-15
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Añade ``columnas_json`` a cargas, sin tocar datos."""
    inspector = sa.inspect(op.get_bind())
    if "cargas" not in inspector.get_table_names():
        return
    columnas = {columna["name"] for columna in inspector.get_columns("cargas")}
    if "columnas_json" not in columnas:
        op.add_column("cargas", sa.Column("columnas_json", sa.String(), nullable=True))


def downgrade() -> None:
    """No retira la columna: es compatible hacia atrás.

    Una versión anterior ignora ``columnas_json`` y sigue leyendo el
    historial como dict/lista con las columnas de la fuente; borrarla
    solo perdería el orden propio de cada carga.
    """
