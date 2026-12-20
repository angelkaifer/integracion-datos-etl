"""Corrección P3-resto G4.1 tras re-QA ciega entera 0.11.258.

0 defectos / 1 parcial (punto 16, textos verdad): la nota superior
del formulario BD y la ayuda de la tarjeta «Llaves de fuentes»
seguían diciendo que desde el formulario de carga no se guarda,
omitendo su casilla, y cargar BD marcándola dejaba dos hechos de
registro contradictorios. Barrido completo de afirmaciones sobre
guardar/no guardar contraseña/token/llave (interfaz, aplicación,
registro, ayuda, docs, SECURITY, textos API) en local llavero y
servidor cifrado, con casilla y sin casilla, carga, recarga/
actualizar y escritura: cada texto dice la verdad de su camino y
el registro al cargar deja un solo hecho con esa verdad.
"""

import json
from pathlib import Path

import pytest

from etlmaster import __version__, aplicacion
from etlmaster.aplicacion import Servicio
from etlmaster.bases_datos import guia_usuario_solo_lectura
from etlmaster.llaves import ErrorLlave, referencia_fuente
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
DASHBOARD_JS = (
    RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
        encoding="utf-8")
SECURITY = (RAIZ / "SECURITY.md").read_text(encoding="utf-8")
CENTINELA = "llave-centinela-p3-resto"
MAESTRA = "maestra-servidor-p3-resto-larga"


def _plano(texto):
    return " ".join(texto.split())


class LlaveroFalso:
    def __init__(self):
        self.valores = {}
        self.bloqueado = False

    def _comprobar(self):
        if self.bloqueado:
            raise ErrorLlave(
                "llavero bloqueado de prueba", clase="bloqueado")

    def guardar(self, referencia, valor):
        self._comprobar()
        self.valores[referencia] = valor

    def leer(self, referencia):
        self._comprobar()
        return self.valores.get(referencia)

    def borrar(self, referencia):
        self._comprobar()
        self.valores.pop(referencia, None)

    def tiene(self, referencia):
        return self.leer(referencia) is not None

    def descripcion(self):
        return "En el llavero falso de prueba."


@pytest.fixture()
def llavero():
    return LlaveroFalso()


@pytest.fixture()
def servicio(tmp_path, llavero):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/p3.db")
    yield Servicio(
        repo, retencion_cargas=0, llavero=llavero,
        dormir_pasada=lambda segundos: None)
    repo.cerrar()


def _driver_falso(monkeypatch, recibidas):
    def leer_falso(tipo, servidor, puerto, base, usuario,
                   contrasena, tabla, direccion_fijada=None):
        recibidas.append(contrasena)
        return ["fecha", "importe"], [
            {"fecha": "2026-12-01", "importe": 10}]

    monkeypatch.setattr(
        aplicacion.bases_datos, "leer_tabla_bd", leer_falso)


def _cargar_bd(servicio, monkeypatch, *, guardar, contrasena=CENTINELA,
               tabla="ventas_bd"):
    recibidas = []
    _driver_falso(monkeypatch, recibidas)
    pid = servicio.crear_proyecto(f"Tienda {tabla}")["id"]
    fuente = servicio.cargar_base_datos(pid, {
        "tipo": "postgres", "servidor": "93.184.216.34",
        "puerto": 5432, "base_datos": "demo", "usuario": "lectura",
        "contrasena": contrasena, "tabla": tabla,
        "guardar_llave": guardar})
    return pid, fuente, recibidas


def _hechos(servicio, pid):
    return servicio.listar_registro(pid)["hechos"]


def test_version_011259():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


# --- (a)/(b) y barrido de textos --------------------------------------


def test_textos_verdad_casilla_en_todos_los_caminos():
    html = _plano(HTML)
    # (a) nota superior del formulario BD: nombra su propia casilla.
    assert "no se guarda salvo que marques abajo «Guardar la " \
        "contraseña como llave de esta fuente»" in html
    assert "no se guarda desde aquí" not in html
    # (b) tarjeta Llaves de fuentes: casilla al cargar o aquí;
    # la tecleada al actualizar no se guarda.
    assert "La contraseña tecleada al cargar no se guarda salvo " \
        "que marques en ese formulario" in html
    assert "La tecleada al actualizar no se guarda" in html
    assert "no se guarda desde ese formulario" not in html
    assert "solo se guarda si la guardas aquí" not in html
    # Asistente de protección y ayuda del Dashboard: misma verdad,
    # sin atribuir la llave guardada solo a Ajustes.
    assert "guardar llave en ese formulario o guardes la llave en" in html
    assert "si la guardaste al cargar con su casilla o en " \
        "Ajustes" in html
    assert "salvo la llave que guardes en Ajustes" not in html
    # Casilla API: dónde queda, como la de BD.
    assert html.count("nunca en el proyecto ni en copias") >= 2
    # Escritura separada: no reutiliza la llave de leer.
    assert "no se reutiliza la llave guardada para leer" in html
    # Guía del usuario que solo mira: casilla y dónde queda.
    guia = guia_usuario_solo_lectura("postgres")["texto"]
    assert "no se guardará salvo que marques guardarla como " \
        "llave de esta fuente" in guia
    assert "cada vez y no se guarda" not in guia
    # SECURITY y docs: cargar con casilla, actualizar sin guardar,
    # token API igual, llavero local y cifrado servidor.
    seguridad = _plano(SECURITY)
    assert "La contraseña tecleada al cargar **no se guarda** " \
        "salvo que la persona marque en ese formulario" in seguridad
    assert "el token de una API igual, con su casilla" in seguridad
    assert "La contraseña tecleada al actualizar" in seguridad
    assert "llavero del sistema operativo" in seguridad
    assert "cifrada en reposo por cuenta" in seguridad
    formatos = _plano((RAIZ / "docs/formatos-y-bases-de-datos.md")
                      .read_text(encoding="utf-8"))
    assert "solo vive en la conexión del momento" not in formatos
    assert "La tecleada al actualizar y la de escribir no se " \
        "guardan" in formatos
    servidor = _plano((RAIZ / "docs/modo-servidor.md").read_text(
        encoding="utf-8"))
    assert "llaves de fuentes cifradas por cuenta" in servidor
    assert "sin llaves guardadas de fuentes" in servidor
    env = (RAIZ / ".env.example").read_text(encoding="utf-8")
    assert "ETLMASTER_LLAVE_MAESTRA" in env
    # Módulos que conectan: no guardan ellos; guardar es de quien
    # llama y fuera del proyecto.
    for ruta in ("src/etlmaster/bases_datos.py",
                 "src/etlmaster/fuentes_web.py"):
        texto = _plano((RAIZ / ruta).read_text(encoding="utf-8"))
        assert "no se guarda ni cifrada" not in texto
        assert "fuera del proyecto" in texto
    # Actualizar ahora (dashboard.js): la tecleada no se guarda.
    js = _plano(DASHBOARD_JS)
    assert "la que escribas aquí no se" in js
    assert "contraseña en el momento, nunca guardada" not in js


# --- (c) registro al cargar BD, ambos caminos -------------------------


def test_cargar_bd_con_casilla_un_solo_hecho_verdad(
        servicio, llavero, monkeypatch):
    pid, fuente, recibidas = _cargar_bd(
        servicio, monkeypatch, guardar=True)
    assert recibidas == [CENTINELA]
    assert "aviso_llave" not in fuente
    assert llavero.valores[referencia_fuente(fuente["id"])] == \
        CENTINELA
    hechos = _hechos(servicio, pid)
    conectada = [h for h in hechos
                 if h["tipo"] == "fuente_conectada"]
    assert len(conectada) == 1
    texto = conectada[0]["texto"]
    assert "quedó guardada como llave de esta fuente en el " \
        "llavero de este equipo, nunca en el proyecto" in texto
    assert "no se ha guardado" not in texto
    # Sin segundo hecho que lo contradiga ni lo repita.
    assert not [h for h in hechos if h["tipo"] == "llave_guardada"]
    assert CENTINELA not in json.dumps(hechos, default=str)
    assert CENTINELA not in json.dumps(fuente)


def test_cargar_bd_sin_casilla_no_guardada(
        servicio, llavero, monkeypatch):
    pid, fuente, _recibidas = _cargar_bd(
        servicio, monkeypatch, guardar=False)
    assert llavero.valores == {}
    hechos = _hechos(servicio, pid)
    conectada = [h for h in hechos
                 if h["tipo"] == "fuente_conectada"]
    assert len(conectada) == 1
    assert "la tecleada no se ha guardado" in conectada[0]["texto"]
    assert "quedó guardada" not in conectada[0]["texto"]
    assert CENTINELA not in json.dumps(hechos, default=str)


def test_cargar_bd_casilla_fallo_y_sin_valor_declarados(
        servicio, llavero, monkeypatch):
    llavero.bloqueado = True
    pid, fuente, _r = _cargar_bd(
        servicio, monkeypatch, guardar=True, tabla="ventas_fallo")
    assert "no se ha guardado" in fuente["aviso_llave"]
    texto = next(h["texto"] for h in _hechos(servicio, pid)
                 if h["tipo"] == "fuente_conectada")
    assert "se marcó guardarla como llave de esta fuente, pero " \
        "no se ha guardado" in texto
    assert "quedó guardada" not in texto
    llavero.bloqueado = False
    pid2, fuente2, _r2 = _cargar_bd(
        servicio, monkeypatch, guardar=True, contrasena="",
        tabla="ventas_sin_clave")
    assert "no se escribió contraseña" in fuente2["aviso_llave"]
    assert llavero.valores == {}
    texto2 = next(h["texto"] for h in _hechos(servicio, pid2)
                  if h["tipo"] == "fuente_conectada")
    assert "no se ha guardado ninguna llave" in texto2
    assert CENTINELA not in json.dumps(
        _hechos(servicio, pid), default=str)


def test_cargar_bd_con_casilla_servidor_cifrada(
        tmp_path, monkeypatch):
    datos = tmp_path / "cuenta" / "datos"
    datos.mkdir(parents=True)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/srv.db")
    servicio = Servicio(
        repo, retencion_cargas=0, modo_servidor=True,
        datos_dir=datos, cuenta_id="cuenta-p3",
        llave_maestra=MAESTRA,
        dormir_pasada=lambda segundos: None)
    try:
        pid, fuente, _r = _cargar_bd(
            servicio, monkeypatch, guardar=True)
        assert "aviso_llave" not in fuente
        texto = next(h["texto"] for h in _hechos(servicio, pid)
                     if h["tipo"] == "fuente_conectada")
        assert "quedó guardada como llave de esta fuente cifrada " \
            "en tu cuenta del servidor, nunca en el proyecto" \
            in texto
        assert "no se ha guardado" not in texto
        archivo = datos / "llaves_cifradas.json"
        assert CENTINELA.encode() not in archivo.read_bytes()
        assert CENTINELA not in json.dumps(
            _hechos(servicio, pid), default=str)
    finally:
        repo.cerrar()


# --- API, Access/SQLite, probar y escritura ---------------------------


def test_cargar_api_con_y_sin_casilla_registro_verdad(
        servicio, llavero, monkeypatch):
    def leer_falso(direccion, clave=None, bloquear_internas=False):
        assert clave == CENTINELA
        return ["fecha"], [{"fecha": "2026-12-01"}]

    monkeypatch.setattr(
        aplicacion.fuentes_web, "leer_api", leer_falso)
    pid = servicio.crear_proyecto("API con casilla")["id"]
    fuente = servicio.cargar_api(
        pid, "https://ejemplo.invalid/ventas", pide_clave=True,
        clave=CENTINELA, guardar_llave=True)
    assert llavero.valores[referencia_fuente(fuente["id"])] == \
        CENTINELA
    hechos = _hechos(servicio, pid)
    texto = next(h["texto"] for h in hechos
                 if h["tipo"] == "fuente_conectada")
    assert "quedó guardado como llave de esta fuente en el " \
        "llavero de este equipo, nunca en el proyecto" in texto
    assert "no se ha guardado" not in texto
    assert not [h for h in hechos if h["tipo"] == "llave_guardada"]

    pid2 = servicio.crear_proyecto("API sin casilla")["id"]
    servicio.cargar_api(
        pid2, "https://ejemplo.invalid/otras", pide_clave=True,
        clave=CENTINELA, guardar_llave=False)
    texto2 = next(h["texto"] for h in _hechos(servicio, pid2)
                  if h["tipo"] == "fuente_conectada")
    assert "El token tecleado no se ha guardado" in texto2
    assert len(llavero.valores) == 1
    assert CENTINELA not in json.dumps(hechos, default=str)


def test_frase_llave_access_sqlite_y_actualizar(servicio):
    frase = servicio._frase_llave_bd
    assert "quedó guardada como llave" in frase(
        "access", llave="guardada")
    assert "la tecleada no se ha guardado" in frase("access")
    assert "esa tecleada no se ha guardado" in frase(
        "postgres", actualizada=True)
    assert "al probar no se ha guardado" in frase(
        "postgres", probando=True)
    assert "SQLite no pide contraseña que guardar" in frase(
        "sqlite", llave="fallo")
    assert "sin contraseña" in frase("sqlite")


def test_probar_y_escribir_no_guardan_ni_ignoran_casilla(servicio):
    with pytest.raises(ValueError, match="Probar la conexión no "
                                         "guarda"):
        servicio.probar_base_datos({
            "tipo": "postgres", "servidor": "93.184.216.34",
            "base_datos": "demo", "contrasena": CENTINELA,
            "guardar_llave": True})
    for metodo in (servicio.previsualizar_exportacion_bd,
                   servicio.exportar_salida_bd,
                   servicio.exportar_copia_informe_bd):
        with pytest.raises(ValueError, match="no guarda ninguna "
                                             "llave"):
            metodo("proyecto-x", "salida-x", {
                "tipo": "postgres", "contrasena": CENTINELA,
                "guardar_llave": True, "confirmado": True})
