"""Corrección G1.2 (0.11.237): parcial p3 y defecto p4 de la
re-QA 0.11.236.

p4: el secreto y la IP entraban en el registro por el nombre
libre de la programación cuando el cualificador llevaba
paréntesis, barra, coma, punto y coma, flecha, «&», comillas,
«nº» o una IP delante del separador, y tras «son las
siguientes:»; la IPv4 con ceros y la IPv6 con IPv4 incrustada
tampoco se tapaban enteras. Solución estructural: la línea y
el detalle de la pasada no repiten el nombre libre (genérico
más ``programacion_id``; el nombre y su historial quedan en
«6 · Programar»), también al guardar y al leer un hecho
antiguo, y la limpieza general tapa la IPv4 con ceros y la
IPv6 con IPv4 incrustada entera.

p3: sin panel guardado, el paso de foto del historial y la
línea de registro decían «periodo sigue abierto o ya estaba
guardada» / «foto comprobada», que no era verdad: ahora dicen
que no hay panel guardado y que no había foto que comprobar.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from tests.test_programacion_g11_ruta_vigilada import (
    _conectar,
    _ejecutar_ahora,
    _xlsx,
)
from tests.test_programacion_g12_verdad_tras_pasada import (
    MARZO,
    RENOVADO,
    _escenario,
    _hechos_pasada,
)

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.registro import (
    limpiar_detalle_registro,
    limpiar_texto_registro,
    payload_hecho_registro,
)

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
AHORA = datetime(2026, 4, 10, 10, 0, tzinfo=UTC)
SECRETO = "ABC123xyz"
NOMBRES_QA = [
    f"Pasada claves del router (oficina): {SECRETO} "
    "192.168.001.050 ::ffff:192.168.1.50",
    f"claves del router/oficina: {SECRETO}",
    f"claves del router, oficina: {SECRETO}",
    f"claves del router; {SECRETO}",
    f"claves del router -> {SECRETO}",
    f"claves del router & switch: {SECRETO}",
    f"claves del «router»: {SECRETO}",
    f"claves de la oficina nº 2: {SECRETO}",
    f"claves del servidor 192.168.1.50: {SECRETO}",
    f"claves del router son las siguientes: {SECRETO}",
]
FRAGMENTOS = [SECRETO, "192.168", ".168.1.50", "001.050", "::ffff"]


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g12c9.db")

    def notificador(titulo, mensaje):
        return {"intentada": True, "entregada": True, "motivo": ""}

    yield Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=notificador)
    repo.cerrar()


def _escenario_sin_panel(servicio, tmp_path):
    """Proyecto con ruta vigilada y sin panel guardado."""
    pid = servicio.crear_proyecto("Tienda sin panel")["id"]
    ruta = tmp_path / "carpeta" / "ventas.xlsx"
    ruta.parent.mkdir()
    ruta.write_bytes(_xlsx(MARZO))
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", ruta.read_bytes())
    _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    assert servicio.repo.listar_paneles_dashboard(pid) == []
    return pid, ruta


def test_version_011237():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_limpieza_general_ip_ceros_y_mapped_entera():
    for caso in (
            "192.168.001.050", "::ffff:192.168.1.50",
            "::ffff:192.168.001.050",
            "0:0:0:0:0:ffff:192.168.1.50",
            "[::ffff:192.168.1.50]:8080",
            "en 010.000.000.001:5432 fin"):
        limpio = limpiar_texto_registro(caso)
        for fragmento in FRAGMENTOS + ["010.000"]:
            assert fragmento not in limpio, caso
        assert "[dirección de red omitida]" in limpio, caso
        assert limpiar_texto_registro(limpio) == limpio, caso
    # La palabra llana y lo que no es IP se quedan.
    for normal in (
            "versión 0.11.237 a las 07:30:00",
            "claves del router: constancia",
            "código postal: 41001",
            "clave principal: cliente_id"):
        assert limpiar_texto_registro(normal) == normal, normal


def test_detalle_y_hecho_antiguo_sin_nombre_libre():
    for nombre in NOMBRES_QA:
        detalle = limpiar_detalle_registro(
            {"programacion": nombre, "estado_pasada": "terminada"})
        assert detalle["programacion"].startswith(
            "una programación de este proyecto")
        for fragmento in FRAGMENTOS:
            assert fragmento not in str(detalle), nombre
        payload = payload_hecho_registro({
            "id": 1, "tipo": "pasada_programada", "resultado": "hecho",
            "fecha": AHORA,
            "texto": (
                f"Pasada programada «{nombre}» terminada bien: "
                "foto de cierre y avisos comprobados en la misma "
                "pasada."),
            "detalle": {
                "programacion": nombre,
                "estado_pasada": "terminada"},
            "actor_tipo": "programacion",
        })
        # Sin nombre ni secreto ni IP, y el resultado se conserva.
        assert payload["texto"].startswith(
            "Pasada programada terminada bien:")
        assert "foto de cierre y avisos comprobados" in payload["texto"]
        assert payload["detalle"]["programacion"].startswith(
            "una programación de este proyecto")
        for fragmento in FRAGMENTOS:
            assert fragmento not in payload["texto"], nombre
            assert fragmento not in str(payload["detalle"]), nombre


def test_pasadas_con_nombres_qa_registro_generico_e_historial(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    for nombre in NOMBRES_QA:
        programacion = servicio.crear_programacion(pid, {
            "nombre": nombre, "frecuencia": "diaria", "hora": "07:30"})
        datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
        assert vez["estado"] == "terminada"
        # Trazabilidad: el nombre y su vez quedan en Programar.
        en_programar = next(
            p for p in datos["programaciones"]
            if p["id"] == programacion["id"])
        assert en_programar["nombre"] == nombre
        assert en_programar["historial"]
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == len(NOMBRES_QA)
    ids = {
        p["id"] for p in servicio.listar_programaciones(pid)[
            "programaciones"]}
    for hecho in hechos:
        assert hecho["quien"] == "la programación automática"
        assert hecho["texto"].startswith(
            "Pasada programada terminada bien:")
        assert hecho["detalle"]["programacion"].startswith(
            "una programación de este proyecto")
        assert hecho["detalle"]["programacion_id"] in ids
        for fragmento in FRAGMENTOS:
            assert fragmento not in hecho["texto"]
            assert fragmento not in str(hecho["detalle"])
        for nombre in NOMBRES_QA:
            assert nombre not in hecho["texto"]


def test_omitida_con_nombre_qa_registro_generico(servicio, tmp_path):
    pid, _fid, _salida, _panel, _ruta = _escenario(servicio, tmp_path)
    programacion = servicio.crear_programacion(pid, {
        "nombre": NOMBRES_QA[0], "frecuencia": "diaria", "hora": "07:30"})
    servicio.archivar_proyecto(pid, True)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "omitida"
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 1
    assert hechos[0]["texto"].startswith("Pasada programada omitida:")
    assert hechos[0]["detalle"]["programacion_id"] == programacion["id"]
    for fragmento in FRAGMENTOS:
        assert fragmento not in hechos[0]["texto"]
        assert fragmento not in str(hechos[0]["detalle"])


def test_sin_panel_foto_verdad_en_historial_y_registro(
        servicio, tmp_path):
    pid, ruta = _escenario_sin_panel(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = servicio.crear_programacion(pid, {
        "nombre": "Ventas de cada mañana", "frecuencia": "diaria",
        "hora": "07:30"})
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "no hay panel guardado" in pasos
    assert "no había foto de cierre que comprobar" in pasos
    assert "periodo sigue abierto" not in pasos
    assert "ya estaba guardada" not in pasos
    assert "Foto de cierre comprobada" not in pasos
    # Los avisos sí se comprobaron en la misma pasada.
    assert "Avisos comprobados en esta misma pasada" in pasos
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 1
    assert "no hay panel guardado" in hechos[0]["texto"]
    assert "no había foto de cierre que comprobar" in hechos[0]["texto"]
    assert "foto de cierre comprobada" not in hechos[0]["texto"]
    assert "foto de cierre y avisos comprobados" not in hechos[0]["texto"]
    assert "avisos comprobados en la misma pasada" in hechos[0]["texto"]


def test_sin_panel_y_avisos_rotos_registro_no_afirma(
        servicio, tmp_path):
    pid, ruta = _escenario_sin_panel(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = servicio.crear_programacion(pid, {
        "nombre": "Ventas de cada mañana", "frecuencia": "diaria",
        "hora": "07:30"})

    def avisos_rotos(*_args, **_kwargs):
        raise RuntimeError("fallo interno forzado")

    servicio.evaluar_avisos_dashboard = avisos_rotos
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "no hay panel guardado" in pasos
    assert "No se han podido comprobar los avisos" in pasos
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 1
    assert "no había foto de cierre que comprobar" in hechos[0]["texto"]
    assert "los avisos no se han podido comprobar" in hechos[0]["texto"]
    assert "foto de cierre comprobada" not in hechos[0]["texto"]
    assert "avisos comprobados" not in hechos[0]["texto"]
