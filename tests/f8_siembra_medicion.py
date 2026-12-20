"""F8 Grupo 1: siembra determinista y banco de medición honesta.

Fuera del producto (zona de pruebas, no entra en el bundle):
genera la siembra de ``datos-siembra-qa-f8.md`` igual en cada
corrida, siembra un proyecto desechable por el camino real
(subir fuente, flujo, ejecutar) y mide tiempos, tamaños y
memoria sobre la app real. No optimiza ni cambia cifras: si un
presupuesto D1 incumple, queda medido y localizado por tramo.

Uso repetible (matriz p.14), desde la raíz del repo:

    .venv/bin/python tests/f8_siembra_medicion.py \
        --salida /tmp/medicion-f8-g1.json

En el Windows de Angel, el mismo guion con su Python del
proyecto; la promesa D2 sale del peor equipo (D9, matriz p.15).
"""
import argparse
import json
import platform
import resource
import shutil
import sys
import tempfile
import time
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from etlmaster.aplicacion import Servicio  # noqa: E402
from etlmaster.persistencia import crear_repositorio  # noqa: E402

PROVINCIAS = ("Sevilla", "Málaga", "Córdoba", "Granada")
VOLUMENES = (1_000, 10_000, 100_000, 200_000, 200_001, 1_000_000)

# Presupuestos D1 decididos por Angel: algo verdadero ≤3 s,
# panel completo con 100.000 filas ≤10 s, interacción ≤1 s o
# dice trabajando, detalle ≤2 s.
PRESUPUESTOS = {
    "algo_verdadero": 3.0,
    "panel_completo_100k": 10.0,
    "interaccion": 1.0,
    "detalle": 2.0,
}


def csv_siembra(n, con_municipio=False):
    """Fila i: fecha 2025-01-01+(i mód 365), provincia i mód 4,
    importe (i mód 10)+1, cliente C(i mód 1.000). Determinista."""
    base = date(2025, 1, 1)
    cabecera = "fecha,provincia,importe,cliente"
    if con_municipio:
        cabecera = "fecha,provincia,municipio,importe,cliente"
    lineas = [cabecera]
    for i in range(n):
        provincia = PROVINCIAS[i % 4]
        fila = [
            str(base + timedelta(days=i % 365)),
            provincia,
        ]
        if con_municipio:
            fila.append(provincia)  # capital como municipio real
        fila += [str(i % 10 + 1), f"C{i % 1000}"]
        lineas.append(",".join(fila))
    return ("\n".join(lineas) + "\n").encode()


def cuentas_mano(n):
    """Cuentas a mano de la siembra, sin pasar por la app.

    Cada bloque de 10 suma 55; por provincia, el ciclo de 20
    reparte Sevilla 25, Málaga 30, Córdoba 25, Granada 30.
    """
    suma = sum(i % 10 + 1 for i in range(n)) if n <= 200_001 else None
    if suma is None:  # 1.000.000: bloques enteros de 10
        suma = (n // 10) * 55 + sum(i % 10 + 1 for i in range(n % 10))
    por_provincia = {}
    for indice, provincia in enumerate(PROVINCIAS):
        filas = len(range(indice, n, 4)) if n <= 200_001 else n // 4
        por_provincia[provincia] = {"filas": filas}
    if n % 20 == 0:
        bloques = n // 20
        for provincia, importe in (
                ("Sevilla", 25), ("Málaga", 30),
                ("Córdoba", 25), ("Granada", 30)):
            por_provincia[provincia]["suma"] = bloques * importe
    return {"filas": n, "suma": suma, "media": suma / n,
            "por_provincia": por_provincia}


def sembrar_proyecto(servicio, n, con_municipio=False, nombre=None):
    """Proyecto desechable sembrado por el camino real."""
    pid = servicio.crear_proyecto(
        nombre or f"Medición F8 {n} filas")["id"]
    servicio.subir_fuente(pid, "ventas.csv",
                          csv_siembra(n, con_municipio))
    flujo = servicio.obtener_flujo(pid)
    fuente = next(x for x in flujo["nodos"] if x["tipo"] == "fuente")
    salida = f"salida-{pid[:8]}"
    servicio.guardar_flujo(
        pid,
        list(flujo["nodos"]) + [{
            "id": salida, "tipo": "salida", "accion": None,
            "fuente_id": None, "nombre": "resultado",
            "parametros": {}, "x": 600, "y": 40}],
        [{"id": f"c-{pid[:8]}", "origen_id": fuente["id"],
          "destino_id": salida, "salida": "correcta", "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    return pid


def definicion_todo(panel):
    """Panel de siembra con periodo «todo»: cifras enteras."""
    definicion = deepcopy(panel["definicion"])
    for filtro in definicion["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_periodo":
            filtro["datos"]["seleccion"] = "todo"
    for pieza in definicion["piezas"]:
        pieza.pop("datos", None)
    return definicion


def definicion_piezas(panel, cuantas):
    """Panel de siembra ampliado a N piezas repitiendo las suyas
    con id propio (10/30/60, matriz p.8)."""
    definicion = definicion_todo(panel)
    base = deepcopy(definicion["piezas"])
    while len(definicion["piezas"]) < cuantas:
        pieza = deepcopy(base[len(definicion["piezas"]) % len(base)])
        pieza["id"] = f"copia-{len(definicion['piezas'])}"
        definicion["piezas"].append(pieza)
    definicion["piezas"] = definicion["piezas"][:cuantas]
    return definicion


def medir(funcion):
    inicio = time.perf_counter()
    resultado = funcion()
    return resultado, round(time.perf_counter() - inicio, 3)


def rss_mb():
    """Memoria residente máxima del proceso servidor, en MiB."""
    return round(resource.getrusage(
        resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def juzgar(presupuesto, segundos):
    limite = PRESUPUESTOS[presupuesto]
    return {"segundos": segundos, "limite": limite,
            "cumple": segundos <= limite}


def _valor(respuesta, pieza_id="arranque-medida"):
    pieza = next(p for p in respuesta["piezas"]
                 if p["id"] == pieza_id)
    return pieza["datos"].get("valor")


def _bytes_json(objeto):
    return len(json.dumps(objeto, default=str).encode())


def medir_volumen(tmp, n):
    """Dashboard frío/caliente y cifras de un volumen."""
    repo = crear_repositorio(f"sqlite:///{tmp}/v{n}.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp / f"datos-{n}")
    try:
        pid, siembra_s = medir(lambda: sembrar_proyecto(servicio, n))
        panel = servicio.crear_panel_arranque(pid)
        definicion = definicion_todo(panel)
        # Frío: servicio nuevo sobre la misma base (caché vacía).
        servicio.detener_programador()
        repo.cerrar()
        repo = crear_repositorio(f"sqlite:///{tmp}/v{n}.db")
        servicio = Servicio(repo, retencion_cargas=0,
                            datos_dir=tmp / f"datos-{n}")
        dashboard, frio_s = medir(lambda s=servicio, i=pid: s.dashboard(i))
        dashboard2, caliente_s = medir(
            lambda s=servicio, i=pid: s.dashboard(i))
        recalculo, recalculo_s = medir(
            lambda: servicio.recalcular_interaccion_dashboard(
                pid, deepcopy(definicion),
                [p["id"] for p in definicion["piezas"]]))
        avisos = []
        for pieza in dashboard["paneles"][0]["definicion"]["piezas"]:
            avisos += (pieza.get("datos") or {}).get("avisos") or []
        return servicio, repo, pid, panel, definicion, {
            "filas": n,
            "siembra_ejecucion_s": siembra_s,
            "dashboard_frio_s": frio_s,
            "dashboard_caliente_s": caliente_s,
            "dashboard_bytes": _bytes_json(dashboard2),
            "recalculo_todo_s": recalculo_s,
            "recalculo_bytes": _bytes_json(recalculo),
            "valor_medida": _valor(recalculo),
            "cuentas_mano": cuentas_mano(n),
            "avisos_muestra": [a for a in avisos
                               if "muestra" in a.lower()],
            "salida": [{
                "num_filas": s["num_filas"],
                "avisos": s.get("avisos") or [],
                "estado_datos": s.get("estado_datos"),
            } for s in servicio.listar_salidas(pid)],
            "rss_mb": rss_mb(),
        }
    except Exception:
        servicio.detener_programador()
        repo.cerrar()
        raise


def medir_interacciones(servicio, pid, definicion):
    """Filtro, cruce, comparación y detalle con 100.000 (p.6-7)."""
    salida = {}
    periodo = deepcopy(definicion)
    for filtro in periodo["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_periodo":
            filtro["datos"]["seleccion"] = "2025-06"
    respuesta, segundos = medir(
        lambda: servicio.recalcular_interaccion_dashboard(
            pid, periodo, ["arranque-medida"]))
    salida["filtro_periodo"] = {
        **juzgar("interaccion", segundos),
        "valor": _valor(respuesta)}
    cruce = deepcopy(definicion)
    cruce.setdefault("arranque", {})["interaccion"] = {
        "cruce": {"columna": "provincia", "valor": "Málaga",
                  "pieza_id": "arranque-desglose"},
        "comparacion": None}
    respuesta, segundos = medir(
        lambda: servicio.recalcular_interaccion_dashboard(
            pid, cruce, ["arranque-medida"]))
    salida["cruce_malaga"] = {
        **juzgar("interaccion", segundos),
        "valor": _valor(respuesta), "esperado": 150_000}
    comparacion = deepcopy(definicion)
    comparacion.setdefault("arranque", {})["interaccion"] = {
        "cruce": None,
        "comparacion": {"modo": "categoria",
                        "columna": "provincia", "valor": "Málaga"}}
    respuesta, segundos = medir(
        lambda: servicio.recalcular_interaccion_dashboard(
            pid, comparacion, ["arranque-medida"]))
    salida["comparacion_malaga"] = {
        **juzgar("interaccion", segundos),
        "valor": _valor(respuesta)}
    detalle, segundos = medir(
        lambda: servicio.detalle_interaccion_dashboard(
            pid, deepcopy(definicion), "arranque-medida",
            buscar="Sevilla", orden_columna="importe",
            orden_direccion="desc"))
    salida["detalle_buscar_ordenar"] = {
        **juzgar("detalle", segundos),
        "total_filas": detalle["total_filas"],
        "suma": detalle["suma_medida"],
        "mostradas": detalle["mostradas"],
        "primer_importe": detalle["filas"][0]["importe"],
        "bytes": _bytes_json(detalle)}
    return salida


def medir_paneles(servicio, pid, panel):
    """10/30/60 piezas con 100.000 filas (p.8) y memoria (p.13)."""
    salida = {}
    for cuantas in (10, 30, 60):
        definicion = definicion_piezas(panel, cuantas)
        respuesta, segundos = medir(
            lambda d=definicion: servicio
            .recalcular_interaccion_dashboard(
                pid, deepcopy(d), [p["id"] for p in d["piezas"]]))
        salida[str(cuantas)] = {
            "recalculo_s": segundos,
            "bytes": _bytes_json(respuesta),
            "valor_medida": _valor(respuesta),
            "rss_mb": rss_mb()}
    return salida


def medir_exportaciones(servicio, pid, panel, definicion):
    """CSV/Excel 100.000, PDF, PNG y HTML (p.10)."""
    salida = {}
    caminos = {
        "csv": lambda: servicio.exportar_panel_datos(
            pid, panel["id"], formato_datos="csv",
            definicion=deepcopy(definicion), titulo="Ventas"),
        "xlsx": lambda: servicio.exportar_panel_datos(
            pid, panel["id"], formato_datos="xlsx",
            definicion=deepcopy(definicion), titulo="Ventas"),
        "pdf": lambda: servicio.exportar_panel_pdf(
            pid, panel["id"], definicion=deepcopy(definicion),
            titulo="Ventas"),
        "png": lambda: servicio.exportar_panel_png(
            pid, panel["id"], definicion=deepcopy(definicion),
            titulo="Ventas"),
        "html": lambda: servicio.exportar_panel_html(
            pid, panel["id"], definicion=deepcopy(definicion),
            titulo="Ventas"),
    }
    for formato, camino in caminos.items():
        (datos, nombre, _mime), segundos = medir(camino)
        salida[formato] = {"segundos": segundos,
                           "bytes": len(datos), "nombre": nombre}
    return salida


def medir_mapa(tmp):
    """Pieza mapa con municipio sembrado, 100.000 filas (p.9)."""
    repo = crear_repositorio(f"sqlite:///{tmp}/mapa.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp / "datos-mapa")
    try:
        pid = sembrar_proyecto(servicio, 100_000,
                               con_municipio=True,
                               nombre="Medición F8 mapa")
        dashboard, segundos = medir(lambda s=servicio, i=pid: s.dashboard(i))
        piezas = dashboard["paneles"][0]["definicion"]["piezas"]
        mapa = [p for p in piezas
                if (p.get("datos") or {}).get("tipo_grafico")
                == "mapa"]
        geo = RAIZ / "src/etlmaster/activos/geo-espana"
        return {
            "dashboard_s": segundos,
            "piezas_mapa": [p["titulo"] for p in mapa],
            "geometria_bytes": {
                nombre: (geo / nombre).stat().st_size
                for nombre in ("espana.geojson",
                               "provincias.geojson",
                               "indice.json")},
            "municipios_bytes": sum(
                f.stat().st_size
                for f in (geo / "municipios").glob("*.geojson")),
        }
    finally:
        servicio.detener_programador()
        repo.cerrar()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", required=True)
    parser.add_argument(
        "--volumenes", default=",".join(map(str, VOLUMENES)))
    parser.add_argument(
        "--tmp", default=None,
        help="carpeta desechable con espacio para 1.000.000 "
             "de filas (por defecto, la temporal del sistema)")
    args = parser.parse_args()
    volumenes = [int(v) for v in args.volumenes.split(",")]
    resultado = {
        "equipo": {
            "sistema": platform.platform(),
            "python": platform.python_version(),
            "procesador": platform.processor() or "sin declarar",
        },
        "presupuestos_d1": PRESUPUESTOS,
        "volumenes": {},
    }
    with tempfile.TemporaryDirectory(
            prefix="etlmaster-f8-g1-", dir=args.tmp) as tmp_crudo:
        tmp = Path(tmp_crudo)
        for n in volumenes:
            servicio, repo, pid, panel, definicion, datos = \
                medir_volumen(tmp, n)
            try:
                if n == 100_000:
                    datos["interacciones"] = medir_interacciones(
                        servicio, pid, definicion)
                    datos["paneles"] = medir_paneles(
                        servicio, pid, panel)
                    datos["exportaciones"] = medir_exportaciones(
                        servicio, pid, panel, definicion)
                    # Repetible (p.14): segunda pasada completa.
                    _d, repetido_s = medir(
                        lambda s=servicio, i=pid: s.dashboard(i))
                    datos["dashboard_repetido_s"] = repetido_s
                resultado["volumenes"][str(n)] = datos
                print(n, json.dumps(datos, ensure_ascii=False),
                      flush=True)
            finally:
                servicio.detener_programador()
                repo.cerrar()
                # Limpieza tras medir cada volumen (mapa G1):
                # el proyecto desechable no llena el disco.
                for resto in tmp.glob(f"v{n}.db*"):
                    resto.unlink(missing_ok=True)
                shutil.rmtree(tmp / f"datos-{n}",
                              ignore_errors=True)
        resultado["mapa"] = medir_mapa(tmp)
        print("mapa", json.dumps(resultado["mapa"],
                                 ensure_ascii=False), flush=True)
    Path(args.salida).write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print("guardado en", args.salida)


if __name__ == "__main__":
    main()
