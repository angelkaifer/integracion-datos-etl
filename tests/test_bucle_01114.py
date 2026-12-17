"""0.11.14: claves JSON duplicadas fuera de la llegada (importar
proyecto, manifiesto de copia, opciones de lectura y parámetros de
nodo), «sumar» sin valores no inventa un cero, límites de Excel al
exportar XLSX y filas de PDF más altas que una página."""

import io
import re
import zipfile

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.formatos import escribir_pdf, escribir_xlsx, leer_archivo_con_avisos
from etlmaster.informes import calcular_informe
from etlmaster.persistencia import crear_repositorio
from etlmaster.servidor import ErrorServidor, GestorServidor
from etlmaster.tipos import Columna, Tabla


def _servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/s.db")
    return Servicio(repo)


# -- Claves duplicadas: importar proyecto .etlmaster -------------------------


@pytest.mark.parametrize(
    "contenido",
    [
        # Raíz: dos «formato» y dos «nombre», uno taparía al otro.
        b'{"formato": "etlmaster-proyecto", "version": 5,'
        b' "proyecto": {"nombre": "Primero", "nombre": "Segundo"}}',
        # Anidada en una fila con datos: un valor taparía al otro.
        b'{"formato": "etlmaster-proyecto", "version": 5, "con_datos": true,'
        b' "proyecto": {"nombre": "Con datos"},'
        b' "fuentes": [{"clave": "f1", "nombre": "ventas",'
        b' "columnas": [{"nombre": "importe", "tipo": "numero"}],'
        b' "cargas": [{"filas": [{"importe": 1, "importe": 2}]}]}]}',
    ],
)
def test_importar_proyecto_clave_duplicada_se_rechaza(tmp_path, contenido):
    servicio = _servicio(tmp_path)
    with pytest.raises(ValueError, match="repetida") as fallo:
        servicio.importar_proyecto(contenido)
    assert "No se ha importado nada" in str(fallo.value)
    assert servicio.listar_proyectos() == []


def test_importar_proyecto_sin_duplicadas_sigue_funcionando(tmp_path):
    servicio = _servicio(tmp_path)
    contenido = b'{"formato": "etlmaster-proyecto", "version": 5, "proyecto": {"nombre": "Limpio"}}'
    servicio.importar_proyecto(contenido)
    assert [p["nombre"] for p in servicio.listar_proyectos()] == ["Limpio"]


# -- Claves duplicadas: manifiesto de la copia de cuenta ---------------------


def test_restaurar_manifiesto_clave_duplicada_se_rechaza(tmp_path):
    gestor = GestorServidor(tmp_path / "servidor", iniciar_programadores=False)
    cuenta, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    gestor.servicio_de(cuenta).crear_proyecto("Intacto", "")
    copia = gestor.copia_cuenta(cuenta)
    salida = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(copia)) as entrada,
        zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as destino,
    ):
        for nombre in entrada.namelist():
            datos = entrada.read(nombre)
            if nombre == "manifiesto.json":
                texto = datos.decode("utf-8")
                # Segunda «correo» idéntica: antes se quedaba con la
                # última sin decir nada.
                datos = texto.replace(
                    '"correo":', '"correo": "admin@empresa.es", "correo":', 1
                ).encode("utf-8")
            destino.writestr(nombre, datos)
    with pytest.raises(ErrorServidor) as fallo:
        gestor.restaurar_cuenta(cuenta, salida.getvalue(), max_bytes=100 * 1024 * 1024)
    assert fallo.value.codigo == 422
    assert "correo" in str(fallo.value) and "repetida" in str(fallo.value)
    # Sin tocar nada: el proyecto sigue ahí.
    nombres = [p["nombre"] for p in gestor.servicio_de(cuenta).listar_proyectos()]
    assert nombres == ["Intacto"]


# -- Claves duplicadas: opciones de lectura y parámetros de nodo -------------


def test_opciones_lectura_clave_duplicada_se_rechaza():
    from etlmaster.api import _opciones_lectura

    with pytest.raises(ValueError, match="clave_json.*repetida|repetida.*clave_json"):
        _opciones_lectura('{"clave_json": "ventas", "clave_json": "compras"}')
    assert _opciones_lectura('{"clave_json": "ventas"}') == {"clave_json": "ventas"}


def test_modificar_valor_json_clave_duplicada_se_rechaza():
    from etlmaster.nodos import ejecutar_accion

    tabla = Tabla(
        (Columna("clave", "texto"), Columna("v", "numero"), Columna("otra", "numero")),
        [{"clave": "a", "v": 2, "otra": 100}, {"clave": "b", "v": 3, "otra": 200}],
    )
    with pytest.raises(ValueError, match="columna.*repetida|repetida.*columna"):
        ejecutar_accion(
            "modificar_valor",
            {
                "columna_clave": "clave",
                "operacion": "sumar",
                # Texto JSON del formulario genérico con «columna»
                # repetida: antes ganaba «otra» en silencio.
                "operandos": (
                    '[{"valor_clave": "a", "columna": "v", "columna": "otra"},'
                    ' {"valor_clave": "b", "columna": "v"}]'
                ),
                "columna_destino": "resultado",
            },
            [tabla],
        )


# -- Informes: «sumar» un grupo sin valores no es un cero --------------------


def test_sumar_grupo_sin_valores_queda_vacio_con_aviso():
    tabla = Tabla(
        (Columna("grupo", "texto"), Columna("importe", "numero")),
        [
            {"grupo": "a", "importe": None},
            {"grupo": "a", "importe": ""},
            {"grupo": "b", "importe": 5},
            {"grupo": "c", "importe": 0},
        ],
    )
    informe, avisos, total = calcular_informe(tabla, ("grupo",), "sumar", "importe")
    filas = {fila["grupo"]: fila["total de importe"] for fila in informe.filas}
    # «a» no tiene valores: vacío, no un 0 que parece un total real.
    # «c» suma cero de verdad y sigue siendo 0.
    assert filas == {"a": None, "b": 5, "c": 0}
    assert total == 5
    assert any("no tiene valores" in aviso for aviso in avisos)


def test_sumar_sin_ningun_valor_total_vacio():
    tabla = Tabla(
        (Columna("grupo", "texto"), Columna("importe", "numero")),
        [{"grupo": "a", "importe": None}],
    )
    informe, avisos, total = calcular_informe(tabla, ("grupo",), "sumar", "importe")
    assert informe.filas[0]["total de importe"] is None
    assert total is None
    assert avisos


# -- Salida XLSX: los límites de Excel no recortan en silencio ---------------


def test_xlsx_celda_mas_larga_que_excel_se_rechaza_en_llano():
    tabla = Tabla((Columna("nota", "texto"),), [{"nota": "x" * 40_000}])
    with pytest.raises(ValueError, match="nota") as fallo:
        escribir_xlsx(tabla)
    assert "32.767" in str(fallo.value)
    assert "CSV" in str(fallo.value)


def test_xlsx_celda_en_el_limite_sigue_saliendo_fiel():
    tabla = Tabla((Columna("nota", "texto"),), [{"nota": "x" * 32_767}])
    columnas, filas, _ = leer_archivo_con_avisos("a.xlsx", escribir_xlsx(tabla))
    assert columnas == ["nota"]
    assert filas[0]["nota"] == "x" * 32_767


def test_xlsx_mas_columnas_que_excel_se_rechaza_en_llano():
    columnas = tuple(Columna(f"c{indice}", "texto") for indice in range(16_385))
    tabla = Tabla(columnas, [{f"c{indice}": "v" for indice in range(16_385)}])
    with pytest.raises(ValueError, match="16.384"):
        escribir_xlsx(tabla)


def test_xlsx_mas_filas_que_excel_se_rechaza_en_llano():
    tabla = Tabla((Columna("a", "entero"),), [{"a": 1}] * 1_048_576)
    with pytest.raises(ValueError, match="1.048.576"):
        escribir_xlsx(tabla)


# -- PDF de informe: una fila más alta que la página no se sale --------------


def test_pdf_fila_muy_alta_se_parte_entre_paginas():
    tabla = Tabla(
        (Columna("grupo", "texto"), Columna("v", "numero")),
        [{"grupo": "palabra " * 2000, "v": 1}, {"grupo": "corto", "v": 2}],
    )
    pdf = escribir_pdf(tabla, "Informe")
    # Posición de cada texto dibujado, sin el pie «Página N de M» que
    # va a propósito bajo el margen.
    posiciones_y = [
        float(y)
        for y, texto in re.findall(rb"[\d.]+ (-?[\d.]+) Td \((.*?)\) Tj", pdf)
        if not texto.startswith(b"P")
    ]
    # Ningún contenido por debajo del margen inferior (42) ni fuera
    # de página: antes la fila larga llegaba a y=-1489.
    assert min(posiciones_y) >= 42
    # Y el texto entero sigue en el PDF: todas las «palabra» están.
    assert pdf.count(b"palabra") == 2000


def test_version_01114():
    from etlmaster import __version__

    assert __version__ == "0.11.121"
