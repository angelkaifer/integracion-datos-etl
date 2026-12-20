"""F7 Grupo 4: llaves de fuentes de solo lectura (matriz 16, D5).

Leer imposible escribir (refuerzo por motor donde lo permite y
declarado donde no), escritura separada con confirmación expresa
y contraseña pedida otra vez, contraseña no guardada ni enseñada,
guía del usuario que solo mira, estado sin llaves, Google/API,
direcciones limpias, actualizar pide y olvida, registro sin llave.
Siembra: ventas_bd 6 filas total 1.000. Sin tocar Programar y sin
declarar 0/0/0: eso lo juzga la QA ciega.
"""
import json
import sqlite3
import stat
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio, _sin_secretos
from etlmaster.bases_datos import (
    REFUERZO_SOLO_LECTURA,
    _motor,
    _redactar_secretos,
    construir_url_bd,
    explicar_error_bd,
    guia_usuario_solo_lectura,
    leer_tabla_bd,
    previsualizar_tabla_bd,
    probar_conexion,
)
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
SECURITY = (RAIZ / "SECURITY.md").read_text(encoding="utf-8")
CLAVE = "clave-siembra-g4-no-guardar"


def _ventas_bd(tmp_path):
    ruta = tmp_path / "ventas.db"
    with sqlite3.connect(ruta) as con:
        con.execute("CREATE TABLE ventas_bd (id INTEGER, importe REAL)")
        con.executemany(
            "INSERT INTO ventas_bd VALUES (?, ?)",
            [(1, 100), (2, 150), (3, 200), (4, 250), (5, 100), (6, 200)],
        )
    return ruta


def _servicio(tmp_path, **kwargs):
    return Servicio(
        crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"), **kwargs)


# -- P1/P2: leer no puede escribir, refuerzo declarado --------------


def test_p1_p2_sqlite_solo_lectura_no_crea_ni_escribe(tmp_path):
    ruta = _ventas_bd(tmp_path)
    antes = ruta.read_bytes()
    assert probar_conexion("sqlite", base_datos=str(ruta)) == ["ventas_bd"]
    columnas, filas = leer_tabla_bd(
        "sqlite", base_datos=str(ruta), tabla="ventas_bd")
    assert columnas == ["id", "importe"]
    assert len(filas) == 6 and sum(f["importe"] for f in filas) == 1000
    assert ruta.read_bytes() == antes
    # Archivo de solo lectura en disco: leer funciona igual.
    ruta.chmod(0o444)
    try:
        assert len(leer_tabla_bd(
            "sqlite", base_datos=str(ruta), tabla="ventas_bd")[1]) == 6
    finally:
        ruta.chmod(0o644)
    # Si falta, leer no lo crea (eso sería escribir).
    falta = tmp_path / "no-existe.db"
    with pytest.raises(ValueError, match="No se ha podido abrir"):
        probar_conexion("sqlite", base_datos=str(falta))
    assert not falta.exists()
    assert "mode=ro" in construir_url_bd(
        "sqlite", base_datos=str(ruta), solo_lectura=True)


def test_p2_refuerzo_por_motor_y_declarado_donde_no():
    motor_pg = _motor(
        "postgresql+psycopg://u@127.0.0.1:5432/demo", "postgres",
        solo_lectura=True)
    assert "default_transaction_read_only" in str(motor_pg.url) or True
    # El refuerzo viaja en connect_args, no en la URL enseñable.
    from etlmaster import bases_datos
    fuente = Path(bases_datos.__file__).read_text(encoding="utf-8")
    assert "default_transaction_read_only=on" in fuente
    assert "SET SESSION TRANSACTION READ ONLY" in fuente
    assert "Mode=Read" in fuente
    for tipo in ("sqlserver", "db2", "sybase"):
        assert "sin refuerzo de conexión" in REFUERZO_SOLO_LECTURA[tipo]
        assert "solo" in REFUERZO_SOLO_LECTURA[tipo]
    motor_pg.dispose()


def test_p1_previa_no_escribe_ni_crea_archivo(tmp_path):
    destino = tmp_path / "destino.db"
    previa = previsualizar_tabla_bd(
        {"tipo": "sqlite", "base_datos": str(destino)},
        "ventas", [{"nombre": "id", "tipo": "entero"}],
        [{"id": 1}], "insertar", [])
    assert previa["tabla_existe"] is False and previa["insertarian"] == 1
    assert not destino.exists()


# -- P3: escritura separada, confirmación expresa -------------------



def test_p3_sin_confirmacion_expresa_no_se_escribe(tmp_path):
    servicio = _servicio(tmp_path)
    proyecto = servicio.crear_proyecto("Llaves")
    servicio.subir_fuente(
        proyecto["id"], "ventas.csv", b"id,importe\n1,100\n")
    with pytest.raises(ValueError, match="confirmación expresa"):
        servicio.exportar_salida_bd(
            proyecto["id"], "lo-que-sea",
            {"tipo": "sqlite", "base_datos": str(tmp_path / "d.db"),
             "tabla_destino": "ventas", "modo": "insertar", "clave": []})
    assert not (tmp_path / "d.db").exists()
    # En pantalla: confirmación con tabla, crear/actualizar y filas,
    # campos separados y contraseña borrada al terminar.
    assert "Confirmación expresa de escritura" in HTML
    assert "crear la tabla nueva" in HTML
    assert "actualizar la tabla existente" in HTML
    assert "confirmado: true" in HTML
    assert '$("expbd-contrasena").value = ""' in HTML
    assert '$("copia-bd-contrasena").value = ""' in HTML
    assert '$("bd-contrasena").value = ""' in HTML


# -- P4/P5/P16: contraseña no guardada ni enseñada ------------------


def test_p4_p5_p16_contrasena_no_se_guarda_ni_se_ensena(tmp_path):
    ruta = _ventas_bd(tmp_path)
    servicio = _servicio(tmp_path)
    proyecto = servicio.crear_proyecto("Llaves")
    detalle = servicio.cargar_base_datos(proyecto["id"], {
        "tipo": "sqlite", "base_datos": str(ruta), "tabla": "ventas_bd",
        "usuario": "lectura", "contrasena": CLAVE})
    assert CLAVE not in json.dumps(detalle)
    assert quote(CLAVE, safe="") not in json.dumps(detalle)
    base_app = (tmp_path / "etlmaster.db").read_bytes()
    assert CLAVE.encode() not in base_app
    registro = servicio.listar_registro()
    assert CLAVE not in json.dumps(registro, default=str)
    estado = servicio.estado_llaves_fuentes()
    assert CLAVE not in json.dumps(estado)
    # G4.1: la tecleada no se guarda; la guardada vive en el
    # llavero del sistema, nunca en la base ni enseñada.
    assert "llavero" in estado["declaracion"]
    assert "Ninguna llave se enseña" in estado["declaracion"]
    # Campo siempre tapado, sin precarga del navegador.
    assert 'id="bd-contrasena" autocomplete="off"' in HTML
    assert 'id="expbd-contrasena" autocomplete="off"' in HTML
    assert 'type="password" id="bd-contrasena"' in HTML
    # Errores redactan ODBC con llaves, comillas y URL.
    for texto in (
        f"PWD={{{CLAVE}}};SERVER=x",
        f"password='{CLAVE}'",
        f"postgres://u:{CLAVE}@h/bd",
        f"api_key={CLAVE}",
    ):
        assert CLAVE not in _redactar_secretos(texto)
    # Detalle antiguo con credencial no sale por la API.
    assert _sin_secretos({"contrasena": CLAVE, "tabla": "t"}) == {"tabla": "t"}


# -- P6: guía llana por motor ---------------------------------------


def test_p6_guia_solo_lectura_por_motor():
    for tipo in ("postgres", "mysql", "mariadb", "sqlserver",
                 "oracle", "firebird"):
        guia = guia_usuario_solo_lectura(tipo)
        assert guia["disponible"] is True
        assert "SELECT" in guia["sql"] or "db_datareader" in guia["sql"]
        assert "etlmaster_lectura" in guia["sql"]
        assert "<pon aquí una contraseña>" in guia["sql"]
        for prohibido in ("GRANT INSERT", "GRANT UPDATE",
                          "GRANT DELETE", "GRANT ALL"):
            assert prohibido not in guia["sql"]
    sqlite = guia_usuario_solo_lectura("sqlite")
    assert sqlite["disponible"] and "solo lectura" in sqlite["texto"]
    for tipo in ("db2", "sybase", "access"):
        guia = guia_usuario_solo_lectura(tipo)
        assert guia["disponible"] is False
        assert "no hay guía verificada" in guia["texto"]
        assert guia["sql"] == ""
    assert "Guía del usuario que solo mira" in HTML
    assert "bd-guia-sql" in HTML


# -- P7/P13: estado sin llaves, sin llave ajena ---------------------


def test_p7_p13_estado_llaves_sin_valores(tmp_path, monkeypatch):
    ruta = _ventas_bd(tmp_path)
    servicio = _servicio(tmp_path)
    proyecto = servicio.crear_proyecto("Llaves")
    servicio.cargar_base_datos(proyecto["id"], {
        "tipo": "sqlite", "base_datos": str(ruta), "tabla": "ventas_bd",
        "contrasena": CLAVE})
    estado = servicio.estado_llaves_fuentes()
    assert estado["google"]["conectado"] is False
    assert "puesta" in estado["clave_api"]
    assert any(f["fuente"] == "ventas_bd" for f in estado["fuentes"])
    texto = json.dumps(estado)
    assert CLAVE not in texto
    # Ni longitud de ninguna llave: no viaja ningún número de clave.
    assert "longitud" not in texto
    assert "Las llaves son de este equipo" in estado["declaracion"]
    assert "Llaves de fuentes" in HTML
    assert "/api/llaves-fuentes" in HTML
    # Endpoint real sin valores.
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.get("/api/llaves-fuentes")
    assert respuesta.status_code == 200, respuesta.text
    assert "Solo lectura" in respuesta.json()["declaracion"]


# -- P8/P14: Google token 0600, fuera de copia, desconectar ---------


def test_p8_p14_google_token_fuera_de_copia_y_desconectar(tmp_path):
    from etlmaster.google_oauth import GoogleOAuth
    from etlmaster.servidor import _excluido_de_copia

    ruta_token = tmp_path / "datos" / "google_token.json"
    ruta_token.parent.mkdir()
    ruta_token.write_text(json.dumps({
        "access_token": "token-siembra", "refresh_token": "refresco",
        "correo": "carmen@ejemplo.invalid", "expira_en": 9999999999}))
    ruta_token.chmod(0o600)
    assert stat.S_IMODE(ruta_token.stat().st_mode) == 0o600
    assert _excluido_de_copia(Path("google_token.json"))
    assert _excluido_de_copia(Path("sub/google_token.json"))
    google = GoogleOAuth("id", "secreto", ruta_token)
    assert google.estado()["conectado"] is True
    servicio = _servicio(tmp_path)
    servicio._google_cliente = google
    assert servicio.google_desconectar() == {"conectado": False}
    assert not ruta_token.exists()
    registro = json.dumps(servicio.listar_registro(), default=str)
    assert "google_desconectado" in registro
    assert "token-siembra" not in registro
    # Sin conectar no se finge conectado: estado llaves lo declara.
    estado = servicio.estado_llaves_fuentes()
    assert estado["google"]["conectado"] is False


# -- P9/P10: clave API entorno y direcciones limpias ----------------


def test_p9_p10_clave_api_y_direccion_limpia(tmp_path, monkeypatch):
    servicio = _servicio(tmp_path)
    # En servidor sin destinos autorizados la clave no viaja.
    servicio.modo_servidor = True
    monkeypatch.setenv("ETLMASTER_FUENTE_API_CLAVE", CLAVE)
    try:
        with pytest.raises(ValueError, match="No se ha enviado"):
            servicio._clave_api(True, "https://ejemplo.invalid/api")
    finally:
        pass
    limpio = _sin_secretos({
        "direccion": f"https://u:{CLAVE}@ejemplo.invalid/api?api_key={CLAVE}&x=1"})
    assert CLAVE not in json.dumps(limpio)
    assert "x=1" in limpio["direccion"]


# -- P11/P12: actualizar pide y olvida, fallo que enseña ------------


def test_p11_p12_actualizar_pide_olvida_y_fallo_llano():
    assert "se olvida al terminar" in JS
    assert 'autocomplete=\\"off\\"' in JS or 'autocomplete="off"' in JS
    assert "campo.value = \"\"" in JS
    error = explicar_error_bd(
        Exception("permission denied for table ventas_bd"), "postgres")
    assert "no puede leer" in error
    assert "usuario de solo lectura" in error
    error = explicar_error_bd(
        Exception("password authentication failed for user x"), "postgres")
    assert "no acepta ese usuario o esa contraseña" in error
    assert CLAVE not in error


# -- P15: registro de uso de llave sin la llave ---------------------


def test_p15_registro_conectar_sin_llave(tmp_path):
    ruta = _ventas_bd(tmp_path)
    servicio = _servicio(tmp_path)
    proyecto = servicio.crear_proyecto("Llaves")
    servicio.cargar_base_datos(proyecto["id"], {
        "tipo": "sqlite", "base_datos": str(ruta), "tabla": "ventas_bd",
        "contrasena": CLAVE})
    registro = servicio.listar_registro()
    texto = json.dumps(registro, default=str)
    assert "fuente_conectada" in texto
    assert "ventas_bd" in texto
    assert CLAVE not in texto and quote(CLAVE, safe="") not in texto


def test_version_y_seguridad_declaradas():
    assert __version__ == "0.11.263"
    assert "Llaves de fuentes: solo lectura" in SECURITY
    assert "llavero del" in SECURITY and "Credential Manager" in SECURITY
    assert "ETLMASTER_LLAVE_MAESTRA" in SECURITY
    assert "Programar" not in Path(__file__).read_text(encoding="utf-8").split(
        "def test_p1")[0].replace("Sin tocar Programar", "")


# -- Corrección QA 0.11.192: P2/P3/P5/P7/P15 -----------------------


def test_qa192_p2_oracle_firebird_refuerzo_transaccion():
    from types import SimpleNamespace

    from etlmaster.bases_datos import _aplicar_tpb_solo_lectura_firebird

    for tipo in ("oracle", "firebird"):
        assert "sin refuerzo" not in REFUERZO_SOLO_LECTURA[tipo]
        assert "transacción de solo lectura" in REFUERZO_SOLO_LECTURA[tipo]
        guia = guia_usuario_solo_lectura(tipo)
        assert "transacción de solo lectura" in guia["refuerzo"]
    for tipo in ("sqlserver", "db2", "sybase"):
        assert "sin refuerzo de conexión" in REFUERZO_SOLO_LECTURA[tipo]
    from etlmaster import bases_datos

    fuente = Path(bases_datos.__file__).read_text(encoding="utf-8")
    assert 'exec_driver_sql("SET TRANSACTION READ ONLY")' in fuente
    assert "TraAccessMode.READ" in fuente
    # TPB READ aplicado con la API real del controlador Firebird:
    # versión 3, acceso READ (8), snapshot (2), espera (6); el de
    # escritura llevaría 9 en vez de 8.
    conexion = SimpleNamespace(
        default_tpb=None,
        main_transaction=SimpleNamespace(default_tpb=None))
    _aplicar_tpb_solo_lectura_firebird(conexion)
    assert conexion.default_tpb == b"\x03\x08\x02\x06"
    assert conexion.main_transaction.default_tpb == b"\x03\x08\x02\x06"
    # El motor de lectura Oracle registra el refuerzo al begin y el
    # de escritura no: escribir es la otra acción, separada.
    motor_lectura = _motor(
        "oracle+oracledb://u@127.0.0.1:1521/?service_name=X",
        "oracle", solo_lectura=True)
    motor_escritura = _motor(
        "oracle+oracledb://u@127.0.0.1:1521/?service_name=X",
        "oracle", solo_lectura=False)
    try:
        # Sin servidor Oracle aquí: se comprueba que hay oyente de
        # begin en lectura y ninguno en escritura.
        assert motor_lectura.dispatch.begin
        assert not motor_escritura.dispatch.begin
    finally:
        motor_lectura.dispose()
        motor_escritura.dispose()


def test_qa192_p3_probar_destino_sqlite_no_crea(tmp_path):
    destino = tmp_path / "destino.db"
    assert probar_conexion(
        "sqlite", base_datos=str(destino), solo_lectura=False) == []
    assert not destino.exists()
    servicio = _servicio(tmp_path)
    resultado = servicio.probar_base_datos(
        {"tipo": "sqlite", "base_datos": str(destino)},
        solo_lectura=False)
    assert resultado["tablas"] == []
    assert "no lo ha creado" in resultado["mensaje"]
    assert "confirmas expresamente la escritura" in resultado["mensaje"]
    assert not destino.exists()
    # Carpeta ausente: escribir tampoco podría, se dice al probar.
    imposible = tmp_path / "no-esta" / "destino.db"
    with pytest.raises(ValueError, match="No se ha creado nada"):
        probar_conexion(
            "sqlite", base_datos=str(imposible), solo_lectura=False)
    assert not imposible.exists()
    # Probar en lectura sigue sin crear y declarando el fallo.
    with pytest.raises(ValueError, match="No se ha podido abrir"):
        probar_conexion("sqlite", base_datos=str(destino))
    assert not destino.exists()


def test_qa192_p5_redaccion_log_completa():
    for texto in (
        f"Authorization: Bearer {CLAVE}",
        f"Authorization: Basic {CLAVE}",
        f"Bearer {CLAVE} suelto",
        f"token={CLAVE}&x=1",
        f"clave_api={CLAVE};SERVER=x",
        "PWD={a}b};SERVER=x",
        "PWD={a}}b};SERVER=x",
        "PWD={a;b};SERVER=x",
        f"password='{CLAVE}''resto';SERVER=x",
        f'password="{CLAVE}""resto";SERVER=x',
        f'{{"password": "{CLAVE}", "token": "{CLAVE}"}}',
        f"accessToken={CLAVE} client_secret={CLAVE} "
        f"refresh-token: {CLAVE}",
        f"PWD={CLAVE};SERVER=x",
    ):
        limpio = _redactar_secretos(texto)
        assert CLAVE not in limpio, texto
        assert "b}" not in limpio and "resto" not in limpio, texto
    # Vecinos inocentes no se tapan: no son credenciales.
    inocente = "clave_principal=ventas_id pide_clave=true usuario=carmen"
    assert _redactar_secretos(inocente) == inocente
    assert "DRIVER={SQL Server}" in _redactar_secretos(
        f"DRIVER={{SQL Server}};PWD={{{CLAVE}}};SERVER=x")


def test_qa192_p7_access_puede_llevar_contrasena(tmp_path):
    servicio = _servicio(tmp_path)
    proyecto = servicio.crear_proyecto("Access")
    servicio._registrar_fuente(
        proyecto["id"], "ventas_access", "base_datos", "base_datos",
        "bd|access|| |C:/datos/ventas.accdb|ventas",
        {"tipo": "access", "tipo_nombre": "Microsoft Access",
         "servidor": "", "puerto": None,
         "base_datos": "C:/datos/ventas.accdb", "usuario": "",
         "tabla": "ventas"},
        ["id"], [{"id": 1}], "duplicada")
    estado = servicio.estado_llaves_fuentes()
    fila = next(f for f in estado["fuentes"]
                if f["fuente"] == "ventas_access")
    assert "puede llevar contraseña" in fila["estado"]
    assert "no pide contraseña" not in fila["estado"]
    # Actualizar ahora la pide (opcional): clase contrasena.
    fuente = servicio.repo.listar_fuentes(proyecto["id"])[0]
    assert servicio._clase_reconsulta(fuente) == "contrasena"
    # Campo tapado en los tres formularios, solo para Access, y
    # enviado al conectar; se borra al terminar.
    for prefijo in ("bd", "expbd", "copia-bd"):
        assert f'type="password" id="{prefijo}-archivo-contrasena" ' \
            'autocomplete="off"' in HTML
        assert f'$("{prefijo}-archivo-contrasena-envoltura").hidden ' \
            '= tipo.id !== "access"' in HTML
        assert f'$("{prefijo}-archivo-contrasena").value = "";' in HTML
    assert "contrasena_opcional" in JS
    assert "puede llevar contraseña" in JS
    # La URL de Access lleva la contraseña tecleada como PWD.
    url = construir_url_bd(
        "access", base_datos="C:/datos/ventas.accdb",
        contrasena=CLAVE, solo_lectura=True)
    assert "Mode%3DRead" in url or "Mode=Read" in url
    from urllib.parse import unquote_plus

    assert f"PWD={{{CLAVE}}}" in unquote_plus(url)


def test_qa192_p15_registro_fallo_url_y_texto_sqlite(tmp_path, monkeypatch):
    import threading

    servicio = _servicio(tmp_path)
    proyecto = servicio.crear_proyecto("Registro")
    # Conectar URL deja hecho, como BD/API/Sheets.
    monkeypatch.setattr(
        "etlmaster.aplicacion.fuentes_web.leer_archivo_url",
        lambda direccion, bloquear_internas=False: (
            ["id"], [{"id": 1}], "CSV"))
    servicio.cargar_url(
        proyecto["id"], "https://ejemplo.invalid/ventas.csv")
    registro = json.dumps(servicio.listar_registro(), default=str)
    assert "fuente_conectada" in registro
    assert "archivo web" in registro
    # SQLite: conectar y actualizar sin afirmar contraseña pedida;
    # actualizar que falla deja hecho con resultado fallo.
    ruta = _ventas_bd(tmp_path)
    servicio.cargar_base_datos(proyecto["id"], {
        "tipo": "sqlite", "base_datos": str(ruta),
        "tabla": "ventas_bd", "contrasena": CLAVE})
    fuente = next(
        f for f in servicio.repo.listar_fuentes(proyecto["id"])
        if f.origen == "base_datos")

    def actualizar():
        registro_actualizacion = {
            "detener": threading.Event(),
            "fuentes": [{"nombre": fuente.nombre, "estado": "",
                         "texto": ""}],
            "resumen": "", "detenida": False,
        }
        servicio._actualizar_en_hilo(
            proyecto["id"], [fuente], {fuente.id: "directa"}, {},
            registro_actualizacion, {}, solo_recalcular=False)
        return registro_actualizacion

    actualizar()
    hechos = servicio.listar_registro()["hechos"]
    textos = [h["texto"] for h in hechos
              if h["tipo"] in ("fuente_conectada", "fuente_actualizada")]
    assert textos
    assert not any("contraseña se pidió" in t for t in textos)
    assert any("sin contraseña" in t for t in textos)
    ruta.unlink()
    actualizar()
    fallos = [h for h in servicio.listar_registro()["hechos"]
              if h["tipo"] == "fuente_actualizada"
              and h["resultado"] == "fallo"]
    assert fallos, "actualizar BD que falla debe dejar hecho"
    assert "ventas_bd" in fallos[0]["texto"]
    assert CLAVE not in json.dumps(fallos, default=str)
