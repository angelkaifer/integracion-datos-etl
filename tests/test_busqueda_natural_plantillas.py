"""Búsqueda natural de plantillas: sondas de intención, no nombre exacto.

Pasos 1-6 del plan de huecos de plantillas: sector como impulso (no
filtro), intención auditable en las 304 contextualizadas, vacías
ampliadas, raíces verbales y sinónimos, errata de una edición si
salen pocos, ranking que suma campos con rareza, corte de cola y
pregunta guiada con chips en duda/cero. Un solo buscador: la misma
regla en ``buscar_catalogo``, ``buscar_plantillas`` y el repuesto
de la interfaz.
"""

import unicodedata
from pathlib import Path

from etlmaster.catalogo_fase2 import buscar_catalogo, pregunta_busqueda
from etlmaster.plantillas import buscar_plantillas
from etlmaster.registro_tareas import (
    SINONIMOS_SECTOR,
    TAREAS_ESTUDIADAS,
    frases_intencion_tarea,
)

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _nombres(resultados):
    return [r["nombre"] for r in resultados]


def test_intencion_304_auditable_desde_el_registro():
    assert len(TAREAS_ESTUDIADAS) == 304
    assert len(SINONIMOS_SECTOR) == 24
    for tarea in TAREAS_ESTUDIADAS:
        frases = tarea["frases_intencion"]
        assert frases == frases_intencion_tarea(tarea)
        assert len(frases) >= 3, tarea["id"]
        assert len(set(frases)) == len(frases), tarea["id"]
        assert tarea["sinonimos_sector"], tarea["id"]

        # Auditable: cada frase comparte alguna palabra con el
        # nombre, la salida o los errores de su tarea; ninguna
        # inventa una tarea distinta.
        def palabras_de(texto):
            sin_acentos = "".join(
                c
                for c in unicodedata.normalize("NFD", texto.lower())
                if unicodedata.category(c) != "Mn"
            )
            return set("".join(c if c.isalnum() else " " for c in sin_acentos).split())

        propias = set()
        for texto in (tarea["nombre"], tarea["salida"], tarea["errores_tipicos"]):
            propias.update(palabras_de(texto))
        for frase in frases:
            assert palabras_de(frase) & propias, (tarea["id"], frase)


def test_verbos_y_sinonimos_encuentran_la_tarea():
    casos = [
        ("alumnos que faltan mucho últimamente", "", "Asistencia/faltas seguidas"),
        ("pacientes que cancelan las citas", "", "Ausencias/cancelaciones"),
        ("vecinos que no pagan la comunidad", "", "Cuotas pendientes por comunidad"),
        ("clientes que me deben dinero", "", "Quién me debe y desde cuándo"),
        ("facturas que vencen esta semana", "", "Preparar facturas vencidas"),
        ("repetidos en la lista de clientes", "", "Preparar la lista de clientes sin repetidos"),
    ]
    for texto, sector, esperada in casos:
        assert esperada in _nombres(buscar_catalogo(texto, sector))[:5], texto
    assert buscar_catalogo("alumnos que faltan mucho últimamente")[0]["nombre"] == (
        "Asistencia/faltas seguidas"
    )
    # «quién no ha pagado» ya no devuelve 78 tarjetas con una
    # derrama primera: manda lo general de cobros y la cola se corta.
    resultados = buscar_catalogo("quién no ha pagado")
    assert len(resultados) <= 50
    assert "Cobros e impagos" in _nombres(resultados)[:5]
    assert resultados[0]["nombre"] != "Derramas: quién ha pagado qué"


def test_sector_impulso_no_filtro():
    sin_sector = buscar_catalogo("quién no ha pagado")
    con_sector = buscar_catalogo("quién no ha pagado", "Administración de fincas")
    # Con tu sector, lo de tu sector sube…
    assert con_sector[0]["sector"] == "Administración de fincas"
    assert "Derramas: quién ha pagado qué" in _nombres(con_sector)[:3]
    pos_sin = _nombres(sin_sector).index("Derramas: quién ha pagado qué")
    pos_con = _nombres(con_sector).index("Derramas: quién ha pagado qué")
    assert pos_con < pos_sin
    # …pero no es un filtro: sigue saliendo lo de otros sectores.
    assert any(r["sector"] != "Administración de fincas" for r in con_sector)
    assert "es de tu sector" in con_sector[0]["motivo"]
    # Sin texto, el sector sigue siendo la categoría que se mira.
    assert len(buscar_catalogo("", "")) == 64
    assert len(buscar_catalogo("", "General")) == 43
    comercio = buscar_catalogo("", "Comercio")
    assert all(r["sector"] == "Comercio" or "Comercio" in r["categorias"] for r in comercio)
    # Con texto y sector General/Todos no se esconde nada.
    assert buscar_catalogo("alumnos que faltan", "General")[0]["sector"] == "Academia"
    assert buscar_catalogo("alumnos que faltan", "Todos")[0]["sector"] == "Academia"


def test_vacias_ampliadas_no_buscan():
    for texto in ("a", "de", "y", "quiero", "no me han", "quiero saber"):
        assert buscar_catalogo(texto) == [], texto
    # Pero «no»/«sin» dentro de una frase con contenido sí buscan.
    assert buscar_catalogo("sin pareja")[0]["plantilla_id"] == "gen-juntar-dos-archivos"
    assert buscar_catalogo("quién no ha pagado")


def test_errata_una_edicion_si_pocos():
    resultados = buscar_catalogo("inbentario")
    assert resultados
    assert resultados[0]["nombre"] == "Preparar el inventario para revisar"
    assert "errata" in resultados[0]["motivo"]
    # Sin errata, el mismo resultado sin nota de errata.
    assert "errata" not in buscar_catalogo("inventario")[0]["motivo"]


def test_ranking_suma_campos_y_corta_la_cola():
    for texto in ("juntar", "clientes", "ventas", "quién no ha pagado"):
        resultados = buscar_catalogo(texto)
        assert 0 < len(resultados) <= 50, texto
        puntos = [r["puntos"] for r in resultados]
        assert puntos == sorted(puntos, reverse=True) or resultados[0]["puntos"] >= max(puntos)
    # Una palabra suelta ambigua: la general de siempre antes que
    # una contextualizada de un sector no elegido; con tu sector,
    # la contextualizada sube delante.
    assert buscar_catalogo("caducidades")[0]["nombre"] == "Vencimientos por urgencia"
    assert buscar_catalogo("caducidades", "Fábrica e industria")[0]["nombre"] == ("Caducidad/FEFO")
    assert buscar_catalogo("descuentos")[0]["nombre"] == "Calcular una columna nueva"
    assert buscar_catalogo("descuentos", "Academia")[0]["nombre"] == ("Descuentos familiares/becas")
    # La genérica de parecidos ya no sale primera por el «no».
    assert buscar_catalogo("quién no ha pagado")[0]["plantilla_id"] != "gen-buscar-parecidos"


def test_nombre_exacto_sigue_mandando_en_las_304_con_su_sector():
    fallos = []
    for tarea in TAREAS_ESTUDIADAS:
        resultados = buscar_catalogo(tarea["nombre"], tarea["sector"])
        if not resultados or resultados[0]["plantilla_id"] != tarea["id"]:
            fallos.append(tarea["id"])
    assert fallos == []


def test_pregunta_duda_y_cero_con_chips():
    cero = pregunta_busqueda("xyzqq sin sentido", buscar_catalogo("xyzqq sin sentido"))
    assert cero["tipo"] == "cero"
    assert cero["pregunta"] == "¿Qué quieres conseguir con tus datos?"
    assert len(cero["chips"]) >= 3
    resultados = buscar_catalogo("quién no ha pagado")
    duda = pregunta_busqueda("quién no ha pagado", resultados)
    assert duda is not None and duda["tipo"] == "duda"
    assert duda["chips"] == _nombres(resultados)[:3]
    # Nombre exacto: no hay duda que preguntar.
    exactos = buscar_catalogo("Cobros e impagos")
    assert pregunta_busqueda("Cobros e impagos", exactos) is None


def test_un_solo_buscador_misma_regla():
    # buscar_plantillas (las 64) usa la misma regla: verbos y
    # sinónimos encuentran lo mismo que en buscar_catalogo.
    assert buscar_plantillas("vecinos que no pagan comunidad")[0]["plantilla"]["id"] == (
        "cuotas-comunidades-fincas"
    )
    assert buscar_plantillas("quién no ha pagado")[0]["plantilla"]["id"] in {
        "sec-arqueo-parcial",
        "cobros-impagos",
    }
    repetida = buscar_plantillas("facturas " * 1000)
    una_vez = buscar_plantillas("facturas")
    assert repetida[0]["puntos"] == una_vez[0]["puntos"]
    assert len(repetida[0]["motivo"]) < 200
    # Sector impulso también aquí, sin esconder el resto.
    con_sector = buscar_plantillas("quién no ha pagado", sector="Administración de fincas")
    assert len(con_sector) == 64
    assert con_sector[0]["plantilla"]["sector"] == "Administración de fincas"


def test_interfaz_pasa_sector_top10_y_chips():
    # El sector elegido viaja al backend como impulso.
    assert '"/api/plantillas/buscar?texto="' in INTERFAZ
    assert '"&sector=" + encodeURIComponent(sector)' in INTERFAZ
    # Corte a 10 tarjetas con «ver más».
    assert "mostrarBusquedaPlantillas = 10" in INTERFAZ
    assert "ver-mas-busqueda-plantillas" in INTERFAZ
    assert "Ver más (" in INTERFAZ
    # Pregunta de duda/cero con chips que relanzan la búsqueda.
    assert 'id="pregunta-plantillas"' in INTERFAZ
    assert "¿Qué quieres conseguir con tus datos?" in INTERFAZ
    assert "¿Cuál se parece más a lo tuyo?" in INTERFAZ
    assert "data-chip-plantilla" in INTERFAZ
    # El repuesto local sigue la misma regla: vacías, raíces y
    # sinónimos, no subcadenas.
    assert "function raizPalabra" in INTERFAZ
    assert "GRUPOS_SINONIMOS_BUSQUEDA" in INTERFAZ
    assert '"quiero"' in INTERFAZ


def test_intencion_sin_sustantivo_del_catalogo():
    # Sondas nuevas (distintas de cualquier holdout): verbos y
    # sinónimos sin el sustantivo del catálogo — dejarlo/darse de
    # baja, consumir antes de que se pase, defectuosas, cuotas sin
    # facturar, género parado, basura/sobras, portal sin certificado,
    # luz de madrugada, emergencias en domingo, rendir por debajo.
    casos = [
        ("estudiantes que quieren dejarlo y darse de baja", "Academia", "Riesgo abandono"),
        (
            "material que hay que consumir antes de que se pase de fecha",
            "Fábrica e industria",
            "Caducidad/FEFO",
        ),
        (
            "piezas defectuosas que salen mal una y otra vez",
            "Fábrica e industria",
            "Calidad defectos Pareto/FPY",
        ),
        (
            "cuotas de suscripcion de este mes todavia sin facturar",
            "Autónomo",
            "Facturas recurrentes que faltan",
        ),
        ("articulos parados que no se mueven del almacen", "Comercio", "Lo que no rota"),
        ("platos que acaban en la basura y sobras de cocina", "Hostelería", "Mermas por motivo"),
        (
            "pisos que no salen al portal por falta de certificado",
            "Inmobiliaria",
            "Cartera no publicable",
        ),
        (
            "luz que se gasta de madrugada con el local cerrado",
            "Energía",
            "Consumo fantasma nocturno",
        ),
        (
            "emergencias atendidas en domingo y de madrugada",
            "Servicios técnicos",
            "Urgencias fuera de horario",
        ),
        (
            "local que rinde muy por debajo de la media de la cadena",
            "Cadena multisede",
            "Sede que se desvía de la media",
        ),
        (
            "clientes que regresan a comprar otra vez",
            "Alojamiento y turismo",
            "Clientes que repiten",
        ),
    ]
    for texto, sector, esperada in casos:
        assert esperada in _nombres(buscar_catalogo(texto, sector))[:5], texto


def test_errata_en_palabra_desconocida_con_otros_aciertos():
    # La errata se corrige aunque otros tokens ya acierten y salgan
    # muchos resultados: «facturazion»/«eletricidad» nombran el
    # concepto de su corrección, con nota de errata en el motivo.
    resultados = buscar_catalogo("facturazion mensual sin emitir todavia", "Autónomo")
    assert "Facturas recurrentes que faltan" in _nombres(resultados)[:5]
    assert any("errata" in r["motivo"] for r in resultados[:5])
    resultados = buscar_catalogo("consumo de eletricidad nocturno en la oficina", "Energía")
    assert resultados[0]["nombre"] == "Consumo fantasma nocturno"
    assert "errata" in resultados[0]["motivo"]
    # Una palabra conocida nunca se «corrige» a otra.
    assert "errata" not in buscar_catalogo("electricidad nocturno", "Energía")[0]["motivo"]
