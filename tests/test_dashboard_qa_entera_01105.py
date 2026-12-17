"""Parciales re-QA entera F2 0.11.104 corregidos en 0.11.106.

Detalle ordenado por fecha y notas sin scroll horizontal,
columna vacía declarada, horas de un día en llano sin
«incompleto» contradictorio, títulos de edición enteros,
quitar propuesta sin entrar en edición y banda sin R que no
empuja el detalle bajo el pliegue. Decisiones de Angel
intactas: guía C opaca sin «Saltar», menús opacos, memoria
anunciada y objetivos ≥24 px. Parcial no es corregido: el
cierre lo decide la re-QA ciega sobre 0.11.106.
"""

from pathlib import Path

from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    detalle_registros,
    perfilar_salida,
)

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _salida(columnas, filas, **extra):
    salida = {
        "id": 1,
        "nombre": "Salida QA",
        "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
    }
    salida.update(extra)
    return salida


def _pieza(arranque, pieza_id):
    return next(
        p for p in arranque["definicion"]["piezas"] if p["id"] == pieza_id)


def test_d7_detalle_rota_abre_ordenado_por_fecha():
    # Rota QA: última semana llega 26, 27, 27, 26 en la salida.
    filas = [
        {"fecha": f"2026-01-{dia:02d}", "importe": 20 + i,
         "zona": "Norte" if i % 2 else "Sur"}
        for i, dia in enumerate(range(2, 26))
    ] + [
        {"fecha": "2026-01-26", "importe": 45, "zona": "Sur"},
        {"fecha": "2026-01-27", "importe": 46, "zona": "Norte"},
        {"fecha": "2026-01-27", "importe": 73, "zona": "Sur"},
        {"fecha": "2026-01-26", "importe": 99, "zona": "Sur"},
    ]
    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero"), ("zona", "texto")],
        filas)
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    detalle = calcular_pieza_arranque(
        _pieza(arranque, "arranque-detalle"), salida, perfil, "ultimo")
    fechas = [f["fecha"] for f in detalle["filas"]]
    assert fechas == sorted(fechas)
    assert fechas[-4:] == [
        "2026-01-26", "2026-01-26", "2026-01-27", "2026-01-27"]
    # Total intacto: ordenar no cambia el universo ni la suma.
    assert detalle["extras"]["totales_filtrado"]["filas"] == len(fechas)
    assert detalle["extras"]["orden_defecto"] == {
        "columna": "fecha", "direccion": "asc", "defecto": True}
    # «Ver filas detrás» nace con el mismo orden declarado.
    registros = detalle_registros(
        _pieza(arranque, "arranque-detalle"), salida, perfil, "ultimo")
    assert [f["fecha"] for f in registros["filas"]] == fechas
    assert registros["orden"]["defecto"] is True
    # Orden explícito sigue mandando sobre el de nacimiento.
    desc = detalle_registros(
        _pieza(arranque, "arranque-detalle"), salida, perfil, "ultimo",
        orden_columna="importe", orden_direccion="desc")
    importes = [f["importe"] for f in desc["filas"]]
    assert importes == sorted(importes, reverse=True)
    assert "defecto" not in desc["orden"]


def test_d7_notas_sin_scroll_horizontal_en_el_lienzo():
    # Tabla compacta con anchos por rol y texto libre reservado;
    # la completa/ampliada conserva ancho natural.
    assert "detalle-compacta" in JS
    assert "compacta: true" in JS
    assert "table-layout:fixed" in HTML
    assert ".dashboard-lienzo .pieza-cuerpo>.tabla-envoltura{" \
        "overflow-x:hidden}" in HTML
    assert "table.datos.detalle-compacta td:last-child" in HTML
    # Orden de nacimiento declarado en cabecera y total.
    assert "orden_defecto" in JS
    assert '" · por " + nombreOrdenLlano(' in JS  # en llano desde 0.11.108
    assert "aria-sort" in JS


def test_d15_columna_vacia_declarada_no_escondida():
    filas = [
        {"fecha": f"2026-01-{i % 27 + 1:02d}", "importe": 100,
         "canal": "Único", "vacio": None}
        for i in range(40)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero"),
         ("canal", "texto"), ("vacio", "texto")], filas)
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    detalle = calcular_pieza_arranque(
        _pieza(arranque, "arranque-detalle"), salida, perfil, "todo")
    # La columna sigue en el detalle tal cual viene, declarada.
    assert "vacio" in [c["nombre"] for c in detalle["columnas"]]
    assert detalle["extras"]["columnas_vacias"] == [
        {"nombre": "vacio", "filas": 40}]
    semantica = detalle["extras"]["columnas_semantica"]
    assert semantica["vacio"]["vacia_en_detalle"] is True
    assert semantica["canal"]["vacia_en_detalle"] is False
    assert "«vacio» viene vacía en las 40 filas que miras" in \
        detalle["resumen"]
    # Cabecera y chip visibles en el lienzo, también detrás.
    assert '" · vacía"' in JS
    assert "chip-columna-vacia" in JS
    assert "vacía en las " in JS
    registros = detalle_registros(
        _pieza(arranque, "arranque-detalle"), salida, perfil, "todo")
    assert registros["columnas_vacias"] == [
        {"nombre": "vacio", "filas": 40}]


def test_d21_horas_un_dia_en_llano_sin_incompleto():
    filas = [
        {"momento": f"2026-03-02 {h:02d}:15", "importe": 5 + h,
         "turno": "mañana" if h < 14 else "tarde"}
        for h in range(24)
    ] * 3
    salida = _salida(
        [("momento", "fecha_hora"), ("importe", "numero"),
         ("turno", "texto")], filas)
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    textos = []
    for pieza in arranque["definicion"]["piezas"]:
        datos = calcular_pieza_arranque(pieza, salida, perfil, "ultimo")
        textos.append(str(datos.get("resumen") or ""))
        textos.append(str((datos.get("extras") or {}).get(
            "resumen_corto") or ""))
        textos.append(str((datos.get("comparacion") or {}).get(
            "etiqueta") or ""))
    junto = " ".join(textos)
    assert "solo hay un día de datos" in junto
    assert "Del único día de datos (02/03/2026)" in junto
    assert "El único día de datos, por horas" in junto
    # Sin anterior no hay «incompleto» ni «comparación equivalente».
    assert "Incompleto" not in junto
    assert "comparación equivalente" not in junto
    assert "solo un periodo" not in junto
    # La guía tampoco promete comparación contra un anterior.
    assert "soloUnPeriodo" in JS
    assert "aún sin anterior con el que comparar" in JS


def test_d21_incompleto_sigue_con_anterior_real():
    # Ventas con meses anteriores: el último incompleto se sigue
    # declarando y comparando con el tramo equivalente.
    filas = []
    for mes in range(1, 13):
        filas += [
            {"fecha": f"2025-{mes:02d}-15", "importe": 100,
             "canal": "Web"}
        ] * 10
    filas += [
        {"fecha": "2026-02-10", "importe": 100, "canal": "Web"}
    ] * 10
    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero"),
         ("canal", "texto")], filas)
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    medida = calcular_pieza_arranque(
        _pieza(arranque, "arranque-medida"), salida, perfil, "ultimo")
    assert "Incompleto hasta" in (
        (medida.get("extras") or {}).get("resumen_corto") or "")


def test_d21_titulos_edicion_enteros_en_su_fila():
    assert ".dashboard-lienzo.editando .pieza-barra-edicion input{" in HTML
    assert "order:-1;flex:1 1 100%" in HTML
    assert 'title="\' + escapar(pieza.titulo)' in JS


def test_dt3_quitar_propuesta_no_entra_en_edicion():
    quitar = JS.split("function quitarPropuesta")[1].split(
        "function pasosGuia")[0]
    # Fuera de edición no abre sesión: anota y guarda la elección.
    assert "entrarEdicion" not in quitar
    assert 'programarGuardado("Quitar propuesta del arranque")' in quitar
    assert "El panel no se ha " in quitar
    # Dentro de edición sigue siendo cambio de sesión deshacible.
    assert "if (PD.editando)" in quitar
    assert "cambiar(anotarDescartada" in quitar
    # Añadir/cambiar propuesta sí es editar y no se toca.
    aceptar = JS.split("async function aceptarPropuesta")[1].split(
        "function quitarPropuesta")[0]
    assert "entrarEdicion()" in aceptar


def test_dt7_banda_sin_r_no_empuja_el_detalle():
    # La celda manda sobre la primera pantalla del armazón
    # (detalle/alertas), no sobre el total con piezas añadidas.
    assert "function filasPrimeraPantalla" in JS
    assert "PD.filasPrimeraPantalla = filasPrimera" in JS
    assert "disponible / filasPrimera" in JS
    # El recorte de piezas bajo el pliegue no fuerza la celda.
    assert "subidaPorRecorte(zona, filasPrimera)" in JS
    assert "yPrevia >= filasPrimera" in JS
    # Banda única y baja, R externo solo enlace oficial.
    assert ".dashboard-banda-r{padding:.28rem .6rem" in HTML
    assert "Descargar R desde CRAN (oficial)" in JS
    assert "Comprobar R" in JS


def test_version_01105():
    assert 'version = "0.11.122"' in (RAIZ / "pyproject.toml").read_text(
        encoding="utf-8")
    assert '__version__ = "0.11.122"' in (
        RAIZ / "src/etlmaster/__init__.py").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.122" in HTML
