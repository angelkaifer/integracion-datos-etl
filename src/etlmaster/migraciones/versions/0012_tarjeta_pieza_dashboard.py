"""Tarjeta del banco en el dashboard: fuente pieza en informes (0.10.43).

El elemento del panel gana una fuente alternativa, la pieza de
análisis del banco de construcción: ``informes.pieza_id`` nueva y
``informes.salida_id`` pasa a admitir nulo, porque cada tarjeta tiene
exactamente una fuente (salida o pieza). ``pieza_id`` va sin clave
foránea a propósito: borrar la pieza no borra su tarjeta en silencio,
la deja marcada sin origen. Informes actuales intactos y el elemento
R anterior convive tal cual. Compatible e idempotente: si la columna
ya existe (base creada con el esquema nuevo), se deja como está.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def _columnas(tabla: str) -> dict[str, dict]:
    """Columnas actuales de una tabla, por nombre."""
    inspector = sa.inspect(op.get_bind())
    return {columna["name"]: columna for columna in inspector.get_columns(tabla)}


def _foto_vinculo_copias() -> bool:
    """Guarda el vínculo copia→informe antes de recrear ``informes``.

    En SQLite, recrear la tabla con batch borra la antigua y la clave
    foránea de ``copias_informe`` (SET NULL) desvincularía las copias
    congeladas de su informe: la copia se conserva, pero perdería su
    tarjeta. La foto en tabla temporal permite restaurar el vínculo.
    """
    if "copias_informe" not in sa.inspect(op.get_bind()).get_table_names():
        return False
    op.execute(
        sa.text(
            "CREATE TEMPORARY TABLE _copias_0012 AS "
            "SELECT id, informe_id FROM copias_informe "
            "WHERE informe_id IS NOT NULL"
        )
    )
    return True


def _restaurar_vinculo_copias(hay_foto: bool) -> None:
    """Devuelve a cada copia su informe tras recrear la tabla."""
    if not hay_foto:
        return
    op.execute(
        sa.text(
            "UPDATE copias_informe SET informe_id = ("
            "SELECT informe_id FROM _copias_0012 "
            "WHERE _copias_0012.id = copias_informe.id) "
            "WHERE id IN (SELECT id FROM _copias_0012)"
        )
    )
    op.execute(sa.text("DROP TABLE _copias_0012"))


def upgrade() -> None:
    """Añade ``pieza_id`` y deja ``salida_id`` anulable, sin tocar datos."""
    columnas = _columnas("informes")
    if "pieza_id" not in columnas:
        op.add_column("informes", sa.Column("pieza_id", sa.String(), nullable=True))
        op.create_index("ix_informes_pieza_id", "informes", ["pieza_id"])
    if not _columnas("informes")["salida_id"]["nullable"]:
        # SQLite no altera la nulabilidad en sitio: batch recrea la
        # tabla conservando filas, índices y claves foráneas. En
        # Postgres el mismo batch es un ALTER directo.
        foto = _foto_vinculo_copias()
        with op.batch_alter_table("informes") as lote:
            lote.alter_column(
                "salida_id",
                existing_type=sa.String(),
                nullable=True,
            )
        _restaurar_vinculo_copias(foto)


def downgrade() -> None:
    """Retira la fuente pieza; las tarjetas de pieza no caben en 0011.

    Una tarjeta de pieza no tiene salida que la represente en el
    esquema anterior, así que al bajar se retiran solo esas tarjetas
    (sus copias congeladas quedan conservadas, como al borrar un
    informe) y el resto queda como estaba.
    """
    columnas = _columnas("informes")
    if "pieza_id" in columnas:
        op.execute(sa.text("DELETE FROM informes WHERE pieza_id IS NOT NULL"))
        indices = {indice["name"] for indice in sa.inspect(op.get_bind()).get_indexes("informes")}
        if "ix_informes_pieza_id" in indices:
            op.drop_index("ix_informes_pieza_id", table_name="informes")
        foto = _foto_vinculo_copias()
        with op.batch_alter_table("informes") as lote:
            lote.drop_column("pieza_id")
            lote.alter_column(
                "salida_id",
                existing_type=sa.String(),
                nullable=False,
            )
        _restaurar_vinculo_copias(foto)
