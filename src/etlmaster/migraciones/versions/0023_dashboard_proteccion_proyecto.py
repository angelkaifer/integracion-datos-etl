"""Asistente de protección por proyecto (F7 Grupo 6, D9 A).

Una fila por proyecto cuando la persona terminó o saltó el
asistente «Proteger tu panel, paso a paso» la primera vez que
abrió su Dashboard: resultado y pasos saltados declarados, sin
valores personales. Sin fila, todavía no ha saltado. Borrar el
proyecto se la lleva en cascada. Compatible e idempotente: si la
tabla ya existe, no se toca.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea el estado del asistente si aún no existe."""
    conexion = op.get_bind()
    tablas = set(sa.inspect(conexion).get_table_names())
    if "dashboard_proteccion_proyecto" not in tablas:
        op.create_table(
            "dashboard_proteccion_proyecto",
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("resultado", sa.String(), nullable=False),
            sa.Column(
                "pasos_saltados_json", sa.Text(), nullable=False,
                server_default="[]"),
            sa.Column("fecha", sa.String(), nullable=False),
            sa.Column(
                "version_esquema", sa.Integer(), nullable=False,
                server_default="1"),
        )


def downgrade() -> None:
    """Retira el estado; el asistente volvería a saltar una vez."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "dashboard_proteccion_proyecto" in tablas:
        op.drop_table("dashboard_proteccion_proyecto")
