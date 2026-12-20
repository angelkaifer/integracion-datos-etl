"""Registro con «quién» (F7 Grupo 2, D6 A).

Tabla ``registro`` estructurada (tipo cerrado, fecha UTC, actor,
texto llano, proyecto/panel si aplica, resultado) y firma en la
actividad del proyecto. Sin valores personales, sin secretos y
sin IP. Borrar el proyecto se lleva sus hechos en cascada; las
líneas de actividad anteriores quedan sin actor y se enseñan
«sin registrar quién». Compatible e idempotente: lo que ya
existe no se toca.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea el registro y la firma de actividad si aún no existen."""
    conexion = op.get_bind()
    inspector = sa.inspect(conexion)
    tablas = set(inspector.get_table_names())
    if "registro" not in tablas:
        op.create_table(
            "registro",
            sa.Column("id", sa.Integer(), primary_key=True,
                      autoincrement=True),
            sa.Column("fecha", sa.String(), nullable=False),
            sa.Column("actor_tipo", sa.String(), nullable=False),
            sa.Column("actor_cuenta_id", sa.String(), nullable=True),
            sa.Column("actor_correo", sa.String(), nullable=True),
            sa.Column("actor_rol", sa.String(), nullable=True),
            sa.Column("tipo", sa.String(), nullable=False),
            sa.Column("texto", sa.Text(), nullable=False),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column("panel_id", sa.String(), nullable=True),
            sa.Column("objetivo_correo", sa.String(), nullable=True),
            sa.Column(
                "resultado", sa.String(), nullable=False,
                server_default="hecho"),
            sa.Column(
                "detalle_json", sa.Text(), nullable=False,
                server_default="{}"),
        )
        op.create_index(
            "ix_registro_proyecto_id", "registro", ["proyecto_id"])
    if "actividad" in tablas:
        columnas = {
            columna["name"]
            for columna in inspector.get_columns("actividad")}
        for nombre in ("actor_tipo", "actor_cuenta_id",
                       "actor_correo", "actor_rol"):
            if nombre not in columnas:
                op.add_column(
                    "actividad",
                    sa.Column(nombre, sa.String(), nullable=True))


def downgrade() -> None:
    """Retira el registro; la actividad conserva su firma."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "registro" in tablas:
        op.drop_table("registro")
