"""Paneles del Dashboard y su historial de versiones (0.11.47).

Dos tablas nuevas, sin tocar las existentes: ``dashboard_paneles``
(la composición guardada de cada panel del lienzo Dashboard, como
JSON validado en el borde) y ``dashboard_versiones`` (foto de la
composición antes de cada guardado, para poder volver). Borrar un
proyecto borra sus paneles en cascada, como el resto de lo suyo.
Compatible e idempotente.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-16
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea las tablas de paneles del Dashboard, sin tocar datos."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "dashboard_paneles" not in tablas:
        op.create_table(
            "dashboard_paneles",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("nombre", sa.String(), nullable=False),
            sa.Column("definicion_json", sa.Text(), nullable=False),
            sa.Column("orden", sa.Integer(), nullable=False),
            sa.Column("creado_en", sa.String(), nullable=False),
            sa.Column("actualizado_en", sa.String(), nullable=False),
        )
        op.create_index("ix_dashboard_paneles_proyecto_id", "dashboard_paneles", ["proyecto_id"])
    if "dashboard_versiones" not in tablas:
        op.create_table(
            "dashboard_versiones",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "panel_id",
                sa.String(),
                sa.ForeignKey("dashboard_paneles.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("definicion_json", sa.Text(), nullable=False),
            sa.Column("motivo", sa.String(), nullable=False, server_default=""),
            sa.Column("creada_en", sa.String(), nullable=False),
            sa.Column("orden", sa.Integer(), nullable=False),
        )
        op.create_index("ix_dashboard_versiones_panel_id", "dashboard_versiones", ["panel_id"])


def downgrade() -> None:
    """Retira los paneles del Dashboard; el resto queda como estaba."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "dashboard_versiones" in tablas:
        op.drop_table("dashboard_versiones")
    if "dashboard_paneles" in tablas:
        op.drop_table("dashboard_paneles")
