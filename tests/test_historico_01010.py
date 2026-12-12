"""Histórico de cambios (0.10.10): versiones con vigencia, en llano.

Hueco de la segunda ronda: SCD2. Fotos mensuales apiladas de clientes
deben dar una fila por versión con válido desde/hasta y vigente,
sin duplicar cuando nada cambia y sin resolver conflictos en silencio.
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla

PARAMETROS = {
    "columnas_clave": ["cliente"],
    "columnas_vigilar": ["ciudad", "tarifa"],
    "columna_fecha": "foto",
}


def _fotos():
    return hacer_tabla(
        [
            ("cliente", "texto"),
            ("ciudad", "texto"),
            ("tarifa", "numero"),
            ("foto", "fecha"),
        ],
        [
            {"cliente": "C1", "ciudad": "Madrid", "tarifa": "10", "foto": "2026-01-01"},
            {"cliente": "C2", "ciudad": "Sevilla", "tarifa": "20", "foto": "2026-01-01"},
            {"cliente": "C1", "ciudad": "Madrid", "tarifa": "10", "foto": "2026-02-01"},
            {"cliente": "C2", "ciudad": "Sevilla", "tarifa": "20", "foto": "2026-02-01"},
            {"cliente": "C1", "ciudad": "Valencia", "tarifa": "10", "foto": "2026-03-01"},
            {"cliente": "C2", "ciudad": "Sevilla", "tarifa": "20", "foto": "2026-03-01"},
            {"cliente": "C1", "ciudad": "Valencia", "tarifa": "12", "foto": "2026-04-01"},
            {"cliente": "C2", "ciudad": "Sevilla", "tarifa": "20", "foto": "2026-04-01"},
        ],
    )


def test_tres_versiones_exactas_y_sin_cambios_no_duplica():
    resultado = ejecutar_accion("historico_cambios", PARAMETROS, [_fotos()])
    filas = resultado.tabla.filas
    assert len(filas) == 4  # C1 tres versiones + C2 una
    c1 = [f for f in filas if f["cliente"] == "C1"]
    assert [(f["válido desde"], f["válido hasta"], f["vigente"]) for f in c1] == [
        ("2026-01-01", "2026-02-28", False),
        ("2026-03-01", "2026-03-31", False),
        ("2026-04-01", None, True),
    ]
    assert [f["ciudad"] for f in c1] == ["Madrid", "Valencia", "Valencia"]
    assert c1[0]["cambios"] == "alta"
    assert c1[1]["cambios"] == "ciudad: Madrid → Valencia"
    assert c1[2]["cambios"] == "tarifa: 10 → 12"
    c2 = [f for f in filas if f["cliente"] == "C2"]
    assert len(c2) == 1
    assert c2[0]["válido desde"] == "2026-01-01"
    assert c2[0]["vigente"] is True
    assert "4 versiones de 2 claves" in resultado.avisos[0]
    assert "2 vigentes" in resultado.avisos[0]
    # 8 fotos = 4 versiones + 4 absorbidas sin cambio.
    assert resultado.descartadas == 4
    assert not resultado.filas_error
    tipos = {c.nombre: c.tipo for c in resultado.tabla.columnas}
    assert tipos["válido desde"] == "fecha"
    assert tipos["vigente"] == "si_no"
    assert "foto" not in tipos


def test_conflicto_mismo_dia_a_error_no_en_silencio():
    tabla = hacer_tabla(
        [("cliente", "texto"), ("ciudad", "texto"), ("foto", "fecha")],
        [
            {"cliente": "C1", "ciudad": "Madrid", "foto": "2026-01-01"},
            {"cliente": "C1", "ciudad": "Valencia", "foto": "2026-01-01"},
            {"cliente": "C1", "ciudad": "Valencia", "foto": "2026-02-01"},
            {"cliente": None, "ciudad": "Sevilla", "foto": "2026-01-01"},
            {"cliente": "C3", "ciudad": "Sevilla", "foto": None},
        ],
    )
    parametros = {
        "columnas_clave": ["cliente"],
        "columnas_vigilar": ["ciudad"],
        "columna_fecha": "foto",
    }
    resultado = ejecutar_accion("historico_cambios", parametros, [tabla])
    assert len(resultado.tabla.filas) == 1
    assert resultado.tabla.filas[0]["ciudad"] == "Valencia"
    assert len(resultado.filas_error) == 4
    motivos = " ".join(e.motivo for e in resultado.filas_error)
    assert "dos valores distintos el mismo día" in motivos
    assert "clave está vacía" in motivos
    assert "fecha está vacía" in motivos
    assert any("conflicto" in aviso for aviso in resultado.avisos)


def test_desaparece_cierra_y_vuelve_a_aparecer():
    tabla = hacer_tabla(
        [("cliente", "texto"), ("ciudad", "texto"), ("foto", "fecha")],
        [
            {"cliente": "C1", "ciudad": "Madrid", "foto": "2026-01-01"},
            {"cliente": "C2", "ciudad": "Sevilla", "foto": "2026-01-01"},
            {"cliente": "C2", "ciudad": "Sevilla", "foto": "2026-02-01"},
            {"cliente": "C1", "ciudad": "Madrid", "foto": "2026-03-01"},
            {"cliente": "C2", "ciudad": "Sevilla", "foto": "2026-03-01"},
        ],
    )
    base = {
        "columnas_clave": ["cliente"],
        "columnas_vigilar": ["ciudad"],
        "columna_fecha": "foto",
    }
    # Por defecto desaparecer no cierra: puede ser solo un hueco.
    filas = ejecutar_accion("historico_cambios", base, [tabla]).tabla.filas
    c1 = [f for f in filas if f["cliente"] == "C1"]
    assert len(c1) == 1 and c1[0]["vigente"] is True
    # Cerrando: baja en febrero y reapertura en marzo, aunque no cambie.
    resultado = ejecutar_accion("historico_cambios", {**base, "si_desaparece": "cerrar"}, [tabla])
    c1 = [f for f in resultado.tabla.filas if f["cliente"] == "C1"]
    assert [(f["válido desde"], f["válido hasta"], f["vigente"]) for f in c1] == [
        ("2026-01-01", "2026-01-31", False),
        ("2026-03-01", None, True),
    ]
    assert c1[1]["cambios"] == "vuelve a aparecer"
    assert any("baja" in aviso for aviso in resultado.avisos)


def test_vigilar_vacio_son_todas_menos_clave_y_fecha():
    parametros = {"columnas_clave": ["cliente"], "columna_fecha": "foto"}
    resultado = ejecutar_accion("historico_cambios", parametros, [_fotos()])
    assert len(resultado.tabla.filas) == 4


def test_errores_de_parametros_en_llano():
    with pytest.raises(ValueError, match="clave"):
        ejecutar_accion("historico_cambios", {"columna_fecha": "foto"}, [_fotos()])
    with pytest.raises(ValueError, match="no puede ser también"):
        ejecutar_accion(
            "historico_cambios",
            {**PARAMETROS, "columnas_vigilar": ["cliente"]},
            [_fotos()],
        )
    with pytest.raises(ValueError, match="desaparece"):
        ejecutar_accion("historico_cambios", {**PARAMETROS, "si_desaparece": "borrar"}, [_fotos()])


def test_aviso_conflicto_no_se_redacta_como_tipado():
    # QA 0.10.10: el aviso de 10 s decía «valores que no son texto:
    # Leon» para un conflicto del mismo día. El motivo real va
    # separado del tipado, en llano.
    from etlmaster.aplicacion import Servicio

    apartadas = [
        {
            "fila": {"cliente": "C3", "ciudad": "Leon"},
            "columnas_malas": ("ciudad",),
            "motivo": (
                "Conflicto: la misma clave tiene dos valores distintos "
                "el mismo día en lo vigilado. No se ha elegido ninguno; "
                "corrige la foto y repite."
            ),
            "accion": "historico_cambios",
            "tipos": {"ciudad": "texto"},
        },
        {
            "fila": {"importe": "NO ES NUMERO"},
            "columnas_malas": ("importe",),
            "motivo": "Hay valores que no encajan: «importe» debería ser número.",
            "accion": "fuente",
            "tipos": {"importe": "numero"},
        },
    ]
    informe = Servicio._informe_no_encajan(apartadas, 2, "ejecucion")
    por_clase = {c["clase"]: c for c in informe["columnas"]}
    assert por_clase["motivo"]["columna"] == "ciudad"
    assert "Conflicto" in por_clase["motivo"]["motivo"]
    assert "mismo día" in por_clase["motivo"]["motivo"]
    assert por_clase["tipado"]["columna"] == "importe"
    assert por_clase["tipado"]["motivo"] == ""


def test_catalogo_descubrible_en_el_menu():
    operaciones = next(g for g in catalogo_menu() if g["grupo"] == "Operaciones")
    nombres = [a["nombre"] for a in operaciones["acciones"]]
    assert "Histórico de cambios" in nombres
    accion = accion_por_id("historico_cambios")
    assert "válido desde" in accion["descripcion"]
    assert "scd2" in accion["sinonimos"]
    assert accion["num_entradas"] == 1
