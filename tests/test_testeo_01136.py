"""Testeo 0.11.41: plantillas a petición, criterios visibles y huella R.

1. El catálogo no se abre solo al entrar en Proyectos.
2. Validación/calidad y piezas estadísticas enseñan tipo, formato
   exigido y criterio aplicado donde se eligen, sin ayuda oculta.
3. La descarga guiada de R enseña en Ajustes qué se comprueba
   (MD5, SHA-256, firmante) y las opciones guiadas; firmante exacto
   y paquetes solo desde CRAN con huella.
4. «Partir o unir columnas de texto» enseña su ejemplo en azul en
   la tarjeta del catálogo.
5. «Limpiar un Excel» y «Hacer un gráfico de tus datos» son
   generales, buscables y crean un proyecto que funciona.
"""

import csv
import io
import re
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import r_externo
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.catalogo_fase2 import buscar_catalogo, metadatos_plantilla
from etlmaster.persistencia import crear_repositorio
from etlmaster.plantillas import plantilla_por_id
from etlmaster.r_externo import MotorRscript

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


@pytest.fixture()
def servicio(tmp_path):
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


@pytest.fixture()
def cliente(servicio):
    return TestClient(crear_app(servicio))


# -- 1. Nada se abre solo ----------------------------------------------


def test_plantillas_no_se_abren_solas_al_entrar_en_proyectos():
    mostrar = HTML.split("function mostrarEtapa(etapa) {", 1)[1].split(
        "/* Ofrece ir a otra etapa", 1
    )[0]
    assert "boton-plantillas" not in mostrar
    assert "catalogoVisto" not in HTML
    # Solo a petición: el botón visible sigue abriendo el catálogo.
    assert 'id="boton-plantillas">Ver las plantillas' in HTML
    assert '$("boton-plantillas").addEventListener("click"' in HTML


# -- 2. Criterios visibles ----------------------------------------------


def test_calidad_ensena_tipo_formato_y_criterio_donde_se_elige():
    fila = HTML.split("function filaCalidadHtml", 1)[1].split("/* «Cambiar valores»", 1)[0]
    assert "data-criterio-calidad" in fila
    assert "criterioCalidadTexto" in HTML
    criterio = HTML.split("function criterioCalidadTexto", 1)[1].split(
        "function filaCalidadHtml", 1
    )[0]
    for texto in ("Tipo de columna:", "Formato exigido:", "Criterio aplicado:"):
        assert texto in criterio, texto
    # Al cambiar columna/regla/formato el criterio se repinta en vivo.
    actualizar = HTML.split("function actualizarCamposCalidad(fila) {", 1)[1].split(
        "/* El esquema trae también", 1
    )[0]
    assert "data-criterio-calidad" in actualizar
    assert "criterioCalidadTexto" in actualizar


def test_pieza_estadistica_ensena_tipo_formato_y_criterio():
    assert "function criterioPiezaBancoHtml" in HTML
    criterio = HTML.split("function criterioPiezaBancoHtml", 1)[1].split(
        "function pintarConfigBanco", 1
    )[0]
    for texto in ("Tipo de columna:", "Formato exigido:", "Criterio aplicado:"):
        assert texto in criterio, texto
    pintar = (
        HTML.split("function pintarConfigBanco() {", 1)[1].split("function conectarConfigBanco", 1)[
            0
        ]
        if "function conectarConfigBanco" in HTML
        else HTML.split("function pintarConfigBanco() {", 1)[1][:4000]
    )
    assert "criterioPiezaBancoHtml(pieza, catalogoPieza)" in pintar


# -- 3. Huella R visible y defectos --------------------------------------


def test_estado_r_declara_que_se_comprueba_y_opciones_guiadas(tmp_path):
    motor = MotorRscript(datos_dir=tmp_path, rscript_path="/no/existe/Rscript")
    estado = motor.estado()
    verificacion = estado["verificacion_descarga"]
    assert verificacion["version"] == r_externo.VERSION_R_GUIADA
    assert verificacion["url_instalador"] == r_externo.url_instalador_r()
    assert verificacion["md5"] == r_externo.MD5_INSTALADOR_R_GUIADA
    assert verificacion["sha256"] == r_externo.SHA256_INSTALADOR_R_GUIADA
    assert verificacion["firmantes_aceptados"] == list(r_externo.FIRMANTES_R_ACEPTADOS)
    opciones = " ".join(verificacion["opciones_guiadas"]).lower()
    for texto in ("última versión", "cran", "comprobar r", "sha-256"):
        assert texto in opciones, texto


def test_ajustes_ensena_la_verificacion_r_sin_ayuda_oculta():
    tarjeta = HTML.split("<h2>R, el lenguaje del banco</h2>", 1)[1].split("<h2>Parquet", 1)[0]
    assert 'id="verificacion-r"' in tarjeta
    # Visible: no dentro de un <details> cerrado.
    antes = tarjeta.split('id="verificacion-r"', 1)[0]
    assert antes.count("<details") == antes.count("</details>")
    pintar = HTML.split("function pintarEstadoR(estadoR) {", 1)[1].split(
        "async function cargarEstadoR()", 1
    )[0]
    assert "verificacion_descarga" in pintar
    for texto in ("Descarga oficial de R", "última versión", "Comprobar R", "Opciones guiadas"):
        assert texto in pintar, texto


def test_firmante_por_subcadena_no_se_acepta():
    for sujeto in (
        "CN=Martyn Plummer Falso, O=Martyn Plummer Falso, C=GB",
        "CN=Otra Persona, O=Martyn Plummer, C=GB",
        "CN=R Foundation Falsa, O=R Foundation Falsa, C=AT",
    ):
        valida, _ = MotorRscript._decision_firma("Valid", sujeto, True)
        assert valida is False, sujeto
    valida, _ = MotorRscript._decision_firma(
        "Valid", "CN=Martyn Plummer, O=Martyn Plummer, ST=West Midlands, C=GB", True
    )
    assert valida is True


def test_descarga_paquete_r_solo_https_cran_con_tope(tmp_path, monkeypatch):
    """Un paquete redirigido fuera de CRAN no se guarda ni se instala."""
    import contextlib
    from types import SimpleNamespace

    import httpx

    respuesta = SimpleNamespace(
        status_code=302,
        headers={"location": "https://ejemplo.invalid/paquete.tar.gz"},
        raise_for_status=lambda: None,
        iter_bytes=lambda chunk_size: iter([b"x"]),
    )
    pedidos = []

    @contextlib.contextmanager
    def falso_stream(metodo, url, **kwargs):
        pedidos.append(url)
        yield respuesta

    monkeypatch.setattr(httpx, "stream", falso_stream)
    destino = tmp_path / "paquete.tar.gz"
    with pytest.raises(ValueError, match="CRAN"):
        MotorRscript._descargar_paquete(r_externo.url_paquete_cran("ejemplo", "1.0"), destino)
    assert not destino.exists()
    # La redirección fuera de CRAN se valida antes de pedirla:
    # solo se hizo el primer GET, nunca el del destino desviado.
    assert len(pedidos) == 1


# -- 4. Ejemplo en azul en la tarjeta ------------------------------------


def test_partir_unir_ejemplo_azul_visible_en_tarjeta(cliente):
    plantilla = plantilla_por_id("gen-partir-unir-texto")
    assert "Ana García" in plantilla["ejemplo_guiado"]["entrada"]
    salida = plantilla["ejemplo_guiado"]["salida"]
    assert "Ana" in salida and "García" in salida
    tarjeta = HTML.split("function tarjetaPlantilla", 1)[1].split("/* Búsqueda de plantillas", 1)[0]
    assert "ejemplo-plantilla" in tarjeta
    assert "ejemplo_guiado" in tarjeta
    estilo = re.search(r"\.ejemplo-plantilla\{([^}]*)\}", HTML)
    assert estilo and "color:" in estilo.group(1)
    assert "blue" in estilo.group(1) or "#0" in estilo.group(1) or "var(--" in estilo.group(1)
    catalogo = {p["id"]: p for p in cliente.get("/api/plantillas").json()}
    assert "Ana García" in catalogo["gen-partir-unir-texto"]["ejemplo_guiado"]["entrada"]


# -- 5. Generales nuevas --------------------------------------------------


@pytest.mark.parametrize(
    ("plantilla_id", "nombre", "busqueda"),
    [
        ("gen-limpiar-excel", "Limpiar un Excel", "limpiar un excel"),
        ("gen-hacer-grafico", "Hacer un gráfico de tus datos", "hacer un grafico"),
    ],
)
def test_general_nueva_visible_buscable(cliente, plantilla_id, nombre, busqueda):
    plantilla = plantilla_por_id(plantilla_id)
    assert plantilla is not None and plantilla["nombre"] == nombre
    assert plantilla["sector"] == "General"
    assert plantilla["ejemplo_guiado"]["entrada"]
    meta = metadatos_plantilla(plantilla_id)
    assert meta["sector"] == "General" and meta["variantes"]
    resultados = buscar_catalogo(busqueda)
    assert resultados and resultados[0]["plantilla_id"] == plantilla_id, resultados[:3]
    catalogo = {p["id"]: p for p in cliente.get("/api/plantillas").json()}
    assert catalogo[plantilla_id]["sector"] == "General"
    assert catalogo[plantilla_id]["nombre"] == nombre


def _crear_y_ejecutar(cliente, servicio, plantilla_id, datos):
    creada = cliente.post("/api/proyectos/desde-plantilla", json={"plantilla_id": plantilla_id})
    assert creada.status_code == 201, creada.text
    proyecto_id = creada.json()["id"]
    detalle = servicio.detalle_proyecto(proyecto_id)
    for fuente in detalle["fuentes"]:
        servicio.recargar_fuente(
            proyecto_id, fuente["id"], fuente["nombre"], datos[fuente["nombre"]]
        )
    servicio.ejecutar_transformacion(proyecto_id)
    salida = servicio.listar_salidas(proyecto_id)[0]
    contenido, _, _ = servicio.descargar_salida(proyecto_id, salida["id"], "csv")
    return proyecto_id, list(
        csv.DictReader(io.StringIO(contenido.decode("utf-8-sig")), delimiter=";")
    )


def test_limpiar_un_excel_crea_proyecto_que_funciona(cliente, servicio):
    datos = {
        "excel-sucio.csv": (
            "entidad;fecha;importe\n"
            " Ana García ;2026-01-05;1.234,56 €\n"
            "Ana García;2026-01-05;1234,56\n"
            "Luis Ruiz;2026-01-06;\n"
            "Marta Sol;2026-01-07;80,00\n"
        ).encode()
    }
    _, filas = _crear_y_ejecutar(cliente, servicio, "gen-limpiar-excel", datos)
    assert [f["entidad"] for f in filas] == ["Ana García", "Marta Sol"]
    assert sum(Decimal(f["importe"].replace(",", ".")) for f in filas) == Decimal("1314.56")


def test_hacer_un_grafico_crea_proyecto_que_funciona(cliente, servicio):
    datos = {"datos.csv": (b"grupo;importe\nTienda;100\nOnline;50\nTienda;25\n")}
    proyecto_id, filas = _crear_y_ejecutar(cliente, servicio, "gen-hacer-grafico", datos)
    assert [(f["grupo"], Decimal(f["importe_total"].replace(",", "."))) for f in filas] == [
        ("Tienda", Decimal("125")),
        ("Online", Decimal("50")),
    ]
    informes = servicio.dashboard(proyecto_id)["informes"]
    assert informes and informes[0]["nombre"]
    banco = servicio.obtener_banco(proyecto_id)
    tipos = {pieza["tipo"] for pieza in banco["piezas"]}
    assert "grafico" in tipos, tipos


def test_version_01137_en_testeo():
    assert 'version = "0.11.41"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.41"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## [0.11.41]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
