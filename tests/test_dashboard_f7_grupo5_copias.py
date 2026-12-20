"""F7 Grupo 5: copias y restauración real (matriz 20, D7/D8/D10).

Copia también en local con el mismo formato que la de cuenta,
automática perezosa al abrir si la última supera 24 h con
retención 7 + una por semana hasta 4, sin cifrar con aviso y
permisos 0600/0700 declarados, restaurar de verdad en destino
limpio con cuentas a mano de la siembra F7 (total 1.000, Sevilla
550, Málaga 250, Córdoba 200, 6 pedidos), probar sin tocar lo
vivo, fechas verdaderas y `.etlmaster` con paneles y marcas sin
historia. Sin tocar Programar.
"""
import io
import json
import os
import sqlite3
import stat
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster import copias as copias_mod
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.servidor import GestorServidor

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
CONTRASENA = "frase larga y segura"
TOKEN_GOOGLE = "token-google-de-siembra-g5"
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


def _servicio(tmp_path, nombre="a.db", reloj=None):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/{nombre}")
    return Servicio(
        repo, retencion_cargas=0,
        reloj=reloj or (lambda: AHORA),
        datos_dir=tmp_path / f"datos-{nombre}")


def _proyecto(servicio, nombre="Ventas de ejemplo F7"):
    pid = servicio.crear_proyecto(nombre)["id"]
    servicio.subir_fuente(pid, "ventas-ejemplo.csv", CSV)
    flujo = servicio.obtener_flujo(pid)
    fuente = next(
        n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida_nodo = f"salida-{pid[:8]}"
    servicio.guardar_flujo(pid, list(flujo["nodos"]) + [{
        "id": salida_nodo, "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado",
        "parametros": {}, "x": 600, "y": 40}], [{
        "id": f"c-{pid[:8]}", "origen_id": fuente["id"],
        "destino_id": salida_nodo, "salida": "correcta",
        "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    return pid


def _sembrado(tmp_path, nombre="a.db", reloj=None):
    """Proyecto siembra con panel, marcas, foto y programación."""
    servicio = _servicio(tmp_path, nombre, reloj)
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.confirmar_marcas_personales(pid, {"marcas": [
        {"columna": "contacto_principal", "estado": "personal"},
        {"columna": "documento", "estado": "personal"}]})
    servicio.guardar_foto_panel(pid, panel["id"])
    servicio.crear_programacion(pid, {
        "nombre": "Ventas de cada mañana",
        "frecuencia": "diaria", "hora": "07:30"})
    return servicio, pid, panel


def _manifiesto(copia: bytes) -> dict:
    return json.loads(zipfile.ZipFile(
        io.BytesIO(copia)).read("manifiesto.json"))


def _cuentas_panel(servicio, pid, panel_id):
    """Cuentas a mano desde el detalle del panel: total y provincias."""
    foto = servicio.componer_foto_exportacion(pid, panel_id)
    filas = foto["detalle"]["filas"]
    por_provincia = {}
    for fila in filas:
        por_provincia[fila["provincia"]] = (
            por_provincia.get(fila["provincia"], 0) + fila["importe"])
    return {
        "total": sum(fila["importe"] for fila in filas),
        "pedidos": len(filas),
        "por_provincia": por_provincia,
        "texto": json.dumps(foto, ensure_ascii=False),
    }


@pytest.fixture()
def entorno(tmp_path):
    reloj = {"ahora": AHORA}
    servicio, pid, panel = _sembrado(
        tmp_path, reloj=lambda: reloj["ahora"])
    yield servicio, pid, panel, reloj, tmp_path
    servicio.detener_programador()
    servicio.repo.cerrar()


def test_p1_p2_p4_copia_local_manifiesto_y_aviso(entorno):
    servicio, _pid, _panel, _reloj, _tmp = entorno
    cliente = TestClient(crear_app(servicio))
    # El nombre lleva la fecha de hoy (reloj del equipo, no el de
    # la siembra): esperado dinámico, antes y después por si la
    # petición cruza la medianoche (G3.1 corrección, vecino F7).
    antes = datetime.now().strftime("%Y-%m-%d")
    respuesta = cliente.get("/api/copia")
    despues = datetime.now().strftime("%Y-%m-%d")
    assert respuesta.status_code == 200, respuesta.text
    nombre = respuesta.headers["content-disposition"]
    assert any(f"copia-etlmaster-{fecha}.zip" in nombre
               for fecha in {antes, despues})
    assert "Persona" not in nombre and "600000" not in nombre
    manifiesto = _manifiesto(respuesta.content)
    assert manifiesto["correo"] == "este equipo"
    assert manifiesto["cuenta_id"] is None
    assert manifiesto["version_app"] == __version__
    contenido = manifiesto["contenido"]
    assert contenido["proyectos"] == 1
    assert contenido["paneles"] == 1
    assert contenido["fotos_historicas"] == 1
    assert contenido["marcas_personales"] == 2
    assert contenido["registro"] >= 1
    assert set(manifiesto["huellas"]) == {"etlmaster.db"}
    assert "no va cifrada" in manifiesto["sin_cifrar"]
    assert "incluidas personas" in manifiesto["sin_cifrar"]
    assert "guárdala como una llave" in manifiesto["sin_cifrar"].lower() \
        or "Guárdala como una llave" in manifiesto["sin_cifrar"]
    # La tarjeta local existe con descargar/probar/restaurar.
    for id_ in ("tarjeta-copia-local", "descargar-copia-local",
                "probar-copia-local", "restaurar-copia-local",
                "copia-local-estado"):
        assert id_ in HTML


def test_p3_copia_sin_llaves_y_reconectar_declarado(entorno):
    servicio, _pid, _panel, _reloj, tmp = entorno
    datos = servicio.datos_dir
    datos.mkdir(parents=True, exist_ok=True)
    (datos / "google_token.json").write_text(
        json.dumps({"token": TOKEN_GOOGLE}), encoding="utf-8")
    (datos / "nota.txt").write_text("dato propio", encoding="utf-8")
    copia = servicio.copia_local()
    nombres = zipfile.ZipFile(io.BytesIO(copia)).namelist()
    assert "datos/nota.txt" in nombres
    assert not any("google_token" in n for n in nombres)
    assert TOKEN_GOOGLE.encode() not in copia
    assert CONTRASENA.encode() not in copia
    manifiesto = _manifiesto(copia)
    assert "token de Google" in manifiesto["no_lleva"]
    prueba = servicio.probar_restauracion_local(
        copia, max_bytes=10_000_000)
    assert "vuelve a conectarlo" in prueba["reconectar"]
    # Restaurar conserva el token vivo y no rompe el panel.
    resultado = servicio.restaurar_copia_local(
        copia, max_bytes=10_000_000)
    assert "vuelve a conectarlo" in resultado["mensaje"]
    assert (datos / "google_token.json").exists()
    assert servicio.listar_proyectos()


def test_p5_p6_p10_automatica_perezosa_retencion_y_fechas(entorno):
    servicio, _pid, _panel, reloj, tmp = entorno
    estado = servicio.estado_copia_local()
    assert estado["ultima_copia_automatica"] == AHORA.isoformat()
    assert estado["ultima_copia_manual_texto"] == "todavía ninguna"
    assert estado["ultima_restauracion_probada_texto"] == \
        "todavía ninguna"
    assert estado["automaticas_guardadas"] == 1
    assert "con la aplicación cerrada no se hacen copias" in \
        estado["automatica_declaracion"]
    # A las 23 h no toca; a las 25 h sí.
    reloj["ahora"] = AHORA + timedelta(hours=23)
    assert servicio.copia_automatica_local_si_toca()["hecha"] is False
    reloj["ahora"] = AHORA + timedelta(hours=25)
    assert servicio.copia_automatica_local_si_toca()["hecha"] is True
    estado = servicio.estado_copia_local(automatica_si_toca=False)
    assert estado["automaticas_guardadas"] == 2
    assert estado["automaticas_bytes"] > 0
    assert "7 copias automáticas" in estado["retencion"]
    # Descargar y probar dejan sus fechas verdaderas.
    copia = servicio.copia_local()
    servicio.probar_restauracion_local(copia, max_bytes=10_000_000)
    estado = servicio.estado_copia_local(automatica_si_toca=False)
    assert estado["ultima_copia_manual"] == reloj["ahora"].isoformat()
    assert estado["ultima_restauracion_probada"] == \
        reloj["ahora"].isoformat()
    # Retención: 12 automáticas sembradas podan a 7 + semanales.
    carpeta = tmp / "retencion"
    carpeta.mkdir()
    base = datetime(2026, 1, 5, tzinfo=UTC)  # lunes
    for semana in range(12):
        ruta = carpeta / (
            "copia-automatica-"
            + (base + timedelta(weeks=semana)).strftime("%Y%m%d-%H%M%S")
            + ".zip")
        ruta.write_bytes(b"copia")
        instante = (base + timedelta(weeks=semana)).timestamp()
        os.utime(ruta, (instante, instante))
    manual = carpeta / "mi-copia-descargada.zip"
    manual.write_bytes(b"manual")
    podadas = copias_mod.podar_automaticas(carpeta)
    quedan = copias_mod.automaticas(carpeta)
    assert len(quedan) == 11  # 7 últimas + 4 semanales
    assert len(podadas) == 1
    assert manual.exists()  # lo descargado a mano no se poda


def test_p7_permisos_minimos_o_declaracion(entorno):
    servicio, _pid, _panel, _reloj, _tmp = entorno
    estado = servicio.estado_copia_local()
    if os.name == "nt":
        assert "Windows" in estado["permisos"]
        assert "no va cifrada" in estado["permisos"]
    else:
        assert "solo" in estado["permisos"]
        assert "0600" not in estado["permisos"]
        carpeta = servicio._carpeta_copias_local()
        assert stat.S_IMODE(carpeta.stat().st_mode) == 0o700
        automatica = copias_mod.automaticas(carpeta)[0]
        assert stat.S_IMODE(automatica.stat().st_mode) == 0o600
        estado_archivo = carpeta / copias_mod.NOMBRE_ESTADO
        assert stat.S_IMODE(estado_archivo.stat().st_mode) == 0o600


def test_p8_p20_restaurar_en_destino_limpio_cuentas_a_mano(entorno):
    servicio, pid, panel, _reloj, tmp = entorno
    copia = servicio.copia_local()
    destino = _servicio(tmp, "limpio.db")
    resultado = destino.restaurar_copia_local(
        copia, max_bytes=10_000_000)
    assert resultado["proyectos"] == 1
    proyecto = destino.listar_proyectos()[0]
    assert proyecto["nombre"] == "Ventas de ejemplo F7"
    paneles = destino.listar_paneles_dashboard(proyecto["id"])
    assert len(paneles) == 1
    original = servicio.listar_paneles_dashboard(pid)[0]
    assert paneles[0]["nombre"] == original["nombre"]
    assert paneles[0]["definicion"]["piezas"] == \
        original["definicion"]["piezas"]
    assert paneles[0]["definicion"].get("filtros") == \
        original["definicion"].get("filtros")
    # Cuentas a mano de la siembra en el panel restaurado.
    cuentas = _cuentas_panel(destino, proyecto["id"], paneles[0]["id"])
    assert cuentas["total"] == 1000
    assert cuentas["pedidos"] == 6
    assert cuentas["por_provincia"] == {
        "Sevilla": 550, "Málaga": 250, "Córdoba": 200}
    assert "1.000" in cuentas["texto"]
    # Marcas, foto histórica y registro hasta la copia viajan.
    marcas = destino.listar_marcas_personales(
        proyecto["id"])["marcas"]
    assert {m["columna"] for m in marcas} == {
        "contacto_principal", "documento"}
    fotos = destino.listar_fotos_panel(
        proyecto["id"], paneles[0]["id"])
    assert fotos["fotos"] if isinstance(fotos, dict) else fotos
    registro = destino.listar_registro()
    assert any(h["tipo"] == "copia_restaurada"
               for h in registro["hechos"])
    destino.repo.cerrar()


def test_p9_probar_sin_tocar_y_danada_declarada(entorno):
    servicio, pid, _panel, _reloj, _tmp = entorno
    copia = servicio.copia_local()
    antes = [p["id"] for p in servicio.listar_proyectos()]
    prueba = servicio.probar_restauracion_local(
        copia, max_bytes=10_000_000)
    assert prueba["probada"] is True
    assert prueba["contenido"]["proyectos"] == 1
    assert [p["id"] for p in servicio.listar_proyectos()] == antes
    with pytest.raises(ValueError):
        servicio.probar_restauracion_local(
            copia[:len(copia) // 2], max_bytes=10_000_000)
    assert [p["id"] for p in servicio.listar_proyectos()] == antes
    estado = servicio.estado_copia_local(automatica_si_toca=False)
    assert estado["ultima_restauracion_probada"] is not None
    registro = servicio.listar_registro()
    probadas = [h for h in registro["hechos"]
                if h["tipo"] == "copia_probada"]
    assert {h["resultado"] for h in probadas} == {"hecho", "fallo"}


def test_p11_validacion_entera_sin_tocar_lo_vivo(entorno):
    servicio, pid, _panel, _reloj, _tmp = entorno
    copia = servicio.copia_local()
    antes = [p["id"] for p in servicio.listar_proyectos()]

    def rezip(manifiesto=None, entradas_extra=None, mutar_db=False):
        origen = zipfile.ZipFile(io.BytesIO(copia))
        bufer = io.BytesIO()
        with zipfile.ZipFile(bufer, "w") as salida:
            for nombre in origen.namelist():
                datos = origen.read(nombre)
                if nombre == "manifiesto.json" and manifiesto:
                    datos = json.dumps(manifiesto).encode()
                if nombre == "etlmaster.db" and mutar_db:
                    datos = datos[:-10] + b"XXXXXXXXXX"
                salida.writestr(nombre, datos)
            for nombre, datos in (entradas_extra or {}).items():
                salida.writestr(nombre, datos)
        return bufer.getvalue()

    manifiesto = _manifiesto(copia)
    casos = [
        b"no es un zip",
        rezip({**manifiesto, "correo": "carmen@ejemplo.invalid",
               "cuenta_id": "a" * 32}),  # de otra cuenta
        rezip({**manifiesto, "version_app": "99.0.0"}),  # más nueva
        rezip(entradas_extra={"datos/../fuera.txt": b"x"}),
        rezip(mutar_db=True),  # huella no cuadra
    ]
    for caso in casos:
        with pytest.raises(ValueError):
            servicio.restaurar_copia_local(caso, max_bytes=10_000_000)
        assert [p["id"] for p in servicio.listar_proyectos()] == antes
    with pytest.raises(ValueError):
        servicio.restaurar_copia_local(copia, max_bytes=10)
    assert [p["id"] for p in servicio.listar_proyectos()] == antes


def _rezip_manifiesto(copia: bytes, manifiesto: dict) -> bytes:
    origen = zipfile.ZipFile(io.BytesIO(copia))
    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w") as salida:
        for nombre in origen.namelist():
            datos = origen.read(nombre)
            if nombre == "manifiesto.json":
                datos = json.dumps(manifiesto).encode()
            salida.writestr(nombre, datos)
    return bufer.getvalue()


def test_p11_contenido_mentiroso_igual_en_probar_y_restaurar(entorno):
    # Corrección QA 0.11.194 P11: manifiesto con contenido que no
    # cuadra (huellas intactas) lo rechazaba probar pero restaurar
    # lo aceptaba. Ahora la misma validación en las tres rutas.
    servicio, _pid, _panel, _reloj, tmp = entorno
    copia = servicio.copia_local()
    antes = [p["id"] for p in servicio.listar_proyectos()]
    manifiesto = _manifiesto(copia)
    mentirosas = [
        {**manifiesto, "contenido": {
            **manifiesto["contenido"], "proyectos": 99}},
        {**manifiesto, "contenido": {
            **manifiesto["contenido"], "archivos_datos": 99}},
        {**manifiesto, "contenido": "no es un objeto"},
        {**manifiesto, "contenido": {
            **manifiesto["contenido"], "paneles": True}},
    ]
    for mentirosa in mentirosas:
        caso = _rezip_manifiesto(copia, mentirosa)
        with pytest.raises(ValueError, match="no cuadra"):
            servicio.probar_restauracion_local(
                caso, max_bytes=10_000_000)
        with pytest.raises(ValueError, match="no cuadra"):
            servicio.restaurar_copia_local(caso, max_bytes=10_000_000)
        assert [p["id"] for p in servicio.listar_proyectos()] == antes
    # Cuenta en servidor: igual en probar y en restaurar.
    gestor = GestorServidor(
        tmp / "servidor-p11", iniciar_programadores=False)
    carmen, _token = gestor.registrar(
        "carmen@ejemplo.invalid", CONTRASENA)
    gestor.servicio_de(carmen).crear_proyecto("Ventas de Carmen")
    copia_cuenta = gestor.copia_cuenta(carmen)
    manifiesto_cuenta = _manifiesto(copia_cuenta)
    caso_cuenta = _rezip_manifiesto(copia_cuenta, {
        **manifiesto_cuenta, "contenido": {
            **manifiesto_cuenta["contenido"], "proyectos": 99}})
    with pytest.raises(ValueError, match="no cuadra"):
        gestor.probar_restauracion_cuenta(
            carmen, caso_cuenta, max_bytes=10_000_000)
    with pytest.raises(ValueError, match="no cuadra"):
        gestor.restaurar_cuenta(
            carmen, caso_cuenta, max_bytes=10_000_000)
    assert [p["nombre"] for p in
            gestor.servicio_de(carmen).listar_proyectos()] == \
        ["Ventas de Carmen"]
    # La copia buena sigue restaurando igual (vecino P8).
    assert gestor.restaurar_cuenta(
        carmen, copia_cuenta, max_bytes=10_000_000)["restaurada"]
    # Vecino P18 en cuenta: carpeta de copias como archivo, el
    # estado declara el fallo en llano en vez de un 500 genérico.
    import shutil

    carpeta_cuenta = gestor._carpeta_copias_cuenta(carmen)
    shutil.rmtree(carpeta_cuenta)
    carpeta_cuenta.write_text("no soy una carpeta", encoding="utf-8")
    estado_cuenta = gestor.estado_copia_cuenta(carmen)
    assert "no se puede usar como carpeta" in \
        estado_cuenta["ultimo_fallo_automatica"]["motivo"]


def test_p12_confirmacion_que_ensena_en_la_interfaz():
    assert "Restaurar esta copia del" in HTML
    assert "sustituye tus" in HTML
    assert "Lo actual se pierde si no tienes una copia" in HTML
    assert "Restauración cancelada: no se ha tocado nada" in HTML
    assert "Probar una copia sin tocar lo mío" in HTML


def test_p13_copia_consistente_y_restaurar_no_se_mezcla(entorno):
    servicio, pid, _panel, _reloj, _tmp = entorno
    # Con trabajo en curso declarado, restaurar no se mezcla.
    servicio._ejecuciones_en_curso[pid] = {"estado": "ejecutando"}
    copia = servicio.copia_local()  # consistente por API SQLite
    assert servicio.probar_restauracion_local(
        copia, max_bytes=10_000_000)["probada"] is True
    with pytest.raises(ValueError, match="espera a que termine"):
        servicio.restaurar_copia_local(copia, max_bytes=10_000_000)
    servicio._ejecuciones_en_curso.clear()


def test_p14_p15_p16_etlmaster_paneles_marcas_sin_historia(entorno):
    servicio, pid, panel, _reloj, tmp = entorno
    contenido, _nombre, _mime = servicio.exportar_proyecto(pid)
    datos = json.loads(contenido)
    assert datos["version"] == 6
    assert len(datos["paneles"]) == 1
    assert len(datos["marcas_personales"]) == 2
    assert "fotos" not in json.dumps(datos["paneles"]).lower() \
        or "fotos históricas" in datos["paneles_declaracion"]
    assert "No viajan fotos históricas" in datos["paneles_declaracion"]
    # Sin datos pedidos no viajan filas ni personales.
    for secreto in ("600000001", "Persona Ficticia",
                    "persona1@ejemplo.invalid", "00000001X"):
        assert secreto not in contenido.decode()
    assert datos["con_datos"] is False
    # Importar en destino limpio: panel igual, marcas activas,
    # programación pausada, sin ejecutar y registrado.
    destino = _servicio(tmp, "importado.db")
    revision = destino.revisar_importacion(contenido)
    assert revision["num_paneles"] == 1
    assert any("panel" in aviso for aviso in revision["avisos"])
    importado = destino.importar_proyecto(contenido)
    paneles = destino.listar_paneles_dashboard(importado["id"])
    original = servicio.listar_paneles_dashboard(pid)[0]
    assert paneles[0]["nombre"] == original["nombre"]
    piezas_orig = original["definicion"]["piezas"]
    piezas_imp = paneles[0]["definicion"]["piezas"]
    assert [(p["id"], p["tipo"], p["titulo"], p["posicion"])
            for p in piezas_imp] == [
        (p["id"], p["tipo"], p["titulo"], p["posicion"])
        for p in piezas_orig]
    # Recetas reenganchadas a la salida importada, no a la vieja.
    salidas_imp = {s.id for s in destino.repo.listar_salidas(
        importado["id"])}
    for pieza in piezas_imp:
        receta = (pieza.get("opciones") or {}).get("arranque") or {}
        if receta.get("salida_id"):
            assert receta["salida_id"] in salidas_imp
    marcas = destino.listar_marcas_personales(importado["id"])["marcas"]
    assert {m["columna"] for m in marcas} == {
        "contacto_principal", "documento"}
    programaciones = destino.repo.listar_programaciones(importado["id"])
    assert len(programaciones) == 1
    assert programaciones[0].activa is False
    assert destino.repo.listar_ejecuciones(importado["id"]) == []
    registro = destino.listar_registro()
    importaciones = [h for h in registro["hechos"]
                     if h["tipo"] == "importacion"]
    assert importaciones
    assert importaciones[0]["detalle"]["paneles"] is True
    assert importaciones[0]["detalle"]["datos"] is False
    # Con datos: viajan declarados con personales.
    contenido_datos, _n, _m = servicio.exportar_proyecto(
        pid, con_datos=True)
    datos_con = json.loads(contenido_datos)
    assert datos_con["con_datos"] is True
    assert "personales incluidos" in datos_con["paneles_declaracion"]
    destino2 = _servicio(tmp, "importado2.db")
    imp2 = destino2.importar_proyecto(contenido_datos)
    panel2 = destino2.listar_paneles_dashboard(imp2["id"])[0]
    destino2.ejecutar_transformacion(imp2["id"])
    cuentas = _cuentas_panel(destino2, imp2["id"], panel2["id"])
    assert cuentas["total"] == 1000
    assert cuentas["por_provincia"] == {
        "Sevilla": 550, "Málaga": 250, "Córdoba": 200}
    destino.repo.cerrar()
    destino2.repo.cerrar()


def test_p14_archivo_v5_antiguo_importa_igual(entorno):
    servicio, pid, _panel, _reloj, tmp = entorno
    contenido, _n, _m = servicio.exportar_proyecto(pid)
    datos = json.loads(contenido)
    # Archivo antiguo: sin paneles ni marcas, versión 5.
    datos.pop("paneles")
    datos.pop("paneles_declaracion", None)
    datos.pop("marcas_personales")
    for informe in datos["informes"]:
        informe.pop("clave", None)
    datos["version"] = 5
    destino = _servicio(tmp, "v5.db")
    importado = destino.importar_proyecto(
        json.dumps(datos).encode())
    assert destino.listar_paneles_dashboard(importado["id"]) == []
    # Paneles disfrazados en versión antigua: rechazo en llano.
    datos["paneles"] = [{"clave": "d1", "nombre": "X",
                         "definicion": {"version": 1, "piezas": []}}]
    with pytest.raises(ValueError, match="versión anterior"):
        destino.importar_proyecto(json.dumps(datos).encode())
    destino.repo.cerrar()


def test_p17_cuenta_servidor_sin_regresion_y_estado(tmp_path):
    gestor = GestorServidor(tmp_path / "servidor", registro_abierto=True)
    app = crear_app(servidor=gestor)
    clientes = {}

    def registrar(correo):
        cliente = TestClient(app)
        r = cliente.post("/api/cuenta/registro", json={
            "correo": correo, "contrasena": CONTRASENA})
        assert r.status_code == 201, r.text
        clientes[correo] = (cliente, {"X-CSRF-Token": r.json()["csrf"]})
        return clientes[correo]

    carmen, cab = registrar("carmen@ejemplo.invalid")
    javier, cab_j = registrar("javier@ejemplo.invalid")
    # Al abrir (estado) se hace la automática de la cuenta.
    estado = carmen.get("/api/cuenta/copia/estado")
    assert estado.status_code == 200, estado.text
    assert estado.json()["ultima_copia_automatica"] is not None
    assert estado.json()["ultima_copia_manual_texto"] == \
        "todavía ninguna"
    copia = carmen.get("/api/cuenta/copia")
    assert copia.status_code == 200
    manifiesto = _manifiesto(copia.content)
    assert manifiesto["correo"] == "carmen@ejemplo.invalid"
    assert manifiesto["huellas"]
    prueba = carmen.post(
        "/api/cuenta/copia/probar", headers=cab,
        files={"archivo": ("copia.zip", copia.content)})
    assert prueba.status_code == 200, prueba.text
    # La copia de Carmen no se restaura en la cuenta de Javier.
    ajena = javier.post(
        "/api/cuenta/restaurar", headers=cab_j,
        files={"archivo": ("copia.zip", copia.content)})
    assert ajena.status_code == 403
    restaurada = carmen.post(
        "/api/cuenta/restaurar", headers=cab,
        files={"archivo": ("copia.zip", copia.content)})
    assert restaurada.status_code == 200, restaurada.text
    assert "vuelve a conectarlo" in restaurada.json()["mensaje"]
    estado = carmen.get("/api/cuenta/copia/estado").json()
    assert estado["ultima_copia_manual"] is not None
    assert estado["ultima_restauracion_probada"] is not None
    # CLI local por correo sigue: copia hecha firmada.
    cuenta = gestor.cuenta_por_correo("carmen@ejemplo.invalid")
    datos_cli = gestor.copia_cuenta(cuenta, descargada=False)
    assert _manifiesto(datos_cli)["correo"] == \
        "carmen@ejemplo.invalid"


def test_p18_fallo_automatica_declarado_sin_fingir(tmp_path):
    carpeta = tmp_path / "copias"
    carpeta.mkdir()
    # Última buena sembrada hace 2 días.
    copias_mod.guardar_estado(carpeta, {
        "ultima_automatica": (AHORA - timedelta(days=2)).isoformat()})

    def disco_lleno():
        raise OSError(28, "No space left on device")

    resultado = copias_mod.hacer_automatica_si_toca(
        carpeta, disco_lleno, AHORA)
    assert resultado["hecha"] is False
    assert "espacio" in resultado["fallo"]
    estado = copias_mod.payload_estado(carpeta, donde="aquí")
    assert estado["ultima_copia_automatica"] == \
        (AHORA - timedelta(days=2)).isoformat()
    assert estado["ultimo_fallo_automatica"]["motivo"]
    assert copias_mod.automaticas(carpeta) == []


def test_p18_solo_lectura_llano_y_sin_repetir_hechos(tmp_path):
    # Corrección QA 0.11.194 P18: errno 30 no es PermissionError y
    # el motivo salía técnico; cada apertura repetía el hecho.
    carpeta = tmp_path / "copias"
    carpeta.mkdir()
    ultima_buena = (AHORA - timedelta(days=2)).isoformat()
    copias_mod.guardar_estado(
        carpeta, {"ultima_automatica": ultima_buena})
    registrados = []

    def registrar(bien, motivo):
        registrados.append((bien, motivo))

    def solo_lectura():
        raise OSError(30, "Read-only file system", "/ruta/del/equipo")

    resultado = copias_mod.hacer_automatica_si_toca(
        carpeta, solo_lectura, AHORA, registrar=registrar)
    assert resultado["hecha"] is False
    assert "solo lectura" in resultado["fallo"]
    estado = copias_mod.payload_estado(carpeta, donde="aquí")
    assert estado["ultima_copia_automatica"] == ultima_buena
    fallo = estado["ultimo_fallo_automatica"]
    assert "solo lectura" in fallo["motivo"]
    assert "Errno" not in fallo["motivo"]
    assert "/ruta" not in fallo["motivo"]
    assert registrados == [(False, fallo["motivo"])]
    # Segunda apertura, mismo fallo: fecha actualizada en la
    # tarjeta, pero ningún hecho repetido en el registro.
    despues = AHORA + timedelta(hours=1)
    copias_mod.hacer_automatica_si_toca(
        carpeta, solo_lectura, despues, registrar=registrar)
    estado = copias_mod.payload_estado(carpeta, donde="aquí")
    assert estado["ultimo_fallo_automatica"]["fecha"] == \
        despues.isoformat()
    assert len(registrados) == 1
    # Motivo distinto: hecho nuevo, también en llano.
    def disco_lleno():
        raise OSError(28, "No space left on device")

    copias_mod.hacer_automatica_si_toca(
        carpeta, disco_lleno, AHORA + timedelta(hours=2),
        registrar=registrar)
    assert len(registrados) == 2
    assert "espacio" in registrados[1][1]
    # Cuando por fin se hace, el fallo se limpia y no se finge.
    hecha = copias_mod.hacer_automatica_si_toca(
        carpeta, lambda: b"copia", AHORA + timedelta(hours=3),
        registrar=registrar)
    assert hecha["hecha"] is True
    estado = copias_mod.payload_estado(carpeta, donde="aquí")
    assert estado["ultimo_fallo_automatica"] is None
    assert estado["ultima_copia_automatica"] == \
        (AHORA + timedelta(hours=3)).isoformat()


def test_p18_carpeta_de_copias_como_archivo_declara_sin_500(entorno):
    # Carpeta de copias sustituida por un archivo: el estado no
    # puede apuntar el fallo dentro de ella; la tarjeta lo declara
    # igual, en llano, y la segunda apertura no repite el hecho.
    import shutil

    servicio, _pid, _panel, _reloj, _tmp = entorno
    copia = servicio.copia_local()
    antes = [p["id"] for p in servicio.listar_proyectos()]
    carpeta = servicio._carpeta_copias_local()
    shutil.rmtree(carpeta)
    carpeta.write_text("no soy una carpeta", encoding="utf-8")
    estado = servicio.estado_copia_local()
    fallo = estado["ultimo_fallo_automatica"]
    assert fallo is not None
    assert "no se puede usar como carpeta" in fallo["motivo"]
    texto = json.dumps(estado, ensure_ascii=False)
    assert "Errno" not in texto
    assert str(carpeta) not in texto
    assert estado["fallo_estado"]
    # Segunda apertura: mismo fallo declarado, un solo hecho.
    estado = servicio.estado_copia_local()
    assert estado["ultimo_fallo_automatica"]["motivo"] == fallo["motivo"]
    hechos = [h for h in servicio.listar_registro()["hechos"]
              if h["tipo"] == "copia_hecha"
              and h["resultado"] == "fallo"]
    assert len(hechos) == 1
    assert "Errno" not in hechos[0]["texto"]
    # Restaurar con la carpeta así también falla en llano, sin
    # tocar lo vivo, en vez de un error genérico.
    with pytest.raises(ValueError, match="no se puede usar como carpeta"):
        servicio.restaurar_copia_local(copia, max_bytes=10_000_000)
    assert [p["id"] for p in servicio.listar_proyectos()] == antes


def test_p19_registro_firmado_sin_rutas_ni_personales(entorno):
    servicio, _pid, _panel, _reloj, tmp = entorno
    servicio.estado_copia_local()
    copia = servicio.copia_local()
    servicio.probar_restauracion_local(copia, max_bytes=10_000_000)
    servicio.restaurar_copia_local(copia, max_bytes=10_000_000)
    registro = servicio.listar_registro()
    tipos = [h["tipo"] for h in registro["hechos"]]
    for tipo in ("copia_hecha", "copia_descargada", "copia_probada",
                 "copia_restaurada"):
        assert tipo in tipos
    texto = json.dumps(registro, ensure_ascii=False)
    assert str(tmp) not in texto
    for secreto in ("600000001", "Persona Ficticia",
                    "persona1@ejemplo.invalid"):
        assert secreto not in texto
    assert all(h["quien"] == "este equipo"
               for h in registro["hechos"]
               if h["tipo"].startswith("copia"))


def test_p18_disco_lleno_sqlite_motivo_llano(tmp_path):
    # Corrección 2 tras re-QA 0.11.195 P18: con disco lleno real la
    # API de copia de SQLite lanza OperationalError «database or
    # disk is full», que no es OSError; el motivo salía crudo en
    # inglés y sin punto en la tarjeta. Se siembra ese error real.
    carpeta = tmp_path / "copias"
    carpeta.mkdir()
    ultima_buena = (AHORA - timedelta(days=2)).isoformat()
    copias_mod.guardar_estado(
        carpeta, {"ultima_automatica": ultima_buena})
    registrados = []

    def disco_lleno():
        raise sqlite3.OperationalError("database or disk is full")

    resultado = copias_mod.hacer_automatica_si_toca(
        carpeta, disco_lleno, AHORA,
        registrar=lambda bien, motivo: registrados.append((bien, motivo)))
    assert resultado["hecha"] is False
    assert "no queda espacio en el disco" in resultado["fallo"]
    assert "libera espacio" in resultado["fallo"]
    assert resultado["fallo"].endswith(".")
    assert "database or disk is full" not in resultado["fallo"]
    estado = copias_mod.payload_estado(carpeta, donde="aquí")
    assert estado["ultima_copia_automatica"] == ultima_buena
    fallo = estado["ultimo_fallo_automatica"]
    assert fallo["motivo"] == resultado["fallo"]
    assert copias_mod.automaticas(carpeta) == []
    assert registrados == [(False, fallo["motivo"])]
    # Segunda apertura, mismo disco lleno: fecha actualizada, sin
    # repetir el hecho en el registro.
    copias_mod.hacer_automatica_si_toca(
        carpeta, disco_lleno, AHORA + timedelta(hours=1),
        registrar=lambda bien, motivo: registrados.append((bien, motivo)))
    assert len(registrados) == 1
    # Vecinos de la misma pieza: solo lectura y ocupada de SQLite,
    # causa envuelta y error técnico desconocido nunca crudos.
    assert "solo lectura" in copias_mod.motivo_llano(
        sqlite3.OperationalError(
            "attempt to write a readonly database"))
    assert "ocupada" in copias_mod.motivo_llano(
        sqlite3.OperationalError("database is locked"))
    envuelto = RuntimeError("envoltorio")
    envuelto.__cause__ = sqlite3.OperationalError(
        "database or disk is full")
    assert "no queda espacio" in copias_mod.motivo_llano(envuelto)
    generico = copias_mod.motivo_llano(
        sqlite3.DatabaseError("weird internal thing"))
    assert "weird" not in generico and generico.endswith(".")
    # Un ValueError ya llano se conserva tal cual.
    assert copias_mod.motivo_llano(ValueError(
        "La copia está dañada. No se ha tocado nada.")) == \
        "La copia está dañada. No se ha tocado nada."


def test_p18_motivo_guardado_antiguo_se_sanea_al_leer(tmp_path):
    # Fallo apuntado por 0.11.195 con el inglés crudo: tras
    # actualizar, la tarjeta lo enseña en llano sin tocar fechas.
    carpeta = tmp_path / "copias"
    carpeta.mkdir()
    ultima_buena = (AHORA - timedelta(days=2)).isoformat()
    # Tal cual lo dejaba 0.11.195 en el archivo de estado.
    (carpeta / copias_mod.NOMBRE_ESTADO).write_text(json.dumps({
        "ultima_automatica": ultima_buena,
        "ultimo_fallo_automatica": {
            "fecha": AHORA.isoformat(),
            "motivo": "database or disk is full"},
        "fallo_estado": (
            "No se ha podido apuntar la fecha de la copia: "
            "database or disk is full"),
    }), encoding="utf-8")
    estado = copias_mod.payload_estado(carpeta, donde="aquí")
    assert estado["ultima_copia_automatica"] == ultima_buena
    motivo = estado["ultimo_fallo_automatica"]["motivo"]
    assert "no queda espacio en el disco" in motivo
    assert motivo.endswith(".")
    assert "database or disk is full" not in json.dumps(estado)
    assert estado["fallo_estado"].startswith(
        "No se ha podido apuntar la fecha de la copia: "
        "no queda espacio")


def test_p18_copia_manual_disco_lleno_registra_en_llano(
        entorno, monkeypatch):
    # Vecino: la copia manual que falla por disco lleno registra
    # el motivo en llano, no el inglés crudo de SQLite.
    servicio, _pid, _panel, _reloj, _tmp = entorno

    def disco_lleno():
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(servicio, "_copia_local_zip", disco_lleno)
    with pytest.raises(sqlite3.OperationalError):
        servicio.copia_local()
    hechos = [h for h in servicio.listar_registro()["hechos"]
              if h["tipo"] == "copia_descargada"
              and h["resultado"] == "fallo"]
    assert len(hechos) == 1
    assert "no queda espacio en el disco" in hechos[0]["texto"]
    assert "database or disk is full" not in hechos[0]["texto"]


def test_version_y_sin_programar():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    # La automática no usa Programar: se declara al abrir.
    assert "cargarEstadoCopia" in HTML
    assert "con la aplicación cerrada no se" in (
        RAIZ / "src/etlmaster/copias.py").read_text(encoding="utf-8")
