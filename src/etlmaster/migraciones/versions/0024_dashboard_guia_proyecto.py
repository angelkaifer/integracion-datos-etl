"""Visita guiada de primera vez por proyecto (F8 G5, corrección 2).

Una fila por proyecto cuando la persona minimizó o terminó la
visita guiada: minimizar se recuerda y no reaparece en panel
nuevo, al cambiar de proyecto y volver ni en sesión nueva;
repetirla a petición no consulta esta memoria. Sin fila, todavía
no ha saltado (o vale la bandera de un panel anterior a esta
versión, que la aplicación sigue leyendo). Borrar el proyecto se
la lleva en cascada. Compatible e idempotente: si la tabla ya
existe, no se toca.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea el estado de la visita guiada si aún no existe."""
    conexion = op.get_bind()
    tablas = set(sa.inspect(conexion).get_table_names())
    if "dashboard_guia_proyecto" not in tablas:
        op.create_table(
            "dashboard_guia_proyecto",
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("resultado", sa.String(), nullable=False),
            sa.Column("fecha", sa.String(), nullable=False),
            sa.Column(
                "version_esquema", sa.Integer(), nullable=False,
                server_default="1"),
        )


def downgrade() -> None:
    """Retira el estado; la guía volvería a saltar una vez."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "dashboard_guia_proyecto" in tablas:
        op.drop_table("dashboard_guia_proyecto")
