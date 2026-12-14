"""Nocturna ciclo 5: plantillas con palabras de integrador (0.10.84).

Simulación anual de servicios técnicos, administración de fincas,
integrador de datos, cadena multisede y analista: el integrador no
encontraba plantilla con sus palabras («integrador datos migración
clientes sistemas» dejaba la de consolidar empatada con agencia) y la
asesoría tampoco («asesoría fiscal nóminas clientes»). Se refuerzan
las palabras de consolidar y del resumen trimestral sin romper las
búsquedas que ya funcionaban (RRHH, transporte).
"""

from pathlib import Path

from etlmaster.plantillas import buscar_plantillas

RAIZ = Path(__file__).resolve().parents[1]


def _primera(texto):
    """Id de la plantilla mejor puntuada para esas palabras."""
    return buscar_plantillas(texto)[0]["plantilla"]["id"]


def test_integrador_encuentra_su_plantilla():
    """Las palabras del integrador llevan a consolidar, sin empate."""
    assert _primera("integrador datos migracion clientes sistemas") == (
        "consolidar-sedes-analista"
    )
    assert _primera("migracion erp sistemas datos") == "consolidar-sedes-analista"


def test_asesoria_encuentra_su_plantilla():
    """Las palabras de la asesoría llevan al resumen trimestral."""
    assert _primera("asesoria fiscal nominas clientes") == "resumen-trimestral-autonomo"
    assert _primera("gestoria nominas seguros sociales") == "resumen-trimestral-autonomo"


def test_busquedas_anteriores_no_se_rompen():
    """RRHH y transporte siguen encontrando la suya."""
    assert _primera("nominas turnos fichajes rrhh") == "horas-rrhh"
    assert _primera("camiones gasoil rutas") == "coste-rutas-transporte"
    assert _primera("vecinos que no pagan comunidad") == "cuotas-comunidades-fincas"
    assert _primera("hotel ocupacion reservas canal") == "ocupacion-alojamiento"


def test_version_01078():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.84"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.84"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.84)" in (RAIZ / "README.md").read_text(encoding="utf-8")
