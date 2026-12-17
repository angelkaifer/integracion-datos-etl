"""0.11.12: admin atómico/rescate, cuota Sheets, Python servidor,
paquetes R con huella, catálogo singular/plural, calidad, modificar
valor y llegada/plantilla atómicas."""

import hashlib

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.servidor import GestorServidor


@pytest.fixture()
def gestor(tmp_path):
    g = GestorServidor(tmp_path / "servidor", iniciar_programadores=False)
    yield g
    for cuenta in g.todas_las_cuentas():
        g._descartar_servicio(cuenta.id)


def _servicio(tmp_path, **kw):
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/x.db"), **kw)


# -- Servidor: roles/admin ---------------------------------------------------


def test_accion_admin_combinada_no_aplica_a_medias(gestor):
    cliente = TestClient(crear_app(servidor=gestor), raise_server_exceptions=False)
    r = cliente.post(
        "/api/cuenta/registro",
        json={"correo": "admin@empresa.es", "contrasena": "frase larga segura"},
    )
    csrf = r.json()["csrf"]
    gestor.crear_cuenta_admin(
        gestor.cuenta_por_correo("admin@empresa.es"),
        "otra@empresa.es",
        "frase larga segura",
        "admin",
    )
    # Demotarse + desactivarse en la misma acción: desactivarse está
    # prohibido, así que tampoco debe aplicarse el cambio de rol.
    r = cliente.post(
        "/api/admin/cuentas/accion",
        headers={"x-csrf-token": csrf},
        json={"correo": "admin@empresa.es", "rol": "usuario", "activa": False},
    )
    assert r.status_code == 409
    cuenta = gestor.cuenta_por_correo("admin@empresa.es")
    assert cuenta.rol == "admin" and cuenta.activa
    # Borrar combinado con cuota no ignora la cuota en silencio.
    r = cliente.post(
        "/api/admin/cuentas/accion",
        headers={"x-csrf-token": csrf},
        json={"correo": "otra@empresa.es", "rol": "borrar", "cuota_mb": 5},
    )
    assert r.status_code == 422
    assert gestor.cuenta_por_correo("otra@empresa.es") is not None


def test_admin_inactivo_no_bloquea_como_ultimo_admin(gestor):
    admin, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    otra = gestor.crear_cuenta_admin(admin, "otra@empresa.es", "frase larga segura", "admin")
    gestor.fijar_activa_admin(admin, otra.correo, False)
    # Queda un solo admin activo (admin); la inactiva se puede demotar
    # y borrar sin que la protección del último admin lo impida.
    gestor.fijar_rol_admin(admin, otra.correo, "usuario")
    assert gestor.cuenta_por_correo(otra.correo).rol == "usuario"
    gestor.fijar_rol_admin(admin, otra.correo, "admin")
    gestor.borrar_cuenta_admin(admin, otra.correo)
    assert gestor.cuenta_por_correo(otra.correo) is None


def test_cli_rescata_sin_admin_y_desactivar_ultimo_en_llano(gestor, monkeypatch, capsys):
    from etlmaster import cli

    admin, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    otra = gestor.crear_cuenta_admin(admin, "otra@empresa.es", "frase larga segura")
    # Sin ningún admin activo (p. ej. migración con todas inactivas):
    # la CLI local es la vía de rescate y debe poder nombrar uno.
    gestor.fijar_activa_admin(admin, otra.correo, False)
    with gestor._conectar() as conexion:
        conexion.execute("UPDATE cuentas SET rol='usuario', activa=0")
    monkeypatch.setattr("etlmaster.servidor.gestor_desde_config", lambda: gestor)
    assert cli._comando_copia(["hacer-admin", "otra@empresa.es"]) is True
    assert gestor.cuenta_por_correo("otra@empresa.es").rol == "admin"
    # Listar por CLI también funciona sin admin activo.
    assert cli._comando_copia(["cuentas"]) is True
    assert "otra@empresa.es" in capsys.readouterr().out
    # Desactivar al único admin activo: mensaje llano, no traceback.
    gestor.fijar_cuenta_activa(gestor.cuenta_por_correo("otra@empresa.es"), True)
    with pytest.raises(SystemExit) as salida:
        cli._comando_copia(["desactivar-cuenta", "otra@empresa.es"])
    assert salida.value.code == 1
    assert "única cuenta administradora" in capsys.readouterr().out
    with pytest.raises(SystemExit) as salida:
        cli._comando_copia(["cuentas", "extra"])
    assert salida.value.code == 2


def test_cuota_tambien_en_sheets(gestor, monkeypatch):
    cliente = TestClient(crear_app(servidor=gestor), raise_server_exceptions=False)
    r = cliente.post(
        "/api/cuenta/registro",
        json={"correo": "admin@empresa.es", "contrasena": "frase larga segura"},
    )
    csrf = r.json()["csrf"]
    admin = gestor.cuenta_por_correo("admin@empresa.es")
    gestor.fijar_cuota_admin(admin, admin.correo, 1)
    # Uso ya por encima de la cuota: traer datos de Sheets debe
    # rechazarse como API/URL/BD, antes de tocar Google.
    carpeta = gestor.carpeta_cuenta(admin.id)
    (carpeta / "relleno.bin").write_bytes(b"x" * (2 * 1024 * 1024))
    proyecto = cliente.post(
        "/api/proyectos", headers={"x-csrf-token": csrf}, json={"nombre": "P"}
    ).json()
    r = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/sheets",
        headers={"x-csrf-token": csrf},
        json={"hoja_id": "x", "direccion": "", "pestana": ""},
    )
    assert r.status_code == 413


# -- Código Python/R en servidor y paquetes R --------------------------------


def test_python_servidor_con_true_no_ejecuta_sin_aislamiento(monkeypatch):
    from etlmaster import codigo_python
    from etlmaster.tipos import Columna, Tabla

    monkeypatch.setenv("ETLMASTER_MODO_SERVIDOR", "true")
    monkeypatch.setattr(codigo_python, "_comando_bubblewrap", lambda *a, **k: None)
    tabla = Tabla((Columna("v", "numero"),), [{"v": 1}])
    with pytest.raises(ValueError, match="aislamiento"):
        codigo_python.ejecutar_codigo_python(tabla, "resultado = datos.copy()")


def test_paquete_r_sin_huella_no_se_instala(tmp_path, monkeypatch):
    from etlmaster.r_externo import MotorRscript

    motor = MotorRscript(datos_dir=tmp_path, paquetes={"jsonlite": "1.8.8"})
    monkeypatch.setattr(
        motor,
        "estado",
        lambda: {"disponible": True, "paquetes_faltantes": ["jsonlite"], "ruta": "Rscript"},
    )
    ejecutado = []
    monkeypatch.setattr(motor, "_ejecutar", lambda *a, **k: ejecutado.append(a))
    with pytest.raises(ValueError, match="huella"):
        motor.instalar_paquetes()
    assert ejecutado == []


def test_paquete_r_huella_mala_no_se_instala_y_buena_si(tmp_path, monkeypatch):
    from etlmaster.r_externo import MotorRscript

    contenido = b"tarball de prueba"
    huella = hashlib.sha256(contenido).hexdigest()
    for huella_fijada, debe_instalar in (("0" * 64, False), (huella, True)):
        motor = MotorRscript(
            datos_dir=tmp_path,
            paquetes={"jsonlite": "1.8.8"},
            huellas_paquetes={"jsonlite": huella_fijada},
        )
        estados = iter(
            [
                {"disponible": True, "paquetes_faltantes": ["jsonlite"], "ruta": "Rscript"},
                {"disponible": True, "paquetes_faltantes": [], "ruta": "Rscript"},
            ]
        )
        monkeypatch.setattr(motor, "estado", lambda estados=estados: next(estados))
        monkeypatch.setattr(
            motor,
            "_descargar_paquete",
            lambda url, destino, contenido=contenido: destino.write_bytes(contenido),
        )
        llamadas = []

        class Proceso:
            returncode = 0

        def _ejecutar(rscript, script, argumentos, limite, llamadas=llamadas):
            llamadas.append(argumentos)
            # Se instala el archivo local verificado, no la URL.
            assert not argumentos[0].startswith("http")
            return Proceso()

        monkeypatch.setattr(motor, "_ejecutar", _ejecutar)
        if debe_instalar:
            motor.instalar_paquetes()
            assert len(llamadas) == 1
        else:
            with pytest.raises(ValueError, match="huella"):
                motor.instalar_paquetes()
            assert llamadas == []


# -- Catálogo: singular/plural ------------------------------------------------


def test_buscar_catalogo_singular_encuentra_plural():
    from etlmaster.catalogo_fase2 import buscar_catalogo

    for texto, esperado in (
        ("cobro", "Cobros e impagos"),
        ("impago", "Cobros e impagos"),
        ("duplicado", None),
        ("existencia", None),
        ("factura vencida", "Preparar facturas vencidas"),
    ):
        resultados = buscar_catalogo(texto)
        assert resultados, texto
        if esperado:
            assert esperado in [r["nombre"] for r in resultados[:3]], texto
    # El nombre exacto sigue mandando.
    assert buscar_catalogo("Cobros e impagos")[0]["nombre"] == "Cobros e impagos"
    assert buscar_catalogo("juntar")[0]["nombre"].startswith("Juntar dos archivos")


# -- Comprobar calidad ---------------------------------------------------------


def _calidad(tabla, reglas):
    from etlmaster.nodos import ejecutar_accion

    return ejecutar_accion(
        "comprobar_calidad", {"reglas_calidad": reglas, "modo": "marcar"}, [tabla]
    )


def test_calidad_unico_y_lista_menos_cero_es_cero():
    from etlmaster.tipos import Columna, Tabla

    tabla = Tabla(
        (Columna("v", "numero"),), [{"v": -0.0}, {"v": 0}, {"v": 1}]
    )
    r = _calidad(tabla, [{"columna": "v", "regla": "unico"}])
    motivos = [f["motivo de calidad"] for f in r.tabla.filas]
    assert motivos[0] and motivos[1] and not motivos[2]
    r = _calidad(tabla, [{"columna": "v", "regla": "lista", "valor": "0; 1"}])
    assert all(not f["motivo de calidad"] for f in r.tabla.filas)


def test_calidad_decimales_cientificos_y_limites_estrictos():
    from etlmaster.tipos import Columna, Tabla

    tabla = Tabla((Columna("v", "numero"),), [{"v": "0,00001"}, {"v": "1,5"}])
    # 1e-05 escrito como número guardado: 5 decimales.
    tabla2 = Tabla((Columna("v", "numero"),), [{"v": 1e-05}, {"v": 1.5}])
    r = _calidad(tabla2, [{"columna": "v", "regla": "decimales", "valor": "2"}])
    assert r.tabla.filas[0]["motivo de calidad"]
    assert not r.tabla.filas[1]["motivo de calidad"]
    with pytest.raises(ValueError):
        _calidad(tabla, [{"columna": "v", "regla": "decimales", "valor": "2_0"}])
    with pytest.raises(ValueError):
        _calidad(
            tabla,
            [{"columna": "v", "regla": "longitud", "valor": "1_0"}],
        )


def test_calidad_lista_valor_que_no_encaja_con_tipo_se_rechaza():
    from etlmaster.tipos import Columna, Tabla

    tabla = Tabla((Columna("v", "numero"),), [{"v": 1}])
    with pytest.raises(ValueError, match="lista"):
        _calidad(tabla, [{"columna": "v", "regla": "lista", "valor": "uno; dos"}])


# -- Modificar valor -----------------------------------------------------------


def test_modificar_valor_desbordamiento_en_llano_sin_cambiar():
    from etlmaster.nodos import ejecutar_accion
    from etlmaster.tipos import Columna, Tabla

    tabla = Tabla(
        (Columna("clave", "texto"), Columna("v", "numero")),
        [{"clave": "a", "v": 1e308}, {"clave": "b", "v": 1e308}],
    )
    with pytest.raises(ValueError, match="No se ha cambiado nada"):
        ejecutar_accion(
            "modificar_valor",
            {
                "columna_clave": "clave",
                "operacion": "multiplicar",
                "operandos": [
                    {"valor_clave": "a", "columna": "v"},
                    {"valor_clave": "b", "columna": "v"},
                ],
                "columna_destino": "resultado",
            },
            [tabla],
        )


# -- Llegada y plantillas ------------------------------------------------------


def test_subir_fuente_mientras_ejecuta_se_bloquea(tmp_path):
    servicio = _servicio(tmp_path)
    proyecto = servicio.crear_proyecto("P", "")
    servicio._ejecuciones_en_curso[proyecto["id"]] = object()
    with pytest.raises(ValueError, match="ejecutando"):
        servicio.subir_fuente(proyecto["id"], "a.csv", b"a\n1\n")
    assert servicio.repo.listar_fuentes(proyecto["id"]) == []


def test_recargar_fallo_al_guardar_carga_no_toca_fuente(tmp_path, monkeypatch):
    servicio = _servicio(tmp_path)
    proyecto = servicio.crear_proyecto("P", "")
    fuente = servicio.subir_fuente(proyecto["id"], "a.csv", b"cliente,importe\nAna,10\n")

    def _falla(carga, filas):
        raise OSError("disco lleno simulado")

    monkeypatch.setattr(servicio.repo, "guardar_carga", _falla)
    with pytest.raises(OSError):
        servicio.recargar_fuente(
            proyecto["id"], fuente["id"], "a.csv", b"importe,cliente\n99,Zoe\n"
        )
    guardada = servicio.repo.obtener_fuente(fuente["id"])
    assert [c.nombre for c in guardada.columnas] == ["cliente", "importe"]
    assert len(servicio.repo.listar_cargas(fuente["id"])) == 1


def test_crear_desde_plantilla_fallo_no_deja_proyecto_a_medias(tmp_path, monkeypatch):
    servicio = _servicio(tmp_path)

    def _falla(*args, **kwargs):
        raise OSError("disco lleno simulado")

    monkeypatch.setattr(servicio.repo, "guardar_flujo", _falla)
    with pytest.raises(OSError):
        servicio.crear_proyecto_desde_plantilla("gen-juntar-dos-archivos", "", None)
    assert servicio.listar_proyectos() == []


def test_version_01112():
    from etlmaster import __version__

    assert __version__ == "0.11.100"


def test_historial_reordenado_compacto_y_fiel(tmp_path):
    # 0.11.11 guardaba cada fila como dict con nombres para no
    # reinterpretar el historial: fiel, pero perdía el formato
    # compacto. Ahora cada carga guarda sus columnas (migración 0014).
    servicio = _servicio(tmp_path)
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
    with servicio.repo.motor.connect() as conexion:
        guardadas = [
            fila[0]
            for fila in conexion.exec_driver_sql("SELECT datos_json FROM filas_cargadas")
        ]
    assert guardadas and all(texto.startswith("[") for texto in guardadas)
    assert not any("cliente" in texto for texto in guardadas)
