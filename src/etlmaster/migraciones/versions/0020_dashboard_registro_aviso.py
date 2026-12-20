"""Registro e histórico de avisos (F6 Grupo 6, D9/D10).

Un evento por hecho de aviso con su fecha real y quién sin
inventar personas. ``regla_id`` y ``episodio_id`` no son claves
foráneas a propósito: borrar la regla se lleva sus episodios,
pero su historia queda declarada como de regla borrada; borrar
el proyecto sí se lleva el registro entero en cascada. El id
autoincremental ordena dos hechos en el mismo instante.
Compatible e idempotente: si la tabla ya existe, no se toca.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea el registro de avisos si aún no existe."""
    conexion = op.get_bind()
    tablas = set(sa.inspect(conexion).get_table_names())
    if "dashboard_registro_aviso" not in tablas:
        op.create_table(
            "dashboard_registro_aviso",
            sa.Column("id", sa.Integer(), primary_key=True,
                      autoincrement=True),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("regla_id", sa.String(), nullable=True),
            sa.Column("episodio_id", sa.String(), nullable=True),
            sa.Column("tipo", sa.String(), nullable=False),
            sa.Column("fecha", sa.String(), nullable=False),
            sa.Column("quien", sa.String(), nullable=False),
            sa.Column("texto", sa.Text(), nullable=False),
            sa.Column(
                "detalle_json", sa.Text(), nullable=False,
                server_default="{}"),
        )
        op.create_index(
            "ix_dashboard_registro_aviso_proyecto_id",
            "dashboard_registro_aviso",
            ["proyecto_id"],
        )
        op.create_index(
            "ix_dashboard_registro_aviso_regla_id",
            "dashboard_registro_aviso",
            ["regla_id"],
        )
        op.create_index(
            "ix_dashboard_registro_aviso_episodio_id",
            "dashboard_registro_aviso",
            ["episodio_id"],
        )


def downgrade() -> None:
    """Retira el registro; reglas, episodios y resúmenes quedan."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "dashboard_registro_aviso" in tablas:
        op.drop_table("dashboard_registro_aviso")
