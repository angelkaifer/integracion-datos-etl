"""Correcciones 0.11.42: nodos separados, Partir y R sin instalador."""

from pathlib import Path

from etlmaster.nodos import _comprobar_calidad, _comprobar_datos, accion_por_id
from etlmaster.r_externo import MotorRscript
from etlmaster.tipos import Columna, Tabla

INTERFAZ = (Path(__file__).parent.parent / "src" / "etlmaster" / "interfaz.html").read_text(
    encoding="utf-8"
)


def test_dos_nodos_diferenciados_sin_referenciarse():
    datos = accion_por_id("comprobar_datos")
    calidad = accion_por_id("comprobar_calidad")
    assert not datos.get("retirada")
    assert datos["nombre"] == "Comprobar datos"
    assert calidad["nombre"] == "Comprobar calidad"
    assert "Comprobar calidad" not in datos["descripcion"]
    assert "Comprobar datos" not in calidad["descripcion"]
    # C1: 1 o más comprobaciones para 1 o más datos: el parámetro
    # es la lista «comprobaciones», ya no el singular.
    assert "comprobacion" not in {p["clave"] for p in datos["parametros"]}
    opciones = {
        o["valor"]: o["etiqueta"]
        for p in datos["parametros"]
        if p["clave"] == "comprobaciones"
        for o in p["opciones"]
    }
    assert opciones
    for clave in (
        "texto",
        "entero",
        "numero",
        "fecha",
        "hora",
        "si_no",
        "dni",
        "correo",
        "telefono",
        "telefono_es",
        "formato_libre",
    ):
        assert clave in opciones
    assert "12345678Z" in opciones["dni"]
    assert "612 345 678" in opciones["telefono_es"]
    assert "+34" in opciones["telefono"]


def test_comprobar_datos_dinamico_por_tipo_y_formato_libre():
    tabla = Tabla(
        (Columna("valor", "texto"),),
        [{"valor": "1234"}, {"valor": "12,5"}, {"valor": "abc"}],
    )
    entero = _comprobar_datos(
        {"columna": "valor", "comprobacion": "entero", "modo": "marcar"}, [tabla]
    )
    assert [f["valor es válido"] for f in entero.tabla.filas] == [True, False, False]
    libre = _comprobar_datos(
        {
            "columna": "valor",
            "comprobacion": "formato_libre",
            "patron_libre": r"[a-z]{3}",
            "modo": "marcar",
        },
        [tabla],
    )
    assert [f["valor es válido"] for f in libre.tabla.filas] == [False, False, True]


def test_calidad_entre_columnas_condicional_y_severidad():
    tabla = Tabla(
        (
            Columna("inicio", "fecha"),
            Columna("fin", "fecha"),
            Columna("estado", "texto"),
            Columna("pago", "fecha"),
        ),
        [
            {"inicio": "2026-01-02", "fin": "2026-01-01", "estado": "pendiente", "pago": None},
            {"inicio": "2026-01-01", "fin": "2026-01-02", "estado": "pagada", "pago": None},
        ],
    )
    resultado = _comprobar_calidad(
        {
            "reglas_calidad": [
                {
                    "columna": "fin",
                    "regla": "comparar_columna",
                    "valor": "inicio",
                    "valor2": "mayor_igual",
                },
                {
                    "columna": "pago",
                    "regla": "obligatorio_si",
                    "valor": "estado",
                    "valor2": "pagada",
                    "severidad": "aviso",
                },
            ],
            "modo": "error",
        },
        [tabla],
    )
    assert len(resultado.tabla.filas) == 1  # la de aviso se queda
    assert len(resultado.filas_error) == 1
    assert any("solo reglas de aviso" in aviso for aviso in resultado.avisos)


def test_partir_desde_plantilla_y_boton_ejemplo():
    assert "Partir desde una plantilla" in INTERFAZ
    assert INTERFAZ.count("Partir con un ejemplo") == 3
    assert 'class="enlace-boton"\n      id="boton-plantillas"' not in INTERFAZ
    assert "Ejemplo con datos ficticios" not in INTERFAZ


def test_sin_instalador_automatico_r():
    assert not hasattr(MotorRscript, "instalar_r")
    assert not hasattr(MotorRscript, "iniciar_instalacion_r")
    fuente = Path(__file__).parent.parent / "src" / "etlmaster"
    for nombre in ("r_externo.py", "banco.py", "api.py", "aplicacion.py"):
        texto = (fuente / nombre).read_text(encoding="utf-8")
        assert "Instalación automática de R" not in texto
    assert "https://cran.r-project.org/bin/windows/base/" in INTERFAZ
    assert "Comprobar R" in INTERFAZ
