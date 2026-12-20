"""Marca persistente de personales (F7 Grupo 1, D1 A).

Por proyecto y nombre de columna normalizado, único por proyecto:
estado personal/se_puede_ensenar, origen y fecha de lo que la
persona confirmó. Borrar el proyecto se las lleva en cascada; la
papelera no las toca. Sin valores de ninguna columna.
Compatible e idempotente: si la tabla ya existe, no se toca.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea las marcas de personales si aún no existen."""
    conexion = op.get_bind()
    tablas = set(sa.inspect(conexion).get_table_names())
    if "dashboard_marcas_personales" not in tablas:
        op.create_table(
            "dashboard_marcas_personales",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("nombre", sa.String(), nullable=False),
            sa.Column(
                "nombre_normalizado", sa.String(), nullable=False),
            sa.Column("estado", sa.String(), nullable=False),
            sa.Column("origen", sa.String(), nullable=False),
            sa.Column("fecha", sa.String(), nullable=False),
            sa.Column("creada_en", sa.String(), nullable=False),
            sa.Column(
                "version_esquema", sa.Integer(), nullable=False,
                server_default="1"),
        )
        op.create_index(
            "ix_dashboard_marcas_personales_proyecto_id",
            "dashboard_marcas_personales",
            ["proyecto_id"],
        )
        op.create_index(
            "uq_dashboard_marca_personal_proyecto_columna",
            "dashboard_marcas_personales",
            ["proyecto_id", "nombre_normalizado"],
            unique=True,
        )


def downgrade() -> None:
    """Retira las marcas; la detección por nombre sigue mandando."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "dashboard_marcas_personales" in tablas:
        op.drop_table("dashboard_marcas_personales")
