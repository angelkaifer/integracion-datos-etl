"""Paneles del Dashboard y su historial de versiones.

Nacida en 0.11.47; reparación de esquema roto en 0.11.48.

Dos tablas nuevas, sin tocar las existentes: ``dashboard_paneles``
(la composición guardada de cada panel del lienzo Dashboard, como
JSON validado en el borde) y ``dashboard_versiones`` (foto de la
composición antes de cada guardado, para poder volver). Borrar un
proyecto borra sus paneles en cascada, como el resto de lo suyo.
Compatible e idempotente.

Si alguna de las dos tablas ya existe con un esquema roto (una base
tocada a mano o una creación a medias), la migración la repara en
vez de dejarla tal cual en silencio: las columnas que faltan se
añaden con un valor por defecto; si falta la clave primaria, la
columna de enlace con su clave ajena o alguna columna presente es
incompatible, la tabla se recrea con el esquema correcto
preservando las filas compatibles. Si alguna fila no puede
preservarse (sin identificador, duplicada, enlazada a un proyecto
o panel que no existe, o con datos en columnas ajenas al esquema),
la migración falla en llano antes de tocar nada, para que la base
quede como estaba y se pueda corregir a mano.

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

# Esquema esperado de cada tabla: columna -> (tipo, valor por defecto
# al añadirla o al preservar una fila que no la trae). La columna de
# enlace lleva además su clave ajena en cascada.
_ESQUEMAS = {
    "dashboard_paneles": {
        "enlace": ("proyecto_id", "proyectos.id"),
        "indice": "ix_dashboard_paneles_proyecto_id",
        "columnas": [
            ("id", sa.String(), None),
            ("proyecto_id", sa.String(), None),
            ("nombre", sa.String(), "Panel sin nombre"),
            ("definicion_json", sa.Text(), "{}"),
            ("orden", sa.Integer(), 0),
            ("creado_en", sa.String(), "1970-01-01T00:00:00+00:00"),
            ("actualizado_en", sa.String(), "1970-01-01T00:00:00+00:00"),
        ],
    },
    "dashboard_versiones": {
        "enlace": ("panel_id", "dashboard_paneles.id"),
        "indice": "ix_dashboard_versiones_panel_id",
        "columnas": [
            ("id", sa.String(), None),
            ("panel_id", sa.String(), None),
            ("definicion_json", sa.Text(), "{}"),
            ("motivo", sa.String(), ""),
            ("creada_en", sa.String(), "1970-01-01T00:00:00+00:00"),
            ("orden", sa.Integer(), 0),
        ],
    },
}

# Columnas sin las que una fila no se puede preservar: inventarles un
# valor sería inventar datos, así que su ausencia con filas presentes
# es fallo en llano, no reparación.
_CRITICAS = {"id", "proyecto_id", "panel_id"}


def _columnas_tabla(tabla: str) -> list[sa.Column]:
    """Columnas del esquema correcto de una de las dos tablas."""
    esquema = _ESQUEMAS[tabla]
    enlace, destino = esquema["enlace"]
    columnas = []
    for nombre, tipo, _defecto in esquema["columnas"]:
        if nombre == "id":
            columnas.append(sa.Column(nombre, tipo, primary_key=True))
        elif nombre == enlace:
            columnas.append(
                sa.Column(
                    nombre,
                    tipo,
                    sa.ForeignKey(destino, ondelete="CASCADE"),
                    nullable=False,
                )
            )
        elif nombre == "motivo":
            columnas.append(sa.Column(nombre, tipo, nullable=False, server_default=""))
        else:
            columnas.append(sa.Column(nombre, tipo, nullable=False))
    return columnas


def _crear_tabla(tabla: str) -> None:
    """Crea la tabla con su índice, tal como la espera la aplicación."""
    op.create_table(tabla, *_columnas_tabla(tabla))
    enlace, _destino = _ESQUEMAS[tabla]["enlace"]
    op.create_index(_ESQUEMAS[tabla]["indice"], tabla, [enlace])


def _tipo_compatible(tipo_presente: object, tipo_esperado: sa.types.TypeEngine) -> bool:
    """True si el tipo presente guarda lo mismo que el esperado.

    Texto y entero son las dos familias del esquema; cualquier otra
    (fecha, booleano, binario...) es incompatible y obliga a recrear
    convirtiendo los valores, o a fallar si no se pueden convertir.
    """
    if isinstance(tipo_esperado, sa.Integer):
        return isinstance(tipo_presente, sa.Integer) and not isinstance(tipo_presente, sa.Boolean)
    return isinstance(tipo_presente, (sa.String, sa.Text))


def _diagnostico(inspector: sa.Inspector, tabla: str) -> str:
    """Qué le pasa a una tabla presente: «bien», «anadir» o «recrear».

    Añadir basta cuando faltan columnas no críticas y todo lo
    presente encaja (clave primaria, enlace con su clave ajena,
    tipos y nulos). Cualquier otra rotura obliga a recrear.
    """
    esquema = _ESQUEMAS[tabla]
    enlace, destino = esquema["enlace"]
    esperadas = {nombre: tipo for nombre, tipo, _defecto in esquema["columnas"]}
    presentes = {columna["name"]: columna for columna in inspector.get_columns(tabla)}
    clave_primaria = inspector.get_pk_constraint(tabla).get("constrained_columns") or []
    if clave_primaria != ["id"]:
        return "recrear"
    ajenas = inspector.get_foreign_keys(tabla)
    enlace_bien = any(
        ajena["constrained_columns"] == [enlace]
        and ajena["referred_table"] == destino.split(".")[0]
        and ajena["referred_columns"] == [destino.split(".")[1]]
        and (ajena.get("options") or {}).get("ondelete", "").upper() == "CASCADE"
        for ajena in ajenas
    )
    if enlace not in presentes or not enlace_bien:
        return "recrear"
    for nombre, columna in presentes.items():
        if nombre not in esperadas:
            # Columna ajena al esquema: si exige valor y no tiene
            # defecto, cada guardado futuro fallaría; recrear la
            # retira, pero solo si no guarda datos (se comprueba al
            # preservar). Si es opcional, no estorba y se queda.
            if not columna["nullable"] and columna["default"] is None:
                return "recrear"
            continue
        if not _tipo_compatible(columna["type"], esperadas[nombre]):
            return "recrear"
        if columna["nullable"] and nombre != "id":
            return "recrear"
    if set(esperadas) - set(presentes):
        return "anadir"
    return "bien"


def _filas_presentes(conexion: sa.Connection, tabla: str) -> list[dict]:
    """Todas las filas de la tabla, como diccionarios por columna."""
    resultado = conexion.execute(sa.text(f'SELECT * FROM "{tabla}"'))
    return [dict(fila) for fila in resultado.mappings()]


def _convertir(tabla: str, nombre: str, valor: object) -> object:
    """Valor de una fila preservada, convertido al tipo esperado.

    Raises:
        RuntimeError: en llano, si el valor no se puede convertir o
            falta en una columna crítica.
    """
    tipo = {n: t for n, t, _d in _ESQUEMAS[tabla]["columnas"]}[nombre]
    defecto = {n: d for n, _t, d in _ESQUEMAS[tabla]["columnas"]}[nombre]
    if valor is None:
        if nombre in _CRITICAS:
            raise RuntimeError(
                f"No se puede reparar {tabla}: hay una fila sin {nombre} y "
                "ese dato no se puede inventar. Corrige la tabla a mano "
                "y vuelve a arrancar."
            )
        return defecto
    if isinstance(tipo, sa.Integer):
        if isinstance(valor, bool):
            raise RuntimeError(
                f"No se puede reparar {tabla}: {nombre} trae un valor "
                f"que no es un número entero ({valor!r}). Corrige la "
                "tabla a mano y vuelve a arrancar."
            )
        try:
            return int(valor)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            raise RuntimeError(
                f"No se puede reparar {tabla}: {nombre} trae un valor "
                f"que no es un número entero ({valor!r}). Corrige la "
                "tabla a mano y vuelve a arrancar."
            ) from None
    if isinstance(valor, bytes):
        raise RuntimeError(
            f"No se puede reparar {tabla}: {nombre} trae datos binarios "
            "donde se espera texto. Corrige la tabla a mano y vuelve "
            "a arrancar."
        )
    return str(valor)


def _filas_preservables(
    conexion: sa.Connection, tabla: str, destinos_enlace: set[str] | None
) -> list[dict]:
    """Filas de la tabla listas para reinsertar en el esquema correcto.

    Comprueba antes de tocar nada que cada fila se puede preservar:
    identificador presente y sin duplicar, enlace a un destino que
    existe y sin datos en columnas ajenas al esquema. Si algo no
    encaja, falla en llano con la tabla intacta.

    Args:
        conexion: conexión de la migración.
        tabla: ``dashboard_paneles`` o ``dashboard_versiones``.
        destinos_enlace: identificadores válidos para la columna de
            enlace (proyectos o paneles ya reparados); None si la
            tabla destino no existe y no puede haber filas válidas.
    """
    esquema = _ESQUEMAS[tabla]
    enlace, _destino = esquema["enlace"]
    esperadas = [nombre for nombre, _tipo, _defecto in esquema["columnas"]]
    filas = _filas_presentes(conexion, tabla)
    preservadas = []
    vistos: set[str] = set()
    for fila in filas:
        ajenas_con_datos = [
            nombre
            for nombre, valor in fila.items()
            if nombre not in esperadas and valor is not None
        ]
        if ajenas_con_datos:
            raise RuntimeError(
                f"No se puede reparar {tabla}: la columna "
                f"{ajenas_con_datos[0]} no forma parte del esquema y "
                "guarda datos que se perderían. Corrige la tabla a "
                "mano y vuelve a arrancar."
            )
        preservada = {}
        for nombre in esperadas:
            if nombre not in fila:
                if nombre in _CRITICAS:
                    raise RuntimeError(
                        f"No se puede reparar {tabla}: falta la columna "
                        f"{nombre} y hay filas cuyo {nombre} no se puede "
                        "inventar. Corrige la tabla a mano y vuelve a "
                        "arrancar."
                    )
                defecto = {n: d for n, _t, d in esquema["columnas"]}[nombre]
                preservada[nombre] = defecto
            else:
                preservada[nombre] = _convertir(tabla, nombre, fila[nombre])
        if not preservada["id"] or preservada["id"] in vistos:
            raise RuntimeError(
                f"No se puede reparar {tabla}: hay filas con el "
                "identificador vacío o repetido. Corrige la tabla a "
                "mano y vuelve a arrancar."
            )
        vistos.add(preservada["id"])
        if destinos_enlace is None or preservada[enlace] not in destinos_enlace:
            raise RuntimeError(
                f"No se puede reparar {tabla}: hay una fila enlazada a "
                f"un {enlace} que no existe ({preservada[enlace]!r}). "
                "Corrige la tabla a mano y vuelve a arrancar."
            )
        preservadas.append(preservada)
    return preservadas


def _insertar(tabla: str, filas: list[dict]) -> None:
    """Reinserta las filas preservadas en la tabla recién creada."""
    if not filas:
        return
    destino = sa.table(tabla, *[sa.column(n) for n, _t, _d in _ESQUEMAS[tabla]["columnas"]])
    op.get_bind().execute(sa.insert(destino), filas)


def _anadir_columnas(inspector: sa.Inspector, tabla: str) -> None:
    """Añade las columnas que faltan, con valor para las filas viejas."""
    presentes = {columna["name"] for columna in inspector.get_columns(tabla)}
    for nombre, tipo, defecto in _ESQUEMAS[tabla]["columnas"]:
        if nombre not in presentes:
            op.add_column(
                tabla,
                sa.Column(nombre, tipo, nullable=False, server_default=defecto),
            )


def _asegurar_indice(inspector: sa.Inspector, tabla: str) -> None:
    """Crea el índice de enlace si falta; lo rehace si apunta mal."""
    enlace, _destino = _ESQUEMAS[tabla]["enlace"]
    nombre_indice = _ESQUEMAS[tabla]["indice"]
    for indice in inspector.get_indexes(tabla):
        if indice["name"] == nombre_indice:
            if indice["column_names"] == [enlace]:
                return
            op.drop_index(nombre_indice, table_name=tabla)
            break
    op.create_index(nombre_indice, tabla, [enlace])


def _comprobar_enlaces(
    conexion: sa.Connection,
    inspector: sa.Inspector,
    tablas: set[str],
    diagnosticos: dict[str, str],
) -> None:
    """Falla en llano si hay filas enlazadas a un destino inexistente.

    Cubre el caso en que el esquema parece sano pero los datos no
    (claves ajenas desactivadas al tocar la base a mano) y el de
    versiones presentes sin tabla de paneles. Las tablas que se van
    a recrear ya se comprueban fila a fila al preservarlas.
    """
    comprobaciones = [
        ("dashboard_paneles", "proyecto_id", "proyectos"),
        ("dashboard_versiones", "panel_id", "dashboard_paneles"),
    ]
    for tabla, enlace, destino in comprobaciones:
        if tabla not in tablas or diagnosticos[tabla] == "recrear":
            continue
        columnas = {columna["name"] for columna in inspector.get_columns(tabla)}
        if enlace not in columnas:
            continue
        if destino in tablas:
            huerfanas = conexion.execute(
                sa.text(
                    f'SELECT count(*) FROM "{tabla}" '
                    f'WHERE "{enlace}" NOT IN (SELECT id FROM "{destino}")'
                )
            ).scalar()
        else:
            huerfanas = conexion.execute(sa.text(f'SELECT count(*) FROM "{tabla}"')).scalar()
        if huerfanas:
            raise RuntimeError(
                f"No se puede reparar {tabla}: hay {huerfanas} fila(s) "
                f"enlazadas a un {enlace} que no existe. Corrige la "
                "tabla a mano y vuelve a arrancar."
            )


def upgrade() -> None:
    """Crea o repara las tablas de paneles del Dashboard.

    Sin tablas: se crean. Con tablas sanas: no se toca nada (salvo
    un índice que faltara). Con tablas rotas: se reparan añadiendo
    columnas o recreando y preservando filas; si una fila no se
    puede preservar, se falla en llano antes de tocar nada.
    """
    conexion = op.get_bind()
    inspector = sa.inspect(conexion)
    tablas = set(inspector.get_table_names())
    diagnosticos = {
        tabla: (_diagnostico(inspector, tabla) if tabla in tablas else "ausente")
        for tabla in _ESQUEMAS
    }
    _comprobar_enlaces(conexion, inspector, tablas, diagnosticos)

    if diagnosticos["dashboard_paneles"] == "recrear":
        # Recrear paneles obliga a retirar antes versiones (su clave
        # ajena apunta a paneles y borrar paneles la arrastraría):
        # se preservan ambas en memoria, se comprueba todo y solo
        # entonces se toca la base.
        proyectos = (
            {str(fila[0]) for fila in conexion.execute(sa.text("SELECT id FROM proyectos"))}
            if "proyectos" in tablas
            else None
        )
        paneles = _filas_preservables(conexion, "dashboard_paneles", proyectos)
        ids_paneles = {fila["id"] for fila in paneles}
        versiones = (
            _filas_preservables(conexion, "dashboard_versiones", ids_paneles)
            if "dashboard_versiones" in tablas
            else []
        )
        if "dashboard_versiones" in tablas:
            op.drop_table("dashboard_versiones")
        op.drop_table("dashboard_paneles")
        _crear_tabla("dashboard_paneles")
        _insertar("dashboard_paneles", paneles)
        _crear_tabla("dashboard_versiones")
        _insertar("dashboard_versiones", versiones)
        return

    if diagnosticos["dashboard_paneles"] == "ausente":
        _crear_tabla("dashboard_paneles")
    elif diagnosticos["dashboard_paneles"] == "anadir":
        _anadir_columnas(inspector, "dashboard_paneles")
        _asegurar_indice(sa.inspect(conexion), "dashboard_paneles")
    else:
        _asegurar_indice(inspector, "dashboard_paneles")

    if diagnosticos["dashboard_versiones"] == "ausente":
        _crear_tabla("dashboard_versiones")
    elif diagnosticos["dashboard_versiones"] == "anadir":
        _anadir_columnas(inspector, "dashboard_versiones")
        _asegurar_indice(sa.inspect(conexion), "dashboard_versiones")
    elif diagnosticos["dashboard_versiones"] == "bien":
        _asegurar_indice(inspector, "dashboard_versiones")
    else:
        ids_paneles = {
            str(fila[0]) for fila in conexion.execute(sa.text("SELECT id FROM dashboard_paneles"))
        }
        versiones = _filas_preservables(conexion, "dashboard_versiones", ids_paneles)
        op.drop_table("dashboard_versiones")
        _crear_tabla("dashboard_versiones")
        _insertar("dashboard_versiones", versiones)


def downgrade() -> None:
    """Retira los paneles del Dashboard; el resto queda como estaba."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "dashboard_versiones" in tablas:
        op.drop_table("dashboard_versiones")
    if "dashboard_paneles" in tablas:
        op.drop_table("dashboard_paneles")
