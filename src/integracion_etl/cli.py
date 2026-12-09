"""CLI: importar, sincronizar, informar, exportar y ejecuciones.

Ejemplos:
    etl importar --fuente csv --archivo examples/clientes.csv
    etl sincronizar
    etl sincronizar-api   # API real, cliente asíncrono con monitor
    etl informar --salida informes
    etl exportar --salida exportacion
    etl ejecuciones
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from .config import cargar_ajustes
from .fuentes import ApiHttpFuenteAsync, fuente_desde_nombre
from .informes import exportar_hoja_csv, generar_informes
from .monitor import MonitorTareas
from .persistencia import RepositorioSql, crear_engine
from .puertos import ruta_ejemplos
from .servicios import Sincronizador


def _repositorio(database_url: str | None = None) -> RepositorioSql:
    url = database_url or cargar_ajustes().database_url
    return RepositorioSql(crear_engine(url))


def _resumen(ejecucion: object) -> str:
    return (
        f"fuente={ejecucion.fuente} leidos={ejecucion.leidos} "  # type: ignore[attr-defined]
        f"insertados={ejecucion.insertados} actualizados={ejecucion.actualizados} "  # type: ignore[attr-defined]
        f"duplicados={ejecucion.duplicados} errores={ejecucion.errores} "  # type: ignore[attr-defined]
        f"conflictos={ejecucion.conflictos}"  # type: ignore[attr-defined]
    )


def cmd_importar(args: argparse.Namespace) -> int:
    """Importa una fuente concreta y muestra el resumen auditado."""
    repo = _repositorio(args.bd)
    sincronizador = Sincronizador(repo)
    ejecucion = sincronizador.sincronizar(fuente_desde_nombre(args.fuente, args.archivo))
    print(_resumen(ejecucion))
    return 0


def cmd_sincronizar(args: argparse.Namespace) -> int:
    """Sincroniza las tres fuentes de examples/ en orden csv, json, api."""
    repo = _repositorio(args.bd)
    sincronizador = Sincronizador(repo)
    for nombre, fichero in [
        ("csv", ruta_ejemplos("clientes.csv")),
        ("json", ruta_ejemplos("pedidos.json")),
        ("api", ruta_ejemplos("api_simulada.json")),
    ]:
        ejecucion = sincronizador.sincronizar(fuente_desde_nombre(nombre, fichero))
        print(_resumen(ejecucion))
    return 0


def cmd_informar(args: argparse.Namespace) -> int:
    """Genera los informes CSV y HTML en el directorio indicado."""
    rutas = generar_informes(_repositorio(args.bd), args.salida)
    for nombre, ruta in rutas.items():
        print(f"{nombre}: {ruta}")
    return 0


def cmd_exportar(args: argparse.Namespace) -> int:
    """Exporta clientes y pedidos en CSV listos para hoja de cálculo."""
    repo = _repositorio(args.bd)
    rutas = exportar_hoja_csv(args.salida, repo.listar_clientes(), repo.listar_pedidos())
    for nombre, ruta in rutas.items():
        print(f"{nombre}: {ruta}")
    return 0


def cmd_sincronizar_api(args: argparse.Namespace) -> int:
    """Sincroniza desde la API real con el cliente asíncrono y monitor."""
    ajustes = cargar_ajustes()
    if not ajustes.api_base_url or not ajustes.api_token:
        print("Falta ETL_API_BASE_URL o ETL_API_TOKEN (ver .env.example)")
        return 1
    repo = _repositorio(args.bd)
    sincronizador = Sincronizador(repo)
    fuente = ApiHttpFuenteAsync(ajustes.api_base_url, ajustes.api_token)
    monitor = MonitorTareas()
    ejecucion = asyncio.run(sincronizador.sincronizar_async(fuente, monitor=monitor))
    print(_resumen(ejecucion))
    estado = monitor.estado("sincronizacion")
    print(
        f"tarea={estado['estado']} progreso={estado['progreso']} "
        f"avanzados={estado['avanzados']}/{estado['total']}"
    )
    return 0


def cmd_ejecuciones(args: argparse.Namespace) -> int:
    """Lista el historial auditado de ejecuciones."""
    for ejecucion in _repositorio(args.bd).listar_ejecuciones():
        print(f"#{ejecucion.id} {_resumen(ejecucion)}")
    return 0


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="etl", description="Sincronizador de datos para pyme")
    parser.add_argument(
        "--bd", default=None, help="URL de base de datos (por defecto ETL_DATABASE_URL)"
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p_importar = sub.add_parser("importar", help="Importar una fuente")
    p_importar.add_argument("--fuente", required=True, choices=["csv", "json", "api"])
    p_importar.add_argument("--archivo", required=True, type=Path)
    p_importar.set_defaults(func=cmd_importar)

    p_sinc = sub.add_parser("sincronizar", help="Sincronizar todas las fuentes de examples/")
    p_sinc.set_defaults(func=cmd_sincronizar)

    p_info = sub.add_parser("informar", help="Generar informes CSV y HTML")
    p_info.add_argument("--salida", default=Path("informes"), type=Path)
    p_info.set_defaults(func=cmd_informar)

    p_exp = sub.add_parser(
        "exportar", help="Exportar clientes y pedidos en CSV para hoja de cálculo"
    )
    p_exp.add_argument("--salida", default=Path("exportacion"), type=Path)
    p_exp.set_defaults(func=cmd_exportar)

    p_api = sub.add_parser(
        "sincronizar-api", help="Sincronizar desde la API real (cliente asíncrono)"
    )
    p_api.set_defaults(func=cmd_sincronizar_api)

    p_ejec = sub.add_parser("ejecuciones", help="Listar el historial de ejecuciones")
    p_ejec.set_defaults(func=cmd_ejecuciones)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada de la CLI."""
    args = construir_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
