"""Puntos de Angel tras QA (0.11.3): render/interacción y backend.

Checklist: 1 banco 30/33 usable, 2 catálogo emergente cuadrado,
3 aviso R en cabecera, 4 Modificar valor por clave calculando,
5 validaciones por tipo/formato.
"""

from pathlib import Path

from etlmaster.banco import CATALOGO_PIEZAS
from etlmaster.banco_fase2 import (
    CATALOGO_PIEZAS_FASE2,
    COMODINES_FASE2,
    VARIANTES_FASE2,
    codigo_r_fase2,
)
from etlmaster.nodos import accion_por_id, ejecutar_accion
from etlmaster.tipos import Columna, Tabla

HTML = (
    Path(__file__).parent.parent / "src" / "etlmaster" / "interfaz.html"
).read_text(encoding="utf-8")


def test_banco_30_de_33_cubiertas_sin_no_disponibles():
    cubiertas = CATALOGO_PIEZAS_FASE2 + VARIANTES_FASE2
    assert len(cubiertas) == 30
    assert all(e["estado_cobertura"] == "cubierta" for e in cubiertas)
    assert len(COMODINES_FASE2) == 3
    ids_banco = {p["id"] for p in CATALOGO_PIEZAS}
    assert {e["id"] for e in cubiertas + COMODINES_FASE2} <= ids_banco
    # Paleta visible: busca por título/descripción/familia y enseña cobertura.
    assert "banco-paleta-piezas" in HTML
    assert "data-banco-anadir" in HTML
    assert "Comodín declarado" in HTML


def test_codigo_r_sin_paquetes_cran_sin_fijar():
    casos = {
        "mixtos": (
            {"columna_respuesta": "nota", "columna_grupo": "sede"},
            "nlme::lme(",
        ),
        "meta_analisis": (
            {"columna_efecto": "efecto", "columna_error_estandar": "se"},
            "optimize(",
        ),
        "red_relaciones": (
            {"columna_origen": "origen", "columna_destino": "destino"},
            "adyacencia",
        ),
        "variante_random_forest": (
            {"columna_respuesta": "compra", "columnas_predictoras": ["edad"]},
            "rpart::rpart(",
        ),
    }
    for tipo, (parametros, esperado) in casos.items():
        codigo = codigo_r_fase2(tipo, parametros, 20261213)
        assert esperado in codigo
        for prohibido in ("lme4::", "metafor::", "igraph::", "ranger::"):
            assert prohibido not in codigo


def test_catalogo_emergente_cuadrado_general_destacada():
    assert 'id="dialogo-plantillas"' in HTML
    assert 'class="catalogo-cuadrado"' in HTML
    assert 'id="menu-categorias-plantillas"' in HTML
    assert 'class="categoria-general">⭐ General</button>' in HTML
    assert "data-categoria-plantilla" in HTML
    assert "marcarCategoriaPlantillas" in HTML
    # Tarjetas derecha con info a detalle y variantes visibles explicadas.
    assert "data-plantilla-info" in HTML
    # Variantes en la ayuda/detalle, no en la tarjeta (0.11.6).
    assert "variantes-plantilla" in HTML
    assert "data-variante-radio" not in HTML
    assert "declaracion_base" in HTML
    # Clic fuera / Escape piden confirmación de cierre.
    assert "intentarCerrarPlantillas" in HTML
    assert "dialogo-confirmar-cierre-plantillas" in HTML


def test_aviso_r_cabecera_franja_derecha_ambar_hover():
    assert "aviso-r-cabecera" in HTML
    assert "avisoRCabeceraHtml" in HTML
    assert "programa estadístico gratuito" in HTML
    assert "bloque" in HTML and "estadístico (banco de construcción)" in HTML
    assert "#f59e0b" in HTML  # ámbar
    assert "data-comprobar-r" in HTML
    assert "Descargar la última versión de R" in HTML
    assert "comprobarAvisoPermanenteR();  // aviso R en cabecera" in HTML
    # Aviso del banco sigue presente con enlace oficial y Comprobar R.
    assert 'id="descubrimiento-r"' in HTML


def _tabla_valores():
    return Tabla(
        (
            Columna("codigo", "texto"),
            Columna("importe", "numero"),
            Columna("fecha", "fecha"),
            Columna("nombre", "texto"),
            Columna("activo", "si_no"),
        ),
        [
            {"codigo": "A-123", "importe": 100, "fecha": "2026-01-01",
             "nombre": "Ana", "activo": True},
            {"codigo": "B-200", "importe": 50, "fecha": "2026-01-11",
             "nombre": "Luis", "activo": False},
            {"codigo": "TOTAL", "importe": 0, "fecha": "2026-01-01",
             "nombre": "", "activo": False},
        ],
    )


def test_modificar_valor_editor_visible_sin_json():
    accion = accion_por_id("modificar_valor")
    tipos = {p["clave"]: p["tipo"] for p in accion["parametros"]}
    assert tipos["operandos"] == "operandos"
    assert tipos["destino"] == "celda_destino"
    assert "filaOperandoHtml" in HTML
    assert "data-operando-clave" in HTML
    assert "data-destino-clave" in HTML
    assert "claves-modificar-valor" in HTML
    assert "actualizarOperacionesModificarValor" in HTML
    assert "OPERACIONES_POR_TIPO" in HTML


def test_modificar_valor_calcula_dos_o_mas_por_clave():
    resultado = ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "A-123", "columna": "importe"},
                {"valor_clave": "B-200", "columna": "importe"},
                {"valor_clave": "A-123", "columna": "importe"},
            ],
            "operacion": "sumar",
            "destino": {"valor_clave": "TOTAL", "columna": "importe"},
        },
        [_tabla_valores()],
    )
    filas = {f["codigo"]: f for f in resultado.tabla.filas}
    assert filas["TOTAL"]["importe"] == 250


def test_modificar_valor_operaciones_segun_tipos():
    dias = ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "A-123", "columna": "fecha"},
                {"valor_clave": "B-200", "columna": "fecha"},
            ],
            "operacion": "dias_entre",
            "columna_destino": "dias",
        },
        [_tabla_valores()],
    )
    assert dias.tabla.filas[0]["dias"] == 10
    unido = ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "A-123", "columna": "nombre"},
                {"valor_clave": "B-200", "columna": "nombre"},
            ],
            "operacion": "unir",
            "separador": " y ",
            "columna_destino": "nombres",
        },
        [_tabla_valores()],
    )
    assert unido.tabla.filas[0]["nombres"] == "Ana y Luis"
    logico = ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "A-123", "columna": "activo"},
                {"valor_clave": "B-200", "columna": "activo"},
            ],
            "operacion": "o",
            "columna_destino": "alguno",
        },
        [_tabla_valores()],
    )
    assert logico.tabla.filas[0]["alguno"] is True


def _calidad(columnas, filas, reglas):
    return ejecutar_accion(
        "comprobar_calidad",
        {"reglas_calidad": reglas, "modo": "marcar",
         "nueva_columna": "motivo"},
        [Tabla(columnas, filas)],
    )


def test_calidad_formatos_por_tipo():
    resultado = _calidad(
        (Columna("fecha", "texto"), Columna("importe", "texto"),
         Columna("nombre", "texto"), Columna("activo", "texto")),
        [
            {"fecha": "31/12/2026", "importe": "1.234,56",
             "nombre": "ANA", "activo": "sí"},
            {"fecha": "2026-12-31", "importe": "1234.56",
             "nombre": "ana", "activo": "true"},
        ],
        [
            {"columna": "fecha", "regla": "formato_fecha",
             "valor": "dd/mm/aaaa"},
            {"columna": "importe", "regla": "formato_numero",
             "valor": "es"},
            {"columna": "nombre", "regla": "formato_texto",
             "valor": "mayusculas"},
            {"columna": "activo", "regla": "formato_bool",
             "valor": "si_no"},
        ],
    )
    assert resultado.tabla.filas[0]["motivo"] is None
    assert resultado.tabla.filas[1]["motivo"]


def test_calidad_tipo_longitud_unico_signo_decimales():
    resultado = _calidad(
        (Columna("codigo", "texto"), Columna("importe", "numero")),
        [
            {"codigo": "A1", "importe": "10,50"},
            {"codigo": "A1", "importe": "-3,14159"},
            {"codigo": "B2", "importe": "no es número"},
        ],
        [
            {"columna": "codigo", "regla": "unico"},
            {"columna": "codigo", "regla": "longitud",
             "valor": "2", "valor2": "2"},
            {"columna": "importe", "regla": "tipo_correcto"},
            {"columna": "importe", "regla": "no_negativo"},
            {"columna": "importe", "regla": "decimales", "valor": "2"},
        ],
    )
    motivos = [f["motivo"] or "" for f in resultado.tabla.filas]
    assert "se repite" in motivos[0]
    assert "negativo" in motivos[1] and "decimales" in motivos[1]
    assert "no encaja" in motivos[2]


def test_calidad_documentos_nuevos_y_ui_por_tipo():
    resultado = _calidad(
        (Columna("matricula", "texto"), Columna("web", "texto")),
        [
            {"matricula": "1234BCD", "web": "https://ejemplo.es"},
            {"matricula": "1234ABC", "web": "no es web"},
        ],
        [
            {"columna": "matricula", "regla": "matricula"},
            {"columna": "web", "regla": "url"},
        ],
    )
    assert resultado.tabla.filas[0]["motivo"] is None
    assert resultado.tabla.filas[1]["motivo"]
    assert "REGLAS_POR_TIPO" in HTML
    assert "FORMATOS_CALIDAD" in HTML
    assert "EXPLICACION_REGLA" in HTML
    assert "data-calidad-formato" in HTML
    assert "reglasCalidadParaColumna" in HTML


def test_validador_r_no_bloquea_codigo_generado():
    # Regresión ejecución real 30/30: «data = marco» y «q = 1» son
    # argumentos, no data()/q(); nlme/rpart viajan con R.
    from etlmaster.r_externo import validar_codigo_r_editado

    validar_codigo_r_editado(
        "modelo <- lm(y ~ x, data = marco)\norden <- data.frame(q = 1)\n"
        "resultado <- list(tabla = orden, cifra = c(n = 1))",
        paquetes_permitidos=("nlme", "rpart"),
    )
    validar_codigo_r_editado(
        "m <- nlme::lme(y ~ x, random = ~1|g, data = marco)\n"
        "a <- rpart::rpart(y ~ x, data = marco)",
        paquetes_permitidos=("nlme", "rpart"),
    )
    import pytest

    with pytest.raises(ValueError):
        validar_codigo_r_editado("q()")
    with pytest.raises(ValueError):
        validar_codigo_r_editado("data(iris)")


def test_primera_pantalla_catalogo_y_atajo_general():
    # Desde 0.11.41 el catálogo no se abre solo al entrar en Proyectos.
    assert "catalogoVisto" not in HTML
    assert "Ver las plantillas: General y por sector" in HTML
    assert 'data-camino="gen-juntar-dos-archivos"' in HTML
    assert "Empieza con la plantilla «Conciliar banco" not in HTML


def test_huellas_r_md5_y_sha256():
    from etlmaster.r_externo import MD5_INSTALADOR_R_GUIADA, SHA256_INSTALADOR_R_GUIADA

    assert len(MD5_INSTALADOR_R_GUIADA) == 32
    assert len(SHA256_INSTALADOR_R_GUIADA) == 64
