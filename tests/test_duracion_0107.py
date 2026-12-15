"""Duración (0.10.7): «7:30» sin confundirla con la hora del día."""

import pytest

from etlmaster.formatos import escribir_csv
from etlmaster.informes import calcular_informe
from etlmaster.nodos import ejecutar_accion
from etlmaster.tipos import (
    Columna,
    Tabla,
    clasificar_valor,
    convertir,
    detectar_tipos,
    encaja,
    formatear_duracion,
)


def test_730_es_75_horas_y_450_minutos():
    assert convertir("7:30", "duracion") == 450
    assert convertir("7:30", "duracion") / 60 == 7.5
    assert formatear_duracion(450) == "7:30"


def test_ambiguedad_hora_del_dia():
    # «7:30» a secas se detecta hora; duración solo si se elige o si
    # no puede ser hora del día (>24 h, negativa, con «h/min»).
    assert clasificar_valor("7:30") == "hora"
    assert encaja("7:30", "duracion")
    assert clasificar_valor("30:15") == "duracion"
    assert clasificar_valor("-1:30") == "duracion"
    assert clasificar_valor("7h 30min") == "duracion"
    assert detectar_tipos(["horas"], [{"horas": "30:15"}, {"horas": "7:30"}])[0].tipo == "duracion"


def test_formatos_y_malos():
    assert convertir("7h 30min", "duracion") == 450
    assert convertir("90 min", "duracion") == 90
    assert convertir("7,5 h", "duracion") == 450
    assert convertir("-1:30", "duracion") == -90
    assert formatear_duracion(-90) == "-1:30"
    assert formatear_duracion(1815) == "30:15"
    with pytest.raises(ValueError, match="no es una duración válida"):
        convertir("7:75", "duracion")


def _tabla():
    return Tabla(
        [Columna("persona", "texto"), Columna("horas", "texto")],
        [
            {"persona": "Ana", "horas": "7:30"},
            {"persona": "Ana", "horas": "2:30"},
            {"persona": "Luis", "horas": "mal"},
        ],
    )


def test_cambiar_tipo_duracion_horas_minutos_y_rescate():
    for destino, esperado in (("duracion", 450), ("horas_decimales", 7.5), ("minutos", 450)):
        resultado = ejecutar_accion(
            "cambiar_tipo", {"columna": "horas", "tipo_nuevo": destino}, [_tabla()]
        )
        assert resultado.tabla.filas[0]["horas"] == esperado
        assert len(resultado.filas_error) == 1  # «mal» apartada, no perdida en silencio
    resultado = ejecutar_accion(
        "cambiar_tipo", {"columna": "horas", "tipo_nuevo": "duracion"}, [_tabla()]
    )
    assert resultado.tabla.columna("horas").tipo == "duracion"


def test_suma_agrupar_e_informe_en_duracion():
    tabla = Tabla(
        [Columna("persona", "texto"), Columna("horas", "duracion")],
        [
            {"persona": "Ana", "horas": 450},
            {"persona": "Ana", "horas": "2:30"},
            {"persona": "Luis", "horas": 60},
        ],
    )
    resultado = ejecutar_accion(
        "agrupar_resumir",
        {
            "agrupar": ["persona"],
            "medidas": [{"campo": "horas", "medida": "sumar", "nombre": "total"}],
        },
        [tabla],
    )
    assert resultado.tabla.filas[0]["total"] == 600
    assert resultado.tabla.columna("total").tipo == "duracion"
    informe, _avisos, total = calcular_informe(tabla, ("persona",), "sumar", "horas")
    assert informe.filas[0]["total de horas"] == 600
    assert informe.columnas[-1].tipo == "duracion"
    assert total == 660


def test_csv_presenta_duracion_como_duracion():
    # «7:30» se re-detectaba como hora del día al volver a cargar el
    # CSV (y «-1:30» salía con apóstrofo anti-fórmula): la duración
    # viaja escrita como duración, «7h 30min».
    tabla = Tabla([Columna("horas", "duracion")], [{"horas": 450}, {"horas": -90}])
    texto = escribir_csv(tabla).decode("utf-8-sig")
    assert "7h 30min" in texto and "-1h 30min" in texto and "'-" not in texto


def test_aviso_separa_calidad_de_tipado_nie():
    from etlmaster.aplicacion import Servicio

    apartadas = [
        {
            "fila": {"nif": "X1234567L"},
            "columnas_malas": ("nif",),
            "motivo": "«X1234567L» no es un NIF válido.",
            "accion": "comprobar_calidad",
            "tipos": {"nif": "texto"},
        },
        {
            "fila": {"importe": "NO ES NUMERO"},
            "columnas_malas": ("importe",),
            "motivo": "",
            "accion": "fuente",
            "tipos": {"importe": "numero"},
        },
    ]
    informe = Servicio._informe_no_encajan(apartadas, 2, "ejecucion")
    por_clase = {c["clase"]: c for c in informe["columnas"]}
    assert por_clase["calidad"]["columna"] == "nif"
    assert "NIF" in por_clase["calidad"]["motivo"]
    assert por_clase["tipado"]["columna"] == "importe"
