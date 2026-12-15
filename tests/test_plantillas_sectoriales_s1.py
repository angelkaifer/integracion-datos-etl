"""S1: plantillas sectoriales contextualizadas para las 304 tareas.

Registro canónico único (24 sectores), una plantilla por tarea
estudiada sobre la base general de su patrón, preguntas simples
(máx. 5) y mapeo de columnas. «Todos» sin búsqueda no se infla:
sigue en 64; a las contextualizadas se llega por su sector o
buscando con las palabras de la tarea.
"""

from etlmaster.aplicacion import Servicio
from etlmaster.catalogo_fase2 import buscar_catalogo, metadatos_plantilla
from etlmaster.persistencia import crear_repositorio
from etlmaster.plantillas import (
    catalogo_contextualizadas,
    catalogo_plantillas,
    plantilla_por_id,
)
from etlmaster.registro_tareas import (
    SECTORES_TAREAS,
    TAREAS_ESTUDIADAS,
    preguntas_tarea,
    resumen_cobertura,
)

# Orden por hueco aprobado: estos seis sectores van primero.
PRIMEROS = [
    "Academia",
    "Administración y municipal",
    "Recursos humanos",
    "Clínica",
    "Fábrica e industria",
    "Construcción",
]


def test_registro_canonico_304_tareas_24_sectores():
    resumen = resumen_cobertura()
    assert resumen["total_tareas"] == 304
    assert resumen["sectores"] == 24
    assert sum(resumen["por_sector"].values()) == 304
    assert sum(resumen["por_patron"].values()) == 304
    assert len({t["id"] for t in TAREAS_ESTUDIADAS}) == 304
    assert len(SECTORES_TAREAS) == 24
    primeros = []
    for tarea in TAREAS_ESTUDIADAS:
        if tarea["sector"] not in primeros:
            primeros.append(tarea["sector"])
    assert primeros[:6] == PRIMEROS
    # Sin nombres de personas en los textos: solo sector y profesión.
    for tarea in TAREAS_ESTUDIADAS:
        texto = f"{tarea['nombre']} {tarea['sector']} {tarea['profesion']}"
        for nombre in ("Javier", "Carmen", "Sofía", "Sofia"):
            assert nombre not in texto


def test_una_contextualizada_por_tarea_sobre_su_base():
    contextualizadas = catalogo_contextualizadas()
    assert len(contextualizadas) == 304
    assert len(catalogo_plantillas()) == 64
    por_id = {p["id"]: p for p in contextualizadas}
    for tarea in TAREAS_ESTUDIADAS:
        plantilla = por_id[tarea["id"]]
        assert plantilla["nombre"] == tarea["nombre"]
        assert plantilla["sector"] == tarea["sector"]
        assert plantilla["contextualizada"] is True
        assert plantilla["tarea_id"] == tarea["id"]
        # Flujo heredado de la base general: fuentes, pasos y salida.
        assert plantilla["fuentes"] and plantilla["pasos"] and plantilla["salida"]
        assert plantilla_por_id(tarea["id"])["nombre"] == tarea["nombre"]


def test_preguntas_simples_y_mapeo_columnas():
    for tarea in TAREAS_ESTUDIADAS:
        preguntas = preguntas_tarea(tarea)
        assert 4 <= len(preguntas) <= 5
        for pregunta in preguntas:
            assert pregunta["texto"].startswith("¿")
            assert pregunta["tipo"] in {"archivo", "columna", "opcion", "numero"}
            assert pregunta["mapea_a"]
        plantilla = plantilla_por_id(tarea["id"])
        assert plantilla["preguntas"] == preguntas
        # Mapeo honesto: solo las columnas que una pregunta renombra
        # de verdad; ninguna pregunta es obligatoria (saltar crea
        # igual) y apartar errores solo se pregunta donde el flujo
        # puede apartar o marcar (excepciones/reglas).
        assert all(p["obligatoria"] is False for p in preguntas)
        ids = {p["id"] for p in preguntas}
        if tarea["patron"] in {"excepciones", "reglas"}:
            assert "apartar-errores" in ids
        else:
            assert "apartar-errores" not in ids
        for fuente in plantilla["fuentes"]:
            mapeo = plantilla["mapeo_columnas"][fuente["clave"]]
            assert set(mapeo) <= {nombre for nombre, _ in fuente["columnas"]}
            assert set(mapeo.values()) <= {"columna-clave", "columna-medida"}
        meta = metadatos_plantilla(tarea["id"])
        assert meta["tipo"] == "sector_contextualizada"
        assert meta["base_id"] == tarea["base_id"]
        assert meta["variante_preseleccionada"] == tarea["variante_id"]
        assert meta["preguntas"] == preguntas
        assert meta["mapeo_columnas"] == plantilla["mapeo_columnas"]


def test_todos_no_se_infla_y_sector_llega_a_sus_tareas():
    assert len(buscar_catalogo("", "")) == 64
    assert len(buscar_catalogo("", "Todos")) == 64
    assert len(buscar_catalogo("", "General")) == 43
    resumen = resumen_cobertura()
    for sector, total in resumen["por_sector"].items():
        resultados = buscar_catalogo("", sector)
        contextualizadas = [r for r in resultados if r["tipo"] == "sector_contextualizada"]
        assert len(contextualizadas) == total, sector
        assert all(r["sector"] == sector for r in contextualizadas)
        assert all(4 <= len(r["preguntas"]) <= 5 for r in contextualizadas)


def test_cada_tarea_encuentra_su_plantilla_por_nombre_en_su_sector():
    fallos = []
    for tarea in TAREAS_ESTUDIADAS:
        resultados = buscar_catalogo(tarea["nombre"], tarea["sector"])
        if not resultados or resultados[0]["plantilla_id"] != tarea["id"]:
            fallos.append((tarea["sector"], tarea["nombre"]))
    assert fallos == []
    assert len(TAREAS_ESTUDIADAS) == 304


def test_buscar_nombre_y_sector_en_todos():
    # Una tarea por sector, buscando como hablaría la persona.
    vistas = set()
    for tarea in TAREAS_ESTUDIADAS:
        if tarea["sector"] in vistas:
            continue
        vistas.add(tarea["sector"])
        resultados = buscar_catalogo(f"{tarea['nombre']} {tarea['sector']}", "")
        assert resultados[0]["plantilla_id"] == tarea["id"], tarea
    assert len(vistas) == 24
    # Mismo nombre en dos sectores: manda el sector nombrado.
    clinica = buscar_catalogo("Presupuestos sin respuesta Clínica", "")
    tecnicos = buscar_catalogo("Presupuestos sin respuesta Servicios técnicos", "")
    assert clinica[0]["sector"] == "Clínica"
    assert tecnicos[0]["sector"] == "Servicios técnicos"


def test_crear_proyecto_desde_contextualizada(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    tarea = TAREAS_ESTUDIADAS[0]  # Academia, primera por hueco
    proyecto = servicio.crear_proyecto_desde_plantilla(tarea["id"])
    assert proyecto["nombre"] == tarea["nombre"]
    flujo = servicio.obtener_flujo(proyecto["id"])
    assert any(n["tipo"] == "fuente" for n in flujo["nodos"])
    assert any(n.get("accion") for n in flujo["nodos"])


def test_listar_368_categorias_fusionadas_y_cuentas(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    lista = servicio.listar_plantillas()
    assert len(lista) == 368
    base = [p for p in lista if p["tipo_catalogo"] != "sector_contextualizada"]
    ctx = [p for p in lista if p["tipo_catalogo"] == "sector_contextualizada"]
    assert len(base) == 64 and len(ctx) == 304
    assert all(4 <= len(p["preguntas"]) <= 5 for p in ctx)
    assert all(p["mapeo_columnas"] for p in ctx)
    # Categorías: Todos (64), General (43) y 24 sectores; sin
    # categorías compuestas duplicadas.
    categorias = {c for p in lista for c in p["categorias"]}
    assert "Academia y clínica" not in categorias
    assert "Autónomo y gestoría" not in categorias
    assert len(categorias) == 25  # General + 24 sectores
    cuentas = {c: sum(c in p["categorias"] for p in lista) for c in sorted(categorias)}
    assert cuentas["General"] == 43
    # Sectorial compuesta en las dos categorías que nombra.
    assert cuentas["Academia"] == 16  # 15 tareas + Cobros e impagos
    assert cuentas["Clínica"] == 15  # 14 tareas + la misma sectorial
    assert cuentas["Autónomo"] == 15  # 13 + 2 de Autónomo y gestoría
    assert cuentas["Gestoría"] == 15
    assert cuentas["Comercio online"] == 13
    assert cuentas["Integración de datos"] == 10
    assert cuentas["Cadena multisede"] == 10
    # Suma de sectores: 304 tareas + 21 sectoriales + 3 apariciones
    # extra de las compuestas (1 + 2).
    assert sum(v for c, v in cuentas.items() if c != "General") == 328
    filtros = servicio.catalogo_fase2()["filtros"]
    assert filtros[:2] == ["Todos", "General"]
    assert "Academia y clínica" not in filtros
    assert len(filtros) == 26  # Todos + General + 24 sectores


def test_variante_preseleccionada_siempre_en_contextualizada(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    # Unir: la base trae «solo coinciden»; la preseleccionada de la
    # tarea es «todo el primer archivo» y debe aplicarse al crear.
    proyecto = servicio.crear_proyecto_desde_plantilla("ctx-academia-ocupacion-grupos-lista-espera")
    flujo = servicio.obtener_flujo(proyecto["id"])
    unir = next(n for n in flujo["nodos"] if n.get("accion") == "unir_tablas")
    assert unir["parametros"]["modo"] == "conservar_todas_principal"
    assert proyecto["variante_id"] == "todo-primer-archivo"
    assert proyecto["respuestas_aplicadas"] == []


def test_respuestas_se_aplican_y_saltar_crea_igual(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    proyecto = servicio.crear_proyecto_desde_plantilla(
        "ctx-academia-ocupacion-grupos-lista-espera",
        respuestas={
            "archivo": "grupos.xlsx",
            "columna-clave": "grupo",
            "columna-medida": "plazas",
            "periodo": "mensual/trimestral",
        },
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    unir = next(n for n in flujo["nodos"] if n.get("accion") == "unir_tablas")
    assert unir["parametros"]["clave_principal"] == "grupo"
    assert unir["parametros"]["columnas_secundaria_a_anadir"] == ["plazas"]
    fuentes = [n["nombre"] for n in flujo["nodos"] if n["tipo"] == "fuente"]
    assert any("grupos.xlsx" in nombre and "grupo" in nombre for nombre in fuentes)
    assert len(proyecto["respuestas_aplicadas"]) == 4
    # Saltar (sin respuestas o vacías) crea igual, sin castigo.
    for respuestas in (None, {}, {"archivo": "  "}):
        otro = servicio.crear_proyecto_desde_plantilla(
            "ctx-academia-ocupacion-grupos-lista-espera", respuestas=respuestas
        )
        assert otro["respuestas_aplicadas"] == []
    # Respuesta a pregunta inexistente o en plantilla sin preguntas:
    # error llano, nunca ignorada en silencio.
    import pytest

    with pytest.raises(ValueError, match="no son de esta plantilla"):
        servicio.crear_proyecto_desde_plantilla(
            "ctx-academia-ocupacion-grupos-lista-espera",
            respuestas={"inventada": "x"},
        )
    with pytest.raises(ValueError, match="no tiene preguntas"):
        servicio.crear_proyecto_desde_plantilla(
            "gen-juntar-dos-archivos", respuestas={"archivo": "x.xlsx"}
        )


def test_apartar_errores_cambia_la_variante(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    reglas = next(t for t in TAREAS_ESTUDIADAS if t["patron"] == "reglas")
    proyecto = servicio.crear_proyecto_desde_plantilla(
        reglas["id"], respuestas={"apartar-errores": "sí, apartarlas"}
    )
    assert proyecto["variante_id"] == "apartar-excepciones"
    flujo = servicio.obtener_flujo(proyecto["id"])
    assert any(n.get("accion") == "filtrar" for n in flujo["nodos"])
    excepciones = next(t for t in TAREAS_ESTUDIADAS if t["patron"] == "excepciones")
    proyecto = servicio.crear_proyecto_desde_plantilla(
        excepciones["id"],
        respuestas={"apartar-errores": "no, dejarlas dentro marcadas"},
    )
    assert proyecto["variante_id"] == "marcar-excepciones"
    flujo = servicio.obtener_flujo(proyecto["id"])
    assert any(n.get("accion") == "columna_segun_condicion" for n in flujo["nodos"])


def test_error_en_respuestas_conserva_dialogo_y_respuestas():
    # QA ciega S1 (media): si una respuesta no se puede aplicar, el
    # diálogo de preguntas no se cierra ni se pierde lo escrito; el
    # error en llano se muestra dentro del propio diálogo.
    from pathlib import Path

    interfaz = (Path(__file__).parent.parent / "src" / "etlmaster" / "interfaz.html").read_text(
        encoding="utf-8"
    )
    preguntas = interfaz.split("function pintarPreguntasPlantilla")[1].split(
        "let plantillasDialogoToken"
    )[0]
    # Hueco de error dentro del diálogo, junto a los campos.
    assert 'id="error-preguntas-plantilla"' in preguntas
    assert 'role="alert"' in preguntas
    # Crear con respuestas (y saltar) avisa de que viene de preguntas.
    assert preguntas.count("varianteId, ajusteColumnas, false,") == 2
    assert preguntas.count(", true)") == 2
    crear = interfaz.split("async function crearProyectoDesdePlantilla")[1].split(
        "function crearDesdePlantilla"
    )[0]
    # Desde preguntas no se cierra el diálogo antes de crear: solo se
    # cierra cuando el proyecto ya existe.
    assert "desdePreguntas" in crear
    assert crear.index("await apiJson") < crear.index(
        'if (desdePreguntas && $("dialogo-plantillas").open)'
    )
    # El fallo de las respuestas se pinta en el diálogo, sin tocar los
    # campos: las respuestas escritas siguen ahí para corregirlas.
    assert 'mensaje("error-preguntas-plantilla"' in crear
    assert "tus respuestas siguen aquí" in crear
    assert "No se ha podido crear con esas respuestas" in crear
