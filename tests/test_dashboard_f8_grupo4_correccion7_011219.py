"""Corrección 7 F8 Grupo 4 tras re-QA ciega entera 0.11.218
(13 cumple / 7 parcial / 0 defecto; NVDA/Windows aparte).

Fija las correcciones de los parciales 3, 5, 6, 11, 18, 19 y 20
sin romper los 13 cumple. El recorrido en app real va en el
informe de corrección 7 y la re-QA ciega entera posterior es
separada (sin declarar 0/0/0).
"""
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


def _salida_dispersion():
    # Como la siembra QA: 2.000 filas, unidades 1..5 con sumas
    # reales 1.400/1.800/2.200/2.600/3.000 € y medias de mitad
    # reales 4,3 / 6,7 €.
    filas = []
    for x, media in [(1, 3.5), (2, 4.5), (3, 5.5), (4, 6.5),
                     (5, 7.5)]:
        for i in range(400):
            filas.append({"unidades": x,
                          "importe": media + ((i % 5) - 2)})
    return {
        "id": "s1", "nombre": "resultado",
        "columnas": [{"nombre": "unidades", "tipo": "numero"},
                     {"nombre": "importe", "tipo": "numero"}],
        "filas": filas, "num_filas": len(filas), "completo": True,
        "estado_datos": {"codigo": "actual",
                         "etiqueta": "✓ Ejecutado y al día"},
        "fuentes_alimentadoras": [],
    }


def _datos(rol, salida, **receta_extra):
    receta = {"rol": rol, "salida_id": "s1", **receta_extra}
    pieza = {"id": "p1", "titulo": "Pieza", "posicion": {},
             "opciones": {"arranque": receta}}
    return calcular_pieza_arranque(
        pieza, salida, perfilar_salida(salida), "todo")


def test_version_011219():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML


def test_dispersion_cifras_reales_del_recorte():
    salida = _salida_dispersion()
    datos = _datos("dispersion", salida, columna="unidades",
                   medida="importe")
    real = datos["extras"]["dispersion"]
    assert real["filas"] == 2000
    assert real["ensenados"] == 1000
    assert real["muestra"] is True
    assert real["media_baja"] == 4.3
    assert real["media_alta"] == 6.7
    assert real["relacion"] == "mayor"
    # La suma por x es la que da cruzar (1.400 €), no la de la
    # muestra enseñada (681 € en la QA).
    assert [p["suma"] for p in real["por_x"]] == [
        1400.0, 1800.0, 2200.0, 2600.0, 3000.0]
    assert "muestra repartida de 1.000 de 2.000 filas" \
        in datos["resumen"]
    assert "miran las 2.000 filas enteras del recorte" \
        in datos["resumen"]
    procedencia = datos["extras"]["procedencia"]
    assert "un punto por fila de la muestra repartida" \
        in procedencia
    assert "Se enseñan 1.000 puntos de muestra repartida" \
        in procedencia
    # HTML congelado: mismas medias reales que la app.
    texto = _conclusion_grafico(
        {"titulo": "Dispersión", "cifra": {"moneda": "EUR"}},
        datos)
    assert texto.startswith(
        "1.000 puntos de muestra repartida de 2.000 filas")
    assert "media 6,7 € frente a 4,3 €" in texto
    # La opción de teclado usa la suma real por x.
    assert "datos.extras.dispersion.por_x" in JS
    assert "opcionX.y = Number(realX.suma)" in JS
    # Conclusión de la app desde extras reales, espejo del HTML.
    assert "extras.dispersion" in JS
    assert "de muestra repartida de " in JS
    # Nota de tabla exacta declara la muestra.
    assert "muestra repartida de " in JS
    assert "dispersion.muestra" in JS


def test_parentetico_corte_siempre_verdadero():
    # provincia (4) × cliente (100): enseña 4×12, no «20
    # categorías».
    filas = [{"provincia": p, "cliente": f"c{c}", "importe": 10}
             for p in ("Sevilla", "Málaga", "Córdoba", "Granada")
             for c in range(100)]
    salida = {
        "id": "s1", "nombre": "resultado",
        "columnas": [{"nombre": "provincia", "tipo": "texto"},
                     {"nombre": "cliente", "tipo": "texto"},
                     {"nombre": "importe", "tipo": "numero"}],
        "filas": filas, "num_filas": len(filas), "completo": True,
        "estado_datos": {"codigo": "actual",
                         "etiqueta": "✓ Ejecutado y al día"},
        "fuentes_alimentadoras": [],
    }
    for rol in ("barras_apiladas", "mapa_calor"):
        datos = _datos(rol, salida, columna="provincia",
                       columna2="cliente", medida="importe")
        assert "las 4 categorías de «provincia» y 12 series de " \
            "«cliente» que más pesan, de 4 y 100 en total" \
            in datos["resumen"]
        assert "las 20 categorías" not in datos["resumen"]


def test_inventario_dialogos_flotantes_con_trampa():
    # Manejador común con prioridad por capas en el Dashboard.
    comun = JS.split("inventario entero de", 1)[1][:4000]
    assert 'document.querySelector("dialog:modal")' in comun
    assert "vista-ampliada" in comun
    assert "dialogo-modificar-pieza" in comun
    assert "dashboard-procedencia-flotante" in comun
    assert "compararAbierta" in comun
    assert "guiaMinimizada" in comun
    assert "menuAbiertoId" in comun
    assert "filtrosAbiertos" in comun
    # Escape con modal encima no cierra capas de debajo y el
    # retorno de historial/catálogo es al abridor exacto.
    assert 'if (document.querySelector("dialog:modal")) return;' \
        in JS
    assert "dialogoAbierto._focoAbridor" in JS
    assert "abridorHistorial" in JS
    # Fuentes/procedencia nacen sin scroll heredado y la
    # envoltura trae «Cerrar» a viewport.
    assert JS.count("zonaFlotante.scrollTop = 0") == 2
    assert "enfocarVisible(ultimo)" in JS
    # Trampa genérica en interfaz para modales sin trampa
    # propia (plantillas y su confirmación incluidas).
    assert "DIALOGOS_CON_TRAMPA_PROPIA" in HTML
    assert '"dialogo-modificar-pieza"' in HTML
    generica = HTML.split("DIALOGOS_CON_TRAMPA_PROPIA", 1)[1][:3000]
    assert "dialog:modal" in generica
    assert "dialogo-confirmar-cierre-plantillas" not in generica


def test_detalle_vacio_y_mapa_sin_ver_falso():
    assert "Sin filas que coincidan con «" in JS
    assert "resumenNacimiento" in JS
    assert "desplegable.hidden = !totalCoincidencias" in JS
    assert "puedeVerMapa" in JS
    assert "«Filtrar» filtra y «Filas» baja a sus registros" in JS


def test_solape_avisarme_y_filas():
    # «Ver filas detrás» en flujo, sin flotar sobre la cabecera.
    regla = HTML.split("Corrección 7 F8 G4 p.11", 1)[1][:900]
    assert "float:none!important" in regla
    assert "min-height:32px" in regla
    assert "min-height:28px" in regla


def test_declaracion_verdadera_011219():
    assert "Declaración de la versión 0.11.227" in HTML
    assert "Cancelar la exportación" in HTML
    assert "sin darlos por cerrados" in HTML
    assert "afirma corregido" in HTML
    assert "Revisión independiente posterior" in HTML
    assert "todavía no se ha" in HTML
    assert "2.4.7 y 2.4.11" in HTML
    assert "2.5.8" in HTML
    # NVDA, simulaciones y resto como huecos; no se firma AA.
    assert "NVDA en Windows" in HTML
    assert "Simulación de personas" in HTML
    assert "Mari Conchi" in HTML
    assert "paso del tiempo simulado declarado" in HTML
    assert "Resto de la aplicación fuera del alcance" in HTML
    assert "no se firma el AA completo" in HTML
