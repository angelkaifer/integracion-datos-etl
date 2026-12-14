"""Pantalla 4 · Salida + banco en modo enfoque (0.10.48).

«Tus resultados limpios» con Exportar y «Ver esta salida» como
estaban; banco justo debajo en modo enfoque (panel plegable, paleta
que se recoge, letra A−/A+ global, lista de piezas con teclado,
cuentas reconciliadas y estados con palabras); R en espera en ámbar
con una frase y dos salidas, comparar sin R enviable sin contraste
ni p inventado; cierre sobrio al exportar con permiso explícito
antes de enviar fuera.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from test_banco_construccion_01042 import (
    MotorRSinR,
    _piezas_ventas,
    _proyecto_con_salida,
)

AHORA = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
INTERFAZ = (
    Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html"
).read_text(encoding="utf-8")


@pytest.fixture
def servicio(tmp_path: Path):
    """Servicio con SQLite temporal y motor R ausente.

    Args:
        tmp_path: carpeta temporal de pytest.

    Yields:
        Servicio listo para construir salidas y banco sin R.
    """
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'prueba.db'}")
    yield Servicio(repo, reloj=lambda: AHORA, motor_r=MotorRSinR())
    repo.cerrar()


def _banco_sin_r(servicio: Servicio) -> tuple[str, dict]:
    """Proyecto con salida ejecutada y banco ejecutado sin R.

    Args:
        servicio: servicio con motor R ausente.

    Returns:
        Tupla (id de proyecto, banco tras ejecutar todo).
    """
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    servicio.guardar_banco(proyecto_id, piezas, cables)
    return proyecto_id, servicio.ejecutar_banco(proyecto_id)


def test_salida_tus_resultados_limpios_como_estaban():
    """Pastilla 4, título, Exportar desplegable y «Ver datos» (0.10.61)."""
    assert "4 · Salida de datos + banco de construcción" in INTERFAZ
    assert "<h1>Tus resultados limpios</h1>" in INTERFAZ
    assert "Guárdalos donde quieras o construye informes" in INTERFAZ
    assert 'data-exportar-opcion="archivo"' in INTERFAZ
    assert 'data-exportar-opcion="foto"' in INTERFAZ
    assert 'data-exportar-opcion="bd"' in INTERFAZ
    assert "Ver datos" in INTERFAZ
    assert "Ver esta salida" not in INTERFAZ
    # Banco justo debajo de las salidas, nada mágico.
    assert INTERFAZ.index('id="lista-salidas"') < INTERFAZ.index('id="seccion-banco"')
    assert "Nada mágico: añades piezas, las conectas" in INTERFAZ


def test_banco_modo_enfoque_panel_paleta_letra_y_lista():
    """Enfoque por defecto, plegables, letra global y lista con teclado."""
    assert 'class="banco-zona enfoque" id="banco-zona"' in INTERFAZ
    assert 'id="banco-modo-enfoque"' in INTERFAZ
    assert 'id="banco-plegar-panel"' in INTERFAZ
    # 0.10.64: ambas zonas dicen «Recoger», fuera «Plegar».
    assert ">Recoger</button>" in INTERFAZ
    assert ">Plegar</button>" not in INTERFAZ
    assert 'id="banco-plegar-paleta"' in INTERFAZ
    # La paleta se recoge tras elegir pieza en modo enfoque.
    assert "if (estado.bancoEnfoque) recogerPaletaBanco(true);" in INTERFAZ
    # Letra A−/A+ reutiliza la global de 0.10.47.
    assert "data-letra-menos" in INTERFAZ and "data-letra-mas" in INTERFAZ
    assert 'localStorage.setItem("etlmaster-letra"' in INTERFAZ
    # Lista alternativa: seleccionar, editar, ejecutar y conectar.
    assert 'id="lista-pasos-banco"' in INTERFAZ
    for texto in (
        "Seleccionar y ver datos",
        "Editar pieza",
        "▶ Ejecutar hasta aquí",
        "Conectar desde aquí",
        "Conectar aquí",
        "Escape cancela",
    ):
        assert texto in INTERFAZ
    # Densidad cómoda y objetivos de 44 px en el enfoque.
    assert ".banco-zona.enfoque .banco-pieza-paleta{min-height:44px" in INTERFAZ
    assert ".banco-plegar{min-width:44px;min-height:44px" in INTERFAZ


def test_cuentas_reconciliadas_y_estados_con_palabras(servicio: Servicio):
    """Cifras reales entraron/usadas/ausentes/salieron y estados explicados."""
    proyecto_id, banco = _banco_sin_r(servicio)
    comparar = next(p for p in banco["piezas"] if p["id"] == "cmp1")
    # Ventas 2026: entran 5, usadas 4, ausente 1 (importe vacío), salen 2.
    assert comparar["filas_entrada"] == 5
    assert comparar["filas_usadas"] == 4
    assert comparar["ausentes"] == 1
    assert comparar["filas_salida"] == 2
    assert "Entraron " in INTERFAZ and "cuentasBancoTexto" in INTERFAZ
    for texto in (
        "Al día: calculado con los datos de ahora.",
        "Desactualizada: cambió algo",
        "Sin configurar: termina de elegir",
        "Error: impide seguir en esta pieza",
    ):
        assert texto in INTERFAZ
    inspeccion = servicio.inspeccionar_banco(proyecto_id, pieza_id="cmp1")
    assert inspeccion["filas_entrada"] == 5
    assert inspeccion["filas_usadas"] + inspeccion["ausentes"] == 5


def test_r_en_espera_ambar_una_frase_y_dos_salidas(servicio: Servicio):
    """Sin R: ámbar «En espera: falta R», sin chip rojo ni párrafo."""
    proyecto_id, banco = _banco_sin_r(servicio)
    comparar = next(p for p in banco["piezas"] if p["id"] == "cmp1")
    assert comparar["estado"]["espera_r"] is True
    assert comparar["estado"]["etiqueta"] == "En espera: falta R"
    # Una frase, no un párrafo dentro de la pieza.
    assert comparar["estado"]["motivo"].count(".") <= 1
    assert "En espera: falta R" in comparar["estado"]["motivo"]
    assert "perfecto sin R" in comparar["estado"]["motivo"]
    # Presentación ámbar, no roja; rojo solo si impide seguir.
    assert ".banco-estado.estado-en_espera_r{background:var(--aviso-fondo)" in INTERFAZ
    assert "claseEstadoBanco" in INTERFAZ
    for texto in ("Instalación automática de R", "Seguir sin esta pieza"):
        assert texto in INTERFAZ
    # El mensaje de ejecución no habla de error si solo espera a R.
    assert "una pieza espera a R" in banco["ejecucion"]["mensaje"]
    assert banco["ejecucion"]["errores"][0]["espera_r"] is True
    inspeccion = servicio.inspeccionar_banco(proyecto_id, pieza_id="cmp1")
    assert inspeccion["estado"]["etiqueta"] == "En espera: falta R"
    assert inspeccion["avisos"][0].count(".") <= 1


def test_comparar_sin_r_enviable_sin_contraste_ni_p(servicio: Servicio):
    """Enviar a dashboard como estaba: sin contraste, sin p inventado."""
    proyecto_id, banco = _banco_sin_r(servicio)
    comparar = next(p for p in banco["piezas"] if p["id"] == "cmp1")
    assert comparar["dashboard"]["apto"] is True
    assert comparar["dashboard"]["sin_contraste_r"] is True
    assert "Sin contraste: falta R" in INTERFAZ
    assert "sin intervalo ni valor p inventado" in INTERFAZ
    inspeccion = servicio.inspeccionar_banco(proyecto_id, pieza_id="cmp1")
    assert "p_valor" not in (inspeccion["cifra"] or {})
    respuesta = servicio.enviar_pieza_dashboard(proyecto_id, "cmp1", "Comparación")
    assert respuesta["mensaje"]
    # Sin redirección: aviso con botón opcional, como estaba.
    assert '"Ir a Informes"' in INTERFAZ


def test_cierre_sobrio_al_exportar_y_permiso_fuera():
    """Qué se generó, dónde está, siguiente paso; permiso antes de salir."""
    assert 'id="exito-exportar"' in INTERFAZ
    assert "Dejarlo listo para el mes que viene" in INTERFAZ
    assert "Repetir con archivo nuevo" in INTERFAZ
    assert "carpeta de descargas de tu navegador" in INTERFAZ
    assert "Permiso para enviar fuera" in INTERFAZ
    assert "No se ha enviado nada: tus datos siguen en este equipo." in INTERFAZ
    # Sin confeti ni promesa de ahorros.
    assert "confeti" not in INTERFAZ.lower().replace("sin confeti", "")


def test_jerga_tu_conjunto_y_errores_junto_al_campo():
    """«Tu conjunto de pasos» en el banco y errores en llano por campo."""
    assert "Tus conjuntos de pasos (componentes)" in INTERFAZ
    assert "Guardar como tu conjunto de pasos" in INTERFAZ
    assert "validarCamposBanco" in INTERFAZ
    assert 'error.className = "error-campo"' in INTERFAZ
    assert 'control.setAttribute("aria-invalid", "true")' in INTERFAZ
    assert "Elige la columna que separa los grupos." in INTERFAZ
    assert "Escribe el segundo grupo, distinto del primero." in INTERFAZ


def test_version_01048():
    """Versión en pyproject, paquete, CHANGELOG y README."""
    raiz = Path(__file__).resolve().parent.parent
    assert 'version = "0.10.76"' in (raiz / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.76"' in (raiz / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## [0.10.48]" in (raiz / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## Estado (0.10.76)" in (raiz / "README.md").read_text(encoding="utf-8")
