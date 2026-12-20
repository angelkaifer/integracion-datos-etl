"""0.11.11: roles, panel admin y cuota; huecos plantilla/llegada."""

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.servidor import ErrorServidor, GestorServidor


@pytest.fixture()
def gestor(tmp_path):
    g = GestorServidor(
        tmp_path / "servidor", iniciar_programadores=False,
        registro_abierto=True)  # apertura expresa (F7 G3 D2)
    yield g
    for cuenta in g.todas_las_cuentas():
        g._descartar_servicio(cuenta.id)


def test_primera_cuenta_admin_y_resto_usuario(gestor):
    admin, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    otra, _ = gestor.registrar("otra@empresa.es", "frase larga segura", "1.1.1.1")
    assert admin.rol == "admin" and admin.es_admin
    assert otra.rol == "usuario"
    filas = gestor.listar_cuentas_admin(admin)
    assert [f["rol"] for f in filas] == ["admin", "usuario"]
    with pytest.raises(ErrorServidor) as error:
        gestor.listar_cuentas_admin(otra)
    assert error.value.codigo == 403


def test_admin_crea_con_registro_cerrado_y_protege_ultimo_admin(gestor):
    admin, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    gestor.registro_abierto = False
    nueva = gestor.crear_cuenta_admin(admin, "nueva@empresa.es", "frase larga segura")
    assert nueva.rol == "usuario"
    with pytest.raises(ErrorServidor):
        gestor.fijar_rol_admin(admin, admin.correo, "usuario")
    with pytest.raises(ErrorServidor):
        gestor.fijar_activa_admin(admin, admin.correo, False)
    with pytest.raises(ErrorServidor):
        gestor.borrar_cuenta_admin(admin, admin.correo)
    gestor.fijar_rol_admin(admin, nueva.correo, "admin")
    gestor.fijar_rol_admin(admin, admin.correo, "usuario")
    assert gestor.cuenta_por_correo(admin.correo).rol == "usuario"


def test_admin_desactiva_borra_y_cuota(gestor):
    admin, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    otra = gestor.crear_cuenta_admin(admin, "otra@empresa.es", "frase larga segura")
    gestor.fijar_cuota_admin(admin, otra.correo, 1)
    with pytest.raises(ErrorServidor) as error:
        gestor.comprobar_cuota(otra, 5 * 1024 * 1024)
    assert error.value.codigo == 413
    gestor.fijar_activa_admin(admin, otra.correo, False)
    assert not gestor.cuenta_por_correo(otra.correo).activa
    gestor.borrar_cuenta_admin(admin, otra.correo)
    assert gestor.cuenta_por_correo(otra.correo) is None
    assert not gestor.carpeta_cuenta(otra.id).exists()


def test_panel_admin_por_api_solo_admin(gestor):
    cliente = TestClient(crear_app(servidor=gestor), raise_server_exceptions=False)
    r = cliente.post(
        "/api/cuenta/registro",
        json={"correo": "admin@empresa.es", "contrasena": "frase larga segura"},
    )
    assert r.status_code == 201 and r.json()["es_admin"] is True
    csrf = r.json()["csrf"]
    r = cliente.get("/api/admin/cuentas")
    assert r.status_code == 200 and len(r.json()["cuentas"]) == 1
    r = cliente.post(
        "/api/admin/cuentas",
        headers={"x-csrf-token": csrf},
        json={"correo": "otra@empresa.es", "contrasena": "frase larga segura", "rol": "usuario"},
    )
    assert r.status_code == 201
    cliente2 = TestClient(crear_app(servidor=gestor), raise_server_exceptions=False)
    r = cliente2.post(
        "/api/cuenta/login", json={"correo": "otra@empresa.es", "contrasena": "frase larga segura"}
    )
    assert r.status_code == 200 and r.json()["es_admin"] is False
    assert cliente2.get("/api/admin/cuentas").status_code == 403
    estado = cliente2.get("/api/servidor/estado").json()
    assert estado["rol"] == "usuario" and estado["es_admin"] is False


def test_version_01111():
    from etlmaster import __version__

    assert __version__ == "0.11.122"


def test_usuario_no_toca_cuentas_db_por_bd(tmp_path):
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/x.db"), modo_servidor=True)
    for datos in (
        {"tipo": "sqlite", "base_datos": "/servidor/cuentas.db"},
        {"tipo": "postgres", "servidor": "127.0.0.1", "base_datos": "x"},
        {"tipo": "postgres", "servidor": "192.168.1.10", "base_datos": "x"},
    ):
        with pytest.raises(ValueError):
            servicio.probar_base_datos(datos)


def test_desactivar_unico_admin_por_cli_rechazado(gestor):
    admin, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    with pytest.raises(ErrorServidor):
        gestor.fijar_cuenta_activa(admin, False)
    assert gestor.cuenta_por_correo(admin.correo).activa


def test_accion_admin_vacia_rechazada(gestor):
    cliente = TestClient(crear_app(servidor=gestor), raise_server_exceptions=False)
    r = cliente.post(
        "/api/cuenta/registro",
        json={"correo": "admin@empresa.es", "contrasena": "frase larga segura"},
    )
    csrf = r.json()["csrf"]
    r = cliente.post(
        "/api/admin/cuentas/accion",
        headers={"x-csrf-token": csrf},
        json={"correo": "nadie@empresa.es"},
    )
    assert r.status_code == 422


def test_historial_no_se_reinterpreta_al_recargar_reordenado(tmp_path):
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/x.db"))
    proyecto = servicio.crear_proyecto("P", "")
    fuente = servicio.subir_fuente(proyecto["id"], "a.csv", b"cliente,importe\nAna,10\n")
    servicio.recargar_fuente(
        proyecto["id"], fuente["id"], "a.csv", b"importe,cliente,extra\n99,Zoe,x\n"
    )
    cargas = servicio.repo.listar_cargas(fuente["id"])
    assert servicio.repo.filas_de_carga(cargas[0].id) == [{"cliente": "Ana", "importe": "10"}]
    assert servicio.repo.filas_de_carga(cargas[1].id) == [
        {"importe": "99", "cliente": "Zoe", "extra": "x"}
    ]


def test_ajuste_sectorial_preseleccionada_y_duplicadas(tmp_path):
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/x.db"))
    # Antes: KeyError '__solo_ajuste__' (404 engañoso en API).
    proyecto = servicio.crear_proyecto_desde_plantilla(
        "conciliar-banco-facturas", "", {"columnas": ["importe"]}
    )
    assert proyecto["id"]
    with pytest.raises(ValueError):
        servicio.crear_proyecto_desde_plantilla(
            "gen-juntar-dos-archivos", "", {"columnas": ["importe", "importe"]}
        )
