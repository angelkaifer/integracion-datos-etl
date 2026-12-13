"""Pruebas de la fase 5 del rediseño: panel superior por grupos.

El lienzo es el protagonista: desaparece el panel lateral fijo y los
pasos viven en una cinta superior recogida (Limpiar / Unir tablas /
Operaciones) que se despliega superpuesta sin mover el lienzo, con
buscador con sinónimos de tarea y «Fijar abierto» como bandeja. El
catálogo de 33 opciones desde la fase 6.
"""

import unicodedata

from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.nodos import catalogo_menu
from etlmaster.persistencia import crear_repositorio


def _sin_acentos(texto: str) -> str:
    """Texto en minúsculas y sin acentos, como busca el panel.

    Args:
        texto: texto a normalizar.

    Returns:
        Texto normalizado.
    """
    return "".join(
        caracter
        for caracter in unicodedata.normalize("NFD", texto.lower())
        if unicodedata.category(caracter) != "Mn"
    )


def _buscar(texto: str) -> list[str]:
    """Ids que encuentra el buscador del panel, en su mismo orden.

    Replica la regla de la interfaz: todas las palabras deben aparecer
    en nombre, sinónimos o descripción; primero coincidencia en el
    nombre, después por sinónimo y por último por descripción.

    Args:
        texto: lo que escribe la persona.

    Returns:
        Ids de acción ordenados como en el panel.
    """
    buscado = _sin_acentos(texto).strip()
    palabras = buscado.split()
    resultados = []
    for grupo in catalogo_menu():
        for accion in grupo["acciones"]:
            nombre = _sin_acentos(accion["nombre"])
            sinonimos = [_sin_acentos(s) for s in accion["sinonimos"]]
            bolsa = " ".join([nombre, *sinonimos, _sin_acentos(accion["descripcion"])])
            if not all(palabra in bolsa for palabra in palabras):
                continue
            if nombre.startswith(buscado):
                rango = 0
            elif buscado in nombre:
                rango = 1
            elif any(buscado in s or s in buscado for s in sinonimos):
                rango = 2
            else:
                rango = 3
            resultados.append((rango, accion["id"]))
    return [id_ for _, id_ in sorted(resultados, key=lambda par: par[0])]


def test_catalogo_con_35_opciones_y_grupos_de_la_propuesta():
    """Menú: 14 + 9 + 33 = 56, con «Mi código Python» avanzado (0.10.58)."""
    grupos = catalogo_menu()
    assert [grupo["grupo"] for grupo in grupos] == [
        "Limpiar",
        "Unir tablas",
        "Operaciones",
    ]
    assert [len(grupo["acciones"]) for grupo in grupos] == [15, 9, 33]


def test_cada_accion_tiene_subgrupo_y_sinonimos():
    """Columnas del panel y buscador: ninguna acción queda huérfana."""
    for grupo in catalogo_menu():
        for accion in grupo["acciones"]:
            assert accion["subgrupo"], accion["id"]
            assert accion["sinonimos"], accion["id"]
            assert accion["descripcion"] and accion["ejemplo"], accion["id"]


def test_subgrupos_son_los_de_la_propuesta():
    """Limpiar: Filas/Valores/Texto. Operaciones: Crear/Dar forma/Resumir/Recetas."""
    subgrupos = {
        grupo["grupo"]: {accion["subgrupo"] for accion in grupo["acciones"]}
        for grupo in catalogo_menu()
    }
    assert subgrupos["Limpiar"] == {"Filas", "Valores", "Texto"}
    assert subgrupos["Operaciones"] == {
        "Crear columnas",
        "Dar forma",
        "Resumir",
        "Recetas y jerarquías",
        "Avanzado",
    }
    assert subgrupos["Unir tablas"] == {"Tablas"}


def test_buscador_entiende_lenguaje_de_tarea():
    """«duplicados», «BUSCARV» e «iva» encuentran su paso el primero."""
    assert _buscar("duplicados")[0] == "quitar_duplicados"
    assert _buscar("repetidos")[0] == "quitar_duplicados"
    assert _buscar("BUSCARV")[0] == "buscar_en_otra"
    assert _buscar("vlookup")[0] == "buscar_en_otra"
    assert _buscar("iva")[0] == "calculadora"
    assert _buscar("juntar meses")[0] == "apilar"
    assert _buscar("total por")[0] == "agrupar_resumir"
    assert _buscar("capitalizar")[0] == "mayusculas"
    assert "sacar_parte_fecha" in _buscar("trimestre")


def test_buscador_ignora_acentos_y_no_inventa():
    """Sin acentos se encuentra igual; lo que no existe, no aparece."""
    assert _buscar("mayusculas")[0] == "mayusculas"
    assert _buscar("MÁYÚSCULAS")[0] == "mayusculas"
    assert _buscar("xyzzy") == []


def test_unir_es_ambiguo_y_ensena_las_tres():
    """«Unir» puede ser tres cosas: ninguna se elige en silencio."""
    encontrados = _buscar("unir")
    for id_ in ("unir_tablas", "apilar", "buscar_en_otra"):
        assert id_ in encontrados


def test_api_menu_lleva_subgrupo_y_sinonimos(tmp_path):
    """El panel recibe del servidor subgrupo y sinónimos de cada paso.

    Args:
        tmp_path: carpeta temporal de pytest.
    """
    cliente = TestClient(crear_app(crear_repositorio(f"sqlite:///{tmp_path}/e.db")))
    respuesta = cliente.get("/api/menu")
    assert respuesta.status_code == 200
    grupos = respuesta.json()["grupos"]
    acciones = [accion for grupo in grupos for accion in grupo["acciones"]]
    assert len(acciones) == 57
    assert all(accion["subgrupo"] and accion["sinonimos"] for accion in acciones)


def test_interfaz_cinta_superior_sin_panel_lateral(tmp_path):
    """La página trae la cinta y el panel; el lateral ya no existe.

    Args:
        tmp_path: carpeta temporal de pytest.
    """
    cliente = TestClient(crear_app(crear_repositorio(f"sqlite:///{tmp_path}/e.db")))
    pagina = cliente.get("/").text
    assert 'id="cinta-pasos"' in pagina
    assert 'id="grupos-pasos"' in pagina
    assert 'id="panel-pasos"' in pagina
    assert "Buscar un paso" in pagina
    assert "Ctrl+K" in pagina
    assert "Fijar abierto" in pagina
    assert "menu-lateral" not in pagina
    assert "menu-acciones" not in pagina
    # Ejecutar sigue siempre visible, ahora en la cinta.
    assert 'id="boton-ejecutar"' in pagina
    assert 'id="boton-anadir-salida"' in pagina
