"""Corrección 2 F8 G2 tras re-QA ciega 0.11.203 (12 cumple,
4 parcial: P1/P3/P9/P15): la marca «Actualizando…» no tapa el
título en primera pintura, umbral anti-parpadeo de 400 ms también
para el esqueleto dentro de la tarjeta, aviso de 30 s en el hueco
de cada pieza en primera pintura con quitar la pieza (muestra con
destino G3 declarado, sin fingirla) y texto final en capturas para
el visto de Angel, pendiente declarado. Sin Programar, sin
declarar límites (G3) y sin declarar 0/0/0.
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from f8_siembra_medicion import sembrar_proyecto

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f8g2c2.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp_path / "datos")
    pid = sembrar_proyecto(servicio, 1_000)
    yield servicio, pid
    servicio.detener_programador()
    repo.cerrar()


def test_p1_marca_no_tapa_titulo_en_primera_pintura():
    # htmlPieza ya la suprimía; el bucle de marcado de
    # recalcularAfectadas la añadía igual sobre la pieza
    # calculando y tapaba título y «De dónde sale».
    bloque = JS.split("async function recalcularAfectadas")[1].split(
        "const filasRecalculo")[0]
    assert "piezaMarca.datos.calculando" in bloque
    assert 'querySelectorAll(".marca-actualizando")' in bloque
    # La marca sigue existiendo para el recálculo (P5): se crea
    # solo en la rama de pieza no calculando.
    assert 'marca.textContent = "Actualizando…"' in bloque
    assert "aria-busy" in bloque
    # Sin marca, la cabecera no se estrecha ni trunca el título.
    assert (".pieza-dashboard.actualizando:has(.marca-actualizando) "
            ".pieza-cabecera{padding-right:8.5rem}") in HTML
    assert (".pieza-dashboard.actualizando .pieza-cabecera"
            "{padding-right") not in HTML


def test_p3_umbral_400ms_tambien_en_la_tarjeta():
    assert "const UMBRAL_ESQUELETO_MS = 400;" in JS
    # El umbral arranca con la carga, no con el armazón.
    bloque = HTML.split("async function cargarInformesReal")[1].split(
        "function tablaInformeHtml")[0]
    assert "PanelDashboard.iniciarUmbralEsqueleto()" in bloque
    assert bloque.index("iniciarUmbralEsqueleto") < bloque.index(
        "dashboard?sin_cifras=1")
    # Antes del umbral: hueco reservado sin forma ni texto.
    contenido = JS.split("function contenidoPropia")[1].split(
        "function htmlPieza")[0]
    assert "Date.now() < PD.umbralEsqueletoHasta" in contenido
    assert "pieza-calculando-espera" in contenido
    espera = contenido.split("pieza-calculando-espera")[0].split(
        "umbralEsqueletoHasta")[1]
    assert "formaEsqueletoHtml" not in espera
    assert "Calculando" not in espera
    # Al cumplirse, la que siga calculando enseña forma y texto;
    # token anti-carga-vieja (P14).
    umbral = JS.split("function iniciarUmbralEsqueleto")[1].split(
        "function cargarPiezasCalculando")[0]
    assert "umbralEsqueletoSeq" in umbral
    assert "pieza.datos.calculando" in umbral
    assert "repintarPieza(pieza)" in umbral
    # El error rápido sigue sin umbral (P10): su rama no mira el
    # reloj del esqueleto.
    error = contenido.split("datos.error_calculo")[1].split(
        "datos.aviso")[0]
    assert "umbralEsqueleto" not in error


def test_p9_aviso_30s_en_hueco_primera_pintura_con_quitar():
    # El aviso de panel solo si el armazón aún no ha llegado; con
    # piezas pintadas manda el aviso en el hueco de cada pieza.
    panel = JS.split("function marcarEsperaLarga")[1].split(
        "function pintarErrorEspera")[0]
    assert 'zona.querySelector("[data-pieza]")' in panel
    # En el hueco: seguir, reintentar y quitar, también cuando la
    # pieza aún no tiene cifra anterior (primera pintura).
    hueco = JS.split("function avisoEsperaPieza")[1].split(
        "function aplicarInteraccion")[0]
    assert "eraCalculando" in hueco
    assert "aún no hay cifra anterior" in hueco
    for salida in ("Seguir esperando", "Reintentar",
                   "Quitar la pieza", "quitarPieza(id)"):
        assert salida in hueco
    # Muestra real desde G3 (0.11.205): cálculo con muestra
    # declarada en el aviso, ya no destino pendiente.
    # Las salidas caben en la tarjeta: el aviso ocupa el hueco
    # y el esqueleto se retira en primera pintura.
    assert ".pieza-cuerpo:has(>.aviso-hueco) .pieza-calculando" in HTML
    assert ":has(>.pieza-calculando):has(>.aviso-hueco) .aviso-hueco" in HTML
    assert "position:absolute;inset:.35rem" in HTML
    assert "data-aviso-muestra" in hueco
    assert 'elegirSalidaLimite("muestra", "espera")' in hueco


def test_p15_texto_final_exacto_y_version(entorno):
    # Texto final exacto que enseñan las capturas para el visto
    # de Angel (pendiente declarado en el informe, no fabricado).
    # Corrección 5 G3 p.9: «el resto ya está listo» solo cuando
    # es verdad (textoRestoPanel); si quedan piezas calculando,
    # «Cada pieza aparecerá en su hueco…».
    assert "textoRestoPanel(pieza.id)" in JS
    assert "Cada pieza aparecerá en su hueco en cuanto esté " \
        "calculada." in JS
    assert "Está tardando más de lo normal." in JS
    servicio, pid = entorno
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.get(
        f"/api/proyectos/{pid}/dashboard?sin_cifras=1")
    assert respuesta.status_code == 200, respuesta.text
    piezas = respuesta.json()["paneles"][0]["definicion"]["piezas"]
    assert any((p.get("datos") or {}).get("calculando")
               for p in piezas)
    assert __version__ == "0.11.205"
    assert "dashboard.js?v=0.11.205" in HTML
