"""Salida con nombre de origen, Exportar resumido e Informes en Salida (0.10.40).

Puntos 9, 10 y 11 del testeo de Angel: si no renombró el nodo Salida, la
salida se presenta con el nombre del archivo de origen sin extensión
(«nombre1 / nombre2» en una unión, sin duplicados); exportar se resume
en un desplegable junto a «Ver esta salida» con Archivo (icono y nombre
de cada formato), Foto de los datos y Base de datos, sin perder ninguna
acción; y el espacio liberado deja en Salida la sección «Informes» como
resumen y acceso, sin redirección automática.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Salida, es_nombre_salida_por_defecto
from etlmaster.persistencia import crear_repositorio

AHORA = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
CSV = b"id,importe\n1,10\n2,20\n"
INTERFAZ = (
    Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html"
).read_text(encoding="utf-8")
FORMATOS = [
    "csv",
    "xlsx",
    "ods",
    "json",
    "jsonl",
    "xml",
    "tsv",
    "yaml",
    "html",
    "sqlite",
    "avro",
    "parquet",
    "feather",
    "orc",
]


@pytest.fixture
def servicio(tmp_path: Path):
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'prueba.db'}")
    yield Servicio(repo, reloj=lambda: AHORA)
    repo.cerrar()


def _proyecto_con_salida(
    servicio: Servicio,
    archivos: list[str],
    nombre_salida: str = "Salida 1",
    nombre_propio: bool | None = None,
    conectar: bool = True,
) -> tuple[str, str]:
    """Proyecto con las fuentes dadas unidas (apilar) en una salida."""
    proyecto = servicio.crear_proyecto("Prueba")
    sufijo = proyecto["id"][:8]
    for indice, archivo in enumerate(archivos):
        # Contenido distinto por fuente: la misma huella se rechaza.
        servicio.subir_fuente(
            proyecto["id"],
            archivo,
            f"id,importe\n{indice + 1},{10 + indice}\n".encode(),
        )
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuentes = [n for n in flujo["nodos"] if n["tipo"] == "fuente"]
    nodos = list(flujo["nodos"])
    conexiones = []
    if conectar and len(fuentes) > 1:
        nodos.append(
            {
                "id": f"union-{sufijo}",
                "tipo": "accion",
                "accion": "apilar",
                "fuente_id": None,
                "nombre": "Apilar",
                "parametros": {},
                "x": 400,
                "y": 40,
            }
        )
        conexiones += [
            {
                "id": f"c-{sufijo}-{i}",
                "origen_id": fuente["id"],
                "destino_id": f"union-{sufijo}",
                "salida": "correcta",
                "puerto": i,
            }
            for i, fuente in enumerate(fuentes)
        ]
        origen_salida = f"union-{sufijo}"
    elif conectar:
        origen_salida = fuentes[0]["id"]
    else:
        origen_salida = None
    nodo_salida = {
        "id": f"salida-{sufijo}",
        "tipo": "salida",
        "accion": None,
        "fuente_id": None,
        "nombre": nombre_salida,
        "parametros": {},
        "x": 700,
        "y": 40,
    }
    if nombre_propio is not None:
        nodo_salida["nombre_propio"] = nombre_propio
    nodos.append(nodo_salida)
    if origen_salida:
        conexiones.append(
            {
                "id": f"c-salida-{sufijo}",
                "origen_id": origen_salida,
                "destino_id": f"salida-{sufijo}",
                "salida": "correcta",
                "puerto": 0,
            }
        )
    servicio.guardar_flujo(proyecto["id"], nodos, conexiones)
    salida = servicio.listar_salidas(proyecto["id"])[0]
    return proyecto["id"], salida["id"]


def test_nombre_de_origen_sin_extension(servicio: Servicio) -> None:
    proyecto_id, _ = _proyecto_con_salida(servicio, ["pedidos noviembre.csv"])
    salida = servicio.listar_salidas(proyecto_id)[0]
    assert salida["nombre"] == "pedidos noviembre"
    assert salida["nombre_guardado"] == "Salida 1"
    assert salida["nombre_propio"] is False
    # En el lienzo también se presenta así.
    nodo = next(n for n in servicio.obtener_flujo(proyecto_id)["nodos"] if n["tipo"] == "salida")
    assert nodo["nombre_visible"] == "pedidos noviembre"


def test_union_de_dos_y_de_tres_en_orden(servicio: Servicio) -> None:
    proyecto_id, _ = _proyecto_con_salida(
        servicio, ["pedidos noviembre.csv", "clientes_zaragoza.csv"]
    )
    assert servicio.listar_salidas(proyecto_id)[0]["nombre"] == (
        "pedidos noviembre / clientes_zaragoza"
    )
    proyecto_id, _ = _proyecto_con_salida(servicio, ["a.csv", "b.csv", "c.csv"])
    assert servicio.listar_salidas(proyecto_id)[0]["nombre"] == "a / b / c"


def test_union_sin_duplicados(servicio: Servicio) -> None:
    # Dos archivos con el mismo nombre base: una sola vez en el compuesto.
    proyecto_id, _ = _proyecto_con_salida(servicio, ["pedidos.csv", "pedidos.tsv"])
    assert servicio.listar_salidas(proyecto_id)[0]["nombre"] == "pedidos"


def test_renombrada_respetada_en_todas_partes(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(
        servicio, ["pedidos noviembre.csv"], nombre_salida="Ventas limpias"
    )
    servicio.ejecutar_transformacion(proyecto_id)
    assert servicio.listar_salidas(proyecto_id)[0]["nombre"] == "Ventas limpias"
    assert servicio.descargar_salida(proyecto_id, salida_id, "csv")[1] == ("Ventas limpias.csv")
    foto = servicio.guardar_foto_salida(proyecto_id, salida_id, "", "2026-11-30")
    assert foto["nombre"] == "Ventas limpias · foto 30/11/2026"
    assert foto["detalle"]["salida_nombre"] == "Ventas limpias"
    # Selector de salida en informes (dashboard).
    assert servicio.dashboard(proyecto_id)["salidas"][0]["nombre"] == "Ventas limpias"


def test_renombrar_a_otro_salida_n_tambien_es_propio(servicio: Servicio) -> None:
    # Sin marca en el dato (cliente antiguo): cambiar el nombre renombra,
    # aunque escriba otro «Salida N», y se respeta tal cual.
    proyecto_id, _ = _proyecto_con_salida(servicio, ["pedidos.csv"])
    flujo = servicio.obtener_flujo(proyecto_id)
    for nodo in flujo["nodos"]:
        nodo.pop("nombre_propio", None)
        nodo.pop("nombre_visible", None)
        if nodo["tipo"] == "salida":
            nodo["nombre"] = "Salida 7"
    servicio.guardar_flujo(proyecto_id, flujo["nodos"], flujo["conexiones"])
    salida = servicio.listar_salidas(proyecto_id)[0]
    assert salida["nombre"] == "Salida 7"
    assert salida["nombre_propio"] is True


def test_sin_origen_conocido_queda_salida_n(servicio: Servicio) -> None:
    proyecto_id, _ = _proyecto_con_salida(servicio, ["pedidos.csv"], conectar=False)
    assert servicio.listar_salidas(proyecto_id)[0]["nombre"] == "Salida 1"


def test_descarga_y_foto_con_nombre_de_origen(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(
        servicio, ["pedidos noviembre.csv", "clientes_zaragoza.csv"]
    )
    servicio.ejecutar_transformacion(proyecto_id)
    contenido, nombre, _mime = servicio.descargar_salida(proyecto_id, salida_id, "csv")
    assert nombre == "pedidos noviembre - clientes_zaragoza.csv"
    assert b"importe" in contenido
    foto = servicio.guardar_foto_salida(proyecto_id, salida_id, "", "2026-11-30")
    assert foto["nombre"] == ("pedidos noviembre / clientes_zaragoza · foto 30/11/2026")
    # Selector de informes con el nombre compuesto.
    assert servicio.dashboard(proyecto_id)["salidas"][0]["nombre"] == (
        "pedidos noviembre / clientes_zaragoza"
    )


def test_todos_los_formatos_siguen_descargando(servicio: Servicio) -> None:
    # Inventario de exportación conservado: los 14 formatos de siempre.
    proyecto_id, salida_id = _proyecto_con_salida(servicio, ["pedidos.csv"])
    servicio.ejecutar_transformacion(proyecto_id)
    import importlib.util

    for formato in FORMATOS:
        assert f'id: "{formato}"' in INTERFAZ
        if formato in ("parquet", "feather", "orc") and (
            importlib.util.find_spec("pyarrow") is None
        ):
            # Sin el extra parquet, el error llano de siempre; el formato
            # sigue ofrecido en el cuadro Archivo.
            with pytest.raises(ValueError, match="extra opcional"):
                servicio.descargar_salida(proyecto_id, salida_id, formato)
            continue
        contenido, nombre, _mime = servicio.descargar_salida(proyecto_id, salida_id, formato)
        assert contenido, formato
        assert nombre.startswith("pedidos"), (formato, nombre)


def test_marca_nombre_propio_dominio_y_migracion(tmp_path: Path) -> None:
    assert es_nombre_salida_por_defecto("Salida 12")
    assert not es_nombre_salida_por_defecto("Ventas limpias")
    # Datos antiguos sin marca: se deduce del nombre.
    assert Salida("s", "p", "n", "Salida 1", ()).nombre_propio is False
    assert Salida("s", "p", "n", "Ventas", ()).nombre_propio is True
    assert Salida("s", "p", "n", "Salida 1", (), nombre_propio=True).nombre_propio

    # Migración 0010 sobre una base de la 0009: «Salida N» queda por
    # defecto y cualquier otro nombre, propio.
    from alembic import command
    from sqlalchemy import text

    from etlmaster.persistencia import _configuracion_alembic

    repo = crear_repositorio(f"sqlite:///{tmp_path / 'vieja.db'}")
    configuracion = _configuracion_alembic()
    with repo.motor.begin() as conexion:
        configuracion.attributes["connection"] = conexion
        command.downgrade(configuracion, "0009")
        conexion.execute(
            text(
                "INSERT INTO proyectos (id, nombre, creado_en) "
                "VALUES ('p1', 'Viejo', '2026-12-01T00:00:00+00:00')"
            )
        )
        for indice, nombre in enumerate(("Salida 1", "Ventas limpias", "Salida 23")):
            conexion.execute(
                text(
                    "INSERT INTO salidas (id, proyecto_id, nodo_id, nombre, "
                    "esquema_json, orden) VALUES (:id, 'p1', :nodo, :nombre, '[]', :orden)"
                ),
                {"id": f"s{indice}", "nodo": f"n{indice}", "nombre": nombre, "orden": indice},
            )
            conexion.execute(
                text(
                    "INSERT INTO nodos (id, proyecto_id, tipo, accion, fuente_id, "
                    "nombre, parametros_json, x, y, orden, padre_id) VALUES "
                    "(:id, 'p1', 'salida', NULL, NULL, :nombre, '{}', 0, 0, :orden, NULL)"
                ),
                {"id": f"n{indice}", "nombre": nombre, "orden": indice},
            )
        command.upgrade(configuracion, "head")
    salidas = repo.listar_salidas("p1")
    assert [s.nombre_propio for s in salidas] == [False, True, False]
    nodos, _conexiones = repo.cargar_flujo("p1")
    assert [n.nombre_propio for n in nodos] == [False, True, False]
    repo.cerrar()


def test_resumen_informes_para_salida(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio, ["pedidos.csv"])
    assert servicio.resumen_informes(proyecto_id) == []
    servicio.ejecutar_transformacion(proyecto_id)
    servicio.crear_informe(proyecto_id, "Importe por id", salida_id, ["id"], "sumar", "importe")
    resumen = servicio.resumen_informes(proyecto_id)
    assert len(resumen) == 1
    assert resumen[0]["nombre"] == "Importe por id"
    assert resumen[0]["salida_nombre"] == "pedidos"
    assert resumen[0]["actualizado_en"] is not None


def test_api_resumen_informes(tmp_path: Path) -> None:
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'api.db'}")
    cliente = TestClient(crear_app(Servicio(repo, reloj=lambda: AHORA)))
    proyecto = cliente.post("/api/proyectos", json={"nombre": "P"}).json()
    respuesta = cliente.get(f"/api/proyectos/{proyecto['id']}/informes/resumen")
    assert respuesta.status_code == 200
    assert respuesta.json() == []
    repo.cerrar()


def test_interfaz_desplegable_exportar_y_cuadros() -> None:
    # Botón junto a «Ver esta salida», accesible, con las 3 opciones.
    assert 'aria-haspopup="menu"' in INTERFAZ
    assert 'aria-expanded="false"' in INTERFAZ
    assert "Exportar ▾" in INTERFAZ
    for opcion in ("archivo", "foto", "bd"):
        assert f'data-exportar-opcion="{opcion}"' in INTERFAZ
    for texto in ("Archivo…", "Foto de los datos…", "Base de datos…"):
        assert texto in INTERFAZ
    # Teclado: flechas, Escape con vuelta de foco y clic fuera.
    assert 'evento.key === "Escape"' in INTERFAZ
    assert 'evento.key === "ArrowDown"' in INTERFAZ
    assert "cerrarMenusExportar" in INTERFAZ
    assert "boton.focus()" in INTERFAZ
    # Cuadros con las acciones de siempre: formatos con icono y nombre,
    # foto y BD completos (probar, previa, exportar).
    for id_dialogo in (
        "dialogo-exportar-archivo",
        "dialogo-exportar-foto",
        "dialogo-exportar-bd",
    ):
        assert f'id="{id_dialogo}"' in INTERFAZ
    assert "icono-formato" in INTERFAZ
    assert 'id="descargas-salida"' in INTERFAZ
    assert 'id="formulario-foto-salida"' in INTERFAZ
    assert 'id="boton-guardar-foto"' in INTERFAZ
    assert 'id="formulario-exportar-bd"' in INTERFAZ
    assert 'id="expbd-probar"' in INTERFAZ
    assert 'id="expbd-previa"' in INTERFAZ
    assert 'id="expbd-exportar"' in INTERFAZ
    # La exportación ya no ocupa la tarjeta de detalle.
    detalle = INTERFAZ.split('id="detalle-salida"')[1].split('id="seccion-informes-salida"')[0]
    assert 'id="descargas-salida"' not in detalle
    assert 'id="formulario-exportar-bd"' not in detalle


def test_interfaz_seccion_informes_en_salida() -> None:
    assert 'id="seccion-informes-salida"' in INTERFAZ
    assert 'id="resumen-informes-salida"' in INTERFAZ
    assert 'id="ir-a-informes-desde-salida"' in INTERFAZ
    assert "Ir a Informes" in INTERFAZ
    assert "Todavía no hay informes" in INTERFAZ
    assert "/informes/resumen" in INTERFAZ
    # Crear informe desde un formulario debajo del banco ya no
    # existe (0.10.54, punto 12): se construye en el banco de arriba.
    assert 'id="formulario-informe-salida"' not in INTERFAZ
    assert "Calcular sobre esta salida: en el banco de arriba" in INTERFAZ
    assert "Ir al banco de construcción" in INTERFAZ
    # Hueco preparado para el banco debajo de las salidas, sin duplicar
    # la sección de informes.
    assert "banco de construcción de resultados" in INTERFAZ
    assert INTERFAZ.count('id="seccion-informes-salida"') == 1
