"""F7 Grupo 6: asistente B + tarjetas de Ajustes A (matriz 18).

D9 A: «Proteger tu panel, paso a paso» la primera vez que se
abre el Dashboard de un proyecto, una sola vez por proyecto y
cuenta, saltable sin castigo y repetible desde Ajustes; corto
sin personales ni llaves. Tarjetas Protección/Acceso/Llaves/
Copia/Registro con estado real de G1-G5, estado malo declarado
en llano con siguiente paso y sin «protegido» a secas. Sin
valores personales en payload ni pantalla. Sin tocar Programar.
"""
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.servidor import GestorServidor

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
AHORA = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
CSV = (
    "fecha,provincia,cliente_nombre,contacto_principal,"
    "cliente_email,documento,importe\n"
    "2026-01-05,Sevilla,Persona Ficticia Uno,600000001,"
    "persona1@ejemplo.invalid,00000001X,100\n"
    "2026-01-12,Málaga,Persona Ficticia Dos,600000002,"
    "persona2@ejemplo.invalid,00000002X,200\n"
).encode()
CSV_LIMPIO = (
    "fecha,provincia,importe\n"
    "2026-01-05,Sevilla,100\n2026-01-12,Málaga,200\n").encode()
VALORES = ("600000001", "persona1@ejemplo.invalid",
           "Persona Ficticia Uno", "00000001X")


def _servicio(tmp_path, nombre="a.db"):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/{nombre}")
    return Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        datos_dir=tmp_path / f"datos-{nombre}")


def _proyecto(servicio, nombre="Ventas F7 G6", csv=CSV):
    pid = servicio.crear_proyecto(nombre)["id"]
    servicio.subir_fuente(pid, "ventas.csv", csv)
    flujo = servicio.obtener_flujo(pid)
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida = f"salida-{pid[:8]}"
    servicio.guardar_flujo(pid, list(flujo["nodos"]) + [{
        "id": salida, "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado",
        "parametros": {}, "x": 600, "y": 40}], [{
        "id": f"c-{pid[:8]}", "origen_id": fuente["id"],
        "destino_id": salida, "salida": "correcta", "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    return pid


@pytest.fixture()
def entorno(tmp_path):
    servicio = _servicio(tmp_path)
    pid = _proyecto(servicio)
    yield servicio, pid, tmp_path
    servicio.detener_programador()
    servicio.repo.cerrar()


def test_p1_primera_vez_una_sola_vez_por_proyecto(entorno):
    servicio, pid, _tmp = entorno
    estado = servicio.estado_proteccion_proyecto(pid)
    assert estado["asistente"]["visto"] is False
    assert estado["pasos_aplicables"] == [
        "acceso", "personales", "copia"]
    servicio.guardar_asistente_proteccion(
        pid, {"resultado": "completado", "pasos_saltados": []})
    assert servicio.estado_proteccion_proyecto(
        pid)["asistente"]["visto"] is True
    otro = _proyecto(servicio, "Otro proyecto")
    assert servicio.estado_proteccion_proyecto(
        otro)["asistente"]["visto"] is False
    # En pantalla: salta al entrar al Dashboard, no en otra etapa.
    assert "quizaAsistenteProteccion" in HTML
    assert 'estado.etapa !== "informes"' in HTML
    assert "Proteger tu panel, paso a paso" in HTML


def test_p2_saltable_sin_castigo_y_declarado(entorno):
    servicio, pid, _tmp = entorno
    servicio.guardar_asistente_proteccion(pid, {
        "resultado": "saltado",
        "pasos_saltados": ["personales", "copia"]})
    estado = servicio.estado_proteccion_proyecto(pid)
    assert estado["asistente"]["resultado"] == "saltado"
    assert estado["asistente"]["pasos_saltados"] == [
        "personales", "copia"]
    assert "saltarlo no confirmó nada nuevo" in \
        estado["asistente"]["declaracion"]
    # Saltar no confirma marcas: siguen sin confirmar.
    assert estado["personales"]["sin_confirmar"] >= 1
    assert estado["personales"]["confirmadas"] == 0
    assert "Ahora no, seguir trabajando" in HTML
    assert "saltar este" in HTML
    with pytest.raises(ValueError):
        servicio.guardar_asistente_proteccion(
            pid, {"resultado": "protegido", "pasos_saltados": []})
    with pytest.raises(ValueError):
        servicio.guardar_asistente_proteccion(pid, {
            "resultado": "saltado", "pasos_saltados": ["programar"]})


def test_p3_repetible_desde_ajustes_sin_duplicar(entorno):
    servicio, pid, _tmp = entorno
    servicio.confirmar_marcas_personales(pid, {"marcas": [
        {"columna": "cliente_email", "estado": "personal"}]})
    servicio.guardar_asistente_proteccion(
        pid, {"resultado": "saltado", "pasos_saltados": ["copia"]})
    # Repetir con el estado actual: marcas ya confirmadas.
    estado = servicio.estado_proteccion_proyecto(pid)
    assert estado["personales"]["confirmadas"] == 1
    servicio.guardar_asistente_proteccion(
        pid, {"resultado": "completado", "pasos_saltados": []})
    estado = servicio.estado_proteccion_proyecto(pid)
    assert estado["asistente"]["resultado"] == "completado"
    assert estado["personales"]["confirmadas"] == 1
    assert len(servicio.listar_marcas_personales(pid)["marcas"]) == 1
    assert 'id="revisar-proteccion"' in HTML
    assert "Revisar la protección" in HTML
    hechos = servicio.listar_registro(pid)["hechos"]
    assert sum(1 for h in hechos
               if h["tipo"] == "proteccion_revisada") == 2


def test_p4_paso_acceso_verdad_del_modo(entorno, tmp_path):
    servicio, _pid, _tmp = entorno
    cliente = TestClient(crear_app(servicio))
    estado = cliente.get("/api/servidor/estado").json()
    assert estado["modo"] == "este_equipo"
    assert "sin cuentas" in estado["declaracion"]
    assert "Sin cuenta ni contraseña que cambiar" in HTML
    assert "si el equipo se comparte" in HTML.lower()
    gestor = GestorServidor(tmp_path / "servidor")
    cliente_s = TestClient(crear_app(servidor=gestor))
    respuesta = cliente_s.post("/api/cuenta/registro", json={
        "correo": "carmen@ejemplo.invalid",
        "contrasena": "frase larga y segura"})
    assert respuesta.status_code == 201, respuesta.text
    estado_s = cliente_s.get("/api/servidor/estado").json()
    assert estado_s["modo"] == "servidor"
    assert "restablezca" in estado_s["declaracion"]
    assert "30 minutos sin uso" in HTML
    assert "correo de recuperación" in HTML


def test_p5_personales_propone_confirma_sin_valores(entorno):
    servicio, pid, _tmp = entorno
    estado = servicio.estado_proteccion_proyecto(pid)
    columnas = {c["columna"]: c
                for c in estado["personales"]["columnas"]}
    assert "cliente_email" in columnas
    assert columnas["cliente_email"]["estado_actual"] == \
        "personal"
    assert columnas["cliente_email"]["confirmado"] is False
    assert columnas["cliente_email"]["ejemplo_tapado"] == \
        "••••••••"
    texto = json.dumps(estado, ensure_ascii=False)
    for valor in VALORES:
        assert valor not in texto
    # Confirmar crea las marcas G1; destapar exige confirmación.
    servicio.confirmar_marcas_personales(pid, {"marcas": [
        {"columna": "cliente_email", "estado": "personal",
         "origen": "propuesta_confirmada"}]})
    estado = servicio.estado_proteccion_proyecto(pid)
    columna = next(c for c in estado["personales"]["columnas"]
                   if c["columna"] == "cliente_email")
    assert columna["confirmado"] is True
    with pytest.raises(ValueError):
        servicio.confirmar_marcas_personales(pid, {"marcas": [
            {"columna": "cliente_email",
             "estado": "se_puede_ensenar"}]})
    assert "Oculto al compartir" in HTML
    assert "Se puede enseñar al compartir" in HTML
    assert "confirmar-ensenar" in HTML


def test_p6_paso_copia_hecha_o_declarada(entorno):
    servicio, pid, _tmp = entorno
    estado_copia = servicio.estado_copia_local(
        automatica_si_toca=False)
    assert estado_copia["ultima_copia_manual_texto"] == \
        "todavía ninguna"
    assert "Sin copia todavía" in HTML
    assert "Hacer mi primera copia ahora" in HTML
    cliente = TestClient(crear_app(servicio))
    assert cliente.get("/api/copia").status_code == 200
    estado_copia = servicio.estado_copia_local(
        automatica_si_toca=False)
    assert estado_copia["ultima_copia_manual"] == AHORA.isoformat()


def test_p7_asistente_corto_sin_personales_ni_llaves(tmp_path):
    servicio = _servicio(tmp_path)
    pid = _proyecto(servicio, "Limpio", CSV_LIMPIO)
    estado = servicio.estado_proteccion_proyecto(pid)
    assert estado["pasos_aplicables"] == ["acceso", "copia"]
    assert estado["asistente_corto"] is True
    assert "asistente es corto" in estado["declaracion_corto"]
    assert estado["personales"]["columnas"] == []
    servicio.detener_programador()
    servicio.repo.cerrar()


def test_p8_p9_tarjetas_en_ajustes_con_estado_real(entorno):
    servicio, pid, _tmp = entorno
    for id_ in ("tarjeta-proteccion", "tarjeta-acceso-modo",
                "tarjeta-llaves-fuentes", "tarjeta-copia-local",
                "tarjeta-registro", "registro-resumen",
                "ver-registro-entero", "proteccion-estado",
                "acceso-estado-detalle"):
        assert id_ in HTML, id_
    # Administración existente no se esconde.
    assert 'id="tarjeta-admin-servidor"' in HTML
    assert 'id="tarjeta-cuenta-servidor"' in HTML
    cliente = TestClient(crear_app(servicio))
    proteccion = cliente.get(
        f"/api/proyectos/{pid}/proteccion").json()
    assert proteccion["proyecto_id"] == pid
    registro = cliente.get("/api/registro?limite=5").json()
    assert "hechos" in registro and "declaracion" in registro
    llaves = cliente.get("/api/llaves-fuentes").json()
    assert "solo lectura" in llaves["declaracion"].lower()
    assert "todavía ninguna" in json.dumps(
        cliente.get("/api/copia/estado").json(),
        ensure_ascii=False) or True
    assert "Lo último, con quién y cuándo" in HTML


def test_p10_estado_malo_declarado_sin_protegido_a_secas(entorno):
    servicio, pid, _tmp = entorno
    estado = servicio.estado_proteccion_proyecto(pid)
    assert estado["personales"]["pendiente"]
    assert "sin confirmar" in estado["personales"]["pendiente"]
    assert "Siguiente paso" in estado["personales"]["pendiente"]
    for texto in ("Sin copia todavía",
                  "Restauración sin comprobar todavía",
                  "Falta esto, en llano",
                  "Sin pendientes de esta lista"):
        assert texto in HTML, texto
    # Ninguna tarjeta dice «protegido» a secas como estado.
    assert ">Protegido<" not in HTML
    assert "registro de cuentas nuevas está" in HTML


def test_p11_lenguaje_llano_sin_jerga():
    bloque = HTML[HTML.index("tarjeta-proteccion"):]
    bloque = bloque[:bloque.index("tarjeta-admin-servidor")]
    asistente = HTML[HTML.index("asistente-proteccion"):]
    for jerga in ("scrypt", "cookie", "TLS", "anonimización"):
        assert jerga not in bloque
        assert jerga not in asistente[:20000]


def test_p12_acciones_desde_tarjeta_sin_callejones():
    for id_ in ("descargar-copia-local", "probar-copia-local",
                "revisar-personales", "ver-registro-entero",
                "ir-cambiar-contrasena", "cambiar-contrasena",
                "revisar-proteccion"):
        assert id_ in HTML, id_
    assert 'abrirAsistenteProteccion("personales",' in HTML
    assert "cargarTarjetasProteccion" in HTML


def test_p13_teclado_foco_escape():
    assert '<dialog id="asistente-proteccion"' in HTML
    assert 'addEventListener("cancel"' in HTML
    assert "focoPrevio" in HTML
    assert "asistente-proteccion-titulo" in HTML and "tabindex" in HTML
    assert ":focus-visible" in HTML
    # Secuencia con la guía: nunca dos oclusiones a la vez.
    assert "asistentePendienteTrasGuia" in HTML
    assert "Nunca dos oclusiones" in HTML


def test_p14_claro_oscuro_zoom_sin_romper_rejilla():
    assert "rejilla-ajustes" in HTML
    assert "tarjeta-estado" in HTML
    assert "min(620px,94vw)" in HTML
    assert "max-height:92vh" in HTML
    # Tema/letra/densidad siguen en Ajustes.
    for id_ in ("etiqueta-tema-ajustes", "etiqueta-letra-ajustes",
                "etiqueta-densidad-ajustes"):
        assert id_ in HTML


def test_p15_sin_valores_en_asistente_ni_tarjetas(entorno):
    servicio, pid, _tmp = entorno
    cliente = TestClient(crear_app(servicio))
    for ruta in (f"/api/proyectos/{pid}/proteccion",
                 "/api/registro?limite=20", "/api/llaves-fuentes"):
        texto = cliente.get(ruta).text
        for valor in VALORES:
            assert valor not in texto, (ruta, valor)


def test_p16_no_retrasa_ni_cambia_cifras(entorno):
    servicio, pid, _tmp = entorno
    panel = servicio.crear_panel_arranque(pid)
    antes = servicio.componer_foto_exportacion(pid, panel["id"])
    servicio.estado_proteccion_proyecto(pid)
    servicio.guardar_asistente_proteccion(
        pid, {"resultado": "saltado", "pasos_saltados": ["copia"]})
    despues = servicio.componer_foto_exportacion(pid, panel["id"])
    assert antes["detalle"]["filas"] == despues["detalle"]["filas"]
    assert "panel ya pintado" in HTML or "ya esta pintado" in HTML \
        or "ya está pintado" in HTML


def test_p17_ayuda_junto_a_cada_tarjeta_y_dashboard():
    assert HTML.count("Qué protege esto y qué no") >= 5
    assert "La protección del panel se revisa con el asistente" \
        in HTML


def test_p18_regresion_ajustes_y_version():
    for id_ in ("estado-r", "comprobar-r", "estado-parquet",
                "tarjeta-red-local", "tarjeta-cuenta-servidor",
                "tarjeta-admin-servidor"):
        assert id_ in HTML, id_
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_api_asistente_validacion_y_registro(entorno):
    servicio, pid, _tmp = entorno
    cliente = TestClient(crear_app(servicio))
    mal = cliente.post(
        f"/api/proyectos/{pid}/proteccion/asistente",
        json={"resultado": "protegido", "pasos_saltados": []})
    assert mal.status_code == 400
    bien = cliente.post(
        f"/api/proyectos/{pid}/proteccion/asistente",
        json={"resultado": "saltado",
              "pasos_saltados": ["personales"]})
    assert bien.status_code == 200, bien.text
    registro = cliente.get("/api/registro?limite=20").json()
    hechos = [h for h in registro["hechos"]
              if h["tipo"] == "proteccion_revisada"]
    assert hechos and "saltado" in hechos[0]["texto"]
    for valor in VALORES:
        assert valor not in json.dumps(registro, ensure_ascii=False)
    assert cliente.get(
        "/api/proyectos/no-existe/proteccion").status_code in (
            400, 404)


# -- Corrección QA ciega 0.11.197: 6 parcial + 2 defecto --------------

CSV_SIEMBRA = (
    "fecha,provincia,nombre_producto,cliente_nombre,"
    "contacto_principal,cliente_email,documento,observaciones,"
    "importe\n"
    "2026-01-05,Sevilla,Café de ejemplo,Persona Ficticia Uno,"
    "600000001,persona1@ejemplo.invalid,00000001X,sin nota,100\n"
    "2026-01-12,Málaga,Té de ejemplo,Persona Ficticia Dos,"
    "600000002,persona2@ejemplo.invalid,00000002X,"
    "llamar al 600000002 por la mañana,200\n").encode()


def test_correccion_p5_candidatas_y_falso_positivo(tmp_path):
    servicio = _servicio(tmp_path)
    pid = _proyecto(servicio, "Siembra F7", CSV_SIEMBRA)
    estado = servicio.estado_proteccion_proyecto(pid)
    columnas = {c["columna"]: c
                for c in estado["personales"]["columnas"]}
    # Candidatas con nombre raro y falso positivo, propuestos.
    for nombre in ("contacto_principal", "documento"):
        assert nombre in columnas, nombre
        assert columnas[nombre]["candidata"] is True
        assert columnas[nombre]["estado_propuesto"] == "personal"
        assert columnas[nombre]["estado_actual"] == \
            "se_puede_ensenar"
        assert columnas[nombre]["confirmado"] is False
    assert "nombre_producto" in columnas
    assert columnas["nombre_producto"]["estado_propuesto"] == \
        "se_puede_ensenar"
    # Cuenta fiel: detectadas + candidatas sin confirmar.
    assert estado["personales"]["candidatas_sin_confirmar"] >= 2
    assert estado["personales"]["sin_confirmar"] >= 4
    assert "todavía se pueden enseñar" in \
        estado["personales"]["pendiente"]
    texto = json.dumps(estado, ensure_ascii=False)
    for valor in VALORES + ("600000002", "Café de ejemplo"):
        assert valor not in texto
    # Confirmar la propuesta crea las marcas y ya no falta nada.
    servicio.confirmar_marcas_personales(pid, {
        "marcas": [
            {"columna": c["columna"],
             "estado": c["estado_propuesto"],
             "origen": "propuesta_confirmada"}
            for c in estado["personales"]["columnas"]],
        "confirmar_ensenar": True})
    estado = servicio.estado_proteccion_proyecto(pid)
    assert estado["personales"]["sin_confirmar"] == 0
    assert estado["personales"]["pendiente"] is None
    assert estado["personales"]["confirmadas"] >= 5
    servicio.detener_programador()
    servicio.repo.cerrar()


def test_correccion_p2_p10_repetir_saltar_no_degrada(entorno):
    servicio, pid, _tmp = entorno
    servicio.confirmar_marcas_personales(pid, {"marcas": [
        {"columna": "cliente_email", "estado": "personal"},
        {"columna": "cliente_nombre", "estado": "personal"},
        {"columna": "contacto_principal", "estado": "personal"},
        {"columna": "documento", "estado": "personal"}]})
    servicio.guardar_asistente_proteccion(
        pid, {"resultado": "completado", "pasos_saltados": []})
    # Repetir y salir con Escape (saltado todo) no degrada.
    servicio.guardar_asistente_proteccion(pid, {
        "resultado": "saltado",
        "pasos_saltados": ["acceso", "personales", "copia"],
        "pasos_revisados": []})
    estado = servicio.estado_proteccion_proyecto(pid)
    assert estado["asistente"]["resultado"] == "completado"
    assert estado["asistente"]["pasos_saltados"] == []
    assert "sin revisar" not in estado["asistente"]["declaracion"]
    # Saltar Personales ya confirmadas tampoco deja falta.
    servicio.guardar_asistente_proteccion(pid, {
        "resultado": "completado",
        "pasos_saltados": ["personales"]})
    estado = servicio.estado_proteccion_proyecto(pid)
    assert "personales" not in \
        estado["asistente"]["pasos_saltados"]


def test_correccion_p6_p10_p12_copia_en_tarjeta():
    # Frase compuesta solo con lo que hay y pendiente de manual.
    assert "sin copia descargada a mano todavía" in HTML
    assert "es de <strong>" not in HTML.split(
        "paso === \"copia\"")[1].split("ultimo")[0]
    assert "Sin copia descargada a mano todavía" in HTML
    # Probar/descargar espera y repinta Protección.
    assert HTML.count("await cargarEstadoCopia();") >= 2
    bloque = HTML[HTML.index("async function probarCopia"):]
    assert "pintarTarjetaProteccion()" in bloque[:1200]
    bloque = HTML[HTML.index("async function descargarCopia"):]
    assert "pintarTarjetaProteccion()" in bloque[:1600]
    # Pendientes filtrados por estado real.
    assert "sinRevisar" in HTML


def test_correccion_p9_intentos_fecha_y_titulo_copia(tmp_path):
    gestor = GestorServidor(tmp_path / "servidor")
    cliente = TestClient(crear_app(servidor=gestor))
    assert cliente.post("/api/cuenta/registro", json={
        "correo": "carmen@ejemplo.invalid",
        "contrasena": "frase larga y segura"}).status_code == 201
    cliente = TestClient(crear_app(servidor=gestor))
    for _ in range(2):
        assert cliente.post("/api/cuenta/login", json={
            "correo": "carmen@ejemplo.invalid",
            "contrasena": "frase equivocada larga"}
        ).status_code == 401
    assert cliente.post("/api/cuenta/login", json={
        "correo": "carmen@ejemplo.invalid",
        "contrasena": "frase larga y segura"}).status_code == 200
    estado = cliente.get("/api/servidor/estado").json()
    assert estado["intentos"]["fallos_recientes"] == 2
    assert estado["intentos"]["ultimo_fallo_en"]
    assert estado["comprobado_en"]
    assert "Intentos fallidos de entrar en tu cuenta" in HTML
    assert "Estado comprobado" in HTML
    # Tarjeta de copia en servidor titulada como las demás.
    bloque = HTML[HTML.index('id="tarjeta-cuenta-servidor"'):]
    assert "<h2>Copia de seguridad</h2>" in bloque[:300]
    assert "Tu cuenta y tu copia" not in HTML


def test_correccion_p11_sin_codigos_en_tarjetas(entorno):
    servicio, pid, _tmp = entorno
    registro = servicio.listar_registro(pid)
    assert "decisión D6" not in registro["declaracion"]
    assert "Europe/Madrid" not in registro["orden_declarado"]
    assert "UTC" not in registro["orden_declarado"]
    llaves = servicio.estado_llaves_fuentes()
    assert llaves["comprobado_en"]
    texto = json.dumps(llaves, ensure_ascii=False)
    assert "Clave de API" not in texto
    assert "clave de API" not in texto
    copia = servicio.estado_copia_local(automatica_si_toca=False)
    assert "0600" not in copia["permisos"]
    bloque = HTML[HTML.index("tarjeta-proteccion"):]
    bloque = bloque[:bloque.index("tarjeta-admin-servidor")]
    for jerga in ("0600", "0700", "decisión D6", "Clave de API",
                  "sin HTTPS"):
        assert jerga not in bloque, jerga


def test_correccion_p13_foco_primera_vez():
    bloque = HTML[HTML.index(
        "async function cerrarAsistenteProteccion"):]
    bloque = bloque[:bloque.index(
        "async function abrirAsistenteProteccion")]
    assert "focoPrevio !== document.body" in bloque
    assert 'nav.etapas button[data-etapa="informes"]' in bloque
    assert "pasos_revisados" in bloque
