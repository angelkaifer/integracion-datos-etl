"""Salida, banco e informes (0.10.54, puntos 10, 11, 12 y 14).

10: extra opcional Parquet en Ajustes y ayuda como R. 11: pieza nueva
neutra «Sin configurar» y ventana de edición como la de los nodos.
12: las medidas del formulario de informes debajo del banco son la
pieza «Agrupar y resumir» del banco; los informes guardados siguen
legibles. 14: Resumen general, Tus informes y el cierre, en ese orden.
"""

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.banco import codigo_r_pieza, ejecutar_pieza
from etlmaster.dominio import CableBanco, PiezaBanco
from etlmaster.extra_parquet import (
    HUELLAS_PYARROW,
    VERSION_PYARROW_FIJADA,
    ExtraParquet,
    requisitos_con_huellas,
)
from etlmaster.informes import MEDIDAS_INFORME, calcular_informe
from etlmaster.persistencia import crear_repositorio
from etlmaster.tipos import Columna, Tabla

AHORA = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
INTERFAZ = (
    Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html"
).read_text(encoding="utf-8")
CSV_VENTAS = (
    b"canal,anio,importe,coste\n"
    b"Online,2026,40,10\nOnline,2026,36,9\nOnline,2025,10,4\n"
    b"Tienda,2026,30,12\nTienda,2026,32,8\nTienda,2026,,\n"
)


class MotorRSinR:
    def estado(self):
        return {"disponible": False, "estado": "no_encontrado"}


@pytest.fixture
def servicio(tmp_path: Path):
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'prueba.db'}")
    extra = ExtraParquet(datos_dir=tmp_path / "datos", contenedor=False)
    yield Servicio(repo, reloj=lambda: AHORA, motor_r=MotorRSinR(), extra_parquet=extra)
    repo.cerrar()


def _proyecto_con_salida(servicio: Servicio) -> tuple[str, str]:
    proyecto = servicio.crear_proyecto("Ventas")
    sufijo = proyecto["id"][:8]
    servicio.subir_fuente(proyecto["id"], "ventas.csv", CSV_VENTAS)
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = list(flujo["nodos"]) + [
        {
            "id": f"salida-{sufijo}",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "ventas limpias",
            "parametros": {},
            "x": 600,
            "y": 40,
        }
    ]
    servicio.guardar_flujo(
        proyecto["id"],
        nodos,
        [
            {
                "id": f"c-{sufijo}",
                "origen_id": fuente["id"],
                "destino_id": f"salida-{sufijo}",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    return proyecto["id"], servicio.listar_salidas(proyecto["id"])[0]["id"]


def _banco_agrupar(salida_id: str, parametros: dict) -> tuple[list[dict], list[dict]]:
    piezas = [
        {
            "id": "e1",
            "tipo": "elegir_tabla",
            "nombre": "ventas limpias",
            "parametros": {"salida_id": salida_id},
            "x": 20,
            "y": 20,
        },
        {
            "id": "a1",
            "tipo": "agrupar_resumir",
            "nombre": "Agrupar y resumir",
            "parametros": parametros,
            "x": 300,
            "y": 20,
        },
    ]
    cables = [
        {
            "id": "c1",
            "origen_id": "e1",
            "destino_id": "a1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        }
    ]
    return piezas, cables


# -- Punto 10: extra Parquet como R ------------------------------------


def _extra_sin_pyarrow(tmp_path: Path, monkeypatch, **kwargs) -> ExtraParquet:
    extra = ExtraParquet(datos_dir=tmp_path / "datos", contenedor=False, **kwargs)
    monkeypatch.setattr(extra, "_version_importable", lambda: (None, None))
    return extra


def test_parquet_estado_sin_instalar_ofrece_instalacion(tmp_path, monkeypatch):
    extra = _extra_sin_pyarrow(tmp_path, monkeypatch)
    estado = extra.estado()
    assert estado["disponible"] is False
    assert estado["arreglo"] == "instalar_parquet"
    assert "sin permisos de administrador" in estado["mensaje"]
    assert "huella fijada" in estado["mensaje"]


def test_parquet_en_docker_no_ofrece_boton_y_dice_el_camino(tmp_path, monkeypatch):
    extra = ExtraParquet(datos_dir=tmp_path / "datos", contenedor=True)
    monkeypatch.setattr(extra, "_version_importable", lambda: (None, None))
    estado = extra.estado()
    assert estado["arreglo"] is None
    assert "Docker" in estado["mensaje"]
    assert "todas-bd,parquet" in estado["mensaje"]
    with pytest.raises(ValueError, match="Docker"):
        extra.iniciar_instalacion(True)


def test_parquet_sin_consentimiento_no_instala(tmp_path, monkeypatch):
    extra = _extra_sin_pyarrow(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="permiso expreso"):
        extra.instalar(False)
    with pytest.raises(ValueError, match="permiso expreso"):
        extra.iniciar_instalacion(False)


def test_parquet_requisitos_version_fijada_y_huellas():
    requisitos = requisitos_con_huellas()
    assert requisitos.startswith(f"pyarrow=={VERSION_PYARROW_FIJADA}")
    assert requisitos.count("--hash=sha256:") == len(HUELLAS_PYARROW) == 42
    assert all(len(huella) == 64 for huella in HUELLAS_PYARROW)


def test_parquet_instala_verificado_y_limpia_parciales(tmp_path, monkeypatch):
    comandos = []

    def lanzador(comando, **kwargs):
        comandos.append(comando)
        if "pip" in comando:
            destino = Path(comando[comando.index("--target") + 1])
            destino.mkdir(parents=True)
            (destino / "pyarrow").mkdir()
            (destino / "pyarrow" / "__init__.py").write_text(
                f'__version__ = "{VERSION_PYARROW_FIJADA}"\n'
            )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    extra = _extra_sin_pyarrow(tmp_path, monkeypatch, lanzador=lanzador)
    # Parciales de un intento anterior: el reintento los limpia.
    temporal = extra.datos_dir / "parquet.instalando"
    temporal.mkdir(parents=True)
    (temporal / "basura.txt").write_text("a medias")
    extra.carpeta.mkdir(parents=True)
    (extra.carpeta / "roto.txt").write_text("roto")
    monkeypatch.setattr(
        extra,
        "_version_importable",
        lambda: (
            (VERSION_PYARROW_FIJADA, "instalado desde Ajustes y ayuda")
            if (extra.carpeta / "pyarrow").is_dir()
            else (None, None)
        ),
    )
    estado = extra.instalar(True)
    assert estado["disponible"] is True
    assert estado["version"] == VERSION_PYARROW_FIJADA
    assert not temporal.exists()
    assert not (extra.carpeta / "roto.txt").exists()
    pip = comandos[0]
    assert "--require-hashes" in pip
    assert "--only-binary=:all:" in pip
    assert "--no-deps" in pip
    # Segunda llamada: verificación cerrada en proceso aparte.
    assert "-c" in comandos[1]
    progreso = extra.progreso_instalacion()
    assert progreso["fase"] == "listo"
    assert progreso["porcentaje"] == 100
    # El pyarrow de mentira no contamina el resto de la suite.
    import sys

    if str(extra.carpeta) in sys.path:
        sys.path.remove(str(extra.carpeta))
    sys.modules.pop("pyarrow", None)


def test_parquet_huella_que_no_coincide_rechaza_sin_instalar(tmp_path, monkeypatch):
    def lanzador(comando, **kwargs):
        destino = Path(comando[comando.index("--target") + 1])
        destino.mkdir(parents=True)
        (destino / "parcial.txt").write_text("a medias")
        return SimpleNamespace(returncode=1, stdout="", stderr="ERROR: Hash mismatch for pyarrow")

    extra = _extra_sin_pyarrow(tmp_path, monkeypatch, lanzador=lanzador)
    with pytest.raises(ValueError, match="huella fijada"):
        extra.instalar(True)
    assert not (extra.datos_dir / "parquet.instalando").exists()
    assert not extra.carpeta.exists()
    progreso = extra.progreso_instalacion()
    assert progreso["fase"] == "error"
    assert "huella" in progreso["error"]


def test_parquet_sin_red_error_en_llano(tmp_path, monkeypatch):
    def lanzador(comando, **kwargs):
        return SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="Failed to establish a new connection: Name or service not known",
        )

    extra = _extra_sin_pyarrow(tmp_path, monkeypatch, lanzador=lanzador)
    with pytest.raises(ValueError, match="conexión"):
        extra.instalar(True)


def test_parquet_api_estado_e_instalar_sin_consentimiento(servicio, monkeypatch):
    monkeypatch.setattr(servicio.extra_parquet, "_version_importable", lambda: (None, None))
    cliente = TestClient(crear_app(servicio))
    estado = cliente.get("/api/parquet/estado")
    assert estado.status_code == 200
    assert estado.json()["arreglo"] == "instalar_parquet"
    sin_permiso = cliente.post("/api/parquet/instalar", json={"consentimiento": False})
    assert sin_permiso.status_code == 400
    assert "permiso expreso" in sin_permiso.json()["detail"]
    progreso = cliente.get("/api/parquet/instalacion")
    assert progreso.status_code == 200
    assert progreso.json()["en_curso"] is False


def test_parquet_tarjeta_en_ajustes_como_la_de_r():
    for id_ in (
        "estado-parquet",
        "progreso-parquet",
        "barra-parquet",
        "instalar-parquet",
        "comprobar-parquet",
        "mensaje-parquet",
    ):
        assert f'id="{id_}"' in INTERFAZ
    assert "Instalar el extra Parquet" in INTERFAZ
    assert "Reintentar: instalar el extra Parquet" in INTERFAZ
    assert "/api/parquet/instalar" in INTERFAZ
    assert "cargarEstadoParquet" in INTERFAZ


# -- Punto 11: pieza nueva neutra y ventana como la de los nodos -------


def test_pieza_nueva_sin_configurar_neutra_sin_avisos(servicio):
    proyecto_id, _salida_id = _proyecto_con_salida(servicio)
    banco = servicio.guardar_banco(
        proyecto_id,
        [
            {
                "id": "a1",
                "tipo": "agrupar_resumir",
                "nombre": "Agrupar y resumir",
                "parametros": {"medida": "contar"},
                "x": 20,
                "y": 20,
            }
        ],
        [],
    )
    pieza = banco["piezas"][0]
    assert pieza["estado"]["codigo"] == "sin_configurar"
    assert pieza["estado"]["etiqueta"] == "Sin configurar"
    assert pieza["estado"]["espera_r"] is False
    inspeccion = servicio.inspeccionar_banco(proyecto_id, pieza_id="a1")
    # Sin caja de aviso ámbar al nacer: el motivo va en el resumen.
    assert inspeccion["avisos"] == []
    assert "Conecta" in inspeccion["resumen"]
    assert pieza["dashboard"]["apto"] is False


def test_ventana_edicion_pieza_como_la_de_nodos_en_interfaz():
    assert 'id="dialogo-pieza-banco"' in INTERFAZ
    assert "abrirEditorPiezaBanco" in INTERFAZ
    assert "intentarCerrarEditorPiezaBanco" in INTERFAZ
    assert "hayCambiosSinGuardarPiezaBanco" in INTERFAZ
    assert 'clicFueraDeDialogo($("dialogo-pieza-banco"), evento)' in INTERFAZ
    assert "Tienes cambios sin guardar en" in INTERFAZ
    # Primer clic selecciona, segundo abre; errores solo tras tocar.
    assert "estado.bancoSeleccionada === piezaId) abrirEditorPiezaBanco" in INTERFAZ
    assert 'control.dataset.tocado === "1"' in INTERFAZ
    assert "Sin configurar todavía" in INTERFAZ
    assert "No es un error" in INTERFAZ
    # La configuración ya no vive en el panel lateral.
    panel = INTERFAZ.split('id="banco-panel-cuerpo"')[1].split('id="dialogo-pieza-banco"')[0]
    assert 'id="banco-config"' not in panel
    assert 'id="banco-editar-pieza"' in INTERFAZ


# -- Punto 12: medidas de informe como pieza del banco -----------------


def _tabla_ventas() -> Tabla:
    return Tabla(
        (
            Columna("canal", "texto"),
            Columna("anio", "entero"),
            Columna("importe", "numero"),
            Columna("coste", "numero"),
        ),
        [
            {"canal": "Online", "anio": 2026, "importe": 40, "coste": 10},
            {"canal": "Online", "anio": 2026, "importe": 36, "coste": 9},
            {"canal": "Tienda", "anio": 2026, "importe": 30, "coste": 12},
            {"canal": "Tienda", "anio": 2026, "importe": None, "coste": None},
        ],
    )


def _pieza_agrupar(parametros: dict) -> PiezaBanco:
    return PiezaBanco(
        id="a1",
        proyecto_id="p",
        tipo="agrupar_resumir",
        nombre="Agrupar y resumir",
        parametros=parametros,
        x=0,
        y=0,
    )


def _ejecutar_agrupar(parametros: dict) -> dict:
    tabla = _tabla_ventas()
    cable = CableBanco(
        id="c1",
        proyecto_id="p",
        origen_id="e1",
        destino_id="a1",
        puerto_origen="tabla",
        puerto_destino="tabla",
    )
    resultado_tabla = {
        "columnas": [{"nombre": c.nombre, "tipo": c.tipo} for c in tabla.columnas],
        "filas": tabla.filas,
    }
    return ejecutar_pieza(
        _pieza_agrupar(parametros),
        [{"cable": cable, "origen_id": "e1", "resultado": {"tabla": resultado_tabla}}],
    )


@pytest.mark.parametrize("medida", MEDIDAS_INFORME)
def test_todas_las_medidas_de_informe_son_pieza_del_banco(medida):
    parametros = {"agrupar_campos": ["canal"], "medida": medida}
    if medida != "contar":
        parametros["campo_medida"] = "importe"
    if medida in ("porcentaje", "media_ponderada"):
        parametros["campo_base"] = "coste"
    resultado = _ejecutar_agrupar(parametros)
    # Misma cifra que el informe guardado de antes (compatibilidad).
    tabla_informe, _avisos, total = calcular_informe(
        _tabla_ventas(),
        ("canal",),
        medida,
        None if medida == "contar" else "importe",
        "coste" if medida in ("porcentaje", "media_ponderada") else None,
    )
    nombre_medida = tabla_informe.columnas[-1].nombre
    esperado = {fila["canal"]: fila[nombre_medida] for fila in tabla_informe.filas}
    obtenido = {fila["canal"]: fila[nombre_medida] for fila in resultado["tabla"]["filas"]}
    assert obtenido == esperado
    assert resultado["cifra"]["total_general"] == total
    # Conteos reconciliados en «Datos que pasan aquí».
    assert resultado["filas_entrada"] == resultado["filas_usadas"] + resultado["ausentes"]
    assert resultado["filas_salida"] == len(resultado["tabla"]["filas"])
    # Código R de la pieza sin romperse en ninguna medida.
    assert "ETLMaster" in codigo_r_pieza(_pieza_agrupar(parametros))


def test_agrupar_varios_campos_y_medidas_viejas_compatibles():
    varios = _ejecutar_agrupar(
        {"agrupar_campos": ["canal", "anio"], "medida": "maximo", "campo_medida": "importe"}
    )
    assert varios["tabla"]["filas"][0]["máximo de importe"] == 40
    assert varios["ausentes"] == 1
    assert any("Se han usado 3 de 4 filas" in aviso for aviso in varios["avisos"])
    # Piezas guardadas con la forma vieja siguen calculando igual.
    cuenta = _ejecutar_agrupar({"agrupar": "canal", "medida": "cuenta"})
    assert {f["canal"]: f["filas"] for f in cuenta["tabla"]["filas"]} == {
        "Online": 2,
        "Tienda": 2,
    }
    total = _ejecutar_agrupar({"agrupar": "canal", "medida": "total", "campo_medida": "importe"})
    assert {f["canal"]: f["total de importe"] for f in total["tabla"]["filas"]} == {
        "Online": 76,
        "Tienda": 30,
    }


def test_pieza_maximo_apta_y_enviar_a_dashboard(servicio):
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _banco_agrupar(
        salida_id,
        {"agrupar_campos": ["canal"], "medida": "maximo", "campo_medida": "importe"},
    )
    banco = servicio.guardar_banco(proyecto_id, piezas, cables)
    pieza = next(p for p in banco["piezas"] if p["id"] == "a1")
    assert pieza["estado"]["codigo"] == "al_dia"
    assert pieza["dashboard"]["apto"] is True
    inspeccion = servicio.inspeccionar_banco(proyecto_id, pieza_id="a1")
    assert inspeccion["filas_entrada"] == 6
    assert inspeccion["filas_usadas"] == 5
    assert inspeccion["ausentes"] == 1
    enviado = servicio.enviar_pieza_dashboard(proyecto_id, "a1", "Máximo por canal")
    assert enviado["tarjeta"]["nombre"] == "Máximo por canal"
    dashboard = servicio.dashboard(proyecto_id)
    tarjeta = next(i for i in dashboard["informes"] if i["nombre"] == "Máximo por canal")
    assert {f["canal"]: f["máximo de importe"] for f in tarjeta["tabla"]["filas"]} == {
        "Online": 40,
        "Tienda": 32,
    }


def test_informe_guardado_de_antes_sigue_legible(servicio):
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    informe = servicio.crear_informe(
        proyecto_id, "Mediana por canal", salida_id, ["canal"], "mediana", "importe"
    )
    assert {f["canal"]: f["mediana de importe"] for f in informe["tabla"]["filas"]} == {
        "Online": 36,
        "Tienda": 31,
    }
    dashboard = servicio.dashboard(proyecto_id)
    assert any(i["nombre"] == "Mediana por canal" for i in dashboard["informes"])


def test_sin_formulario_de_informe_debajo_del_banco_ni_creacion_fuera():
    assert 'id="formulario-informe-salida"' not in INTERFAZ
    assert 'id="ir-anadir-informe"' not in INTERFAZ
    assert "＋ Añadir informe" not in INTERFAZ
    # 0.10.64: debajo del banco no queda nada, tampoco esa tarjeta.
    assert "Calcular sobre esta salida" not in INTERFAZ
    assert 'id="ir-construir-banco"' in INTERFAZ
    # El formulario de Informes solo edita guardados (compatibilidad).
    assert "solo edita informes guardados de antes" in INTERFAZ
    # La pieza ofrece todas las medidas en su ventana.
    for medida in MEDIDAS_INFORME:
        assert f'["{medida}",' in INTERFAZ


# -- Punto 14: orden en Informes ----------------------------------------


def test_informes_orden_resumen_tus_informes_cierre():
    # F1: resumen y cierre en Proyectos (calidad); lienzo en Dashboard.
    calidad = INTERFAZ.index('id="calidad-proyecto-activo"')
    lienzo = INTERFAZ.index('id="dashboard-lienzo"')
    cierre = INTERFAZ.index('id="cierre-informes"')
    assert calidad < cierre < lienzo
