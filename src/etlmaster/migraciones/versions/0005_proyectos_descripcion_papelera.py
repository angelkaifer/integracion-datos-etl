"""Proyectos con descripción, archivado y papelera (rediseño fase 2).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Añade descripción, archivado y fecha de papelera a proyectos."""
    op.add_column(
        "proyectos", sa.Column("descripcion", sa.Text(), nullable=False, server_default="")
    )
    op.add_column(
        "proyectos", sa.Column("archivado", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("proyectos", sa.Column("eliminado_en", sa.String(), nullable=True))


def downgrade() -> None:
    """Quita las columnas de la fase 2 (se pierde esa información)."""
    op.drop_column("proyectos", "eliminado_en")
    op.drop_column("proyectos", "archivado")
    op.drop_column("proyectos", "descripcion")
