"""Testeo 5, cierre (0.10.65): puntos 15 y 19.

15. Programar: el título del campo es «Hora» a secas; el subtexto de
    debajo explica que es la hora del sistema de este equipo con su
    zona detectada. La semántica de hora del sistema (0.10.62) no
    cambia.
19. Tema con cuatro opciones: Claro, Oscuro, Automático (de día
    claro y de noche oscuro: claro de 07:00 a 21:00 y oscuro de
    21:00 a 07:00, hora local del navegador, declarado en Ajustes,
    reevaluado al cargar y al cruzar la franja sin recargar) e Igual
    que el sistema (el antiguo Automático, prefers-color-scheme).
    Quien tuviera guardado «automatico» de antes pasa una sola vez a
    «sistema», sin que le cambie el aspecto de golpe.

Las funciones puras del tema viven en el script de cabecera (antes
del primer pintado, sin parpadeo) y se ejecutan aquí en Node con
horas inyectadas.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src" / "etlmaster" / "interfaz.html").read_text(encoding="utf-8")


def _funciones_tema() -> str:
    """El bloque puro del script de cabecera: constantes y funciones."""
    inicio = INTERFAZ.index("const TEMA_CLARO_DESDE")
    fin = INTERFAZ.index("\ntry {", inicio)
    return INTERFAZ[inicio:fin]


def _en_node(expresion: str):
    node = shutil.which("node")
    if node is None:
        pytest.skip("sin Node para ejecutar las funciones del tema")
    script = _funciones_tema() + "\nconsole.log(JSON.stringify(" + expresion + "));\n"
    resultado = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, timeout=30, check=False
    )
    assert resultado.returncode == 0, resultado.stderr
    return json.loads(resultado.stdout)


# --- Punto 15: título «Hora» ------------------------------------------


def test_programar_titulo_hora_a_secas_y_zona_en_el_subtexto():
    assert 'id="etiqueta-hora-programacion">Hora</label>' in INTERFAZ
    assert "Hora (hora del sistema)" not in INTERFAZ
    # El subtexto explica la hora del sistema con su zona detectada.
    assert 'id="ayuda-hora-programacion"' in INTERFAZ
    assert "Hora del\n            sistema de este equipo" in INTERFAZ
    # La zona que llega del servidor va al subtexto, no al título:
    # el JS ya no sobrescribe la etiqueta.
    assert '$("etiqueta-hora-programacion").textContent' not in INTERFAZ
    assert '$("ayuda-hora-programacion").textContent' in INTERFAZ
    assert "datos.etiqueta_hora" in INTERFAZ
    # La ayuda de Programar dice dónde se enseña la zona, sin duplicar.
    assert "la zona se enseña debajo de la hora" in INTERFAZ


# --- Punto 19: cuatro opciones ----------------------------------------


def test_tema_cuatro_opciones_en_cabecera_y_ajustes():
    for opcion, texto in (
        ("claro", "Claro"),
        ("oscuro", "Oscuro"),
        ("automatico", "Automático"),
        ("sistema", "Igual que el sistema"),
    ):
        assert f'<option value="{opcion}">{texto}</option>' in INTERFAZ
        assert f'data-tema-opcion="{opcion}"' in INTERFAZ
        assert f'aria-pressed="false">{texto}</button>' in INTERFAZ or (
            opcion == "claro" and 'aria-pressed="true">Claro</button>' in INTERFAZ
        )
    # Horas del automático declaradas en la propia interfaz.
    assert 'id="ayuda-tema-ajustes"' in INTERFAZ
    assert "Automático: claro de\n          07:00 a 21:00 y oscuro de 21:00 a 07:00" in INTERFAZ
    assert "hora local de este\n          navegador" in INTERFAZ
    assert "Igual que el sistema: sigue el tema claro u" in INTERFAZ
    # Cabecera y Ajustes sincronizados por aplicarTema, persistente.
    assert 'document.querySelectorAll("[data-tema-opcion]")' in INTERFAZ
    assert 'localStorage.setItem("etlmaster-tema", valido)' in INTERFAZ
    assert '["claro", "oscuro", "automatico", "sistema"]' in INTERFAZ


def test_tema_css_sistema_y_automatico_de_noche():
    # Igual que el sistema: oscuro solo si el equipo va en oscuro.
    assert "@media (prefers-color-scheme:dark)" in INTERFAZ
    assert ':root[data-tema="sistema"]{' in INTERFAZ
    # Automático de noche: mismas variables oscuras que Oscuro.
    assert ':root[data-tema="automatico"][data-tema-efectivo="oscuro"]{' in INTERFAZ
    # Imprimir siempre en claro, también de noche y con sistema oscuro.
    impresion = INTERFAZ.split("@media print{", 1)[1].split("{", 1)[0]
    assert ':root[data-tema="sistema"]' in impresion
    assert '[data-tema-efectivo="oscuro"]' in impresion
    # El aviso de equipo en oscuro sigue ahí para quien nunca eligió.
    assert 'id="aviso-tema"' in INTERFAZ
    assert "Tu equipo usa tema oscuro" in INTERFAZ


def test_automatico_franja_dia_y_noche_con_horas_inyectadas():
    horas = [0, 5, 6, 7, 8, 12, 20, 21, 22, 23]
    esperado = [
        "oscuro",
        "oscuro",
        "oscuro",
        "claro",
        "claro",
        "claro",
        "claro",
        "oscuro",
        "oscuro",
        "oscuro",
    ]
    assert _en_node(f"{horas}.map(temaAutomaticoPorHora)") == esperado
    assert _en_node("[TEMA_CLARO_DESDE, TEMA_OSCURO_DESDE]") == [7, 21]


def test_automatico_temporizador_hasta_el_siguiente_cambio():
    # Minutos hasta cruzar la franja, con la hora local inyectada.
    casos = (
        "[[6,30],[6,59],[7,0],[12,0],[20,59],[21,0],[23,30],[0,0]]"
        ".map(([h,m]) => milisegundosHastaCambioTemaAutomatico("
        "new Date(2026, 0, 15, h, m, 0)) / 60000)"
    )
    assert _en_node(casos) == [30, 1, 840, 540, 1, 600, 450, 420]
    # Y la interfaz lo programa sin recargar, también al volver a la
    # pestaña por si el equipo durmió entre medias.
    assert "temporizadorTemaAutomatico = setTimeout" in INTERFAZ
    assert "milisegundosHastaCambioTemaAutomatico(new Date())" in INTERFAZ
    assert 'document.addEventListener("visibilitychange"' in INTERFAZ
    # Igual que el sistema reacciona si el equipo cambia de tema.
    assert '.addEventListener("change"' in INTERFAZ


def test_migracion_automatico_antiguo_a_sistema_una_sola_vez():
    casos = (
        '[["automatico",false],["automatico",true],["claro",false],'
        '["oscuro",false],["sistema",false],[null,false]]'
        ".map(([g,m]) => migrarTemaGuardado(g, m))"
    )
    assert _en_node(casos) == [
        "sistema",
        "automatico",
        "claro",
        "oscuro",
        "sistema",
        None,
    ]
    # La migración corre en el script de cabecera, antes del primer
    # pintado, y deja marca para no repetirla: el aspecto no cambia
    # de golpe porque «sistema» es lo que «automatico» hacía antes.
    cabecera = INTERFAZ.split("</script>", 1)[0]
    assert 'localStorage.getItem("etlmaster-tema-migrado")' in cabecera
    assert 'localStorage.setItem("etlmaster-tema-migrado", "0.10.65")' in cabecera
    assert "migrarTemaGuardado(temaGuardado, temaYaMigrado)" in cabecera
    assert "temaAutomaticoPorHora(new Date().getHours())" in cabecera
    assert "dataset.temaEfectivo" in cabecera


# --- Cierre: versión y capturas 363-366 --------------------------------


def test_version_01065_en_todo():
    assert 'version = "0.10.87"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.87"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.87)" in (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "## [0.10.65]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")


def test_capturas_363_a_366_en_el_repo():
    # Las de la entrega anterior (0.10.64) entran ahora con su nombre.
    for nombre in (
        "363-banco-lienzo-completo-pieza-nueva-visible.png",
        "364-banco-laterales-recogidas-independientes.png",
        "365-banco-movil-390.png",
        "366-banco-oscuro.png",
    ):
        captura = RAIZ / "docs" / "capturas" / nombre
        assert captura.is_file() and captura.stat().st_size > 10_000, nombre
