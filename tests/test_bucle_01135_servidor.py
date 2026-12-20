"""Bucle 0.11.35 (servidor): ReDoS por repeticiones adyacentes
ambiguas, programador que revalida la cuenta activa en la base de
cuentas antes de ejecutar (desactivar por CLI para el servidor en
marcha) y cota de sesiones vivas por cuenta.
"""

import sqlite3
import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.nodos import _patron_peligroso, ejecutar_accion
from etlmaster.persistencia import crear_repositorio
from etlmaster.servidor import GestorServidor
from etlmaster.tipos import Columna, Tabla

CONTRASENA = "frase larga y segura"


# -- ReDoS: repeticiones adyacentes ambiguas ---------------------------------


@pytest.mark.parametrize(
    "patron",
    [
        r"a+a+",
        r"a+a+a+",
        r"a*a*",
        r"a?a?",
        r".*.*",
        r".+.+",
        r"\d+\d+",
        r"[0-9]+\d+",
        r"[\w]+[\d]+",
        r"[a-c]+[b-d]+",
        r"(a+)(a+)",
        r"x(a+)a+",
        r"a+(a+x)",
        r"(a+|b)a+",
        r"(a+)?a+",
        r"a{2,3}a+",
        r"a+?a+",
        r"a+a++",
        r"(?i)A+a+",
        r"(?i)[A-Z]+[a-z]+",
        # Separador que puede faltar: las dos repeticiones quedan
        # pegadas en cuanto el separador no aparece.
        r"\w+\s*\w+",
        r"\d+\.?\d+",
        r"\d+[- ]?\d+",
        r"a+(?:b?)a+",
        r"\s*.*\s*",
        r"[\s\S]+[\s\S]+",
    ],
)
def test_redos_repeticiones_adyacentes_rechazadas(patron):
    assert _patron_peligroso(patron)


@pytest.mark.parametrize(
    "patron",
    [
        r"\d{5}",
        r"[A-Z]{3}-\d+",
        r"\d{4}-\d{2}-\d{2}",
        # Alfabetos que no se tocan: no hay reparto posible.
        r"[A-Z]+[a-z]+",
        r"[a-c]+[d-f]+",
        r"[0-9]+[A-Z]+",
        r"\w+\s+\w+",
        r"[^a]+a+",
        r"\D+\d+",
        r"[^\d]+\d+",
        r"[^\d]+[^\D]+",
        r"\s*\S+\s*",
        r"x*y*",
        r"a*ba*",
        # Repetición exacta: la frontera queda fija.
        r"a{3}a+",
        r"a+a{3}",
        # La primera posesiva o atómica no devuelve caracteres.
        r"a++a+",
        r"(?>a+)a+",
        r"\d+\.\d+",
        r"colou?r",
        r"[- ]?\d+",
        r".*\n.*",
        r"\b\w+\b",
    ],
)
def test_redos_patrones_legitimos_ok(patron):
    assert not _patron_peligroso(patron)


def test_redos_adyacente_en_regla_de_calidad():
    tabla = Tabla(
        (Columna("codigo", "texto"),),
        [{"codigo": "ABC123"}, {"codigo": "abc"}],
    )
    with pytest.raises(ValueError, match="puede tardar demasiado"):
        ejecutar_accion(
            "comprobar_calidad",
            {
                "reglas_calidad": [
                    {"columna": "codigo", "regla": "patron", "valor": r"[A-Z]+[A-Z]+"}
                ],
                "modo": "error",
            },
            [tabla],
        )
    resultado = ejecutar_accion(
        "comprobar_calidad",
        {
            "reglas_calidad": [{"columna": "codigo", "regla": "patron", "valor": r"[A-Z]+[0-9]+"}],
            "modo": "error",
        },
        [tabla],
    )
    assert [fila["codigo"] for fila in resultado.tabla.filas] == ["ABC123"]


# -- Programador: revalida la cuenta activa en la BD --------------------------


def _gestor(tmp_path, **opciones):
    opciones.setdefault("iniciar_programadores", False)
    opciones.setdefault("registro_abierto", True)  # apertura expresa
    return GestorServidor(tmp_path / "servidor", **opciones)


def _programacion_vencida(servicio, nombre="Ventas"):
    proyecto = servicio.crear_proyecto(nombre, "")
    creada = servicio.crear_programacion(
        proyecto["id"], {"nombre": "Diaria", "frecuencia": "diaria", "hora": "08:00"}
    )
    guardada = servicio._programacion_o_error(proyecto["id"], creada["id"])
    vencida = replace(guardada, proxima_en=datetime.now(UTC) - timedelta(seconds=30))
    servicio.repo.guardar_programacion(vencida)
    return proyecto, vencida


def test_desactivar_por_cli_para_el_programador_en_marcha(tmp_path):
    gestor = _gestor(tmp_path)
    gestor.registrar("ana@ejemplo.es", CONTRASENA, "127.0.0.1")
    cuenta, _token = gestor.registrar("luis@ejemplo.es", CONTRASENA, "127.0.0.1")
    servicio = gestor.servicio_de(cuenta)
    proyecto, vencida = _programacion_vencida(servicio)
    ejecutadas = []
    servicio.ejecutar_transformacion = lambda proyecto_id, **_kw: (
        ejecutadas.append(proyecto_id) or {"ejecucion": {"estado": "completada"}, "resumen": "ok"}
    )

    # La CLI es otro proceso: su gestor no tiene el servicio en caché
    # y no puede parar el hilo del servidor; solo deja activa = 0.
    cli = _gestor(tmp_path)
    cli.fijar_cuenta_activa(cli.cuenta_por_correo("luis@ejemplo.es"), False)
    assert gestor._servicios[cuenta.id] is servicio

    assert servicio.revisar_programaciones() == []
    assert ejecutadas == []
    datos = servicio.listar_programaciones(proyecto["id"])
    assert datos["programaciones"][0]["historial"] == []
    # La próxima vez no se toca ni se inventa una omisión.
    guardada = servicio._programacion_o_error(proyecto["id"], vencida.id)
    assert guardada.proxima_en == vencida.proxima_en

    # Al reactivarla por CLI, la revisión siguiente ejecuta lo que
    # tocaba sin esperar a que nadie inicie sesión.
    cli.fijar_cuenta_activa(cli.cuenta_por_correo("luis@ejemplo.es"), True)
    cerradas = servicio.revisar_programaciones()
    assert ejecutadas == [proyecto["id"]]
    assert len(cerradas) == 1 and cerradas[0]["estado"] == "terminada"
    gestor._descartar_servicio(cuenta.id)


def test_desactivar_durante_una_ejecucion_para_la_siguiente(tmp_path):
    gestor = _gestor(tmp_path)
    gestor.registrar("ana@ejemplo.es", CONTRASENA, "127.0.0.1")
    cuenta, _token = gestor.registrar("luis@ejemplo.es", CONTRASENA, "127.0.0.1")
    servicio = gestor.servicio_de(cuenta)
    _programacion_vencida(servicio, "Una")
    _programacion_vencida(servicio, "Otra")
    cli = _gestor(tmp_path)
    ejecutadas = []

    def ejecutar(proyecto_id, **_kw):
        ejecutadas.append(proyecto_id)
        cli.fijar_cuenta_activa(cli.cuenta_por_correo("luis@ejemplo.es"), False)
        return {"ejecucion": {"estado": "completada"}, "resumen": "ok"}

    servicio.ejecutar_transformacion = ejecutar
    cerradas = servicio.revisar_programaciones()
    assert len(ejecutadas) == 1
    assert len(cerradas) == 1
    gestor._descartar_servicio(cuenta.id)


def test_programador_no_ejecuta_si_no_puede_revalidar(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    _programacion_vencida(servicio)
    ejecutadas = []
    servicio.ejecutar_transformacion = lambda proyecto_id, **_kw: (
        ejecutadas.append(proyecto_id) or {"ejecucion": {"estado": "completada"}, "resumen": "ok"}
    )

    def base_ilegible():
        raise sqlite3.OperationalError("base de cuentas ilegible")

    servicio.comprobar_cuenta_activa = base_ilegible
    assert servicio.revisar_programaciones() == []
    assert ejecutadas == []
    servicio.repo.cerrar()


# -- Cota de sesiones por cuenta ----------------------------------------------


def _sesiones_en_bd(tmp_path, cuenta_id):
    with sqlite3.connect(tmp_path / "servidor" / "cuentas.db") as conexion:
        return conexion.execute(
            "SELECT COUNT(*) FROM sesiones WHERE cuenta_id = ?", (cuenta_id,)
        ).fetchone()[0]


def test_cota_sesiones_cierra_las_mas_antiguas(tmp_path):
    gestor = _gestor(tmp_path, max_sesiones_por_cuenta=3)
    cuenta, token_registro = gestor.registrar("ana@ejemplo.es", CONTRASENA, "127.0.0.1")
    tokens = [token_registro]
    for _ in range(4):
        _cuenta, token = gestor.iniciar_sesion("ana@ejemplo.es", CONTRASENA, "127.0.0.1")
        tokens.append(token)
    # Quedan las 3 más recientes; las antiguas ya no valen.
    assert _sesiones_en_bd(tmp_path, cuenta.id) == 3
    assert gestor.cuenta_de_sesion(tokens[0]) is None
    assert gestor.cuenta_de_sesion(tokens[1]) is None
    for token in tokens[2:]:
        assert gestor.cuenta_de_sesion(token).id == cuenta.id

    # La cota es por cuenta: otra cuenta no expulsa sesiones de Ana.
    otra, token_otra = gestor.registrar("luis@ejemplo.es", CONTRASENA, "127.0.0.1")
    gestor.iniciar_sesion("luis@ejemplo.es", CONTRASENA, "127.0.0.1")
    assert _sesiones_en_bd(tmp_path, cuenta.id) == 3
    assert _sesiones_en_bd(tmp_path, otra.id) == 2
    assert gestor.cuenta_de_sesion(token_otra).id == otra.id
    gestor._descartar_servicio(cuenta.id)
    gestor._descartar_servicio(otra.id)


def test_cota_sesiones_atomica_entre_procesos(tmp_path):
    gestor = _gestor(tmp_path, max_sesiones_por_cuenta=3)
    cuenta, _token = gestor.registrar("ana@ejemplo.es", CONTRASENA, "127.0.0.1")
    otro = _gestor(tmp_path, max_sesiones_por_cuenta=3)
    tokens = []
    cerrojo = threading.Lock()

    def crear(gestor_hilo):
        token = gestor_hilo._crear_sesion(cuenta.id)
        with cerrojo:
            tokens.append(token)

    hilos = [
        threading.Thread(target=crear, args=(gestor if numero % 2 else otro,))
        for numero in range(20)
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    assert _sesiones_en_bd(tmp_path, cuenta.id) == 3
    assert sum(gestor.cuenta_de_sesion(token) is not None for token in tokens) == 3
    gestor._descartar_servicio(cuenta.id)


def test_cota_sesiones_configuracion(tmp_path, monkeypatch):
    assert _gestor(tmp_path).max_sesiones_por_cuenta == 10
    monkeypatch.setenv("ETLMASTER_SERVIDOR_DIR", str(tmp_path / "servidor"))
    monkeypatch.setenv("ETLMASTER_SERVIDOR_MAX_SESIONES", "4")
    from etlmaster.servidor import gestor_desde_config

    assert gestor_desde_config().max_sesiones_por_cuenta == 4
    monkeypatch.setenv("ETLMASTER_SERVIDOR_MAX_SESIONES", "")
    from etlmaster.config import obtener_config

    assert obtener_config().servidor_max_sesiones == 10
