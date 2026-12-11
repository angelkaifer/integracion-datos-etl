"""Copias congeladas conservadas al eliminar su informe (0.7.4).

La copia guarda también el proyecto y el nombre del informe al
exportar; al borrar el informe, ``informe_id`` queda a NULL y el
registro (fecha y destino) sigue visible en el dashboard.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Recrea copias_informe con proyecto, nombre y SET NULL."""
    op.create_table(
        "copias_informe_nueva",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "informe_id",
            sa.String(),
            sa.ForeignKey("informes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "proyecto_id",
            sa.String(),
            sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("informe_nombre", sa.String(), nullable=True),
        sa.Column("fecha", sa.String(), nullable=False),
        sa.Column("destino", sa.String(), nullable=False),
        sa.Column("formato", sa.String(), nullable=False),
        sa.Column("datos_json", sa.Text(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.execute(
        "INSERT INTO copias_informe_nueva "
        "(id, informe_id, proyecto_id, informe_nombre, fecha, destino, "
        "formato, datos_json, orden) "
        "SELECT c.id, c.informe_id, i.proyecto_id, i.nombre, c.fecha, "
        "c.destino, c.formato, c.datos_json, c.orden "
        "FROM copias_informe c LEFT JOIN informes i ON i.id = c.informe_id"
    )
    op.drop_table("copias_informe")
    op.rename_table("copias_informe_nueva", "copias_informe")
    op.create_index("ix_copias_informe_informe_id", "copias_informe", ["informe_id"])
    op.create_index("ix_copias_informe_proyecto_id", "copias_informe", ["proyecto_id"])


def downgrade() -> None:
    """Vuelve al esquema anterior; las copias sin informe se pierden."""
    op.create_table(
        "copias_informe_nueva",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "informe_id",
            sa.String(),
            sa.ForeignKey("informes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fecha", sa.String(), nullable=False),
        sa.Column("destino", sa.String(), nullable=False),
        sa.Column("formato", sa.String(), nullable=False),
        sa.Column("datos_json", sa.Text(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.execute(
        "INSERT INTO copias_informe_nueva "
        "(id, informe_id, fecha, destino, formato, datos_json, orden) "
        "SELECT id, informe_id, fecha, destino, formato, datos_json, orden "
        "FROM copias_informe WHERE informe_id IS NOT NULL"
    )
    op.drop_table("copias_informe")
    op.rename_table("copias_informe_nueva", "copias_informe")
    op.create_index("ix_copias_informe_informe_id", "copias_informe", ["informe_id"])
