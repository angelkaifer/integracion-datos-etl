"""Corrección 6 F8 Grupo 4 tras re-QA ciega entera 0.11.217
(17 cumple / 3 parcial / 0 defecto; NVDA/Windows aparte).

Fija las correcciones de los parciales 3, 6 y 20 sin romper
los 17 cumple. El recorrido en app real va en el informe de
corrección 6 y la re-QA ciega entera posterior es separada
(sin declarar 0/0/0).
"""
from datetime import UTC, datetime, timedelta
from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    perfilar_salida,
)
from etlmaster.dashboard_exportacion_html import _conclusion_grafico

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
APLICACION = (RAIZ / "src/etlmaster/aplicacion.py").read_text(
    encoding="utf-8")

# 20 combinaciones provincia×municipio como la siembra QA:
# mayor empatado 4.200 € (Dos Hermanas y Marbella), menor real
# Almuñécar 1.000 € en Granada, que el gráfico (12 series) no
# enseña; el menor enseñado sería Córdoba 2.600 €.
COMBINACIONES = [
    ("Sevilla", "Dos Hermanas", 4200), ("Sevilla", "Sevilla", 4000),
    ("Sevilla", "Alcalá", 3800), ("Sevilla", "Utrera", 3600),
    ("Sevilla", "Écija", 3400),
    ("Málaga", "Marbella", 4200), ("Málaga", "Málaga", 3900),
    ("Málaga", "Mijas", 3700), ("Málaga", "Fuengirola", 3500),
    ("Málaga", "Ronda", 3300),
    ("Córdoba", "Córdoba", 2600), ("Córdoba", "Lucena", 3000),
    ("Córdoba", "Montilla", 2900), ("Córdoba", "Priego", 2800),
    ("Córdoba", "Baena", 2700),
    ("Granada", "Granada", 2400), ("Granada", "Motril", 2200),
    ("Granada", "Baza", 2000), ("Granada", "Loja", 1500),
    ("Granada", "Almuñécar", 1000),
]


def _salida(llegada, cadencia=1):
    ahora = datetime.now(UTC)
    return {
        "id": "s1", "nombre": "resultado",
        "columnas": [
            {"nombre": "provincia", "tipo": "texto"},
            {"nombre": "municipio", "tipo": "texto"},
            {"nombre": "importe", "tipo": "numero"}],
        "filas": [{"provincia": p, "municipio": m, "importe": v}
                  for p, m, v in COMBINACIONES],
        "num_filas": len(COMBINACIONES), "completo": True,
        "estado_datos": {
            "codigo": "actual",
            "etiqueta": "✓ Ejecutado y al día",
            "ejecutado_en": ahora.isoformat()},
        "fuentes_alimentadoras": [{
            "nombre": "ventas.csv", "origen": "archivo",
            "llegada_en": llegada.isoformat(),
            "cadencia_dias": cadencia, "recarga_identica": False}],
    }


def _datos(rol, salida):
    pieza = {"id": "p1", "titulo": "Cruce", "posicion": {},
             "opciones": {"arranque": {
                 "rol": rol, "columna": "provincia",
                 "columna2": "municipio", "medida": "importe",
                 "salida_id": "s1"}}}
    return calcular_pieza_arranque(
        pieza, salida, perfilar_salida(salida), "todo")


def test_version_011218():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML


def test_dialogos_sin_body_y_retornos_en_viewport():
    # Salir sin guardar y los demás diálogos nativos auditados
    # por la misma pieza con la trampa del centro en documento.
    for id_dialogo in ("dialogo-salir-sin-guardar",
                       "dialogo-confirmar-dashboard",
                       "dialogo-historial-panel",
                       "dialogo-plantillas-panel",
                       "dialogo-actualizar-ahora"):
        assert f'"{id_dialogo}"' in JS
    assert "tabularSinSaltoEn($(idDialogo), evento)" in JS
    # Centro de avisos: trampa en documento, no en el diálogo.
    centro = JS.split("function enlazarCentroAvisos", 1)[1] \
        .split("F5 G2-G6", 1)[0]
    assert "document.addEventListener" in centro
    assert 'dialogo.addEventListener("keydown"' not in centro
    # Retornos exactos a viewport sin siguiente Tab: filas
    # detrás, pantalla completa (nativa y vista ampliada) y
    # terminar salir/confirmar.
    detalle = JS.split('dialogo.addEventListener("close"', 1)[1][:1600]
    assert "enfocarVisible(retorno)" in detalle
    assert "destinoRetornoDialogo(destino)" in detalle
    assert "enfocarVisible(icono)" in JS
    assert "enfocarVisible(salir)" in JS
    # Corrección 8: salir/confirmar terminan por la vía
    # central de retorno exacto sin BODY.
    assert JS.count("devolverFocoSinCaerEnBody(focoPrevio") == 2
    # Abrir diálogo recuerda abridor y lo trae a la vista al
    # cerrar sin robar foco puesto por otra pieza ni enfocar
    # detrás de otro modal.
    abrir = JS.split("function abrirDialogoDashboard", 1)[1] \
        .split("function limpiarAvisoCopia", 1)[0]
    assert "_focoAbridor" in abrir
    assert 'document.querySelector("dialog:modal")' in abrir
    assert "destinoRetornoDialogo(destino)" in abrir


def test_apiladas_calor_todas_las_combinaciones():
    llegada = datetime.now(UTC) - timedelta(days=9)
    for rol in ("barras_apiladas", "mapa_calor"):
        datos = _datos(rol, _salida(llegada))
        # El gráfico enseña 12, la tabla exacta trae las 20.
        assert len(datos["puntos"]) == 12
        assert len(datos["tabla_exacta"]["filas"]) == 20
        combinaciones = datos["extras"]["combinaciones"]
        assert combinaciones["total"] == 20
        assert combinaciones["ensenadas"] == 12
        assert combinaciones["tabla_corte"] is False
        # Mayor/menor y empates sobre las 20 reales.
        assert combinaciones["mayor"] == {
            "valor": 4200.0,
            "nombres": [["Sevilla", "Dos Hermanas"],
                        ["Málaga", "Marbella"]]}
        assert combinaciones["menor"] == {
            "valor": 1000.0,
            "nombres": [["Granada", "Almuñécar"]]}
        assert "Se enseñan 12 de 20 combinaciones" in datos["resumen"]
        assert "la tabla exacta trae las 20" in datos["resumen"]
        # La conclusión del HTML dice lo mismo que la app.
        pieza = {"id": "p1", "titulo": "Cruce",
                 "cifra": {"moneda": "EUR"}}
        texto = _conclusion_grafico(pieza, datos)
        assert "Dos Hermanas" in texto and "Marbella" in texto
        assert "empatan como" in texto
        assert "empatan como es" not in texto
        assert "Almuñécar" in texto and "1.000 €" in texto
        assert "en 20 combinaciones" in texto
        assert "el gráfico enseña 12 de 20 combinaciones" in texto
        assert "Córdoba · Córdoba" not in texto.split("menor")[0] \
            or "Almuñécar" in texto
    # La conclusión del cliente usa los extremos reales.
    assert "extras.combinaciones" in JS
    assert "notaTablaExacta" in JS


def test_procedencia_tarde_consistente_sin_al_dia_falso():
    llegada = datetime.now(UTC) - timedelta(days=9)
    for rol in ("barras_apiladas", "mapa_calor", "alertas"):
        datos = _datos(rol, _salida(llegada))
        procedencia = datos["extras"]["procedencia"]
        assert "fuente tarde" in procedencia
        assert "al día" not in procedencia
        assert "llega tarde: esperabas datos nuevos cada día" \
            in procedencia
    # La pieza de alertas no dice «salida al día» con tarde.
    datos = _datos("alertas", _salida(llegada))
    assert "llega tarde" in datos["detalle"]
    assert "al día" not in datos["detalle"]
    # Sin tarde, la procedencia sigue diciendo su verdad.
    datos = _datos("barras_apiladas",
                   _salida(datetime.now(UTC), cadencia=30))
    assert "fuente tarde" not in datos["extras"]["procedencia"]
    # La clave de caché compartida lleva lo volátil de
    # frescura: vencer la cadencia invalida la procedencia.
    assert "frescura_clave" in APLICACION
    compartido = APLICACION.split(
        "def _calcular_pieza_compartido", 1)[1][:4000]
    assert "_tarde_clave" in compartido
    assert "frescura_clave," in compartido


def test_declaracion_verdadera_011218():
    assert "Declaración de la versión 0.11.227" in HTML
    # Corrección 7: inventario entero y dispersión real, sin
    # afirmar corregido hasta la re-QA ciega posterior.
    assert "Cancelar la exportación" in HTML
    assert "sin darlos por cerrados" in HTML
    assert "no se" in HTML and "afirma corregido" in HTML
    assert "Revisión independiente posterior" in HTML
    assert "todavía no se ha" in HTML
    assert "2.4.7 y 2.4.11" in HTML
    # NVDA, simulación y resto como huecos; no se firma AA.
    assert "NVDA en Windows" in HTML
    assert "Simulación de personas" in HTML
    assert "Mari Conchi" in HTML
    assert "paso del tiempo simulado declarado" in HTML
    assert "Resto de la aplicación fuera del alcance" in HTML
    assert "no se firma el AA completo" in HTML
