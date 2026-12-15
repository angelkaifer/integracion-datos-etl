"""Correcciones C1-C4 de «Comprobar datos» y «Comprobar R».

C1: una o más comprobaciones para uno o más datos, con marca o error
por comprobación y avisos cuyas cuentas cuadran.
C2: formato libre con subtexto de expresión regular y guía en
Ajustes y ayuda, con sus ejemplos ejecutados.
C3: sin casilla «elegir formato concreto»: los 15 formatos exactos
viven en el cajón de su tipo, con paréntesis y ejemplo, y el guardado
antiguo juzga igual.
C4: «Comprobar R» da feedback junto al botón.
"""

from pathlib import Path

import pytest

from etlmaster.nodos import _comprobar_datos, accion_por_id
from etlmaster.tipos import Columna, Tabla

INTERFAZ = (Path(__file__).parent.parent / "src" / "etlmaster" / "interfaz.html").read_text(
    encoding="utf-8"
)


def _tabla_dni_correo() -> Tabla:
    return Tabla(
        (Columna("dni", "texto"), Columna("correo", "texto")),
        [
            {"dni": "12345678Z", "correo": "ana@ejemplo.es"},
            {"dni": "12345678A", "correo": "no-es-correo"},
            {"dni": None, "correo": "luis@ejemplo.es"},
            {"dni": "87654321X", "correo": None},
        ],
    )


def _opciones() -> dict:
    datos = accion_por_id("comprobar_datos")
    parametro = next(p for p in datos["parametros"] if p["clave"] == "comprobaciones")
    return {o["valor"]: o["etiqueta"] for o in parametro["opciones"]}


# --- C1: 1 o más comprobaciones para 1 o más datos ---------------------


def test_c1_dos_comprobaciones_dos_datos_marcando_cuentas_cuadran():
    resultado = _comprobar_datos(
        {
            "comprobaciones": [
                {"columna": "dni", "comprobacion": "dni"},
                {"columna": "correo", "comprobacion": "correo"},
            ],
            "modo": "marcar",
        },
        [_tabla_dni_correo()],
    )
    assert resultado.tabla.nombres() == [
        "dni",
        "correo",
        "dni es válido",
        "correo es válido",
    ]
    assert [f["dni es válido"] for f in resultado.tabla.filas] == [
        True,
        False,
        None,
        True,
    ]
    assert [f["correo es válido"] for f in resultado.tabla.filas] == [
        True,
        False,
        True,
        None,
    ]
    assert resultado.filas_error == ()
    # Por comprobación: 2 valen + 1 no vale + 1 vacía = 4 filas.
    assert resultado.avisos == (
        "Comprobación 1, «dni» como un DNI válido (8 cifras y letra, "
        "como 12345678Z): de 4 filas, 2 valen, 1 no vale y 1 está "
        "vacía (las vacías no cuentan como error).",
        "Comprobación 2, «correo» como un correo válido "
        "(nombre@dominio.es): de 4 filas, 2 valen, 1 no vale y 1 "
        "está vacía (las vacías no cuentan como error).",
    )


def test_c1_dos_comprobaciones_a_error_motivo_por_comprobacion():
    resultado = _comprobar_datos(
        {
            "comprobaciones": [
                {"columna": "dni", "comprobacion": "dni"},
                {"columna": "correo", "comprobacion": "correo"},
            ],
            "modo": "error",
        },
        [_tabla_dni_correo()],
    )
    # Solo la fila que incumple las dos va a error; las vacías no apartan.
    assert len(resultado.tabla.filas) == 3
    assert len(resultado.filas_error) == 1
    error = resultado.filas_error[0]
    assert error.columnas_malas == ("dni", "correo")
    assert "«dni» vale «12345678A»" in error.motivo
    assert "«correo» vale «no-es-correo»" in error.motivo
    assert resultado.avisos[-1] == (
        "1 de 4 filas ha ido a la salida de error por estas comprobaciones."
    )


def test_c1_dos_comprobaciones_sobre_el_mismo_dato():
    tabla = Tabla(
        (Columna("dni", "texto"),),
        [{"dni": "12345678Z"}, {"dni": "12345678A"}, {"dni": "123"}],
    )
    resultado = _comprobar_datos(
        {
            "comprobaciones": [
                {"columna": "dni", "comprobacion": "dni"},
                {
                    "columna": "dni",
                    "comprobacion": "formato_libre",
                    "patron_libre": r"\d{8}[A-Z]",
                },
            ],
            "modo": "marcar",
        },
        [tabla],
    )
    assert [f["dni es válido"] for f in resultado.tabla.filas] == [
        True,
        False,
        False,
    ]
    # La segunda marca no pisa la primera.
    assert [f["dni es válido (2)"] for f in resultado.tabla.filas] == [
        True,
        True,
        False,
    ]


def test_c1_guardado_singular_sigue_juzgando_igual():
    resultado = _comprobar_datos(
        {
            "columna": "dni",
            "comprobacion": "dni",
            "modo": "marcar",
            "nueva_columna": "dni bueno",
        },
        [_tabla_dni_correo()],
    )
    assert [f["dni bueno"] for f in resultado.tabla.filas] == [
        True,
        False,
        None,
        True,
    ]


def test_c1_lista_invalida_error_llano_no_silencio():
    tabla = _tabla_dni_correo()
    with pytest.raises(ValueError, match="al menos una comprobación"):
        _comprobar_datos({"comprobaciones": [], "modo": "marcar"}, [tabla])
    with pytest.raises(ValueError, match="Elige qué comprobar"):
        _comprobar_datos(
            {
                "comprobaciones": [{"columna": "dni", "comprobacion": "inventada"}],
                "modo": "marcar",
            },
            [tabla],
        )
    with pytest.raises(ValueError, match="repite otra igual"):
        _comprobar_datos(
            {
                "comprobaciones": [
                    {"columna": "dni", "comprobacion": "dni"},
                    {"columna": "dni", "comprobacion": "dni"},
                ],
                "modo": "marcar",
            },
            [tabla],
        )
    with pytest.raises(ValueError, match="no existe en la tabla"):
        _comprobar_datos(
            {
                "comprobaciones": [{"columna": "telefono", "comprobacion": "telefono_es"}],
                "modo": "marcar",
            },
            [tabla],
        )


def test_c1_editor_lista_en_interfaz_con_migracion_al_abrir():
    assert '"comprobaciones_datos"' in INTERFAZ
    assert "filaComprobacionDatosHtml" in INTERFAZ
    assert "＋ Añadir otra comprobación" in INTERFAZ
    assert "comprobacionDatosNormalizada" in INTERFAZ
    # Al guardar, las claves singulares antiguas desaparecen.
    assert "delete parametros.formato_elegido" in INTERFAZ
    assert "delete parametros.comprobacion" in INTERFAZ


# --- C3: formatos exactos en el cajón de su tipo ------------------------

# (valor guardado antiguo, valor nuevo, bueno, malo)
_FORMATOS_15 = [
    ("fecha_dd/mm/aaaa", "fecha_dd_mm_aaaa", "31/12/2026", "2026-12-31"),
    ("fecha_aaaa-mm-dd", "fecha_aaaa_mm_dd", "2026-12-31", "31/12/2026"),
    ("fecha_con_hora", "fecha_con_hora", "31/12/2026 09:30", "31/12/2026"),
    ("numero_es", "numero_es", "1.234,56", "1,234.56"),
    ("numero_en", "numero_en", "1,234.56", "1.234,56"),
    ("numero_porcentaje", "numero_porcentaje", "28,5 %", "28,5"),
    ("numero_moneda", "numero_moneda", "1.234,56 €", "1.234,56"),
    ("texto_mayusculas", "texto_mayusculas", "SEVILLA", "Sevilla"),
    ("texto_minusculas", "texto_minusculas", "sevilla", "Sevilla"),
    ("texto_titulo", "texto_titulo", "Sevilla Norte", "sevilla norte"),
    ("hora_hh:mm", "hora_hh_mm", "09:30", "9:30"),
    ("hora_hh:mm:ss", "hora_hh_mm_ss", "09:30:05", "09:30"),
    ("bool_si_no", "bool_si_no", "sí", "true"),
    ("bool_true_false", "bool_true_false", "true", "sí"),
    ("bool_1_0", "bool_1_0", "1", "sí"),
]


def test_c3_sin_casilla_y_15_exactos_con_parentesis_y_ejemplo():
    datos = accion_por_id("comprobar_datos")
    claves = [p["clave"] for p in datos["parametros"]]
    assert claves == ["comprobaciones", "modo"]
    opciones = _opciones()
    assert "formato_concreto" not in opciones
    # Sin duplicados exactos en el cajón.
    assert len(opciones) == len(set(opciones))
    for _viejo, nuevo, bueno, _malo in _FORMATOS_15:
        etiqueta = opciones[nuevo]
        assert "(" in etiqueta and ")" in etiqueta, etiqueta
        # La presentación lleva su ejemplo visible.
        assert bueno.split()[0].strip("«»") in etiqueta or "como" in etiqueta


@pytest.mark.parametrize("viejo,nuevo,bueno,malo", _FORMATOS_15)
def test_c3_guardado_antiguo_juzga_igual_que_el_nuevo(viejo, nuevo, bueno, malo):
    tabla = Tabla(
        (Columna("valor", "texto"),),
        [{"valor": bueno}, {"valor": malo}, {"valor": None}],
    )
    antiguo = _comprobar_datos(
        {
            "columna": "valor",
            "comprobacion": "formato_concreto",
            "formato_elegido": viejo,
            "modo": "marcar",
        },
        [tabla],
    )
    nuevo_resultado = _comprobar_datos(
        {
            "comprobaciones": [{"columna": "valor", "comprobacion": nuevo}],
            "modo": "marcar",
        },
        [tabla],
    )
    marcas_antiguo = [f["valor es válido"] for f in antiguo.tabla.filas]
    assert marcas_antiguo == [True, False, None]
    assert marcas_antiguo == [f["valor es válido"] for f in nuevo_resultado.tabla.filas]


def test_c3_dinamico_por_tipo_en_interfaz():
    # Cada exacto aparece en el cajón de su tipo y la casilla no queda.
    assert (
        "formato_concreto" not in INTERFAZ.split("const COMPROBACIONES_POR_TIPO")[1].split("};")[0]
    )
    for fragmento in (
        'fecha: ["fecha", "fecha_dd_mm_aaaa", "fecha_aaaa_mm_dd"',
        'numero: ["numero", "entero", "numero_es", "numero_en"',
        '"numero_porcentaje", "numero_moneda"',
        'hora: ["hora", "hora_hh_mm", "hora_hh_mm_ss"',
        'si_no: ["si_no", "bool_si_no", "bool_true_false", "bool_1_0"',
    ):
        assert fragmento in INTERFAZ


# --- C2: formato libre, subtexto y guía ---------------------------------


def test_c2_subtexto_formato_libre_dice_la_expresion():
    etiqueta = _opciones()["formato_libre"]
    assert "expresión regular" in etiqueta
    assert r"\d" in etiqueta and "{5}" in etiqueta
    assert "41001" in etiqueta
    # Y junto al campo del patrón, con remisión a la guía.
    assert "Patrón del formato libre (expresión regular)" in INTERFAZ
    assert "Cómo se anota un formato libre" in INTERFAZ


def test_c2_guia_en_ajustes_y_ayuda_con_simbolos_y_error_llano():
    for fragmento in (
        "Cómo se anota un formato libre (expresión regular)",
        r"<code>\d</code>",
        "<code>[A-Z]</code>",
        "<code>{5}</code>",
        "<code>{2,4}</code>",
        "<code>+</code>",
        "<code>(AB|CD)</code>",
        "Si el patrón no se entiende",
        "ningún dato se",
    ):
        assert fragmento in INTERFAZ


@pytest.mark.parametrize(
    "patron,bueno,malo",
    [
        (r"\d{5}", "41001", "4100"),
        (r"\d{5}", "41001", "41001A"),
        (r"[A-Z]{2}-\d{4}", "AB-1234", "ab-1234"),
        (r"[A-Z]{2}-\d{4}", "AB-1234", "AB1234"),
        (r"\d{2}/\d{2}/\d{4}", "31/12/2026", "31-12-2026"),
        (r"[A-Z][a-z]+", "Sevilla", "SEVILLA"),
    ],
)
def test_c2_ejemplos_de_la_guia_ejecutados(patron, bueno, malo):
    tabla = Tabla(
        (Columna("valor", "texto"),),
        [{"valor": bueno}, {"valor": malo}],
    )
    resultado = _comprobar_datos(
        {
            "comprobaciones": [
                {
                    "columna": "valor",
                    "comprobacion": "formato_libre",
                    "patron_libre": patron,
                }
            ],
            "modo": "marcar",
        },
        [tabla],
    )
    assert [f["valor es válido"] for f in resultado.tabla.filas] == [True, False]
    # El ejemplo está de verdad en la guía de Ajustes y ayuda.
    assert patron in INTERFAZ


def test_c2_patron_invalido_error_en_llano_con_guia():
    tabla = Tabla((Columna("valor", "texto"),), [{"valor": "41001"}])
    with pytest.raises(ValueError, match="Ajustes y ayuda"):
        _comprobar_datos(
            {
                "comprobaciones": [
                    {
                        "columna": "valor",
                        "comprobacion": "formato_libre",
                        "patron_libre": "[A-Z",
                    }
                ],
                "modo": "marcar",
            },
            [tabla],
        )
    with pytest.raises(ValueError, match="escribe el patrón"):
        _comprobar_datos(
            {
                "comprobaciones": [{"columna": "valor", "comprobacion": "formato_libre"}],
                "modo": "marcar",
            },
            [tabla],
        )


# --- C4: feedback de «Comprobar R» junto al botón ------------------------


def test_c4_feedback_junto_al_boton_comprobando_y_resultado():
    assert "function feedbackComprobarR(boton, texto)" in INTERFAZ
    assert 'feedbackComprobarR(boton, "Comprobando si R está en este equipo…")' in INTERFAZ
    assert "estado-comprobar-r" in INTERFAZ
    assert 'aviso.setAttribute("role", "status")' in INTERFAZ
    # El resultado se pinta al final, tras repintar banco/informes, y
    # si el aviso se recogió (R listo) se deja donde estaba, visible.
    cuerpo = INTERFAZ.split("async function comprobarRDesdeAviso")[1].split(
        'document.addEventListener("click"'
    )[0]
    assert cuerpo.index("refrescarTrasComprobarR") < cuerpo.index(
        "feedbackComprobarR(boton, textoFinal)"
    )
    assert "R listo en este equipo" in cuerpo
    assert "Todavía falta R" in cuerpo
    assert "No se ha podido comprobar R" in cuerpo


@pytest.mark.parametrize(
    "patron",
    ["[A-Z", r"\d{2,1}", "(AB|CD", "*abc", "a**", "[z-a]"],
)
def test_c2_patron_invalido_sin_resto_tecnico_en_ingles(patron):
    # QA ciega C2 (baja): el error era llano pero incluía el mensaje
    # técnico en inglés de Python («unterminated character set…»).
    tabla = Tabla((Columna("valor", "texto"),), [{"valor": "41001"}])
    with pytest.raises(ValueError) as excinfo:
        _comprobar_datos(
            {
                "comprobaciones": [
                    {
                        "columna": "valor",
                        "comprobacion": "formato_libre",
                        "patron_libre": patron,
                    }
                ],
                "modo": "marcar",
            },
            [tabla],
        )
    texto = str(excinfo.value)
    for resto in (
        "unterminated",
        "missing",
        "unbalanced",
        "nothing to repeat",
        "multiple repeat",
        "min repeat greater than max repeat",
        "bad character range",
        "at position",
    ):
        assert resto not in texto
    # Todo en llano: patrón, columna, qué revisar, ejemplo y guía.
    assert f"«{patron}»" in texto
    assert "«valor»" in texto
    assert "corchetes" in texto and "llaves" in texto and "paréntesis" in texto
    assert r"\d{5}" in texto
    assert "Ajustes y ayuda" in texto
    assert "Cómo se anota un formato libre" in texto
