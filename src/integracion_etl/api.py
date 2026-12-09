"""API FastAPI mínima, solo de consulta.

No importa ni modifica nada: expone el estado, los informes agregados,
el historial de ejecuciones y los conflictos. La base de datos es la
misma que usa la CLI (ETL_DATABASE_URL).
"""

from __future__ import annotations

from fastapi import FastAPI

from .config import cargar_ajustes
from .informes import clientes_nuevos_por_mes, ventas_por_mes_canal
from .persistencia import RepositorioSql, crear_engine

app = FastAPI(title="Integración y ETL de datos para pyme")


def _repositorio() -> RepositorioSql:
    return RepositorioSql(crear_engine(cargar_ajustes().database_url))


@app.get("/estado")
def estado() -> dict:
    """Resumen: clientes, pedidos y última ejecución auditada."""
    repo = _repositorio()
    ejecuciones = repo.listar_ejecuciones()
    ultima = ejecuciones[-1] if ejecuciones else None
    return {
        "clientes": repo.contar_clientes(),
        "pedidos": repo.contar_pedidos(),
        "ejecuciones": len(ejecuciones),
        "conflictos": len(repo.listar_conflictos()),
        "errores": len(repo.listar_errores()),
        "ultima_ejecucion": None
        if ultima is None
        else {
            "fuente": ultima.fuente,
            "iniciada": ultima.iniciada.isoformat(),
            "leidos": ultima.leidos,
            "insertados": ultima.insertados,
            "duplicados": ultima.duplicados,
            "errores": ultima.errores,
            "conflictos": ultima.conflictos,
        },
    }


@app.get("/informes/ventas-mes")
def informe_ventas_mes() -> list[dict]:
    """Ventas por mes y canal."""
    return ventas_por_mes_canal(_repositorio().listar_pedidos())


@app.get("/informes/clientes-nuevos")
def informe_clientes_nuevos() -> list[dict]:
    """Clientes nuevos por mes."""
    return clientes_nuevos_por_mes(_repositorio().listar_clientes())


@app.get("/ejecuciones")
def ejecuciones() -> list[dict]:
    """Historial auditado de sincronizaciones."""
    return [
        {
            "id": e.id,
            "fuente": e.fuente,
            "iniciada": e.iniciada.isoformat(),
            "terminada": None if e.terminada is None else e.terminada.isoformat(),
            "leidos": e.leidos,
            "insertados": e.insertados,
            "actualizados": e.actualizados,
            "duplicados": e.duplicados,
            "errores": e.errores,
            "conflictos": e.conflictos,
        }
        for e in _repositorio().listar_ejecuciones()
    ]


@app.get("/conflictos")
def conflictos() -> list[dict]:
    """Conflictos detectados (email/DNI contradictorios)."""
    return [
        {"id": c.id, "tipo": c.tipo, "detalle": c.detalle, "ejecucion_id": c.ejecucion_id}
        for c in _repositorio().listar_conflictos()
    ]
