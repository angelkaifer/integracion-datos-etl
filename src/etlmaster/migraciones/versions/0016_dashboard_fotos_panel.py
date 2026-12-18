"""Fotos históricas del panel del Dashboard (F4 Grupo 5, D3 A).

Tabla nueva, sin tocar las existentes: ``dashboard_fotos_panel``
guarda la foto fechada e inmutable de un panel (definición +
agregados ya calculados + procedencia/frescura de ese momento),
automática al cerrar cada periodo de comparación o manual con
«Guardar foto de hoy», con retención de 13 meses. No es una
versión de panel (solo composición, restaurable, poda a 30) ni una
copia de informe (filas congeladas): por eso tabla propia. Borrar
el panel o el proyecto se lleva sus fotos en cascada. El índice
único parcial hace en la base la idempotencia de la automática:
una por panel, periodo y granularidad. Compatible e idempotente:
si la tabla ya existe (creación a medias), no se toca.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea la tabla de fotos históricas si aún no existe."""
    conexion = op.get_bind()
    tablas = set(sa.inspect(conexion).get_table_names())
    if "dashboard_fotos_panel" in tablas:
        return
    op.create_table(
        "dashboard_fotos_panel",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "panel_id",
            sa.String(),
            sa.ForeignKey("dashboard_paneles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "proyecto_id",
            sa.String(),
            sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("disparador", sa.String(), nullable=False),
        sa.Column("clave_periodo", sa.String(), nullable=True),
        sa.Column("granularidad", sa.String(), nullable=True),
        sa.Column("periodo_etiqueta", sa.String(), nullable=False),
        sa.Column("tomada_en", sa.String(), nullable=False),
        sa.Column("definicion_json", sa.Text(), nullable=False),
        sa.Column("agregados_json", sa.Text(), nullable=False),
        sa.Column("procedencia_json", sa.Text(), nullable=False),
        sa.Column(
            "version_esquema", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "tamano_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.create_index(
        "ix_dashboard_fotos_panel_panel_id", "dashboard_fotos_panel", ["panel_id"])
    op.create_index(
        "ix_dashboard_fotos_panel_proyecto_id",
        "dashboard_fotos_panel",
        ["proyecto_id"],
    )
    op.create_index(
        "uq_dashboard_fotos_cierre",
        "dashboard_fotos_panel",
        ["panel_id", "clave_periodo", "granularidad"],
        unique=True,
        sqlite_where=sa.text("disparador = 'cierre'"),
        postgresql_where=sa.text("disparador = 'cierre'"),
    )


def downgrade() -> None:
    """Retira las fotos históricas; el resto queda como estaba."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "dashboard_fotos_panel" in tablas:
        op.drop_table("dashboard_fotos_panel")
