"""Nocturna ciclo 11: cabecera compacta en móvil estrecho (0.10.84).

Diagonal gestoría/distribuidora/constructora/municipal/fincas y
accesibilidad: sin botones sin nombre ni campos sin etiqueta en las
seis etapas, sin desborde horizontal a 320 px fuera de los lienzos.
Pero a 320 px la cabecera se apilaba en vertical y ocupaba toda la
primera pantalla. Ahora las etapas van en una fila desplazable de
lado con objetivos de 44 px y «Sin avisos» fijo a la izquierda.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_cabecera_movil_estrecho():
    """Regla de 560 px: fila de etapas desplazable y avisos visibles."""
    assert "@media (max-width:560px)" in INTERFAZ
    assert "nav.etapas{flex:1 1 100%;flex-wrap:nowrap;overflow-x:auto;" in INTERFAZ
    assert "nav.etapas button{white-space:nowrap;padding:.45rem .7rem;min-height:44px}" in INTERFAZ
    assert "order:-1" in INTERFAZ
    assert "position:sticky;left:0" in INTERFAZ


def test_version_01084():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.84"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.84"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.84)" in (RAIZ / "README.md").read_text(encoding="utf-8")
