"""Fuentes con origen, identidad y detalle (llegada completa, 0.2).

Sustituye a la antigua migración suave manual que añadía estas columnas
al arrancar: ahora es una migración versionada y una base creada por la
0.1 se actualiza conservando sus datos.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Añade origen, identidad y detalle a las fuentes."""
    op.add_column(
        "fuentes",
        sa.Column("origen", sa.String(), nullable=False, server_default="archivo"),
    )
    op.add_column(
        "fuentes",
        sa.Column("identidad", sa.String(), nullable=False, server_default=""),
    )
    op.add_column(
        "fuentes",
        sa.Column("detalle_json", sa.Text(), nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    """Quita origen, identidad y detalle de las fuentes."""
    with op.batch_alter_table("fuentes") as lote:
        lote.drop_column("detalle_json")
        lote.drop_column("identidad")
        lote.drop_column("origen")
