"""F5 Grupo 1: foto de exportación, la verdad congelada (matriz 18).

D1/D2/D7 recomendadas de la matriz: todo panel visible (arranque
con recorte único, manual/banco con procedencia por pieza),
personales por nombres conocidos declarados ocultos por defecto e
incluir solo confirmando expresamente, datos viejos exportar
confirmando con aviso impreso. Sin formato aún (G2-G5), sin
ventana (G2), sin registro (G6), sin tocar Programar.
Cuentas a mano: marzo Sevilla web = 10; marzo Sevilla = 10+20 = 30;
marzo entero = 10+20+30 = 60; febrero = 5.
"""
import json
import time
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_exportacion import (
    es_columna_personal,
    ocultar_valores_personales,
)
from etlmaster.dominio import Columna, Fuente
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
API = (RAIZ / "src/etlmaster/api.py").read_text(encoding="utf-8")
AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)

CSV = (
    b"fecha,canal,provincia,cliente_nombre,cliente_email,dni,importe\n"
    b"2026-01-05,web,Sevilla,Persona Secreta0,secreta0@ejemplo.es,"
    b"11111110A,3\n"
    b"2026-02-10,web,Sevilla,Persona Secreta1,secreta1@ejemplo.es,"
    b"11111111B,5\n"
    b"2026-03-05,web,Sevilla,Persona Secreta2,secreta2@ejemplo.es,"
    b"11111112C,10\n"
    b"2026-03-12,tienda,Sevilla,Persona Secreta3,secreta3@ejemplo.es,"
    b"11111113D,20\n"
    b"2026-03-20,web,Malaga,Persona Secreta4,secreta4@ejemplo.es,"
    b"11111114E,30\n"
    b"2026-04-15,web,Sevilla,Persona Secreta5,secreta5@ejemplo.es,"
    b"11111115F,7\n"
    b"2026-05-15,web,Sevilla,Persona Secreta6,secreta6@ejemplo.es,"
    b"11111116G,7\n"
    b"2026-06-15,web,Sevilla,Persona Secreta7,secreta7@ejemplo.es,"
    b"11111117H,7\n"
)
SECRETOS_PERSONALES = (
    "Persona Secreta", "secreta2@ejemplo.es", "11111112C")


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f5g1.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _proyecto(servicio, csv=CSV, ejecutar=True, nombre="Tienda"):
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
    if ejecutar:
        servicio.ejecutar_transformacion(pid)
    salida_id = servicio.repo.listar_salidas(pid)[0].id
    return pid, fuente["fuente_id"], salida_id


def _definicion_marzo(panel, provincia=True, cruce=True):
    """Estado vivo sin guardar: marzo + Sevilla + cruce canal=web."""
    definicion = deepcopy(panel["definicion"])
    for filtro in definicion["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_periodo":
            filtro["datos"]["seleccion"] = "2026-03"
        if provincia and receta.get("rol") == "filtro_categoria":
            filtro["datos"]["seleccion"] = ["Sevilla"]
    definicion.setdefault("arranque", {})["interaccion"] = {
        "cruce": ({"columna": "canal", "valor": "web",
                   "pieza_id": "arranque-desglose"} if cruce else None),
        "comparacion": None,
    }
    return definicion


def _cifra(foto, pieza_id="arranque-medida"):
    pieza = next(p for p in foto["piezas"] if p["id"] == pieza_id)
    return pieza["cifra"]["valor"]


def test_p1_p2_p10_cifras_pantalla_recorte_y_detalle(entorno):
    servicio, _reloj = entorno
    pid, _fuente, _salida = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    # Pantalla: recalcular con el mismo estado vivo da 10.
    pantalla = servicio.recalcular_interaccion_dashboard(
        pid, deepcopy(definicion), ["arranque-medida"])
    assert pantalla["piezas"][0]["datos"]["valor"] == 10
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion)
    assert _cifra(foto) == 10
    assert foto["contexto"]["recorte_declarado"] == [
        "Periodo: marzo de 2026", "Provincia: Sevilla",
        "Cruce puesto: canal = web",
        "En este archivo el cruce «canal = web» filtra también "
        "la pieza de la que nace: sale solo con ese valor, sin "
        "los demás."]
    assert foto["detalle"]["total_filas"] == 1
    assert foto["detalle"]["mostradas"] == 1
    assert foto["detalle"]["suma_medida"] == 10
    assert "1 de 1 filas" in foto["detalle"]["declaracion"]
    # Rango y comparación también se declaran enteros.
    definicion2 = _definicion_marzo(panel, cruce=False)
    for filtro in definicion2["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_rango":
            filtro["datos"]["seleccion"] = {"desde": 15, "hasta": 25}
    definicion2["arranque"]["interaccion"]["comparacion"] = {
        "modo": "categoria", "columna": "canal", "valor": "tienda"}
    foto2 = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion2)
    recorte2 = foto2["contexto"]["recorte_declarado"]
    assert any("de 15 a 25" in linea for linea in recorte2)
    assert any("contra otra categoría, canal = tienda" in linea
               for linea in recorte2)
    # Sin nada puesto se declara que no hay recorte.
    foto3 = servicio.componer_foto_exportacion(pid, panel["id"])
    assert any("Sin filtro" in linea
               for linea in foto3["contexto"]["recorte_declarado"])


def test_p2_cruce_el_resto_declarado(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel, provincia=False)
    definicion["arranque"]["interaccion"]["cruce"] = {
        "columna": "canal", "valor": "web", "excluir": True,
        "pieza_id": "arranque-desglose"}
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion)
    # Marzo sin web = tienda 20.
    assert _cifra(foto) == 20
    assert "Cruce puesto: canal = web (el resto)" in \
        foto["contexto"]["recorte_declarado"]


def test_p3_p4_cambiar_vista_cambia_foto_y_foto_no_se_mueve(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    con_cruce = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    otra_vez = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    sin_cruce = servicio.componer_foto_exportacion(
        pid, panel["id"],
        definicion=_definicion_marzo(panel, cruce=False))
    assert _cifra(con_cruce) == 10
    assert _cifra(sin_cruce) == 30
    # Misma vista, misma foto salvo la fecha de exportación.
    a, b = deepcopy(con_cruce), deepcopy(otra_vez)
    a.pop("exportada_en"); b.pop("exportada_en")
    a.pop("exportada_texto"); b.pop("exportada_texto")
    assert a == b
    # Recargar y reejecutar después no mueve la foto ya compuesta;
    # una nueva sí cuenta la verdad nueva (marzo Sevilla web 10->90).
    corregido = CSV.replace(b"11111112C,10", b"11111112C,90")
    servicio.recargar_fuente(pid, fuente_id, "ventas.csv", corregido)
    servicio.ejecutar_transformacion(pid)
    assert _cifra(con_cruce) == 10
    nueva = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    assert _cifra(nueva) == 90


def test_p5_fecha_exportacion_y_frescura_f4(entorno):
    servicio, reloj = entorno
    reloj["ahora"] = AHORA - timedelta(days=10)
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    reloj["ahora"] = AHORA
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    assert foto["exportada_en"] == AHORA.isoformat()
    assert "18/12/2026" in foto["exportada_texto"]
    assert "hora de Madrid" in foto["exportada_texto"]
    salida = foto["salidas"][0]
    # Llegada y ejecución de hace 10 días, exportación de hoy:
    # tres fechas separadas, ninguna se disfraza de otra.
    assert salida["llegada_en"] == (AHORA - timedelta(days=10)).isoformat()
    assert salida["ejecutado_en"] == \
        (AHORA - timedelta(days=10)).isoformat()
    assert foto["exportada_en"] != salida["llegada_en"]
    assert salida["fuentes"][0]["nombre"] == "ventas.csv"
    assert salida["fuentes"][0]["llegada_en"] == salida["llegada_en"]
    assert "actualizado ahora" not in json.dumps(
        foto, ensure_ascii=False).casefold()


def test_p6_cambios_sin_ejecutar_confirmando(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    with pytest.raises(ValueError, match="cambios sin ejecutar"):
        servicio.componer_foto_exportacion(
            pid, panel["id"], definicion=_definicion_marzo(panel))
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel),
        confirmar_datos_viejos=True)
    assert foto["datos_viejos_confirmados"] is True
    assert any("cambios sin ejecutar" in aviso
               for aviso in foto["avisos_datos"])
    # Lo congelado es la ejecución anterior: 10, no 90.
    assert _cifra(foto) == 10


def test_p6_fuente_tarde_confirmando(entorno):
    servicio, reloj = entorno
    reloj["ahora"] = AHORA - timedelta(days=10)
    pid, _f, salida_id = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.guardar_cadencia_fuente(pid, salida_id, "ventas.csv", 7)
    reloj["ahora"] = AHORA
    with pytest.raises(ValueError, match="llega tarde"):
        servicio.componer_foto_exportacion(
            pid, panel["id"], definicion=_definicion_marzo(panel))
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel),
        confirmar_datos_viejos=True)
    assert any("llega tarde" in aviso for aviso in foto["avisos_datos"])
    assert foto["salidas"][0]["fuentes"][0]["tarde"] is True


def test_p7_sin_ejecutar_se_dice_no_se_inventa(entorno):
    servicio, _reloj = entorno
    pid, _f, salida_id = _proyecto(servicio, ejecutar=False)
    panel = servicio.crear_panel_dashboard(
        pid, nombre="Sin ejecutar", definicion={
            "piezas": [{
                "id": "p1", "tipo": "indicador", "titulo": "Importe",
                "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 2},
                "datos": {},
                "opciones": {"arranque": {
                    "rol": "indicador_medida", "salida_id": salida_id,
                    "medida": "importe"}},
            }],
            "filtros": [],
            "arranque": {"salida_id": salida_id},
        })
    with pytest.raises(ValueError, match="sin ejecutar"):
        servicio.componer_foto_exportacion(pid, panel["id"])
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], confirmar_datos_viejos=True)
    assert foto["salidas"][0]["estado_codigo"] == "sin_ejecutar"
    assert foto["piezas"][0]["aviso_en_su_hueco"]
    assert foto["piezas"][0]["cifra"] is None
    assert foto["detalle"]["total_filas"] is None
    assert "Sin detalle que congelar" in foto["detalle"]["declaracion"]


def test_p8_p9_personales_ocultos_e_incluir_explicito(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    texto = json.dumps(foto, ensure_ascii=False)
    for secreto in SECRETOS_PERSONALES:
        assert secreto not in texto
    assert foto["personales"]["ocultadas"] == [
        "cliente_nombre", "cliente_email", "dni"]
    assert foto["personales"]["incluidas"] == []
    columnas_detalle = [c["nombre"] for c in foto["detalle"]["columnas"]]
    assert not set(columnas_detalle) & {
        "cliente_nombre", "cliente_email", "dni"}
    # Incluir solo pidiéndolo expresamente, y queda declarado.
    incluida = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel),
        incluir_personales=True)
    texto_incluida = json.dumps(incluida, ensure_ascii=False)
    assert "secreta2@ejemplo.es" in texto_incluida
    assert incluida["personales"]["incluidas"] == [
        "cliente_nombre", "cliente_email", "dni"]
    assert "incluidas porque se pidió expresamente" in \
        incluida["personales"]["declaracion"]


def test_p8_deteccion_nombres_conocidos_declarada():
    for nombre in ("cliente_nombre", "nombre_cliente", "cliente_email",
                   "email", "dni", "telefono_movil", "iban",
                   "fecha_nacimiento", "direccion", "apellidos"):
        assert es_columna_personal(nombre), nombre
    for nombre in ("importe", "canal", "provincia", "nombre_producto",
                   "fecha", "unidades"):
        assert not es_columna_personal(nombre), nombre


def test_p10_detalle_total_mayor_que_muestra(entorno):
    servicio, _reloj = entorno
    filas = [b"fecha,canal,importe"]
    for indice in range(300):
        filas.append(f"2026-03-{(indice % 28) + 1:02d},web,2".encode())
    for mes in ("01", "02", "04", "05", "06"):
        filas.append(f"2026-{mes}-15,web,2".encode())
    pid, _f, _s = _proyecto(servicio, b"\n".join(filas) + b"\n")
    panel = servicio.crear_panel_arranque(pid)
    definicion = deepcopy(panel["definicion"])
    for filtro in definicion["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_periodo":
            filtro["datos"]["seleccion"] = "2026-03"
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion)
    # Marzo: 300 filas de 2 = 600; la muestra es 100 y se declara.
    assert _cifra(foto) == 600
    assert foto["detalle"]["total_filas"] == 300
    assert foto["detalle"]["mostradas"] == 100
    assert len(foto["detalle"]["filas"]) == 100
    assert foto["detalle"]["suma_medida"] == 600
    assert "100 de 300 filas" in foto["detalle"]["declaracion"]
    assert "muestra declarada: no es el todo" in \
        foto["detalle"]["declaracion"]


def test_p11_p12_todas_las_piezas_y_rota_en_su_hueco(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    definicion["piezas"].append({
        "id": "rota", "tipo": "indicador", "titulo": "Pieza rota",
        "posicion": {"x": 0, "y": 9, "ancho": 4, "alto": 2},
        "datos": {},
        "opciones": {"arranque": {
            "rol": "indicador_medida",
            "salida_id": "salida-que-ya-no-esta",
            "medida": "importe"}},
    })
    definicion["piezas"].append({
        "id": "nota", "tipo": "texto", "titulo": "Nota",
        "posicion": {"x": 4, "y": 9, "ancho": 4, "alto": 2},
        "datos": {"texto": "Revisar en marzo."}, "opciones": {},
    })
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion,
        confirmar_datos_viejos=True)
    assert [p["id"] for p in foto["piezas"]] == \
        [p["id"] for p in definicion["piezas"]]
    assert all(p["titulo"] for p in foto["piezas"])
    rota = next(p for p in foto["piezas"] if p["id"] == "rota")
    assert rota["aviso_en_su_hueco"]
    assert rota["cifra"] is None
    nota = next(p for p in foto["piezas"] if p["id"] == "nota")
    assert nota["datos"]["texto"] == "Revisar en marzo."
    # El resto se compone igual: marzo Sevilla web = 10.
    assert _cifra(foto) == 10


def test_p13_comparacion_contra_foto_f4_entera(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    guardado = servicio.guardar_panel_dashboard(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    historica = servicio.guardar_foto_panel(pid, panel["id"])
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    servicio.ejecutar_transformacion(pid)
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(guardado),
        foto_comparada_id=historica["id"])
    comparacion = foto["comparacion_foto"]
    fila = next(f for f in comparacion["filas"]
                if f["pieza_id"] == "arranque-medida")
    assert fila["hoy"]["cifra"]["valor"] == 90
    assert fila["foto"]["cifra"]["valor"] == 10
    assert fila["diferencia"] == {"valor": 80.0, "texto": "+80 €"}
    assert comparacion["foto_periodo"] == "marzo de 2026"
    assert comparacion["recorte_foto"]
    assert comparacion["recorte_vivo"]
    assert comparacion["recorte_distinto"] is False
    # Con otro recorte vivo no se resta como si fuera el mismo.
    otra = servicio.componer_foto_exportacion(
        pid, panel["id"],
        definicion=_definicion_marzo(guardado, cruce=False),
        foto_comparada_id=historica["id"])
    fila2 = next(f for f in otra["comparacion_foto"]["filas"]
                 if f["pieza_id"] == "arranque-medida")
    assert otra["comparacion_foto"]["recorte_distinto"] is True
    assert fila2["diferencia"] is None
    assert "no son del mismo recorte" in fila2["declaracion"]


def test_p14_p17_sin_secretos_ni_enlaces(entorno):
    servicio, _reloj = entorno
    pid, _f, salida_id = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    definicion["piezas"].append({
        "id": "nota", "tipo": "texto", "titulo": "Nota con enlace",
        "posicion": {"x": 0, "y": 9, "ancho": 4, "alto": 2},
        "datos": {"texto": "Ver https://secreto.example/x y "
                           "/home/angel/secreto.txt"},
        "opciones": {},
    })
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion)
    texto = json.dumps(foto, ensure_ascii=False)
    # Corrección QA final2 0.11.157 P11 (matriz G6): la URL del
    # contenido que se veía es dato inerte y viaja como texto,
    # nunca como enlace; la ruta del equipo se sigue omitiendo y
    # la procedencia no gana URLs (ver test G6 corrección 3).
    assert "https://secreto.example/x" in texto
    assert "enlace omitido" not in texto
    assert "/home/angel" not in texto
    assert "ruta del equipo omitida" in texto
    assert salida_id not in texto
    assert "salida_id" not in texto
    assert "detalle\"" not in json.dumps(foto["salidas"])
    assert foto["salidas"][0]["procedencia"]
    assert all(p["procedencia"] for p in foto["piezas"])


def test_p15_sin_foto_ajena_y_panel_manual(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    pid2, _f2, _s2 = _proyecto(
        servicio, CSV.replace(b"11111112C,10", b"11111112C,40"),
        nombre="Otra tienda")
    panel2 = servicio.crear_panel_arranque(pid2)
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    foto2 = servicio.componer_foto_exportacion(
        pid2, panel2["id"], definicion=_definicion_marzo(panel2))
    assert foto["proyecto"]["nombre"] == "Tienda"
    assert foto2["proyecto"]["nombre"] == "Otra tienda"
    assert _cifra(foto) == 10 and _cifra(foto2) == 40
    # Foto histórica de otro panel: rechazo en llano.
    historica = servicio.guardar_foto_panel(pid, panel["id"])
    with pytest.raises(ValueError, match="no existe en este panel"):
        servicio.componer_foto_exportacion(
            pid2, panel2["id"], foto_comparada_id=historica["id"])
    # Panel manual: procedencia por pieza, sin recorte único.
    manual = servicio.crear_panel_dashboard(
        pid, nombre="Manual", definicion={
            "piezas": [{
                "id": "nota", "tipo": "texto", "titulo": "Nota",
                "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 2},
                "datos": {"texto": "Hola."}, "opciones": {},
            }],
            "filtros": [],
        })
    foto_manual = servicio.componer_foto_exportacion(pid, manual["id"])
    assert foto_manual["alcance"]["tipo_panel"] == "manual_banco"
    assert "no hay recorte único" in \
        foto_manual["alcance"]["declaracion"]
    assert foto_manual["piezas"][0]["procedencia"]
    assert foto_manual["detalle"]["total_filas"] is None


def test_p16_panel_grande_responde_y_fallo_en_llano(entorno):
    servicio, _reloj = entorno
    filas = [b"fecha,canal,importe"]
    for indice in range(20000):
        filas.append(
            f"2026-{(indice % 6) + 1:02d}-15,web,1".encode())
    pid, _f, _s = _proyecto(servicio, b"\n".join(filas) + b"\n")
    panel = servicio.crear_panel_arranque(pid)
    inicio = time.time()
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    assert time.time() - inicio < 20
    assert foto["detalle"]["total_filas"] > 0
    # Fallo provocado: panel que no existe, en llano y sin tocar nada.
    with pytest.raises(ValueError, match="no existe"):
        servicio.componer_foto_exportacion(pid, "panel-que-no-esta")
    with pytest.raises(ValueError, match="no tiene piezas"):
        vacio = servicio.crear_panel_dashboard(
            pid, nombre="Vacío", definicion={"piezas": [], "filtros": []})
        servicio.componer_foto_exportacion(pid, vacio["id"])


def test_p18_nada_mas_se_mueve(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    antes = servicio.dashboard(pid)
    definicion = _definicion_marzo(panel)
    copia_definicion = deepcopy(definicion)
    servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion)
    # Ni la definición viva que mandó el cliente se muta.
    assert definicion == copia_definicion
    despues = servicio.dashboard(pid)
    assert antes["paneles"][0]["definicion"] == \
        despues["paneles"][0]["definicion"]
    assert antes["arranque"]["contexto"]["reloj"] == \
        despues["arranque"]["contexto"]["reloj"]


def test_api_foto_exportacion_y_rechazo_d7(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    cliente = TestClient(crear_app(servicio))
    ruta = (f"/api/proyectos/{pid}/dashboard/paneles/"
            f"{panel['id']}/foto-exportacion")
    respuesta = cliente.post(
        ruta, json={"definicion": _definicion_marzo(panel)})
    assert respuesta.status_code == 200
    foto = respuesta.json()
    assert foto["tipo"] == "foto_exportacion_panel"
    assert _cifra(foto) == 10
    # Datos viejos sin confirmar: 422 en llano, sin foto.
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    rechazo = cliente.post(
        ruta, json={"definicion": _definicion_marzo(panel)})
    assert rechazo.status_code == 422
    assert "cambios sin ejecutar" in rechazo.json()["detail"]
    confirmado = cliente.post(ruta, json={
        "definicion": _definicion_marzo(panel),
        "confirmar_datos_viejos": True})
    assert confirmado.status_code == 200
    assert confirmado.json()["datos_viejos_confirmados"] is True
    # Sin cuerpo también compone desde la definición guardada.
    servicio.ejecutar_transformacion(pid)
    assert cliente.post(ruta).status_code == 200


def test_correccion_p6_fecha_aviso_en_madrid_no_iso_utc(entorno):
    # QA 0.11.145 P6: el aviso de fuente tarde (y el de cambios sin
    # ejecutar) llevaba la fecha ISO UTC cruda; debe ir declarada
    # en Europe/Madrid, como el resto de fechas de la foto.
    servicio, reloj = entorno
    reloj["ahora"] = AHORA - timedelta(days=10)
    pid, fuente_id, salida_id = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.guardar_cadencia_fuente(pid, salida_id, "ventas.csv", 7)
    reloj["ahora"] = AHORA
    with pytest.raises(ValueError) as rechazo:
        servicio.componer_foto_exportacion(
            pid, panel["id"], definicion=_definicion_marzo(panel))
    # 08/12 10:00 UTC = 11:00 en Madrid; ni rastro del ISO crudo.
    assert "08/12/2026 a las 11:00 (hora de Madrid)" in str(rechazo.value)
    assert "2026-12-08T10:00" not in str(rechazo.value)
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel),
        confirmar_datos_viejos=True)
    avisos = " ".join(foto["avisos_datos"])
    assert "08/12/2026 a las 11:00 (hora de Madrid)" in avisos
    assert "T10:00" not in avisos and "+00:00" not in avisos
    # Cambios sin ejecutar: la ejecución anterior también en Madrid.
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    foto2 = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel),
        confirmar_datos_viejos=True)
    avisos2 = " ".join(foto2["avisos_datos"])
    assert "cambios sin ejecutar" in avisos2
    assert "08/12/2026 a las 11:00 (hora de Madrid)" in avisos2
    assert "T10:00" not in avisos2 and "+00:00" not in avisos2


def test_correccion_p8_variantes_caja_acentos_ocultas(entorno):
    # QA 0.11.145 P8: el valor personal exacto se tapaba, pero sus
    # variantes de caja/acentos en título y texto se escapaban.
    servicio, _reloj = entorno
    csv = CSV.replace(
        "Persona Secreta2".encode(), "María García".encode())
    pid, _f, _s = _proyecto(servicio, csv)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    definicion["piezas"].append({
        "id": "nota", "tipo": "texto",
        "titulo": "Ventas de MARIA GARCIA",
        "posicion": {"x": 0, "y": 9, "ancho": 4, "alto": 2},
        "datos": {"texto": "maria garcía y María GARCÍA compraron."},
        "opciones": {},
    })
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion)
    texto = json.dumps(foto, ensure_ascii=False)
    for variante in ("María García", "MARIA GARCIA", "maria garcía",
                     "María GARCÍA", "maria garcia"):
        assert variante not in texto, variante
    nota = next(p for p in foto["piezas"] if p["id"] == "nota")
    assert "dato personal oculto" in nota["titulo"]
    assert nota["datos"]["texto"].count("dato personal oculto") == 2
    # Incluir expresamente sigue enseñándolo tal cual.
    incluida = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion,
        incluir_personales=True)
    assert "MARIA GARCIA" in json.dumps(incluida, ensure_ascii=False)


def test_correccion_p10_60000_total_real_y_limite_honesto(entorno):
    # QA 0.11.145 P10: con 60.000 filas (10.000 en el último
    # periodo) la foto declaraba «100 de 10000» sin declarar el
    # acotado ni el total real, contradiciendo la salida (60.000).
    servicio, _reloj = entorno
    filas = [b"fecha,canal,importe"]
    for indice in range(60000):
        filas.append(
            f"2026-{(indice % 6) + 1:02d}-15,web,1".encode())
    pid, _f, _s = _proyecto(servicio, b"\n".join(filas) + b"\n")
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    detalle = foto["detalle"]
    assert detalle["total_filas"] == 10000
    assert detalle["mostradas"] == 100
    assert detalle["acotado"] is True
    assert detalle["total_salida"] == 60000
    assert detalle["filas_fuera_del_recorte"] == 50000
    declaracion = detalle["declaracion"]
    assert "100 de 10.000 filas" in declaracion
    assert "límite de 100" in declaracion
    assert "60.000" in declaracion and "50.000" in declaracion
    assert "10000" not in declaracion
    assert "acotado a 100" in foto["limites"]["declaracion"]


def test_correccion2_p8_cabeceras_naturales_nombre_persona():
    # QA final 0.11.146 P8: «Nombre y Apellidos» y «nombre
    # completo» no se detectaban y sus valores viajaban, pese a
    # que D2 declara nombre/apellidos y equivalentes en llano.
    for nombre in ("Nombre y Apellidos", "nombre completo",
                   "Apellidos y Nombre", "NOMBRE Y APELLIDO",
                   "nombre_y_apellidos", "nombre_completo",
                   "nombres y apellidos", "primer apellido",
                   "segundo apellido",
                   "apellidos completos", "nombre de pila",
                   "Nombre completo del cliente"):
        assert es_columna_personal(nombre), nombre
    # Sin falsos positivos de negocio: el producto/empresa no es
    # una persona aunque lleve «nombre» (ni «completo»).
    for nombre in ("nombre_producto", "producto_nombre",
                   "nombre_comercial", "nombre_empresa",
                   "nombre_tienda", "nombre_completo_producto",
                   "nombre de la empresa"):
        assert not es_columna_personal(nombre), nombre


def test_correccion2_p8_telefono_dni_con_separadores_ocultos():
    # QA final 0.11.146 P8: sembrado 612345678, las variantes con
    # separadores en texto libre quedaban visibles.
    foto = {
        "titulo": "Llamar al 612 345 678",
        "texto": ("612-345-678, 612.345.678, +34 612 345 678, "
                  "0034 612345678 y 612345678; DNI 12.345.678-Z, "
                  "12345678 Z y 12 345 678 z."),
        "otro_numero": "612 345 679 y 1612345678 no son el suyo",
        "nombre_producto": "Taza azul 612",
    }
    oculta = ocultar_valores_personales(
        foto, ["telefono_movil", "dni"], {"612345678", "12345678Z"})
    texto = json.dumps(oculta, ensure_ascii=False)
    # El compacto se prueba por la cuenta de marcas de abajo: como
    # subtexto también vive dentro del número largo de control.
    for variante in ("612 345 678", "612-345-678", "612.345.678",
                     "12.345.678-Z", "12345678 Z",
                     "12 345 678 z", "12345678Z"):
        assert variante not in texto, variante
    assert oculta["titulo"].count("dato personal oculto") == 1
    assert oculta["texto"].count("dato personal oculto") == 8
    # Un número distinto y el mismo dentro de una cifra más larga
    # no se tapan; el negocio no se toca.
    assert oculta["otro_numero"] == foto["otro_numero"]
    assert oculta["nombre_producto"] == "Taza azul 612"
    # Al revés también: sembrado con separadores, escrito compacto
    # o con otros separadores en el texto.
    oculta2 = ocultar_valores_personales(
        {"texto": "612345678 / 612-345-678"},
        ["telefono_movil"], {"612 345 678"})
    assert "612345678" not in oculta2["texto"]
    assert "612-345-678" not in oculta2["texto"]
    assert oculta2["texto"].count("dato personal oculto") == 2


def test_correccion2_p8_cabecera_natural_y_telefono_en_la_foto(entorno):
    # El caso entero de la QA final: cabecera natural personal en
    # la salida y teléfono con separadores en una pieza de texto.
    servicio, _reloj = entorno
    csv = (
        "fecha,canal,provincia,Nombre y Apellidos,nombre completo,"
        "telefono_movil,dni,nombre_producto,importe\n"
        "2026-02-10,web,Sevilla,Otra Persona,Otra Persona López,"
        "600111222,87654321X,Plato verde,5\n"
        "2026-03-05,web,Sevilla,María García,María García López,"
        "612345678,12345678Z,Taza azul,10\n"
        "2026-03-12,tienda,Sevilla,Otra Persona,Otra Persona López,"
        "600111222,87654321X,Plato verde,20\n"
        "2026-03-20,web,Malaga,Otra Persona,Otra Persona López,"
        "600111222,87654321X,Plato verde,30\n"
        "2026-04-15,web,Sevilla,Otra Persona,Otra Persona López,"
        "600111222,87654321X,Plato verde,7\n"
        "2026-05-15,web,Sevilla,Otra Persona,Otra Persona López,"
        "600111222,87654321X,Plato verde,7\n"
        "2026-06-15,web,Sevilla,Otra Persona,Otra Persona López,"
        "600111222,87654321X,Plato verde,7\n"
    ).encode()
    pid, _f, _s = _proyecto(servicio, csv)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    definicion["piezas"].append({
        "id": "nota", "tipo": "texto",
        "titulo": "Contacto 612 345 678",
        "posicion": {"x": 0, "y": 9, "ancho": 4, "alto": 2},
        "datos": {"texto": "612-345-678, 612.345.678 y "
                           "DNI 12.345.678-Z."},
        "opciones": {},
    })
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion)
    texto = json.dumps(foto, ensure_ascii=False)
    for secreto in ("María García", "612 345 678", "612-345-678",
                    "612.345.678", "612345678", "12.345.678-Z",
                    "12345678Z"):
        assert secreto not in texto, secreto
    assert set(foto["personales"]["ocultadas"]) == {
        "Nombre y Apellidos", "nombre completo", "telefono_movil",
        "dni"}
    columnas_detalle = [c["nombre"] for c in foto["detalle"]["columnas"]]
    assert "Nombre y Apellidos" not in columnas_detalle
    assert "nombre completo" not in columnas_detalle
    # nombre_producto es negocio: sigue en el detalle con su valor.
    assert "nombre_producto" in columnas_detalle
    assert "Taza azul" in texto
    nota = next(p for p in foto["piezas"] if p["id"] == "nota")
    assert nota["datos"]["texto"].count("dato personal oculto") == 3
    # Incluir expresamente sigue enseñándolo todo y declarado (P9).
    incluida = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion,
        incluir_personales=True)
    texto_incluida = json.dumps(incluida, ensure_ascii=False)
    assert "María García" in texto_incluida
    assert "612 345 678" in texto_incluida
    assert set(incluida["personales"]["incluidas"]) == {
        "Nombre y Apellidos", "nombre completo", "telefono_movil",
        "dni"}


def test_correccion3_p8_columna_nombre_no_desnuda_la_foto(entorno):
    # QA final2 0.11.147 P8 (defecto): una columna llamada
    # exactamente «Nombre» hacía perder TODAS las claves «nombre»
    # del payload: proyecto {}, panel {}, columnas solo con tipo
    # y fuentes sin nombre. La clave de dato desaparece; la
    # estructural del esquema de la foto, no.
    servicio, _reloj = entorno
    csv = (
        "fecha,canal,provincia,Nombre,nombre_producto,importe\n"
        "2026-02-10,web,Sevilla,Otra Persona,Plato verde,5\n"
        "2026-03-05,web,Sevilla,María García,Taza azul,10\n"
        "2026-03-12,tienda,Sevilla,Otra Persona,Plato verde,20\n"
        "2026-04-15,web,Sevilla,Otra Persona,Plato verde,7\n"
        "2026-05-15,web,Sevilla,Otra Persona,Plato verde,7\n"
        "2026-06-15,web,Sevilla,Otra Persona,Plato verde,7\n"
    ).encode()
    pid, _f, _s = _proyecto(servicio, csv)
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel, provincia=False))
    # Estructura entera: proyecto, panel, columnas y fuentes con
    # su clave «nombre» y su valor.
    assert foto["proyecto"] == {"nombre": "Tienda"}
    assert foto["panel"] == {"nombre": panel["nombre"]}
    columnas_detalle = [c["nombre"] for c in foto["detalle"]["columnas"]]
    assert columnas_detalle == [
        "fecha", "canal", "provincia", "nombre_producto", "importe"]
    assert foto["salidas"][0]["fuentes"][0]["nombre"] == "ventas.csv"
    # El dato personal sigue sin viajar: ni valor ni clave en filas.
    texto = json.dumps(foto, ensure_ascii=False)
    assert "María García" not in texto
    assert "Otra Persona" not in texto
    assert foto["personales"]["ocultadas"] == ["Nombre"]
    assert all("Nombre" not in fila for fila in foto["detalle"]["filas"])
    # nombre_producto es negocio: viaja con su valor.
    assert "Taza azul" in texto
    # Incluir expresamente sigue enseñándolo todo (P9).
    incluida = servicio.componer_foto_exportacion(
        pid, panel["id"],
        definicion=_definicion_marzo(panel, provincia=False),
        incluir_personales=True)
    assert incluida["proyecto"] == {"nombre": "Tienda"}
    assert "María García" in json.dumps(incluida, ensure_ascii=False)
    assert incluida["personales"]["incluidas"] == ["Nombre"]


def test_correccion3_p8_ocultar_distingue_dato_de_estructura():
    # La misma distinción en la pieza pura: «nombre» estructural
    # (proyecto/panel, descriptores de columnas, fuentes) se queda;
    # «Nombre» de fila y cualquier otra clave de dato personal
    # desaparecen; el valor estructural que coincide con un valor
    # personal sembrado se tapa igual.
    foto = {
        "proyecto": {"nombre": "Tienda"},
        "panel": {"nombre": "María García"},
        "detalle": {
            "columnas": [{"nombre": "fecha", "tipo": "fecha"},
                         {"nombre": "Nombre", "tipo": "texto"}],
            "filas": [{"fecha": "2026-03-05", "Nombre": "María García",
                       "dni": "12345678Z"}],
        },
        "salidas": [{"fuentes": [{"nombre": "ventas.csv"}]}],
        "piezas": [{"datos": {
            "columnas": ["Nombre", "importe"],
            "filas": [{"Nombre": "María García", "importe": 10}],
        }}],
    }
    oculta = ocultar_valores_personales(
        foto, ["Nombre", "dni"], {"María García", "12345678Z"})
    assert oculta["proyecto"] == {"nombre": "Tienda"}
    assert "nombre" in oculta["panel"]
    assert "María García" not in oculta["panel"]["nombre"]
    assert oculta["detalle"]["columnas"] == [
        {"nombre": "fecha", "tipo": "fecha"}]
    assert oculta["detalle"]["filas"] == [{"fecha": "2026-03-05"}]
    assert oculta["salidas"][0]["fuentes"][0]["nombre"] == "ventas.csv"
    assert oculta["piezas"][0]["datos"]["columnas"] == ["importe"]
    assert oculta["piezas"][0]["datos"]["filas"] == [{"importe": 10}]


def test_correccion3_p16_periodo_no_ofrecido_en_llano(entorno):
    # QA final2 0.11.147 P16 (parcial): un periodo no ofrecido por
    # la pantalla (2026-03 en proyecto de un solo mes) devolvía
    # error interno en inglés («not enough values to unpack…»).
    # Debe rechazarse en llano, sin componer nada, también por API.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    for seleccion in ("2025-12", "2026-13", "ayer", "no-ofrecido"):
        definicion = _definicion_marzo(panel)
        for filtro in definicion["filtros"]:
            receta = (filtro.get("opciones") or {}).get("arranque") or {}
            if receta.get("rol") == "filtro_periodo":
                filtro["datos"]["seleccion"] = seleccion
        with pytest.raises(ValueError) as rechazo:
            servicio.componer_foto_exportacion(
                pid, panel["id"], definicion=definicion)
        mensaje = str(rechazo.value)
        assert "no está entre los periodos" in mensaje, seleccion
        assert "No se ha compuesto" in mensaje
        for ingles in ("not enough", "invalid literal", "out of range",
                       "unpack"):
            assert ingles not in mensaje
    # El caso de la QA: un solo mes de datos y selección de mes
    # que la pantalla no ofrece (ofrece días/semanas).
    filas = [b"fecha,canal,importe"]
    for dia in (2, 9, 16, 23):
        filas.append(f"2026-03-{dia:02d},web,10".encode())
    pid2, _f2, _s2 = _proyecto(servicio, b"\n".join(filas) + b"\n",
                               nombre="Un mes")
    panel2 = servicio.crear_panel_arranque(pid2)
    definicion2 = deepcopy(panel2["definicion"])
    for filtro in definicion2["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_periodo":
            filtro["datos"]["seleccion"] = "2026-03"
    with pytest.raises(ValueError, match="no está entre los periodos"):
        servicio.componer_foto_exportacion(
            pid2, panel2["id"], definicion=definicion2)
    # Por API: 422 con detail en llano, sin inglés interno.
    cliente = TestClient(crear_app(servicio))
    ruta = (f"/api/proyectos/{pid}/dashboard/paneles/"
            f"{panel['id']}/foto-exportacion")
    definicion = _definicion_marzo(panel)
    for filtro in definicion["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_periodo":
            filtro["datos"]["seleccion"] = "2025-12"
    respuesta = cliente.post(ruta, json={"definicion": definicion})
    assert respuesta.status_code == 422
    assert "no está entre los periodos" in respuesta.json()["detail"]
    # El periodo ofrecido sigue componiendo igual (marzo = 10).
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    assert _cifra(foto) == 10
    assert foto["contexto"]["periodo"] == "marzo de 2026"


def test_correccion3_p7_fuente_sin_cargar_panel_nacido(entorno):
    # QA final2 0.11.147 P7 (parcial): el subcaso «fuente sin
    # cargar» con panel ya nacido quedó sin evidencia porque por
    # API pública de archivo no se siembra un hueco. Se siembra
    # aquí como lo siembra plantilla (fuente sin carga + nodo
    # fuente → su salida) tras nacer el panel de la salida
    # cargada, con una pieza de esa salida en la definición viva.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.repo.guardar_fuente(Fuente(
        id="hueco-sin-cargar-c3", proyecto_id=pid, nombre="gastos.csv",
        tipo_archivo="csv", huella_sha256="hueco-sin-cargar-c3",
        columnas=(Columna("fecha", "fecha"),
                  Columna("importe", "numero")),
        creado_en=AHORA, origen="archivo",
        detalle={"hueco": "Suelta aquí gastos.csv. Aún sin cargar"}))
    flujo = servicio.obtener_flujo(pid)
    nodos = list(flujo["nodos"]) + [
        {"id": "nodo-hueco-c3", "tipo": "fuente", "accion": None,
         "fuente_id": "hueco-sin-cargar-c3", "nombre": "gastos.csv",
         "parametros": {}, "x": 40, "y": 220},
        {"id": "salida-gastos-c3", "tipo": "salida", "accion": None,
         "fuente_id": None, "nombre": "gastos", "parametros": {},
         "x": 600, "y": 220}]
    conexiones = list(flujo["conexiones"]) + [{
        "id": "c-hueco-c3", "origen_id": "nodo-hueco-c3",
        "destino_id": "salida-gastos-c3", "salida": "correcta",
        "puerto": 0}]
    servicio.guardar_flujo(pid, nodos, conexiones)
    salida_gastos = next(
        salida.id for salida in servicio.repo.listar_salidas(pid)
        if salida.nombre == "gastos")
    definicion = _definicion_marzo(panel)
    definicion["piezas"].append({
        "id": "gastos-sin-cargar", "tipo": "indicador",
        "titulo": "Gastos",
        "posicion": {"x": 0, "y": 12, "ancho": 4, "alto": 2},
        "datos": {},
        "opciones": {"arranque": {
            "rol": "indicador_medida", "salida_id": salida_gastos,
            "medida": "importe"}},
    })
    # Sin confirmar: rechazo en llano nombrando la fuente sin
    # cargar; no hay foto.
    with pytest.raises(ValueError, match="aún sin cargar"):
        servicio.componer_foto_exportacion(
            pid, panel["id"], definicion=deepcopy(definicion))
    # Confirmando: aviso impreso, fuente declarada sin cargar y
    # sin llegada inventada, pieza sin cifra en su hueco y el
    # resto compone con su verdad (marzo Sevilla web = 10).
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion,
        confirmar_datos_viejos=True)
    assert any("«gastos.csv» aún sin cargar" in aviso
               for aviso in foto["avisos_datos"])
    salida = next(s for s in foto["salidas"] if s["salida"] == "gastos")
    assert salida["fuentes"][0]["nombre"] == "gastos.csv"
    assert salida["fuentes"][0]["sin_cargar"] is True
    assert salida["fuentes"][0]["llegada_en"] is None
    assert salida["estado_codigo"] == "sin_ejecutar"
    pieza = next(p for p in foto["piezas"]
                 if p["id"] == "gastos-sin-cargar")
    assert pieza["cifra"] is None
    assert pieza["aviso_en_su_hueco"]
    assert "sin cargar" in pieza["procedencia"]
    assert _cifra(foto) == 10


def test_version_y_sin_formato_ni_ventana_todavia():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in \
        (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    assert "/foto-exportacion" in API
    # G1 no adelanta ventana ni formatos: eso es G2-G5.
    assert "foto-exportacion-descargar" not in API
