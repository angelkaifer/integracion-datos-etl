"""Bucle contraste/mejoras 0.11.8: defectos encontrados con sondas.

- Catálogo: buscar el nombre exacto de una plantilla sectorial la
  devuelve primera, no una general que la menciona.
- Modificar valor: porcentaje de cambio mezclando porcentaje con
  número es ambiguo, como sumar.
- Servidor: manifiesto de copia que no es objeto y ZIP con entradas
  repetidas se rechazan en llano (422), el límite de registro cuenta
  también los intentos fallidos y no queda copia anterior tras
  restaurar bien.
- Formatos: el CSV/TSV propio conserva un espacio inicial de dato al
  volver a subirlo.
- Calidad: el resumen por regla habla en llano («sin repetidos»),
  no con el id interno («(unico)»).
"""

import io
import zipfile

import pytest

from etlmaster import formatos as fmt
from etlmaster.catalogo_fase2 import buscar_catalogo
from etlmaster.nodos import ejecutar_accion
from etlmaster.servidor import ErrorServidor, GestorServidor
from etlmaster.tipos import Columna, Tabla
from fabricas import hacer_tabla


def test_nombre_exacto_de_sectorial_manda_en_todos():
    for nombre in (
        "Cobros e impagos",
        "Conciliar banco con facturas",
        "Ventas y stock de tienda",
        "Cuotas pendientes por comunidad",
    ):
        assert buscar_catalogo(nombre, "")[0]["nombre"] == nombre
    # Sin acentos ni mayúsculas también, y el resto no cambia:
    # en «facturas» (sin nombre exacto) General sigue primero.
    assert buscar_catalogo("cobros e impagos", "")[0]["nombre"] == "Cobros e impagos"
    assert buscar_catalogo("facturas", "")[0]["tipo"] == "general"


def test_porcentaje_cambio_mezclado_ambiguo_rechazado():
    columnas = [("id", "texto"), ("a", "numero"), ("p", "porcentaje")]
    filas = [{"id": "1", "a": "100", "p": "10"}, {"id": "2", "a": "150", "p": "20"}]
    with pytest.raises(ValueError, match="ambiguo"):
        ejecutar_accion(
            "modificar_valor",
            {
                "columna_clave": "id",
                "operandos": [
                    {"valor_clave": "1", "columna": "p"},
                    {"valor_clave": "2", "columna": "a"},
                ],
                "operacion": "porcentaje_cambio",
                "columna_destino": "r",
            },
            [hacer_tabla(columnas, filas)],
        )
    # Porcentaje a porcentaje sigue valiendo: de 10 % a 20 % es +100 %.
    resultado = ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "id",
            "operandos": [
                {"valor_clave": "1", "columna": "p"},
                {"valor_clave": "2", "columna": "p"},
            ],
            "operacion": "porcentaje_cambio",
            "columna_destino": "r",
        },
        [hacer_tabla(columnas, filas)],
    )
    assert resultado.tabla.filas[0]["r"] in (100, "100", 100.0)


@pytest.mark.parametrize(
    ("escribir", "extension"), [(fmt.escribir_csv, "csv"), (fmt.escribir_tsv, "tsv")]
)
def test_csv_propio_conserva_espacio_inicial_al_reimportar(escribir, extension):
    tabla = Tabla(
        (Columna("id", "texto"), Columna("nombre", "texto")),
        [{"id": "1", "nombre": "  Ana  "}, {"id": "2", "nombre": "Luis"}],
    )
    _columnas, filas, _avisos = fmt.leer_archivo_con_avisos(f"x.{extension}", escribir(tabla))
    assert filas[0]["nombre"] == "  Ana  "
    assert filas[1]["nombre"] == "Luis"


def test_calidad_resumen_en_llano():
    tabla = hacer_tabla([("d", "texto")], [{"d": "a"}, {"d": "a"}])
    resultado = ejecutar_accion(
        "comprobar_calidad",
        {"reglas_calidad": [{"columna": "d", "regla": "unico"}]},
        [tabla],
    )
    assert any("«d» sin repetidos: 2" in aviso for aviso in resultado.avisos)
    assert not any("(unico)" in aviso for aviso in resultado.avisos)


def _gestor(tmp_path):
    return GestorServidor(tmp_path / "servidor", iniciar_programadores=False)


def test_registro_fallido_cuenta_para_el_limite(tmp_path):
    gestor = _gestor(tmp_path)
    gestor.registrar("ana@empresa.es", "frase larga segura", "1.2.3.4")
    codigos = []
    for _ in range(25):
        try:
            gestor.registrar("ana@empresa.es", "otra frase larga", "1.2.3.4")
        except ErrorServidor as exc:
            codigos.append(exc.codigo)
    assert 429 in codigos


def test_restaurar_manifiesto_no_objeto_y_zip_duplicado_en_llano(tmp_path):
    gestor = _gestor(tmp_path)
    cuenta, _token = gestor.registrar("ana@empresa.es", "frase larga segura", "1.2.3.4")
    copia = gestor.copia_cuenta(cuenta)

    bufer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(copia)) as zin, zipfile.ZipFile(bufer, "w") as zout:
        for nombre in zin.namelist():
            zout.writestr(nombre, b"[1, 2]" if nombre == "manifiesto.json" else zin.read(nombre))
    with pytest.raises(ErrorServidor) as excinfo:
        gestor.restaurar_cuenta(cuenta, bufer.getvalue(), max_bytes=10_000_000)
    assert excinfo.value.codigo == 422

    bufer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(copia)) as zin, zipfile.ZipFile(bufer, "w") as zout:
        for nombre in zin.namelist():
            zout.writestr(nombre, zin.read(nombre))
        zout.writestr("datos/extra.txt", "hola")
        zout.writestr("datos/extra.txt", "adios")
    with pytest.raises(ErrorServidor) as excinfo:
        gestor.restaurar_cuenta(cuenta, bufer.getvalue(), max_bytes=10_000_000)
    assert excinfo.value.codigo == 422

    # Restaurar bien no deja la base anterior en la carpeta.
    gestor.restaurar_cuenta(cuenta, copia, max_bytes=10_000_000)
    carpeta = gestor.carpeta_cuenta(cuenta.id)
    assert not (carpeta / "etlmaster.db.antes-de-restaurar").exists()


def test_sesion_y_login_con_tipos_raros_no_revientan(tmp_path):
    gestor = _gestor(tmp_path)
    gestor.registrar("ana@empresa.es", "frase larga segura", "1.2.3.4")
    assert gestor.cuenta_de_sesion(123) is None
    gestor.cerrar_sesion(123)
    with pytest.raises(ErrorServidor) as excinfo:
        gestor.iniciar_sesion("ana@empresa.es", 12345, "9.9.9.9")
    assert excinfo.value.codigo == 401
