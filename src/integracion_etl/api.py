"""API FastAPI con interfaz web en /.

La interfaz (interfaz.html) permite probar todo desde el navegador:
crear proyectos con sus tablas destino, subir archivos, mapear sus
columnas, ejecutar la sincronización, ver los datos y construir
informes a medida. Los endpoints reutilizan el mismo Sincronizador
genérico y el mismo repositorio que la CLI; el dominio no cambia.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from .config import cargar_ajustes
from .dominio import (
    Campo,
    Fuente,
    InformeGuardado,
    Proyecto,
    RutaFuente,
    TablaDestino,
)
from .fuentes import columnas_y_vista_previa, detectar_formato, leer_registros
from .informes import ejecutar_informe, exportar_tabla_csv, informe_a_csv
from .persistencia import RepositorioSql, crear_engine, serializar_valor
from .servicios import Sincronizador, sembrar_ejemplo

app = FastAPI(title="Integración y ETL de datos para pyme")

_RUTA_INTERFAZ = Path(__file__).with_name("interfaz.html")


def _repositorio() -> RepositorioSql:
    repo = RepositorioSql(crear_engine(cargar_ajustes().database_url))
    sembrar_ejemplo(repo)
    return repo


def _proyecto_o_404(repo: RepositorioSql, proyecto_id: int) -> Proyecto:
    proyecto = repo.obtener_proyecto(proyecto_id)
    if proyecto is None:
        raise HTTPException(status_code=404, detail=f"Proyecto desconocido: {proyecto_id}")
    return proyecto


def _tabla_o_404(proyecto: Proyecto, tabla_id: int) -> TablaDestino:
    try:
        return proyecto.tabla(tabla_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class CampoEntrada(BaseModel):
    nombre: str
    tipo: str = "texto"
    obligatorio: bool = False
    formato: str | None = None
    minimo: str | None = None


class TablaEntrada(BaseModel):
    nombre: str
    campos: list[CampoEntrada]
    clave: list[str]
    regla_fusion: str = "rellenar_huecos"


class ProyectoEntrada(BaseModel):
    nombre: str
    descripcion: str = ""
    tablas: list[TablaEntrada] = []


class RutaEntrada(BaseModel):
    tabla_id: int
    mapeo: dict[str, str]
    filtro_columna: str | None = None
    filtro_valor: str | None = None


class InformeEntrada(BaseModel):
    nombre: str | None = None
    tabla_id: int
    agrupar_por: list[str] = []
    medida: str = "recuento"
    campo_medida: str | None = None
    filtros: list[dict] = []


def _tabla_desde_entrada(entrada: TablaEntrada) -> TablaDestino:
    try:
        return TablaDestino(
            nombre=entrada.nombre,
            campos=[
                Campo(
                    nombre=c.nombre,
                    tipo=c.tipo,
                    obligatorio=c.obligatorio,
                    formato=c.formato,
                    minimo=c.minimo,
                )
                for c in entrada.campos
            ],
            clave=entrada.clave,
            regla_fusion=entrada.regla_fusion,
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _proyecto_como_diccionario(proyecto: Proyecto) -> dict:
    return {
        "id": proyecto.id,
        "nombre": proyecto.nombre,
        "descripcion": proyecto.descripcion,
        "tablas": [_tabla_como_diccionario(t) for t in proyecto.tablas],
    }


def _tabla_como_diccionario(tabla: TablaDestino) -> dict:
    return {
        "id": tabla.id,
        "nombre": tabla.nombre,
        "campos": [
            {
                "nombre": c.nombre,
                "tipo": c.tipo,
                "obligatorio": c.obligatorio,
                "formato": c.formato,
                "minimo": c.minimo,
            }
            for c in tabla.campos
        ],
        "clave": list(tabla.clave),
        "regla_fusion": tabla.regla_fusion,
    }


def _fuente_como_diccionario(repo: RepositorioSql, fuente: Fuente) -> dict:
    try:
        contenido = repo.contenido_fuente(fuente.id)
        columnas, vista = columnas_y_vista_previa(contenido, fuente.formato)
    except (ValueError, TypeError):
        columnas, vista = [], []
    return {
        "id": fuente.id,
        "proyecto_id": fuente.proyecto_id,
        "nombre": fuente.nombre,
        "formato": fuente.formato,
        "nombre_archivo": fuente.nombre_archivo,
        "columnas": columnas,
        "vista_previa": [{k: str(v) for k, v in fila.items()} for fila in vista],
        "rutas": [
            {
                "id": r.id,
                "tabla_id": r.tabla_id,
                "mapeo": r.mapeo,
                "filtro_columna": r.filtro_columna,
                "filtro_valor": r.filtro_valor,
            }
            for r in fuente.rutas
        ],
    }


def _validar_rutas(
    proyecto: Proyecto, fuente: Fuente, rutas: list[RutaEntrada]
) -> list[RutaFuente]:
    """Valida las rutas de una fuente contra las tablas del proyecto."""
    validadas: list[RutaFuente] = []
    for ruta in rutas:
        tabla = _tabla_o_404(proyecto, ruta.tabla_id)
        campos = {c.nombre for c in tabla.campos}
        for destino in ruta.mapeo.values():
            if destino not in campos:
                raise HTTPException(
                    status_code=400,
                    detail=f"El campo {destino!r} no existe en la tabla {tabla.nombre!r}",
                )
        try:
            validadas.append(
                RutaFuente(
                    tabla_id=ruta.tabla_id,
                    mapeo=ruta.mapeo,
                    filtro_columna=ruta.filtro_columna,
                    filtro_valor=ruta.filtro_valor,
                )
            )
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not validadas:
        raise HTTPException(status_code=400, detail="La fuente necesita al menos una ruta")
    return validadas


@app.get("/", response_class=HTMLResponse)
def interfaz() -> str:
    """Interfaz web: proyectos, mapeo, ejecución e informes."""
    return _RUTA_INTERFAZ.read_text(encoding="utf-8")


@app.get("/api/proyectos")
def listar_proyectos() -> list[dict]:
    """Proyectos de integración con sus tablas destino."""
    repo = _repositorio()
    return [_proyecto_como_diccionario(p) for p in repo.listar_proyectos()]


@app.post("/api/proyectos", status_code=201)
def crear_proyecto(entrada: ProyectoEntrada) -> dict:
    """Crea un proyecto con sus tablas destino configuradas."""
    repo = _repositorio()
    try:
        proyecto = Proyecto(
            nombre=entrada.nombre,
            descripcion=entrada.descripcion,
            tablas=[_tabla_desde_entrada(t) for t in entrada.tablas],
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _proyecto_como_diccionario(repo.crear_proyecto(proyecto))


@app.get("/api/proyectos/{proyecto_id}")
def obtener_proyecto(proyecto_id: int) -> dict:
    """Un proyecto con sus tablas destino."""
    return _proyecto_como_diccionario(_proyecto_o_404(_repositorio(), proyecto_id))


class ProyectoEdicion(BaseModel):
    nombre: str
    descripcion: str = ""


@app.put("/api/proyectos/{proyecto_id}")
def editar_proyecto(proyecto_id: int, entrada: ProyectoEdicion) -> dict:
    """Cambia el nombre y la descripción de un proyecto (sus tablas no se tocan)."""
    repo = _repositorio()
    try:
        actualizado = repo.actualizar_proyecto(proyecto_id, entrada.nombre, entrada.descripcion)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if actualizado is None:
        raise HTTPException(status_code=404, detail=f"Proyecto desconocido: {proyecto_id}")
    return _proyecto_como_diccionario(actualizado)


@app.delete("/api/proyectos/{proyecto_id}")
def eliminar_proyecto(proyecto_id: int) -> dict:
    """Borra un proyecto con sus datos, fuentes e informes."""
    repo = _repositorio()
    _proyecto_o_404(repo, proyecto_id)
    repo.eliminar_proyecto(proyecto_id)
    return {"eliminado": proyecto_id}


@app.post("/api/proyectos/{proyecto_id}/tablas", status_code=201)
def agregar_tabla(proyecto_id: int, entrada: TablaEntrada) -> dict:
    """Añade una tabla destino a un proyecto existente."""
    repo = _repositorio()
    proyecto = _proyecto_o_404(repo, proyecto_id)
    tabla = _tabla_desde_entrada(entrada)
    if any(t.nombre == tabla.nombre for t in proyecto.tablas):
        raise HTTPException(status_code=400, detail=f"Ya existe una tabla llamada {tabla.nombre!r}")
    return _tabla_como_diccionario(repo.agregar_tabla(proyecto_id, tabla))


@app.put("/api/proyectos/{proyecto_id}/tablas/{tabla_id}")
def editar_tabla(proyecto_id: int, tabla_id: int, entrada: TablaEntrada) -> dict:
    """Sustituye la definición de una tabla destino por la nueva.

    Cambia nombre, campos, clave y regla de fusión. Los campos que
    desaparecen pierden sus datos; los avisos de lo que se ha perdido
    (y de la clave cambiada) vienen en la respuesta. No se puede dejar
    la tabla sin campos ni sin clave: la validación lo rechaza con 400.
    """
    repo = _repositorio()
    proyecto = _proyecto_o_404(repo, proyecto_id)
    _tabla_o_404(proyecto, tabla_id)
    tabla = _tabla_desde_entrada(entrada)
    tabla.id = tabla_id
    try:
        resultado = repo.actualizar_tabla(proyecto_id, tabla)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "tabla": _tabla_como_diccionario(resultado["tabla"]),
        "avisos": resultado["avisos"],
        "campos_eliminados": resultado["campos_eliminados"],
        "fuentes_eliminadas": resultado["fuentes_eliminadas"],
        "informes_eliminados": resultado["informes_eliminados"],
    }


@app.delete("/api/proyectos/{proyecto_id}/tablas/{tabla_id}")
def eliminar_tabla(proyecto_id: int, tabla_id: int) -> dict:
    """Borra una tabla destino con sus datos, sus mapeos y sus informes sobre ella."""
    repo = _repositorio()
    _proyecto_o_404(repo, proyecto_id)
    if not repo.eliminar_tabla(proyecto_id, tabla_id):
        raise HTTPException(status_code=404, detail=f"Tabla desconocida: {tabla_id}")
    return {"eliminado": tabla_id}


@app.get("/api/proyectos/{proyecto_id}/estado")
def estado_proyecto(proyecto_id: int) -> dict:
    """Resumen del proyecto: registros por tabla y última ejecución."""
    repo = _repositorio()
    proyecto = _proyecto_o_404(repo, proyecto_id)
    ejecuciones = repo.listar_ejecuciones(proyecto_id)
    ultima = ejecuciones[-1] if ejecuciones else None
    return {
        "proyecto": _proyecto_como_diccionario(proyecto),
        "tablas": [
            {
                "tabla_id": tabla.id,
                "nombre": tabla.nombre,
                "registros": repo.contar_registros(proyecto_id, tabla),
            }
            for tabla in proyecto.tablas
        ],
        "fuentes": len(repo.listar_fuentes(proyecto_id)),
        "ejecuciones": len(ejecuciones),
        "conflictos": len(repo.listar_conflictos(proyecto_id)),
        "errores": len(repo.listar_errores(proyecto_id)),
        "ultima_ejecucion": None if ultima is None else ultima.como_diccionario(),
    }


@app.post("/api/proyectos/{proyecto_id}/fuentes", status_code=201)
async def subir_fuente(proyecto_id: int, archivo: UploadFile = File(...)) -> dict:
    """Sube un archivo (CSV, JSON o Excel) como fuente del proyecto.

    Detecta el formato por la extensión y devuelve las columnas y
    las primeras filas, para mapearlas a continuación. El mapeo se
    guarda aparte, con PUT /fuentes/{id}/rutas.
    """
    repo = _repositorio()
    _proyecto_o_404(repo, proyecto_id)
    try:
        formato = detectar_formato(archivo.filename or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    contenido = await archivo.read()
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo está vacío")
    try:
        leer_registros(contenido, formato)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo leer el archivo: {exc}") from exc
    fuente = repo.guardar_fuente(
        Fuente(
            proyecto_id=proyecto_id,
            nombre=archivo.filename or "archivo",
            formato=formato,
            nombre_archivo=archivo.filename or "archivo",
        ),
        contenido,
        rutas=[],
    )
    return _fuente_como_diccionario(repo, fuente)


@app.get("/api/proyectos/{proyecto_id}/fuentes")
def listar_fuentes(proyecto_id: int) -> list[dict]:
    """Fuentes de un proyecto, con sus columnas y sus rutas de mapeo."""
    repo = _repositorio()
    _proyecto_o_404(repo, proyecto_id)
    return [_fuente_como_diccionario(repo, f) for f in repo.listar_fuentes(proyecto_id)]


@app.put("/api/proyectos/{proyecto_id}/fuentes/{fuente_id}/rutas")
def guardar_rutas(proyecto_id: int, fuente_id: int, rutas: list[RutaEntrada]) -> dict:
    """Guarda el mapeo de una fuente: a qué tabla va cada columna."""
    repo = _repositorio()
    proyecto = _proyecto_o_404(repo, proyecto_id)
    fuente = repo.obtener_fuente(fuente_id)
    if fuente is None or fuente.proyecto_id != proyecto_id:
        raise HTTPException(status_code=404, detail=f"Fuente desconocida: {fuente_id}")
    contenido = repo.contenido_fuente(fuente_id)
    columnas, _ = columnas_y_vista_previa(contenido, fuente.formato)
    for ruta in rutas:
        for columna in ruta.mapeo:
            if columna not in columnas:
                raise HTTPException(
                    status_code=400,
                    detail=f"La columna {columna!r} no está en {fuente.nombre_archivo!r}",
                )
    validadas = _validar_rutas(proyecto, fuente, rutas)
    repo.actualizar_rutas_fuente(fuente_id, validadas)
    return _fuente_como_diccionario(repo, repo.obtener_fuente(fuente_id))


@app.delete("/api/proyectos/{proyecto_id}/fuentes/{fuente_id}")
def eliminar_fuente(proyecto_id: int, fuente_id: int) -> dict:
    """Borra una fuente del proyecto (sus datos cargados se quedan)."""
    repo = _repositorio()
    _proyecto_o_404(repo, proyecto_id)
    fuente = repo.obtener_fuente(fuente_id)
    if fuente is None or fuente.proyecto_id != proyecto_id:
        raise HTTPException(status_code=404, detail=f"Fuente desconocida: {fuente_id}")
    repo.eliminar_fuente(fuente_id)
    return {"eliminado": fuente_id}


@app.post("/api/proyectos/{proyecto_id}/ejecutar")
def ejecutar_proyecto(proyecto_id: int, fuente: int | None = Query(default=None)) -> list[dict]:
    """Ejecuta las fuentes del proyecto (o una sola) y audita el resultado.

    Es idempotente: reimportar no duplica nada. Devuelve una ejecución
    por fuente, con sus contadores y las columnas ignoradas.
    """
    repo = _repositorio()
    proyecto = _proyecto_o_404(repo, proyecto_id)
    try:
        ejecuciones = Sincronizador(repo).ejecutar_proyecto(proyecto, fuente_id=fuente)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [e.como_diccionario() for e in ejecuciones]


@app.get("/api/proyectos/{proyecto_id}/tablas/{tabla_id}/registros")
def listar_registros(proyecto_id: int, tabla_id: int, q: str | None = None) -> list[dict]:
    """Registros de una tabla destino, con buscador opcional por texto."""
    repo = _repositorio()
    proyecto = _proyecto_o_404(repo, proyecto_id)
    tabla = _tabla_o_404(proyecto, tabla_id)
    filas = repo.listar_registros(proyecto_id, tabla)
    if q:
        texto = q.strip().lower()
        filas = [
            f
            for f in filas
            if any(texto in str(serializar_valor(v)).lower() for v in f.values() if v is not None)
        ]
    return [
        {k: ("" if v is None else serializar_valor(v)) for k, v in fila.items()} for fila in filas
    ]


@app.get("/api/proyectos/{proyecto_id}/tablas/{tabla_id}/exportar.csv")
def exportar_tabla(proyecto_id: int, tabla_id: int) -> Response:
    """Descarga una tabla destino en CSV, lista para hoja de cálculo."""
    import tempfile

    repo = _repositorio()
    proyecto = _proyecto_o_404(repo, proyecto_id)
    tabla = _tabla_o_404(proyecto, tabla_id)
    with tempfile.TemporaryDirectory() as temporal:
        ruta = exportar_tabla_csv(repo, proyecto_id, tabla, Path(temporal) / "tabla.csv")
        contenido = ruta.read_text(encoding="utf-8")
    return Response(
        contenido,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{tabla.nombre}.csv"'},
    )


@app.get("/api/proyectos/{proyecto_id}/ejecuciones")
def listar_ejecuciones(proyecto_id: int) -> list[dict]:
    """Historial auditado de sincronizaciones del proyecto."""
    repo = _repositorio()
    _proyecto_o_404(repo, proyecto_id)
    return [e.como_diccionario() for e in repo.listar_ejecuciones(proyecto_id)]


@app.get("/api/proyectos/{proyecto_id}/conflictos")
def listar_conflictos(proyecto_id: int) -> list[dict]:
    """Conflictos detectados en el proyecto, con su explicación."""
    repo = _repositorio()
    _proyecto_o_404(repo, proyecto_id)
    return [
        {
            "id": c.id,
            "tipo": c.tipo,
            "detalle": c.detalle,
            "ejecucion_id": c.ejecucion_id,
        }
        for c in repo.listar_conflictos(proyecto_id)
    ]


@app.get("/api/proyectos/{proyecto_id}/errores")
def listar_errores(proyecto_id: int) -> list[dict]:
    """Errores de importación del proyecto, con la fila que falló."""
    repo = _repositorio()
    _proyecto_o_404(repo, proyecto_id)
    return [
        {
            "id": e.id,
            "fuente": e.fuente,
            "fila": e.fila,
            "motivo": e.motivo,
            "ejecucion_id": e.ejecucion_id,
        }
        for e in repo.listar_errores(proyecto_id)
    ]


def _informe_desde_entrada(
    proyecto: Proyecto, entrada: InformeEntrada, nombre: str | None = None
) -> InformeGuardado:
    tabla = _tabla_o_404(proyecto, entrada.tabla_id)
    for campo in entrada.agrupar_por:
        try:
            tabla.campo(campo)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if entrada.campo_medida is not None:
        try:
            campo_medida = tabla.campo(entrada.campo_medida)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if entrada.medida != "recuento" and campo_medida.tipo != "numero":
            raise HTTPException(
                status_code=400,
                detail=f"El campo {entrada.campo_medida!r} no es numérico",
            )
    try:
        return InformeGuardado(
            proyecto_id=proyecto.id,
            nombre=nombre or entrada.nombre or "Informe sin nombre",
            tabla_id=entrada.tabla_id,
            agrupar_por=entrada.agrupar_por,
            medida=entrada.medida,
            campo_medida=entrada.campo_medida,
            filtros=entrada.filtros,
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _informe_como_diccionario(informe: InformeGuardado) -> dict:
    return {
        "id": informe.id,
        "proyecto_id": informe.proyecto_id,
        "nombre": informe.nombre,
        "tabla_id": informe.tabla_id,
        "agrupar_por": informe.agrupar_por,
        "medida": informe.medida,
        "campo_medida": informe.campo_medida,
        "filtros": informe.filtros,
    }


@app.get("/api/proyectos/{proyecto_id}/informes")
def listar_informes(proyecto_id: int) -> list[dict]:
    """Informes guardados del proyecto."""
    repo = _repositorio()
    _proyecto_o_404(repo, proyecto_id)
    return [_informe_como_diccionario(i) for i in repo.listar_informes(proyecto_id)]


@app.post("/api/proyectos/{proyecto_id}/informes", status_code=201)
def crear_informe(proyecto_id: int, entrada: InformeEntrada) -> dict:
    """Guarda un informe definido por el usuario, para re-ejecutarlo."""
    repo = _repositorio()
    proyecto = _proyecto_o_404(repo, proyecto_id)
    if not entrada.nombre:
        raise HTTPException(status_code=400, detail="El informe necesita un nombre")
    informe = _informe_desde_entrada(proyecto, entrada)
    return _informe_como_diccionario(repo.guardar_informe(informe))


@app.post("/api/proyectos/{proyecto_id}/informes/ejecutar")
def ejecutar_informe_adhoc(proyecto_id: int, entrada: InformeEntrada) -> dict:
    """Ejecuta un informe sin guardarlo (vista previa del constructor)."""
    repo = _repositorio()
    proyecto = _proyecto_o_404(repo, proyecto_id)
    informe = _informe_desde_entrada(proyecto, entrada)
    tabla = _tabla_o_404(proyecto, entrada.tabla_id)
    try:
        return ejecutar_informe(repo, proyecto_id, tabla, informe)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/informes/{informe_id}/ejecutar")
def ejecutar_informe_guardado(proyecto_id: int, informe_id: int) -> dict:
    """Ejecuta un informe guardado sobre los datos actuales."""
    repo = _repositorio()
    proyecto = _proyecto_o_404(repo, proyecto_id)
    informe = repo.obtener_informe(informe_id)
    if informe is None or informe.proyecto_id != proyecto_id:
        raise HTTPException(status_code=404, detail=f"Informe desconocido: {informe_id}")
    tabla = _tabla_o_404(proyecto, informe.tabla_id)
    try:
        return ejecutar_informe(repo, proyecto_id, tabla, informe)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/proyectos/{proyecto_id}/informes/{informe_id}/exportar.csv")
def exportar_informe(proyecto_id: int, informe_id: int) -> Response:
    """Descarga el resultado de un informe guardado en CSV."""
    repo = _repositorio()
    proyecto = _proyecto_o_404(repo, proyecto_id)
    informe = repo.obtener_informe(informe_id)
    if informe is None or informe.proyecto_id != proyecto_id:
        raise HTTPException(status_code=404, detail=f"Informe desconocido: {informe_id}")
    tabla = _tabla_o_404(proyecto, informe.tabla_id)
    try:
        resultado = ejecutar_informe(repo, proyecto_id, tabla, informe)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        informe_a_csv(resultado),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="informe-{informe_id}.csv"'},
    )


@app.delete("/api/proyectos/{proyecto_id}/informes/{informe_id}")
def eliminar_informe(proyecto_id: int, informe_id: int) -> dict:
    """Borra un informe guardado (sus datos no se tocan)."""
    repo = _repositorio()
    _proyecto_o_404(repo, proyecto_id)
    informe = repo.obtener_informe(informe_id)
    if informe is None or informe.proyecto_id != proyecto_id:
        raise HTTPException(status_code=404, detail=f"Informe desconocido: {informe_id}")
    repo.eliminar_informe(informe_id)
    return {"eliminado": informe_id}


@app.post("/sincronizar")
def sincronizar_ejemplo() -> list[dict]:
    """Atajo: sincroniza el proyecto de ejemplo (clientes y pedidos).

    Es idempotente: reimportar no duplica nada. Devuelve una ejecución
    por fuente, con sus contadores.
    """
    repo = _repositorio()
    proyectos = repo.listar_proyectos()
    proyecto = proyectos[0]
    ejecuciones = Sincronizador(repo).ejecutar_proyecto(proyecto)
    return [e.como_diccionario() for e in ejecuciones]
