"""Corrección Grupo 4 F3 tras la primera QA de 0.11.123.

Primera QA: 18 = 13 cumple + 5 parcial (2, 8, 9, 10, 11) +
0 defecto. Solo Grupo 4, pieza más chica a más grande.
Cuentas literales del dataset F3 (24 filas): total 1.860,
Sevilla 780, Cádiz 600, Huelva 480, Online 1.200, Tienda 660.
Desarrollo no declara 0/0/0: cierre solo con re-QA acotada a
2, 8, 9, 10, 11 + vecinos y QA entera del grupo en 0/0/0.
"""

from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    detalle_registros,
)
from etlmaster.dashboard_paneles import validar_definicion

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _salida_f3():
    # Dataset F3: Ene-Abr 2026, provincia/canal/cliente/pagado.
    base = [
        ("Sevilla", "Online", "CLI-SEV-ON", 100, 20, "sí"),
        ("Sevilla", "Tienda", "CLI-SEV-TI", 50, 10, "sí"),
        ("Cádiz", "Online", "CLI-CAD-ON", 80, 10, "sí"),
        ("Cádiz", "Tienda", "CLI-CAD-TI", 40, 10, "sí"),
        ("Huelva", "Online", "CLI-HUE-ON", 60, 10, "sí"),
        ("Huelva", "Tienda", "CLI-HUE-TI", 30, 10, "no"),
    ]
    filas = []
    for mes in range(4):
        for provincia, canal, cliente, importe, paso, pagado in base:
            valor = importe + paso * mes
            filas.append({
                "fecha": f"2026-{mes + 1:02d}-15",
                "provincia": provincia,
                "canal": canal,
                "cliente": cliente,
                "unidades": valor // 10,
                "importe": valor,
                "pagado": pagado,
            })
    return {
        "id": "salida-f3",
        "nombre": "prueba-f3",
        "columnas": [
            {"nombre": "fecha", "tipo": "fecha"},
            {"nombre": "provincia", "tipo": "texto"},
            {"nombre": "canal", "tipo": "texto"},
            {"nombre": "cliente", "tipo": "texto"},
            {"nombre": "unidades", "tipo": "entero"},
            {"nombre": "importe", "tipo": "entero"},
            {"nombre": "pagado", "tipo": "si_no"},
        ],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {},
    }


def _panel():
    salida = _salida_f3()
    arranque = componer_arranque(salida)
    piezas = {p["id"]: p for p in arranque["definicion"]["piezas"]}
    return salida, arranque, piezas


def _indicador(salida, arranque, piezas, comparacion,
               seleccion="todo", filtros_extra=None):
    return calcular_pieza_arranque(
        piezas["arranque-medida"], salida, arranque["perfil"],
        seleccion, filtros_extra=filtros_extra,
        comparacion=comparacion)


def test_ventana_ofrece_toda_columna_categorica_no_solo_la_principal():
    _salida, arranque, _piezas = _panel()
    comparables = arranque["perfil"]["categorias_comparables"]
    columnas = [c["columna"] for c in comparables]
    # La principal compuesta (cliente) primero: el defecto de
    # hoy no se mueve; provincia/canal/pagado ya son elegibles.
    assert columnas[0] == "cliente"
    assert set(columnas) == {"cliente", "canal", "provincia", "pagado"}
    provincia = next(c for c in comparables
                     if c["columna"] == "provincia")
    assert provincia["valores"] == ["Cádiz", "Huelva", "Sevilla"]


def test_p8_resto_frente_a_cadiz_literal():
    salida, arranque, piezas = _panel()
    comp = {"modo": "categoria", "columna": "provincia",
            "valor": "Cádiz"}
    datos = _indicador(salida, arranque, piezas, comp)
    assert datos["valor"] == 1260
    assert datos["comparacion"]["valor_anterior"] == 600
    assert datos["comparacion"]["variacion_absoluta"] == 660
    assert datos["comparacion"]["variacion_porcentual"] == 110.0
    assert "resto de provincia" in datos["resumen"]
    detalle = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo", comparacion=comp)
    assert detalle["extras"]["totales_filtrado"]["filas"] == 16
    assert detalle["extras"]["totales_filtrado"]["sumas"][
        "importe"] == 1260


def test_p9_sevilla_frente_a_cadiz_literal():
    salida, arranque, piezas = _panel()
    comp = {"modo": "categoria", "columna": "provincia",
            "valor": "Cádiz", "elegida": "Sevilla"}
    datos = _indicador(salida, arranque, piezas, comp)
    assert datos["valor"] == 780
    assert datos["comparacion"]["valor_anterior"] == 600
    assert datos["comparacion"]["variacion_absoluta"] == 180
    assert datos["comparacion"]["variacion_porcentual"] == 30.0
    assert "provincia = Sevilla frente a provincia = Cádiz" in (
        datos["comparacion"]["etiqueta"])
    detalle = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo", comparacion=comp)
    assert detalle["extras"]["totales_filtrado"]["filas"] == 8
    assert detalle["extras"]["totales_filtrado"]["sumas"][
        "importe"] == 780


def test_p10_misma_categoria_avisa_sin_delta_cero():
    salida, arranque, piezas = _panel()
    comp = {"modo": "categoria", "columna": "provincia",
            "valor": "Sevilla", "elegida": "Sevilla"}
    datos = _indicador(salida, arranque, piezas, comp)
    assert datos["valor"] == 780
    assert datos["comparacion"]["valor_anterior"] is None
    assert datos["comparacion"]["variacion_absoluta"] is None
    assert "elige otra para comparar" in (
        datos["comparacion"]["etiqueta"])
    detalle = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo", comparacion=comp)
    assert detalle["extras"]["totales_filtrado"]["filas"] == 8


def test_otra_columna_canal_resto_y_elegida():
    salida, arranque, piezas = _panel()
    resto = _indicador(salida, arranque, piezas, {
        "modo": "categoria", "columna": "canal", "valor": "Tienda"})
    assert resto["valor"] == 1200
    assert resto["comparacion"]["valor_anterior"] == 660
    elegida = _indicador(salida, arranque, piezas, {
        "modo": "categoria", "columna": "canal",
        "valor": "Tienda", "elegida": "Online"})
    assert elegida["valor"] == 1200
    assert elegida["comparacion"]["valor_anterior"] == 660


def test_sin_elegida_manda_filtro_como_siempre():
    # Compatibilidad: definición guardada sin elegida y filtro
    # de la columna puesta (equivalente QA 0.11.123 punto 9).
    salida, arranque, piezas = _panel()
    datos = _indicador(
        salida, arranque, piezas,
        {"modo": "categoria", "columna": "cliente",
         "valor": "CLI-CAD-ON"},
        filtros_extra=[{"columna": "cliente",
                        "valores": ["CLI-SEV-ON"],
                        "origen": "categoria"}])
    assert datos["valor"] == 520
    assert datos["comparacion"]["valor_anterior"] == 380


def test_elegida_guardada_manda_sobre_cruce_de_su_columna():
    # Cruce Huelva puesto y comparación Sevilla frente a Cádiz:
    # indicadores y detalle miran Sevilla en los dos lados, el
    # chip sigue declarado en la barra.
    salida, arranque, piezas = _panel()
    comp = {"modo": "categoria", "columna": "provincia",
            "valor": "Cádiz", "elegida": "Sevilla"}
    cruce = [{"columna": "provincia", "valores": ["Huelva"],
              "origen": "cruce"}]
    datos = _indicador(salida, arranque, piezas, comp,
                       filtros_extra=cruce)
    assert datos["valor"] == 780
    assert datos["comparacion"]["valor_anterior"] == 600
    detalle = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo", filtros_extra=cruce, comparacion=comp)
    assert detalle["extras"]["totales_filtrado"]["filas"] == 8


def test_resto_elegido_a_proposito_gana_al_filtro():
    salida, arranque, piezas = _panel()
    datos = _indicador(
        salida, arranque, piezas,
        {"modo": "categoria", "columna": "provincia",
         "valor": "Cádiz", "elegida": ""},
        filtros_extra=[{"columna": "provincia",
                        "valores": ["Sevilla"],
                        "origen": "cruce"}])
    assert datos["valor"] == 1260
    assert datos["comparacion"]["valor_anterior"] == 600


def test_p2_anterior_con_cruce_sevilla_no_regresion():
    salida, arranque, piezas = _panel()
    datos = _indicador(
        salida, arranque, piezas, None, seleccion="2026-04",
        filtros_extra=[{"columna": "provincia",
                        "valores": ["Sevilla"], "origen": "cruce"}])
    assert datos["valor"] == 240
    assert datos["comparacion"]["valor_anterior"] == 210
    assert datos["comparacion"]["variacion_absoluta"] == 30


def test_p11_toda_pieza_declara_alcance_visible():
    salida, arranque, piezas = _panel()
    comp = {"modo": "categoria", "columna": "provincia",
            "valor": "Cádiz"}
    tendencia = calcular_pieza_arranque(
        piezas["arranque-tendencia"], salida, arranque["perfil"],
        "todo", comparacion=comp)
    # Sigue en el total 360→570 y lo declara en visible.
    assert [p["y"] for p in tendencia["puntos"]] == [
        360.0, 430.0, 500.0, 570.0]
    assert "Sigue en el total" in tendencia["resumen"]
    assert "Sigue en el total" in (
        tendencia["extras"]["resumen_corto"])
    alertas = calcular_pieza_arranque(
        piezas["arranque-alertas"], salida, arranque["perfil"],
        "todo", comparacion=comp)
    assert "la comparación no las recorta" in alertas["detalle"]
    desglose = calcular_pieza_arranque(
        piezas["arranque-desglose"], salida, arranque["perfil"],
        "todo", comparacion=comp)
    assert "Sigue en el total" in desglose["resumen"]
    assert "Sigue en el total" in (
        desglose["extras"]["resumen_corto"])
    # Sin comparación de categoría no aparece la nota.
    tendencia_sin = calcular_pieza_arranque(
        piezas["arranque-tendencia"], salida, arranque["perfil"],
        "todo")
    assert "Sigue en el total" not in tendencia_sin["resumen"]


def test_bajar_al_detalle_cuadra_con_la_cifra_comparada():
    salida, arranque, piezas = _panel()
    resto = detalle_registros(
        piezas["arranque-medida"], salida, arranque["perfil"],
        "todo", comparacion={"modo": "categoria",
                             "columna": "provincia",
                             "valor": "Cádiz"})
    assert resto["total_filas"] == 16
    assert resto["suma_medida"] == 1260
    elegida = detalle_registros(
        piezas["arranque-medida"], salida, arranque["perfil"],
        "todo", comparacion={"modo": "categoria",
                             "columna": "provincia",
                             "valor": "Cádiz", "elegida": "Sevilla"})
    assert elegida["total_filas"] == 8
    assert elegida["suma_medida"] == 780


def test_elegida_se_guarda_como_configuracion_sin_cifras():
    _salida, arranque, _piezas = _panel()
    definicion = arranque["definicion"]
    definicion["arranque"]["interaccion"] = {
        "comparacion": {"modo": "categoria",
                        "columna": "provincia", "valor": "Cádiz",
                        "elegida": "Sevilla"}}
    guardada = validar_definicion(definicion)
    assert guardada["arranque"]["interaccion"]["comparacion"] == {
        "modo": "categoria", "columna": "provincia",
        "valor": "Cádiz", "elegida": "Sevilla"}
    mala = arranque["definicion"]
    mala["arranque"]["interaccion"] = {
        "comparacion": {"modo": "categoria",
                        "columna": "provincia", "valor": "Cádiz",
                        "elegida": True}}
    with pytest.raises(ValueError):
        validar_definicion(mala)


def test_ventana_columna_cifra_frente_en_llano():
    assert "data-comparar-columna" in JS
    assert "data-comparar-elegida" in JS
    assert "data-comparar-categoria" in JS
    assert "categorias_comparables" in JS
    assert ">El resto</option>" in JS
    assert '" frente a " + valorComp + "."' in JS
    assert '"Resto frente a " + valorComp + "."' in JS
    assert "elige otra para comparar" in JS
    # Resumen de barra veraz y aviso de persistencia con columna.
    assert 'ladoAplicado + " frente a "' in JS
    assert '" frente a " + comparacion.valor' in JS
    # Cancelar/Escape descarta columna y cifra pendientes.
    assert "PD.columnaSinAplicar = undefined;" in JS
    assert "PD.elegidaSinAplicar = undefined;" in JS


def test_version_01124():
    assert __version__ == "0.11.124"
    assert 'version = "0.11.124"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.124" in HTML
