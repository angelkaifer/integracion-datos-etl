"""F6 Grupo 1: regla guardada y frase llana (matriz 24).

D1 solo fijo (recorte congelado al crear) y D2 cuatro familias
decididos por Angel: umbral con persistencia, variación frente al
periodo anterior, fuente con cadencia y entidad/ausencia («cliente
importante deja de comprar»). Sin evaluar episodios (G2), sin editor
(G3) ni centro (G4); sin tocar Programar.
Cuentas a mano: S1 ticket medio 32/31/29/28,40/29,50/30,50/33;
S10 propuesta 29 €, normal 32–35 €, 1 salto en 20; S14 salta solo
el importante que se va.
"""
import json
from copy import deepcopy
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
AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)

# S1: una fila por día; la media de importe es el ticket medio.
CSV_S1 = (
    b"fecha,provincia,canal,importe\n"
    b"2026-12-07,Sevilla,web,32\n"
    b"2026-12-08,Sevilla,web,31\n"
    b"2026-12-09,Sevilla,web,29\n"
    b"2026-12-10,Sevilla,web,28.4\n"
    b"2026-12-11,Sevilla,web,29.5\n"
    b"2026-12-12,Sevilla,web,30.5\n"
    b"2026-12-13,Sevilla,web,33\n"
    b"2026-12-13,Cadiz,web,100\n"
)

# S14 + personales: cliente importante que se va tras febrero.
CSV_S14 = (
    b"fecha,cliente_nombre,cliente_email,importe\n"
    b"2026-01-10,Importante Secreto,imp@ejemplo.es,2000\n"
    b"2026-02-10,Importante Secreto,imp@ejemplo.es,1500\n"
    b"2026-01-10,Pequeno Secreto,peq@ejemplo.es,100\n"
    b"2026-02-10,Pequeno Secreto,peq@ejemplo.es,80\n"
    b"2026-01-10,Constante Secreto,con@ejemplo.es,2000\n"
    b"2026-02-10,Constante Secreto,con@ejemplo.es,1800\n"
    b"2026-03-10,Constante Secreto,con@ejemplo.es,1900\n"
    b"2026-04-10,Constante Secreto,con@ejemplo.es,2100\n"
    b"2026-01-10,Fue Secreto,fue@ejemplo.es,3000\n"
    b"2026-02-10,Fue Secreto,fue@ejemplo.es,50\n"
)
SECRETOS = ("Importante Secreto", "imp@ejemplo.es", "Pequeno Secreto")


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f6g1.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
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
    return pid, fuente["fuente_id"], salida_id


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
    }
    regla.update(cambios)
    return regla


def test_p1_p2_recorte_fijo_y_frase_de_la_regla(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    pieza_id = panel["definicion"]["piezas"][0]["id"]
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, panel_id=panel["id"], pieza_id=pieza_id))
    assert creada["frase"] == (
        "Avísame si ticket medio, con provincia = Sevilla, baja de "
        "30 € durante 3 días seguidos.")
    assert creada["regla"]["recorte"]["filtros"] == [
        {"columna": "provincia", "valores": ["Sevilla"]}]
    assert creada["regla"]["ventana"] == {"granularidad": "dia"}
    # Cambiar cómo se mira el panel no cambia la regla guardada.
    definicion = deepcopy(panel["definicion"])
    definicion["piezas"] = definicion["piezas"][:1]
    servicio.guardar_panel_dashboard(pid, panel["id"], definicion=definicion)
    leida = servicio.obtener_regla_aviso(pid, creada["id"])
    assert leida["frase"] == creada["frase"]
    assert leida["regla"]["condicion"]["umbral"] == 30


def test_p3_cuatro_familias_y_pendientes_rechazados(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    # Variación frente al periodo anterior.
    variacion = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, ventana={"granularidad": "mes"},
        condicion={"tipo": "variacion", "comparador": "menor",
                   "umbral": 20, "unidad": "porcentaje"}))
    assert "baja más de un 20 % frente al mes anterior" in variacion["frase"]
    # Pendiente de valor: compuesta/fórmula se declara, no se guarda.
    for tipo in ("compuesta", "formula", "anomalia"):
        with pytest.raises(ValueError, match="todavía no existe"):
            servicio.crear_regla_aviso(pid, _regla_ticket(
                salida_id, condicion={"tipo": tipo}))
    assert len(servicio.listar_reglas_aviso(pid)) == 1


def test_p4_p5_umbral_ventana_y_persistencia_invalidos(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    for umbral in (0, -5, float("inf"), "treinta"):
        with pytest.raises(ValueError):
            servicio.crear_regla_aviso(pid, _regla_ticket(
                salida_id, condicion={
                    "tipo": "umbral", "comparador": "menor",
                    "umbral": umbral}))
    with pytest.raises(ValueError, match="1 a 31"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, condicion={
                "tipo": "umbral", "comparador": "menor", "umbral": 30,
                "persistencia": 32}))
    with pytest.raises(ValueError, match="cada día"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, ventana={"granularidad": "total"}))
    # Porcentaje fuera de sentido en variación de bajada.
    with pytest.raises(ValueError, match="100"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, ventana={"granularidad": "mes"},
            condicion={"tipo": "variacion", "comparador": "menor",
                       "umbral": 150, "unidad": "porcentaje"}))
    assert servicio.listar_reglas_aviso(pid) == []


def test_p6_igualdad_declarada_en_el_borde(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(
        servicio, b"fecha,existencias\n2026-12-10,50\n")
    base = {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_medida", "medida": "existencias",
                   "agregacion": "suma", "formato": "numero"},
        "ventana": {"granularidad": "total"},
    }
    baja = servicio.vista_previa_regla_aviso(pid, {
        **base, "condicion": {"tipo": "umbral", "comparador": "menor",
                              "umbral": 50}})
    assert baja["saltaria"] is False  # 50,00 no baja de 50
    llega = servicio.vista_previa_regla_aviso(pid, {
        **base, "condicion": {"tipo": "umbral",
                              "comparador": "menor_igual", "umbral": 50}})
    assert llega["saltaria"] is True
    assert "llega a 50 o menos" in llega["frase"]


def test_p7_p8_p9_propuesta_s10_sin_guardar(entorno):
    servicio, _ = entorno
    valores = [28, 29, 31, 31, 32, 32, 32, 33, 33, 33,
               34, 34, 34, 35, 35, 35, 36, 36, 37, 38]
    lineas = ["fecha,importe"] + [
        f"2026-11-{dia:02d},{valor}"
        for dia, valor in enumerate(valores, start=1)]
    pid, _f, salida_id = _proyecto(
        servicio, ("\n".join(lineas) + "\n").encode())
    propuesta = servicio.propuesta_umbral_aviso(pid, {
        "salida_id": salida_id, "direccion": "baja",
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "ventana": {"granularidad": "dia"}})
    assert propuesta["hay_propuesta"] is True
    assert propuesta["umbral_propuesto"] == 29
    assert propuesta["rango_normal"] == {"desde": 32, "hasta": 35}
    assert propuesta["veces_habria_saltado"] == 1
    assert propuesta["ventanas_cerradas"] == 20
    # Pedir propuesta no crea ninguna regla.
    assert servicio.listar_reglas_aviso(pid) == []
    # Sin histórico suficiente no se propone nada.
    pid2, _f2, salida2 = _proyecto(
        servicio, b"fecha,importe\n2026-12-10,10\n2026-12-11,11\n",
        nombre="Poca")
    sin = servicio.propuesta_umbral_aviso(pid2, {
        "salida_id": salida2, "direccion": "baja",
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "ventana": {"granularidad": "dia"}})
    assert sin["hay_propuesta"] is False
    assert "histórico suficiente" in sin["motivo"]


def test_p10_vista_previa_s1_cuadra_y_no_crea_episodio(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    # Últimos 3 días Sevilla: 29,50 / 30,50 / 33 -> no hay racha de 3.
    previa = servicio.vista_previa_regla_aviso(
        pid, _regla_ticket(salida_id))
    assert previa["saltaria"] is False
    assert previa["cifra_actual"] == 33
    assert previa["frescura"]["datos_viejos"] is False
    # Con persistencia 1 y umbral 34 sí saltaría hoy (33 < 34).
    previa2 = servicio.vista_previa_regla_aviso(pid, _regla_ticket(
        salida_id, condicion={"tipo": "umbral", "comparador": "menor",
                              "umbral": 34, "persistencia": 1}))
    assert previa2["saltaria"] is True
    assert servicio.listar_reglas_aviso(pid) == []


def test_p11_p12_urgencia_pausar_editar_borrar(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    assert creada["urgencia"] == "menor"
    assert "propuesta por defecto" in creada["urgencia_declarada"]
    urgente = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, urgencia="urgente",
        condicion={"tipo": "umbral", "comparador": "mayor", "umbral": 40}))
    assert urgente["urgencia"] == "urgente"
    pausada = servicio.cambiar_estado_regla_aviso(
        pid, creada["id"], "pausada")
    assert pausada["estado"] == "pausada"
    editada = servicio.editar_regla_aviso(pid, creada["id"], _regla_ticket(
        salida_id, condicion={"tipo": "umbral", "comparador": "menor",
                              "umbral": 28, "persistencia": 3}))
    assert editada["id"] == creada["id"]
    assert "baja de 28 €" in editada["frase"]
    assert "Antes:" in editada["cambio_declarado"]
    with pytest.raises(ValueError, match="confirmación"):
        servicio.borrar_regla_aviso(pid, creada["id"])
    borrada = servicio.borrar_regla_aviso(pid, creada["id"], confirmar=True)
    assert borrada["borrada"] is True
    assert [r["id"] for r in servicio.listar_reglas_aviso(pid)] == [
        urgente["id"]]


def test_p13_duplicada_detectada(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    with pytest.raises(ValueError, match="Ya existe un aviso igual"):
        servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    # Cambiar solo el umbral sí es regla distinta.
    otra = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, condicion={"tipo": "umbral", "comparador": "menor",
                              "umbral": 25, "persistencia": 3}))
    assert otra["id"]
    assert len(servicio.listar_reglas_aviso(pid)) == 2


def test_p14_cascadas_panel_proyecto_y_copia(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    otro_panel = servicio.crear_panel_dashboard(pid, nombre="Otro")
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, panel_id=panel["id"]))
    # Copiar el panel a otro proyecto no copia reglas.
    pid2 = servicio.crear_proyecto("Destino")["id"]
    servicio.copiar_panel_a_proyecto(pid, panel["id"], pid2)
    assert servicio.listar_reglas_aviso(pid2) == []
    # Borrar el panel de origen no borra la regla: queda sin origen.
    servicio.borrar_panel_dashboard(pid, panel["id"])
    leida = servicio.obtener_regla_aviso(pid, creada["id"])
    assert leida["origen"]["sin_panel_de_origen"] is True
    assert leida["frase"] == creada["frase"]
    assert otro_panel["id"]
    # Borrar el proyecto del todo se lleva sus reglas en cascada.
    servicio.repo.borrar_proyecto(pid)
    assert servicio.repo.listar_reglas_aviso_dashboard(pid) == []


def test_p15_sin_regla_ajena(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    pid2, _f2, _s2 = _proyecto(servicio, nombre="Ajeno")
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    assert servicio.listar_reglas_aviso(pid2) == []
    with pytest.raises(ValueError, match="no existe en este proyecto"):
        servicio.obtener_regla_aviso(pid2, creada["id"])
    with pytest.raises(ValueError, match="no existe en este proyecto"):
        servicio.editar_regla_aviso(
            pid2, creada["id"], _regla_ticket(salida_id))


def test_p16_p24_personales_fuera_de_frase_y_payload(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio, CSV_S14)
    creada = servicio.crear_regla_aviso(pid, {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_medida", "medida": "importe",
                   "agregacion": "suma", "formato": "moneda"},
        "recorte": {"filtros": [{
            "columna": "cliente_nombre", "valores": ["Importante Secreto"]}]},
        "ventana": {"granularidad": "mes"},
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 100},
    })
    texto = json.dumps(creada, ensure_ascii=False)
    for secreto in SECRETOS:
        assert secreto not in texto
    assert "un cliente (dato personal oculto)" in creada["frase"]
    assert creada["regla"]["recorte"]["filtros"][0]["valores"] == [
        "(dato personal oculto)"]
    # La regla sí guarda el recorte necesario para calcular.
    guardada = servicio.repo.obtener_regla_aviso_dashboard(creada["id"])
    assert guardada["regla"]["recorte"]["filtros"][0]["valores"] == [
        "Importante Secreto"]
    # Editar desde el payload enmascarado no pierde el recorte.
    editada = servicio.editar_regla_aviso(pid, creada["id"], {
        **creada["regla"],
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 200}})
    assert "baja de 200 €" in editada["frase"]
    guardada2 = servicio.repo.obtener_regla_aviso_dashboard(creada["id"])
    assert guardada2["regla"]["recorte"]["filtros"][0]["valores"] == [
        "Importante Secreto"]


def test_p17_limite_reglas_activas(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    for indice in range(50):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, condicion={
                "tipo": "umbral", "comparador": "menor",
                "umbral": 10 + indice, "persistencia": 1}))
    with pytest.raises(ValueError, match="50 avisos activos"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, condicion={
                "tipo": "umbral", "comparador": "menor", "umbral": 999,
                "persistencia": 1}))
    # Pausada sí cabe; reactivarla al límite, no.
    pausada = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, estado="pausada", condicion={
            "tipo": "umbral", "comparador": "menor", "umbral": 999,
            "persistencia": 1}))
    with pytest.raises(ValueError, match="50 avisos activos"):
        servicio.cambiar_estado_regla_aviso(pid, pausada["id"], "activa")


def test_p18_regla_corrupta_no_tumba_nada(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    buena = servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    # Siembra corrupta directa en base, como una versión no entendida.
    from sqlalchemy import insert

    from etlmaster.persistencia import tabla_dashboard_reglas_aviso
    with servicio.repo.motor.begin() as conexion:
        conexion.execute(insert(tabla_dashboard_reglas_aviso).values(
            id="corrupta1", proyecto_id=pid, panel_id=None,
            salida_id=salida_id, estado="activa", urgencia="menor",
            regla_json="{esto no es json", version_esquema=99,
            creada_en=AHORA.isoformat(), actualizada_en=AHORA.isoformat(),
            orden=99))
    lista = servicio.listar_reglas_aviso(pid)
    assert len(lista) == 2
    corrupta = next(r for r in lista if r["id"] == "corrupta1")
    assert corrupta["corrupta"] is True
    assert "no se entiende" in corrupta["aviso"]
    assert next(r for r in lista if r["id"] == buena["id"])["frase"]
    # El panel sigue vivo y la corrupta se puede borrar.
    assert servicio.listar_paneles_dashboard(pid) is not None
    servicio.borrar_regla_aviso(pid, "corrupta1", confirmar=True)


def _regla_ausencia(salida_id, **condicion):
    base = {"tipo": "ausencia", "columna_entidad": "cliente_nombre",
            "umbral_importancia": 1000, "periodos_ausencia": 2}
    base.update(condicion)
    return {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_medida", "medida": "importe",
                   "agregacion": "suma", "formato": "moneda"},
        "ventana": {"granularidad": "mes"},
        "condicion": base,
    }


def test_p19_p20_p21_ausencia_validacion_y_frase(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio, CSV_S14)
    creada = servicio.crear_regla_aviso(pid, _regla_ausencia(salida_id))
    # P24 (corrección 0.11.163): genérica personal dice «un cliente
    # (dato personal oculto)» exacto, no «entidad de cliente nombre».
    assert "un cliente (dato personal oculto)" in creada["frase"]
    assert "1.000 € o más en un mes" in creada["frase"]
    assert "durante 2 meses seguidos" in creada["frase"]
    concreta = servicio.crear_regla_aviso(pid, _regla_ausencia(
        salida_id, entidad_valor="Importante Secreto",
        umbral_importancia=None))
    assert "un cliente (dato personal oculto)" in concreta["frase"]
    for secreto in SECRETOS:
        assert secreto not in json.dumps(concreta, ensure_ascii=False)
    # Sin importancia ni entidad concreta: «importante» no lo inventa la app.
    with pytest.raises(ValueError, match="Importante"):
        servicio.crear_regla_aviso(pid, _regla_ausencia(
            salida_id, umbral_importancia=None))
    with pytest.raises(ValueError, match="mayor que cero"):
        servicio.crear_regla_aviso(pid, _regla_ausencia(
            salida_id, umbral_importancia=0))
    with pytest.raises(ValueError, match="periodos"):
        servicio.crear_regla_aviso(pid, _regla_ausencia(
            salida_id, periodos_ausencia=32))
    regla_total = _regla_ausencia(salida_id)
    regla_total["ventana"] = {"granularidad": "total"}
    with pytest.raises(ValueError, match="periodos"):
        servicio.crear_regla_aviso(pid, regla_total)


def test_p22_previa_ausencia_s14(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio, CSV_S14)
    previa = servicio.vista_previa_regla_aviso(
        pid, _regla_ausencia(salida_id))
    # A 18 dic la última ventana cerrada es nov: salta el importante
    # que se fue tras feb y también el constante, activo hasta abr
    # y ausente may-nov (corrección 0.11.164 P22: la serie no se
    # corta en la última actividad del recorte). Ni el pequeño ni
    # el que fue importante pero cuya última actividad fue 50 €.
    assert previa["saltaria"] is True
    assert previa["entidades_ausentes"] == 2
    assert previa["nombres"] == []  # personal: conteo sin nombres
    for secreto in SECRETOS:
        assert secreto not in json.dumps(previa, ensure_ascii=False)
    # Con 3 meses de ausencia también salta: ambos llevan más de
    # 3 meses cerrados sin actividad a nov.
    previa3 = servicio.vista_previa_regla_aviso(
        pid, _regla_ausencia(salida_id, periodos_ausencia=3))
    assert previa3["saltaria"] is True
    assert previa3["entidades_ausentes"] == 2
    # Entidad concreta que nunca consta: no comprobable.
    nunca = servicio.vista_previa_regla_aviso(pid, _regla_ausencia(
        salida_id, entidad_valor="Nunca Secreto", umbral_importancia=None))
    assert nunca["saltaria"] is None
    assert "no consta" in nunca["declaracion"]


def test_p23_propuesta_importancia(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio, CSV_S14)
    propuesta = servicio.propuesta_umbral_aviso(
        pid, _regla_ausencia(salida_id))
    # Cifras entidad-mes: 2000,1500,100,80,2000,1800,1900,2100,3000,50
    # ordenadas: 50,80,100,1500,1800,1900,2000,2000,2100,3000.
    # Percentil 75 (8.º de 10) = 2000; normal 100–2000.
    assert propuesta["hay_propuesta"] is True
    assert propuesta["umbral_importancia_propuesto"] == 2000
    assert propuesta["rango_normal"] == {"desde": 100, "hasta": 2000}
    assert servicio.listar_reglas_aviso(pid) == []


def test_fuente_con_cadencia_y_sin_cadencia(entorno):
    servicio, reloj = entorno
    pid, _f, salida_id = _proyecto(servicio)
    regla_fuente = {
        "salida_id": salida_id,
        "condicion": {"tipo": "fuente"},
    }
    with pytest.raises(ValueError, match="cadencia"):
        servicio.crear_regla_aviso(pid, regla_fuente)
    servicio.guardar_cadencia_fuente(pid, salida_id, "ventas.csv", 1)
    creada = servicio.crear_regla_aviso(pid, regla_fuente)
    assert "deja de actualizar según su cadencia declarada" in creada["frase"]
    # La carga llegó «ahora» según el reloj de siembra; 10 días
    # después la fuente va tarde y la previa lo dice.
    from datetime import timedelta
    reloj["ahora"] = AHORA + timedelta(days=10)
    previa = servicio.vista_previa_regla_aviso(pid, regla_fuente)
    assert previa["saltaria"] is True
    assert previa["frescura"]["datos_viejos"] is True


def test_api_reglas_propuesta_previa(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    cliente = TestClient(crear_app(servicio))
    base = f"/api/proyectos/{pid}/dashboard/avisos"
    respuesta = cliente.post(
        f"{base}/reglas", json={"regla": _regla_ticket(salida_id)})
    assert respuesta.status_code == 201, respuesta.text
    regla_id = respuesta.json()["id"]
    assert cliente.get(f"{base}/reglas").json()[0]["id"] == regla_id
    previa = cliente.post(f"{base}/vista-previa",
                          json={"regla_id": regla_id})
    assert previa.status_code == 200
    assert previa.json()["saltaria"] is False
    assert cliente.post(
        f"{base}/reglas/{regla_id}/pausar").json()["estado"] == "pausada"
    duplicada = cliente.post(
        f"{base}/reglas", json={"regla": _regla_ticket(salida_id)})
    assert duplicada.status_code == 400
    assert "Ya existe" in duplicada.json()["detail"]
    borrada = cliente.delete(f"{base}/reglas/{regla_id}?confirmar=true")
    assert borrada.json()["borrada"] is True


def test_version_y_migracion_0017(entorno, tmp_path):
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    # Base nueva migra hasta 0017 y la tabla existe; bajar a 0016 la
    # retira sin tocar el resto.
    from alembic import command
    from sqlalchemy import inspect

    from etlmaster.persistencia import _configuracion_alembic
    servicio, _ = entorno
    motor = servicio.repo.motor
    assert "dashboard_reglas_aviso" in inspect(motor).get_table_names()
    configuracion = _configuracion_alembic()
    with motor.begin() as conexion:
        configuracion.attributes["connection"] = conexion
        command.downgrade(configuracion, "0016")
    assert "dashboard_reglas_aviso" not in inspect(motor).get_table_names()
    with motor.begin() as conexion:
        configuracion.attributes["connection"] = conexion
        command.upgrade(configuracion, "head")
    assert "dashboard_reglas_aviso" in inspect(motor).get_table_names()


# -- Corrección tras QA ciega 0.11.162 (19+5+0): P1/P8/P10/P22/P24 --

def test_correccion_p1_cruce_guardado_frase_y_calculo(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    regla = _regla_ticket(
        salida_id,
        recorte={"filtros": [{"columna": "provincia",
                              "valores": ["Sevilla"]}],
                 "cruce": {"columna": "canal", "valor": "web",
                           "pieza_id": "arranque-desglose"}},
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 34, "persistencia": 1})
    creada = servicio.crear_regla_aviso(pid, regla)
    # El cruce queda guardado como cruce y se lee tal cual (D1).
    assert creada["regla"]["recorte"]["cruce"] == {
        "columna": "canal", "valores": ["web"],
        "pieza_id": "arranque-desglose"}
    assert "con el cruce canal = web" in creada["frase"]
    leida = servicio.obtener_regla_aviso(pid, creada["id"])
    assert leida["regla"]["recorte"]["cruce"]["valores"] == ["web"]
    assert leida["frase"] == creada["frase"]
    # Y calcula con él: Sevilla+web último día 33, no el total.
    previa = servicio.vista_previa_regla_aviso(pid, regla)
    assert previa["cifra_actual"] == 33
    # Cruce solo, sin filtros: Cádiz 100 el último día.
    previa_cadiz = servicio.vista_previa_regla_aviso(pid, _regla_ticket(
        salida_id, recorte={"cruce": {"columna": "provincia",
                                      "valores": ["Cadiz"]}},
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 34, "persistencia": 1}))
    assert previa_cadiz["cifra_actual"] == 100
    assert "con el cruce provincia = Cadiz" in previa_cadiz["frase"]
    # Cruce mal formado: error que enseña la salida, nada guardado.
    with pytest.raises(ValueError, match="cruce"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, recorte={"cruce": {"columna": "canal"}}))
    with pytest.raises(ValueError, match="filtros.*cruce|cruce"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, recorte={"inventado": []}))
    assert len(servicio.listar_reglas_aviso(pid)) == 1


def test_correccion_p1_cruce_personal_fuera_y_editar(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio, CSV_S14)
    creada = servicio.crear_regla_aviso(pid, {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_medida", "medida": "importe",
                   "agregacion": "suma", "formato": "moneda"},
        "recorte": {"cruce": {"columna": "cliente_nombre",
                              "valor": "Importante Secreto"}},
        "ventana": {"granularidad": "mes"},
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 100},
    })
    for secreto in SECRETOS:
        assert secreto not in json.dumps(creada, ensure_ascii=False)
    assert "un cliente (dato personal oculto)" in creada["frase"]
    assert creada["regla"]["recorte"]["cruce"]["valores"] == [
        "(dato personal oculto)"]
    guardada = servicio.repo.obtener_regla_aviso_dashboard(creada["id"])
    assert guardada["regla"]["recorte"]["cruce"]["valores"] == [
        "Importante Secreto"]
    editada = servicio.editar_regla_aviso(pid, creada["id"], {
        **creada["regla"],
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 200}})
    assert "baja de 200 €" in editada["frase"]
    guardada2 = servicio.repo.obtener_regla_aviso_dashboard(creada["id"])
    assert guardada2["regla"]["recorte"]["cruce"]["valores"] == [
        "Importante Secreto"]


def test_correccion_p8_propuesta_sin_temporal(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(
        servicio, b"provincia,importe\nSevilla,40\nCadiz,100\n")
    propuesta = servicio.propuesta_umbral_aviso(pid, {
        "salida_id": salida_id, "direccion": "baja",
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "ventana": {"granularidad": "mes"}})
    assert propuesta["hay_propuesta"] is False
    assert "histórico para proponer" in propuesta["motivo"]
    assert "columna de fecha" in propuesta["motivo"]
    assert "umbral_propuesto" not in propuesta
    # Ausencia igual: propuesta sin histórico, no error genérico.
    pid2, _f2, salida2 = _proyecto(
        servicio, b"cliente_nombre,importe\nAna,40\nLuis,100\n",
        nombre="SinFecha")
    propuesta_a = servicio.propuesta_umbral_aviso(
        pid2, _regla_ausencia(salida2))
    assert propuesta_a["hay_propuesta"] is False
    assert "histórico para proponer" in propuesta_a["motivo"]
    # Crear la regla con ventana sigue rechazándose en llano.
    with pytest.raises(ValueError, match="columna de fecha"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, recorte={"filtros": []},
            ventana={"granularidad": "mes"}))
    assert servicio.listar_reglas_aviso(pid) == []


def test_correccion_p10_previa_datos_viejos_declarados(entorno):
    from datetime import timedelta
    servicio, reloj = entorno
    pid, _f, salida_id = _proyecto(servicio)
    servicio.guardar_cadencia_fuente(pid, salida_id, "ventas.csv", 1)
    reloj["ahora"] = AHORA + timedelta(days=10)
    previa = servicio.vista_previa_regla_aviso(pid, _regla_ticket(
        salida_id, condicion={"tipo": "umbral", "comparador": "menor",
                              "umbral": 34, "persistencia": 1}))
    # La cuenta cuadra (33 < 34) pero no dice «saltaría» a secas.
    assert previa["saltaria"] is True
    assert previa["frescura"]["datos_viejos"] is True
    assert previa["frescura"]["estado_datos"] != "actual"
    declaracion = previa["declaracion"]
    assert "que van viejos" in declaracion
    assert declaracion.index("viejos") < declaracion.index("saltaría")
    assert "No se avisaría de cifras" in declaracion
    # Ausencia con datos viejos, igual de declarada.
    pid2, _f2, salida2 = _proyecto(servicio, CSV_S14, nombre="Vieja")
    servicio.guardar_cadencia_fuente(pid2, salida2, "ventas.csv", 1)
    reloj["ahora"] = AHORA + timedelta(days=20)
    previa_a = servicio.vista_previa_regla_aviso(
        pid2, _regla_ausencia(salida2))
    assert "que van viejos" in previa_a["declaracion"]
    assert "No se avisaría" in previa_a["declaracion"]


def test_correccion_p22_p24_previa_y_frase_ausencia(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio, CSV_S14)
    # Concreta sin importancia declarada: no se la llama importante
    # y la frase va acabada, sin «entidad/es… lleva/n».
    concreta = servicio.vista_previa_regla_aviso(pid, _regla_ausencia(
        salida_id, entidad_valor="Importante Secreto",
        umbral_importancia=None))
    assert concreta["saltaria"] is True
    assert concreta["entidades_ausentes"] == 1
    assert ("la entidad vigilada lleva 2 meses cerrados sin actividad"
            in concreta["declaracion"])
    assert "importante" not in concreta["declaracion"]
    assert "entidad/es" not in concreta["declaracion"]
    assert "lleva/n" not in concreta["declaracion"]
    # Genérica importante: sí se dice importante, en plural llano
    # (a nov son 2 las ausentes importantes, ver P22).
    generica = servicio.vista_previa_regla_aviso(
        pid, _regla_ausencia(salida_id))
    assert ("2 entidades importantes llevan 2 meses cerrados sin actividad"
            in generica["declaracion"])
    assert generica["nombres"] == []
    assert "(dato personal oculto)" in generica["declaracion"]
    # P24: frase genérica personal exacta y sin filtrar valores.
    creada = servicio.crear_regla_aviso(pid, _regla_ausencia(salida_id))
    assert "un cliente (dato personal oculto)" in creada["frase"]
    for secreto in SECRETOS:
        assert secreto not in json.dumps(creada, ensure_ascii=False)
        assert secreto not in json.dumps(generica, ensure_ascii=False)


# -- Corrección 2 tras QA entera 0.11.163 (16+8+0):
#    P2/P10/P13/P14/P16/P18/P22/P24 --

def test_correccion2_p2_personal_excluyente_frase(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio, CSV_S14)
    base = {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_medida", "medida": "importe",
                   "agregacion": "suma", "formato": "moneda"},
        "ventana": {"granularidad": "total"},
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 100},
    }
    # Total S14 = 14.530 €; sin Importante Secreto (3.500) = 11.030.
    previa = servicio.vista_previa_regla_aviso(pid, {
        **base, "recorte": {"filtros": [{
            "columna": "cliente_nombre",
            "valores": ["Importante Secreto"], "excluir": True}]}})
    assert previa["cifra_actual"] == 11030
    assert ("sin cliente_nombre = un cliente (dato personal oculto) "
            "(el resto)") in previa["frase"]
    assert "con cliente_nombre" not in previa["frase"]
    previa_cruce = servicio.vista_previa_regla_aviso(pid, {
        **base, "recorte": {"cruce": {
            "columna": "cliente_nombre",
            "valores": ["Importante Secreto"], "excluir": True}}})
    assert previa_cruce["cifra_actual"] == 11030
    assert ("con el cruce sin cliente_nombre = un cliente "
            "(dato personal oculto) (el resto)") in previa_cruce["frase"]
    for secreto in SECRETOS:
        assert secreto not in json.dumps(previa, ensure_ascii=False)
        assert secreto not in json.dumps(previa_cruce, ensure_ascii=False)


def test_correccion2_p10_variacion_persistencia(entorno):
    servicio, _ = entorno
    # sep 1.000 -> oct 800 (-20 % exacto) -> nov 600 (-25 %);
    # dic en curso 100 no completa la racha de variación.
    pid, _f, salida_id = _proyecto(servicio, (
        b"fecha,importe\n2026-09-10,1000\n2026-10-10,800\n"
        b"2026-11-10,600\n2026-12-10,100\n"))
    base = {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_medida", "medida": "importe",
                   "agregacion": "suma", "formato": "moneda"},
        "ventana": {"granularidad": "mes"},
    }
    previa2 = servicio.vista_previa_regla_aviso(pid, {
        **base, "condicion": {
            "tipo": "variacion", "comparador": "menor", "umbral": 20,
            "unidad": "porcentaje", "persistencia": 2}})
    assert previa2["saltaria"] is False
    assert "durante 2 meses seguidos" in previa2["frase"]
    assert "Racha mirada" in previa2["declaracion"]
    # Con borde inclusivo oct sí cumple (-20 o más) y salta.
    previa_borde = servicio.vista_previa_regla_aviso(pid, {
        **base, "condicion": {
            "tipo": "variacion", "comparador": "menor_igual",
            "umbral": 20, "unidad": "porcentaje", "persistencia": 2}})
    assert previa_borde["saltaria"] is True
    # Persistencia 1 sigue mirando la última pareja cerrada.
    previa1 = servicio.vista_previa_regla_aviso(pid, {
        **base, "condicion": {
            "tipo": "variacion", "comparador": "menor", "umbral": 20,
            "unidad": "porcentaje", "persistencia": 1}})
    assert previa1["saltaria"] is True
    # Dos caídas seguidas que cumplen: salta con persistencia 2.
    pid2, _f2, salida2 = _proyecto(servicio, (
        b"fecha,importe\n2026-09-10,1000\n2026-10-10,700\n"
        b"2026-11-10,490\n"), nombre="Caida")
    previa_ok = servicio.vista_previa_regla_aviso(pid2, {
        **base, "salida_id": salida2, "condicion": {
            "tipo": "variacion", "comparador": "menor", "umbral": 20,
            "unidad": "porcentaje", "persistencia": 2}})
    assert previa_ok["saltaria"] is True
    # Sin 3 ventanas cerradas no hay racha que contar todavía.
    pid3, _f3, salida3 = _proyecto(servicio, (
        b"fecha,importe\n2026-10-10,1000\n2026-11-10,500\n"),
        nombre="Corta")
    previa_corta = servicio.vista_previa_regla_aviso(pid3, {
        **base, "salida_id": salida3, "condicion": {
            "tipo": "variacion", "comparador": "menor", "umbral": 20,
            "unidad": "porcentaje", "persistencia": 2}})
    assert previa_corta["saltaria"] is False
    assert "no saltaría todavía" in previa_corta["declaracion"]


def test_correccion2_p13_gemela_cruce_y_orden(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    # La misma vigilancia como cruce en vez de filtro: gemela.
    with pytest.raises(ValueError, match="Ya existe un aviso igual"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, recorte={"cruce": {
                "columna": "provincia", "valores": ["Sevilla"]}}))
    # Valores en otro orden: gemela.
    servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id,
        recorte={"filtros": [{"columna": "provincia",
                              "valores": ["Sevilla", "Cadiz"]}]},
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 31, "persistencia": 3}))
    with pytest.raises(ValueError, match="Ya existe un aviso igual"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id,
            recorte={"filtros": [{"columna": "provincia",
                                  "valores": ["Cadiz", "Sevilla"]}]},
            condicion={"tipo": "umbral", "comparador": "menor",
                       "umbral": 31, "persistencia": 3}))
    # Filtro + cruce de la misma columna que recorta a lo mismo
    # que el filtro solo: también gemela.
    with pytest.raises(ValueError, match="Ya existe un aviso igual"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id,
            recorte={"filtros": [{"columna": "provincia",
                                  "valores": ["Sevilla", "Cadiz"]}],
                     "cruce": {"columna": "provincia",
                               "valores": ["Sevilla"]}}))
    assert len(servicio.listar_reglas_aviso(pid)) == 2


def test_correccion2_p14_huerfana_panel_y_pieza(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    pieza_id = panel["definicion"]["piezas"][0]["id"]
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, panel_id=panel["id"], pieza_id=pieza_id))
    # Borrar la pieza de origen: se declara sin pieza y la previa
    # por id y por payload sigue mirando su cifra.
    definicion = deepcopy(panel["definicion"])
    definicion["piezas"] = [
        p for p in definicion["piezas"] if p["id"] != pieza_id]
    servicio.guardar_panel_dashboard(
        pid, panel["id"], definicion=definicion)
    leida = servicio.obtener_regla_aviso(pid, creada["id"])
    assert leida["origen"]["sin_pieza_de_origen"] is True
    assert leida["origen"]["pieza_id"] is None
    assert "Sin pieza de origen" in leida["origen"]["declaracion"]
    assert servicio.vista_previa_regla_aviso(
        pid, regla_id=creada["id"])["saltaria"] is False
    assert servicio.vista_previa_regla_aviso(
        pid, leida["regla"])["saltaria"] is False
    editada = servicio.editar_regla_aviso(pid, creada["id"], {
        **leida["regla"],
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 28, "persistencia": 3}})
    assert editada["origen"]["sin_pieza_de_origen"] is True
    # Borrar el panel de origen: previa por id sin 404.
    otro = servicio.crear_panel_dashboard(pid, nombre="Otro")
    creada2 = servicio.crear_regla_aviso(pid, _regla_ticket(
        salida_id, panel_id=otro["id"],
        condicion={"tipo": "umbral", "comparador": "mayor",
                   "umbral": 40, "persistencia": 1}))
    servicio.borrar_panel_dashboard(pid, otro["id"])
    leida2 = servicio.obtener_regla_aviso(pid, creada2["id"])
    assert leida2["origen"]["sin_panel_de_origen"] is True
    assert servicio.vista_previa_regla_aviso(
        pid, regla_id=creada2["id"])["saltaria"] is False
    editada2 = servicio.editar_regla_aviso(pid, creada2["id"], {
        **leida2["regla"],
        "condicion": {"tipo": "umbral", "comparador": "mayor",
                      "umbral": 41, "persistencia": 1}})
    assert editada2["origen"]["sin_panel_de_origen"] is True
    # Origen inventado nuevo al crear sí se rechaza en llano.
    with pytest.raises(ValueError, match="panel no existe"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, panel_id="panel-inventado",
            condicion={"tipo": "umbral", "comparador": "mayor",
                       "umbral": 42, "persistencia": 1}))
    with pytest.raises(ValueError, match="pieza ya no está"):
        servicio.crear_regla_aviso(pid, _regla_ticket(
            salida_id, panel_id=panel["id"], pieza_id="pieza-inventada",
            condicion={"tipo": "umbral", "comparador": "mayor",
                       "umbral": 42, "persistencia": 1}))


def test_correccion2_p16_p24_duplicada_y_titulo_sin_fuga(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio, CSV_S14)
    regla_personal = {
        "salida_id": salida_id,
        "titulo_cifra": "ventas de Importante Secreto",
        "receta": {"rol": "indicador_medida", "medida": "importe",
                   "agregacion": "suma", "formato": "moneda"},
        "recorte": {"filtros": [{
            "columna": "cliente_nombre", "valores": ["Importante Secreto"]}]},
        "ventana": {"granularidad": "mes"},
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 100},
    }
    # La previa tapa el título que nombra a la clienta.
    previa = servicio.vista_previa_regla_aviso(pid, regla_personal)
    for secreto in SECRETOS:
        assert secreto not in json.dumps(previa, ensure_ascii=False)
    creada = servicio.crear_regla_aviso(pid, regla_personal)
    for secreto in SECRETOS:
        assert secreto not in json.dumps(creada, ensure_ascii=False)
    guardada = servicio.repo.obtener_regla_aviso_dashboard(creada["id"])
    assert "Importante Secreto" not in (guardada["regla"]["titulo_cifra"] or "")
    # El error de duplicada personal no filtra el valor exacto.
    with pytest.raises(ValueError, match="Ya existe un aviso igual") as error:
        servicio.crear_regla_aviso(pid, regla_personal)
    for secreto in SECRETOS:
        assert secreto not in str(error.value)
    assert "un cliente (dato personal oculto)" in str(error.value)
    # Duplicada de entidad concreta personal, igual de limpia (P24).
    concreta = _regla_ausencia(
        salida_id, entidad_valor="Importante Secreto",
        umbral_importancia=None)
    servicio.crear_regla_aviso(pid, concreta)
    with pytest.raises(ValueError, match="Ya existe un aviso igual") as error2:
        servicio.crear_regla_aviso(pid, concreta)
    for secreto in SECRETOS:
        assert secreto not in str(error2.value)
    assert "un cliente (dato personal oculto)" in str(error2.value)
    # Título que nombra a otra clienta sin recorte personal: tapado.
    previa_titulo = servicio.vista_previa_regla_aviso(pid, {
        **regla_personal, "titulo_cifra": "ventas de Constante Secreto",
        "recorte": {"filtros": []}})
    assert "Constante Secreto" not in previa_titulo["frase"]


def test_correccion2_p18_corrupta_estado_rota(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    buena = servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    from sqlalchemy import insert

    from etlmaster.persistencia import tabla_dashboard_reglas_aviso
    documento = servicio.repo.obtener_regla_aviso_dashboard(
        buena["id"])["regla"]
    with servicio.repo.motor.begin() as conexion:
        conexion.execute(insert(tabla_dashboard_reglas_aviso).values(
            id="rota1", proyecto_id=pid, panel_id=None,
            salida_id=salida_id, estado="rota", urgencia="menor",
            regla_json=json.dumps(documento), version_esquema=1,
            creada_en=AHORA.isoformat(), actualizada_en=AHORA.isoformat(),
            orden=98))
    lista = servicio.listar_reglas_aviso(pid)
    corrupta = next(r for r in lista if r["id"] == "rota1")
    assert corrupta["corrupta"] is True
    # Ni previa que salta ni edición que la revive ni pausar.
    with pytest.raises(ValueError, match="no se entiende"):
        servicio.vista_previa_regla_aviso(pid, regla_id="rota1")
    with pytest.raises(ValueError, match="no se entiende"):
        servicio.editar_regla_aviso(pid, "rota1", _regla_ticket(salida_id))
    with pytest.raises(ValueError, match="no se entiende"):
        servicio.cambiar_estado_regla_aviso(pid, "rota1", "activa")
    # La buena vecina sigue viva y la corrupta se puede borrar.
    assert servicio.vista_previa_regla_aviso(
        pid, regla_id=buena["id"])["saltaria"] is False
    servicio.borrar_regla_aviso(pid, "rota1", confirmar=True)
    assert [r["id"] for r in servicio.listar_reglas_aviso(pid)] == [
        buena["id"]]


CSV_P22 = (
    b"fecha,cliente_nombre,canal,importe\n"
    b"2026-01-10,Alfa Secreta,tienda,3000\n"
    b"2026-02-10,Alfa Secreta,tienda,2600\n"
    b"2026-12-10,Alfa Secreta,tienda,5000\n"
    b"2026-01-10,Beta Secreta,web,2800\n"
    b"2026-02-10,Beta Secreta,web,2400\n"
    b"2026-01-10,Zeta Secreta,web,2200\n"
    b"2026-02-10,Zeta Secreta,web,2100\n"
    b"2026-11-10,Epsilon Secreta,web,2500\n"
    b"2026-12-10,Nueva Secreta,web,5000\n"
)


def test_correccion2_p22_ausencia_en_curso_y_aislada(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio, CSV_P22)
    # Sin recorte: saltan Beta y Zeta (2). Alfa volvió en dic, la
    # ventana en curso, y sigue activa; Epsilon activa en nov.
    previa = servicio.vista_previa_regla_aviso(
        pid, _regla_ausencia(salida_id, umbral_importancia=2000))
    assert previa["saltaria"] is True
    assert previa["entidades_ausentes"] == 2
    assert previa["nombres"] == []
    concreta_alfa = servicio.vista_previa_regla_aviso(
        pid, _regla_ausencia(
            salida_id, entidad_valor="Alfa Secreta",
            umbral_importancia=None))
    assert concreta_alfa["saltaria"] is False
    assert "periodo en curso" in concreta_alfa["declaracion"]
    # Concreta que solo consta en la ventana en curso: activa.
    concreta_nueva = servicio.vista_previa_regla_aviso(
        pid, _regla_ausencia(
            salida_id, entidad_valor="Nueva Secreta",
            umbral_importancia=None))
    assert concreta_nueva["saltaria"] is False
    # Entidad aislada: nadie más tiene actividad tras feb y aun así
    # la ausencia se cuenta hasta nov, última ventana cerrada.
    pid2, _f2, salida2 = _proyecto(servicio, (
        b"fecha,almacen,provincia,importe\n"
        b"2026-01-10,A1,Sevilla,500\n"
        b"2026-02-10,A1,Sevilla,500\n"), nombre="Aislada")
    regla_aislada = {
        "salida_id": salida2,
        "receta": {"rol": "indicador_medida", "medida": "importe",
                   "agregacion": "suma", "formato": "moneda"},
        "recorte": {"filtros": [{
            "columna": "provincia", "valores": ["Sevilla"]}]},
        "ventana": {"granularidad": "mes"},
        "condicion": {"tipo": "ausencia", "columna_entidad": "almacen",
                      "umbral_importancia": 100, "periodos_ausencia": 2},
    }
    previa_aislada = servicio.vista_previa_regla_aviso(pid2, regla_aislada)
    assert previa_aislada["saltaria"] is True
    assert previa_aislada["entidades_ausentes"] == 1
    assert previa_aislada["nombres"] == ["A1"]
    concreta_aislada = servicio.vista_previa_regla_aviso(pid2, {
        **regla_aislada,
        "condicion": {"tipo": "ausencia", "columna_entidad": "almacen",
                      "entidad_valor": "A1", "periodos_ausencia": 2}})
    assert concreta_aislada["saltaria"] is True


# -- Corrección 3 tras QA entera 0.11.164 (21+3+0): P10/P12/P18 --

def test_correccion3_p10_variacion_hueco_rompe_racha(entorno):
    servicio, _ = entorno
    # ago 2.000 -> sep 1.000 -> oct sin filas -> nov 500.
    pid, _f, salida_id = _proyecto(servicio, (
        b"fecha,importe\n2026-08-10,2000\n2026-09-10,1000\n"
        b"2026-11-10,500\n"))
    base = {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_medida", "medida": "importe",
                   "agregacion": "suma", "formato": "moneda"},
        "ventana": {"granularidad": "mes"},
    }
    # Persistencia 2: sep y nov no son meses seguidos; el hueco de
    # oct rompe la racha y se declara, no salta en silencio.
    previa2 = servicio.vista_previa_regla_aviso(pid, {
        **base, "condicion": {
            "tipo": "variacion", "comparador": "menor", "umbral": 20,
            "unidad": "porcentaje", "persistencia": 2}})
    assert previa2["saltaria"] is False
    assert "no tiene cifra" in previa2["declaracion"]
    assert "rompe la racha" in previa2["declaracion"]
    assert "Racha mirada" not in previa2["declaracion"]
    # Persistencia 1: nov no se compara con sep llamándolo mes
    # anterior; sin cifra en oct no es comprobable.
    previa1 = servicio.vista_previa_regla_aviso(pid, {
        **base, "condicion": {
            "tipo": "variacion", "comparador": "menor", "umbral": 20,
            "unidad": "porcentaje", "persistencia": 1}})
    assert previa1["saltaria"] is None
    assert "no tiene cifra" in previa1["declaracion"]
    assert "oct" in previa1["periodo_anterior"]
    # Vecino: hueco fuera del tramo mirado no rompe nada.
    # ago 2.000 -> sep hueco -> oct 1.000 -> nov 500 (-50 %).
    pid2, _f2, salida2 = _proyecto(servicio, (
        b"fecha,importe\n2026-08-10,2000\n2026-10-10,1000\n"
        b"2026-11-10,500\n"), nombre="HuecoViejo")
    previa_ok = servicio.vista_previa_regla_aviso(pid2, {
        **base, "salida_id": salida2, "condicion": {
            "tipo": "variacion", "comparador": "menor", "umbral": 20,
            "unidad": "porcentaje", "persistencia": 1}})
    assert previa_ok["saltaria"] is True
    # Concordancia de la observación QA: semanas seguidas.
    previa_semana = servicio.vista_previa_regla_aviso(pid, {
        **base, "ventana": {"granularidad": "semana"},
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 100, "persistencia": 2}})
    assert "durante 2 semanas seguidas" in previa_semana["frase"]


def test_correccion3_p12_editar_pausada_no_reactiva(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    servicio.cambiar_estado_regla_aviso(pid, creada["id"], "pausada")
    # Editar solo el umbral, sin decir estado: sigue pausada y el
    # cambio declarado lo dice.
    editada = servicio.editar_regla_aviso(pid, creada["id"], {
        **_regla_ticket(salida_id),
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 28, "persistencia": 3}})
    assert editada["estado"] == "pausada"
    assert "Sigue pausada" in editada["cambio_declarado"]
    assert servicio.obtener_regla_aviso(
        pid, creada["id"])["estado"] == "pausada"
    # Reactivar editando solo si se dice expresamente, declarado.
    reactivada = servicio.editar_regla_aviso(pid, creada["id"], {
        **_regla_ticket(salida_id), "estado": "activa",
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 28, "persistencia": 3}})
    assert reactivada["estado"] == "activa"
    assert "Estaba pausada y queda reactivada" in (
        reactivada["cambio_declarado"])
    # Editar una activa sin decir estado la deja activa; pausarla
    # editando también se dice expresamente y se declara.
    sigue = servicio.editar_regla_aviso(pid, creada["id"], {
        **_regla_ticket(salida_id),
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 27, "persistencia": 3}})
    assert sigue["estado"] == "activa"
    pausada = servicio.editar_regla_aviso(pid, creada["id"], {
        **_regla_ticket(salida_id), "estado": "pausada",
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 27, "persistencia": 3}})
    assert pausada["estado"] == "pausada"
    assert "Queda pausada" in pausada["cambio_declarado"]


def test_correccion3_p18_salida_o_medida_fantasma(entorno):
    servicio, _ = entorno
    pid, _f, salida_id = _proyecto(servicio)
    buena = servicio.crear_regla_aviso(pid, _regla_ticket(salida_id))
    from sqlalchemy import insert

    from etlmaster.persistencia import tabla_dashboard_reglas_aviso
    documento = servicio.repo.obtener_regla_aviso_dashboard(
        buena["id"])["regla"]

    def sembrar(regla_id, doc, salida_columna, orden):
        with servicio.repo.motor.begin() as conexion:
            conexion.execute(insert(tabla_dashboard_reglas_aviso).values(
                id=regla_id, proyecto_id=pid, panel_id=None,
                salida_id=salida_columna, estado="activa",
                urgencia="menor", regla_json=json.dumps(doc),
                version_esquema=1, creada_en=AHORA.isoformat(),
                actualizada_en=AHORA.isoformat(), orden=orden))

    fantasma_salida = deepcopy(documento)
    fantasma_salida["salida_id"] = "salida-fantasma"
    fantasma_salida["receta"]["salida_id"] = "salida-fantasma"
    sembrar("fantasma1", fantasma_salida, "salida-fantasma", 91)
    fantasma_medida = deepcopy(documento)
    fantasma_medida["receta"]["medida"] = "columna_que_no_existe"
    sembrar("fantasma2", fantasma_medida, salida_id, 92)
    fantasma_recorte = deepcopy(documento)
    fantasma_recorte["recorte"] = {"filtros": [
        {"columna": "columna_que_no_existe", "valores": ["x"]}]}
    sembrar("fantasma3", fantasma_recorte, salida_id, 93)

    lista = {r["id"]: r for r in servicio.listar_reglas_aviso(pid)}
    assert lista[buena["id"]]["corrupta"] is False
    for regla_id, motivo in (
            ("fantasma1", "ya no existe en este proyecto"),
            ("fantasma2", "columna_que_no_existe"),
            ("fantasma3", "columna_que_no_existe")):
        leida = lista[regla_id]
        assert leida["corrupta"] is True
        assert motivo in leida["aviso"]
        assert "frase" not in leida
        assert servicio.obtener_regla_aviso(
            pid, regla_id)["corrupta"] is True
        # Ni previa ni edición que la revive ni pausar/reactivar.
        with pytest.raises(ValueError):
            servicio.vista_previa_regla_aviso(pid, regla_id=regla_id)
        with pytest.raises(ValueError, match="Bórrala y crea una nueva"):
            servicio.editar_regla_aviso(
                pid, regla_id, _regla_ticket(salida_id))
        with pytest.raises(ValueError, match="Bórrala y crea una nueva"):
            servicio.cambiar_estado_regla_aviso(pid, regla_id, "pausada")
    # La buena vecina sigue viva y las fantasma se pueden borrar.
    assert servicio.vista_previa_regla_aviso(
        pid, regla_id=buena["id"])["saltaria"] is False
    for regla_id in ("fantasma1", "fantasma2", "fantasma3"):
        servicio.borrar_regla_aviso(pid, regla_id, confirmar=True)
    assert [r["id"] for r in servicio.listar_reglas_aviso(pid)] == [
        buena["id"]]


def test_correccion4_p10_singular_en_previa_sin_cifra_y_vecinos():
    # QA entera 0.11.165, único parcial P10: la previa sin cifra con
    # persistencia 1 decía «aún no hay 1 días seguidos» (y semanas/
    # meses/años). Singular con concordancia en las 4 ventanas, y el
    # plural de siempre cuando la persistencia es mayor que 1.
    from etlmaster.dashboard_avisos import (
        vista_previa_ausencia, vista_previa_desde_serie)

    def previa_umbral(granularidad, persistencia, ventanas):
        regla = {
            "ventana": {"granularidad": granularidad},
            "receta": {"formato": "moneda"},
            "condicion": {"tipo": "umbral", "comparador": "menor",
                          "umbral": 43, "persistencia": persistencia}}
        return vista_previa_desde_serie(regla, ventanas, None)

    sin_cifra = [{"etiqueta": "nov 2026", "valor": None, "cerrada": True}]
    for granularidad, esperado in (
            ("dia", "aún no hay 1 día seguido con cifra"),
            ("semana", "aún no hay 1 semana seguida con cifra"),
            ("mes", "aún no hay 1 mes seguido con cifra"),
            ("ano", "aún no hay 1 año seguido con cifra")):
        previa = previa_umbral(granularidad, 1, sin_cifra)
        assert previa["saltaria"] is False
        assert esperado in previa["declaracion"], previa["declaracion"]
        for plural in ("1 días", "1 semanas", "1 meses", "1 años"):
            assert plural not in previa["declaracion"]
    # Sin ninguna ventana tampoco sale el plural con 1.
    assert "1 día seguido" in previa_umbral("dia", 1, [])["declaracion"]
    # Plural intacto con persistencia mayor que 1.
    assert "aún no hay 3 días seguidos con cifra" in previa_umbral(
        "dia", 3, sin_cifra)["declaracion"]
    assert "aún no hay 2 semanas seguidas con cifra" in previa_umbral(
        "semana", 2, sin_cifra)["declaracion"]

    # Vecino de redacción de persistencia: previa de ausencia.
    # Antes: «1 semana cerrado» y «2 semanas cerrados».
    def previa_ausencia(granularidad, periodos, serie, etiquetas):
        regla = {
            "ventana": {"granularidad": granularidad},
            "receta": {"formato": "moneda"},
            "condicion": {"tipo": "ausencia",
                          "columna_entidad": "cliente",
                          "entidad_valor": "CLI-A",
                          "periodos_ausencia": periodos,
                          "umbral_importancia": None}}
        return vista_previa_ausencia(
            regla, serie, etiquetas, personal=False)

    una = previa_ausencia(
        "semana", 1, {"CLI-A": [100.0, None]}, ["sem 1", "sem 2"])
    assert "lleva 1 semana cerrada sin actividad" in una["declaracion"]
    dos = previa_ausencia(
        "semana", 2, {"CLI-A": [100.0, None, None]},
        ["sem 1", "sem 2", "sem 3"])
    assert "lleva 2 semanas cerradas sin actividad" in dos["declaracion"]
    assert "semanas cerrados" not in dos["declaracion"]
    mes = previa_ausencia(
        "mes", 1, {"CLI-A": [100.0, None]}, ["oct 2026", "nov 2026"])
    assert "lleva 1 mes cerrado sin actividad" in mes["declaracion"]


def test_correccion5_p19_concordancia_ventana_todas_las_plantillas():
    # QA entera 0.11.166, único parcial P19: la frase de importancia
    # con ventana semana decía «en un semana». Barrido completo:
    # cada plantilla de frase/previa que nombra la ventana se recorre
    # en las 4 ventanas (día/semana/mes/año), singular y plural, y
    # ninguna puede soltar una forma sin concordancia de género
    # (un/una, este/esta, cerrado/cerrada, seguido/seguida).
    from etlmaster.dashboard_avisos import (
        frase_regla, vista_previa_ausencia, vista_previa_desde_serie)

    # granularidad -> (cada, en un/una, frente al/la anterior,
    # 1 seguido/a, 2 seguidos/as, 1 cerrado/a, 2 cerrados/as)
    esperado = {
        "dia": ("cada día", "en un día", "frente al día anterior",
                "1 día seguido", "2 días seguidos",
                "1 día cerrado", "2 días cerrados"),
        "semana": ("cada semana", "en una semana",
                   "frente a la semana anterior",
                   "1 semana seguida", "2 semanas seguidas",
                   "1 semana cerrada", "2 semanas cerradas"),
        "mes": ("cada mes", "en un mes", "frente al mes anterior",
                "1 mes seguido", "2 meses seguidos",
                "1 mes cerrado", "2 meses cerrados"),
        "ano": ("cada año", "en un año", "frente al año anterior",
                "1 año seguido", "2 años seguidos",
                "1 año cerrado", "2 años cerrados"),
    }
    prohibidas = (
        "un semana", "una día", "una mes", "una año",
        "este semana", "esta día", "esta mes", "esta año",
        "el semana", "la día", "la mes", "la año",
        "semana seguido", "semana cerrado",
        "semanas seguidos", "semanas cerrados",
        "día seguida", "día cerrada", "días seguidas", "días cerradas",
        "mes seguida", "mes cerrada", "meses seguidas", "meses cerradas",
        "año seguida", "año cerrada", "años seguidas", "años cerradas",
        "1 días", "1 semanas", "1 meses", "1 años",
    )

    def regla(granularidad, condicion):
        return {"ventana": {"granularidad": granularidad},
                "receta": {"rol": "indicador_suma", "medida": "importe",
                           "agregacion": "suma", "formato": "moneda"},
                "recorte": {}, "condicion": condicion}

    textos = []
    for granularidad, (cada, en_un, frente, uno_seg, dos_seg,
                       uno_cer, dos_cer) in esperado.items():
        # Frase umbral: persistencia 1 (cada…) y 2 (durante…).
        f = frase_regla(regla(granularidad, {
            "tipo": "umbral", "comparador": "menor", "umbral": 45,
            "persistencia": 1}))
        assert f.endswith(f"baja de 45 € {cada}."), f
        textos.append(f)
        f = frase_regla(regla(granularidad, {
            "tipo": "umbral", "comparador": "menor", "umbral": 45,
            "persistencia": 2}))
        assert f"durante {dos_seg}" in f, f
        textos.append(f)
        # Frase variación: frente al/la… anterior, con y sin racha.
        f = frase_regla(regla(granularidad, {
            "tipo": "variacion", "comparador": "menor", "umbral": 10,
            "unidad": "porcentaje", "persistencia": 1}))
        assert frente in f, f
        textos.append(f)
        f = frase_regla(regla(granularidad, {
            "tipo": "variacion", "comparador": "menor", "umbral": 10,
            "unidad": "porcentaje", "persistencia": 2}))
        assert frente in f and f"durante {dos_seg}" in f, f
        textos.append(f)
        # Frase ausencia genérica (P19): importancia en un/una…,
        # periodos 1 y 2.
        for periodos, durante in ((1, f"durante 1 {en_un.split()[2]}"),
                                  (2, f"durante {dos_seg}")):
            f = frase_regla(regla(granularidad, {
                "tipo": "ausencia", "columna_entidad": "almacen",
                "entidad_valor": None, "periodos_ausencia": periodos,
                "umbral_importancia": 1000}))
            assert f"1.000 € o más {en_un}" in f, f
            assert durante in f, f
            textos.append(f)
        # Frase ausencia personal: misma plantilla de importancia.
        f = frase_regla(regla(granularidad, {
            "tipo": "ausencia", "columna_entidad": "cliente",
            "entidad_valor": None, "periodos_ausencia": 2,
            "umbral_importancia": 1000}), personales={"cliente"})
        assert f"1.000 € o más {en_un}" in f, f
        assert f"durante {dos_seg}" in f, f
        textos.append(f)
        # Frase ausencia concreta con importancia declarada.
        f = frase_regla(regla(granularidad, {
            "tipo": "ausencia", "columna_entidad": "almacen",
            "entidad_valor": "NORTE", "periodos_ausencia": 1,
            "umbral_importancia": 1000}))
        assert f"1.000 € o más {en_un}" in f, f
        textos.append(f)
        # Previa umbral sin cifra: 1 seguido/a y 2 seguidos/as.
        sin_cifra = [{"etiqueta": "x", "valor": None, "cerrada": True}]
        for persistencia, tramo in ((1, uno_seg), (2, dos_seg)):
            previa = vista_previa_desde_serie(regla(granularidad, {
                "tipo": "umbral", "comparador": "menor", "umbral": 45,
                "persistencia": persistencia}), sin_cifra, None)
            assert f"aún no hay {tramo} con cifra" in previa["declaracion"]
            textos.append(previa["declaracion"])
        # Previa variación sin cerradas bastantes: cerrados/as
        # seguidos/as; y racha mirada con 3 cerradas que caen.
        previa = vista_previa_desde_serie(regla(granularidad, {
            "tipo": "variacion", "comparador": "menor", "umbral": 10,
            "unidad": "porcentaje", "persistencia": 2}),
            [{"etiqueta": "a", "valor": 100.0, "cerrada": True}], None)
        assert f"{dos_cer} {dos_seg.split()[-1]}" in previa["declaracion"], \
            previa["declaracion"]
        textos.append(previa["declaracion"])
        previa = vista_previa_desde_serie(regla(granularidad, {
            "tipo": "variacion", "comparador": "menor", "umbral": 10,
            "unidad": "porcentaje", "persistencia": 2}),
            [{"etiqueta": e, "valor": v, "cerrada": True}
             for e, v in (("a", 100.0), ("b", 80.0), ("c", 64.0))], None)
        assert previa["saltaria"] is True
        assert dos_seg in previa["declaracion"], previa["declaracion"]
        textos.append(previa["declaracion"])
        # Previa ausencia: 1 cerrado/a y 2 cerrados/as.
        for periodos, tramo in ((1, uno_cer), (2, dos_cer)):
            serie = {"NORTE": [2000.0] + [None] * periodos}
            etiquetas = [f"p{i}" for i in range(periodos + 1)]
            previa = vista_previa_ausencia(regla(granularidad, {
                "tipo": "ausencia", "columna_entidad": "almacen",
                "entidad_valor": "NORTE",
                "periodos_ausencia": periodos,
                "umbral_importancia": None}),
                serie, etiquetas, personal=False)
            assert f"lleva {tramo} sin actividad" in previa["declaracion"]
            textos.append(previa["declaracion"])
    # Barrido final: ninguna forma sin concordancia en ningún texto.
    for texto in textos:
        for prohibida in prohibidas:
            assert prohibida not in texto, (prohibida, texto)
