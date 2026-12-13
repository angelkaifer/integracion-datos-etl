"""Pantalla 5 · Informes/dashboard: presentación y cierre (0.10.49).

«Listo para enseñar»: tarjetas limpias con la edición solo tras
«Editar», chip «Añadido por ti», fecha y procedencia en llano,
resumen textual junto a la tabla exacta, comparación con el mes
anterior solo contra la copia fija real de ese mes, modo
presentación sin controles de edición, imprimir o guardar foto y
«Descargar para enseñar (PDF)» con título, fecha y procedencia, y
cierre con logro y un solo siguiente paso con cifras reales.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.dominio import CopiaInforme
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
# Online media 38 (40, 36); Tienda media 31 (30, 32). Calculado a mano.
CSV_CANAL = b"canal,importe\nOnline,40\nOnline,36\nTienda,30\nTienda,32\n"


@pytest.fixture
def servicio(tmp_path: Path):
    """Servicio con SQLite temporal y motor R ausente.

    Args:
        tmp_path: carpeta temporal de pytest.

    Yields:
        Servicio listo para informes sin R.
    """
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'prueba.db'}")
    yield Servicio(repo, reloj=lambda: AHORA, motor_r=MotorRSinR())
    repo.cerrar()


def _informe_media(servicio: Servicio) -> tuple[str, dict]:
    """Proyecto con salida de 4 filas e informe de media por canal.

    Args:
        servicio: servicio de prueba.

    Returns:
        Tupla (id de proyecto, detalle del informe creado).
    """
    proyecto_id, salida_id = _proyecto_con_salida(servicio, CSV_CANAL)
    informe = servicio.crear_informe(
        proyecto_id, "Ventas por canal", salida_id, ["canal"], "media", "importe"
    )
    return proyecto_id, informe


def test_escaparate_listo_para_ensenar_y_edicion_tras_editar():
    """Tarjetas limpias: edición solo tras «Editar», sin controles antes."""
    assert "5 · Informes y dashboard" in INTERFAZ
    assert "<h1>Listo para enseñar</h1>" in INTERFAZ
    assert "El dashboard solo recibe lo que tú envías" in INTERFAZ
    assert "Añadido por ti" in INTERFAZ
    # La zona de edición nace oculta y se abre con el botón Editar.
    assert 'class="zona-edicion-informe" id="' in INTERFAZ
    assert "hidden>' +" in INTERFAZ or "hidden>" in INTERFAZ
    assert "data-editar-tarjeta" in INTERFAZ
    assert 'aria-expanded="false"' in INTERFAZ
    # Título editable, quitar y demás formatos viven dentro de Editar.
    zona = INTERFAZ.split('class="zona-edicion-informe"', 1)[1]
    assert "tituloPieza +" in zona
    assert "Guardar título" in INTERFAZ.split("const tituloPieza", 1)[1]
    assert "Quitar del dashboard" in zona
    assert "Exportar copia fija de hoy (copia congelada):" in zona
    # Orden pedido (0.10.54, punto 14): Resumen general, Tus
    # informes y el cierre por último.
    seccion = INTERFAZ.split('id="etapa-informes"', 1)[1]
    assert seccion.index('id="elementos-dashboard"') < seccion.index('id="lista-informes"')
    assert seccion.index('id="lista-informes"') < seccion.index('id="cierre-informes"')
    # El formulario de editar guardados también espera a su gesto.
    assert 'id="tarjeta-formulario-informe" hidden' in INTERFAZ


def test_resumen_textual_reconciliado_y_procedencia_en_llano(servicio: Servicio):
    """«Online 38 · Tienda 31» son las cifras de la tabla exacta."""
    proyecto_id, informe = _informe_media(servicio)
    assert informe["resumen_texto"] == "Online 38 · Tienda 31"
    filas = {fila["canal"]: fila["media de importe"] for fila in informe["tabla"]["filas"]}
    assert filas == {"Online": 38, "Tienda": 31}
    # Procedencia en llano: salida comprensible y proyecto, sin guiones.
    assert "ventas limpias" in informe["procedencia_texto"]
    assert "Ventas" in informe["procedencia_texto"]
    assert "_" not in informe["procedencia_texto"]
    # Sin copia del mes anterior no hay variación inventada.
    assert informe["comparacion_mes_anterior"] is None
    dashboard = servicio.dashboard(proyecto_id)
    assert dashboard["cierre"]["filas_preparadas"] == 4
    assert dashboard["cierre"]["informes_listos"] == 1
    assert dashboard["cierre"]["mes_siguiente"] == "enero"
    assert dashboard["cierre"]["aviso_mensual_disponible"] is False


def test_comparar_mes_anterior_solo_con_copia_real(servicio: Servicio):
    """Con copia fija de noviembre, variación concretando la cifra."""
    proyecto_id, informe = _informe_media(servicio)
    servicio.repo.guardar_copia(
        CopiaInforme(
            id="copia-noviembre",
            informe_id=informe["id"],
            fecha=datetime(2026, 11, 15, 10, 0, tzinfo=UTC),
            destino="archivo PDF",
            formato="pdf",
            proyecto_id=proyecto_id,
            informe_nombre=informe["nombre"],
        ),
        [
            {"canal": "Online", "media de importe": 35.85},
            {"canal": "Tienda", "media de importe": 31},
        ],
    )
    detalle = servicio.dashboard(proyecto_id)["informes"][0]
    comparacion = detalle["comparacion_mes_anterior"]
    assert comparacion["comparable"] is True
    # 38 frente a 35,85 es +6 % de la media de importe de Online.
    assert "noviembre de 2026" in comparacion["texto"]
    assert "media de «importe» de Online pasa de 35,85 a 38 (+6 %)" in comparacion["texto"]
    assert "de Tienda pasa de 31 a 31 (0 %)" in comparacion["texto"]


def test_comparar_sin_columnas_comparables_no_inventa(servicio: Servicio):
    """Copia de noviembre con otras columnas: se dice, sin porcentaje."""
    proyecto_id, informe = _informe_media(servicio)
    servicio.repo.guardar_copia(
        CopiaInforme(
            id="copia-otra",
            informe_id=informe["id"],
            fecha=datetime(2026, 11, 15, 10, 0, tzinfo=UTC),
            destino="archivo CSV",
            formato="csv",
            proyecto_id=proyecto_id,
            informe_nombre=informe["nombre"],
        ),
        [{"zona": "norte", "total": 10}],
    )
    comparacion = servicio.dashboard(proyecto_id)["informes"][0]["comparacion_mes_anterior"]
    assert comparacion["comparable"] is False
    assert "no se puede comparar" in comparacion["texto"]
    assert (
        "%" not in comparacion["texto"].split("No se inventa")[0].replace("noviembre de 2026", "")
        or "ninguna variación" in comparacion["texto"]
    )


def test_presentacion_imprimir_y_pdf_para_ensenar(servicio: Servicio):
    """Presentación sin edición, imprimir limpio y PDF con procedencia."""
    assert 'id="modo-presentacion-informes"' in INTERFAZ
    assert "Modo presentación" in INTERFAZ
    assert "Salir de presentación" in INTERFAZ
    assert "#etapa-informes.presentacion .zona-edicion-informe" in INTERFAZ
    assert "#etapa-informes.presentacion .acciones-tarjeta-informe" in INTERFAZ
    assert "Imprimir o guardar foto" in INTERFAZ
    assert "window.print()" in INTERFAZ
    assert "#cabecera-impresion-informes{display:block!important" in INTERFAZ
    assert "Descargar para enseñar (PDF)" in INTERFAZ
    assert "data-descargar-pdf" in INTERFAZ
    proyecto_id, informe = _informe_media(servicio)
    contenido, nombre, mime = servicio.exportar_copia_informe(proyecto_id, informe["id"], "pdf")
    assert contenido.startswith(b"%PDF-")
    assert mime == "application/pdf"
    texto = contenido.decode("latin-1", errors="ignore")
    assert "Ventas por canal" in texto
    assert "ventas limpias" in texto
    assert "ventas_limpias" not in texto
    assert "Fecha de esta copia fija de hoy" in texto
    # La copia congelada queda registrada y la tarjeta sigue dinámica.
    detalle = servicio.dashboard(proyecto_id)["informes"][0]
    assert len(detalle["copias"]) == 1
    assert detalle["estado_datos"]["codigo"] == "actual"


def test_cierre_con_logro_guardado_real_y_sin_aviso_prometido(servicio: Servicio):
    """Textos de Marketing, un siguiente paso y guardado registrado."""
    for texto in (
        "<strong>Ya está.</strong> Hoy: ",
        "filas preparadas y ",
        "Nada se ha perdido por el camino: lo apartado ",
        "sigue visible cuando quieras mirarlo.",
        "Repetir con el archivo de ",
        "Guardar y cerrar",
        "no hay avisos automáticos cada mes",
        "<strong>Casi está.</strong>",
        "solo queda ",
        "en espera la pieza que necesita R",
    ):
        assert texto in INTERFAZ
    # Sin confeti, rachas ni presión.
    assert "confeti" not in INTERFAZ.lower().replace("sin confeti", "")
    assert "racha" not in INTERFAZ.lower().replace("sin rachas ni presión", "")
    proyecto_id, _informe = _informe_media(servicio)
    resultado = servicio.guardar_cierre(proyecto_id)
    assert resultado["mes_siguiente"] == "enero"
    assert "Guardado en tu equipo a las" in resultado["mensaje"]
    assert "puedes cerrar y seguir mañana" in resultado["mensaje"]
    actividad = servicio.repo.listar_actividad(proyecto_id, limite=5)
    assert any("Cierre guardado desde Informes" in h["texto"] for h in actividad)


def test_pieza_r_en_espera_casi_esta_y_dashboard_sin_r(servicio: Servicio):
    """Comparar sin R enviado: cierre «Casi está» y tarjeta enseñable."""
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    servicio.guardar_banco(proyecto_id, piezas, cables)
    servicio.ejecutar_banco(proyecto_id)
    servicio.enviar_pieza_dashboard(proyecto_id, "cmp1", "Comparación")
    dashboard = servicio.dashboard(proyecto_id)
    assert dashboard["cierre"]["pieza_r_en_espera"] is True
    tarjeta = dashboard["informes"][0]
    assert tarjeta["sin_contraste_r"] is True
    assert "pieza" in tarjeta["procedencia_texto"]
    assert "Ventas" in tarjeta["procedencia_texto"]
    # Sin intervalo ni valor p inventado; el resto funciona sin R.
    assert "p_valor" not in (tarjeta["cifra"] or {})


def test_grafico_paleta_trama_valores_y_tabla_exacta():
    """Paleta distinguible sin depender solo del color, con valores."""
    for serie in range(6):
        assert f"--serie-{serie}:" in INTERFAZ
        assert f".barra-informe.serie-{serie}" in INTERFAZ
    assert "repeating-linear-gradient" in INTERFAZ
    assert "serie-' + (indice % 6)" in INTERFAZ
    assert "resumen-textual" in INTERFAZ
    assert "Tabla exacta del informe" in INTERFAZ
    assert "valor-barra" in INTERFAZ


def test_version_01049():
    """Versión en pyproject, paquete, CHANGELOG y README."""
    raiz = Path(__file__).resolve().parent.parent
    assert 'version = "0.10.67"' in (raiz / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.67"' in (raiz / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## [0.10.49]" in (raiz / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## Estado (0.10.67)" in (raiz / "README.md").read_text(encoding="utf-8")
