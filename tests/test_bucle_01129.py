"""0.11.32: llegada, cuentas, banco/R, servidor y programación."""

import io
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.dominio import Columna, Tabla
from etlmaster.formatos import leer_archivo_con_avisos
from etlmaster.nodos import ejecutar_accion
from etlmaster.servidor import ErrorServidor, GestorServidor

RAIZ = Path(__file__).resolve().parents[1]


def test_version():
    assert __version__ == "0.11.122"


# -- XLSX fuera de la rejilla, precisión YAML/ODS, BC3, HTML, cuentas ------


def test_xlsx_enlace_comentario_fuera_rejilla_avisa_no_desaparece():
    from openpyxl import Workbook
    from openpyxl.comments import Comment

    libro = Workbook()
    hoja = libro.active
    hoja.append(["ciudad", "importe"])
    hoja.append(["Sevilla", 10])
    hoja["B2"].hyperlink = "https://ejemplo.es/fuera"
    hoja["B2"].comment = Comment("nota lejana", "Ana")
    bufer = io.BytesIO()
    libro.save(bufer)
    # Enlace y comentario apuntando fuera de la rejilla de celdas (Z100):
    # no hay celda que los reciba y no pueden desaparecer en silencio.
    salida = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(bufer.getvalue())) as zin,
        zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as zout,
    ):
        for nombre in zin.namelist():
            datos = zin.read(nombre)
            if nombre.startswith("xl/worksheets/") or "comments" in nombre:
                datos = datos.replace(b'ref="B2"', b'ref="Z100"')
            zout.writestr(nombre, datos)
    _columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", salida.getvalue())
    texto = " ".join(avisos)
    # O llegan (filas/columnas extra) o se avisa de que quedan fuera.
    llegan = any("ejemplo.es/fuera" in str(v) for fila in filas for v in fila.values())
    assert llegan or ("fuera de la tabla" in texto and "enlace" in texto and "comentario" in texto)


def test_yaml_precision_e_inf_nan_llegan_como_texto_avisado():
    datos = b"- a: 1.123456789012345678\n  b: .inf\n  c: .nan\n  d: 0.1\n"
    _columnas, filas, avisos = leer_archivo_con_avisos("x.yaml", datos)
    assert filas[0]["a"] == "1.123456789012345678"
    assert filas[0]["b"] in (".inf", "Infinity", "inf")
    assert isinstance(filas[0]["b"], str) and isinstance(filas[0]["c"], str)
    assert filas[0]["d"] == 0.1
    texto = " ".join(avisos)
    assert "precisión" in texto and "texto" in texto


def _ods(celdas_datos: str, cabecera=("importe", "nota")) -> bytes:
    cab = "".join(
        f'<table:table-cell office:value-type="string"><text:p>{n}</text:p></table:table-cell>'
        for n in cabecera
    )
    contenido = f"""<?xml version="1.0"?>
<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
 xmlns:xlink="http://www.w3.org/1999/xlink">
<office:body><office:spreadsheet><table:table table:name="Datos">
<table:table-row>{cab}</table:table-row>
<table:table-row>{celdas_datos}</table:table-row>
</table:table></office:spreadsheet></office:body></office:document-content>"""
    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w") as paquete:
        paquete.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        paquete.writestr("content.xml", contenido)
    return bufer.getvalue()


@pytest.mark.parametrize("valor", ["1.123456789012345678", "INF", "-INF", "NaN"])
def test_ods_precision_e_inf_nan_texto_avisado(valor):
    datos = _ods(
        f'<table:table-cell office:value-type="float" office:value="{valor}">'
        f"<text:p>{valor}</text:p></table:table-cell>"
        '<table:table-cell office:value-type="string"><text:p>x</text:p></table:table-cell>'
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.ods", datos)
    assert filas[0]["importe"] == valor
    assert any("precisión" in a or "infinito" in a or "no-número" in a for a in avisos), avisos


def test_bc3_incompleta_y_no_numerico_avisos():
    bc3 = (
        "~V|X|FIEBDC-3/2024|Programa|\n"
        "~C|CAP#||Capítulo|0||0|\n"
        "~C|P1|ud|Partida|no-es-numero||0|\n"
        "~C|P2|ud\n"
        "~D|CAP#|P1\\1\\tampoco\\P2\\1|\n"
        "~M|CAP#\\P1|1|medicion-mala|\n"
        "~T|P1|\n"
    ).encode()
    _columnas, filas, avisos = leer_archivo_con_avisos("x.bc3", bc3)
    texto = " ".join(avisos)
    assert "incomplet" in texto, avisos
    assert "no es un número" in texto or "no son un número" in texto, avisos
    assert "P1" in texto
    partida = next(f for f in filas if f["codigo"] == "P1")
    assert partida["importe"] == ""


def test_html_tfoot_no_cuenta_contadores_e_img_sin_alt_avisa():
    html = b"""<table><tr><th>ciudad</th><th>foto</th></tr>
<tr><td>Sevilla</td><td><img src="a.png"></td></tr>
<tfoot><tr><td><a href="https://ejemplo.es/total">Total</a></td>
<td><img src="b.png" alt="total foto"><!-- nota pie --></td></tr></tfoot></table>"""
    _columnas, filas, avisos = leer_archivo_con_avisos("x.html", html)
    assert filas == [{"ciudad": "Sevilla", "foto": ""}]
    texto = " ".join(avisos)
    assert "sin texto alternativo" in texto, avisos
    # Lo del pie no llegó: no se cuenta como enlace/comentario/imagen cargados.
    assert "Hay 1 enlace" not in texto and "imagen con texto alternativo" not in texto
    assert "comentario" not in texto.lower() or "pie" in texto


def test_cuentas_repetidas_ods_y_xlsx():
    # ODS: una celda con enlace repetida en 3 columnas llega 3 veces.
    datos = _ods(
        '<table:table-cell office:value-type="string" '
        'table:number-columns-repeated="3"><text:p>'
        '<text:a xlink:href="https://ejemplo.es">Ver</text:a></text:p></table:table-cell>',
        cabecera=("a", "b", "c"),
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.ods", datos)
    assert sum("ejemplo.es" in str(v) for v in filas[0].values()) == 3
    assert any("3 enlaces" in a for a in avisos), avisos

    # XLSX: moneda en celda fusionada se repite en lo que cubre.
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(["a", "b", "c"])
    hoja.append([1.5, None, None])
    hoja["A2"].number_format = "#,##0.00 €"
    hoja.merge_cells("A2:C2")
    bufer = io.BytesIO()
    libro.save(bufer)
    _columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", bufer.getvalue())
    assert list(filas[0].values()) == ["1,50 €"] * 3
    assert any("3 importes" in a for a in avisos), avisos


def test_json_contador_solo_lo_cargado():
    datos = (
        b'{"buena": [{"a": 1}], "otra": [{"a": 1.123456789012345678, "b": {"x": 1}, "c": 1e400}]}'
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.json", datos, {"clave_json": "buena"})
    assert filas == [{"a": 1}]
    texto = " ".join(avisos)
    assert "precisión" not in texto and "anidados" not in texto
    assert "demasiado grande" not in texto


def test_xml_namespaces_hijos_separados():
    xml = b"""<datos xmlns:a="urn:uno" xmlns:b="urn:dos">
<fila><a:valor>1</a:valor><b:valor>2</b:valor><valor>3</valor></fila>
<fila><a:valor>4</a:valor><b:valor>5</b:valor><valor>6</valor></fila>
</datos>"""
    columnas, filas, _avisos = leer_archivo_con_avisos("x.xml", xml)
    assert len(columnas) == 3, (columnas, filas)
    assert sorted(filas[0].values()) == ["1", "2", "3"]
    assert sorted(filas[1].values()) == ["4", "5", "6"]


def test_duracion_fraccion_se_conserva():
    from etlmaster.tipos import formatear_duracion, minutos_desde_texto

    assert minutos_desde_texto("7:30:30.5") == pytest.approx(450 + 30.5 / 60)
    assert "30.5" in formatear_duracion(450 + 30.5 / 60) or "30,5" in formatear_duracion(
        450 + 30.5 / 60
    )
    assert formatear_duracion(0.001) != "0:00"


# -- Enteros grandes, banco filtrar, calidad --------------------------------

GRANDE = 123456789012345678901234567890  # 30 dígitos


def test_entero_grande_modificar_agrupar_banco_exacto():
    tabla = Tabla(
        (Columna("codigo", "texto"), Columna("unidades", "entero")),
        [
            {"codigo": "A", "unidades": GRANDE},
            {"codigo": "B", "unidades": 1},
            {"codigo": "TOTAL", "unidades": None},
        ],
    )
    resultado = ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "A", "columna": "unidades"},
                {"valor_clave": "B", "columna": "unidades"},
            ],
            "operacion": "sumar",
            "destino": {"valor_clave": "TOTAL", "columna": "unidades"},
        },
        [tabla],
    )
    assert resultado.tabla.filas[2]["unidades"] == GRANDE + 1

    agrupada = ejecutar_accion(
        "agrupar_resumir",
        {"agrupar": [], "medidas": [{"campo": "unidades", "medida": "sumar"}]},
        [
            Tabla(
                (Columna("unidades", "entero"),),
                [{"unidades": GRANDE}, {"unidades": 1}],
            )
        ],
    )
    assert list(agrupada.tabla.filas[0].values()) == [GRANDE + 1]

    from etlmaster.banco import CableBanco, PiezaBanco, ejecutar_pieza

    entrada = {
        "cable": CableBanco(id="c", proyecto_id="p", origen_id="o", destino_id="g"),
        "origen_id": "o",
        "resultado": {
            "tabla": {
                "columnas": [
                    {"nombre": "grupo", "tipo": "texto"},
                    {"nombre": "valor", "tipo": "entero"},
                ],
                "filas": [
                    {"grupo": "A", "valor": GRANDE},
                    {"grupo": "A", "valor": 1},
                ],
            }
        },
    }
    pieza = PiezaBanco(
        id="g",
        proyecto_id="p",
        tipo="agrupar_resumir",
        nombre="Agrupar",
        parametros={"agrupar_campos": ["grupo"], "medida": "sumar", "campo_medida": "valor"},
    )
    salida = ejecutar_pieza(pieza, [entrada])
    valores = [v for fila in salida["tabla"]["filas"] for v in fila.values()]
    assert GRANDE + 1 in valores, salida


def test_invalid_operation_acumulado_repartir_en_llano():
    tabla = Tabla(
        (Columna("fecha", "fecha"), Columna("valor", "entero")),
        [
            {"fecha": "2026-01-01", "valor": GRANDE},
            {"fecha": "2026-01-02", "valor": 1},
        ],
    )
    try:
        resultado = ejecutar_accion(
            "acumulado_media_movil",
            {"columna_fecha": "fecha", "columna_valor": "valor", "ventana": 2},
            [tabla],
        )
    except ValueError as fallo:
        assert "demasiado grande" in str(fallo) or "no cabe" in str(fallo)
    else:
        acumulado = [v for fila in resultado.tabla.filas for v in fila.values()]
        assert GRANDE + 1 in acumulado

    tabla_reparto = Tabla(
        (Columna("peso", "numero"),),
        [{"peso": 1}, {"peso": 1}],
    )
    with pytest.raises(ValueError) as fallo:
        ejecutar_accion(
            "repartir_total",
            {"columna_peso": "peso", "total_fijo": str(GRANDE)},
            [tabla_reparto],
        )
    assert "demasiado grande" in str(fallo.value) or "no cabe" in str(fallo.value)


def test_banco_filtrar_valor_que_no_encaja_en_llano():
    from etlmaster.banco import CableBanco, ErrorPiezaBanco, PiezaBanco, ejecutar_pieza

    entrada = {
        "cable": CableBanco(id="c", proyecto_id="p", origen_id="o", destino_id="g"),
        "origen_id": "o",
        "resultado": {
            "tabla": {
                "columnas": [{"nombre": "valor", "tipo": "numero"}],
                "filas": [{"valor": 5}, {"valor": "malo"}],
            }
        },
    }
    pieza = PiezaBanco(
        id="g",
        proyecto_id="p",
        tipo="filtrar",
        nombre="Filtrar",
        parametros={"columna": "valor", "operador": "mayor", "valor": "3"},
    )
    with pytest.raises(ErrorPiezaBanco) as fallo:
        ejecutar_pieza(pieza, [entrada])
    assert "no encaja" in str(fallo.value) and "malo" in str(fallo.value)


def test_calidad_longitud_si_no_mide_lo_visible():
    tabla = Tabla(
        (Columna("activo", "si_no"),),
        [{"activo": True}, {"activo": False}, {"activo": "sí"}],
    )
    resultado = ejecutar_accion(
        "comprobar_calidad",
        {
            "modo": "marcar",
            "reglas_calidad": [{"columna": "activo", "regla": "longitud", "valor": 3}],
        },
        [tabla],
    )
    # «sí»/«no» tienen 2 caracteres visibles, no 4/5 de True/False.
    assert all(f["motivo de calidad"] for f in resultado.tabla.filas)
    assert "True" not in " ".join(f["motivo de calidad"] for f in resultado.tabla.filas)


# -- Banco fase 2 / R --------------------------------------------------------


class MotorFalso:
    def __init__(self, cifra=None):
        self.cifra = cifra or {"filas_usadas": 1}
        self.codigo = ""

    def ejecutar_codigo_banco(self, tabla, codigo, semilla):
        self.codigo = codigo
        return {
            "tabla": {"columnas": [{"nombre": "x", "tipo": "texto"}], "filas": [{"x": "1"}]},
            "cifra": self.cifra,
        }


def test_arima_fecha_orden_real_y_huecos_aviso():
    from etlmaster.banco_fase2 import ejecutar_fase2

    fechas = [
        "2026-1-10",
        "2026-1-2",
        "2026-1-3",
        "2026-1-4",
        "2026-1-5",
        "2026-1-6",
        "2026-1-7",
        "2026-1-8",
        "2026-1-12",
    ]
    tabla = Tabla(
        (Columna("fecha", "fecha"), Columna("valor", "numero")),
        [{"fecha": f, "valor": i + 1} for i, f in enumerate(fechas)],
    )
    motor = MotorFalso()
    resultado = ejecutar_fase2(
        tabla,
        "arima",
        {"columna_valor": "valor", "columna_tiempo": "fecha"},
        motor_r=motor,
    )
    texto = " ".join(resultado["avisos"])
    assert "hueco" in texto.lower(), resultado["avisos"]
    # El orden en R no puede ser el alfabético del texto de la fecha.
    assert "order(.col_txt(tiempo))" not in motor.codigo
    assert "as.Date" in motor.codigo or "orden_real" in motor.codigo


def test_arbol_minimo_divide_o_avisa():
    from etlmaster.banco_fase2 import ejecutar_fase2
    from etlmaster.r_externo import MotorRscript

    if MotorRscript().buscar_rscript() is None:
        pytest.skip("sin Rscript")
    tabla = Tabla(
        (Columna("y", "texto"), Columna("x", "numero")),
        [{"y": "no" if i < 5 else "sí", "x": i} for i in range(10)],
    )
    resultado = ejecutar_fase2(
        tabla,
        "arbol_decision",
        {"columna_respuesta": "y", "columnas_predictoras": ["x"], "tarea": "clasificacion"},
        motor_r=MotorRscript(),
    )
    cifra = resultado["cifra"] or {}
    divisiones = cifra.get("divisiones_podado", cifra.get("divisiones"))
    assert (divisiones and divisiones >= 1) or any(
        "no ha dividido" in a or "mínim" in a for a in resultado["avisos"]
    ), resultado


def test_ancova_colineal_y_r_constante_en_llano():
    from etlmaster.banco_fase2 import ejecutar_fase2

    tabla = Tabla(
        (Columna("y", "numero"), Columna("grupo", "texto"), Columna("cov", "numero")),
        [{"y": 10 + i, "grupo": "A" if i < 4 else "B", "cov": 1 if i < 4 else 2} for i in range(8)],
    )
    with pytest.raises(ValueError) as fallo:
        ejecutar_fase2(
            tabla,
            "ancova",
            {"columna_valor": "y", "columna_grupo": "grupo", "columna_covariable": "cov"},
            motor_r=MotorFalso(),
        )
    assert "colineal" in str(fallo.value) or "grupo" in str(fallo.value)

    constante = Tabla(
        (Columna("y", "texto"), Columna("x", "numero")),
        [{"y": "sí" if i % 2 else "no", "x": 7} for i in range(10)],
    )
    with pytest.raises(ValueError) as fallo:
        ejecutar_fase2(
            constante,
            "logistica",
            {"columna_respuesta": "y", "columnas_predictoras": ["x"], "valor_exito": "sí"},
            motor_r=MotorFalso(),
        )
    assert "constante" in str(fallo.value) or "no varía" in str(fallo.value)


def test_logistica_separacion_aviso():
    from etlmaster.banco_fase2 import ejecutar_fase2

    tabla = Tabla(
        (Columna("y", "texto"), Columna("x", "numero")),
        [{"y": "no" if i < 5 else "sí", "x": i} for i in range(10)],
    )
    resultado = ejecutar_fase2(
        tabla,
        "logistica",
        {"columna_respuesta": "y", "columnas_predictoras": ["x"], "valor_exito": "sí"},
        motor_r=MotorFalso({"separacion_perfecta_1_si": 1}),
    )
    assert any("separación" in a.lower() or "separa" in a.lower() for a in resultado["avisos"])


def test_red_densidad_autobucles():
    from etlmaster.banco_fase2 import ejecutar_fase2
    from etlmaster.r_externo import MotorRscript

    if MotorRscript().buscar_rscript() is None:
        pytest.skip("sin Rscript")
    tabla = Tabla(
        (Columna("origen", "texto"), Columna("destino", "texto")),
        [
            {"origen": "A", "destino": "A"},
            {"origen": "A", "destino": "B"},
            {"origen": "B", "destino": "B"},
        ],
    )
    resultado = ejecutar_fase2(
        tabla,
        "red_relaciones",
        {"columna_origen": "origen", "columna_destino": "destino"},
        motor_r=MotorRscript(),
    )
    cifra = resultado["cifra"] or {}
    assert cifra["densidad"] <= 1
    assert cifra.get("autobucles") == 2
    assert any("autobucle" in a.lower() or "consigo" in a.lower() for a in resultado["avisos"])


def test_benford_motivo_excluidos():
    from etlmaster.banco_fase2 import ejecutar_fase2

    tabla = Tabla(
        (Columna("importe", "numero"),),
        [{"importe": v} for v in (11, 22, 33, 44, 55, 0, -5, None)],
    )
    resultado = ejecutar_fase2(tabla, "benford", {"columna_valor": "importe"}, motor_r=MotorFalso())
    texto = " ".join(resultado["avisos"])
    assert "cero o negativo" in texto or "no positivo" in texto, resultado["avisos"]
    assert "2" in texto


# -- Servidor / programación -------------------------------------------------


@pytest.fixture()
def gestor(tmp_path):
    g = GestorServidor(tmp_path / "servidor", iniciar_programadores=False,
                       registro_abierto=True)  # apertura expresa
    yield g
    for cuenta in g.todas_las_cuentas():
        g._descartar_servicio(cuenta.id)


def test_programador_exclusion_restaurar_desactivar(gestor, monkeypatch):
    admin, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    cuenta, _ = gestor.registrar("ana@empresa.es", "frase larga segura", "1.1.1.2")
    servicio = gestor.servicio_de(cuenta)
    # Programador revisando (aún sin ejecución en curso registrada):
    # restaurar/desactivar no pueden colarse en ese hueco.
    servicio._programador_revisando = True
    copia = gestor.copia_cuenta(cuenta)
    with pytest.raises(ErrorServidor) as fallo:
        gestor.restaurar_cuenta(cuenta, copia, max_bytes=10_000_000)
    assert fallo.value.codigo == 409
    with pytest.raises(ErrorServidor) as fallo:
        gestor.accion_admin(admin, cuenta.correo, activa=False)
    assert fallo.value.codigo == 409
    assert gestor.cuenta_por_correo(cuenta.correo).activa
    servicio._programador_revisando = False


def test_admin_toctou_reverifica_antes_de_aplicar(gestor, monkeypatch):
    admin, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    cuenta, _ = gestor.registrar("ana@empresa.es", "frase larga segura", "1.1.1.2")
    exigir_real = gestor._exigir_admin

    def exigir_y_degradar(actor):
        exigir_real(actor)
        # Otro admin degrada al actor entre la comprobación y aplicar.
        with gestor._conectar() as conexion:
            conexion.execute("UPDATE cuentas SET rol = 'usuario' WHERE id = ?", (admin.id,))

    monkeypatch.setattr(gestor, "_exigir_admin", exigir_y_degradar)
    with pytest.raises(ErrorServidor) as fallo:
        gestor.accion_admin(admin, cuenta.correo, cuota_mb=5)
    assert fallo.value.codigo == 403
    assert gestor.cuenta_por_correo(cuenta.correo).cuota_mb == 0


def test_json_duplicadas_content_type_caja_y_mas_json(tmp_path):
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/x.db"))
    cliente = TestClient(crear_app(servicio), raise_server_exceptions=False)
    for tipo in ("Application/JSON; charset=utf-8", "application/vnd.etlmaster+json"):
        respuesta = cliente.post(
            "/api/proyectos",
            content=b'{"nombre": "P", "nombre": "Q"}',
            headers={"content-type": tipo},
        )
        assert respuesta.status_code == 422, (tipo, respuesta.text)
    assert servicio.listar_proyectos() == []


def test_forwarded_proto_solo_proxy_loopback_y_testserver_fuera_prod(tmp_path):
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/x.db"))
    app = crear_app(servicio)
    # Cliente remoto fingiendo proxy HTTPS: no se le cree.
    remoto = TestClient(app, client=("203.0.113.9", 1234), raise_server_exceptions=False)
    respuesta = remoto.get(
        "/api/salud", headers={"host": "127.0.0.1", "x-forwarded-proto": "https"}
    )
    assert "strict-transport-security" not in respuesta.headers
    # Host testserver desde una IP real: fuera de producción.
    respuesta = remoto.get("/api/salud", headers={"host": "testserver"})
    assert respuesta.status_code == 403
    # Proxy en la misma máquina: sí se le cree.
    local = TestClient(app, client=("127.0.0.1", 1234), raise_server_exceptions=False)
    respuesta = local.get("/api/salud", headers={"host": "127.0.0.1", "x-forwarded-proto": "https"})
    assert respuesta.headers.get("strict-transport-security", "").startswith("max-age=")


def test_cuota_ejemplo_y_plantilla(gestor):
    cliente = TestClient(crear_app(servidor=gestor), raise_server_exceptions=False)
    registro = cliente.post(
        "/api/cuenta/registro",
        json={"correo": "ana@empresa.es", "contrasena": "frase larga segura"},
    )
    csrf = registro.json()["csrf"]
    cuenta = gestor.cuenta_por_correo("ana@empresa.es")
    gestor.fijar_cuota_admin(cuenta, cuenta.correo, 1)
    # Cuenta ya sobre cuota: ni ejemplo ni plantilla pueden crear nada.
    relleno = gestor.carpeta_cuenta(cuenta.id) / "datos" / "relleno.bin"
    relleno.write_bytes(b"x" * (2 * 1024 * 1024))
    respuesta = cliente.post("/api/proyectos/ejemplo", headers={"x-csrf-token": csrf})
    assert respuesta.status_code == 413, respuesta.text
    plantillas = cliente.get("/api/plantillas").json()
    lista = plantillas if isinstance(plantillas, list) else plantillas.get("plantillas", [])
    assert lista, plantillas
    respuesta = cliente.post(
        "/api/proyectos/desde-plantilla",
        headers={"x-csrf-token": csrf},
        json={"plantilla_id": lista[0]["id"]},
    )
    assert respuesta.status_code == 413, respuesta.text
    assert cliente.get("/api/proyectos").json() == []


def test_programacion_historial_no_se_duplica_si_falla_guardar_tras_tocar(tmp_path, monkeypatch):
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    ahora = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/x.db")
    servicio = Servicio(repo, reloj=lambda: ahora)
    proyecto = servicio.crear_proyecto_ejemplo()
    # G1.1 (D4): la pasada trae las fuentes o no ejecuta; el ejemplo
    # declara su ruta vigilada sobre una copia temporal del CSV.
    ruta_ejemplo = tmp_path / "ventas_sucias.csv"
    ruta_ejemplo.write_bytes(
        (RAIZ / "src/etlmaster/examples/ventas_sucias.csv").read_bytes())
    fuente_ejemplo = servicio.repo.listar_fuentes(proyecto["id"])[0]
    servicio.declarar_ruta_vigilada(proyecto["id"], fuente_ejemplo.id, str(ruta_ejemplo))
    programacion = servicio.crear_programacion(
        proyecto["id"], {"nombre": "Diaria", "frecuencia": "diaria", "hora": "07:30"}
    )

    def guardar_roto(*_args, **_kwargs):
        raise RuntimeError("disco")

    monkeypatch.setattr(servicio, "_guardar_programacion_tras_tocar", guardar_roto)
    cerradas = servicio.revisar_programaciones(ahora + timedelta(days=1))
    assert len(cerradas) == 1, cerradas
    assert cerradas[0]["estado"] in ("terminada", "terminada_con_errores")
    historial = servicio.listar_programaciones(proyecto["id"])["programaciones"][0]["historial"]
    assert len(historial) == 1, historial
    assert programacion["id"] == historial[0]["programacion_id"]
    repo.cerrar()
