"""0.11.13: llegada sin pérdida silenciosa (claves duplicadas,
cabeceras renombradas y espacios HTML avisados), cuota al restaurar
por tamaño descomprimido y sinónimos del catálogo que daban cero."""

import io
import zipfile

import pytest

from etlmaster.formatos import leer_archivo_con_avisos
from etlmaster.servidor import ErrorServidor, GestorServidor

# -- Llegada: claves duplicadas no pierden un valor en silencio -------------


@pytest.mark.parametrize(
    ("nombre", "contenido"),
    [
        ("a.json", b'[{"a": 1, "a": 2}]'),
        ("a.json", b'{"datos": [{"a": 1}], "datos": [{"a": 9}]}'),
        ("a.jsonl", b'{"a": 1, "a": 2}\n'),
        ("a.yaml", b"- a: 1\n  a: 2\n"),
        ("a.yaml", b"datos:\n  - a: 1\n    a: 2\n"),
        # Claves distintas en YAML que al pasar a nombre de columna
        # colisionan: 1 y «1» no pueden quedarse en una sola columna.
        ("a.yaml", b"- 1: x\n  '1': y\n"),
        (
            "a.xml",
            b'<tabla><fila><columna nombre="a">1</columna>'
            b'<columna nombre="a">2</columna></fila></tabla>',
        ),
    ],
)
def test_clave_duplicada_se_rechaza_en_llano(nombre, contenido):
    with pytest.raises(ValueError, match="repetida|repetido"):
        leer_archivo_con_avisos(nombre, contenido)


def test_json_sin_duplicadas_sigue_cargando():
    columnas, filas, avisos = leer_archivo_con_avisos(
        "a.json", b'[{"a": 1, "b": 2}, {"a": 3, "b": 4}]'
    )
    assert columnas == ["a", "b"]
    assert filas == [{"a": 1, "b": 2}, {"a": 3, "b": 4}]
    assert avisos == []


# -- Llegada: cabeceras renombradas se avisan --------------------------------


def test_cabeceras_duplicadas_y_vacias_se_avisan_csv():
    columnas, filas, avisos = leer_archivo_con_avisos("a.csv", b"nombre,,nombre\nAna,x,Luis\n")
    assert columnas == ["nombre", "columna 2", "nombre (2)"]
    assert filas == [{"nombre": "Ana", "columna 2": "x", "nombre (2)": "Luis"}]
    assert any("nombre (2)" in aviso and "columna 2" in aviso for aviso in avisos)


def test_cabeceras_duplicadas_se_avisan_html_y_json():
    _, _, avisos = leer_archivo_con_avisos(
        "a.html",
        b"<table><tr><th>a</th><th>a</th></tr><tr><td>1</td><td>2</td></tr></table>",
    )
    assert any("a (2)" in aviso for aviso in avisos)
    columnas, _, avisos = leer_archivo_con_avisos("a.json", b'[{"": 1, "columna 1": 2}]')
    assert columnas == ["columna 1", "columna 1 (2)"]
    assert any("columna 1" in aviso for aviso in avisos)


def test_cabeceras_normales_no_avisan():
    _, _, avisos = leer_archivo_con_avisos("a.csv", b"nombre,importe\nAna,10\n")
    assert avisos == []


def test_html_espacios_extremos_recortados_se_avisan():
    columnas, filas, avisos = leer_archivo_con_avisos(
        "a.html",
        b"<table><tr><th>a</th></tr><tr><td>  con espacios  </td></tr>"
        b"<tr><td>normal</td></tr></table>",
    )
    assert filas[0]["a"] == "con espacios"
    assert any("espacios" in aviso for aviso in avisos)


# -- Servidor: la cuota manda sobre lo descomprimido al restaurar -----------


def test_restaurar_no_supera_cuota_con_zip_comprimido(tmp_path):
    gestor = GestorServidor(tmp_path / "servidor", iniciar_programadores=False)
    cuenta, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    copia = gestor.copia_cuenta(cuenta)
    # Misma copia válida, pero con 3 MB de ceros en datos/: el ZIP
    # comprimido sigue siendo pequeño y antes pasaba la cuota de 1 MB.
    salida = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(copia)) as entrada,
        zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as destino,
    ):
        for nombre in entrada.namelist():
            destino.writestr(nombre, entrada.read(nombre))
        destino.writestr("datos/relleno.bin", b"\0" * (3 * 1024 * 1024))
    assert len(salida.getvalue()) < 1024 * 1024
    gestor.fijar_cuota_admin(cuenta, cuenta.correo, 1)
    with pytest.raises(ErrorServidor) as fallo:
        gestor.restaurar_cuenta(cuenta, salida.getvalue(), max_bytes=100 * 1024 * 1024)
    assert fallo.value.codigo == 413
    assert "cuota" in str(fallo.value)
    # Sin cuota (0 = sin límite) la misma copia restaura bien.
    gestor.fijar_cuota_admin(cuenta, cuenta.correo, 0)
    gestor.restaurar_cuenta(cuenta, salida.getvalue(), max_bytes=100 * 1024 * 1024)


# -- Catálogo: palabras de negocio que daban cero resultados -----------------


def test_buscar_catalogo_sinonimos_de_negocio():
    from etlmaster.catalogo_fase2 import buscar_catalogo

    casos = (
        ("impagados", "Cobros e impagos"),
        ("morosos", "Cobros e impagos"),
        ("conciliación bancaria", "Conciliar banco con facturas"),
        ("salarios", "Horas por empleado y centro"),
        ("beneficio", "Rendimiento por unidad"),
        ("teléfonos", "Quitar repetidos y filas imposibles"),
        ("fusionar archivos", "Juntar dos archivos por una columna común"),
        ("tildes", "Unificar nombres escritos de varias formas"),
        ("cumpleaños", "Calcular con fechas (días entre, sumar meses)"),
        ("edades", "Calcular con fechas (días entre, sumar meses)"),
        ("proveedores", "Vencimientos por urgencia"),
    )
    for texto, esperado in casos:
        nombres = [r["nombre"] for r in buscar_catalogo(texto)]
        assert esperado in nombres[:5], (texto, nombres[:5])
    # El nombre exacto sigue mandando.
    assert buscar_catalogo("Cobros e impagos")[0]["nombre"] == "Cobros e impagos"


def test_version_01113():
    from etlmaster import __version__

    assert __version__ == "0.11.101"
