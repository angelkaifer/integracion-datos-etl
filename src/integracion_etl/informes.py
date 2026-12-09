"""Informes: ventas por mes/canal, clientes nuevos y errores.

Las agregaciones trabajan sobre objetos de dominio (nunca SQL directo),
así los mismos cálculos sirven para cualquier repositorio. La salida es
CSV (para hojas de cálculo) y HTML (para enviar o publicar al cliente).
"""

from __future__ import annotations

import csv
import html
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from .dominio import Cliente, ErrorImportacion, Pedido
from .puertos import Repositorio


def ventas_por_mes_canal(pedidos: list[Pedido]) -> list[dict]:
    """Ventas agregadas por mes y canal, ordenadas cronológicamente."""
    acumulado: dict[tuple[str, str], dict] = {}
    for pedido in pedidos:
        clave = (pedido.mes, pedido.canal)
        fila = acumulado.setdefault(
            clave, {"mes": pedido.mes, "canal": pedido.canal, "pedidos": 0, "total": Decimal("0")}
        )
        fila["pedidos"] += 1
        fila["total"] += pedido.importe
    filas = sorted(acumulado.values(), key=lambda f: (f["mes"], f["canal"]))
    return [{**f, "total": f"{f['total']:.2f}"} for f in filas]


def clientes_nuevos_por_mes(clientes: list[Cliente]) -> list[dict]:
    """Clientes nuevos por mes de alta (sin fecha se agrupan en 'sin fecha')."""
    conteo: dict[str, int] = defaultdict(int)
    for cliente in clientes:
        mes = cliente.fecha_alta.strftime("%Y-%m") if cliente.fecha_alta else "sin fecha"
        conteo[mes] += 1
    return [{"mes": mes, "clientes_nuevos": conteo[mes]} for mes in sorted(conteo)]


def resumen_errores(errores: list[ErrorImportacion]) -> list[dict]:
    """Errores de importación agrupados por fuente y motivo."""
    conteo: dict[tuple[str, str], int] = defaultdict(int)
    for error in errores:
        conteo[(error.fuente, error.motivo)] += 1
    return [
        {"fuente": fuente, "motivo": motivo, "veces": veces}
        for (fuente, motivo), veces in sorted(conteo.items())
    ]


def _escribir_csv(ruta: Path, campos: list[str], filas: list[dict]) -> None:
    with ruta.open("w", newline="", encoding="utf-8") as fichero:
        escritor = csv.DictWriter(fichero, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(filas)


def _tabla_html(titulo: str, campos: list[str], filas: list[dict]) -> str:
    celdas = "".join(f"<th>{html.escape(c)}</th>" for c in campos)
    cuerpo = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(f.get(c, '')))}</td>" for c in campos) + "</tr>"
        for f in filas
    )
    encabezado = f"<h2>{html.escape(titulo)}</h2>"
    return f"{encabezado}<table><thead><tr>{celdas}</tr></thead><tbody>{cuerpo}</tbody></table>"


def exportar_hoja_csv(
    ruta: str | Path, clientes: list[Cliente], pedidos: list[Pedido]
) -> dict[str, Path]:
    """Exporta clientes y pedidos en CSV listos para una hoja de cálculo.

    `ruta` es el directorio de salida; genera `clientes.csv` (nombre,
    email, dni, telefono, fecha_alta) y `pedidos.csv` (id_externo,
    cliente_email, fecha, importe, canal, estado), con cabeceras claras
    y una fila por registro, pensados para abrirse directamente en
    Excel o Google Sheets. Devuelve nombre -> ruta generada.
    """
    destino = Path(ruta)
    destino.mkdir(parents=True, exist_ok=True)
    rutas: dict[str, Path] = {}
    filas_clientes = [
        {
            "nombre": c.nombre,
            "email": c.email,
            "dni": c.dni or "",
            "telefono": c.telefono or "",
            "fecha_alta": c.fecha_alta.isoformat() if c.fecha_alta else "",
        }
        for c in clientes
    ]
    ruta_clientes = destino / "clientes.csv"
    _escribir_csv(
        ruta_clientes,
        ["nombre", "email", "dni", "telefono", "fecha_alta"],
        filas_clientes,
    )
    rutas["clientes"] = ruta_clientes
    filas_pedidos = [
        {
            "id_externo": p.id_externo,
            "cliente_email": p.cliente_email,
            "fecha": p.fecha.isoformat(),
            "importe": f"{p.importe:.2f}",
            "canal": p.canal,
            "estado": p.estado,
        }
        for p in pedidos
    ]
    ruta_pedidos = destino / "pedidos.csv"
    _escribir_csv(
        ruta_pedidos,
        ["id_externo", "cliente_email", "fecha", "importe", "canal", "estado"],
        filas_pedidos,
    )
    rutas["pedidos"] = ruta_pedidos
    return rutas


def generar_informes(repositorio: Repositorio, salida: str | Path) -> dict[str, Path]:
    """Genera los tres informes en CSV y uno combinado en HTML.

    Devuelve un diccionario nombre -> ruta generada.
    """
    destino = Path(salida)
    destino.mkdir(parents=True, exist_ok=True)
    clientes = repositorio.listar_clientes()
    pedidos = repositorio.listar_pedidos()
    errores = repositorio.listar_errores()

    ventas = ventas_por_mes_canal(pedidos)
    nuevos = clientes_nuevos_por_mes(clientes)
    resumen = resumen_errores(errores)

    rutas: dict[str, Path] = {}
    for nombre, campos, filas in [
        ("ventas_mes_canal", ["mes", "canal", "pedidos", "total"], ventas),
        ("clientes_nuevos", ["mes", "clientes_nuevos"], nuevos),
        ("errores_importacion", ["fuente", "motivo", "veces"], resumen),
    ]:
        ruta = destino / f"{nombre}.csv"
        _escribir_csv(ruta, campos, filas)
        rutas[nombre] = ruta

    total_ventas = sum(Decimal(f["total"]) for f in ventas)
    cuerpo_html = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Informe de integración de datos</title>
<style>body{{font-family:sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem}}
table{{border-collapse:collapse;width:100%;margin-bottom:2rem}}
th,td{{border:1px solid #ccc;padding:.4rem .6rem;text-align:left}}
th{{background:#eee}}</style></head><body>
<h1>Informe de integración de datos</h1>
<p>Clientes: {len(clientes)} &middot; Pedidos: {len(pedidos)} &middot;
Ventas totales: {total_ventas:.2f} &euro; &middot; Errores: {len(errores)}</p>
{_tabla_html("Ventas por mes y canal", ["mes", "canal", "pedidos", "total"], ventas)}
{_tabla_html("Clientes nuevos por mes", ["mes", "clientes_nuevos"], nuevos)}
{_tabla_html("Errores de importación", ["fuente", "motivo", "veces"], resumen)}
</body></html>"""
    ruta_html = destino / "informe.html"
    ruta_html.write_text(cuerpo_html, encoding="utf-8")
    rutas["informe_html"] = ruta_html
    return rutas
