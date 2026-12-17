"""Sistema visual y cabecera (0.10.44).

Dirección B «Mesa de trabajo clara» como sistema transversal, sin
rehacer pantallas: tokens azul noche #0f2233 + cian, fondo claro
cálido, tarjetas de radio amplio, tema oscuro con la misma
legibilidad (contraste calculado sobre las variables), confianza y
guardado visibles en cabecera con hora real solo si la app la conoce,
deshacer visible donde ya existía, objetivos de al menos 44 px, foco
de teclado siempre visible, estados con palabras, ámbar «En espera»
para R, respeto a reducir movimiento, sin scroll horizontal de página
y jerga traducida («tu conjunto de pasos», «copia fija de hoy»).
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src" / "etlmaster" / "interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src" / "etlmaster" / "activos" / "dashboard.js").read_text(encoding="utf-8")


def _bloque_variables(selector: str) -> dict[str, str]:
    inicio = INTERFAZ.index(selector)
    bloque = INTERFAZ[inicio : INTERFAZ.index("}", inicio)]
    return dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})", bloque))


def _luminancia(hexadecimal: str) -> float:
    canales = [int(hexadecimal[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lineales = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * lineales[0] + 0.7152 * lineales[1] + 0.0722 * lineales[2]


def _contraste(a: str, b: str) -> float:
    mayor, menor = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (mayor + 0.05) / (menor + 0.05)


def test_tokens_sistema_unico() -> None:
    assert "--azul-noche:#0f2233" in INTERFAZ
    assert "--cian:#0891b2" in INTERFAZ
    assert "--objetivo:44px" in INTERFAZ
    assert "--radio-tarjeta:16px" in INTERFAZ
    claro = _bloque_variables(":root{")
    assert claro["--consola"] == "#0f2233"  # cabecera azul noche
    assert claro["--fondo"] == "#f7f5f0"  # fondo claro cálido
    # La franja también es azul noche, no una banda clara suelta.
    assert "background:var(--azul-noche)" in INTERFAZ  # franja azul noche


def test_contraste_texto_secundario_y_chips_claro_y_oscuro() -> None:
    claro = _bloque_variables(":root{")
    oscuro = _bloque_variables(':root[data-tema="oscuro"],')
    pares = [
        ("--tinta-suave", "--fondo"),
        ("--tinta-suave", "--superficie"),
        ("--chip-texto", "--chip-fondo"),
        ("--aviso-texto", "--aviso-fondo"),
        ("--error", "--error-fondo"),
        ("--ok", "--ok-fondo"),
        ("--boton-texto", "--boton-fondo"),
        ("--desactivado-texto", "--desactivado-fondo"),
    ]
    for variables in (claro, oscuro):
        for texto, fondo in pares:
            assert _contraste(variables[texto], variables[fondo]) >= 4.5, (
                texto,
                fondo,
            )
    # Sobre el azul noche de cabecera/franja también se lee.
    assert _contraste(claro["--consola-suave"], "#0f2233") >= 4.5
    assert _contraste(claro["--logo-acento"], "#0f2233") >= 4.5
    assert _contraste("#86efac", "#0f2233") >= 4.5  # «Guardado…» en franja
    assert _contraste("#fcd34d", "#0f2233") >= 4.5  # avisos en franja


def test_cabecera_confianza_y_guardado() -> None:
    assert 'id="confianza-guardado"' in INTERFAZ
    assert "Guardado en tu equipo ✓" in INTERFAZ
    assert "puedes cerrar y seguir mañana ✓" in INTERFAZ
    assert "Tus datos no salen de este equipo" in INTERFAZ
    # Hora real solo si la app la conoce: el texto con hora cuelga de
    # estado.guardadoEn, que se fija al guardar flujo, banco o el
    # cierre de Informes (0.10.49, «Guardar y cerrar»).
    assert "const textoGuardado = estado.guardadoEn" in INTERFAZ
    assert INTERFAZ.count("estado.guardadoEn = new Date()") == 3
    # Sin segundos inventados ni hora cuando no se conoce.
    assert 'second: "2-digit"' not in INTERFAZ


def test_deshacer_visible_donde_ya_existia() -> None:
    # Único deshacer de historial: Trabajo, en barra pegajosa visible.
    assert 'id="boton-deshacer"' in INTERFAZ
    assert ".barra-ejecucion{" in INTERFAZ
    assert "position:sticky" in INTERFAZ.split(".barra-ejecucion{")[1][:200]
    # Y el del aviso de filas que no encajan sigue en su aviso.
    assert 'id="aviso-no-encajan-deshacer"' in INTERFAZ


def test_objetivos_44px_foco_y_movimiento() -> None:
    assert "min-height:40px" not in INTERFAZ
    assert "button{font:inherit;cursor:pointer;min-height:44px}" in INTERFAZ
    assert ".flecha-etapa{position:fixed" in INTERFAZ
    assert "width:44px;height:68px" in INTERFAZ  # flechas laterales ‹ ›
    # 0.10.50: en móvil se ocultan; en escritorio miden 44x68.
    assert "width:44px;height:68px" in INTERFAZ
    assert "#banco-zoom-menos,#banco-zoom-mas{min-width:44px" in INTERFAZ
    assert ".chip-grupo{display:inline-flex;align-items:center;gap:.45rem;height:44px" in INTERFAZ
    # Conector del banco: área táctil de 44 sin mover el centro del lado.
    assert ".banco-puerto::after" in INTERFAZ and "inset:-8px" in INTERFAZ
    assert ":focus-visible{outline:3px solid var(--foco)" in INTERFAZ
    assert ".barra :focus-visible" in INTERFAZ
    assert "@media (prefers-reduced-motion:reduce)" in INTERFAZ
    # Zoom 200%: sin scroll horizontal de página (tablas y lienzos
    # conservan su propio desplazamiento interno).
    assert "html,body{overflow-x:clip}" in INTERFAZ
    assert ".tabla-envoltura{overflow:auto" in INTERFAZ


def test_estados_con_palabras_y_r_en_espera_ambar() -> None:
    assert ".estado-espera{background:var(--aviso-fondo)" in INTERFAZ
    assert "En espera: falta R." in INTERFAZ
    # 0.10.50: frase cerrada de Ajustes y ayuda.
    assert "El resto funciona perfecto sin él" in INTERFAZ
    # El estado nunca va solo en color: etiquetas de texto en piezas.
    assert "pieza.estado.etiqueta" in INTERFAZ


def test_jerga_transversal_traducida() -> None:
    assert "Tus conjuntos de pasos (componentes)" in INTERFAZ
    assert "Guardar como tu conjunto de pasos" in INTERFAZ
    assert "Exportar copia fija de hoy (copia congelada):" in DASHBOARD_JS
    assert "Copia fija de hoy a base de datos" in INTERFAZ
    assert "Guardar copia fija de hoy" in INTERFAZ
    # Sin jerga suelta de cara a la usuaria en la interfaz.
    for texto in (
        "Tus componentes",
        "Guardar como componente",
        "Copia congelada a base de datos",
        "Guardar foto congelada",
        "Copias congeladas",
    ):
        assert texto not in INTERFAZ, texto
    # La API y el dominio interno no se renombran.
    assert '"/componentes"' in INTERFAZ


def test_version_01044() -> None:
    # La versión vigente la fija la última entrega (0.10.52).
    assert 'version = "0.11.115"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.115"' in (RAIZ / "src" / "etlmaster" / "__init__.py").read_text(
        encoding="utf-8"
    )
