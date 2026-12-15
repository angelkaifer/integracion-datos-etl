"""Correcciones de Angel tras probar la 0.7.4 en su PC (0.7.5).

Tres puntos: aviso de tipos resumido con tope, renombrar y volver a
cargar, y respuesta visible al comprobar R en Herramientas.
"""

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.r_externo import MotorRscript
from etlmaster.tipos import aviso_tipos

CSV = b"nombre,importe\nAna,10\nBruno,20\n"


@pytest.fixture()
def cliente(tmp_path):
    """Cliente HTTP con servicio real y base SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        TestClient listo para llamar a la API.
    """
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)))


@pytest.fixture()
def proyecto(cliente):
    """Proyecto creado a través de la API.

    Args:
        cliente: cliente HTTP de la prueba.

    Returns:
        Dict del proyecto creado.
    """
    respuesta = cliente.post("/api/proyectos", json={"nombre": "Cierre"})
    assert respuesta.status_code == 201
    return respuesta.json()


def test_aviso_resume_por_columna_con_tope_de_ejemplos():
    """100.000 valores malos: resumen por columna y 5 ejemplos, no la lista."""
    filas = [{"importe": str(i)} for i in range(100)]
    filas += [{"importe": "NO ES NUMERO"} for _ in range(99_900)]
    aviso = aviso_tipos(["importe"], filas)
    assert aviso["total"] == 99_900
    assert len(aviso["detalle"]) == 1  # ejemplos sin repetir
    (columna,) = aviso["columnas"]
    assert columna["columna"] == "importe"
    assert columna["no_encajan"] == 99_900
    assert columna["valores"] == 100_000
    assert len(columna["ejemplos"]) == 1
    assert columna["restantes"] == 99_899
    assert columna["columna_entera"] is False


def test_aviso_mayoria_que_no_encaja_se_senala():
    """Si la mayoría no encaja, el resumen lo permite decir en llano."""
    # La detección mira los primeros 100 valores: si luego todo cambia,
    # casi ningún valor encaja con el tipo detectado.
    filas = [{"fecha": "2026-12-01"} for _ in range(100)]
    filas += [{"fecha": "no es fecha"} for _ in range(900)]
    aviso = aviso_tipos(["fecha"], filas)
    (columna,) = aviso["columnas"]
    assert columna["no_encajan"] == 900
    assert columna["valores"] == 1000
    assert columna["no_encajan"] * 2 > columna["valores"]


def test_subir_100k_malos_respuesta_ligera(cliente, proyecto):
    """Subir 100.000 filas malas: respuesta pequeña y aviso resumido."""
    contenido = (
        "importe\n" + "\n".join(str(i) for i in range(100)) + "\n" + "NO ES NUMERO\n" * 99_900
    ).encode()
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("grande.csv", contenido, "text/csv")},
    )
    assert respuesta.status_code == 201, respuesta.text
    assert len(respuesta.content) < 20_000
    aviso = respuesta.json()["aviso"]
    assert aviso["total"] == 99_900
    assert aviso["columnas"][0]["restantes"] == 99_899
    assert len(aviso["detalle"]) == 1  # ejemplos sin repetir


def test_renombrar_y_resubir_explica_y_ofrece_volver_a_cargar(cliente, proyecto):
    """Mismo contenido con otro nombre: motivo llano y camino ofrecido."""
    primera = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("clientes.csv", CSV, "text/csv")},
    )
    assert primera.status_code == 201
    segunda = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("renombrado.csv", CSV, "text/csv")},
    )
    assert segunda.status_code == 400
    detalle = segunda.json()["detail"]
    assert "mismo contenido" in detalle
    assert "renombrado.csv" in detalle
    assert "Volver a cargar" in detalle
    assert "No se ha subido nada" in detalle


def test_volver_a_cargar_identico_registra_en_historial(cliente, proyecto):
    """«Volver a cargar» con el mismo archivo (renombrado) carga y consta."""
    fuente = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("clientes.csv", CSV, "text/csv")},
    ).json()
    url = f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}/recargar"
    respuesta = cliente.post(url, files={"archivo": ("renombrado.csv", CSV, "text/csv")})
    assert respuesta.status_code == 200, respuesta.text
    detalle = respuesta.json()
    assert len(detalle["cargas"]) == 2
    assert "idéntico" in detalle["aviso_recarga"]
    assert "historial" in detalle["aviso_recarga"]


def test_r_ruta_configurada_inexistente_se_dice_llano(tmp_path):
    """ETLMASTER_RSCRIPT caducada: el estado lo dice y qué hacer."""
    motor = MotorRscript(rscript_path=str(tmp_path / "no-existe" / "Rscript"))
    assert motor.buscar_rscript() is None
    estado = motor.estado()
    assert estado["disponible"] is False
    assert "ETLMASTER_RSCRIPT" in estado["mensaje"]
    assert "quita la variable" in estado["mensaje"]


def test_r_estado_nunca_lanza_y_responde_llano(monkeypatch, tmp_path):
    """Sin R: estado llano con arreglo, sin excepción."""
    monkeypatch.setattr("etlmaster.r_externo.shutil.which", lambda nombre: None)
    motor = MotorRscript(
        rscript_path=str(tmp_path / "no-existe" / "Rscript"),
        datos_dir=tmp_path / "datos",
    )
    estado = motor.estado()
    assert estado["disponible"] is False
    assert "no existe" in estado["mensaje"]
    assert estado["arreglo"] == "descargar_r"


def test_interfaz_aviso_resumido_y_boton_r_con_respuesta(cliente):
    """La interfaz pinta el resumen y el botón R responde al instante."""
    html = cliente.get("/").text
    assert "no encajan" in html
    assert "restantes" in html
    assert "Ningún valor encaja" in html
    assert "Comprobando si R está en este equipo" in html
    assert "timeout_ms: 25000" in html
    assert "mensajeFuente" in html


def test_xlsx_formulas_se_cuentan_sin_reabrir_el_libro():
    """El aviso de fórmulas XLSX sigue exacto tras la optimización."""
    import io

    from openpyxl import Workbook

    from etlmaster.formatos import leer_archivo_con_avisos

    libro = Workbook()
    hoja = libro.active
    hoja.append(["a", "b"])
    hoja.append([1, "=A2*2"])
    hoja.append([2, "=SUM(A2:A3)"])
    bufer = io.BytesIO()
    libro.save(bufer)
    _columnas, filas, avisos = leer_archivo_con_avisos("f.xlsx", bufer.getvalue())
    assert len(filas) == 2
    assert any("2 celdas con fórmula" in aviso for aviso in avisos)


def test_interfaz_auditoria_frontend_segura(cliente):
    """Arreglos seguros de la auditoría frontend de la tarde."""
    html = cliente.get("/").text
    # «Volver a cargar» alcanzable con teclado: input focable, no hidden.
    assert 'aria-label="Volver a cargar la fuente' in html
    assert "label.boton:focus-within" in html
    # Panel inferior único fijo: título focable y sin tarjetas aparte.
    assert 'id="panel-datos-titulo" tabindex="-1"' in html
    assert 'id="panel-datos"' in html
    assert 'id="ver-datos-fuente"' not in html
    assert 'id="panel-nodo"' not in html
    # Bordes de control con contraste y nombres largos sin desbordar.
    assert "--borde-control" in html
    assert ".aviso-caja{overflow-wrap:anywhere" in html
    assert "recortar(valorCelda(v), 60)" in html
    assert 'scope="col"' in html
    # Plurales y salida sin conectar.
    assert "const plural =" in html
    assert "sin conectar todavía" in html


def test_subidas_simultaneas_no_pierden_nodos(tmp_path):
    """Diez subidas a la vez: diez fuentes y diez nodos en el lienzo."""
    import threading

    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    proyecto = servicio.crear_proyecto("P")
    errores = []

    def subir(i):
        try:
            servicio.subir_fuente(proyecto["id"], f"f{i}.csv", f"a,b\n{i},{i}\n".encode())
        except Exception as error:  # noqa: BLE001 - se afirma abajo
            errores.append(str(error))

    hilos = [threading.Thread(target=subir, args=(i,)) for i in range(10)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    assert errores == []
    assert len(servicio.detalle_proyecto(proyecto["id"])["fuentes"]) == 10
    assert len(servicio.obtener_flujo(proyecto["id"])["nodos"]) == 10


def test_xlsx_disperso_se_rechaza_rapido_en_llano() -> None:
    """Una celda en XFD1048576 no cuelga la subida: error llano inmediato."""
    import io
    import time

    from openpyxl import Workbook

    from etlmaster.formatos import leer_archivo

    libro = Workbook()
    hoja = libro.active
    hoja["A1"] = "a"
    hoja["XFD1048576"] = "lejos"
    destino = io.BytesIO()
    libro.save(destino)
    inicio = time.time()
    with pytest.raises(ValueError, match="celda perdida"):
        leer_archivo("disperso.xlsx", destino.getvalue())
    assert time.time() - inicio < 2


def test_json_nan_y_profundo_error_llano() -> None:
    """NaN no estándar y anidamiento extremo: 400 llano, nunca 500."""
    from etlmaster.formatos import leer_archivo

    with pytest.raises(ValueError, match="no es un JSON válido"):
        leer_archivo("nan.json", b'[{"a": NaN}]')
    profundo = ('[{"a":' + "[" * 20000 + "]" * 20000 + "}]").encode()
    with pytest.raises(ValueError, match="anidado demasiado profundo"):
        leer_archivo("profundo.json", profundo)
    with pytest.raises(ValueError, match="no es un JSON válido"):
        leer_archivo("grande.json", b'[{"a": ' + b"9" * 5000 + b"}]")


def test_1e309_no_es_numero_y_no_rompe() -> None:
    """«1e309» desborda: se aparta como texto, ordenar/agrupar no dan 500."""
    from etlmaster.nodos import ejecutar_accion
    from etlmaster.tipos import Columna, Tabla, clasificar_valor, convertir

    assert clasificar_valor("1e309") == "texto"
    assert clasificar_valor(float("nan")) == "texto"
    with pytest.raises(ValueError, match="demasiado grande"):
        convertir("1e309", "numero")
    tabla = Tabla(
        (Columna("importe", "numero"),),
        [{"importe": "1e309"}, {"importe": "5"}],
    )
    ordenado = ejecutar_accion("ordenar", {"columna": "importe"}, [tabla])
    assert len(ordenado.tabla.filas) + len(ordenado.filas_error) == 2


def test_union_explosiva_para_en_llano() -> None:
    """2000×2000 con la misma clave no genera 4 millones de filas.

    La protección es determinista: con condiciones de igualdad las
    parejas se cuentan antes de crearlas (2000×2000 = 4.000.000 >
    2.000.000) y se para en llano sin materializarlas. El tiempo solo
    se acota holgado contra un cuelgue; el límite fino de 2 s fallaba
    bajo carga aunque la unión paraba bien (QA 0.10.14).
    """
    import time

    from etlmaster.nodos import ejecutar_accion
    from etlmaster.tipos import Columna, Tabla

    principal = Tabla(
        (Columna("k", "entero"), Columna("v", "entero")),
        [{"k": 1, "v": i} for i in range(2000)],
    )
    secundaria = Tabla(
        (Columna("k", "entero"), Columna("w", "entero")),
        [{"k": 1, "w": i} for i in range(2000)],
    )
    inicio = time.time()
    with pytest.raises(ValueError, match="más de 2.000.000 de filas"):
        ejecutar_accion(
            "unir_tablas",
            {"clave_principal": "k", "clave_secundaria": "k", "modo": "izquierda"},
            [principal, secundaria],
        )
    assert time.time() - inicio < 10


def test_control_nul_descarga_en_todos_los_formatos() -> None:
    """Un NUL en bruto no corrompe XML/ODS/XLSX ni se pierde en silencio.

    Desde 0.11.27 se rechaza en llano (antes salía «�» sin decirlo)
    y se ofrece JSON, donde el control llega escapado y entero.
    """
    from etlmaster.formatos import escribir_json, escribir_ods, escribir_xlsx, escribir_xml
    from etlmaster.tipos import Columna, Tabla

    tabla = Tabla((Columna("a", "texto"),), [{"a": "x\x00y"}])
    for escritor in (escribir_xml, escribir_ods, escribir_xlsx):
        with pytest.raises(ValueError, match="carácter de control"):
            escritor(tabla)
    assert b"\\u0000" in escribir_json(tabla)


def test_redireccion_a_metadatos_no_se_sigue() -> None:
    """Una URL pública que redirige a 169.254.169.254 se para en llano."""
    import httpx

    from etlmaster.fuentes_web import leer_archivo_url

    def manejador(peticion: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data/"})

    with pytest.raises(ValueError, match="dirección interna"):
        leer_archivo_url(
            "https://ejemplo.com/datos.csv",
            transporte=httpx.MockTransport(manejador),
        )


def test_nombre_proyecto_con_tope(cliente: TestClient) -> None:
    """Un nombre de 100.000 caracteres se rechaza en llano."""
    respuesta = cliente.post("/api/proyectos", json={"nombre": "a" * 100000})
    assert respuesta.status_code == 400
    assert "demasiado largo" in respuesta.json()["detail"]


def test_calculadora_acepta_coma_decimal() -> None:
    """«[importe] * 1,21» calcula igual que con punto."""
    from etlmaster.nodos import ejecutar_accion
    from etlmaster.tipos import Columna, Tabla

    tabla = Tabla((Columna("importe", "numero"),), [{"importe": "100"}])
    resultado = ejecutar_accion(
        "calculadora",
        {"nombre_nueva": "con_iva", "expresion": "[importe] * 1,21"},
        [tabla],
    )
    assert resultado.tabla.filas[0]["con_iva"] == 121


def test_exportar_entero_enorme_no_crea_tabla(tmp_path) -> None:
    """Un entero >int64 se rechaza en llano antes de crear la tabla."""
    import sqlite3

    from etlmaster.bases_datos import escribir_tabla_bd

    destino = tmp_path / "destino.db"
    with pytest.raises(ValueError, match="demasiado grande"):
        escribir_tabla_bd(
            {"tipo": "sqlite", "base_datos": str(destino)},
            "clientes",
            [{"nombre": "importe", "tipo": "entero"}],
            [{"importe": "99999999999999999999999999"}],
            "insertar",
            [],
        )
    conexion = sqlite3.connect(destino)
    tablas = conexion.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    assert tablas == []


def test_entero_enorme_no_bloquea_dashboard(cliente: TestClient, proyecto: dict) -> None:
    """Un entero de 400 cifras avisa en su informe, no da 500 siempre."""
    datos = ('[{"canal": "web", "importe": 1' + "0" * 400 + "}]").encode()
    subida = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("enorme.json", datos, "application/json")},
    )
    assert subida.status_code == 201, subida.text
    flujo = cliente.get(f"/api/proyectos/{proyecto['id']}/flujo").json()
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = flujo["nodos"] + [
        {
            "id": "nodo-salida",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Salida",
            "parametros": {},
            "x": 40.0,
            "y": 260.0,
        }
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente["id"],
            "destino_id": "nodo-salida",
            "salida": "correcta",
            "puerto": 0,
        }
    ]
    guardado = cliente.put(
        f"/api/proyectos/{proyecto['id']}/flujo",
        json={"nodos": nodos, "conexiones": conexiones},
    )
    assert guardado.status_code == 200, guardado.text
    salida = cliente.get(f"/api/proyectos/{proyecto['id']}/salidas").json()[0]
    creado = cliente.post(
        f"/api/proyectos/{proyecto['id']}/informes",
        json={
            "nombre": "Resumen",
            "salida_id": salida["id"],
            "tipo": "estadistica",
            "agrupar": [],
            "medida": "resumen",
            "campo_medida": "importe",
        },
    )
    assert creado.status_code in (201, 400), creado.text
    dashboard = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard")
    assert dashboard.status_code == 200, dashboard.text


def test_sugerencia_vacios_elige_la_columna_con_mas() -> None:
    """99 vacíos en «b» ganan a 1 vacío en «a»; id_cliente es identificador."""
    from etlmaster.asistencia import sugerir_siguiente
    from etlmaster.tipos import Columna, Tabla

    filas = [{"id_cliente": i, "a": "x", "b": None} for i in range(99)]
    filas.append({"id_cliente": 99, "a": None, "b": "y"})
    tabla = Tabla(
        (
            Columna("id_cliente", "entero"),
            Columna("a", "texto"),
            Columna("b", "texto"),
        ),
        filas,
    )
    sugerencias = sugerir_siguiente(tabla)
    rellenar = next(s for s in sugerencias if s["accion"] == "rellenar_vacios")
    assert rellenar["parametros"]["columna"] == "b"
    assert all(s["accion"] != "anadir_id" for s in sugerencias)


def test_informe_que_desborda_avisa_y_queda_vacio() -> None:
    """1e308 + 1e308 no sale como infinito silencioso: vacío con aviso."""
    from etlmaster.informes import calcular_informe
    from etlmaster.tipos import Columna, Tabla

    tabla = Tabla(
        (Columna("canal", "texto"), Columna("importe", "numero")),
        [
            {"canal": "web", "importe": "1e308"},
            {"canal": "web", "importe": "1e308"},
        ],
    )
    resultado, avisos, total = calcular_informe(tabla, ("canal",), "sumar", "importe")
    assert resultado.filas[0]["total de importe"] is None
    assert avisos and "no cabe" in avisos[0]
    assert total is None or total == 0
