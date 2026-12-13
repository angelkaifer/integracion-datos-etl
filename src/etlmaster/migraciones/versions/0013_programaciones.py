"""Programación automática: programaciones e historial (0.10.55).

Dos tablas nuevas, sin tocar las existentes: ``programaciones`` (qué
proyecto se ejecuta entero, con qué horario en hora de Madrid y si
está activa) y ``ejecuciones_programadas`` (lo que pasó cada vez que
tocaba o se probó con «Ejecutar ahora», incluidas las omitidas con su
motivo en llano). Borrar un proyecto borra sus programaciones y su
historial en cascada, como el resto de lo suyo. Compatible e
idempotente: si las tablas ya existen (base creada con el esquema
nuevo), se dejan como están.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea las tablas de programación automática, sin tocar datos."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "programaciones" not in tablas:
        op.create_table(
            "programaciones",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("nombre", sa.String(), nullable=False),
            sa.Column("frecuencia", sa.String(), nullable=False),
            sa.Column("hora", sa.Integer(), nullable=False),
            sa.Column("minuto", sa.Integer(), nullable=False),
            sa.Column("dia_semana", sa.Integer(), nullable=True),
            sa.Column("dia_mes", sa.Integer(), nullable=True),
            sa.Column("activa", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("creada_en", sa.String(), nullable=False),
            sa.Column("proxima_en", sa.String(), nullable=True),
            sa.Column("ultima_en", sa.String(), nullable=True),
            sa.Column("orden", sa.Integer(), nullable=False),
        )
        op.create_index("ix_programaciones_proyecto_id", "programaciones", ["proyecto_id"])
    if "ejecuciones_programadas" not in tablas:
        op.create_table(
            "ejecuciones_programadas",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "programacion_id",
                sa.String(),
                sa.ForeignKey("programaciones.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("origen", sa.String(), nullable=False),
            sa.Column("prevista_para", sa.String(), nullable=False),
            sa.Column("estado", sa.String(), nullable=False),
            sa.Column("iniciada_en", sa.String(), nullable=True),
            sa.Column("terminada_en", sa.String(), nullable=True),
            sa.Column("resumen", sa.Text(), nullable=False, server_default=""),
            sa.Column("error", sa.Text(), nullable=False, server_default=""),
            sa.Column("orden", sa.Integer(), nullable=False),
        )
        op.create_index(
            "ix_ejecuciones_programadas_programacion_id",
            "ejecuciones_programadas",
            ["programacion_id"],
        )
        op.create_index(
            "ix_ejecuciones_programadas_proyecto_id",
            "ejecuciones_programadas",
            ["proyecto_id"],
        )


def downgrade() -> None:
    """Retira la programación automática; el resto queda como estaba."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "ejecuciones_programadas" in tablas:
        op.drop_table("ejecuciones_programadas")
    if "programaciones" in tablas:
        op.drop_table("programaciones")
