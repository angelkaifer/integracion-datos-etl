"""Reglas de aviso del Dashboard (F6 Grupo 1, D1 solo fijo, D2 cuatro familias).

Tabla nueva, sin tocar las existentes: ``dashboard_reglas_aviso``
guarda la regla que la persona crea («avísame si…») con su recorte
congelado declarado en el documento validado en el borde. No vive en
la definición del panel: el autosave no la pisa. Borrar el panel la
deja declarada sin panel de origen (SET NULL) vigilando su cifra;
borrar el proyecto se la lleva en cascada. Compatible e idempotente:
si la tabla ya existe (creación a medias), no se toca.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea la tabla de reglas de aviso si aún no existe."""
    conexion = op.get_bind()
    tablas = set(sa.inspect(conexion).get_table_names())
    if "dashboard_reglas_aviso" in tablas:
        return
    op.create_table(
        "dashboard_reglas_aviso",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "proyecto_id",
            sa.String(),
            sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "panel_id",
            sa.String(),
            sa.ForeignKey("dashboard_paneles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("salida_id", sa.String(), nullable=False),
        sa.Column(
            "estado", sa.String(), nullable=False, server_default="activa"),
        sa.Column(
            "urgencia", sa.String(), nullable=False, server_default="menor"),
        sa.Column("regla_json", sa.Text(), nullable=False),
        sa.Column(
            "version_esquema", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("creada_en", sa.String(), nullable=False),
        sa.Column("actualizada_en", sa.String(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.create_index(
        "ix_dashboard_reglas_aviso_proyecto_id",
        "dashboard_reglas_aviso",
        ["proyecto_id"],
    )
    op.create_index(
        "ix_dashboard_reglas_aviso_panel_id",
        "dashboard_reglas_aviso",
        ["panel_id"],
    )


def downgrade() -> None:
    """Retira las reglas de aviso; el resto queda como estaba."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "dashboard_reglas_aviso" in tablas:
        op.drop_table("dashboard_reglas_aviso")
