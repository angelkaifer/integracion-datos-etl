"""0.11.18: diferidos de 0.11.17. Programación pausada/editada/borrada
durante una ejecución, restauraciones concurrentes de la misma cuenta,
duración en XLSX/ODS (ida y vuelta y archivos externos), celdas
fusionadas en XLSX/ODS, colisión de la categoría «sin valor», aviso de
grupo sin valores en el nodo de agrupar y grupo vacío/frecuencias sin
valor en el código R generado."""

import io
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.banco import codigo_r_generado, ejecutar_pieza, etiqueta_grupo
from etlmaster.dominio import CableBanco, PiezaBanco
from etlmaster.formatos import escribir_ods, escribir_xlsx, leer_archivo_con_avisos
from etlmaster.nodos import ejecutar_accion
from etlmaster.persistencia import crear_repositorio
from etlmaster.servidor import ErrorServidor, GestorServidor
from etlmaster.tipos import Columna, Tabla, clasificar_valor, convertir, detectar_tipos

RAIZ = Path(__file__).resolve().parents[1]
AHORA = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
MADRID = ZoneInfo("Europe/Madrid")


def _tabla(columnas, filas):
    return Tabla([Columna(nombre, tipo) for nombre, tipo in columnas], filas)


def test_version():
    assert __version__ == "0.11.122"


# -- 1. Programación: pausar, editar o borrar durante una ejecución -----------


@pytest.fixture()
def servicio(tmp_path, monkeypatch):
    monkeypatch.setattr("etlmaster.programacion.zona_sistema", lambda: MADRID)
    monkeypatch.setattr("etlmaster.aplicacion.zona_sistema", lambda: MADRID)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    servicio = Servicio(repo, reloj=lambda: AHORA)
    servicio._proyecto_prueba = servicio.crear_proyecto_ejemplo()["id"]
    # G1.1 (D4): la pasada trae las fuentes o no ejecuta; el ejemplo
    # declara su ruta vigilada sobre una copia temporal del CSV.
    ruta_ejemplo = tmp_path / "ventas_sucias.csv"
    ruta_ejemplo.write_bytes(
        (RAIZ / "src/etlmaster/examples/ventas_sucias.csv").read_bytes())
    fuente_ejemplo = servicio.repo.listar_fuentes(servicio._proyecto_prueba)[0]
    servicio.declarar_ruta_vigilada(servicio._proyecto_prueba, fuente_ejemplo.id, str(ruta_ejemplo))
    yield servicio
    servicio.detener_programador()
    repo.cerrar()


def _crear_programacion(servicio):
    return servicio.crear_programacion(
        servicio._proyecto_prueba,
        {"nombre": "Ventas", "frecuencia": "diaria", "hora": "07:30"},
    )


def _revisar_tocando(servicio, programacion, tocar):
    """Revisa a su hora; durante la ejecución, la persona toca algo."""
    prevista = datetime.fromisoformat(programacion["proxima_en"])

    def ejecutar(proyecto_id, **_kwargs):
        tocar()
        return {"ejecucion": {"estado": "completada"}, "resumen": "ok"}

    servicio.ejecutar_transformacion = ejecutar
    servicio.revisar_programaciones(ahora=prevista)
    return servicio.listar_programaciones(servicio._proyecto_prueba)["programaciones"]


def test_pausar_durante_la_ejecucion_no_resucita_activa(servicio):
    programacion = _crear_programacion(servicio)
    programaciones = _revisar_tocando(
        servicio,
        programacion,
        lambda: servicio.activar_programacion(servicio._proyecto_prueba, programacion["id"], False),
    )
    assert len(programaciones) == 1
    assert programaciones[0]["activa"] is False
    assert programaciones[0]["proxima_en"] is None
    assert programaciones[0]["historial"][0]["estado"] == "terminada"


def test_editar_durante_la_ejecucion_no_se_pisa(servicio):
    programacion = _crear_programacion(servicio)
    programaciones = _revisar_tocando(
        servicio,
        programacion,
        lambda: servicio.editar_programacion(
            servicio._proyecto_prueba,
            programacion["id"],
            {"nombre": "Ventas nuevas", "frecuencia": "diaria", "hora": "09:15"},
        ),
    )
    assert programaciones[0]["nombre"] == "Ventas nuevas"
    assert programaciones[0]["hora"] == "09:15"
    assert programaciones[0]["activa"] is True


def test_borrar_durante_la_ejecucion_no_resucita(servicio):
    programacion = _crear_programacion(servicio)
    programaciones = _revisar_tocando(
        servicio,
        programacion,
        lambda: servicio.borrar_programacion(servicio._proyecto_prueba, programacion["id"]),
    )
    assert programaciones == []
    assert servicio.repo.listar_ejecuciones_programadas(programacion["id"]) == []


def test_borrar_durante_la_prueba_no_deja_historial_huerfano(servicio):
    programacion = _crear_programacion(servicio)

    def ejecutar(proyecto_id, **_kwargs):
        servicio.borrar_programacion(servicio._proyecto_prueba, programacion["id"])
        return {"ejecucion": {"estado": "completada"}, "resumen": "ok"}

    servicio.ejecutar_transformacion = ejecutar
    fallos_hilo: list = []
    gancho_previo = threading.excepthook
    threading.excepthook = lambda args: fallos_hilo.append(args.exc_value)
    try:
        servicio.ejecutar_programacion_ahora(servicio._proyecto_prueba, programacion["id"])
        for _ in range(100):
            if not servicio._ejecuciones_en_curso:
                break
            time.sleep(0.05)
        time.sleep(0.2)  # el cierre de la vez va tras liberar el registro
    finally:
        threading.excepthook = gancho_previo
    assert fallos_hilo == []
    assert servicio.listar_programaciones(servicio._proyecto_prueba)["programaciones"] == []
    assert servicio.repo.listar_ejecuciones_programadas(programacion["id"]) == []


# -- 2. Restauraciones concurrentes -------------------------------------------


def test_restaurar_la_misma_cuenta_a_la_vez_se_rechaza_en_llano(tmp_path, monkeypatch):
    gestor = GestorServidor(tmp_path / "servidor", iniciar_programadores=False,
                       registro_abierto=True)  # apertura expresa
    cuenta, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    otra, _ = gestor.registrar("otra@empresa.es", "frase larga segura", "1.1.1.1")
    copia = gestor.copia_cuenta(cuenta)
    copia_otra = gestor.copia_cuenta(otra)

    original = GestorServidor._validar_base_copia
    dentro = threading.Event()
    soltar = threading.Event()
    primera = [True]

    def validar_lento(ruta):
        if primera[0]:
            primera[0] = False
            dentro.set()
            assert soltar.wait(timeout=30)
        return original(ruta)

    monkeypatch.setattr(GestorServidor, "_validar_base_copia", staticmethod(validar_lento))
    resultado: dict = {}

    def restaurar():
        try:
            resultado["ok"] = gestor.restaurar_cuenta(cuenta, copia, max_bytes=100 * 1024 * 1024)
        except Exception as fallo:  # se comprueba abajo, no se traga
            resultado["error"] = fallo

    hilo = threading.Thread(target=restaurar)
    hilo.start()
    try:
        assert dentro.wait(timeout=30)
        # La misma cuenta a la vez: rechazo en llano, sin tocar nada.
        with pytest.raises(ErrorServidor) as fallo:
            gestor.restaurar_cuenta(cuenta, copia, max_bytes=100 * 1024 * 1024)
        assert fallo.value.codigo == 409
        assert "Ya se está restaurando" in str(fallo.value)
        # Otra cuenta no espera: su restauración es independiente.
        assert gestor.restaurar_cuenta(otra, copia_otra, max_bytes=100 * 1024 * 1024)["restaurada"]
    finally:
        soltar.set()
        hilo.join(timeout=30)
    assert "error" not in resultado, resultado.get("error")
    assert resultado["ok"]["restaurada"] is True


# -- 3. Duración en XLSX/ODS ---------------------------------------------------


def _tabla_duracion():
    return _tabla(
        [("persona", "texto"), ("horas", "duracion")],
        [
            {"persona": "Ana", "horas": 450},
            {"persona": "Luis", "horas": 1500},
            {"persona": "Eva", "horas": -90},
            {"persona": "Leo", "horas": 45},
        ],
    )


@pytest.mark.parametrize(
    ("nombre", "escribir"), [("x.xlsx", escribir_xlsx), ("x.ods", escribir_ods)]
)
def test_duracion_ida_y_vuelta_xlsx_ods(nombre, escribir):
    columnas, filas, _avisos = leer_archivo_con_avisos(nombre, escribir(_tabla_duracion()))
    assert [fila["horas"] for fila in filas] == [
        "7h 30min",
        "25h 0min",
        "-1h 30min",
        "0h 45min",
    ]
    assert detectar_tipos(columnas, filas)[1].tipo == "duracion"
    assert [convertir(fila["horas"], "duracion") for fila in filas] == [450, 1500, -90, 45]


def test_ods_duracion_sale_como_tiempo_de_calc_no_como_texto():
    with zipfile.ZipFile(io.BytesIO(escribir_ods(_tabla_duracion()))) as libro:
        contenido = libro.read("content.xml").decode("utf-8")
    assert 'office:value-type="time"' in contenido
    assert 'office:time-value="PT7H30M00S"' in contenido
    assert 'office:time-value="PT25H00M00S"' in contenido
    assert 'office:time-value="-PT1H30M00S"' in contenido
    # Marcada como duración (sin recortar a 24 h), no como hora del día.
    assert 'number:truncate-on-overflow="false"' in contenido


def _ods_externo(celdas, estilos=""):
    filas = "".join(f"<table:table-row>{celda}</table:table-row>" for celda in celdas)
    contenido = (
        '<?xml version="1.0"?>'
        "<office:document-content"
        ' xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"'
        ' xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
        ' xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"'
        ' xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"'
        ' xmlns:number="urn:oasis:names:tc:opendocument:xmlns:datastyle:1.0">'
        f"<office:automatic-styles>{estilos}</office:automatic-styles>"
        "<office:body><office:spreadsheet>"
        f'<table:table table:name="Hoja1">{filas}</table:table>'
        "</office:spreadsheet></office:body></office:document-content>"
    )
    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w") as libro:
        libro.writestr("content.xml", contenido)
    return bufer.getvalue()


_CABECERA_ODS = (
    '<table:table-cell office:value-type="string"><text:p>horas</text:p></table:table-cell>'
)


def test_ods_externo_tiempo_no_llega_como_pt_crudo():
    # Sin estilo de duración: menos de 24 h es hora del día; 30 h o
    # negativo solo puede ser duración.
    for valor, esperado, tipo in (
        ("PT07H30M00S", "7:30", "hora"),
        ("PT30H00M00S", "30h 0min", "duracion"),
        ("-PT01H30M00S", "-1h 30min", "duracion"),
    ):
        datos = _ods_externo(
            [
                _CABECERA_ODS,
                f'<table:table-cell office:value-type="time" office:time-value="{valor}">'
                "<text:p>x</text:p></table:table-cell>",
            ]
        )
        _columnas, filas, _avisos = leer_archivo_con_avisos("x.ods", datos)
        assert filas[0]["horas"] == esperado
        assert clasificar_valor(filas[0]["horas"]) == tipo


def test_ods_externo_con_estilo_de_duracion_es_duracion_aunque_sea_7_30():
    estilos = (
        '<number:time-style style:name="dur" number:truncate-on-overflow="false">'
        "<number:hours/><number:text>:</number:text><number:minutes/></number:time-style>"
        '<style:style style:name="celda-dur" style:family="table-cell"'
        ' style:data-style-name="dur"/>'
    )
    datos = _ods_externo(
        [
            _CABECERA_ODS,
            '<table:table-cell table:style-name="celda-dur" office:value-type="time"'
            ' office:time-value="PT07H30M00S"><text:p>7:30</text:p></table:table-cell>',
        ],
        estilos,
    )
    _columnas, filas, _avisos = leer_archivo_con_avisos("x.ods", datos)
    assert filas[0]["horas"] == "7h 30min"
    assert clasificar_valor(filas[0]["horas"]) == "duracion"


def test_xlsx_hora_del_dia_sigue_siendo_hora():
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(["hora"])
    hoja.append(["07:30"])
    from datetime import time as hora

    hoja["A2"] = hora(7, 30)
    hoja["A2"].number_format = "h:mm"
    bufer = io.BytesIO()
    libro.save(bufer)
    _columnas, filas, _avisos = leer_archivo_con_avisos("x.xlsx", bufer.getvalue())
    assert clasificar_valor(filas[0]["hora"]) == "hora"


def test_duracion_con_segundos_se_entiende():
    assert clasificar_valor("7h 30min 15s") == "duracion"
    assert convertir("7h 30min 15s", "duracion") == 450.25


# -- 4. Celdas fusionadas ------------------------------------------------------


def test_xlsx_celdas_fusionadas_repiten_valor_con_aviso():
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(["ciudad", "ventas", "nota"])
    hoja.append(["Sevilla", 10, "feria"])
    hoja.append([None, 20, None])
    hoja.append(["Cádiz", 30, "playa"])
    hoja.merge_cells("A2:A3")  # vertical
    hoja.merge_cells("C2:C3")
    bufer = io.BytesIO()
    libro.save(bufer)
    _columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", bufer.getvalue())
    assert filas[1] == {"ciudad": "Sevilla", "ventas": 20, "nota": "feria"}
    assert any("abarcan" in aviso for aviso in avisos)


def test_xlsx_fusion_horizontal_en_cabecera_no_pierde_columna():
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(["ciudad", None, "ventas"])
    hoja.append(["Sevilla", "centro", 10])
    hoja.merge_cells("A1:B1")
    bufer = io.BytesIO()
    libro.save(bufer)
    columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", bufer.getvalue())
    assert filas[0]["ventas"] == 10
    assert len(columnas) == 3
    assert any("abarcan" in aviso for aviso in avisos)


def test_ods_celdas_fusionadas_repiten_valor_con_aviso():
    def celda(texto, extra=""):
        return (
            f'<table:table-cell office:value-type="string" {extra}>'
            f"<text:p>{texto}</text:p></table:table-cell>"
        )

    filas_xml = (
        "<table:table-row>"
        + celda("ciudad")
        + celda("ventas")
        + celda("nota")
        + "</table:table-row>"
        "<table:table-row>"
        + celda("Sevilla", 'table:number-rows-spanned="2"')
        + celda("10")
        + celda("feria", 'table:number-columns-spanned="1" table:number-rows-spanned="2"')
        + "</table:table-row>"
        "<table:table-row><table:covered-table-cell/>"
        + celda("20")
        + "<table:covered-table-cell/></table:table-row>"
    )
    contenido = (
        '<?xml version="1.0"?>'
        "<office:document-content"
        ' xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"'
        ' xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
        ' xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0">'
        "<office:body><office:spreadsheet>"
        f'<table:table table:name="Hoja1">{filas_xml}</table:table>'
        "</office:spreadsheet></office:body></office:document-content>"
    )
    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w") as libro:
        libro.writestr("content.xml", contenido)
    _columnas, filas, avisos = leer_archivo_con_avisos("x.ods", bufer.getvalue())
    assert filas[1] == {"ciudad": "Sevilla", "ventas": "20", "nota": "feria"}
    assert any("abarcan" in aviso for aviso in avisos)


# -- 5. Colisión de la categoría «sin valor» -----------------------------------


def test_etiqueta_sin_valor_escrito_se_distingue_del_vacio():
    assert etiqueta_grupo(None) == "sin valor"
    assert etiqueta_grupo("") == "sin valor"
    assert etiqueta_grupo("sin valor") == "sin valor (escrito así en los datos)"
    assert etiqueta_grupo("Sin valor") == "Sin valor (escrito así en los datos)"


def _entrada_banco(tabla):
    return [
        {
            "cable": CableBanco("k", "p", "e", "x"),
            "origen_id": "e",
            "resultado": {
                "tabla": {
                    "columnas": [{"nombre": c.nombre, "tipo": c.tipo} for c in tabla.columnas],
                    "filas": tabla.filas,
                }
            },
        }
    ]


def test_frecuencias_sin_valor_escrito_no_se_funde_con_vacios():
    tabla = _tabla(
        [("canal", "texto")],
        [{"canal": "sin valor"}, {"canal": "sin valor"}, {"canal": None}, {"canal": "Online"}],
    )
    pieza = PiezaBanco("f", "p", "frecuencias", "F", {"columna": "canal"})
    resultado = ejecutar_pieza(pieza, _entrada_banco(tabla), {"motor_r": None})
    por_etiqueta = {fila["canal"]: fila for fila in resultado["tabla"]["filas"]}
    assert por_etiqueta["sin valor (escrito así en los datos)"]["filas"] == 2
    assert por_etiqueta["sin valor (escrito así en los datos)"]["porcentaje"] is not None
    assert por_etiqueta["sin valor"]["filas"] == 1
    assert por_etiqueta["sin valor"]["porcentaje"] is None


def test_descriptivos_sin_valor_escrito_no_se_funde_con_grupo_vacio():
    tabla = _tabla(
        [("grupo", "texto"), ("importe", "numero")],
        [
            {"grupo": "sin valor", "importe": 10},
            {"grupo": None, "importe": 20},
            {"grupo": "a", "importe": 30},
        ],
    )
    pieza = PiezaBanco(
        "d",
        "p",
        "descriptivos",
        "D",
        {"columna_valor": "importe", "columna_grupo": "grupo"},
    )
    resultado = ejecutar_pieza(pieza, _entrada_banco(tabla), {"motor_r": None})
    por_grupo = {fila["grupo"]: fila for fila in resultado["tabla"]["filas"]}
    assert por_grupo["sin valor (escrito así en los datos)"]["media"] == 10
    assert por_grupo["sin valor"]["media"] == 20


# -- 6. Aviso de grupo sin valores en el nodo ----------------------------------


def test_nodo_agrupar_avisa_grupo_sin_valores():
    tabla = _tabla(
        [("ciudad", "texto"), ("importe", "numero")],
        [
            {"ciudad": "Sevilla", "importe": 10},
            {"ciudad": "Cádiz", "importe": None},
            {"ciudad": "Cádiz", "importe": None},
            {"ciudad": "Huelva", "importe": 0},
        ],
    )
    resultado = ejecutar_accion(
        "agrupar_resumir",
        {
            "agrupar": ["ciudad"],
            "medidas": [
                {"campo": "importe", "medida": "sumar", "nombre": "total"},
                {"campo": "importe", "medida": "media", "nombre": "media"},
            ],
        },
        [tabla],
    )
    por_ciudad = {fila["ciudad"]: fila for fila in resultado.tabla.filas}
    assert por_ciudad["Cádiz"]["total"] is None
    assert por_ciudad["Huelva"]["total"] == 0  # cero de verdad, sin aviso
    avisos = " ".join(resultado.avisos)
    assert "1 grupo" in avisos and "«importe» no tiene valores" in avisos
    assert "«total»" in avisos and "«media»" in avisos


def test_nodo_agrupar_sin_grupo_sin_valores_no_avisa_de_eso():
    tabla = _tabla(
        [("ciudad", "texto"), ("importe", "numero")],
        [{"ciudad": "Sevilla", "importe": 0}, {"ciudad": "Cádiz", "importe": 5}],
    )
    resultado = ejecutar_accion(
        "agrupar_resumir",
        {
            "agrupar": ["ciudad"],
            "medidas": [{"campo": "importe", "medida": "sumar", "nombre": "total"}],
        },
        [tabla],
    )
    assert not any("no tiene valores" in aviso for aviso in resultado.avisos)


# -- 7. Grupo vacío y frecuencias sin valor en R --------------------------------


def _pieza(tipo, parametros):
    return PiezaBanco("p1", "proyecto", tipo, "Pieza", parametros)


def _ejecutar_r(tmp_path, pieza, datos_r, salida_r):
    rscript = shutil.which("Rscript")
    if rscript is None:
        pytest.skip("sin Rscript en esta máquina")
    guion = tmp_path / "pieza.R"
    guion.write_text(
        datos_r + "\n" + codigo_r_generado(pieza) + "\n" + salida_r + "\n",
        encoding="utf-8",
    )
    proceso = subprocess.run([rscript, str(guion)], capture_output=True, text=True, timeout=60)
    assert proceso.returncode == 0, proceso.stderr
    return proceso.stdout.strip()


def test_r_agrupar_grupo_vacio_y_sin_valor_escrito_no_se_pierden(tmp_path):
    pieza = _pieza(
        "agrupar_resumir",
        {"agrupar": ["grupo"], "medida": "sumar", "campo_medida": "v"},
    )
    salida = _ejecutar_r(
        tmp_path,
        pieza,
        'datos <- data.frame(grupo = c("a", "sin valor", NA, ""), v = c(1, 2, 4, 8),'
        " stringsAsFactors = FALSE)",
        'cat(paste(resultado$Group.1, resultado$x, sep = "=", collapse = ","))',
    )
    assert "a=1" in salida
    assert "sin valor (escrito así en los datos)=2" in salida
    assert "sin valor=12" in salida


def test_r_contar_grupo_vacio_no_se_pierde(tmp_path):
    pieza = _pieza("agrupar_resumir", {"agrupar": ["grupo"], "medida": "contar"})
    salida = _ejecutar_r(
        tmp_path,
        pieza,
        'datos <- data.frame(grupo = c("a", NA, ""), stringsAsFactors = FALSE)',
        'cat(paste(resultado$Var1, resultado$Freq, sep = "=", collapse = ","))',
    )
    assert "a=1" in salida
    assert "sin valor=2" in salida


def test_r_frecuencias_incluye_sin_valor_y_distingue_el_escrito(tmp_path):
    pieza = _pieza("frecuencias", {"columna": "canal"})
    salida = _ejecutar_r(
        tmp_path,
        pieza,
        'datos <- data.frame(canal = c("a", "a", "sin valor", NA, ""), stringsAsFactors = FALSE)',
        "cat(paste(resultado$valor, resultado$filas, resultado$porcentaje,"
        ' resultado$porcentaje_del_total, sep = "=", collapse = ","))',
    )
    assert "a=2=" in salida
    assert "sin valor (escrito así en los datos)=1=" in salida
    # Los ausentes: porcentaje vacío (NA) y 40 % del total.
    assert "sin valor=2=NA=40" in salida


def test_r_frecuencias_todo_vacio_falla_en_llano(tmp_path):
    rscript = shutil.which("Rscript")
    if rscript is None:
        pytest.skip("sin Rscript en esta máquina")
    pieza = _pieza("frecuencias", {"columna": "canal"})
    guion = tmp_path / "pieza.R"
    guion.write_text(
        'datos <- data.frame(canal = c(NA, ""), stringsAsFactors = FALSE)\n'
        + codigo_r_generado(pieza)
        + "\n",
        encoding="utf-8",
    )
    proceso = subprocess.run([rscript, str(guion)], capture_output=True, text=True, timeout=60)
    assert proceso.returncode != 0
    assert "está vacía en todas las filas" in proceso.stderr


def test_r_descriptivos_grupo_vacio_y_escrito_separados(tmp_path):
    pieza = _pieza("descriptivos", {"columna_valor": "importe", "columna_grupo": "grupo"})
    salida = _ejecutar_r(
        tmp_path,
        pieza,
        'datos <- data.frame(grupo = c("sin valor", NA, "a"), importe = c(10, 20, 30),'
        " stringsAsFactors = FALSE)",
        'cat(paste(resultado$grupo, resultado$media, sep = "=", collapse = ","))',
    )
    assert "sin valor (escrito así en los datos)=10" in salida
    assert "sin valor=20" in salida
