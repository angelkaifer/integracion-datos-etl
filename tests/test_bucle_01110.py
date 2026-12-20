"""Bucle contraste/mejoras 0.11.10: defectos confirmados con sonda.

- Servidor: restaurar una copia escribía fuera de la cuenta con
  ``datos//ruta/absoluta``; una base artesanal inutilizaba la cuenta;
  el límite de intentos no era atómico; restaurar borraba R/paquetes
  y la copia llevaba token anidado e instaladores; el manifiesto no
  se validaba; Origin sin puerto en Host saltaba el puerto.
- R: escapes de la denylist (getAnywhere, cat con archivo, read.dcf,
  dput, Sys.glob, file.info, str2lang, sys.status), sin aislamiento
  en servidor se ejecutaba igual y con locale POSIX «sí» contaba 0.
- Red: la clave global de API viajaba a cualquier destino y las
  fuentes API/dirección alcanzaban loopback en modo servidor.
- Plantillas: variantes idénticas a la preseleccionada y sectoriales
  que rompían con columnas genéricas; búsqueda local divergente del
  backend (exacto sectorial no primero, palabra suelta cambiaba la
  variante, puntuación rompía, subcadenas «a»/«de»).
"""

import copy
import io
import json
import os
import shutil
import sqlite3
import threading
import zipfile
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from etlmaster.api import _host_y_puerto, crear_app
from etlmaster.aplicacion import (
    VARIANTES_IDENTICAS_DECLARADAS,
    Servicio,
    _aplicar_variante_plantilla,
)
from etlmaster.catalogo_fase2 import (
    MAPA_SECTORIAL_BASE,
    PLANTILLAS_GENERALES,
    buscar_catalogo,
    metadatos_plantilla,
)
from etlmaster.fuentes_web import destino_autorizado, leer_api, leer_archivo_url
from etlmaster.nodos import ejecutar_accion
from etlmaster.persistencia import crear_repositorio
from etlmaster.plantillas import plantilla_por_id
from etlmaster.r_externo import MotorRscript, validar_codigo_r_editado
from etlmaster.servidor import ErrorServidor, GestorServidor
from etlmaster.tipos import Columna, Tabla

RAIZ = Path(__file__).resolve().parents[1]
CONTRASENA = "frase larga y segura"
MAX_COPIA = 100 * 1024 * 1024


@pytest.fixture()
def gestor(tmp_path):
    return GestorServidor(
        tmp_path / "servidor", iniciar_programadores=False,
        registro_abierto=True)  # apertura expresa (F7 G3 D2)


def _cuenta(gestor, correo="ana@empresa.es"):
    cuenta, token = gestor.registrar(correo, CONTRASENA, ip="203.0.113.1")
    return cuenta, token


def _rehacer_copia(contenido, cambios=None, anadir=None):
    """Copia con entradas sustituidas/añadidas, para sondas."""
    with zipfile.ZipFile(io.BytesIO(contenido)) as archivo:
        entradas = {nombre: archivo.read(nombre) for nombre in archivo.namelist()}
    for nombre, datos in (cambios or {}).items():
        if datos is None:
            entradas.pop(nombre, None)
        else:
            entradas[nombre] = datos
    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w", zipfile.ZIP_DEFLATED) as archivo:
        for nombre, datos in entradas.items():
            archivo.writestr(nombre, datos)
        for nombre, datos in (anadir or {}).items():
            if isinstance(datos, zipfile.ZipInfo):
                archivo.writestr(datos, b"destino")
            else:
                archivo.writestr(nombre, datos)
    return bufer.getvalue()


def _manifiesto(contenido):
    with zipfile.ZipFile(io.BytesIO(contenido)) as archivo:
        return json.loads(archivo.read("manifiesto.json"))


# -- 1, 4, 6: restaurar copias ------------------------------------------


@pytest.mark.parametrize(
    "entrada",
    [
        "datos//tmp/fuera.txt",
        "datos/../fuera.txt",
        "/tmp/fuera.txt",
        "datos\\..\\fuera.txt",
        "datos/C:/fuera.txt",
        "fuera.txt",
        "datos/./dentro.txt",
    ],
)
def test_restaurar_rechaza_rutas_que_escapan(gestor, tmp_path, entrada):
    cuenta, _ = _cuenta(gestor)
    copia = gestor.copia_cuenta(cuenta)
    mala = _rehacer_copia(copia, anadir={entrada: b"pwned"})
    with pytest.raises(ErrorServidor):
        gestor.restaurar_cuenta(cuenta, mala, max_bytes=MAX_COPIA)
    assert not (tmp_path / "fuera.txt").exists()
    assert not (gestor.raiz / "fuera.txt").exists()


def test_restaurar_no_escribe_en_otra_cuenta(gestor):
    ana, _ = _cuenta(gestor, "ana@empresa.es")
    luis, _ = _cuenta(gestor, "luis@empresa.es")
    carpeta_luis = gestor.carpeta_cuenta(luis.id)
    (carpeta_luis / "datos").mkdir(parents=True, exist_ok=True)
    (carpeta_luis / "datos" / "google_token.json").write_text("token-luis")
    copia = gestor.copia_cuenta(ana)
    # La sonda original: datos//<ruta absoluta del token de Luis>.
    destino = carpeta_luis / "datos" / "google_token.json"
    mala = _rehacer_copia(copia, anadir={f"datos/{destino}": b"token-robado"})
    with pytest.raises(ErrorServidor):
        gestor.restaurar_cuenta(ana, mala, max_bytes=MAX_COPIA)
    assert destino.read_text() == "token-luis"


def test_restaurar_rechaza_symlink_en_zip(gestor):
    cuenta, _ = _cuenta(gestor)
    copia = gestor.copia_cuenta(cuenta)
    enlace = zipfile.ZipInfo("datos/enlace")
    enlace.create_system = 3
    enlace.external_attr = 0o120777 << 16
    mala = _rehacer_copia(copia, anadir={"datos/enlace": enlace})
    with pytest.raises(ErrorServidor):
        gestor.restaurar_cuenta(cuenta, mala, max_bytes=MAX_COPIA)


def test_base_artesanal_rechazada_y_cuenta_sigue_usable(gestor):
    cuenta, _ = _cuenta(gestor)
    servicio = gestor.servicio_de(cuenta)
    proyecto = servicio.crear_proyecto("Intacto", "")
    copia = gestor.copia_cuenta(cuenta)
    # Base artesanal de 3 tablas con columna x, manifiesto correcto.
    import tempfile

    with tempfile.TemporaryDirectory() as temporal:
        ruta = Path(temporal) / "artesanal.db"
        with sqlite3.connect(ruta) as conexion:
            for tabla in ("proyectos", "fuentes", "nodos"):
                conexion.execute(f"CREATE TABLE {tabla} (x TEXT)")
        artesanal = ruta.read_bytes()
    mala = _rehacer_copia(copia, cambios={"etlmaster.db": artesanal})
    with pytest.raises(ErrorServidor):
        gestor.restaurar_cuenta(cuenta, mala, max_bytes=MAX_COPIA)
    # La cuenta sigue usable y con su proyecto.
    servicio = gestor.servicio_de(cuenta)
    assert [p["id"] for p in servicio.listar_proyectos()] == [proyecto["id"]]
    assert gestor.iniciar_sesion("ana@empresa.es", CONTRASENA, ip="203.0.113.2")


@pytest.mark.parametrize(
    "cambio",
    [
        {"correo": "otra@empresa.es"},
        # cuenta_id distinto con el mismo correo ya no rechaza
        # (0.11.28): es la cuenta recreada tras borrarla.
        {"version_app": "99.0.0"},
        {"version_app": "no-es-version"},
        {"formato": "otra-cosa"},
        {"version_formato": 2},
        {"creada_en": "ayer"},
    ],
)
def test_manifiesto_validado(gestor, cambio):
    cuenta, _ = _cuenta(gestor)
    copia = gestor.copia_cuenta(cuenta)
    manifiesto = _manifiesto(copia)
    manifiesto.update(cambio)
    mala = _rehacer_copia(
        copia, cambios={"manifiesto.json": json.dumps(manifiesto).encode()}
    )
    with pytest.raises(ErrorServidor):
        gestor.restaurar_cuenta(cuenta, mala, max_bytes=MAX_COPIA)


def test_copia_excluye_token_anidado_e_instaladores_y_restaurar_preserva(gestor):
    cuenta, _ = _cuenta(gestor)
    carpeta = gestor.carpeta_cuenta(cuenta.id)
    datos = carpeta / "datos"
    (datos / "sub").mkdir(parents=True, exist_ok=True)
    (datos / "google_token.json").write_text("token")
    (datos / "sub" / "google_token.json").write_text("token-anidado")
    (datos / "sub" / "instalador.exe").write_bytes(b"MZ")
    (datos / "notas.txt").write_text("notas")
    copia = gestor.copia_cuenta(cuenta)
    with zipfile.ZipFile(io.BytesIO(copia)) as archivo:
        nombres = archivo.namelist()
    assert not any("google_token" in n for n in nombres)
    assert not any(n.endswith(".exe") for n in nombres)
    assert "datos/notas.txt" in nombres
    # Lo no incluido en la copia sobrevive a restaurar.
    for nombre in ("r", "r-paquetes", "parquet", "tmp-r"):
        (datos / nombre).mkdir(exist_ok=True)
        (datos / nombre / "marcador.txt").write_text(nombre)
    (datos / "notas.txt").write_text("cambiadas")
    gestor.restaurar_cuenta(cuenta, copia, max_bytes=MAX_COPIA)
    assert (datos / "notas.txt").read_text() == "notas"
    assert (datos / "google_token.json").read_text() == "token"
    for nombre in ("r", "r-paquetes", "parquet", "tmp-r"):
        assert (datos / nombre / "marcador.txt").read_text() == nombre


def test_restaurar_no_planta_token_ni_instalador_de_la_copia(gestor):
    cuenta, _ = _cuenta(gestor)
    carpeta = gestor.carpeta_cuenta(cuenta.id)
    datos = carpeta / "datos"
    datos.mkdir(parents=True, exist_ok=True)
    (datos / "google_token.json").write_text("token-actual")
    copia = gestor.copia_cuenta(cuenta)
    mala = _rehacer_copia(
        copia,
        anadir={
            "datos/sub/google_token.json": b"token-plantado",
            "datos/instalador.msi": b"MSI",
        },
    )
    gestor.restaurar_cuenta(cuenta, mala, max_bytes=MAX_COPIA)
    assert (datos / "google_token.json").read_text() == "token-actual"
    assert not (datos / "sub" / "google_token.json").exists()
    assert not (datos / "instalador.msi").exists()


# -- 5, 7, 9: intentos, origen, contraseña y desactivar -----------------


def test_limite_intentos_atomico_con_concurrencia(tmp_path):
    gestor = GestorServidor(
        tmp_path / "servidor", iniciar_programadores=False, max_intentos=5
    )
    _cuenta(gestor)
    codigos = []
    barrera = threading.Barrier(24)

    def intentar():
        barrera.wait()
        try:
            gestor.iniciar_sesion(
                "ana@empresa.es", "contraseña equivocada", ip="203.0.113.9"
            )
            codigos.append(200)
        except ErrorServidor as error:
            codigos.append(error.codigo)

    hilos = [threading.Thread(target=intentar) for _ in range(24)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    # Antes: 24/24 llegaban a scrypt sin ningún 429.
    assert codigos.count(429) >= 24 - 5
    assert codigos.count(401) <= 5


def test_cambiar_contrasena_cierra_otras_sesiones(gestor):
    cuenta, token = _cuenta(gestor)
    _, otro_token = gestor.iniciar_sesion(
        "ana@empresa.es", CONTRASENA, ip="203.0.113.3"
    )
    with pytest.raises(ErrorServidor):
        gestor.cambiar_contrasena(cuenta, "no es la actual", "nueva frase segura", token)
    gestor.cambiar_contrasena(cuenta, CONTRASENA, "nueva frase segura", token)
    assert gestor.cuenta_de_sesion(token) is not None
    assert gestor.cuenta_de_sesion(otro_token) is None
    with pytest.raises(ErrorServidor):
        gestor.iniciar_sesion("ana@empresa.es", CONTRASENA, ip="203.0.113.4")
    assert gestor.iniciar_sesion(
        "ana@empresa.es", "nueva frase segura", ip="203.0.113.4"
    )


def test_desactivar_y_reactivar_cuenta(gestor):
    # Primera cuenta administradora; ana es usuaria desactivable.
    gestor.registrar("admin@empresa.es", CONTRASENA, ip="203.0.113.5")
    cuenta, token = _cuenta(gestor)
    gestor.servicio_de(cuenta).crear_proyecto("Guardado", "")
    gestor.fijar_cuenta_activa(cuenta, False)
    assert gestor.cuenta_de_sesion(token) is None
    with pytest.raises(ErrorServidor) as error:
        gestor.iniciar_sesion("ana@empresa.es", CONTRASENA, ip="203.0.113.5")
    assert error.value.codigo == 401  # mismo mensaje que contraseña mala
    gestor.fijar_cuenta_activa(cuenta, True)
    cuenta2, _ = gestor.iniciar_sesion("ana@empresa.es", CONTRASENA, ip="203.0.113.5")
    nombres = [p["nombre"] for p in gestor.servicio_de(cuenta2).listar_proyectos()]
    assert nombres == ["Guardado"]


def test_host_y_puerto_efectivo_e_ipv6():
    assert _host_y_puerto("127.0.0.1") == ("127.0.0.1", 80)
    assert _host_y_puerto("127.0.0.1", "https") == ("127.0.0.1", 443)
    assert _host_y_puerto("127.0.0.1:8103") == ("127.0.0.1", 8103)
    assert _host_y_puerto("[::1]:8103") == ("::1", 8103)
    assert _host_y_puerto("[::1]") == ("::1", 80)


def test_origin_con_otro_puerto_rechazado_aunque_host_sin_puerto(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/local.db")
    cliente = TestClient(crear_app(Servicio(repo)))
    # Host sin puerto = puerto 80 efectivo; Origin en 9999 es otra
    # página local y no puede operar la aplicación (CSRF local).
    respuesta = cliente.post(
        "/api/proyectos",
        json={"nombre": "CSRF"},
        headers={"Host": "127.0.0.1", "Origin": "http://127.0.0.1:9999"},
    )
    assert respuesta.status_code == 403
    # localhost y 127.0.0.1 no se mezclan.
    respuesta = cliente.post(
        "/api/proyectos",
        json={"nombre": "CSRF"},
        headers={"Host": "127.0.0.1:8103", "Origin": "http://localhost:8103"},
    )
    assert respuesta.status_code == 403
    # Mismo host y puerto sí.
    respuesta = cliente.post(
        "/api/proyectos",
        json={"nombre": "Propio"},
        headers={"Host": "127.0.0.1:8103", "Origin": "http://127.0.0.1:8103"},
    )
    assert respuesta.status_code == 201
    repo.cerrar()


def test_cambio_contrasena_por_api_exige_sesion_y_csrf(gestor):
    app = crear_app(servidor=gestor)
    cliente = TestClient(app)
    registro = cliente.post(
        "/api/cuenta/registro",
        json={"correo": "ana@empresa.es", "contrasena": CONTRASENA},
    )
    assert registro.status_code == 201
    cabeceras = {"X-CSRF-Token": registro.json()["csrf"]}
    sin_csrf = cliente.post(
        "/api/cuenta/contrasena",
        json={"actual": CONTRASENA, "nueva": "nueva frase segura"},
    )
    assert sin_csrf.status_code == 403
    cambio = cliente.post(
        "/api/cuenta/contrasena",
        json={"actual": CONTRASENA, "nueva": "nueva frase segura"},
        headers=cabeceras,
    )
    assert cambio.status_code == 200, cambio.text
    assert cliente.get("/api/proyectos").status_code == 200


# -- 2, 8: código R -------------------------------------------------------

ESCAPES_R = [
    'f <- getAnywhere("system"); resultado <- datos',
    'cat("x", file = "/tmp/fuera.txt"); resultado <- datos',
    'x <- read.dcf("/etc/passwd"); resultado <- datos',
    'dput(datos, file = "/tmp/fuera.txt"); resultado <- datos',
    'write.dcf(datos, file = "/tmp/fuera.txt"); resultado <- datos',
    'x <- Sys.glob("/*"); resultado <- datos',
    'x <- file.info("/etc/passwd"); resultado <- datos',
    'x <- str2lang("system(1)"); resultado <- datos',
    "x <- sys.status(); resultado <- datos",
    'x <- eval(parse(text = "1")); resultado <- datos',
    "x <- ls(); resultado <- datos",
    'x <- apropos("sys"); resultado <- datos',
]


@pytest.mark.parametrize("codigo", ESCAPES_R)
def test_escapes_r_rechazados(codigo):
    with pytest.raises(ValueError):
        validar_codigo_r_editado(codigo)


def test_codigo_r_legitimo_sigue_valiendo():
    validar_codigo_r_editado(
        'cat("hola\\n"); resultado <- data.frame(media = mean(datos$importe))'
    )
    validar_codigo_r_editado(
        "resultado <- datos[datos$importe > 10, ]; print(nrow(resultado))"
    )


def _tabla_si():
    return Tabla(
        (Columna("respuesta", "texto"), Columna("importe", "numero")),
        [
            {"respuesta": "sí", "importe": 10},
            {"respuesta": "sí", "importe": 20},
            {"respuesta": "no", "importe": 5},
        ],
    )


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="sin R en este equipo")
def test_r_binomial_si_con_locale_posix(tmp_path, monkeypatch):
    monkeypatch.setenv("LANG", "POSIX")
    monkeypatch.setenv("LC_ALL", "POSIX")
    motor = MotorRscript(datos_dir=tmp_path / "datos", modo_servidor=True)
    salida = motor.ejecutar_codigo_banco(
        _tabla_si(),
        'resultado <- data.frame(exitos = sum(datos$respuesta == "sí"), '
        "media = mean(datos$importe))",
        1,
    )
    fila = salida["tabla"]["filas"][0]
    assert fila["exitos"] == 2
    assert abs(fila["media"] - 35 / 3) < 1e-9


def test_entorno_r_fuerza_utf8(tmp_path):
    motor = MotorRscript(datos_dir=tmp_path / "datos")
    entorno = motor._entorno()
    if os.name != "nt":
        assert entorno["LANG"] == "C.UTF-8"
        assert entorno["LC_ALL"] == "C.UTF-8"
    dockerfile = (RAIZ / "Dockerfile").read_text(encoding="utf-8")
    assert "LANG=C.UTF-8" in dockerfile and "LC_ALL=C.UTF-8" in dockerfile


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="sin R en este equipo")
def test_r_servidor_sin_aislamiento_falla_cerrado(tmp_path, monkeypatch):
    import etlmaster.r_externo as r_externo

    rscript = shutil.which("Rscript")
    monkeypatch.setattr(r_externo.shutil, "which", lambda nombre: None)
    motor = MotorRscript(datos_dir=tmp_path / "datos", modo_servidor=True)
    # candidatos_rscript usa which: se inyecta la ruta real a mano.
    monkeypatch.setattr(motor, "candidatos_rscript", lambda: [("prueba", rscript)])
    fuera = tmp_path / "fuera.txt"
    with pytest.raises(ValueError, match="cat|aislamiento|bubblewrap"):
        motor.ejecutar_codigo_banco(
            _tabla_si(),
            f'cat("x", file = "{fuera}"); resultado <- datos',
            1,
        )
    assert not fuera.exists()
    # Ni siquiera código legítimo corre sin aislamiento en servidor.
    with pytest.raises(ValueError, match="aislamiento|bubblewrap"):
        motor.ejecutar_codigo_banco(_tabla_si(), "resultado <- datos", 1)


# -- 3: clave API y SSRF ---------------------------------------------------


def test_destino_autorizado():
    destinos = "https://api.ejemplo.com, *.ejemplo.com, otro.es:8443"
    assert destino_autorizado("https://api.ejemplo.com/v1", destinos)
    assert destino_autorizado("https://datos.ejemplo.com/v1", destinos)
    assert not destino_autorizado("https://ejemplo.com/v1", destinos)
    assert not destino_autorizado("https://api.ejemplo.com.evil.es/v1", destinos)
    assert destino_autorizado("https://otro.es:8443/v1", destinos)
    assert not destino_autorizado("https://otro.es/v1", destinos)
    assert not destino_autorizado("https://api.ejemplo.com/v1", "")


def _servicio(tmp_path, modo_servidor):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/s.db")
    return Servicio(repo, modo_servidor=modo_servidor), repo


def test_clave_api_no_viaja_a_destino_no_autorizado(tmp_path, monkeypatch):
    monkeypatch.setenv("ETLMASTER_FUENTE_API_CLAVE", "clave-global")
    monkeypatch.setenv("ETLMASTER_FUENTE_API_DESTINOS", "https://api.ejemplo.com")
    servicio, repo = _servicio(tmp_path, modo_servidor=True)
    assert servicio._clave_api(True, "https://api.ejemplo.com/v1") == "clave-global"
    with pytest.raises(ValueError, match="no está autorizado"):
        servicio._clave_api(True, "https://atacante.example/v1")
    repo.cerrar()


def test_clave_api_servidor_sin_destinos_no_viaja(tmp_path, monkeypatch):
    monkeypatch.setenv("ETLMASTER_FUENTE_API_CLAVE", "clave-global")
    monkeypatch.setenv("ETLMASTER_FUENTE_API_DESTINOS", "")
    servicio, repo = _servicio(tmp_path, modo_servidor=True)
    with pytest.raises(ValueError, match="ETLMASTER_FUENTE_API_DESTINOS"):
        servicio._clave_api(True, "https://api.ejemplo.com/v1")
    repo.cerrar()
    # En local sin lista manda quien escribió la dirección (diseño
    # declarado); con lista se respeta igual que en servidor.
    local, repo = _servicio(tmp_path, modo_servidor=False)
    assert local._clave_api(True, "https://api.ejemplo.com/v1") == "clave-global"
    repo.cerrar()


@pytest.mark.parametrize(
    "direccion",
    [
        "http://127.0.0.1:8103/api/salud",
        "http://localhost:8103/api/salud",
        "http://[::1]:8103/api/salud",
        "http://192.168.1.10/datos.csv",
        "http://10.0.0.5/datos.csv",
        "http://169.254.169.254/latest/meta-data/",
    ],
)
def test_ssrf_internas_bloqueadas_en_servidor(direccion):
    def transporte(peticion):
        return httpx.Response(200, json=[{"a": 1}])

    with pytest.raises(ValueError, match="red interna|interna"):
        leer_api(
            direccion,
            transporte=httpx.MockTransport(transporte),
            bloquear_internas=True,
        )
    with pytest.raises(ValueError, match="red interna|interna"):
        leer_archivo_url(
            direccion,
            transporte=httpx.MockTransport(transporte),
            bloquear_internas=True,
        )


def test_ssrf_redireccion_a_interna_bloqueada():
    def transporte(peticion):
        if "publico" in str(peticion.url):
            return httpx.Response(
                302, headers={"Location": "http://127.0.0.1:8103/api/salud"}
            )
        return httpx.Response(200, json=[{"a": 1}])

    with pytest.raises(ValueError, match="red interna|interna"):
        leer_api(
            "https://publico.example/datos",
            transporte=httpx.MockTransport(transporte),
            bloquear_internas=True,
        )


def test_sin_bloqueo_local_sigue_como_siempre():
    def transporte(peticion):
        return httpx.Response(200, json=[{"a": 1}])

    columnas, filas = leer_api(
        "http://127.0.0.1:9999/datos",
        transporte=httpx.MockTransport(transporte),
        bloquear_internas=False,
    )
    assert columnas == ["a"] and filas == [{"a": 1}]


# -- 10, 11, 12: variantes, búsqueda y ajuste de columnas -----------------


def _huella_plantilla(plantilla):
    return json.dumps(
        {
            "pasos": plantilla["pasos"],
            "salida": plantilla["salida"],
            "informe": plantilla.get("informe"),
        },
        sort_keys=True,
        default=str,
    )


def _valor_sintetico(nombre, tipo, i):
    if tipo in ("numero", "entero", "porcentaje", "duracion"):
        return [10, 20, 30, 40, 50, 60][i % 6] + i // 6
    if tipo in ("fecha", "fecha_hora"):
        return date(2026, 1, 5) + timedelta(days=31 * i)
    if tipo == "si_no":
        return i % 2 == 0
    if tipo == "email":
        return f"persona{i % 3}@ejemplo.es"
    if "estado" in nombre:
        return ["pagada", "pendiente", "pendiente", "pagada", "anulada", "pendiente"][i % 6]
    if nombre == "tipo":
        return ["emitida", "recibida"][i % 2]
    if "laborable" in nombre:
        return ["sí", "no"][i % 2]
    if nombre == "mes" or "periodo" in nombre:
        return f"2026-{i % 6 + 1:02d}"
    if "canal" in nombre:
        return ["web", "telefono"][i % 2]
    return f"{nombre} {i % 3}"


def _ejecutar_plantilla(plantilla):
    tablas = {}
    for fuente in plantilla["fuentes"]:
        columnas = tuple(Columna(n, t) for n, t in fuente["columnas"])
        filas = [
            {n: _valor_sintetico(n, t, i) for n, t in fuente["columnas"]}
            for i in range(6)
        ]
        tablas[fuente["clave"]] = Tabla(columnas, filas)
    for paso in plantilla["pasos"]:
        resultado = ejecutar_accion(
            paso["accion"],
            copy.deepcopy(paso["parametros"]),
            [tablas[e] for e in paso["entradas"]],
        )
        tablas[paso["clave"]] = resultado.tabla
    return tablas[plantilla["salida"]["entrada"]]


def test_ninguna_variante_identica_sin_declarar():
    for base in PLANTILLAS_GENERALES:
        preseleccionada = next(
            v["id"] for v in base["variantes"] if v["preseleccionada"]
        )
        plantilla = plantilla_por_id(base["id"])
        _aplicar_variante_plantilla(plantilla, base["id"], preseleccionada, None)
        huella = _huella_plantilla(plantilla)
        for variante in base["variantes"]:
            if variante["id"] == preseleccionada:
                continue
            otra = plantilla_por_id(base["id"])
            nota = _aplicar_variante_plantilla(
                otra, base["id"], variante["id"], None
            )
            if _huella_plantilla(otra) == huella:
                assert (base["id"], variante["id"]) in VARIANTES_IDENTICAS_DECLARADAS
                assert nota  # declarada en llano, no en silencio
    for sectorial_id, mapa in MAPA_SECTORIAL_BASE.items():
        huella = _huella_plantilla(plantilla_por_id(sectorial_id))
        for variante in metadatos_plantilla(sectorial_id)["variantes"]:
            if variante["id"] == mapa["variante_preseleccionada"]:
                continue
            otra = plantilla_por_id(sectorial_id)
            _aplicar_variante_plantilla(otra, mapa["base_id"], variante["id"], None)
            assert _huella_plantilla(otra) != huella, (sectorial_id, variante["id"])


def test_todas_las_variantes_ejecutan_con_sus_huecos():
    fallos = []
    for base in PLANTILLAS_GENERALES:
        for variante in base["variantes"]:
            plantilla = plantilla_por_id(base["id"])
            try:
                _aplicar_variante_plantilla(
                    plantilla, base["id"], variante["id"], None
                )
                _ejecutar_plantilla(plantilla)
            except Exception as error:  # noqa: BLE001 - barrido completo
                fallos.append((base["id"], variante["id"], str(error)[:160]))
    for sectorial_id, mapa in MAPA_SECTORIAL_BASE.items():
        for variante in metadatos_plantilla(sectorial_id)["variantes"]:
            plantilla = plantilla_por_id(sectorial_id)
            try:
                if variante["id"] != mapa["variante_preseleccionada"]:
                    _aplicar_variante_plantilla(
                        plantilla, mapa["base_id"], variante["id"], None
                    )
                _ejecutar_plantilla(plantilla)
            except Exception as error:  # noqa: BLE001 - barrido completo
                fallos.append((sectorial_id, variante["id"], str(error)[:160]))
    assert fallos == []


def test_nombre_exacto_sectorial_primero_con_puntuacion_y_espacios():
    for sectorial_id, mapa in MAPA_SECTORIAL_BASE.items():
        assert buscar_catalogo(mapa["nombre"])[0]["plantilla_id"] == sectorial_id
        ruidoso = "  " + mapa["nombre"].upper() + "!! "
        assert buscar_catalogo(ruidoso)[0]["plantilla_id"] == sectorial_id
        con_comas = mapa["nombre"].replace(" ", ",  ")
        assert buscar_catalogo(con_comas)[0]["plantilla_id"] == sectorial_id


def test_palabra_suelta_no_cambia_variante_y_frase_si():
    vencidos = buscar_catalogo("vencidos")
    base = next(r for r in vencidos if r["plantilla_id"] == "sec-vencimientos-proximos")
    assert base["variante_id"] == "orden-urgencia"  # preseleccionada
    solo = buscar_catalogo("solo vencidos")
    base = next(r for r in solo if r["plantilla_id"] == "sec-vencimientos-proximos")
    assert base["variante_id"] == "solo-vencidos"
    # Buscar el nombre exacto tampoco cambia la variante.
    exacto = buscar_catalogo("Cobros e impagos")[0]
    assert exacto["variante_id"] == "solo-vencidos"


def test_busqueda_sin_subcadenas_de_palabras_vacias():
    assert buscar_catalogo("a") == []
    assert buscar_catalogo("de") == []
    assert buscar_catalogo("y") == []


def test_ui_busqueda_usa_backend():
    interfaz = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
    assert '"/api/plantillas/buscar?texto="' in interfaz
    assert "pintarResultadosBusqueda" in interfaz
    assert 'id="cambiar-contrasena"' in interfaz
    assert '"/api/cuenta/contrasena"' in interfaz


def test_ajuste_columnas_validado(tmp_path):
    servicio, repo = _servicio(tmp_path, modo_servidor=False)
    with pytest.raises(ValueError, match="no salen de esta plantilla"):
        servicio.crear_proyecto_desde_plantilla(
            "gen-juntar-dos-archivos", "", ["columna-que-no-existe"]
        )
    with pytest.raises(ValueError):
        servicio.crear_proyecto_desde_plantilla(
            "gen-juntar-dos-archivos", "", {"columnas": "entidad"}
        )
    with pytest.raises(ValueError):
        servicio.crear_proyecto_desde_plantilla("gen-juntar-dos-archivos", "", 42)
    assert servicio.listar_proyectos() == []
    repo.cerrar()


def test_version_01110():
    assert 'version = "0.11.122"' in (RAIZ / "pyproject.toml").read_text(
        encoding="utf-8"
    )
    assert '__version__ = "0.11.122"' in (
        RAIZ / "src/etlmaster/__init__.py"
    ).read_text(encoding="utf-8")
