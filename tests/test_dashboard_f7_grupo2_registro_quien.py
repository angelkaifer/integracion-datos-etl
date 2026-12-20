"""F7 Grupo 2: registro con «quién» (matriz 18, D6 A).

Quién entró, cuándo, qué exportó y qué avisos vio, firmado por la
cuenta de la sesión en servidor y por «este equipo» en local, sin
valores personales, sin secretos y sin IP. Retención 12 meses con
poda declarada; cada cuenta ve lo suyo, administración ve accesos
y administración de todas. Siembra F7: total 1.000, cuentas
sofia.admin/carmen/javier de ejemplo. Sin tarjetas de Ajustes
(G6); probar restauración, copia local y restablecer contraseña
con el camino mínimo real que la matriz exige (corrección tras QA
0.11.184), sin adelantar G5/G3 enteros; al borrar una cuenta se
conserva todo hecho de administración que la nombra, también
contrasena_restablecida (corrección 2 tras re-QA 0.11.185, P16);
administración solo ve accesos y administración ajenos, la frase
de retención fusionada es fiel a sus campos y la copia con un
hecho corrupto del registro restaura sin perder el proyecto
(corrección 3 tras re-QA 0.11.186, P10/P13/P17); la ejecución
del historial lleva su quién y el detalle corrupto se declara
aviso en su hueco (corrección 4 tras re-QA 0.11.187, P11/P15).
Sin tocar Programar.
"""
import io
import json
import sqlite3
import threading
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.registro import (
    TIPOS_HECHO_REGISTRO,
    actor_cuenta,
    con_actor_registro,
)
from etlmaster.servidor import GestorServidor

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
CONTRASENA = "frase larga y segura"
CSV = (
    "fecha,provincia,nombre_producto,cliente_nombre,"
    "contacto_principal,cliente_email,documento,observaciones,"
    "importe\n"
    "2026-01-05,Sevilla,Café de ejemplo,Persona Ficticia Uno,"
    "600000001,persona1@ejemplo.invalid,00000001X,sin nota,100\n"
    "2026-01-12,Málaga,Té de ejemplo,Persona Ficticia Dos,"
    "600000002,persona2@ejemplo.invalid,00000002X,"
    "llamar al 600000002 por la mañana,200\n"
    "2026-02-03,Sevilla,Café de ejemplo,Persona Ficticia Tres,"
    "600000003,persona3@ejemplo.invalid,00000003X,sin nota,300\n"
    "2026-02-18,Málaga,Té de ejemplo,Persona Ficticia Cuatro,"
    "600000004,persona4@ejemplo.invalid,00000004X,sin nota,50\n"
    "2026-03-02,Sevilla,Café de ejemplo,Persona Ficticia Cinco,"
    "600000005,persona5@ejemplo.invalid,00000005X,sin nota,150\n"
    "2026-03-20,Córdoba,Café de ejemplo,Persona Ficticia Seis,"
    "600000006,persona6@ejemplo.invalid,00000006X,sin nota,200\n"
).encode()
SECRETOS = (
    "600000001", "600000002", "persona1@ejemplo.invalid",
    "Persona Ficticia", "00000001X", CONTRASENA,
)


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f7g2.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
    yield servicio, reloj, tmp_path
    repo.cerrar()


def _proyecto(servicio, nombre="Ventas de ejemplo F7"):
    pid = servicio.crear_proyecto(nombre)["id"]
    servicio.subir_fuente(pid, "ventas-ejemplo.csv", CSV)
    flujo = servicio.obtener_flujo(pid)
    fuente = next(
        n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida_nodo = f"salida-{pid[:8]}"
    nodos = list(flujo["nodos"]) + [{
        "id": salida_nodo, "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado",
        "parametros": {}, "x": 600, "y": 40}]
    servicio.guardar_flujo(pid, nodos, [{
        "id": f"c-{pid[:8]}", "origen_id": fuente["id"],
        "destino_id": salida_nodo, "salida": "correcta",
        "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    return pid


def _tipos(registro):
    return [h["tipo"] for h in registro["hechos"]]


@pytest.fixture()
def servidor(tmp_path):
    gestor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True)  # apertura expresa
    app = crear_app(servidor=gestor)
    clientes = {}

    def registrar(correo):
        cliente = TestClient(app)
        respuesta = cliente.post("/api/cuenta/registro", json={
            "correo": correo, "contrasena": CONTRASENA})
        assert respuesta.status_code == 201, respuesta.text
        clientes[correo] = (
            cliente, {"X-CSRF-Token": respuesta.json()["csrf"]})
        return clientes[correo]

    registrar("sofia.admin@ejemplo.invalid")
    registrar("carmen@ejemplo.invalid")
    registrar("javier@ejemplo.invalid")
    return gestor, app, clientes


def test_p1_p2_p3_p8_local_marca_y_exportacion_firmadas(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.confirmar_marcas_personales(pid, {
        "marcas": [{"columna": "contacto_principal",
                    "estado": "personal"}],
        "confirmar_ensenar": False})
    contenido, nombre, _mime = servicio.exportar_panel_datos(
        pid, panel["id"], formato_datos="csv", titulo="Resumen F7")
    assert contenido and nombre.endswith(".csv")
    registro = servicio.listar_registro(pid)
    assert _tipos(registro) == ["exportacion", "marca_personal"]
    exportacion, marca = registro["hechos"]
    # Quién, cuándo y qué en cada hecho; en local, este equipo.
    assert exportacion["quien"] == "este equipo"
    assert marca["quien"] == "este equipo"
    assert exportacion["fecha_utc"] == AHORA.isoformat()
    # Madrid en diciembre es UTC+1: enseñada 11:00, guardada 10 UTC.
    assert exportacion["fecha"].startswith("2026-12-18T11:00")
    assert exportacion["detalle"]["formato"] == "csv"
    assert exportacion["detalle"]["archivo"] == nombre
    assert exportacion["detalle"]["personales_incluidos"] is False
    assert "contacto_principal" in (
        exportacion["detalle"]["columnas_personales"])
    assert "Personales incluidos: no" in exportacion["texto"]
    # Sin secretos ni personales en registro ni en su API.
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.get(f"/api/proyectos/{pid}/registro")
    assert respuesta.status_code == 200
    for secreto in SECRETOS:
        assert secreto not in json.dumps(
            registro, ensure_ascii=False)
        assert secreto not in respuesta.text
    assert cliente.get("/api/registro").json()["total"] == 2
    # Cancelada no registra hecho completado.
    with pytest.raises(ValueError):
        servicio.exportar_panel_datos(
            pid, panel["id"], formato_datos="csv",
            titulo="Resumen F7", cancelado=lambda: True)
    assert servicio.listar_registro(pid)["total"] == 2


def test_p2_actor_de_verdad_y_dos_sesiones_a_la_vez(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    carmen = actor_cuenta(
        "id-carmen", "carmen@ejemplo.invalid", "usuario")
    sofia = actor_cuenta(
        "id-sofia", "sofia.admin@ejemplo.invalid", "admin")

    def firmar(actor, texto):
        with con_actor_registro(actor):
            servicio.registrar_hecho_registro(
                "marca_personal", texto, proyecto_id=pid)

    hilos = [
        threading.Thread(
            target=firmar, args=(carmen, "Marca de Carmen.")),
        threading.Thread(
            target=firmar, args=(sofia, "Marca de Sofía.")),
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    por_texto = {
        h["texto"]: h["quien"]
        for h in servicio.listar_registro(pid)["hechos"]}
    assert por_texto["Marca de Carmen."] == "carmen@ejemplo.invalid"
    assert por_texto["Marca de Sofía."] == \
        "sofia.admin@ejemplo.invalid"


def test_p4_aviso_visto_pospuesto_y_adoptado_f6(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    salida_id = servicio.repo.listar_salidas(pid)[0].id
    creada = servicio.crear_regla_aviso(pid, {
        "salida_id": salida_id, "titulo_cifra": "total",
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "recorte": {"filtros": [
            {"columna": "provincia", "valores": ["Sevilla"]}]},
        "ventana": {"granularidad": "dia"},
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 200, "persistencia": 1},
        "urgencia": "menor",
        "silencio": {"desde": "22:00", "hasta": "08:00"},
    })
    assert creada["pasando_ahora"] is True
    episodio_id = servicio.centro_avisos(pid)["tarjetas"][0]["id"]
    servicio.marcar_visto_aviso(pid, episodio_id)
    servicio.deshacer_presentacion_aviso(pid, episodio_id)
    servicio.posponer_aviso(pid, episodio_id, "manana")
    registro = servicio.listar_registro(pid)
    assert _tipos(registro) == ["aviso_pospuesto", "aviso_visto"]
    assert all(h["quien"] == "este equipo"
               for h in registro["hechos"])
    assert all(
        h["detalle"]["episodio_id"] == episodio_id
        for h in registro["hechos"])
    # Hecho F6 anterior a G2: adoptado tal cual, una sola vez.
    servicio.repo.guardar_registro_aviso_dashboard({
        "proyecto_id": pid, "regla_id": creada["id"],
        "episodio_id": "episodio-viejo", "tipo": "episodio_visto",
        "fecha": AHORA - timedelta(days=1),
        "quien": "en este equipo",
        "texto": "Aviso visto: «total de antes».",
        "detalle": {},
    })
    registro = servicio.listar_registro(pid)
    adoptados = [
        h for h in registro["hechos"]
        if h["detalle"].get("adoptado_de_f6")]
    assert len(adoptados) == 1
    assert adoptados[0]["quien"] == "este equipo"
    assert servicio.listar_registro(pid)["total"] == 3


def test_p5_p6_p9_p10_acceso_admin_y_quien_ve_que(servidor):
    gestor, app, clientes = servidor
    sofia, cab_sofia = clientes["sofia.admin@ejemplo.invalid"]
    carmen, cab_carmen = clientes["carmen@ejemplo.invalid"]
    javier, _cab_javier = clientes["javier@ejemplo.invalid"]
    # Fallo de acceso: pantalla genérica, registro de admin.
    anonimo = TestClient(app)
    existente = anonimo.post("/api/cuenta/login", json={
        "correo": "carmen@ejemplo.invalid",
        "contrasena": "otra frase distinta"})
    inexistente = anonimo.post("/api/cuenta/login", json={
        "correo": "nadie@ejemplo.invalid",
        "contrasena": "otra frase distinta"})
    assert existente.status_code == inexistente.status_code == 401
    assert existente.json() == inexistente.json()
    admin = sofia.get("/api/admin/registro").json()
    fallos = [h for h in admin["hechos"]
              if h["tipo"] == "acceso_fallo"]
    assert {h["objetivo_correo"] for h in fallos} == {
        "carmen@ejemplo.invalid", "nadie@ejemplo.invalid"}
    assert all(h["resultado"] == "fallo" for h in fallos)
    # Carmen no ve los fallos ni el registro de administración.
    assert "acceso_fallo" not in _tipos(
        carmen.get("/api/registro").json())
    assert carmen.get("/api/admin/registro").status_code == 403
    # Administración firmada por Sofía sobre Carmen.
    respuesta = sofia.post(
        "/api/admin/cuentas/accion", headers=cab_sofia, json={
            "correo": "carmen@ejemplo.invalid", "cuota_mb": 50})
    assert respuesta.status_code == 200, respuesta.text
    respuesta = sofia.post(
        "/api/admin/cuentas", headers=cab_sofia, json={
            "correo": "nueva@ejemplo.invalid",
            "contrasena": CONTRASENA, "rol": "usuario"})
    assert respuesta.status_code == 201, respuesta.text
    admin = sofia.get("/api/admin/registro").json()
    de_admin = [h for h in admin["hechos"]
                if h["tipo"] == "administracion_cuenta"]
    assert de_admin
    assert all(
        h["quien"] == "sofia.admin@ejemplo.invalid"
        for h in de_admin)
    assert {h["objetivo_correo"] for h in de_admin} == {
        "carmen@ejemplo.invalid", "nueva@ejemplo.invalid"}
    # Carmen ve el hecho que la nombra, no los de otras cuentas.
    de_carmen = carmen.get("/api/registro").json()["hechos"]
    assert any(
        h["tipo"] == "administracion_cuenta"
        and h["objetivo_correo"] == "carmen@ejemplo.invalid"
        for h in de_carmen)
    assert not any(
        h["objetivo_correo"] == "nueva@ejemplo.invalid"
        for h in de_carmen)
    # Javier no lee el proyecto de Carmen ni confirma que exista.
    pid = carmen.post(
        "/api/proyectos", headers=cab_carmen,
        json={"nombre": "Ventas de ejemplo F7"}).json()["id"]
    assert javier.get(
        f"/api/proyectos/{pid}/registro").status_code == 404
    assert "carmen@ejemplo.invalid" not in json.dumps(
        javier.get("/api/registro").json())
    # Sin IP ni contraseña ni huella en el registro central.
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        columnas = [fila[1] for fila in conexion.execute(
            "PRAGMA table_info(registro)")]
        filas = conexion.execute(
            "SELECT * FROM registro").fetchall()
    assert "ip" not in columnas
    crudo = repr(filas)
    assert CONTRASENA not in crudo
    assert "otra frase distinta" not in crudo
    assert "scrypt$" not in crudo
    assert "testclient" not in crudo


def test_p1_p7_entrada_salida_contrasena_copia_restaurar(servidor):
    gestor, app, clientes = servidor
    carmen, cab_carmen = clientes["carmen@ejemplo.invalid"]
    pid = carmen.post(
        "/api/proyectos", headers=cab_carmen,
        json={"nombre": "Ventas de ejemplo F7"}).json()["id"]
    copia = carmen.get("/api/cuenta/copia")
    assert copia.status_code == 200
    manifiesto = json.loads(zipfile.ZipFile(
        io.BytesIO(copia.content)).read("manifiesto.json"))
    assert manifiesto["registro"]["viaja"] is True
    # Restauración rechazada: fallo declarado, no éxito.
    rechazada = carmen.post(
        "/api/cuenta/restaurar", headers=cab_carmen,
        files={"archivo": ("copia.zip", b"no es un zip")})
    assert rechazada.status_code >= 400
    # Restauración buena.
    restaurada = carmen.post(
        "/api/cuenta/restaurar", headers=cab_carmen,
        files={"archivo": ("copia.zip", copia.content)})
    assert restaurada.status_code == 200, restaurada.text
    # Cambio de contraseña firmado.
    cambio = carmen.post(
        "/api/cuenta/contrasena", headers=cab_carmen, json={
            "actual": CONTRASENA,
            "nueva": "otra frase larga y segura"})
    assert cambio.status_code == 200, cambio.text
    # Salir y volver a entrar con la nueva.
    assert carmen.post(
        "/api/cuenta/logout", headers=cab_carmen
    ).status_code == 200
    entrada = carmen.post("/api/cuenta/login", json={
        "correo": "carmen@ejemplo.invalid",
        "contrasena": "otra frase larga y segura"})
    assert entrada.status_code == 200, entrada.text
    registro = carmen.get("/api/registro").json()
    tipos = _tipos(registro)
    for esperado in (
            "cuenta_creada", "copia_descargada", "copia_restaurada",
            "contrasena_cambiada", "acceso_salida",
            "acceso_entrada"):
        assert esperado in tipos, tipos
    restauraciones = [
        h for h in registro["hechos"]
        if h["tipo"] == "copia_restaurada"]
    assert {h["resultado"] for h in restauraciones} == {
        "hecho", "fallo"}
    assert all(
        h["quien"] == "carmen@ejemplo.invalid"
        for h in registro["hechos"])
    # El proyecto sigue ahí tras restaurar y su registro también.
    assert carmen.get(
        f"/api/proyectos/{pid}/registro").status_code == 200
    assert "copia_probada" in TIPOS_HECHO_REGISTRO
    assert "contrasena_restablecida" in TIPOS_HECHO_REGISTRO
    assert gestor is not None


def test_p11_actividad_una_vez_firmada_y_antigua_sin_firma(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.exportar_panel_datos(
        pid, panel["id"], formato_datos="csv", titulo="Resumen F7")
    servicio.repo.registrar_actividad(
        pid, "Actividad de antes de F7.", AHORA - timedelta(days=30))
    historial = servicio.historial_proyecto(pid)
    exportaciones = [
        h for h in historial["actividad"]
        if h["texto"].startswith("Vista compartida")]
    assert len(exportaciones) == 1
    assert exportaciones[0]["quien"] == "este equipo"
    antigua = next(
        h for h in historial["actividad"]
        if h["texto"] == "Actividad de antes de F7.")
    assert antigua["quien"] == "sin registrar quién"
    assert historial["cargas"] and historial["ejecuciones"]


def test_p12_orden_real_y_hora_madrid(entorno):
    servicio, reloj, _tmp = entorno
    pid = _proyecto(servicio)
    for texto in ("Primero.", "Segundo.", "Tercero."):
        servicio.registrar_hecho_registro(
            "marca_personal", texto, proyecto_id=pid)
    registro = servicio.listar_registro(pid)
    assert [h["texto"] for h in registro["hechos"]] == [
        "Tercero.", "Segundo.", "Primero."]
    assert all(
        h["fecha"].startswith("2026-12-18T11:00")
        and h["fecha_utc"].startswith("2026-12-18T10:00")
        for h in registro["hechos"])
    assert reloj["ahora"] == AHORA


def test_p13_poda_12_meses_declarada_sin_tocar_actividad(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    servicio.repo.guardar_hecho_registro({
        "fecha": AHORA - timedelta(days=400),
        "actor_tipo": "este_equipo", "tipo": "marca_personal",
        "texto": "Hecho de hace más de 12 meses.",
        "proyecto_id": pid, "resultado": "hecho", "detalle": {},
    })
    servicio.repo.registrar_actividad(
        pid, "Actividad vieja que no se poda.",
        AHORA - timedelta(days=400))
    servicio.registrar_hecho_registro(
        "marca_personal", "Hecho reciente.", proyecto_id=pid)
    registro = servicio.listar_registro(pid)
    assert [h["texto"] for h in registro["hechos"]] == [
        "Hecho reciente."]
    assert registro["retencion_meses"] == 12
    assert "12 meses" in registro["declaracion"]
    assert "Hay registro desde el 18/12/2026" in (
        registro["declaracion"])
    actividad = [
        h["texto"] for h in
        servicio.repo.listar_actividad(pid, limite=100)]
    assert "Actividad vieja que no se poda." in actividad


def test_p14_fallo_de_registro_no_pierde_exportacion(
        entorno, monkeypatch):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)

    def roto(_hecho):
        raise OSError("disco lleno sembrado")

    monkeypatch.setattr(
        servicio.repo, "guardar_hecho_registro", roto)
    contenido, nombre, _mime = servicio.exportar_panel_datos(
        pid, panel["id"], formato_datos="csv", titulo="Resumen F7")
    assert contenido and nombre.endswith(".csv")
    monkeypatch.undo()
    registro = servicio.listar_registro(pid)
    assert registro["fallo_registro"]
    assert "no se ha perdido" in registro["fallo_registro"]
    # Marca con el registro roto: no se da por confirmada y no
    # deja línea de actividad afirmando lo que no ocurrió.
    monkeypatch.setattr(
        servicio.repo, "guardar_hecho_registro", roto)
    with pytest.raises(ValueError, match="no se ha dado por guardada"):
        servicio.confirmar_marcas_personales(pid, {
            "marcas": [{"columna": "documento",
                        "estado": "personal"}],
            "confirmar_ensenar": False})
    monkeypatch.undo()
    assert servicio.listar_marcas_personales(pid)["marcas"] == []
    actividad = [
        h["texto"] for h in
        servicio.repo.listar_actividad(pid, limite=100)]
    assert not any("Marca de personales" in t for t in actividad)


def test_p15_hecho_corrupto_no_tumba_la_lista(entorno):
    servicio, _reloj, tmp = entorno
    pid = _proyecto(servicio)
    servicio.registrar_hecho_registro(
        "marca_personal", "Hecho bueno.", proyecto_id=pid)
    with sqlite3.connect(tmp / "f7g2.db") as conexion:
        conexion.execute(
            "INSERT INTO registro (fecha, actor_tipo, tipo, texto,"
            " proyecto_id, resultado, detalle_json) VALUES"
            " ('no-es-fecha', '???', 'tipo_raro',"
            " '600000001 secreto', ?, '???', 'no-json')", (pid,))
        conexion.commit()
    registro = servicio.listar_registro(pid)
    assert registro["total"] == 2
    corrupto = next(
        h for h in registro["hechos"] if h["corrupto"])
    assert corrupto["tipo"] == "no_entendido"
    assert corrupto["fecha"] is None
    assert "no se entiende" in corrupto["texto"]
    assert "600000001" not in json.dumps(registro)
    assert any(
        h["texto"] == "Hecho bueno."
        for h in registro["hechos"])


def test_p16_borrar_proyecto_y_cuenta(servidor, entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    servicio.registrar_hecho_registro(
        "marca_personal", "Hecho del proyecto.", proyecto_id=pid)
    servicio.borrar_proyecto(pid)
    servicio.purgar_proyecto(pid)
    registro = servicio.listar_registro()
    assert _tipos(registro) == ["proyecto_borrado"]
    assert registro["hechos"][0]["quien"] == "este equipo"

    gestor, _app, clientes = servidor
    sofia, cab_sofia = clientes["sofia.admin@ejemplo.invalid"]
    carmen, cab_carmen = clientes["carmen@ejemplo.invalid"]
    carmen.post("/api/proyectos", headers=cab_carmen,
                json={"nombre": "Ventas de ejemplo F7"})
    cuenta_carmen = gestor.cuenta_por_correo(
        "carmen@ejemplo.invalid")
    carpeta = gestor.carpeta_cuenta(cuenta_carmen.id)
    respuesta = sofia.post(
        "/api/admin/cuentas/accion", headers=cab_sofia, json={
            "correo": "carmen@ejemplo.invalid", "rol": "borrar"})
    assert respuesta.status_code == 200, respuesta.text
    assert not carpeta.exists()
    admin = sofia.get("/api/admin/registro").json()["hechos"]
    de_carmen = [
        h for h in admin
        if h["objetivo_correo"] == "carmen@ejemplo.invalid"]
    # Solo quedan hechos de administración que la nombran.
    assert de_carmen
    assert all(
        h["tipo"] == "administracion_cuenta" for h in de_carmen)
    assert any("Cuenta borrada" in h["texto"] for h in de_carmen)
    assert all(
        h["quien"] == "sofia.admin@ejemplo.invalid"
        for h in de_carmen)


def test_p17_copia_lleva_registro_y_restaurar_lo_devuelve(servidor):
    gestor, _app, clientes = servidor
    carmen, cab_carmen = clientes["carmen@ejemplo.invalid"]
    cuenta = gestor.cuenta_por_correo("carmen@ejemplo.invalid")
    servicio = gestor.servicio_de(cuenta)
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    with con_actor_registro(actor_cuenta(
            cuenta.id, cuenta.correo, cuenta.rol)):
        servicio.confirmar_marcas_personales(pid, {
            "marcas": [{"columna": "contacto_principal",
                        "estado": "personal"}],
            "confirmar_ensenar": False})
    copia = carmen.get("/api/cuenta/copia").content
    # Hecho posterior a la copia: no debe volver al restaurar.
    with con_actor_registro(actor_cuenta(
            cuenta.id, cuenta.correo, cuenta.rol)):
        servicio.exportar_panel_datos(
            pid, panel["id"], formato_datos="csv",
            titulo="Resumen F7")
    assert "exportacion" in _tipos(servicio.listar_registro(pid))
    restaurada = carmen.post(
        "/api/cuenta/restaurar", headers=cab_carmen,
        files={"archivo": ("copia.zip", copia)})
    assert restaurada.status_code == 200, restaurada.text
    servicio = gestor.servicio_de(cuenta)
    registro = servicio.listar_registro(pid)
    assert _tipos(registro) == ["marca_personal"]
    # El hecho de la restauración queda registrado al terminar.
    assert "copia_restaurada" in _tipos(servicio.listar_registro())


def test_p18_volumen_5000_acotado_declarado(entorno):
    servicio, _reloj, tmp = entorno
    pid = _proyecto(servicio)
    with sqlite3.connect(tmp / "f7g2.db") as conexion:
        conexion.executemany(
            "INSERT INTO registro (fecha, actor_tipo, tipo, texto,"
            " proyecto_id, resultado, detalle_json) VALUES"
            " (?, 'este_equipo', 'marca_personal', ?, ?, 'hecho',"
            " '{}')",
            [(AHORA.isoformat(), f"Hecho {n}.", pid)
             for n in range(5000)])
        conexion.commit()
    registro = servicio.listar_registro(pid)
    assert registro["total"] == 5000
    assert registro["ensenados"] == 200
    assert registro["hay_mas"] is True
    assert registro["hechos"][0]["texto"] == "Hecho 4999."
    pagina = servicio.listar_registro(
        pid, limite=200, desplazamiento=4800)
    assert pagina["ensenados"] == 200
    assert pagina["hay_mas"] is False
    assert pagina["hechos"][-1]["texto"] == "Hecho 0."


def test_version_migracion_e_interfaz(entorno):
    servicio, _reloj, tmp = entorno
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    assert "Quién: " in HTML
    with sqlite3.connect(tmp / "f7g2.db") as conexion:
        tablas = {fila[0] for fila in conexion.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        columnas_actividad = [fila[1] for fila in conexion.execute(
            "PRAGMA table_info(actividad)")]
        columnas_registro = [fila[1] for fila in conexion.execute(
            "PRAGMA table_info(registro)")]
        revision = conexion.execute(
            "SELECT version_num FROM alembic_version").fetchone()[0]
    assert "registro" in tablas
    assert "actor_correo" in columnas_actividad
    assert "ip" not in columnas_registro
    assert revision == "0027"  # head actual (0027 destino version, G2.2)
    assert servicio is not None


def test_correccion_p11_carga_una_sola_vez_firmada(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    historial = servicio.historial_proyecto(pid)
    # La carga sale una vez, firmada; su actividad gemela no.
    assert len(historial["cargas"]) == 1
    assert historial["cargas"][0]["fuente"] == "ventas-ejemplo.csv"
    assert historial["cargas"][0]["num_filas"] == 6
    assert historial["cargas"][0]["quien"] == "este equipo"
    assert not [
        h for h in historial["actividad"]
        if "subida con" in h["texto"]]
    # Recargar: otra carga, también una sola vez y firmada.
    servicio.recargar_fuente(
        pid, servicio.repo.listar_fuentes(pid)[0].id,
        "ventas-ejemplo.csv", CSV)
    historial = servicio.historial_proyecto(pid)
    assert len(historial["cargas"]) == 2
    assert all(c["quien"] == "este equipo"
               for c in historial["cargas"])
    assert not [
        h for h in historial["actividad"]
        if "vuelta a cargar" in h["texto"]]


def test_correccion_p14_actividad_y_registro_llenos_no_pierden_exportacion(
        entorno, monkeypatch):
    import errno as _errno

    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)

    def sin_espacio(*_args, **_kwargs):
        raise OSError(_errno.ENOSPC, "database or disk is full")

    monkeypatch.setattr(
        servicio.repo, "registrar_actividad", sin_espacio)
    monkeypatch.setattr(
        servicio.repo, "guardar_hecho_registro", sin_espacio)
    contenido, nombre, _mime = servicio.exportar_panel_html(
        pid, panel["id"], titulo="Resumen F7")
    assert contenido and nombre.endswith(".html")
    monkeypatch.undo()
    registro = servicio.listar_registro(pid)
    assert registro["fallo_registro"]
    assert "no se ha" in registro["fallo_registro"]


def test_correccion_p17_restauracion_cuenta_una_vez(servidor):
    _gestor, _app, clientes = servidor
    carmen, cab_carmen = clientes["carmen@ejemplo.invalid"]
    carmen.post(
        "/api/proyectos", headers=cab_carmen,
        json={"nombre": "Ventas de ejemplo F7"})
    copia = carmen.get("/api/cuenta/copia").content
    for _vez in range(2):
        restaurada = carmen.post(
            "/api/cuenta/restaurar", headers=cab_carmen,
            files={"archivo": ("copia.zip", copia)})
        assert restaurada.status_code == 200, restaurada.text
    registro = carmen.get("/api/registro").json()
    exitos = [
        h for h in registro["hechos"]
        if h["tipo"] == "copia_restaurada"
        and h["resultado"] == "hecho"]
    # Dos restauraciones distintas cuentan dos; ninguna, dos veces.
    assert len(exitos) == 2
    assert len({
        h["detalle"]["hecho_id"] for h in exitos}) == 2


def test_correccion_p1_p7_probar_y_copia_local(entorno, servidor):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    servicio.crear_panel_arranque(pid)
    cliente = TestClient(crear_app(servicio))
    copia = cliente.get("/api/copia")
    assert copia.status_code == 200, copia.text
    manifiesto = json.loads(zipfile.ZipFile(
        io.BytesIO(copia.content)).read("manifiesto.json"))
    assert manifiesto["correo"] == "este equipo"
    assert manifiesto["cuenta_id"] is None
    prueba = cliente.post(
        "/api/copia/probar",
        files={"archivo": ("copia.zip", copia.content)})
    assert prueba.status_code == 200, prueba.text
    assert prueba.json()["probada"] is True
    assert prueba.json()["proyectos"] == 1
    assert prueba.json()["paneles"] == 1
    mala = cliente.post(
        "/api/copia/probar",
        files={"archivo": ("copia.zip", b"no es un zip")})
    assert mala.status_code >= 400
    # Lo vivo intacto y hechos firmados «este equipo».
    assert servicio.listar_proyectos()[0]["id"] == pid
    registro = cliente.get("/api/registro").json()
    probadas = [
        h for h in registro["hechos"] if h["tipo"] == "copia_probada"]
    assert {h["resultado"] for h in probadas} == {"hecho", "fallo"}
    assert all(h["quien"] == "este equipo" for h in probadas)
    assert "copia_descargada" in _tipos(registro)
    # En servidor, probar la copia de la cuenta también registra.
    _gestor, _app, clientes = servidor
    carmen, cab_carmen = clientes["carmen@ejemplo.invalid"]
    copia_cuenta = carmen.get("/api/cuenta/copia").content
    prueba_cuenta = carmen.post(
        "/api/cuenta/copia/probar", headers=cab_carmen,
        files={"archivo": ("copia.zip", copia_cuenta)})
    assert prueba_cuenta.status_code == 200, prueba_cuenta.text
    registro_cuenta = carmen.get("/api/registro").json()
    probada = next(
        h for h in registro_cuenta["hechos"]
        if h["tipo"] == "copia_probada")
    assert probada["quien"] == "carmen@ejemplo.invalid"
    assert probada["resultado"] == "hecho"


def test_correccion_p6_restablecer_contrasena_firmado(servidor):
    gestor, _app, clientes = servidor
    sofia, cab_sofia = clientes["sofia.admin@ejemplo.invalid"]
    carmen, cab_carmen = clientes["carmen@ejemplo.invalid"]
    javier, cab_javier = clientes["javier@ejemplo.invalid"]
    nueva = "frase restablecida segura"
    # Una usuaria sin admin no restablece nada.
    denegado = javier.post(
        "/api/admin/cuentas/restablecer-contrasena",
        headers=cab_javier, json={
            "correo": "carmen@ejemplo.invalid",
            "contrasena": nueva})
    assert denegado.status_code == 403
    hecho = sofia.post(
        "/api/admin/cuentas/restablecer-contrasena",
        headers=cab_sofia, json={
            "correo": "carmen@ejemplo.invalid",
            "contrasena": nueva})
    assert hecho.status_code == 200, hecho.text
    # Sesiones de Carmen cerradas; entra con la nueva, no con la vieja.
    assert carmen.get("/api/registro").status_code == 401
    assert carmen.post("/api/cuenta/login", json={
        "correo": "carmen@ejemplo.invalid",
        "contrasena": CONTRASENA}).status_code == 401
    entrada = carmen.post("/api/cuenta/login", json={
        "correo": "carmen@ejemplo.invalid", "contrasena": nueva})
    assert entrada.status_code == 200, entrada.text
    registro = carmen.get("/api/registro").json()
    restablecida = next(
        h for h in registro["hechos"]
        if h["tipo"] == "contrasena_restablecida")
    assert restablecida["quien"] == "sofia.admin@ejemplo.invalid"
    assert restablecida["objetivo_correo"] == (
        "carmen@ejemplo.invalid")
    assert nueva not in json.dumps(registro)
    # Javier no ve el hecho de Carmen.
    registro_javier = javier.get("/api/registro").json()
    assert "contrasena_restablecida" not in _tipos(registro_javier)
    # CLI local: firma «administración local».
    gestor.restablecer_contrasena_local(
        "javier@ejemplo.invalid", "otra frase restablecida")
    registro_admin = sofia.get("/api/admin/registro").json()
    de_cli = [
        h for h in registro_admin["hechos"]
        if h["tipo"] == "contrasena_restablecida"
        and h["quien"] == "administración local"]
    assert len(de_cli) == 1
    assert "otra frase restablecida" not in json.dumps(registro_admin)


def test_correccion_p16_restablecer_se_conserva_al_borrar_cuenta(
        servidor):
    # Re-QA 0.11.185, P16: contrasena_restablecida es
    # administración que nombra a la cuenta (P6) y debe quedar
    # al borrarla, como administracion_cuenta; lo propio se va.
    gestor, app, clientes = servidor
    sofia, cab_sofia = clientes["sofia.admin@ejemplo.invalid"]
    carmen, _cab_vieja = clientes["carmen@ejemplo.invalid"]
    javier, _cab_javier = clientes["javier@ejemplo.invalid"]
    id_carmen = gestor.cuenta_por_correo(
        "carmen@ejemplo.invalid").id
    # Administración sobre Carmen: cuota, restablecer por panel
    # y restablecer por CLI local.
    assert sofia.post(
        "/api/admin/cuentas/accion", headers=cab_sofia, json={
            "correo": "carmen@ejemplo.invalid", "cuota_mb": 50}
    ).status_code == 200
    assert sofia.post(
        "/api/admin/cuentas/restablecer-contrasena",
        headers=cab_sofia, json={
            "correo": "carmen@ejemplo.invalid",
            "contrasena": "frase restablecida panel"}
    ).status_code == 200
    gestor.restablecer_contrasena_local(
        "carmen@ejemplo.invalid", "frase restablecida local")
    # Hechos propios de Carmen: entrar, copia, cambiar su
    # contraseña y un acceso fallido que la nombra.
    entrada = carmen.post("/api/cuenta/login", json={
        "correo": "carmen@ejemplo.invalid",
        "contrasena": "frase restablecida local"})
    assert entrada.status_code == 200, entrada.text
    cab_carmen = {"X-CSRF-Token": entrada.json()["csrf"]}
    assert carmen.get("/api/cuenta/copia").status_code == 200
    assert carmen.post(
        "/api/cuenta/contrasena", headers=cab_carmen, json={
            "actual": "frase restablecida local",
            "nueva": "frase cambiada por carmen"}
    ).status_code == 200
    assert TestClient(app).post("/api/cuenta/login", json={
        "correo": "carmen@ejemplo.invalid",
        "contrasena": "frase que no es"}).status_code == 401
    # Vecino: Carmen, ya admin, administra a Javier; esos hechos
    # nombran a Javier y son su historial de administración.
    assert sofia.post(
        "/api/admin/cuentas/accion", headers=cab_sofia, json={
            "correo": "carmen@ejemplo.invalid", "rol": "admin"}
    ).status_code == 200
    assert carmen.post(
        "/api/admin/cuentas/restablecer-contrasena",
        headers=cab_carmen, json={
            "correo": "javier@ejemplo.invalid",
            "contrasena": "frase de javier restablecida"}
    ).status_code == 200
    assert carmen.post(
        "/api/admin/cuentas/accion", headers=cab_carmen, json={
            "correo": "javier@ejemplo.invalid", "cuota_mb": 60}
    ).status_code == 200
    # Sofía borra a Carmen.
    assert sofia.post(
        "/api/admin/cuentas/accion", headers=cab_sofia, json={
            "correo": "carmen@ejemplo.invalid", "rol": "borrar"}
    ).status_code == 200
    admin = sofia.get("/api/admin/registro").json()["hechos"]
    de_carmen = [
        h for h in admin
        if h["objetivo_correo"] == "carmen@ejemplo.invalid"]
    # Solo administración que la nombra: cuota, rol y borrada,
    # más los dos restablecimientos firmados por quien los hizo.
    assert {h["tipo"] for h in de_carmen} == {
        "administracion_cuenta", "contrasena_restablecida"}
    restablecidas = [
        h for h in de_carmen
        if h["tipo"] == "contrasena_restablecida"]
    assert {h["quien"] for h in restablecidas} == {
        "sofia.admin@ejemplo.invalid", "administración local"}
    assert any("Cuenta borrada" in h["texto"] for h in de_carmen)
    for propio in (
            "cuenta_creada", "acceso_entrada", "acceso_fallo",
            "contrasena_cambiada", "copia_descargada"):
        assert propio not in _tipos({"hechos": de_carmen})
    # Lo que Carmen administró sobre Javier queda, firmado por
    # ella, y Javier lo sigue viendo en su registro.
    firmados_carmen = [
        h for h in admin
        if h["quien"] == "carmen@ejemplo.invalid"]
    assert {h["tipo"] for h in firmados_carmen} == {
        "administracion_cuenta", "contrasena_restablecida"}
    assert all(
        h["objetivo_correo"] == "javier@ejemplo.invalid"
        for h in firmados_carmen)
    entrada_javier = javier.post("/api/cuenta/login", json={
        "correo": "javier@ejemplo.invalid",
        "contrasena": "frase de javier restablecida"})
    assert entrada_javier.status_code == 200, entrada_javier.text
    de_javier = javier.get("/api/registro").json()["hechos"]
    assert any(
        h["tipo"] == "contrasena_restablecida"
        and h["quien"] == "carmen@ejemplo.invalid"
        for h in de_javier)
    # En crudo central tampoco queda hecho propio de Carmen ni
    # ninguna de las contraseñas usadas.
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        filas = conexion.execute(
            "SELECT tipo FROM registro WHERE actor_cuenta_id = ?"
            " OR objetivo_cuenta_id = ?",
            (id_carmen, id_carmen)).fetchall()
        crudo = repr(conexion.execute(
            "SELECT * FROM registro").fetchall())
    assert {fila[0] for fila in filas} == {
        "administracion_cuenta", "contrasena_restablecida"}
    for contrasena in (
            "frase restablecida panel", "frase restablecida local",
            "frase cambiada por carmen", "frase que no es",
            "frase de javier restablecida", "scrypt$"):
        assert contrasena not in crudo


def test_correccion3_p10_admin_solo_accesos_y_administracion(servidor):
    # Re-QA 0.11.186, P10 defecto: administración veía copia,
    # probar, restaurar y cambio de contraseña de Carmen. D6 A:
    # lo suyo entero y, de las demás, solo accesos y
    # administración de cuentas.
    gestor, app, clientes = servidor
    sofia, cab_sofia = clientes["sofia.admin@ejemplo.invalid"]
    carmen, cab_carmen = clientes["carmen@ejemplo.invalid"]
    # Administración sobre otras: cuota a Carmen, cuenta nueva y
    # restablecer a Javier por panel y por CLI local.
    assert sofia.post(
        "/api/admin/cuentas/accion", headers=cab_sofia, json={
            "correo": "carmen@ejemplo.invalid", "cuota_mb": 50}
    ).status_code == 200
    assert sofia.post(
        "/api/admin/cuentas", headers=cab_sofia, json={
            "correo": "nueva@ejemplo.invalid",
            "contrasena": CONTRASENA, "rol": "usuario"}
    ).status_code == 201
    assert sofia.post(
        "/api/admin/cuentas/restablecer-contrasena",
        headers=cab_sofia, json={
            "correo": "javier@ejemplo.invalid",
            "contrasena": "frase de javier restablecida"}
    ).status_code == 200
    gestor.restablecer_contrasena_local(
        "javier@ejemplo.invalid", "otra frase de javier")
    # Lo propio de Sofía: su copia sí va en su registro admin.
    assert sofia.get("/api/cuenta/copia").status_code == 200
    # Hechos propios de Carmen: copia, probar (buena y mala),
    # restaurar (rechazada y buena) y cambio de contraseña.
    copia = carmen.get("/api/cuenta/copia")
    assert copia.status_code == 200
    assert carmen.post(
        "/api/cuenta/copia/probar", headers=cab_carmen,
        files={"archivo": ("copia.zip", copia.content)}
    ).status_code == 200
    assert carmen.post(
        "/api/cuenta/copia/probar", headers=cab_carmen,
        files={"archivo": ("copia.zip", b"no es un zip")}
    ).status_code >= 400
    assert carmen.post(
        "/api/cuenta/restaurar", headers=cab_carmen,
        files={"archivo": ("copia.zip", b"no es un zip")}
    ).status_code >= 400
    assert carmen.post(
        "/api/cuenta/restaurar", headers=cab_carmen,
        files={"archivo": ("copia.zip", copia.content)}
    ).status_code == 200
    assert carmen.post(
        "/api/cuenta/contrasena", headers=cab_carmen, json={
            "actual": CONTRASENA,
            "nueva": "otra frase larga y segura"}
    ).status_code == 200
    # Accesos de Carmen: fallo, salida y entrada.
    assert TestClient(app).post("/api/cuenta/login", json={
        "correo": "carmen@ejemplo.invalid",
        "contrasena": "frase que no es"}).status_code == 401
    assert carmen.post(
        "/api/cuenta/logout", headers=cab_carmen
    ).status_code == 200
    entrada = carmen.post("/api/cuenta/login", json={
        "correo": "carmen@ejemplo.invalid",
        "contrasena": "otra frase larga y segura"})
    assert entrada.status_code == 200, entrada.text
    # Tipo no entendido ajeno sembrado: tampoco se ve desde admin.
    cuenta_carmen = gestor.cuenta_por_correo(
        "carmen@ejemplo.invalid")
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        conexion.execute(
            "INSERT INTO registro (fecha, actor_tipo,"
            " actor_cuenta_id, actor_correo, tipo, texto,"
            " objetivo_cuenta_id, objetivo_correo, resultado,"
            " detalle_json) VALUES (?, 'cuenta', ?,"
            " 'carmen@ejemplo.invalid', 'tipo_raro',"
            " 'Hecho raro de Carmen.', ?,"
            " 'carmen@ejemplo.invalid', 'hecho', '{}')",
            (datetime.now(UTC).isoformat(), cuenta_carmen.id,
             cuenta_carmen.id))
        conexion.commit()
    admin = sofia.get("/api/admin/registro").json()
    hechos = admin["hechos"]
    assert admin["total"] == len(hechos) == admin["ensenados"]
    de_carmen = [
        h for h in hechos
        if h["quien"] == "carmen@ejemplo.invalid"]
    # De Carmen solo accesos; nada de copia/contraseña/creación.
    assert {h["tipo"] for h in de_carmen} == {
        "acceso_entrada", "acceso_salida"}
    for ajeno in (
            "copia_descargada", "copia_probada", "copia_restaurada",
            "contrasena_cambiada", "cuenta_creada", "no_entendido"):
        assert not [
            h for h in hechos if h["tipo"] == ajeno
            and h["quien"] != "sofia.admin@ejemplo.invalid"], ajeno
    assert "Hecho raro de Carmen" not in json.dumps(admin)
    # Sí: fallo que la nombra y administración sobre ella/otras.
    assert any(
        h["tipo"] == "acceso_fallo"
        and h["objetivo_correo"] == "carmen@ejemplo.invalid"
        for h in hechos)
    assert any(
        h["tipo"] == "administracion_cuenta"
        and h["quien"] == "sofia.admin@ejemplo.invalid"
        and h["objetivo_correo"] == "carmen@ejemplo.invalid"
        for h in hechos)
    assert any(
        h["tipo"] == "administracion_cuenta"
        and h["objetivo_correo"] == "nueva@ejemplo.invalid"
        for h in hechos)
    restablecidas = [
        h for h in hechos
        if h["tipo"] == "contrasena_restablecida"]
    assert {h["quien"] for h in restablecidas} == {
        "sofia.admin@ejemplo.invalid", "administración local"}
    # Lo suyo de Sofía entero: su copia y su cuenta creada.
    de_sofia = {
        h["tipo"] for h in hechos
        if h["quien"] == "sofia.admin@ejemplo.invalid"}
    assert {"copia_descargada", "cuenta_creada"} <= de_sofia
    # La dueña sí ve lo suyo entero, corrupto incluido como aviso.
    propio = carmen.get("/api/registro").json()
    for esperado in (
            "copia_descargada", "copia_probada", "copia_restaurada",
            "contrasena_cambiada", "cuenta_creada"):
        assert esperado in _tipos(propio), esperado
    assert any(h["corrupto"] for h in propio["hechos"])


def test_correccion3_p13_frase_fusionada_fiel(servidor):
    # Re-QA 0.11.186, P13 parcial: la frase de la vista
    # fusionada decía el desde del proyecto y callaba los
    # podados centrales; campos y frase deben decir lo mismo.
    from zoneinfo import ZoneInfo

    gestor, _app, clientes = servidor
    carmen, _cab = clientes["carmen@ejemplo.invalid"]
    cuenta = gestor.cuenta_por_correo("carmen@ejemplo.invalid")
    servicio = gestor.servicio_de(cuenta)
    # Hecho propio de hoy: el desde propio es hoy.
    with con_actor_registro(actor_cuenta(
            cuenta.id, cuenta.correo, cuenta.rol)):
        servicio.registrar_hecho_registro(
            "marca_personal", "Hecho propio de hoy.")
    ahora = datetime.now(UTC)
    hace_11_meses = ahora - timedelta(days=335)
    hace_mas_de_12 = ahora - timedelta(days=400)
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        for fecha, texto in (
                (hace_11_meses, "Entrada de hace 11 meses."),
                (hace_mas_de_12, "Entrada de hace más de 12 meses.")):
            conexion.execute(
                "INSERT INTO registro (fecha, actor_tipo,"
                " actor_cuenta_id, actor_correo, tipo, texto,"
                " objetivo_cuenta_id, objetivo_correo, resultado,"
                " detalle_json) VALUES (?, 'cuenta', ?,"
                " 'carmen@ejemplo.invalid', 'acceso_entrada', ?,"
                " ?, 'carmen@ejemplo.invalid', 'hecho', '{}')",
                (fecha.isoformat(), cuenta.id, texto, cuenta.id))
        conexion.commit()
    registro = carmen.get("/api/registro").json()
    # El de >12 meses se poda al mirar y se declara en campo y
    # frase; el de 11 meses queda y manda en el desde.
    assert registro["purgados"] == 1
    assert "se han podado 1 hechos" in registro["declaracion"]
    assert registro["desde"].startswith(
        hace_11_meses.date().isoformat())
    dia = hace_11_meses.astimezone(
        ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y")
    assert f"Hay registro desde el {dia}" in registro["declaracion"]
    textos = [h["texto"] for h in registro["hechos"]]
    assert "Entrada de hace 11 meses." in textos
    assert "Entrada de hace más de 12 meses." not in textos
    # Segunda mirada: nada que podar y la frase ya no lo dice,
    # con el mismo desde.
    registro = carmen.get("/api/registro").json()
    assert registro["purgados"] == 0
    assert "se han podado" not in registro["declaracion"]
    assert f"Hay registro desde el {dia}" in registro["declaracion"]


def test_correccion3_p17_copia_con_hecho_corrupto_restaura(
        servidor, entorno):
    # Re-QA 0.11.186, P17 parcial: una copia con un hecho
    # corrupto del registro dentro se rechazaba entera y el
    # proyecto no volvía. Restaura, y el hecho se enseña como
    # aviso en su hueco (P15); otro JSON roto sigue rechazando.
    gestor, _app, clientes = servidor
    carmen, cab_carmen = clientes["carmen@ejemplo.invalid"]
    cuenta = gestor.cuenta_por_correo("carmen@ejemplo.invalid")
    servicio = gestor.servicio_de(cuenta)
    pid = _proyecto(servicio)
    with con_actor_registro(actor_cuenta(
            cuenta.id, cuenta.correo, cuenta.rol)):
        servicio.confirmar_marcas_personales(pid, {
            "marcas": [{"columna": "contacto_principal",
                        "estado": "personal"}],
            "confirmar_ensenar": False})
    ruta_base = gestor.carpeta_cuenta(cuenta.id) / "etlmaster.db"
    with sqlite3.connect(ruta_base) as conexion:
        conexion.execute(
            "INSERT INTO registro (fecha, actor_tipo, tipo, texto,"
            " proyecto_id, resultado, detalle_json) VALUES"
            " (?, 'cuenta', 'tipo_raro', '600000001 secreto', ?,"
            " '???', 'no-json')",
            (datetime.now(UTC).isoformat(), pid))
        conexion.commit()
    copia = carmen.get("/api/cuenta/copia")
    assert copia.status_code == 200, copia.text
    # Probarla también pasa: misma validación que restaurar.
    prueba = carmen.post(
        "/api/cuenta/copia/probar", headers=cab_carmen,
        files={"archivo": ("copia.zip", copia.content)})
    assert prueba.status_code == 200, prueba.text
    # Destino sin proyecto: borrado del todo antes de restaurar.
    servicio.borrar_proyecto(pid)
    servicio.purgar_proyecto(pid)
    assert carmen.get(
        f"/api/proyectos/{pid}/registro").status_code == 404
    restaurada = carmen.post(
        "/api/cuenta/restaurar", headers=cab_carmen,
        files={"archivo": ("copia.zip", copia.content)})
    assert restaurada.status_code == 200, restaurada.text
    # El proyecto vuelve con su registro tal cual hasta la copia.
    registro = carmen.get(f"/api/proyectos/{pid}/registro")
    assert registro.status_code == 200
    hechos = registro.json()["hechos"]
    assert "marca_personal" in _tipos(registro.json())
    corrupto = next(h for h in hechos if h["corrupto"])
    assert corrupto["tipo"] == "no_entendido"
    assert "no se entiende" in corrupto["texto"]
    assert "600000001" not in registro.text
    # Vecino: JSON roto del proyecto (nodos) sigue rechazando
    # la copia y lo vivo queda intacto.
    with zipfile.ZipFile(io.BytesIO(copia.content)) as archivo:
        entradas = {
            nombre: archivo.read(nombre)
            for nombre in archivo.namelist()}
    ruta_rota = gestor.carpeta_cuenta(cuenta.id) / "rota.db"
    ruta_rota.write_bytes(entradas["etlmaster.db"])
    with sqlite3.connect(ruta_rota) as conexion:
        conexion.execute(
            "UPDATE nodos SET parametros_json = 'no-json'")
        conexion.commit()
        # Sin checkpoint el cambio vive en el -wal y no viajaría
        # en el ZIP: la copia seguiría sana sin querer.
        conexion.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conexion.execute("PRAGMA journal_mode = DELETE")
    entradas["etlmaster.db"] = ruta_rota.read_bytes()
    ruta_rota.unlink()
    for sufijo in ("-wal", "-shm"):
        Path(f"{ruta_rota}{sufijo}").unlink(missing_ok=True)
    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w", zipfile.ZIP_DEFLATED) as zip_roto:
        for nombre, datos in entradas.items():
            zip_roto.writestr(nombre, datos)
    rechazada = carmen.post(
        "/api/cuenta/restaurar", headers=cab_carmen,
        files={"archivo": ("copia.zip", bufer.getvalue())})
    assert rechazada.status_code == 422, rechazada.text
    assert carmen.get(
        f"/api/proyectos/{pid}/registro").status_code == 200
    # En local, probar la copia con el mismo corrupto también
    # pasa (misma validación, «este equipo»).
    servicio_local, _reloj, tmp = entorno
    pid_local = _proyecto(servicio_local)
    with sqlite3.connect(tmp / "f7g2.db") as conexion:
        conexion.execute(
            "INSERT INTO registro (fecha, actor_tipo, tipo, texto,"
            " proyecto_id, resultado, detalle_json) VALUES"
            " (?, 'este_equipo', 'tipo_raro', '600000001 secreto',"
            " ?, '???', 'no-json')",
            (datetime.now(UTC).isoformat(), pid_local))
        conexion.commit()
    cliente = TestClient(crear_app(servicio_local))
    copia_local = cliente.get("/api/copia")
    assert copia_local.status_code == 200, copia_local.text
    prueba_local = cliente.post(
        "/api/copia/probar",
        files={"archivo": ("copia.zip", copia_local.content)})
    assert prueba_local.status_code == 200, prueba_local.text
    assert prueba_local.json()["proyectos"] == 1


def test_correccion4_p11_ejecucion_historial_con_quien(entorno):
    # Re-QA 0.11.187, P11 parcial: la ejecución del historial no
    # llevaba quién aunque la actividad gemela firmada existía;
    # se filtraba para no duplicar y la firma se perdía.
    servicio, _reloj, tmp = entorno
    pid = _proyecto(servicio)
    historial = servicio.historial_proyecto(pid)
    assert len(historial["ejecuciones"]) == 1
    assert historial["ejecuciones"][0]["quien"] == "este equipo"
    resumen = historial["ejecuciones"][0]["resumen"]
    assert resumen
    assert not [
        h for h in historial["actividad"] if h["texto"] == resumen]
    # Otra ejecución en el mismo instante y con el mismo resumen,
    # firmada por Carmen: cada una conserva su firma una a una y
    # ninguna actividad gemela se repite ni se pierde de más.
    with con_actor_registro(actor_cuenta(
            "cuenta-carmen", "carmen@ejemplo.invalid", "usuario")):
        servicio.ejecutar_transformacion(pid)
    historial = servicio.historial_proyecto(pid)
    assert len(historial["ejecuciones"]) == 2
    assert {e["quien"] for e in historial["ejecuciones"]} == {
        "este equipo", "carmen@ejemplo.invalid"}
    assert not [
        h for h in historial["actividad"] if h["texto"] == resumen]
    # Gemela antigua sin firma: «sin registrar quién», sin
    # inventarla; y sin gemela, lo mismo.
    with sqlite3.connect(tmp / "f7g2.db") as conexion:
        conexion.execute(
            "UPDATE actividad SET actor_tipo = NULL,"
            " actor_cuenta_id = NULL, actor_correo = NULL,"
            " actor_rol = NULL WHERE texto = ?", (resumen,))
        conexion.commit()
    historial = servicio.historial_proyecto(pid)
    assert {e["quien"] for e in historial["ejecuciones"]} == {
        "sin registrar quién"}
    with sqlite3.connect(tmp / "f7g2.db") as conexion:
        conexion.execute(
            "DELETE FROM actividad WHERE texto = ?", (resumen,))
        conexion.commit()
    historial = servicio.historial_proyecto(pid)
    assert {e["quien"] for e in historial["ejecuciones"]} == {
        "sin registrar quién"}
    # La interfaz pinta el quién también en la ejecución, como
    # ya hacía en carga y actividad.
    assert HTML.count(
        'if (d.quien) partes.push("Quién: " + d.quien);') == 2


def test_correccion4_p15_detalle_corrupto_aviso_en_su_hueco(
        entorno, servidor):
    # Re-QA 0.11.187, P15 parcial: un hecho con detalle_json
    # roto salía como hecho normal (corrupto=false, detalle {}
    # en silencio) en vez de aviso en su hueco.
    servicio, _reloj, tmp = entorno
    pid = _proyecto(servicio)
    servicio.registrar_hecho_registro(
        "marca_personal", "Hecho bueno.", proyecto_id=pid,
        detalle={"formato": "csv"})
    with sqlite3.connect(tmp / "f7g2.db") as conexion:
        for detalle_crudo in (
                "{esto no es json", "[1, 2]", '"texto suelto"', ""):
            conexion.execute(
                "INSERT INTO registro (fecha, actor_tipo, tipo,"
                " texto, proyecto_id, resultado, detalle_json)"
                " VALUES (?, 'este_equipo', 'marca_personal',"
                " 'Hecho con detalle roto.', ?, 'hecho', ?)",
                (AHORA.isoformat(), pid, detalle_crudo))
        conexion.commit()
    registro = servicio.listar_registro(pid)
    corruptos = [h for h in registro["hechos"] if h["corrupto"]]
    assert len(corruptos) == 4
    for corrupto in corruptos:
        assert corrupto["tipo"] == "no_entendido"
        assert corrupto["fecha"] is not None
        assert "no se entiende" in corrupto["texto"]
        assert corrupto["detalle"] == {}
    assert "esto no es json" not in json.dumps(registro)
    bueno = next(
        h for h in registro["hechos"]
        if h["texto"] == "Hecho bueno.")
    assert bueno["corrupto"] is False
    assert bueno["detalle"] == {"formato": "csv"}
    # Registro central igual: un acceso ajeno con detalle roto
    # se enseña a administración como aviso sin texto crudo
    # (vecino P10) y a su dueña también.
    gestor, _app, clientes = servidor
    sofia, _cab_sofia = clientes["sofia.admin@ejemplo.invalid"]
    carmen, _cab_carmen = clientes["carmen@ejemplo.invalid"]
    cuenta_carmen = gestor.cuenta_por_correo(
        "carmen@ejemplo.invalid")
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        for tipo, detalle_crudo in (
                ("acceso_entrada", "{esto no es json"),
                ("acceso_salida", "[1, 2]")):
            conexion.execute(
                "INSERT INTO registro (fecha, actor_tipo,"
                " actor_cuenta_id, actor_correo, tipo, texto,"
                " objetivo_cuenta_id, objetivo_correo, resultado,"
                " detalle_json) VALUES (?, 'cuenta', ?,"
                " 'carmen@ejemplo.invalid', ?,"
                " 'Hecho central con detalle roto.', ?,"
                " 'carmen@ejemplo.invalid', 'hecho', ?)",
                (datetime.now(UTC).isoformat(), cuenta_carmen.id,
                 tipo, cuenta_carmen.id, detalle_crudo))
        conexion.commit()
    for vista in (sofia.get("/api/admin/registro").json(),
                  carmen.get("/api/registro").json()):
        corruptos = [
            h for h in vista["hechos"] if h["corrupto"]
            and h["quien"] == "carmen@ejemplo.invalid"]
        assert len(corruptos) == 2
        assert all(
            h["tipo"] == "no_entendido"
            and "no se entiende" in h["texto"]
            and h["detalle"] == {} for h in corruptos)
        assert "esto no es json" not in json.dumps(vista)
