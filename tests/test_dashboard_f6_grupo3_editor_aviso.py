"""F6 Grupo 3: editor flotante A «Avisarme cuando…» (matriz 21).

Visual A elegida por Angel: desde el indicador, frase por piezas,
propuesta desde el histórico, «dentro de ETLMaster al entrar» y
silencio salvo urgente. Sin centro todavía (G4), sin correo y sin
tocar Programar. El editor solo presenta y recoge: frase, propuesta,
vista previa y evaluación salen del servidor.
Cuentas a mano: S1 ticket medio 32/31/29/28,40/29,50/30,50/33 con
recorte Sevilla; S10 propuesta 29 €, normal 32–35 €.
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

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)

CSV_S1 = (
    b"fecha,provincia,canal,cliente_nombre,importe\n"
    b"2026-12-07,Sevilla,web,Cliente Secreto,32\n"
    b"2026-12-08,Sevilla,web,Cliente Secreto,31\n"
    b"2026-12-09,Sevilla,web,Cliente Secreto,29\n"
    b"2026-12-10,Sevilla,web,Cliente Secreto,28.4\n"
    b"2026-12-11,Sevilla,web,Cliente Secreto,29.5\n"
    b"2026-12-12,Sevilla,web,Cliente Secreto,30.5\n"
    b"2026-12-13,Sevilla,web,Cliente Secreto,33\n"
    b"2026-12-13,Cadiz,web,Otro Secreto,100\n"
)


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f6g3.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(repo, retencion_cargas=0,
                        reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _proyecto(servicio, csv=CSV_S1, nombre="Tienda"):
    pid = servicio.crear_proyecto(nombre)["id"]
    servicio.subir_fuente(pid, "ventas.csv", csv)
    flujo = servicio.obtener_flujo(pid)
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida_nodo = f"salida-{pid[:8]}"
    nodos = list(flujo["nodos"]) + [{
        "id": salida_nodo, "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 600, "y": 40}]
    servicio.guardar_flujo(pid, nodos, [{
        "id": f"c-{pid[:8]}", "origen_id": fuente["id"],
        "destino_id": salida_nodo, "salida": "correcta", "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    salida_id = servicio.repo.listar_salidas(pid)[0].id
    return pid, salida_id


def _regla_ticket(salida_id, **cambios):
    regla = {
        "salida_id": salida_id,
        "titulo_cifra": "ticket medio",
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "recorte": {"filtros": [
            {"columna": "provincia", "valores": ["Sevilla"]}]},
        "ventana": {"granularidad": "dia"},
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 30, "persistencia": 3},
        "urgencia": "menor",
        "silencio": {"desde": "22:00", "hasta": "08:00"},
    }
    regla.update(cambios)
    return regla


def test_p10_p20_silencio_guardado_es_lo_elegido(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    assert creada["silencio"] == {"desde": "22:00", "hasta": "08:00"}
    assert "Silencio de 22:00 a 08:00" in creada["silencio_declarado"]
    assert "salvo lo urgente" in creada["silencio_declarado"]
    leida = servicio.obtener_regla_aviso(pid, creada["id"])
    assert leida["regla"]["silencio"] == {"desde": "22:00", "hasta": "08:00"}
    # Sin silencio elegido también se guarda tal cual.
    sin = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, silencio=None,
        condicion={"tipo": "umbral", "comparador": "mayor",
                   "umbral": 40, "persistencia": 1}))
    assert sin["silencio"] is None
    assert sin["silencio_declarado"].startswith("Sin silencio")
    # Regla anterior al editor (sin clave): no se inventa preferencia.
    vieja = _regla_ticket(
        salida_id,
        condicion={"tipo": "umbral", "comparador": "mayor",
                   "umbral": 50, "persistencia": 1})
    del vieja["silencio"]
    creada_vieja = servicio.crear_regla_aviso(pid, vieja)
    assert creada_vieja["silencio"] is None


def test_p8_silencio_imposible_error_que_ensena(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    for silencio in ({"desde": "22:00", "hasta": "22:00"},
                     {"desde": "25:00", "hasta": "08:00"},
                     {"desde": "22", "hasta": "08:00"},
                     {"desde": "22:00"}):
        with pytest.raises(ValueError, match="silencio"):
            servicio.crear_regla_aviso(
                pid, _regla_ticket(salida_id, silencio=silencio))
    assert servicio.listar_reglas_aviso(pid) == []


def test_p13_contexto_reglas_de_esta_cifra_sin_mezclar(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    # Otra cifra (suma) y otro recorte: no son «esta cifra».
    servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id,
        receta={"rol": "indicador_medida", "medida": "importe",
                "agregacion": "suma", "formato": "moneda"},
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 100, "persistencia": 1}))
    servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, recorte={"filtros": []},
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 25, "persistencia": 1}))
    contexto = servicio.contexto_editor_aviso(pid, {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_media", "medida": "importe"},
        "recorte": {"filtros": [
            {"columna": "provincia", "valores": ["Sevilla"]}]},
    })
    reglas = contexto["reglas_de_esta_cifra"]
    assert [r["id"] for r in reglas] == [creada["id"]]
    assert reglas[0]["frase"].startswith("Avísame si ticket medio")
    assert reglas[0]["estado"] == "activa"
    assert reglas[0]["pasando_ahora"] is False
    # Columnas de entidad con marca personal y sin valores (G3-19).
    columnas = {c["nombre"]: c for c in contexto["columnas_entidad"]}
    assert columnas["cliente_nombre"]["personal"] is True
    assert columnas["provincia"]["personal"] is False
    assert "cliente_nombre" in contexto["columnas_personales"]
    texto = json.dumps(contexto, ensure_ascii=False)
    assert "Cliente Secreto" not in texto
    assert "Otro Secreto" not in texto
    # Fuentes con su cadencia declarada o su ausencia declarada.
    assert contexto["fuentes"]
    assert "cadencia_dias" in contexto["fuentes"][0]


def test_p11_p13_pasando_ahora_es_el_episodio_abierto(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    # Con S1 y persistencia 3 la racha mié-vie ya pasó y el domingo
    # resolvió; umbral 31 con 1 día: el domingo 33 no pasa. Se usa
    # persistencia 3 y umbral 34: mié, jue, vie, sáb y dom bajo 34.
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id,
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 34, "persistencia": 3}))
    assert "ya está pasando" in creada["declaracion"]
    assert creada["pasando_ahora"] is True
    contexto = servicio.contexto_editor_aviso(pid, {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_media", "medida": "importe"},
        "recorte": {"filtros": [
            {"columna": "provincia", "valores": ["Sevilla"]}]},
    })
    assert contexto["reglas_de_esta_cifra"][0]["pasando_ahora"] is True


def test_p14_borrar_con_deshacer_y_personal_no_viaja(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id,
        recorte={"filtros": [
            {"columna": "cliente_nombre",
             "valores": ["Cliente Secreto"]}]}))
    assert "Cliente Secreto" not in json.dumps(creada)
    borrada = servicio.borrar_regla_aviso(pid, creada["id"], True)
    assert borrada["deshacer_token"]
    assert "Cliente Secreto" not in json.dumps(borrada)
    assert servicio.listar_reglas_aviso(pid) == []
    vuelta = servicio.deshacer_borrado_regla_aviso(
        pid, borrada["deshacer_token"])
    assert vuelta["frase"] == creada["frase"]
    assert "Borrado deshecho" in vuelta["declaracion"]
    assert "Cliente Secreto" not in json.dumps(vuelta)
    # El recorte personal volvió entero por dentro: la frase sigue
    # tapada y la regla vigila al mismo cliente.
    assert "(dato personal oculto)" in vuelta["frase"]
    # El token no sirve dos veces.
    with pytest.raises(ValueError, match="deshacer"):
        servicio.deshacer_borrado_regla_aviso(
            pid, borrada["deshacer_token"])


def test_p12_editar_solo_silencio_no_duplica_episodio(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id,
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 34, "persistencia": 3}))
    episodios_antes = servicio.listar_episodios_aviso(pid)
    assert len([e for e in episodios_antes
                if e["estado"] == "abierto"]) == 1
    editada = servicio.editar_regla_aviso(
        pid, creada["id"],
        _regla_ticket(
            salida_id, silencio={"desde": "23:00", "hasta": "07:00"},
            condicion={"tipo": "umbral", "comparador": "menor",
                       "umbral": 34, "persistencia": 3}))
    assert editada["silencio"] == {"desde": "23:00", "hasta": "07:00"}
    episodios = servicio.listar_episodios_aviso(pid)
    assert len([e for e in episodios if e["estado"] == "abierto"]) == 1
    assert episodios[0]["id"] == episodios_antes[0]["id"]


def test_api_contexto_y_deshacer(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    cliente = TestClient(crear_app(servicio))
    base = f"/api/proyectos/{pid}/dashboard/avisos"
    respuesta = cliente.post(f"{base}/contexto-editor", json={
        "datos": {"salida_id": salida_id,
                  "receta": {"rol": "indicador_media",
                             "medida": "importe"},
                  "recorte": {"filtros": []}}})
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["reglas_de_esta_cifra"] == []
    creada = cliente.post(f"{base}/reglas", json={
        "regla": _regla_ticket(salida_id)})
    assert creada.status_code == 201, creada.text
    regla_id = creada.json()["id"]
    borrada = cliente.delete(f"{base}/reglas/{regla_id}?confirmar=true")
    assert borrada.status_code == 200, borrada.text
    token = borrada.json()["deshacer_token"]
    vuelta = cliente.post(f"{base}/deshacer-borrado",
                          json={"datos": {"token": token}})
    assert vuelta.status_code == 200, vuelta.text
    assert vuelta.json()["frase"] == creada.json()["frase"]


def test_editor_en_la_interfaz_sin_promesas_falsas():
    # Entrada a un gesto y diálogo flotante opaco (G3-1, G3-16).
    assert 'id="dialogo-aviso-editor"' in HTML
    assert "Avisarme cuando…" in JS
    assert "data-aviso-pieza" in JS
    assert "botonAvisoHtml" in JS
    # Pieza no alertable lo declara (G3-2).
    assert "todavía no puede" in JS
    assert "no se finge que sí" in JS
    # Frase por piezas y recorte declarado (G3-3, G3-4).
    assert "Avísame si esta cifra" in JS
    assert "Recorte que quedará fijo al guardar" in JS
    # Propuesta y previa del servidor, sin guardar sola (G3-5..7).
    assert 'rutaAvisos("/propuesta")' in JS
    assert 'rutaAvisos("/vista-previa")' in JS
    assert "Usar esta propuesta" in JS
    # Dónde avisar sin promesas falsas (G3-9).
    assert "Dentro de ETLMaster al entrar" in JS
    assert "ETLMaster cerrado no avisa" in JS
    assert "Todavía no hay correo ni mensaje" in JS
    # Silencio de la muestra salvo urgente (G3-10); en G5 es del
    # proyecto y el editor lo lee del contexto, con 22:00-08:00
    # como propuesta de partida.
    assert '"22:00"' in JS
    assert '"08:00"' in JS
    assert "silencio_proyecto" in JS
    assert "salvo lo urgente" in JS
    # Guardar dice el resultado sin fingir centro (G3-11).
    # G4: el centro ya existe; guardar ya no dice que falta.
    assert "Todavía no hay centro de avisos" not in JS
    assert "centro de avisos de la barra" in JS
    # Reglas de la cifra, pausar/borrar con deshacer (G3-13, G3-14).
    assert "Avisos ya creados sobre esta cifra" in JS
    assert "Deshacer el borrado" in JS
    assert "data-aviso-borrar-confirmar" in JS
    # Duplicada avisada con ir a ella (G3-15).
    assert "Ya existe un aviso igual" in JS
    assert "ir a ese aviso" in JS
    # Foco de vuelta al indicador y cancelar sin guardar (G3-17, 20).
    assert "cancelar no guarda nada" in JS
    assert "devolverFocoSinCaerEnBody(editorAviso.focoPrevio" in JS
    # Cuatro familias y pendientes declarados (G3-21).
    for texto in ("Que la cifra baje o suba de una cantidad",
                  "Que varíe frente al periodo anterior",
                  "Que la fuente deje de actualizar",
                  "Que una entidad importante deje de tener actividad",
                  "Todavía no existe: combinar varias cifras"):
        assert texto in JS, texto
    # Personales fuera del editor (G3-19).
    assert "un cliente (dato personal oculto)" in JS
    # Nada de Programar en el editor.
    bloque = JS.split("F6 G3 · Editor flotante A")[1].split(
        "F5 G2-G6")[0]
    assert "programar" not in bloque.lower().replace(
        "sin tocar programar", "").replace(
        "programarpreviaeditoraviso", "")


def test_p11_p20_primer_aviso_panel_arranque_sin_guardar(entorno):
    # QA 0.11.170 P11: panel «Resumen» virtual (por-defecto, sin
    # guardar) rechazaba el primer aviso. El editor guarda antes el
    # panel y manda su id real; si llega el virtual, la regla nace
    # sin panel en vez de fallar. Un panel inventado sigue fuera.
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, panel_id="por-defecto", pieza_id="pieza-arranque"))
    assert creada["regla"]["panel_id"] is None
    assert creada["regla"]["pieza_id"] is None
    assert "creado" in creada["declaracion"]
    blanco = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, panel_id="blanco-sin-guardar-123",
        pieza_id="pieza-blanco",
        condicion={"tipo": "umbral", "comparador": "mayor",
                   "umbral": 40, "persistencia": 1}))
    assert blanco["regla"]["panel_id"] is None
    with pytest.raises(ValueError, match="no existe"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, panel_id="panel-inventado",
            condicion={"tipo": "umbral", "comparador": "mayor",
                       "umbral": 50, "persistencia": 1}))
    assert len(servicio.listar_reglas_aviso(pid)) == 2
    # El editor lo declara y guarda primero el panel (vía juzgada).
    assert "se guarda primero el panel" in JS
    assert "asegurarPanelGuardado()" in JS
    assert "no se ha creado el aviso" in JS


def test_p13_p12_p14_lista_con_recorte_personal(entorno):
    # QA 0.11.170 P13: la lista comparaba el recorte enmascarado
    # contra el real y salía vacía con cruce o filtro personal.
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id,
        recorte={"filtros": [
            {"columna": "cliente_nombre",
             "valores": ["Cliente Secreto"]}]},
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 34, "persistencia": 1}))
    for recorte in (
            {"filtros": [{"columna": "cliente_nombre",
                          "valores": ["Cliente Secreto"]}]},
            {"filtros": [], "cruce": {
                "columna": "cliente_nombre",
                "valores": ["Cliente Secreto"]}}):
        contexto = servicio.contexto_editor_aviso(pid, {
            "salida_id": salida_id,
            "receta": {"rol": "indicador_media", "medida": "importe"},
            "recorte": recorte})
        reglas = contexto["reglas_de_esta_cifra"]
        assert [r["id"] for r in reglas] == [creada["id"]]
        assert "(dato personal oculto)" in reglas[0]["frase"]
        assert "Cliente Secreto" not in json.dumps(
            contexto, ensure_ascii=False)
    # Otro cliente no es esta cifra: no se mezcla.
    contexto = servicio.contexto_editor_aviso(pid, {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_media", "medida": "importe"},
        "recorte": {"filtros": [
            {"columna": "cliente_nombre",
             "valores": ["Otro Secreto"]}]}})
    assert contexto["reglas_de_esta_cifra"] == []
    # Desde la lista se puede pausar y reactivar (arrastre P12/P14).
    pausada = servicio.cambiar_estado_regla_aviso(
        pid, creada["id"], "pausada")
    assert pausada["estado"] == "pausada"
    reactivada = servicio.cambiar_estado_regla_aviso(
        pid, creada["id"], "activa")
    assert reactivada["estado"] == "activa"


def test_p15_duplicada_sin_promesa_falsa_ni_jerga(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    with pytest.raises(ValueError) as error:
        servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    texto = str(error.value)
    assert "Ya existe un aviso igual" in texto
    assert "abre el aviso que ya existe" in texto
    assert "confirma expresamente" not in texto
    assert "umbral" not in texto
    assert len(servicio.listar_reglas_aviso(pid)) == 1
    # En el editor la duplicada personal también se detecta y
    # ofrece ir a ella (clave normalizada, botón ya juzgado).
    assert "personales.has(condicion.columna_entidad)" in JS
    assert "ir a ese aviso" in JS


def test_p3_sin_jerga_ventana_umbral_en_lo_visible(entorno):
    servicio, _ = entorno
    filas = "".join(
        f"2026-12-{dia:02d},Sevilla,web,Cliente Secreto,{30 + dia}\n"
        for dia in range(1, 11))
    pid, salida_id = _proyecto(
        servicio,
        ("fecha,provincia,canal,cliente_nombre,importe\n"
         + filas).encode())
    propuesta = servicio.propuesta_umbral_aviso(pid, {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "recorte": {"filtros": [
            {"columna": "provincia", "valores": ["Sevilla"]}]},
        "ventana": {"granularidad": "dia"}, "direccion": "baja",
        "persistencia": 1})
    assert propuesta["hay_propuesta"] is True
    assert "días ya cerrados" in propuesta["explicacion"]
    assert "ventana" not in propuesta["explicacion"]
    assert "umbral" not in propuesta["explicacion"]
    previa = servicio.vista_previa_regla_aviso(
        pid, _regla_ticket(salida_id))
    assert "el último día" in previa["declaracion"]
    assert "ventana" not in previa["declaracion"]
    # Sin histórico: motivo en llano, sin cifra inventada.
    pid2, salida2 = _proyecto(servicio)
    sin = servicio.propuesta_umbral_aviso(pid2, {
        "salida_id": salida2,
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "recorte": {"filtros": [
            {"columna": "provincia", "valores": ["Sevilla"]}]},
        "ventana": {"granularidad": "dia"}, "direccion": "baja",
        "persistencia": 1})
    assert sin["hay_propuesta"] is False
    assert "días ya cerrados" in sin["motivo"]
    assert "ventana" not in sin["motivo"]
    assert "umbral" not in sin["motivo"]
    # Errores del servidor en llano.
    with pytest.raises(ValueError) as error:
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, condicion={"tipo": "umbral",
                                  "comparador": "menor",
                                  "umbral": -5, "persistencia": 1}))
    assert "umbral" not in str(error.value)
    with pytest.raises(ValueError) as error:
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, ventana={"granularidad": "total"}))
    assert "ventana" not in str(error.value)
    # Bloque del editor: etiqueta y textos visibles sin jerga.
    bloque = JS.split("F6 G3 · Editor flotante A")[1].split(
        "F5 G2-G6")[0]
    assert "Cada cuánto se mira" in bloque
    for jerga in ("Ventana <select", "necesita una ventana",
                  "por ventana", "última ventana",
                  "no hay umbral que proponer",
                  "cada ventana que elijas"):
        assert jerga not in bloque, jerga


def test_p21_variacion_no_arrastra_la_propuesta_en_euros():
    # QA 0.11.170 P21: propuesta 243 € leída como 243 % al cambiar
    # a variación y previa nacida en error.
    bloque = JS.split("F6 G3 · Editor flotante A")[1].split(
        "F5 G2-G6")[0]
    assert "propuesta automática todavía" in bloque
    assert "propuestaValores" in bloque
    assert 'radio.value !== "umbral"' in bloque
    assert "La cifra propuesta era para avisar" in bloque


def test_version_01171():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
