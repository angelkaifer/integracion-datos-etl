"""Testeo 5, Trabajo (0.10.63): puntos 5 y 7.

5. Angel sigue sin entender para qué se usa realmente la unión: el
   editor de «Unir dos tablas» enseña el ejemplo pedidos+clientes al
   abrirlo, visible y sin pasar por el ⓘ, con qué pasa si un pedido
   no empareja según «Qué filas se quedan». La descripción, el ejemplo
   de la ayuda y la ayuda del campo cuentan lo mismo en llano, con
   JOIN solo como alias secundario. La semántica no cambia: el
   ejemplo explicado es el que de verdad ejecuta la unión.
7. El ⚠ de la cabecera de una columna con aviso, en el panel de
   datos, es un botón propio hermano del de ordenar (nunca anidado)
   que alterna «solo filas con errores»: un clic activa y otro
   desactiva, sincronizado con el conmutador Todas/Solo… y con el
   contador de la misma consulta (cifras que se ven = filas que
   llegan), accesible y con el foco de vuelta en el mismo ⚠.
"""

import re
from pathlib import Path

from etlmaster.nodos import accion_por_id, ejecutar_accion
from etlmaster.panel_datos import consultar_panel, preparar_fuente
from etlmaster.tipos import Columna
from fabricas import hacer_tabla

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src" / "etlmaster" / "interfaz.html").read_text(encoding="utf-8")


# --- Punto 5: la unión explicada donde se usa ------------------------------


def test_union_descripcion_ejemplo_pedidos_clientes_en_llano():
    accion = accion_por_id("unir_tablas")
    descripcion = accion["descripcion"]
    # El ejemplo de pyme va primero; JOIN es solo el alias secundario.
    assert "tu tabla de pedidos tiene pedido, cliente e importe" in descripcion
    assert "tu tabla de clientes tiene cliente, nombre y teléfono" in descripcion
    assert "sin teclearlos ni copiarlos a mano" in descripcion
    assert "le añade su nombre y su teléfono a esa fila" in descripcion
    assert descripcion.index("pedidos") < descripcion.index("JOIN")
    assert "no necesitas saber SQL" in descripcion
    # Qué pasa si un pedido no empareja, según el tipo de unión.
    assert "Si un pedido no empareja con ningún cliente" in descripcion
    assert "«todas las de la principal»" in descripcion
    assert "el nombre y el teléfono salen vacíos" in descripcion
    assert "«solo las que coinciden en las dos» ese pedido no sale" in descripcion
    assert "«todas las de las dos»" in descripcion
    assert "clientes sin pedidos" in descripcion
    # El ejemplo de la ayuda es el mismo, con las columnas de cada tabla.
    assert "Pedidos (pedido, cliente, importe)" in accion["ejemplo"]
    assert "clientes (cliente, nombre, teléfono)" in accion["ejemplo"]
    # Y la ayuda de «Qué filas se quedan» lo dice junto al desplegable.
    modo = next(p for p in accion["parametros"] if p["clave"] == "modo")
    assert "un pedido cuyo cliente no está en tu tabla de clientes" in modo["ayuda"]
    assert "el pedido se queda" in modo["ayuda"]
    assert "ese pedido no sale" in modo["ayuda"]


def test_union_ejemplo_visible_en_el_editor_sin_pasar_por_la_ayuda():
    # Bloque propio en el diálogo, con las tres mini-tablas del ejemplo.
    bloque = re.search(
        r'<section class="ejemplo-union" id="dialogo-nodo-ejemplo-union".*?</section>',
        INTERFAZ,
        re.DOTALL,
    )
    assert bloque, "falta el ejemplo visible de la unión en el editor"
    html = bloque.group(0)
    for texto in (
        "Para qué sirve, con un ejemplo",
        "Tu tabla de pedidos",
        "Tu tabla de clientes",
        "Pedidos ya completados",
        "sin\n      teclearlos ni copiarlos a mano",
        "Ana Ruiz",
        "600 111 222",
        "(vacío)",
        "El pedido P-2 no empareja con ningún cliente",
        "«todas las de la principal»",
        "«solo las que coinciden en\n      las dos»",
        "«todas las de\n      las dos»",
        "se llama\n      JOIN",
    ):
        assert texto in html, texto
    for columna in ("pedido", "cliente", "importe", "nombre", "teléfono"):
        assert f">{columna}</th>" in html or f">{columna}</th>" in html.replace(
            ' class="clave-compartida"', ""
        )
    # No vive dentro del párrafo de descripción que esconde el ⓘ.
    descripcion = re.search(r'id="dialogo-nodo-descripcion"[^>]*>(.*?)</p>', INTERFAZ, re.DOTALL)
    assert descripcion and "ejemplo-union" not in descripcion.group(1)
    # Al abrir el editor se enseña solo en «Unir dos tablas».
    assert '$("dialogo-nodo-ejemplo-union").hidden =' in INTERFAZ
    assert 'accion.id === "unir_tablas"' in INTERFAZ


def _pedidos():
    return hacer_tabla(
        [("pedido", "texto"), ("cliente", "texto"), ("importe", "numero")],
        [
            {"pedido": "P-1", "cliente": "C-7", "importe": "120"},
            {"pedido": "P-2", "cliente": "C-9", "importe": "45"},
        ],
    )


def _clientes():
    return hacer_tabla(
        [("cliente", "texto"), ("nombre", "texto"), ("telefono", "texto")],
        [
            {"cliente": "C-7", "nombre": "Ana Ruiz", "telefono": "600 111 222"},
            {"cliente": "C-8", "nombre": "Luis Paz", "telefono": "600 333 444"},
        ],
    )


def _unir(modo):
    return ejecutar_accion(
        "unir_tablas",
        {
            "clave_principal": "cliente",
            "clave_secundaria": "cliente",
            "columnas_secundaria_a_anadir": ["nombre", "telefono"],
            "modo": modo,
        },
        [_pedidos(), _clientes()],
    )


def test_union_lo_explicado_es_lo_que_ejecuta_sin_cambiar_semantica():
    # «Todas las de la principal»: P-1 completado, P-2 se queda vacío.
    resultado = _unir("conservar_todas_principal")
    assert resultado.tabla.nombres() == [
        "pedido",
        "cliente",
        "importe",
        "nombre",
        "telefono",
    ]
    assert resultado.tabla.filas == (
        {
            "pedido": "P-1",
            "cliente": "C-7",
            "importe": "120",
            "nombre": "Ana Ruiz",
            "telefono": "600 111 222",
        },
        {
            "pedido": "P-2",
            "cliente": "C-9",
            "importe": "45",
            "nombre": None,
            "telefono": None,
        },
    )
    # «Solo las que coinciden en las dos»: P-2 no sale.
    resultado = _unir("solo_coinciden")
    assert [fila["pedido"] for fila in resultado.tabla.filas] == ["P-1"]
    # «Todas las de las dos»: también el cliente sin pedidos, vacío.
    resultado = _unir("conservar_todas_ambas")
    assert len(resultado.tabla.filas) == 3
    assert resultado.tabla.filas[2] == {
        "pedido": None,
        "cliente": "C-8",
        "importe": None,
        "nombre": "Luis Paz",
        "telefono": "600 333 444",
    }
    # «Solo las de la principal sin coincidencia»: justo el que falta.
    resultado = _unir("solo_sin_coincidencia_principal")
    assert [fila["pedido"] for fila in resultado.tabla.filas] == ["P-2"]


# --- Punto 7: el ⚠ de la columna alterna «solo filas con errores» ---------


def _cabecera_panel() -> str:
    inicio = INTERFAZ.index("function tablaPanelHtml()")
    fin = INTERFAZ.index("function pintarCuerpoPanel()")
    return INTERFAZ[inicio:fin]


def test_panel_aviso_es_boton_hermano_no_anidado_en_ordenar():
    cabecera = _cabecera_panel()
    # Ordenar y ⚠ cuelgan del mismo envoltorio, como hermanos.
    assert '<span class="cabecera-columna">' in cabecera
    assert 'class="ordenar" data-ordenar="' in cabecera
    assert 'class="aviso-columna-boton"' in cabecera
    assert 'data-solo-errores-columna="' in cabecera
    # El ⚠ ya no va dentro del botón de ordenar: el tramo que construye
    # ese botón (hasta su </button>) no contiene el símbolo.
    ordenar = cabecera[cabecera.index('class="ordenar"') : cabecera.index("</span></button>")]
    assert "⚠" not in ordenar
    # El símbolo visible va aria-hidden dentro de su propio botón.
    assert '<span aria-hidden="true">⚠</span></button>' in cabecera
    # Estado y etiqueta en llano, en los dos sentidos del alternancia.
    assert "'aria-pressed=\"' + String(soloErrores)" in cabecera
    assert "Ver solo las filas con errores: hay valores que no " in cabecera
    assert "encajan en «" in cabecera
    assert "Estás viendo solo las filas con errores. Pulsa el aviso " in cabecera
    assert "otra vez para ver todas las filas" in cabecera
    # Objetivo táctil digno y foco visible, con estado activo distinto.
    assert "button.aviso-columna-boton{flex:0 0 auto;min-width:44px;min-height:44px;" in INTERFAZ
    assert "button.aviso-columna-boton:focus-visible{outline:3px solid var(--foco);" in INTERFAZ
    assert 'button.aviso-columna-boton[aria-pressed="true"]{' in INTERFAZ


def test_panel_aviso_alterna_y_sincroniza_con_el_conmutador():
    # Clic en el ⚠ (botón nativo: también Enter/Espacio) alterna.
    assert 'cuerpo.querySelectorAll("[data-solo-errores-columna]")' in INTERFAZ
    assert "alternarSoloErroresPanel(boton.dataset.soloErroresColumna)" in INTERFAZ
    assert "fijarSoloErroresPanel(!estado.panelConsulta.soloErrores, columnaAviso)" in INTERFAZ
    # Un solo sitio cambia el estado y sincroniza los tres controles.
    fijar = INTERFAZ[
        INTERFAZ.index("function fijarSoloErroresPanel") : INTERFAZ.index(
            "function alternarSoloErroresPanel"
        )
    ]
    assert "consulta.soloErrores = valor;" in fijar
    assert "consulta.pagina = 1;" in fijar
    assert '$("panel-datos-todas").setAttribute("aria-pressed", String(!valor));' in fijar
    assert '$("panel-datos-solo-errores").setAttribute("aria-pressed", String(valor));' in fijar
    assert 'querySelectorAll("[data-solo-errores-columna]")' in fijar
    assert "Viendo solo las filas con errores" in fijar
    assert "Viendo todas las filas." in fijar
    assert "cargarDatosPanel();" in fijar
    # El conmutador de siempre conserva su sentido: Todas apaga, Solo enciende.
    assert (
        '$("panel-datos-todas").addEventListener("click", () =>\n  fijarSoloErroresPanel(false));'
        in INTERFAZ
    )
    assert (
        '$("panel-datos-solo-errores").addEventListener("click", () =>\n'
        "  fijarSoloErroresPanel(true));" in INTERFAZ
    )
    # Tras repintar, el foco vuelve al mismo ⚠ para desactivar con teclado.
    assert "estado.panelAvisoPendienteFoco = columnaAviso;" in INTERFAZ
    assert "'[data-solo-errores-columna=\"'" in INTERFAZ
    # La ayuda de Trabajo lo dice.
    assert "el ⚠ de la cabecera de una columna es un botón" in INTERFAZ


def test_panel_cuentas_reconciliadas_al_alternar_solo_errores():
    columnas = (Columna("cliente", "texto"), Columna("importe", "numero"))
    datos = preparar_fuente(
        columnas,
        [
            {"cliente": "Ana", "importe": "120"},
            {"cliente": "Luis", "importe": "no es un número"},
            {"cliente": "Marta", "importe": "45"},
            {"cliente": "Ana", "importe": "tampoco"},
        ],
    )
    todas = consultar_panel(datos, limite=100)
    assert todas["total"] == 4
    assert todas["total_general"] == 4
    assert todas["total_filas_error"] == 2
    aviso = {c["nombre"]: c["con_aviso"] for c in todas["columnas"]}
    assert aviso == {"cliente": False, "importe": True}

    solo = consultar_panel(datos, limite=100, solo_errores=True)
    # La cifra del botón/contador es la de las filas que llegan.
    assert solo["total"] == solo["total_filas_error"] == 2
    assert solo["total_general"] == 4
    assert solo["mostrando"] == 2
    assert all(fila["es_error"] for fila in solo["filas_panel"])
    assert [fila["valores"]["cliente"] for fila in solo["filas_panel"]] == [
        "Luis",
        "Ana",
    ]
    # El ⚠ sigue en la cabecera con el filtro activo: el segundo clic
    # puede desactivarlo y volver a las 4.
    aviso_solo = {c["nombre"]: c["con_aviso"] for c in solo["columnas"]}
    assert aviso_solo == {"cliente": False, "importe": True}

    # Con búsqueda a la vez, la cuenta sigue reconciliada.
    buscadas = consultar_panel(datos, limite=100, buscar="ana", solo_errores=True)
    assert buscadas["total"] == buscadas["total_filas_error"] == 1
    assert buscadas["filas_panel"][0]["valores"]["importe"] == "tampoco"


def test_version_01063_en_todas_partes():
    assert 'version = "0.10.72"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.72"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.72)" in (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "## [0.10.63]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
