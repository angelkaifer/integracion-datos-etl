"""Elementos del dashboard: tipo y parámetros (estadística y R, 0.7).

Los informes que ya existían quedan como tipo ``informe``; los nuevos
elementos «Resumen estadístico» y «Análisis con R» guardan su tipo y sus
parámetros en la misma tabla, con sus copias congeladas igual que los
demás.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Añade tipo y parámetros a los informes del dashboard."""
    op.add_column(
        "informes",
        sa.Column("tipo", sa.String(), nullable=False, server_default="informe"),
    )
    op.add_column(
        "informes",
        sa.Column("parametros_json", sa.Text(), nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    """Quita tipo y parámetros de los informes del dashboard."""
    with op.batch_alter_table("informes") as lote:
        lote.drop_column("parametros_json")
        lote.drop_column("tipo")
