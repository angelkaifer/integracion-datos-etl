"""F6 Grupo 2: evaluación sin ruido, episodios (matriz 24).

D1 solo fijo y D2 cuatro familias; D3 momentos perezosos y D4
episodio con histéresis del 2 % fijados en matriz. Cuentas a mano
de la siembra: S1 salta el viernes desde el miércoles y resuelve
el domingo a 33 € (sábado 30,50 no resuelve: histéresis 30,60);
S3 variación −25 % y tramo equivalente −25 % con cobertura 15/30;
S6 oscilación = 2 episodios; S7 fuente tarde sin episodio de
cifra; S11 martes no es alarma; S14 salta solo el importante que
se va. Sin centro (G4), sin correo y sin tocar Programar.
"""
import json
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from tests.test_dashboard_f6_grupo1_regla_aviso import (
    CSV_S14,
    SECRETOS,
    _proyecto,
    _regla_ausencia,
)

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)


def _entorno(tmp_path, ahora=AHORA):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f6g2.db")
    reloj = {"ahora": ahora}
    servicio = Servicio(repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
    return servicio, reloj, repo


def _csv_dias(pares):
    lineas = ["fecha,importe"] + [f"{fecha},{valor}" for fecha, valor in pares]
    return ("\n".join(lineas) + "\n").encode()


def _regla_media(salida_id, umbral=30, persistencia=1, granularidad="dia",
                 comparador="menor"):
    return {
        "salida_id": salida_id, "titulo_cifra": "ticket medio",
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "recorte": {"filtros": []},
        "ventana": {"granularidad": granularidad},
        "condicion": {"tipo": "umbral", "comparador": comparador,
                      "umbral": umbral, "persistencia": persistencia},
    }


def _recargar_y_ejecutar(servicio, pid, fuente_id, csv):
    servicio.recargar_fuente(pid, fuente_id, "ventas.csv", csv)
    return servicio.ejecutar_transformacion(pid)


S1 = [("2026-12-07", 32), ("2026-12-08", 31), ("2026-12-09", 29),
      ("2026-12-10", 28.4), ("2026-12-11", 29.5),
      ("2026-12-12", 30.5), ("2026-12-13", 33)]


def test_p1_p3_p5_p6_s1_salta_desde_miercoles_y_resuelve_domingo(tmp_path):
    servicio, reloj, repo = _entorno(
        tmp_path, datetime(2026, 12, 12, 10, 0, tzinfo=UTC))
    try:
        pid, fuente_id, salida_id = _proyecto(servicio, _csv_dias(S1[:5]))
        creada = servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, persistencia=3))
        assert "ya está pasando" in creada["declaracion"]
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1
        episodio = episodios[0]
        assert episodio["estado"] == "abierto"
        assert episodio["cifra"] == 29.5
        assert episodio["umbral"] == 30
        assert episodio["desde_cuando"] == "09/12/2026"
        assert episodio["periodo"] == "11/12/2026"
        assert episodio["abierta_en"].startswith("2026-12-12")
        # Sábado 30,50: ya no cumple pero la histéresis (30,60) no
        # resuelve; mismo episodio actualizado, sin reavisar.
        reloj["ahora"] = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(S1[:6]))
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1
        assert episodios[0]["id"] == episodio["id"]
        assert episodios[0]["estado"] == "abierto"
        assert episodios[0]["cifra"] == 30.5
        assert episodios[0]["desde_cuando"] == "09/12/2026"
        assert "histéresis" in episodios[0]["declaracion"]
        # Domingo 33: resuelve con fecha y cifra de resolución.
        reloj["ahora"] = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(S1))
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1
        assert episodios[0]["estado"] == "resuelto"
        assert episodios[0]["cifra_resolucion"] == 33
        assert episodios[0]["resuelta_en"].startswith("2026-12-14")
    finally:
        repo.cerrar()


def test_p2_p3_no_salta_sin_racha_y_comprobacion_fechada(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        # S2: rachas de 1 y 2, nunca 3 seguidos bajo 30.
        pares = [("2026-12-07", 29), ("2026-12-08", 31),
                 ("2026-12-09", 29), ("2026-12-10", 28),
                 ("2026-12-11", 31)]
        pid, _f, salida_id = _proyecto(servicio, _csv_dias(pares))
        creada = servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, persistencia=3))
        assert "hoy no pasa" in creada["declaracion"]
        assert servicio.listar_episodios_aviso(pid) == []
        comprobacion = creada["ultima_comprobacion"]
        assert comprobacion["resultado"] == "no_pasa"
        assert "Mirado, no pasa" in comprobacion["motivo"]
        assert comprobacion["comprobada_en"].startswith("2026-12-18")
        # Borde exacto: 50,00 no baja de 50; llega a 50 o menos sí.
        pid2, _f2, salida2 = _proyecto(
            servicio, b"fecha,existencias\n2026-12-10,50\n", nombre="Stock")
        base = {
            "salida_id": salida2,
            "receta": {"rol": "indicador_medida", "medida": "existencias",
                       "agregacion": "suma", "formato": "numero"},
            "ventana": {"granularidad": "total"},
        }
        baja = servicio.crear_regla_aviso(pid2, {
            **base, "condicion": {"tipo": "umbral", "comparador": "menor",
                                  "umbral": 50}})
        assert baja["ultima_comprobacion"]["resultado"] == "no_pasa"
        assert servicio.listar_episodios_aviso(pid2) == []
        llega = servicio.crear_regla_aviso(pid2, {
            **base, "condicion": {"tipo": "umbral",
                                  "comparador": "menor_igual",
                                  "umbral": 50}})
        assert llega["ultima_comprobacion"]["resultado"] == "pasa"
        assert len(servicio.listar_episodios_aviso(pid2)) == 1
    finally:
        repo.cerrar()


def test_p4_p19_repeticion_y_concurrencia_un_solo_episodio(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        pid, fuente_id, salida_id = _proyecto(servicio, _csv_dias(S1[:5]))
        servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, persistencia=3))
        abierta = servicio.listar_episodios_aviso(pid)[0]["abierta_en"]
        for _ in range(5):
            servicio.evaluar_avisos_dashboard(pid)
        for _ in range(10):
            servicio.dashboard(pid)
        # Recargar idéntico y ejecutar sin cambios: sigue uno.
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(S1[:5]))
        # Dos pasadas solapadas no duplican ni dejan uno a medias.
        hilos = [threading.Thread(
            target=servicio.evaluar_avisos_dashboard, args=(pid,))
            for _ in range(8)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1
        assert episodios[0]["abierta_en"] == abierta
        assert episodios[0]["estado"] == "abierto"
    finally:
        repo.cerrar()


def test_p6_p7_oscilacion_s6_dos_episodios_enlazados(tmp_path):
    servicio, reloj, repo = _entorno(
        tmp_path, datetime(2026, 12, 8, 10, 0, tzinfo=UTC))
    try:
        valores = [29.9, 30.1, 29.8, 30.59, 30.60, 29.95]
        pares = [(f"2026-12-{7 + i:02d}", v) for i, v in enumerate(valores)]
        pid, fuente_id, salida_id = _proyecto(servicio, _csv_dias(pares[:1]))
        servicio.crear_regla_aviso(pid, _regla_media(salida_id))
        for corte in range(2, 7):
            reloj["ahora"] = datetime(
                2026, 12, 7 + corte, 10, 0, tzinfo=UTC)
            _recargar_y_ejecutar(
                servicio, pid, fuente_id, _csv_dias(pares[:corte]))
            episodios = servicio.listar_episodios_aviso(pid)
            abiertos = [e for e in episodios if e["estado"] == "abierto"]
            assert len(abiertos) <= 1
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 2
        assert episodios[0]["estado"] == "resuelto"
        assert episodios[0]["cifra_resolucion"] == 30.60
        assert episodios[1]["estado"] == "abierto"
        assert episodios[1]["anterior_episodio_id"] == episodios[0]["id"]
    finally:
        repo.cerrar()


def test_p8_variacion_s3_y_tramo_equivalente_con_cobertura(tmp_path):
    servicio, reloj, repo = _entorno(
        tmp_path, datetime(2026, 4, 10, 10, 0, tzinfo=UTC))
    try:
        pares = [("2026-02-01", 10000), ("2026-03-01", 7500)]
        pid, fuente_id, salida_id = _proyecto(servicio, _csv_dias(pares))
        regla = _regla_media(salida_id, granularidad="mes")
        regla["receta"] = {"rol": "indicador_medida", "medida": "importe",
                           "agregacion": "suma", "formato": "moneda"}
        regla["condicion"] = {"tipo": "variacion", "comparador": "menor",
                              "umbral": 20, "unidad": "porcentaje"}
        creada = servicio.crear_regla_aviso(pid, regla)
        assert creada["ultima_comprobacion"]["resultado"] == "pasa"
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["cifra"] == 7500
        assert episodio["detalle"]["cifra_anterior"] == 10000
        assert episodio["detalle"]["variacion"] == -25
        # Abril 7.400: −1,3 % resuelve, sin episodio nuevo.
        reloj["ahora"] = datetime(2026, 5, 10, 10, 0, tzinfo=UTC)
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(
            pares + [("2026-04-01", 7400)]))
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1
        assert episodios[0]["estado"] == "resuelto"

        # Parcial: abril 1-15 lleva 3.750, marzo 1-15 llevó 5.000.
        reloj["ahora"] = datetime(2026, 4, 16, 10, 0, tzinfo=UTC)
        pid2, _f2, salida2 = _proyecto(servicio, _csv_dias([
            ("2026-03-01", 5000), ("2026-03-20", 2500),
            ("2026-04-15", 3750)]), nombre="Parcial")
        regla2 = _regla_media(salida2, granularidad="mes")
        regla2["receta"] = regla["receta"]
        regla2["condicion"] = regla["condicion"]
        creada2 = servicio.crear_regla_aviso(pid2, regla2)
        assert creada2["ultima_comprobacion"]["resultado"] == "pasa"
        episodio2 = servicio.listar_episodios_aviso(pid2)[0]
        assert episodio2["detalle"]["cifra_anterior"] == 5000
        assert episodio2["detalle"]["cobertura"] == 0.5
        assert episodio2["detalle"]["equivalente"] is True
        assert "cobertura 50 %" in episodio2["declaracion"]

        # Un solo día de abril: cobertura muy baja, no declara.
        reloj["ahora"] = datetime(2026, 4, 2, 10, 0, tzinfo=UTC)
        pid3, _f3, salida3 = _proyecto(servicio, _csv_dias([
            ("2026-03-01", 5000), ("2026-03-20", 2500),
            ("2026-04-01", 100)]), nombre="UnDia")
        regla3 = _regla_media(salida3, granularidad="mes")
        regla3["receta"] = regla["receta"]
        regla3["condicion"] = regla["condicion"]
        creada3 = servicio.crear_regla_aviso(pid3, regla3)
        assert creada3["ultima_comprobacion"]["resultado"] == "no_evaluable"
        assert "cobertura" in creada3["ultima_comprobacion"]["motivo"]
        assert servicio.listar_episodios_aviso(pid3) == []
    finally:
        repo.cerrar()


def test_p9_martes_no_es_alarma_s11(tmp_path):
    servicio, reloj, repo = _entorno(
        tmp_path, datetime(2026, 12, 21, 10, 0, tzinfo=UTC))
    try:
        semana = [800, 600, 850, 900, 1200, 1500, 700]
        pares = [(f"2026-12-{7 + i:02d}", semana[i % 7]) for i in range(14)]
        pid, _f, salida_id = _proyecto(servicio, _csv_dias(pares))
        regla = _regla_media(salida_id, granularidad="semana")
        regla["receta"] = {"rol": "indicador_medida", "medida": "importe",
                           "agregacion": "suma", "formato": "moneda"}
        regla["condicion"] = {"tipo": "variacion", "comparador": "menor",
                              "umbral": 20, "unidad": "porcentaje"}
        creada = servicio.crear_regla_aviso(pid, regla)
        assert creada["ultima_comprobacion"]["resultado"] == "no_pasa"
        diaria = _regla_media(salida_id, umbral=700, persistencia=3)
        diaria["receta"] = regla["receta"]
        creada2 = servicio.crear_regla_aviso(pid, diaria)
        assert creada2["ultima_comprobacion"]["resultado"] == "no_pasa"
        assert servicio.listar_episodios_aviso(pid) == []
    finally:
        repo.cerrar()


def test_p10_p11_p12_fuente_tarde_s7_y_vuelta_de_datos(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        pid, fuente_id, salida_id = _proyecto(servicio, _csv_dias(S1))
        servicio.guardar_cadencia_fuente(pid, salida_id, "ventas.csv", 1)
        reloj["ahora"] = AHORA + timedelta(days=10)
        # La cifra vieja (33 < 34) cruzaría, pero va vieja: cero
        # episodios de cifra y uno de fuente ámbar.
        creada = servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, umbral=34))
        assert creada["ultima_comprobacion"]["resultado"] == "no_evaluable"
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1
        assert episodios[0]["tipo"] == "fuente"
        assert episodios[0]["nivel"] == "ambar"
        assert "sin actualizar desde hace 10 días" in episodios[0][
            "declaracion"]
        assert "cadencia esperada: cada día" in episodios[0]["declaracion"]
        # Regla de fuente: mismo episodio por regla, pasa.
        regla_fuente = {
            "salida_id": salida_id, "ventana": {"granularidad": "total"},
            "condicion": {"tipo": "fuente", "fuentes": ["ventas.csv"]},
        }
        creada_f = servicio.crear_regla_aviso(pid, regla_fuente)
        assert creada_f["ultima_comprobacion"]["resultado"] == "pasa"
        # Al volver los datos y ejecutar: fuente resuelve y cifra
        # se evalúa de verdad en la misma pasada.
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(
            S1 + [("2026-12-28", 20)]))
        episodios = servicio.listar_episodios_aviso(pid)
        fuentes = [e for e in episodios if e["tipo"] == "fuente"]
        cifras = [e for e in episodios if e["tipo"] == "cifra"]
        assert fuentes and all(e["estado"] == "resuelto" for e in fuentes)
        assert len(cifras) == 1 and cifras[0]["estado"] == "abierto"
        assert cifras[0]["cifra"] == 20

        # Sin cadencia no se inventa «tarde»: se declara.
        pid2, _f2, salida2 = _proyecto(
            servicio, _csv_dias(S1), nombre="SinCadencia")
        reloj["ahora"] = AHORA + timedelta(days=30)
        creada2 = servicio.crear_regla_aviso(
            pid2, _regla_media(salida2, umbral=34))
        assert creada2["ultima_comprobacion"]["resultado"] == "pasa"
        assert creada2["ultima_comprobacion"]["detalle"][
            "fuentes_sin_cadencia"] == ["ventas.csv"]
        assert [e["tipo"] for e in servicio.listar_episodios_aviso(pid2)] == [
            "cifra"]
    finally:
        repo.cerrar()


def test_p13_momentos_exactos_y_programar_intacto(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        pid, fuente_id, salida_id = _proyecto(servicio, _csv_dias(S1))
        servicio.crear_regla_aviso(pid, _regla_media(salida_id, umbral=30))
        assert servicio.listar_episodios_aviso(pid) == []
        # Datos nuevos sin ejecutar: abrir el Dashboard no abre
        # episodio de cifra con datos viejos.
        servicio.recargar_fuente(pid, fuente_id, "ventas.csv", _csv_dias(
            S1 + [("2026-12-14", 20)]))
        tablero = servicio.dashboard(pid)
        assert tablero["avisos_evaluados"]["comprobaciones"][0][
            "resultado"] == "no_evaluable"
        assert servicio.listar_episodios_aviso(pid) == []
        # G1.2 retira la exclusión: la pasada programada buena
        # evalúa los avisos en la misma pasada, sin duplicar.
        servicio.ejecutar_transformacion(pid, _desde_programacion=True)
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1 and episodios[0]["cifra"] == 20
        # Al abrir el Dashboard no se duplica el episodio.
        servicio.dashboard(pid)
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1 and episodios[0]["cifra"] == 20
        # Programar no conoce la evaluación de avisos.
        programacion = (RAIZ / "src/etlmaster/programacion.py").read_text(
            encoding="utf-8")
        assert "evaluar_avisos" not in programacion
        assert "episodio" not in programacion
    finally:
        repo.cerrar()


def test_p14_fechas_reales_nunca_fechadas_atras(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        pid, _f, salida_id = _proyecto(servicio, _csv_dias(S1[:5]))
        creada = servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, persistencia=3))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        # El problema empezó el 09/12 según los datos; la apertura
        # y la comprobación son de hoy, 18/12, sin fingir aviso
        # en su momento.
        assert episodio["desde_cuando"] == "09/12/2026"
        assert episodio["abierta_en"].startswith("2026-12-18")
        assert "18/12/2026" in episodio["abierta_texto"]
        assert "cerrado no avisa" in creada["evaluacion"]["declaracion"]
    finally:
        repo.cerrar()


def test_p15_pausada_no_evalua_y_reactivada_si(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        pid, fuente_id, salida_id = _proyecto(servicio, _csv_dias(S1[:5]))
        creada = servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, persistencia=3))
        pausada = servicio.cambiar_estado_regla_aviso(
            pid, creada["id"], "pausada")
        assert "declarado pausado" in pausada["declaracion"]
        # Datos que resolverían: pausada no resuelve en silencio.
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(S1))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["estado"] == "abierto"
        assert episodio["regla_pausada"] is True
        assert "pausada" in episodio["declaracion"]
        reactivada = servicio.cambiar_estado_regla_aviso(
            pid, creada["id"], "activa")
        assert "comprobado al momento" in reactivada["declaracion"]
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["estado"] == "resuelto"
    finally:
        repo.cerrar()


def test_p16_regla_rota_no_tumba_la_pasada(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        pid, _f, salida_id = _proyecto(servicio, _csv_dias(S1[:5]))
        sana = servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, persistencia=3))
        # Regla corrupta y regla cuya salida ya no existe, sembradas
        # en base como las dejaría una versión que no se entiende.
        for regla_id, salida_rota, documento in (
                ("rota1", salida_id, {"version": 99}),
                ("rota2", "salida-que-no-existe",
                 _regla_media("salida-que-no-existe"))):
            servicio.repo.guardar_regla_aviso_dashboard({
                "id": regla_id, "proyecto_id": pid, "panel_id": None,
                "salida_id": salida_rota, "estado": "activa",
                "urgencia": "menor", "regla": documento,
                "version_esquema": 1, "creada_en": AHORA,
                "actualizada_en": AHORA, "orden": 0})
        evaluacion = servicio.evaluar_avisos_dashboard(pid)
        resultados = {c["regla_id"]: c["resultado"]
                      for c in evaluacion["comprobaciones"]}
        assert resultados[sana["id"]] == "pasa"
        assert resultados["rota1"] == "no_evaluable"
        assert resultados["rota2"] == "no_evaluable"
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1
        assert episodios[0]["regla_id"] == sana["id"]
        # El Dashboard sigue vivo con las rotas declaradas.
        assert servicio.dashboard(pid)["avisos_evaluados"][
            "episodios_abiertos"]
    finally:
        repo.cerrar()


def test_p17_imposibles_declaran_contexto_de_salud(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        # La salud F2 marca el centinela con serie suficiente.
        pares = [(f"2026-12-{7 + i:02d}", 32) for i in range(8)] + [
            ("2026-12-15", -999)]
        pid, _f, salida_id = _proyecto(servicio, _csv_dias(pares))
        servicio.crear_regla_aviso(pid, _regla_media(salida_id))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["cifra"] == -999
        assert episodio["detalle"]["salud_texto"]
        assert "salud" in episodio["declaracion"]
        assert "999" in episodio["declaracion"]
    finally:
        repo.cerrar()


def test_p18_empeorar_se_marca_y_mejorar_sin_resolver_tambien(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        pid, fuente_id, salida_id = _proyecto(
            servicio, _csv_dias([("2026-12-11", 29.5)]))
        servicio.crear_regla_aviso(pid, _regla_media(salida_id))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["empeorado_para_reavisar"] is False
        # 27,00 = 30 × 0,9: empeoramiento declarado del 10 %.
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(
            [("2026-12-11", 29.5), ("2026-12-12", 27)]))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["empeorado_para_reavisar"] is True
        assert "10 %" in episodio["motivo_reaviso"]
        # Mejora a 29,90 sin salir de la zona: sigue abierto, sin
        # marca de reaviso y con su cifra nueva.
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(
            [("2026-12-11", 29.5), ("2026-12-12", 27),
             ("2026-12-13", 29.9)]))
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1
        assert episodios[0]["estado"] == "abierto"
        assert episodios[0]["cifra"] == 29.9
        assert episodios[0]["empeorado_para_reavisar"] is False
    finally:
        repo.cerrar()


def test_ajustar_umbral_reevalua_sin_duplicar(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        pid, _f, salida_id = _proyecto(
            servicio, _csv_dias([("2026-12-11", 28.4)]))
        creada = servicio.crear_regla_aviso(pid, _regla_media(salida_id))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        # Ajustar a 29: sigue cumpliendo, mismo episodio y desde.
        editada = servicio.editar_regla_aviso(
            pid, creada["id"], _regla_media(salida_id, umbral=29))
        assert "Comprobado al ajustar" in editada["cambio_declarado"]
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1
        assert episodios[0]["id"] == episodio["id"]
        assert episodios[0]["desde_cuando"] == episodio["desde_cuando"]
        # Ajustar a 28: ya no cumple y sale por histéresis (28,56).
        servicio.editar_regla_aviso(
            pid, creada["id"], _regla_media(salida_id, umbral=28))
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1
        assert episodios[0]["estado"] == "resuelto"
    finally:
        repo.cerrar()


def test_p20_p21_p23_ausencia_s14_un_episodio_sin_personales(tmp_path):
    servicio, reloj, repo = _entorno(
        tmp_path, datetime(2026, 5, 10, 10, 0, tzinfo=UTC))
    try:
        pid, _f, salida_id = _proyecto(servicio, CSV_S14)
        creada = servicio.crear_regla_aviso(pid, _regla_ausencia(salida_id))
        assert creada["ultima_comprobacion"]["resultado"] == "pasa"
        episodios = servicio.listar_episodios_aviso(pid)
        # Solo el importante que se va: pequeño (80) y fue
        # importante (última actividad 50) no saltan.
        assert len(episodios) == 1
        episodio = episodios[0]
        assert episodio["tipo"] == "ausencia"
        ausencia = episodio["detalle"]["ausencia"]
        assert ausencia["ultima_actividad_valor"] == 1500
        assert ausencia["periodos_sin_actividad"] == 2
        assert "mar 2026" in episodio["desde_cuando"]
        texto = json.dumps(episodios, ensure_ascii=False)
        for secreto in SECRETOS:
            assert secreto not in texto
        assert "(dato personal oculto)" in texto
        # Reevaluar lo mismo no reavisa ni duplica.
        servicio.evaluar_avisos_dashboard(pid)
        servicio.dashboard(pid)
        assert len(servicio.listar_episodios_aviso(pid)) == 1
        # Aislamiento: otro proyecto no ve ni evalúa estos episodios.
        pid2, _f2, _s2 = _proyecto(
            servicio, _csv_dias(S1), nombre="Otro")
        assert servicio.listar_episodios_aviso(pid2) == []
        assert servicio.evaluar_avisos_dashboard(pid2)[
            "episodios_abiertos"] == []
    finally:
        repo.cerrar()


def test_p22_ausencia_sigue_actualiza_y_volver_resuelve(tmp_path):
    servicio, reloj, repo = _entorno(
        tmp_path, datetime(2026, 5, 10, 10, 0, tzinfo=UTC))
    try:
        pid, fuente_id, salida_id = _proyecto(servicio, CSV_S14)
        servicio.crear_regla_aviso(pid, _regla_ausencia(salida_id))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        # Un mes más sin actividad: mismo episodio, racha nueva.
        reloj["ahora"] = datetime(2026, 6, 10, 10, 0, tzinfo=UTC)
        servicio.evaluar_avisos_dashboard(pid)
        episodios = servicio.listar_episodios_aviso(pid)
        ausencias = [e for e in episodios if e["tipo"] == "ausencia"
                     and e["detalle"]["ausencia"][
                         "ultima_actividad_valor"] == 1500]
        assert len(ausencias) == 1
        assert ausencias[0]["id"] == episodio["id"]
        assert ausencias[0]["detalle"]["ausencia"][
            "periodos_sin_actividad"] == 3
        # Vuelve la actividad en mayo: se resuelve con esa fecha.
        csv_vuelta = CSV_S14 + (
            b"2026-05-10,Importante Secreto,imp@ejemplo.es,1600\n"
            b"2026-05-10,Constante Secreto,con@ejemplo.es,2000\n")
        _recargar_y_ejecutar(servicio, pid, fuente_id, csv_vuelta)
        episodios = servicio.listar_episodios_aviso(pid)
        vuelto = next(e for e in episodios if e["id"] == episodio["id"])
        assert vuelto["estado"] == "resuelto"
        assert "volvió a tener actividad" in vuelto["declaracion"]
    finally:
        repo.cerrar()


def test_p23_p24_ausencia_en_curso_nunca_consta_y_datos_viejos(tmp_path):
    servicio, reloj, repo = _entorno(
        tmp_path, datetime(2026, 4, 15, 10, 0, tzinfo=UTC))
    try:
        # Abril en curso: solo marzo cerrado de ausencia, no salta.
        pid, _f, salida_id = _proyecto(servicio, CSV_S14)
        creada = servicio.crear_regla_aviso(pid, _regla_ausencia(salida_id))
        assert creada["ultima_comprobacion"]["resultado"] == "no_pasa"
        assert servicio.listar_episodios_aviso(pid) == []
        # Entidad concreta que nunca consta: no comprobable.
        reloj["ahora"] = datetime(2026, 5, 10, 10, 0, tzinfo=UTC)
        concreta = servicio.crear_regla_aviso(pid, _regla_ausencia(
            salida_id, entidad_valor="Nunca Constó",
            umbral_importancia=None))
        assert concreta["ultima_comprobacion"]["resultado"] == (
            "no_evaluable")
        assert "no consta" in concreta["ultima_comprobacion"]["motivo"]

        # Datos viejos: no se declara ausente a nadie; fuente sí.
        pid2, _f2, salida2 = _proyecto(
            servicio, CSV_S14, nombre="AusenciaVieja")
        servicio.guardar_cadencia_fuente(pid2, salida2, "ventas.csv", 1)
        reloj["ahora"] = datetime(2026, 5, 25, 10, 0, tzinfo=UTC)
        creada2 = servicio.crear_regla_aviso(pid2, _regla_ausencia(salida2))
        assert creada2["ultima_comprobacion"]["resultado"] == "no_evaluable"
        episodios = servicio.listar_episodios_aviso(pid2)
        assert [e["tipo"] for e in episodios] == ["fuente"]
    finally:
        repo.cerrar()


def test_api_episodios_evaluar_y_version_migracion_0018(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        assert __version__ == "0.11.263"
        assert 'version = "0.11.263"' in (
            RAIZ / "pyproject.toml").read_text(encoding="utf-8")
        assert "dashboard.js?v=0.11.263" in HTML
        pid, _f, salida_id = _proyecto(servicio, _csv_dias(S1[:5]))
        servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, persistencia=3))
        cliente = TestClient(crear_app(servicio))
        base = f"/api/proyectos/{pid}/dashboard/avisos"
        episodios = cliente.get(f"{base}/episodios")
        assert episodios.status_code == 200
        assert len(episodios.json()) == 1
        assert episodios.json()[0]["desde_cuando"] == "09/12/2026"
        evaluacion = cliente.post(f"{base}/evaluar")
        assert evaluacion.status_code == 200
        assert len(evaluacion.json()["episodios_abiertos"]) == 1
        assert len(cliente.get(f"{base}/episodios").json()) == 1
        # Migración 0018: bajar a 0017 retira episodios y
        # comprobaciones sin tocar reglas; subir los recrea.
        from alembic import command
        from sqlalchemy import inspect

        from etlmaster.persistencia import _configuracion_alembic
        motor = servicio.repo.motor
        tablas = inspect(motor).get_table_names()
        assert "dashboard_episodios_aviso" in tablas
        assert "dashboard_comprobaciones_aviso" in tablas
        configuracion = _configuracion_alembic()
        with motor.begin() as conexion:
            configuracion.attributes["connection"] = conexion
            command.downgrade(configuracion, "0017")
        tablas = inspect(motor).get_table_names()
        assert "dashboard_episodios_aviso" not in tablas
        assert "dashboard_reglas_aviso" in tablas
        with motor.begin() as conexion:
            configuracion.attributes["connection"] = conexion
            command.upgrade(configuracion, "head")
        assert "dashboard_episodios_aviso" in inspect(
            motor).get_table_names()
    finally:
        repo.cerrar()


def test_vecinos_mayor_variacion_cifra_y_urgente(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        # Mayor con histéresis: sube de 100 abre a 101, 99 sigue
        # abierto (resuelve a 98 o menos), 98 resuelve.
        pid, fuente_id, salida_id = _proyecto(
            servicio, _csv_dias([("2026-12-11", 101)]))
        regla = _regla_media(salida_id, umbral=100, comparador="mayor")
        regla["urgencia"] = "urgente"
        servicio.crear_regla_aviso(pid, regla)
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["nivel"] == "rojo"
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(
            [("2026-12-11", 101), ("2026-12-12", 99)]))
        assert servicio.listar_episodios_aviso(pid)[0]["estado"] == "abierto"
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(
            [("2026-12-11", 101), ("2026-12-12", 99),
             ("2026-12-13", 98)]))
        assert servicio.listar_episodios_aviso(pid)[0]["estado"] == "resuelto"

        # Variación en cifra con persistencia 2: dos bajadas
        # cerradas de más de 1.000 € seguidas.
        reloj["ahora"] = datetime(2026, 5, 10, 10, 0, tzinfo=UTC)
        pid2, _f2, salida2 = _proyecto(servicio, _csv_dias([
            ("2026-02-01", 10000), ("2026-03-01", 8000),
            ("2026-04-01", 6000)]), nombre="VariacionCifra")
        regla2 = _regla_media(salida2, granularidad="mes")
        regla2["receta"] = {"rol": "indicador_medida", "medida": "importe",
                            "agregacion": "suma", "formato": "moneda"}
        regla2["condicion"] = {
            "tipo": "variacion", "comparador": "menor", "umbral": 1000,
            "unidad": "cifra", "persistencia": 2}
        creada2 = servicio.crear_regla_aviso(pid2, regla2)
        assert creada2["ultima_comprobacion"]["resultado"] == "pasa"
        episodio2 = servicio.listar_episodios_aviso(pid2)[0]
        assert episodio2["detalle"]["variacion"] == -2000
        assert episodio2["desde_cuando"] == "mar 2026"
    finally:
        repo.cerrar()


def test_vecinos_recorte_personal_y_previa_sin_episodio(tmp_path):
    servicio, reloj, repo = _entorno(
        tmp_path, datetime(2026, 5, 10, 10, 0, tzinfo=UTC))
    try:
        pid, _f, salida_id = _proyecto(servicio, CSV_S14)
        regla = {
            "salida_id": salida_id, "titulo_cifra": "ventas",
            "receta": {"rol": "indicador_medida", "medida": "importe",
                       "agregacion": "suma", "formato": "moneda"},
            "recorte": {"filtros": [{
                "columna": "cliente_nombre",
                "valores": ["Importante Secreto"]}]},
            "ventana": {"granularidad": "mes"},
            "condicion": {"tipo": "umbral", "comparador": "menor",
                          "umbral": 2000, "persistencia": 1},
        }
        # La vista previa no crea episodio ni comprobación.
        previa = servicio.vista_previa_regla_aviso(pid, regla)
        assert previa["saltaria"] is True
        assert servicio.listar_episodios_aviso(pid) == []
        creada = servicio.crear_regla_aviso(pid, regla)
        episodios = servicio.listar_episodios_aviso(pid)
        assert len(episodios) == 1
        texto = json.dumps(
            {"creada": creada, "episodios": episodios}, ensure_ascii=False)
        for secreto in SECRETOS:
            assert secreto not in texto
        assert "(dato personal oculto)" in episodios[0]["frase"]
        # En la tabla de episodios tampoco viaja el valor exacto.
        filas = servicio.repo.listar_episodios_aviso_dashboard(pid)
        assert "Importante Secreto" not in json.dumps(
            filas, ensure_ascii=False, default=str)
    finally:
        repo.cerrar()


def test_correccion_p5_declaracion_histeresis_no_reinicia_desde(tmp_path):
    servicio, reloj, repo = _entorno(
        tmp_path, datetime(2027, 3, 6, 10, 0, tzinfo=UTC))
    try:
        # Cuentas QA: 39, 37 y 39 bajo 40 tres días seguidos abre
        # desde el 03/03; 38 sigue y 40,5 entra en histéresis
        # (resuelve a 40,8 o más) sin reiniciar el «desde cuándo»
        # ni en el campo ni en la declaración que verá el centro.
        pares = [("2027-03-03", 39), ("2027-03-04", 37),
                 ("2027-03-05", 39), ("2027-03-06", 38),
                 ("2027-03-07", 40.5), ("2027-03-08", 39)]
        pid, fuente_id, salida_id = _proyecto(
            servicio, _csv_dias(pares[:3]))
        servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, umbral=40, persistencia=3))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["desde_cuando"] == "03/03/2027"
        for corte in (4, 5, 6):
            reloj["ahora"] = datetime(
                2027, 3, 5 + corte, 10, 0, tzinfo=UTC)
            _recargar_y_ejecutar(
                servicio, pid, fuente_id, _csv_dias(pares[:corte]))
            episodio = servicio.listar_episodios_aviso(pid)[0]
            assert episodio["estado"] == "abierto"
            assert episodio["desde_cuando"] == "03/03/2027"
            assert "desde 03/03/2027" in episodio["declaracion"]
            assert "desde 07/03/2027" not in episodio["declaracion"]
            assert "desde 08/03/2027" not in episodio["declaracion"]
        evaluacion = servicio.evaluar_avisos_dashboard(pid)
        comprobacion = evaluacion["comprobaciones"][0]
        assert comprobacion["detalle"]["desde_cuando"] == "03/03/2027"
        assert "desde 03/03/2027" in comprobacion["motivo"]

        # Vecino mayor: sube de 100 abre el 01/03 y 99 en
        # histéresis declara desde el 01/03, no desde el 02/03.
        reloj["ahora"] = datetime(2027, 3, 3, 10, 0, tzinfo=UTC)
        pid2, fuente2, salida2 = _proyecto(
            servicio, _csv_dias([("2027-03-01", 101)]), nombre="Mayor")
        servicio.crear_regla_aviso(
            pid2, _regla_media(salida2, umbral=100, comparador="mayor"))
        _recargar_y_ejecutar(servicio, pid2, fuente2, _csv_dias(
            [("2027-03-01", 101), ("2027-03-02", 99)]))
        episodio2 = servicio.listar_episodios_aviso(pid2)[0]
        assert episodio2["desde_cuando"] == "01/03/2027"
        assert "desde 01/03/2027" in episodio2["declaracion"]
        assert "desde 02/03/2027" not in episodio2["declaracion"]

        # Vecino variación en histéresis: −25 % en marzo abre desde
        # marzo; abril −19,7 % ya no pasa del 20 % pero no sale
        # por el margen (19,6 %) y declara desde marzo.
        reloj["ahora"] = datetime(2026, 4, 10, 10, 0, tzinfo=UTC)
        pid3, fuente3, salida3 = _proyecto(servicio, _csv_dias(
            [("2026-02-01", 10000), ("2026-03-01", 7500)]),
            nombre="VariacionHisteresis")
        regla3 = _regla_media(salida3, granularidad="mes")
        regla3["receta"] = {"rol": "indicador_medida",
                            "medida": "importe", "agregacion": "suma",
                            "formato": "moneda"}
        regla3["condicion"] = {"tipo": "variacion",
                               "comparador": "menor", "umbral": 20,
                               "unidad": "porcentaje"}
        servicio.crear_regla_aviso(pid3, regla3)
        reloj["ahora"] = datetime(2026, 5, 10, 10, 0, tzinfo=UTC)
        _recargar_y_ejecutar(servicio, pid3, fuente3, _csv_dias(
            [("2026-02-01", 10000), ("2026-03-01", 7500),
             ("2026-04-01", 6022.5)]))
        episodio3 = servicio.listar_episodios_aviso(pid3)[0]
        assert episodio3["estado"] == "abierto"
        assert episodio3["desde_cuando"] == "mar 2026"
        assert "desde mar 2026" in episodio3["declaracion"]
        assert "desde abr 2026" not in episodio3["declaracion"]
    finally:
        repo.cerrar()


def test_correccion_p11_sin_cadencia_no_dice_datos_al_dia(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        # Sin cadencia y datos de hace 30 días: no se inventa
        # «tarde» y la cifra se evalúa, pero declaración, motivo
        # y frescura dicen en llano que no se puede saber.
        pid, _f, salida_id = _proyecto(servicio, _csv_dias(S1))
        reloj["ahora"] = AHORA + timedelta(days=30)
        creada = servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, umbral=34))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["tipo"] == "cifra"
        for texto in (episodio["declaracion"],
                      episodio["detalle"]["frescura"],
                      creada["ultima_comprobacion"]["motivo"],
                      creada["ultima_comprobacion"]["detalle"][
                          "frescura"]):
            assert "no se puede saber si va tarde" in texto
            assert "Sin cadencia declarada" in texto
            assert "ventas.csv" in texto
            assert "Datos al día" not in texto
        # Vecino no pasa: el motivo tampoco dice «al día».
        no_pasa = servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, umbral=10))
        assert no_pasa["ultima_comprobacion"]["resultado"] == "no_pasa"
        assert "no se puede saber si va tarde" in no_pasa[
            "ultima_comprobacion"]["motivo"]
        assert "Datos al día" not in no_pasa[
            "ultima_comprobacion"]["motivo"]
        # Vecina previa G1: declaración principal y frescura.
        previa = servicio.vista_previa_regla_aviso(
            pid, _regla_media(salida_id, umbral=34))
        assert "no se puede saber si va tarde" in previa["declaracion"]
        assert "no se puede saber si va tarde" in previa[
            "frescura"]["declaracion"]
        assert "Datos al día" not in previa["frescura"]["declaracion"]
        assert previa["frescura"]["fuentes_sin_cadencia"] == [
            "ventas.csv"]

        # Vecina ausencia sin cadencia: mismo decir en llano.
        reloj["ahora"] = datetime(2026, 5, 10, 10, 0, tzinfo=UTC)
        pid2, _f2, salida2 = _proyecto(
            servicio, CSV_S14, nombre="AusenciaSinCadencia")
        reloj["ahora"] = datetime(2026, 6, 9, 10, 0, tzinfo=UTC)
        creada2 = servicio.crear_regla_aviso(
            pid2, _regla_ausencia(salida2))
        episodio2 = servicio.listar_episodios_aviso(pid2)[0]
        assert episodio2["tipo"] == "ausencia"
        for texto in (episodio2["declaracion"],
                      episodio2["detalle"]["frescura"],
                      creada2["ultima_comprobacion"]["motivo"]):
            assert "no se puede saber si va tarde" in texto
            assert "Datos al día" not in texto
    finally:
        repo.cerrar()


def test_correccion_p18_nace_lejos_sin_marca_de_reaviso(tmp_path):
    servicio, reloj, repo = _entorno(tmp_path)
    try:
        # Nace a 30 frente a umbral 40 (25 % lejos): primer aviso,
        # sin marca ni motivo de reaviso porque nadie lo ha visto.
        pid, fuente_id, salida_id = _proyecto(
            servicio, _csv_dias([("2026-12-11", 30)]))
        servicio.crear_regla_aviso(
            pid, _regla_media(salida_id, umbral=40))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["empeorado_para_reavisar"] is False
        assert episodio["motivo_reaviso"] is None
        assert "primer aviso, no un reaviso" in episodio["declaracion"]
        # Seguir lejos (29) sin visto entre medias tampoco marca.
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(
            [("2026-12-11", 30), ("2026-12-12", 29)]))
        servicio.evaluar_avisos_dashboard(pid)
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["empeorado_para_reavisar"] is False
        assert episodio["motivo_reaviso"] is None
        # Mejora a 39,5 (fuera de la zona lejos, sigue abierto) y
        # vuelve a lejos a 35 (bajo 36): ahora sí marca.
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(
            [("2026-12-11", 30), ("2026-12-12", 29),
             ("2026-12-13", 39.5)]))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["estado"] == "abierto"
        assert episodio["empeorado_para_reavisar"] is False
        _recargar_y_ejecutar(servicio, pid, fuente_id, _csv_dias(
            [("2026-12-11", 30), ("2026-12-12", 29),
             ("2026-12-13", 39.5), ("2026-12-14", 35)]))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["empeorado_para_reavisar"] is True
        assert "10 %" in episodio["motivo_reaviso"]

        # Vecina variación que nace en −25 % frente a 20 %.
        reloj["ahora"] = datetime(2026, 4, 10, 10, 0, tzinfo=UTC)
        pid2, _f2, salida2 = _proyecto(servicio, _csv_dias(
            [("2026-02-01", 10000), ("2026-03-01", 7500)]),
            nombre="VariacionLejos")
        regla2 = _regla_media(salida2, granularidad="mes")
        regla2["receta"] = {"rol": "indicador_medida",
                            "medida": "importe", "agregacion": "suma",
                            "formato": "moneda"}
        regla2["condicion"] = {"tipo": "variacion",
                               "comparador": "menor", "umbral": 20,
                               "unidad": "porcentaje"}
        servicio.crear_regla_aviso(pid2, regla2)
        servicio.evaluar_avisos_dashboard(pid2)
        episodio2 = servicio.listar_episodios_aviso(pid2)[0]
        assert episodio2["empeorado_para_reavisar"] is False
        assert episodio2["motivo_reaviso"] is None
        assert "primer aviso, no un reaviso" in episodio2["declaracion"]
    finally:
        repo.cerrar()


def test_correccion_p18_ausencia_nace_con_racha_larga_sin_marca(tmp_path):
    servicio, reloj, repo = _entorno(
        tmp_path, datetime(2026, 6, 10, 10, 0, tzinfo=UTC))
    try:
        # Nace ya con 3 periodos cerrados sin actividad frente a
        # 2 pedidos: primer aviso, sin marca; seguir a 4 tampoco.
        pid, _f, salida_id = _proyecto(servicio, CSV_S14)
        servicio.crear_regla_aviso(pid, _regla_ausencia(salida_id))
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["detalle"]["ausencia"][
            "periodos_sin_actividad"] == 3
        assert episodio["empeorado_para_reavisar"] is False
        assert episodio["motivo_reaviso"] is None
        assert "primer aviso, no un reaviso" in episodio["declaracion"]
        reloj["ahora"] = datetime(2026, 7, 10, 10, 0, tzinfo=UTC)
        servicio.evaluar_avisos_dashboard(pid)
        episodio = servicio.listar_episodios_aviso(pid)[0]
        assert episodio["detalle"]["ausencia"][
            "periodos_sin_actividad"] == 4
        assert episodio["empeorado_para_reavisar"] is False

        # Vecina que nace justa (2 de 2) y sigue a 3: sí marca.
        reloj["ahora"] = datetime(2026, 5, 10, 10, 0, tzinfo=UTC)
        pid2, _f2, salida2 = _proyecto(
            servicio, CSV_S14, nombre="AusenciaJusta")
        servicio.crear_regla_aviso(pid2, _regla_ausencia(salida2))
        episodio2 = servicio.listar_episodios_aviso(pid2)[0]
        assert episodio2["empeorado_para_reavisar"] is False
        reloj["ahora"] = datetime(2026, 6, 10, 10, 0, tzinfo=UTC)
        servicio.evaluar_avisos_dashboard(pid2)
        episodio2 = servicio.listar_episodios_aviso(pid2)[0]
        assert episodio2["detalle"]["ausencia"][
            "periodos_sin_actividad"] == 3
        assert episodio2["empeorado_para_reavisar"] is True
        assert "Sigue ausente" in episodio2["motivo_reaviso"]
    finally:
        repo.cerrar()
