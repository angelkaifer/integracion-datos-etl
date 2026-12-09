"""API FastAPI con interfaz web en /.

La interfaz (interfaz.html) permite probar todo desde el navegador:
sincronizar los ejemplos, ver el estado, los informes, el historial y
exportar CSV. Los endpoints de escritura son mínimos y reutilizan el
mismo Sincronizador y las mismas fuentes que la CLI; el dominio no cambia.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response

from .config import cargar_ajustes
from .fuentes import fuente_desde_nombre
from .informes import clientes_nuevos_por_mes, exportar_hoja_csv, ventas_por_mes_canal
from .persistencia import RepositorioSql, crear_engine
from .puertos import ruta_ejemplos
from .servicios import Sincronizador

app = FastAPI(title="Integración y ETL de datos para pyme")

_RUTA_INTERFAZ = Path(__file__).with_name("interfaz.html")


def _repositorio() -> RepositorioSql:
    return RepositorioSql(crear_engine(cargar_ajustes().database_url))


def _resumen_ejecucion(ejecucion: object) -> dict:
    return {
        "fuente": ejecucion.fuente,  # type: ignore[attr-defined]
        "leidos": ejecucion.leidos,  # type: ignore[attr-defined]
        "insertados": ejecucion.insertados,  # type: ignore[attr-defined]
        "actualizados": ejecucion.actualizados,  # type: ignore[attr-defined]
        "duplicados": ejecucion.duplicados,  # type: ignore[attr-defined]
        "errores": ejecucion.errores,  # type: ignore[attr-defined]
        "conflictos": ejecucion.conflictos,  # type: ignore[attr-defined]
    }


@app.get("/", response_class=HTMLResponse)
def interfaz() -> str:
    """Interfaz web: formularios, botones y tablas, sin saber las rutas."""
    return _RUTA_INTERFAZ.read_text(encoding="utf-8")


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


@app.post("/sincronizar")
def sincronizar(fuente: str | None = Query(default=None)) -> list[dict]:
    """Sincroniza los ejemplos: todas las fuentes, o una sola.

    `fuente` admite csv, json o api; sin ella se sincronizan las tres
    en orden, igual que `etl sincronizar`. Es idempotente: reimportar
    no duplica clientes ni pedidos.
    """
    fuentes = [("csv", "clientes.csv"), ("json", "pedidos.json"), ("api", "api_simulada.json")]
    if fuente is not None:
        elegida = [f for f in fuentes if f[0] == fuente]
        if not elegida:
            raise HTTPException(status_code=400, detail="Fuente desconocida: usa csv, json o api")
        fuentes = elegida
    repo = _repositorio()
    sincronizador = Sincronizador(repo)
    return [
        _resumen_ejecucion(
            sincronizador.sincronizar(fuente_desde_nombre(nombre, ruta_ejemplos(fichero)))
        )
        for nombre, fichero in fuentes
    ]


@app.get("/clientes")
def clientes() -> list[dict]:
    """Clientes cargados en la base."""
    return [
        {
            "id": c.id,
            "nombre": c.nombre,
            "email": c.email,
            "dni": c.dni or "",
            "telefono": c.telefono or "",
            "fecha_alta": c.fecha_alta.isoformat() if c.fecha_alta else "",
        }
        for c in _repositorio().listar_clientes()
    ]


@app.get("/pedidos")
def pedidos() -> list[dict]:
    """Pedidos cargados en la base."""
    return [
        {
            "id": p.id,
            "id_externo": p.id_externo,
            "cliente_email": p.cliente_email,
            "fecha": p.fecha.isoformat(),
            "importe": f"{p.importe:.2f}",
            "canal": p.canal,
            "fuente": p.fuente,
            "estado": p.estado,
        }
        for p in _repositorio().listar_pedidos()
    ]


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


@app.get("/errores")
def errores() -> list[dict]:
    """Errores de importación registrados, con la fila que falló."""
    return [
        {
            "id": e.id,
            "fuente": e.fuente,
            "fila": e.fila,
            "motivo": e.motivo,
            "ejecucion_id": e.ejecucion_id,
        }
        for e in _repositorio().listar_errores()
    ]


def _exportar_csv(nombre: str) -> Response:
    """CSV de clientes o pedidos, generado con la misma exportación que la CLI."""
    repo = _repositorio()
    with tempfile.TemporaryDirectory() as temporal:
        rutas = exportar_hoja_csv(temporal, repo.listar_clientes(), repo.listar_pedidos())
        contenido = rutas[nombre].read_text(encoding="utf-8")
    return Response(
        contenido,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nombre}.csv"'},
    )


@app.get("/exportar/clientes.csv")
def exportar_clientes() -> Response:
    """Descarga clientes.csv, listo para hoja de cálculo."""
    return _exportar_csv("clientes")


@app.get("/exportar/pedidos.csv")
def exportar_pedidos() -> Response:
    """Descarga pedidos.csv, listo para hoja de cálculo."""
    return _exportar_csv("pedidos")
