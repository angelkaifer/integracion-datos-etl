"""CLI: sincronizar el ejemplo, ejecutar proyectos y exportar.

Ejemplos:
    etl sincronizar
    etl proyectos
    etl ejecutar --proyecto 1
    etl exportar --proyecto 1 --tabla pedidos --salida exportacion
    etl ejecuciones --proyecto 1
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import cargar_ajustes
from .informes import exportar_tabla_csv
from .persistencia import RepositorioSql, crear_engine
from .servicios import Sincronizador, sembrar_ejemplo


def _repositorio(database_url: str | None = None) -> RepositorioSql:
    url = database_url or cargar_ajustes().database_url
    repo = RepositorioSql(crear_engine(url))
    sembrar_ejemplo(repo)
    return repo


def _resumen(ejecucion: object) -> str:
    return (
        f"fuente={ejecucion.fuente} leidos={ejecucion.leidos} "  # type: ignore[attr-defined]
        f"insertados={ejecucion.insertados} actualizados={ejecucion.actualizados} "  # type: ignore[attr-defined]
        f"duplicados={ejecucion.duplicados} errores={ejecucion.errores} "  # type: ignore[attr-defined]
        f"conflictos={ejecucion.conflictos}"  # type: ignore[attr-defined]
    )


def cmd_sincronizar(args: argparse.Namespace) -> int:
    """Sincroniza el proyecto de ejemplo (clientes y pedidos)."""
    repo = _repositorio(args.bd)
    proyecto = repo.listar_proyectos()[0]
    for ejecucion in Sincronizador(repo).ejecutar_proyecto(proyecto):
        print(_resumen(ejecucion))
    return 0


def cmd_proyectos(args: argparse.Namespace) -> int:
    """Lista los proyectos con sus tablas destino."""
    for proyecto in _repositorio(args.bd).listar_proyectos():
        tablas = ", ".join(t.nombre for t in proyecto.tablas)
        print(f"#{proyecto.id} {proyecto.nombre} [{tablas}]")
    return 0


def cmd_ejecutar(args: argparse.Namespace) -> int:
    """Ejecuta las fuentes de un proyecto (o una sola)."""
    repo = _repositorio(args.bd)
    proyecto = repo.obtener_proyecto(args.proyecto)
    if proyecto is None:
        print(f"Proyecto desconocido: {args.proyecto}")
        return 1
    for ejecucion in Sincronizador(repo).ejecutar_proyecto(proyecto, args.fuente):
        print(_resumen(ejecucion))
    return 0


def cmd_exportar(args: argparse.Namespace) -> int:
    """Exporta una tabla destino en CSV para hoja de cálculo."""
    repo = _repositorio(args.bd)
    proyecto = repo.obtener_proyecto(args.proyecto)
    if proyecto is None:
        print(f"Proyecto desconocido: {args.proyecto}")
        return 1
    try:
        tabla = proyecto.tabla_por_nombre(args.tabla)
    except ValueError as exc:
        print(str(exc))
        return 1
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    ruta = exportar_tabla_csv(repo, proyecto.id, tabla, salida / f"{tabla.nombre}.csv")
    print(f"{tabla.nombre}: {ruta}")
    return 0


def cmd_ejecuciones(args: argparse.Namespace) -> int:
    """Lista el historial auditado de ejecuciones de un proyecto."""
    repo = _repositorio(args.bd)
    for ejecucion in repo.listar_ejecuciones(args.proyecto):
        print(f"#{ejecucion.id} {_resumen(ejecucion)}")
    return 0


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="etl", description="ETL genérico para pyme")
    parser.add_argument(
        "--bd", default=None, help="URL de base de datos (por defecto ETL_DATABASE_URL)"
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p_sinc = sub.add_parser("sincronizar", help="Sincronizar el proyecto de ejemplo")
    p_sinc.set_defaults(func=cmd_sincronizar)

    p_proy = sub.add_parser("proyectos", help="Listar los proyectos")
    p_proy.set_defaults(func=cmd_proyectos)

    p_ejec = sub.add_parser("ejecutar", help="Ejecutar las fuentes de un proyecto")
    p_ejec.add_argument("--proyecto", required=True, type=int)
    p_ejec.add_argument("--fuente", type=int, default=None)
    p_ejec.set_defaults(func=cmd_ejecutar)

    p_exp = sub.add_parser("exportar", help="Exportar una tabla destino en CSV")
    p_exp.add_argument("--proyecto", required=True, type=int)
    p_exp.add_argument("--tabla", required=True)
    p_exp.add_argument("--salida", default=Path("exportacion"), type=Path)
    p_exp.set_defaults(func=cmd_exportar)

    p_hist = sub.add_parser("ejecuciones", help="Listar el historial de ejecuciones")
    p_hist.add_argument("--proyecto", type=int, default=None)
    p_hist.set_defaults(func=cmd_ejecuciones)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada de la CLI."""
    args = construir_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
