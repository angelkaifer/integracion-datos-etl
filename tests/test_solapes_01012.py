"""Detectar solapes (0.10.12): turnos y reservas que se pisan.

Hueco de la segunda ronda: intervalos solapados por grupo. Tocarse en
un extremo no es solape; fin vacío o invertido va a error con motivo.
"""

import pytest

import etlmaster.nodos as nodos
from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla

PARAMETROS = {
    "columnas_grupo": ["persona"],
    "columna_inicio": "entrada",
    "columna_fin": "salida",
}


def _turnos():
    return hacer_tabla(
        [
            ("persona", "texto"),
            ("entrada", "fecha_hora"),
            ("salida", "fecha_hora"),
        ],
        [
            {"persona": "Ana", "entrada": "2026-01-05T07:00", "salida": "2026-01-05T15:00"},
            {"persona": "Ana", "entrada": "2026-01-05T14:00", "salida": "2026-01-05T22:00"},
            {"persona": "Ana", "entrada": "2026-01-05T22:00", "salida": "2026-01-05T23:00"},
            {"persona": "Luis", "entrada": "2026-01-05T07:00", "salida": "2026-01-05T15:00"},
        ],
    )


def test_turnos_exactos_y_extremo_que_se_toca_no_solapa():
    resultado = ejecutar_accion("detectar_solapes", PARAMETROS, [_turnos()])
    filas = resultado.tabla.filas
    assert [f["nº de solapes"] for f in filas] == [1, 1, 0, 0]
    assert filas[0]["solapa con"] == "fila 2"
    assert filas[1]["solapa con"] == "fila 1"
    assert filas[0]["solape total"] == 60
    assert filas[0]["solape total (días)"] == round(60 / 1440, 4)
    assert filas[2]["solapa con"] is None
    assert "1 pareja que se pisa entre 2 de 4 filas" in resultado.avisos[0]
    assert not resultado.filas_error


def test_solo_conflictos_parejas_con_minutos_y_dias():
    reservas = hacer_tabla(
        [
            ("sala", "texto"),
            ("reserva", "texto"),
            ("desde", "fecha"),
            ("hasta", "fecha"),
        ],
        [
            {"sala": "A", "reserva": "R1", "desde": "2026-02-01", "hasta": "2026-02-03"},
            {"sala": "A", "reserva": "R2", "desde": "2026-02-02", "hasta": "2026-02-04"},
            {"sala": "A", "reserva": "R3", "desde": "2026-02-04", "hasta": "2026-02-05"},
            {"sala": "B", "reserva": "R4", "desde": "2026-02-02", "hasta": "2026-02-04"},
        ],
    )
    parametros = {
        "columnas_grupo": ["sala"],
        "columna_inicio": "desde",
        "columna_fin": "hasta",
        "modo": "solo_conflictos",
        "columnas_identificar": ["reserva"],
    }
    resultado = ejecutar_accion("detectar_solapes", parametros, [reservas])
    assert len(resultado.tabla.filas) == 1
    pareja = resultado.tabla.filas[0]
    assert pareja["sala"] == "A"
    assert (pareja["fila"], pareja["otra fila"]) == (1, 2)
    assert (pareja["reserva"], pareja["otra fila: reserva"]) == ("R1", "R2")
    assert pareja["solape desde"] == "2026-02-02"
    assert pareja["solape hasta"] == "2026-02-03"
    assert pareja["solape (minutos)"] == 1440
    assert pareja["solape (días)"] == 1
    assert resultado.descartadas == 2

    # Con fin incluido, R2 (2-4) y R3 (4-5) comparten el día 4.
    incluido = ejecutar_accion(
        "detectar_solapes", {**parametros, "como_termina": "fin_incluido"}, [reservas]
    )
    assert len(incluido.tabla.filas) == 2
    assert incluido.tabla.filas[1]["solape (días)"] == 1


def test_duracion_y_horas_del_dia_con_turno_de_noche():
    citas = hacer_tabla(
        [
            ("medico", "texto"),
            ("inicio", "fecha_hora"),
            ("duracion", "duracion"),
        ],
        [
            {"medico": "M1", "inicio": "2026-03-02T09:00", "duracion": 90},
            {"medico": "M1", "inicio": "2026-03-02T10:00", "duracion": "1:00"},
            {"medico": "M1", "inicio": "2026-03-02T11:00", "duracion": 30},
        ],
    )
    resultado = ejecutar_accion(
        "detectar_solapes",
        {
            "columnas_grupo": ["medico"],
            "columna_inicio": "inicio",
            "columna_duracion": "duracion",
        },
        [citas],
    )
    assert [f["nº de solapes"] for f in resultado.tabla.filas] == [1, 1, 0]
    assert resultado.tabla.filas[0]["solape total"] == 30

    noche = hacer_tabla(
        [("persona", "texto"), ("entrada", "hora"), ("salida", "hora")],
        [
            {"persona": "Ana", "entrada": "22:00", "salida": "06:00"},
            {"persona": "Ana", "entrada": "23:00", "salida": "23:30"},
            {"persona": "Ana", "entrada": "06:00", "salida": "07:00"},
        ],
    )
    resultado = ejecutar_accion("detectar_solapes", PARAMETROS, [noche])
    assert [f["nº de solapes"] for f in resultado.tabla.filas] == [1, 1, 0]
    assert resultado.tabla.filas[0]["solape total"] == 30


def test_fin_vacio_invertido_e_invalido_a_error_con_motivo():
    tabla = hacer_tabla(
        [
            ("persona", "texto"),
            ("entrada", "fecha_hora"),
            ("salida", "fecha_hora"),
        ],
        [
            {"persona": "Ana", "entrada": "2026-01-05T07:00", "salida": "2026-01-05T15:00"},
            {"persona": "Ana", "entrada": "2026-01-05T16:00", "salida": None},
            {"persona": "Ana", "entrada": "2026-01-05T16:00", "salida": "2026-01-05T15:00"},
            {"persona": None, "entrada": "2026-01-05T07:00", "salida": "2026-01-05T15:00"},
            {"persona": "Ana", "entrada": "no es fecha", "salida": "2026-01-05T15:00"},
        ],
    )
    resultado = ejecutar_accion("detectar_solapes", PARAMETROS, [tabla])
    assert len(resultado.tabla.filas) == 1
    motivos = " ".join(error.motivo for error in resultado.filas_error)
    assert "El fin está vacío" in motivos
    assert "Termina antes de empezar" in motivos
    assert "El grupo está vacío" in motivos
    assert "no es una fecha ni una hora válida" in motivos
    assert any("4 filas en la salida de error" in aviso for aviso in resultado.avisos)


def test_errores_de_parametros_y_proteccion_de_parejas(monkeypatch):
    with pytest.raises(ValueError, match="no las dos"):
        ejecutar_accion(
            "detectar_solapes",
            {**PARAMETROS, "columna_duracion": "salida"},
            [_turnos()],
        )
    with pytest.raises(ValueError, match="columna de fin o la de duración"):
        ejecutar_accion(
            "detectar_solapes",
            {"columnas_grupo": ["persona"], "columna_inicio": "entrada"},
            [_turnos()],
        )
    monkeypatch.setattr(nodos, "_MAX_PAREJAS_SOLAPE", 2)
    muchas = hacer_tabla(
        [("persona", "texto"), ("entrada", "hora"), ("salida", "hora")],
        [{"persona": "Ana", "entrada": "07:00", "salida": "15:00"}] * 4,
    )
    with pytest.raises(ValueError, match="demasiadas parejas solapadas"):
        ejecutar_accion("detectar_solapes", PARAMETROS, [muchas])


def test_catalogo_descubrible_en_el_menu():
    operaciones = next(g for g in catalogo_menu() if g["grupo"] == "Operaciones")
    nombres = [a["nombre"] for a in operaciones["acciones"]]
    assert "Detectar solapes" in nombres
    accion = accion_por_id("detectar_solapes")
    assert accion["num_entradas"] == 1
    assert "se tocan en un extremo no se solapan" in accion["descripcion"]
    assert "doble reserva" in accion["sinonimos"]
