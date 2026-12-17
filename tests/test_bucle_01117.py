"""0.11.17: SSRF con IPv6 entre corchetes, secretos camelCase, CSV
español con coma en la columna, claves YAML que colisionan al
convertir, zona horaria inválida, cabecera XLSX grande como texto,
código R del banco que reproduce la pieza, unir según tipo, distintos
por representación, duplicadas al buscar, cuota sobre el .gz
descomprimido y búsqueda de plantillas con tope."""

import gzip
import io
import shutil
import subprocess
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio, _es_clave_sensible, _sin_secretos
from etlmaster.banco import codigo_r_generado
from etlmaster.dominio import PiezaBanco
from etlmaster.formatos import bytes_para_cuota, escribir_xlsx, leer_archivo_con_avisos
from etlmaster.fuentes_web import _redireccion_interna
from etlmaster.informes import calcular_informe
from etlmaster.nodos import ejecutar_accion
from etlmaster.persistencia import crear_repositorio
from etlmaster.plantillas import buscar_plantillas
from etlmaster.servidor import GestorServidor
from etlmaster.tipos import Columna, Tabla, clasificar_valor, detectar_tipos, encaja


def _tabla(columnas, filas):
    return Tabla([Columna(nombre, tipo) for nombre, tipo in columnas], filas)


def test_version():
    assert __version__ == "0.11.108"


# -- 1. SSRF: servidor IPv6 entre corchetes -----------------------------------


@pytest.mark.parametrize(
    "servidor", ["[::1]", "[::ffff:127.0.0.1]", "[fe80::1]", "[::1]:5432", "::1"]
)
def test_servidor_ipv6_interno_entre_corchetes(servidor):
    assert _redireccion_interna(servidor, resolver=False) is True


def test_probar_base_datos_servidor_rechaza_ipv6_interna(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/x.db"), modo_servidor=True)
    for servidor in ("[::1]", "[::ffff:127.0.0.1]", "[fe80::1]"):
        with pytest.raises(ValueError, match="red interna"):
            servicio.probar_base_datos(
                {"tipo": "postgres", "servidor": servidor, "base_datos": "x"}
            )


# -- 2. Secretos camelCase no viajan en el export ------------------------------


@pytest.mark.parametrize(
    "clave",
    ["accessToken", "clientSecret", "refreshToken", "claveApi", "claveAPI", "pwd"],
)
def test_clave_sensible_camel_case(clave):
    assert _es_clave_sensible(clave) is True


@pytest.mark.parametrize("clave", ["clave_principal", "pide_clave", "columnas_a_traer"])
def test_clave_no_sensible_se_conserva(clave):
    assert _es_clave_sensible(clave) is False


def test_sin_secretos_camel_case_y_cadena_conexion():
    detalle = {
        "accessToken": "secreto1",
        "clientSecret": "secreto2",
        "refreshToken": "secreto3",
        "claveApi": "secreto4",
        "pwd": "secreto5",
        "conexion": "Server=bd.ejemplo.es;accessToken=secreto6;Database=ventas",
        "direccion": "https://api.ejemplo.es/v1?accessToken=secreto7&pagina=2",
        "clave_principal": "cliente",
    }
    limpio = _sin_secretos(detalle)
    texto = str(limpio)
    assert "secreto" not in texto
    assert limpio["conexion"] == "Server=bd.ejemplo.es;Database=ventas"
    assert limpio["clave_principal"] == "cliente"
    assert "pagina=2" in limpio["direccion"]


# -- 3. CSV español con coma en el nombre de columna ---------------------------


def test_csv_punto_y_coma_con_coma_en_columna_y_decimal():
    columnas, filas, _ = leer_archivo_con_avisos(
        "ventas.csv",
        "Apellidos, nombre;Importe\nGarcía, Ana;100,50\nPérez, Luis;20,00\n".encode(),
    )
    assert columnas == ["Apellidos, nombre", "Importe"]
    assert filas[0] == {"Apellidos, nombre": "García, Ana", "Importe": "100,50"}


def test_txt_barra_con_coma_en_columna_y_decimal():
    columnas, filas, _ = leer_archivo_con_avisos(
        "ventas.txt",
        "Apellidos, nombre|Importe\nGarcía, Ana|100,50\n".encode(),
    )
    assert columnas == ["Apellidos, nombre", "Importe"]
    assert filas == [{"Apellidos, nombre": "García, Ana", "Importe": "100,50"}]


def test_csv_coma_real_no_se_rompe():
    columnas, filas, _ = leer_archivo_con_avisos(
        "ventas.csv", b"nombre,importe\nAna,100.50\nLuis,20.00\n"
    )
    assert columnas == ["nombre", "importe"]
    assert filas[1] == {"nombre": "Luis", "importe": "20.00"}


# -- 4. YAML: claves que colisionan al convertir -------------------------------


@pytest.mark.parametrize(
    "contenido",
    [
        b"- yes: 1\n  true: 2\n",
        b"- true: 1\n  1: 2\n",
        b"- 1: uno\n  1.0: dos\n",
        b"- nombre: Ana\n  datos:\n    yes: 1\n    true: 2\n",
    ],
)
def test_yaml_claves_que_colisionan_error_llano(contenido):
    with pytest.raises(ValueError, match="misma clave|repetida"):
        leer_archivo_con_avisos("datos.yaml", contenido)


def test_yaml_claves_distintas_siguen_valiendo():
    columnas, filas, _ = leer_archivo_con_avisos("datos.yaml", b"- yes: 1\n  nombre: Ana\n")
    assert filas[0]["nombre"] == "Ana"
    assert "True" in columnas


# -- 5. Fecha-hora con zona inválida -------------------------------------------


@pytest.mark.parametrize(
    "valor",
    [
        "12/11/2026 09:30+99:99",
        "12/11/2026 09:30+01:99",
        "2026-11-12T09:30+99:99",
        "2026-11-12T09:30+01:99",
        "2026-11-12 09:30+15:00",
    ],
)
def test_zona_invalida_es_texto_y_no_rompe(valor):
    assert clasificar_valor(valor) == "texto"
    assert encaja(valor, "fecha_hora") is False
    columnas = detectar_tipos(["cuando"], [{"cuando": valor}])
    assert columnas[0].tipo == "texto"


def test_zona_valida_sigue_siendo_fecha_hora():
    assert clasificar_valor("2026-11-12T09:30+01:00") == "fecha_hora"
    assert clasificar_valor("12/11/2026 09:30+14:00") == "fecha_hora"


# -- 6. XLSX grande: cabecera que empieza por «=» es texto ----------------------


def test_xlsx_grande_cabecera_igual_no_es_formula():
    tabla = _tabla(
        [("=SUMA", "texto"), ("n", "entero")],
        [{"=SUMA": "=1+1", "n": i} for i in range(5001)],
    )
    datos = escribir_xlsx(tabla)
    with zipfile.ZipFile(io.BytesIO(datos)) as libro:
        hoja = libro.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "<f>" not in hoja
    assert "=SUMA" in hoja


# -- 7. Código R del banco reproduce la pieza ----------------------------------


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


def test_r_porcentaje_total_denominador_toda_la_tabla(tmp_path):
    pieza = _pieza(
        "agrupar_resumir",
        {"agrupar": ["grupo"], "medida": "porcentaje_total", "campo_medida": "v"},
    )
    salida = _ejecutar_r(
        tmp_path,
        pieza,
        'datos <- data.frame(grupo = c("a", "a", "b"), v = c(30, 10, 60))',
        'cat(paste(resultado$grupo, resultado$valor, sep = "=", collapse = ","))',
    )
    assert salida == "a=40,b=60"


@pytest.mark.parametrize(
    ("medida", "datos_r", "esperado"),
    [
        (
            "distintos",
            'datos <- data.frame(grupo = c("a", "a", "a", "b"), v = c(1, 1, 2, 5))',
            "a=2,b=1",
        ),
        (
            "primero",
            'datos <- data.frame(grupo = c("a", "a", "b"), v = c("x", "y", "z"),'
            " stringsAsFactors = FALSE)",
            "a=x,b=z",
        ),
        (
            "ultimo",
            'datos <- data.frame(grupo = c("a", "a", "b"), v = c("x", "y", "z"),'
            " stringsAsFactors = FALSE)",
            "a=y,b=z",
        ),
        (
            "percentil_25",
            'datos <- data.frame(grupo = rep("a", 4), v = c(1, 2, 3, 4))',
            "a=1.75",
        ),
        (
            "percentil_75",
            'datos <- data.frame(grupo = rep("a", 4), v = c(1, 2, 3, 4))',
            "a=3.25",
        ),
        (
            "percentil_90",
            'datos <- data.frame(grupo = rep("a", 4), v = c(1, 2, 3, 4))',
            "a=3.7",
        ),
    ],
)
def test_r_agrupar_medidas_sin_unused_argument(tmp_path, medida, datos_r, esperado):
    pieza = _pieza(
        "agrupar_resumir",
        {"agrupar": ["grupo"], "medida": medida, "campo_medida": "v"},
    )
    salida = _ejecutar_r(
        tmp_path,
        pieza,
        datos_r,
        'cat(paste(resultado$Group.1, resultado$x, sep = "=", collapse = ","))',
    )
    assert salida == esperado


def test_r_filtrar_numerico_no_compara_como_texto(tmp_path):
    pieza = _pieza("filtrar", {"columna": "importe", "operador": "mayor", "valor": "100"})
    salida = _ejecutar_r(
        tmp_path,
        pieza,
        "datos <- data.frame(importe = c(9, 100, 101))",
        'cat(paste(resultado$importe, collapse = ","))',
    )
    assert salida == "101"


def test_r_filtrar_codigo_texto_sigue_como_texto(tmp_path):
    pieza = _pieza("filtrar", {"columna": "codigo", "operador": "igual", "valor": "1"})
    salida = _ejecutar_r(
        tmp_path,
        pieza,
        'datos <- data.frame(codigo = c("001", "1"), stringsAsFactors = FALSE)',
        'cat(paste(resultado$codigo, collapse = ","))',
    )
    assert salida == "1"


# -- 8. Unir según el tipo de la clave ------------------------------------------


def _unir(tipo_p, valores_p, tipo_s, valores_s):
    principal = _tabla([("k", tipo_p), ("a", "texto")], [{"k": v, "a": "x"} for v in valores_p])
    secundaria = _tabla([("k", tipo_s), ("b", "texto")], [{"k": v, "b": "y"} for v in valores_s])
    resultado = ejecutar_accion(
        "unir_tablas",
        {"clave_principal": "k", "clave_secundaria": "k"},
        [principal, secundaria],
    )
    return resultado.tabla.filas


@pytest.mark.parametrize(
    ("tipo", "valor_p", "valor_s"),
    [
        ("fecha_hora", "2026-11-12T10:00+01:00", "2026-11-12T09:00Z"),
        ("fecha", "05/02/2026", "2026-02-05"),
        ("email", "Ana@Ejemplo.es", "ana@ejemplo.es"),
        ("numero", "1.0", "01"),
    ],
)
def test_unir_empareja_segun_tipo(tipo, valor_p, valor_s):
    filas = _unir(tipo, [valor_p], tipo, [valor_s])
    assert filas[0]["b"] == "y"


def test_unir_clave_texto_001_no_empareja_con_1():
    filas = _unir("texto", ["001"], "texto", ["1"])
    assert filas[0]["b"] is None


# -- 9. Distintos cuenta valores, no representaciones ---------------------------


def test_distintos_numero_representaciones_nodo_e_informe():
    tabla = _tabla(
        [("g", "texto"), ("v", "numero")],
        [{"g": "a", "v": v} for v in ("1", "1.0", "01", "2")],
    )
    nodo = ejecutar_accion(
        "agrupar_resumir",
        {"agrupar": ["g"], "medidas": [{"campo": "v", "medida": "distintos"}]},
        [tabla],
    )
    assert nodo.tabla.filas[0]["distintos de v"] == 2
    informe, _, _ = calcular_informe(tabla, ("g",), "distintos", "v")
    assert informe.filas[0]["valores distintos de v"] == 2


def test_distintos_texto_001_y_1_son_dos():
    tabla = _tabla(
        [("g", "texto"), ("v", "texto")],
        [{"g": "a", "v": v} for v in ("001", "1")],
    )
    informe, _, _ = calcular_informe(tabla, ("g",), "distintos", "v")
    assert informe.filas[0]["valores distintos de v"] == 2


# -- 10. Buscar en otra tabla avisa de la clave duplicada ------------------------


def test_buscar_en_otra_clave_duplicada_avisa_con_cuenta():
    principal = _tabla([("k", "texto")], [{"k": "1"}, {"k": "2"}])
    secundaria = _tabla(
        [("k", "texto"), ("b", "texto")],
        [{"k": "1", "b": "x"}, {"k": "1", "b": "y"}, {"k": "2", "b": "z"}],
    )
    resultado = ejecutar_accion(
        "buscar_en_otra",
        {
            "clave_principal": "k",
            "clave_secundaria": "k",
            "columnas_a_traer": ["b"],
        },
        [principal, secundaria],
    )
    assert resultado.tabla.filas[0]["b"] == "x"
    assert any("De las 3 filas" in aviso and "1 no se ha traído por clave repetida" in aviso for aviso in resultado.avisos)


# -- 11. Cuota sobre el .gz descomprimido ---------------------------------------


def test_bytes_para_cuota_cuenta_descomprimido():
    crudo = b"k;v\n" + b"a;1234567890\n" * 100_000
    comprimido = gzip.compress(crudo)
    assert len(comprimido) < len(crudo) // 10
    assert bytes_para_cuota("datos.csv.gz", comprimido) == len(crudo)
    assert bytes_para_cuota("datos.csv", crudo) == len(crudo)
    assert bytes_para_cuota("datos.csv.gz", b"no es gz") == len(b"no es gz")


def test_cuota_rechaza_csv_gz_que_descomprime_por_encima(tmp_path):
    gestor = GestorServidor(tmp_path / "servidor", iniciar_programadores=False)
    try:
        cliente = TestClient(crear_app(servidor=gestor), raise_server_exceptions=False)
        registro = cliente.post(
            "/api/cuenta/registro",
            json={"correo": "ana@empresa.es", "contrasena": "frase larga segura"},
        )
        csrf = registro.json()["csrf"]
        cuenta = gestor.cuenta_por_correo("ana@empresa.es")
        gestor.fijar_cuota_admin(cuenta, cuenta.correo, 1)
        proyecto = cliente.post(
            "/api/proyectos", headers={"x-csrf-token": csrf}, json={"nombre": "P"}
        ).json()
        crudo = b"k;v\n" + b"a;1234567890\n" * 100_000  # 1,3 MB descomprimido
        respuesta = cliente.post(
            f"/api/proyectos/{proyecto['id']}/fuentes",
            headers={"x-csrf-token": csrf},
            files={"archivo": ("datos.csv.gz", gzip.compress(crudo), "application/gzip")},
        )
        assert respuesta.status_code == 413
    finally:
        for cuenta in gestor.todas_las_cuentas():
            gestor._descartar_servicio(cuenta.id)


# -- 12. Búsqueda de plantillas con tope ----------------------------------------


def test_buscar_plantillas_mil_tokens_no_tarda_ni_infla():
    texto = " ".join(f"palabra{i}" for i in range(1000))
    inicio = time.perf_counter()
    resultados = buscar_plantillas(texto)
    assert time.perf_counter() - inicio < 1.0
    assert resultados
    repetida = buscar_plantillas("facturas " * 1000)
    una_vez = buscar_plantillas("facturas")
    assert repetida[0]["puntos"] == una_vez[0]["puntos"]
    assert len(repetida[0]["motivo"]) < 200
