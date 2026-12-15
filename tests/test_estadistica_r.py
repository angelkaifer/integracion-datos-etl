"""Pruebas de la 0.7: estadística en Python, R por Rscript y Alembic.

Valores esperados calculados a mano. El análisis con R se prueba de
verdad contra Rscript cuando R está en la máquina (se salta limpiamente
si no), y el dashboard perfecto sin R se prueba con un motor al que se le
apunta a una ruta inexistente. La migración se prueba desde una base con
el esquema de la 0.6 (y de la 0.1) con datos dentro, y contra Postgres
real si el servidor de pruebas responde.
"""

import os
import shutil
import sqlite3
import sys
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Informe
from etlmaster.estadistica import resumen_columna
from etlmaster.persistencia import crear_repositorio
from etlmaster.r_externo import MotorRscript, url_instalador_r, url_paquete_cran
from etlmaster.tipos import Columna, Tabla, ValorQueNoEncajaError
from fabricas import ejecutar_api

AHORA = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
HAY_R = shutil.which("Rscript") is not None
VENTAS = (
    b"canal,importe,cliente\n"
    b"web,10,c1\n"
    b"web,20,c2\n"
    b"web,30,c1\n"
    b"web,1000,c3\n"
    b"tienda,5,c4\n"
    b"tienda,NO ES NUMERO,c5\n"
)


def _tabla_ventas() -> Tabla:
    """Ventas por canal con un importe imposible y uno vacío, tal cual."""
    columnas = (
        Columna("canal", "texto"),
        Columna("importe", "numero"),
        Columna("cliente", "texto"),
    )
    filas = [
        {"canal": "web", "importe": "10", "cliente": "c1"},
        {"canal": "web", "importe": "20", "cliente": "c2"},
        {"canal": "web", "importe": "30", "cliente": "c1"},
        {"canal": "web", "importe": "1000", "cliente": "c3"},
        {"canal": "tienda", "importe": "5", "cliente": "c4"},
        {"canal": "tienda", "importe": "NO ES NUMERO", "cliente": "c5"},
        {"canal": "tienda", "importe": "", "cliente": "c6"},
    ]
    return Tabla(columnas, filas)


def _tabla_ventas_limpia() -> Tabla:
    """La misma tabla sin el importe imposible: buenas y un vacío."""
    tabla = _tabla_ventas()
    return Tabla(
        tabla.columnas,
        [fila for fila in tabla.filas if fila["importe"] != "NO ES NUMERO"],
    )


# -- Resumen estadístico en Python ------------------------------------------


def test_resumen_columna_calculado_a_mano():
    """Media, mediana, desviación, cuartiles y atípicos de 10/20/30/40."""
    tabla = Tabla(
        (Columna("importe", "numero"),),
        [
            {"importe": "10"},
            {"importe": "20"},
            {"importe": "30"},
            {"importe": "40"},
            {"importe": ""},
            {"importe": "NO ES NUMERO"},
        ],
    )
    # Con «NO ES NUMERO» dentro, el resumen bloquea sin cifra.
    with pytest.raises(ValorQueNoEncajaError, match="ninguna cifra"):
        resumen_columna(tabla, "importe")
    limpia = Tabla(
        tabla.columnas,
        [fila for fila in tabla.filas if fila["importe"] != "NO ES NUMERO"],
    )
    resumen, avisos = resumen_columna(limpia, "importe")
    valores = {fila["concepto"]: fila["valor"] for fila in resumen.filas}
    assert valores["Valores"] == 4
    assert valores["Media"] == 25
    assert valores["Mediana"] == 25
    # Desviación típica muestral: raíz de (225+25+25+225)/3.
    assert valores["Desviación típica"] == pytest.approx(12.9099444874)
    assert valores["Mínimo"] == 10
    assert valores["Cuartil 1 (25 %)"] == 17.5
    assert valores["Cuartil 3 (75 %)"] == 32.5
    assert valores["Máximo"] == 40
    assert valores["Valores atípicos"] == 0
    assert any("1 valor vacío" in aviso for aviso in avisos)


def test_resumen_columna_atipicos_y_sin_numericos():
    """El 1000 es atípico y se nombra; sin numéricos, aviso llano."""
    with pytest.raises(ValorQueNoEncajaError, match="ninguna cifra"):
        resumen_columna(_tabla_ventas(), "importe")
    resumen, avisos = resumen_columna(_tabla_ventas_limpia(), "importe")
    valores = {fila["concepto"]: fila["valor"] for fila in resumen.filas}
    assert valores["Valores"] == 5
    assert valores["Mediana"] == 20
    assert valores["Valores atípicos"] == 1
    assert any("atípicos" in aviso and "1000" in aviso for aviso in avisos)

    vacia = Tabla((Columna("importe", "numero"),), [{"importe": ""}, {"importe": None}])
    resumen, avisos = resumen_columna(vacia, "importe")
    assert all(fila["valor"] is None for fila in resumen.filas)
    assert any("no tiene valores numéricos" in aviso for aviso in avisos)
    with pytest.raises(ValueError, match="no está en la salida"):
        resumen_columna(vacia, "canal")


# -- Dominio: tipos de elemento ----------------------------------------------


def test_informe_tipos_validan_su_forma():
    """Estadística sin agrupar, R con un grupo, informe como siempre."""
    estadistica = Informe(
        "i1", "p1", "s1", "Resumen", (), "resumen", "importe", AHORA, tipo="estadistica"
    )
    assert estadistica.tipo == "estadistica"
    con_r = Informe("i2", "p1", "s1", "Con R", ("canal",), "analisis_r", "importe", AHORA, tipo="r")
    assert con_r.agrupar == ("canal",)
    with pytest.raises(ValueError, match="no agrupa"):
        Informe(
            "i3", "p1", "s1", "Mal", ("canal",), "resumen", "importe", AHORA, tipo="estadistica"
        )
    with pytest.raises(ValueError, match="un solo campo"):
        Informe(
            "i4", "p1", "s1", "Mal", ("canal", "zona"), "analisis_r", "importe", AHORA, tipo="r"
        )
    with pytest.raises(ValueError, match="tipo de informe"):
        Informe("i5", "p1", "s1", "Mal", ("canal",), "contar", None, AHORA, tipo="otro")


# -- Motor R sin R ------------------------------------------------------------


def _motor_sin_r(tmp_path) -> MotorRscript:
    """Motor apuntado a una ruta inexistente: R no encontrado seguro."""
    return MotorRscript(rscript_path="/no/existe/Rscript", datos_dir=tmp_path)


def test_motor_sin_r_estado_y_fallo_limitado(tmp_path):
    """Sin R: estado llano con arreglo y análisis que falla solo él."""
    motor = _motor_sin_r(tmp_path)
    estado = motor.estado()
    assert estado["disponible"] is False
    assert estado["estado"] == "no_encontrado"
    assert estado["arreglo"] == "descargar_r"
    assert "funciona perfecto sin R" in estado["mensaje"]
    with pytest.raises(ValueError, match="R no encontrado"):
        motor.analizar(_tabla_ventas_limpia(), "canal", "importe")
    # Con un valor que no encaja bloquea por tipado, haya R o no.
    with pytest.raises(ValorQueNoEncajaError, match="ninguna cifra"):
        motor.analizar(_tabla_ventas(), "canal", "importe")
    with pytest.raises(ValueError, match="descarga la última versión de R"):
        motor.instalar_paquetes()


def test_instalar_r_exige_consentimiento(tmp_path):
    """Sin permiso expreso no se instala nada; la vía es manual."""
    motor = _motor_sin_r(tmp_path)
    with pytest.raises(ValueError, match="no instala R automáticamente"):
        motor.instalar_r(False)


@pytest.mark.skipif(sys.platform == "win32", reason="En Windows sí descarga el instalador")
def test_instalar_r_fuera_de_windows_da_los_pasos(tmp_path):
    """Fuera de Windows: pasos y enlace oficial, sin pedir contraseñas."""
    motor = _motor_sin_r(tmp_path)
    resultado = motor.instalar_r(True)
    assert resultado["disponible"] is False
    assert any("apt install r-base" in paso for paso in resultado["pasos"])
    assert resultado["enlace_oficial"].startswith("https://cran.r-project.org/")


def test_urls_de_cran_con_version_fijada():
    """Paquete e instalador salen de CRAN con la versión fijada."""
    assert url_paquete_cran("jsonlite", "1.8.8") == (
        "https://cran.r-project.org/src/contrib/Archive/jsonlite/jsonlite_1.8.8.tar.gz"
    )
    assert url_instalador_r("4.6.2") == (
        "https://cran.r-project.org/bin/windows/base/old/4.6.2/R-4.6.2-win.exe"
    )


# -- Motor R con R real --------------------------------------------------------


@pytest.mark.skipif(not HAY_R, reason="R no está instalado en esta máquina")
def test_motor_con_r_real_estado_y_analisis(tmp_path):
    """Contra Rscript real: estado listo y mediana/atípicos por grupo."""
    motor = MotorRscript(datos_dir=tmp_path)
    estado = motor.estado()
    assert estado["disponible"] is True
    assert estado["estado"] == "listo"
    assert estado["version"].startswith("R version")
    assert estado["arreglo"] is None

    with pytest.raises(ValorQueNoEncajaError, match="ninguna cifra"):
        motor.analizar(_tabla_ventas(), "canal", "importe")
    tabla, avisos = motor.analizar(_tabla_ventas_limpia(), "canal", "importe")
    filas = {fila["canal"]: fila for fila in tabla.filas}
    # web: 10, 20, 30, 1000 → mediana 25 y el 1000 atípico. tienda: solo 5.
    assert filas["web"]["mediana de importe"] == 25
    assert filas["web"]["filas"] == 4
    assert filas["web"]["valores atípicos"] == 1
    assert filas["tienda"]["mediana de importe"] == 5
    assert filas["tienda"]["filas"] == 1
    assert any("1 valor vacío" in aviso for aviso in avisos)
    # Sin paquetes que falten, instalar paquetes no hace nada y sigue listo.
    assert motor.instalar_paquetes()["estado"] == "listo"


@pytest.mark.skipif(not HAY_R, reason="R no está instalado en esta máquina")
def test_motor_con_r_real_detecta_paquete_que_falta(tmp_path):
    """Un paquete necesario que no está se dice en llano, con arreglo."""
    motor = MotorRscript(datos_dir=tmp_path, paquetes={"paquetequenoexistexyz": "1.0.0"})
    estado = motor.estado()
    assert estado["disponible"] is True
    assert estado["estado"] == "faltan_paquetes"
    assert estado["paquetes_faltantes"] == ["paquetequenoexistexyz"]
    assert estado["arreglo"] == "instalar_paquetes"
    assert "Falta el paquete" in estado["mensaje"]


# -- Flujo completo por API ----------------------------------------------------


def _cliente(tmp_path, motor_r) -> TestClient:
    """Cliente HTTP con servicio real, SQLite temporal y motor R dado."""
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo, motor_r=motor_r)))


def _proyecto_con_salida(cliente) -> tuple[dict, dict]:
    """Proyecto con ventas y salida tras cambiar importe a número."""
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Ventas"}).json()
    subida = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("ventas.csv", VENTAS, "text/csv")},
    )
    assert subida.status_code == 201, subida.text
    flujo = cliente.get(f"/api/proyectos/{proyecto['id']}/flujo").json()
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = flujo["nodos"] + [
        {
            "id": "nodo-tipo",
            "tipo": "accion",
            "accion": "cambiar_tipo",
            "fuente_id": None,
            "nombre": "Cambiar el tipo",
            "parametros": {"columna": "importe", "tipo_nuevo": "numero"},
            "x": 40.0,
            "y": 260.0,
        },
        {
            "id": "nodo-salida",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Ventas limpias",
            "parametros": {},
            "x": 600.0,
            "y": 40.0,
        },
    ]
    conexiones = flujo["conexiones"] + [
        {
            "id": "c1",
            "origen_id": fuente["id"],
            "destino_id": "nodo-tipo",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": "nodo-tipo",
            "destino_id": "nodo-salida",
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    guardado = cliente.put(
        f"/api/proyectos/{proyecto['id']}/flujo",
        json={"nodos": nodos, "conexiones": conexiones},
    )
    assert guardado.status_code == 200, guardado.text
    salidas = cliente.get(f"/api/proyectos/{proyecto['id']}/salidas").json()
    salida = next(s for s in salidas if s["nombre"] == "Ventas limpias")
    ejecutar_api(cliente, proyecto["id"])
    return proyecto, salida


def _anadir(cliente, proyecto_id, salida_id, **cuerpo):
    """Añade un elemento del dashboard con el cuerpo dado."""
    cuerpo.setdefault("salida_id", salida_id)
    return cliente.post(f"/api/proyectos/{proyecto_id}/informes", json=cuerpo)


def test_dashboard_perfecto_sin_r_y_copia_congelada(tmp_path):
    """Sin R: informe y estadística calculan; el elemento R avisa y ya."""
    cliente = _cliente(tmp_path, _motor_sin_r(tmp_path))
    proyecto, salida = _proyecto_con_salida(cliente)

    informe = _anadir(
        cliente,
        proyecto["id"],
        salida["id"],
        nombre="Ventas por canal",
        agrupar=["canal"],
        medida="sumar",
        campo_medida="importe",
    )
    assert informe.status_code == 201, informe.text
    estadistica = _anadir(
        cliente,
        proyecto["id"],
        salida["id"],
        nombre="Resumen del importe",
        tipo="estadistica",
        campo_medida="importe",
    )
    assert estadistica.status_code == 201, estadistica.text
    con_r = _anadir(
        cliente,
        proyecto["id"],
        salida["id"],
        nombre="Mediana por canal con R",
        tipo="r",
        agrupar=["canal"],
        campo_medida="importe",
    )
    assert con_r.status_code == 201, con_r.text

    dashboard = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard")
    assert dashboard.status_code == 200, dashboard.text
    elementos = {item["nombre"]: item for item in dashboard.json()["informes"]}
    assert elementos["Ventas por canal"]["tipo"] == "informe"
    filas = {
        fila["canal"]: fila["total de importe"]
        for fila in elementos["Ventas por canal"]["tabla"]["filas"]
    }
    assert filas == {"tienda": 5, "web": 1060}
    resumen = {
        fila["concepto"]: fila["valor"]
        for fila in elementos["Resumen del importe"]["tabla"]["filas"]
    }
    assert resumen["Valores"] == 5
    assert resumen["Mediana"] == 20
    assert resumen["Valores atípicos"] == 1
    elemento_r = elementos["Mediana por canal con R"]
    assert elemento_r["tipo"] == "r"
    assert elemento_r["tabla"]["filas"] == []
    assert any("R no encontrado" in aviso for aviso in elemento_r["avisos"])

    # Estado de R por API y copia congelada del resumen estadístico.
    estado = cliente.get("/api/r/estado").json()
    assert estado["estado"] == "no_encontrado"
    assert estado["arreglo"] == "descargar_r"
    sin_permiso = cliente.post("/api/r/instalar", json={"consentimiento": False})
    assert sin_permiso.status_code == 400
    assert "no instala R automáticamente" in sin_permiso.json()["detail"]

    base = f"/api/proyectos/{proyecto['id']}/informes/{estadistica.json()['id']}"
    copia = cliente.post(f"{base}/exportar-copia", json={"formato": "csv"})
    assert copia.status_code == 200, copia.text
    assert "concepto;valor" in copia.text
    assert "Mediana;20" in copia.text
    dashboard = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard").json()
    guardado = next(
        item for item in dashboard["informes"] if item["nombre"] == "Resumen del importe"
    )
    assert guardado["copias"][0]["destino"] == "archivo CSV"


@pytest.mark.skipif(not HAY_R, reason="R no está instalado en esta máquina")
def test_dashboard_con_r_real(tmp_path):
    """Con R real, el elemento R calcula mediana y atípicos por grupo."""
    cliente = _cliente(tmp_path, MotorRscript(datos_dir=tmp_path))
    proyecto, salida = _proyecto_con_salida(cliente)
    con_r = _anadir(
        cliente,
        proyecto["id"],
        salida["id"],
        nombre="Mediana por canal con R",
        tipo="r",
        agrupar=["canal"],
        campo_medida="importe",
    )
    assert con_r.status_code == 201, con_r.text
    detalle = con_r.json()
    filas = {fila["canal"]: fila for fila in detalle["tabla"]["filas"]}
    assert filas["web"]["mediana de importe"] == 25
    assert filas["web"]["valores atípicos"] == 1
    assert filas["tienda"]["mediana de importe"] == 5
    assert detalle["grafico"]["columna"] == "mediana de importe"
    assert cliente.get("/api/r/estado").json()["estado"] == "listo"


def test_validacion_estadistica_y_r_en_lenguaje_llano(tmp_path):
    """Columna de texto o grupo mal elegido: motivo llano, nada guardado."""
    cliente = _cliente(tmp_path, _motor_sin_r(tmp_path))
    proyecto, salida = _proyecto_con_salida(cliente)
    respuesta = _anadir(
        cliente,
        proyecto["id"],
        salida["id"],
        nombre="Resumen del canal",
        tipo="estadistica",
        campo_medida="canal",
    )
    assert respuesta.status_code == 400
    assert "no se puede resumir estadísticamente" in respuesta.json()["detail"]
    respuesta = _anadir(
        cliente,
        proyecto["id"],
        salida["id"],
        nombre="Con R sin grupo",
        tipo="r",
        agrupar=[],
        campo_medida="importe",
    )
    assert respuesta.status_code == 400
    assert "uno solo" in respuesta.json()["detail"]


# -- Alembic: migración conservando datos ---------------------------------------


def _migrar_hasta(ruta_db, revision: str) -> None:
    """Deja una base SQLite en la revisión dada, como una versión antigua."""
    from alembic import command
    from sqlalchemy import create_engine

    from etlmaster.persistencia import _configuracion_alembic

    motor = create_engine(f"sqlite:///{ruta_db}")
    configuracion = _configuracion_alembic()
    with motor.begin() as conexion:
        configuracion.attributes["connection"] = conexion
        command.upgrade(configuracion, revision)
    motor.dispose()


def test_migracion_desde_esquema_06_conserva_datos(tmp_path):
    """Base de la 0.6 con proyecto e informe: al abrir, migra y conserva."""
    ruta = tmp_path / "etlmaster.db"
    _migrar_hasta(ruta, "0002")
    with sqlite3.connect(ruta) as bd:
        bd.execute("INSERT INTO proyectos VALUES ('p1', 'Ventas', '2026-12-11T10:00:00+00:00')")
        bd.execute("INSERT INTO salidas VALUES ('s1', 'p1', 'n1', 'Ventas limpias', '[]', 0)")
        bd.execute(
            "INSERT INTO informes VALUES ('i1', 'p1', 's1', 'Ventas por canal', "
            "'[\"canal\"]', 'sumar', 'importe', '2026-12-11T10:00:00+00:00', 0)"
        )
        bd.commit()
    # Sin alembic_version, como una base creada antes de Alembic.
    with sqlite3.connect(ruta) as bd:
        bd.execute("DROP TABLE alembic_version")
        bd.commit()

    repo = crear_repositorio(f"sqlite:///{ruta}")
    assert [p.nombre for p in repo.listar_proyectos()] == ["Ventas"]
    informes = repo.listar_informes("p1")
    assert len(informes) == 1
    assert informes[0].nombre == "Ventas por canal"
    assert informes[0].tipo == "informe"
    with sqlite3.connect(ruta) as bd:
        version = bd.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    assert version == "0014"
    repo.cerrar()


def test_migracion_desde_esquema_01_conserva_datos(tmp_path):
    """Base de la 0.1 (fuentes sin origen): migra entera conservando."""
    ruta = tmp_path / "etlmaster.db"
    _migrar_hasta(ruta, "0001")
    with sqlite3.connect(ruta) as bd:
        bd.execute("INSERT INTO proyectos VALUES ('p1', 'Ventas', '2026-12-11T10:00:00+00:00')")
        bd.execute(
            "INSERT INTO fuentes VALUES ('f1', 'p1', 'ventas.csv', 'csv', 'huella', "
            "'[]', '2026-12-11T10:00:00+00:00')"
        )
        bd.execute("DROP TABLE alembic_version")
        bd.commit()

    repo = crear_repositorio(f"sqlite:///{ruta}")
    fuentes = repo.listar_fuentes("p1")
    assert len(fuentes) == 1
    assert fuentes[0].nombre == "ventas.csv"
    assert fuentes[0].origen == "archivo"
    repo.cerrar()


def test_base_nueva_nace_migrada(tmp_path):
    """Una base nueva se crea ya en la última revisión."""
    ruta = tmp_path / "nueva.db"
    repo = crear_repositorio(f"sqlite:///{ruta}")
    assert repo.listar_proyectos() == []
    repo.cerrar()
    with sqlite3.connect(ruta) as bd:
        version = bd.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        tablas = {
            fila[0] for fila in bd.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
    assert version == "0014"
    assert {"proyectos", "informes", "nodos", "conexiones"} <= tablas


def test_migracion_postgres_real(tmp_path):
    """Migración en Postgres real si el servidor de pruebas responde."""
    psycopg = pytest.importorskip("psycopg")
    puerto = int(os.environ.get("ETLMASTER_TEST_PG_PUERTO", "55433"))
    usuario = os.environ.get("ETLMASTER_TEST_BD_USUARIO", "etlprueba")
    contrasena = os.environ.get("ETLMASTER_TEST_BD_CONTRASENA", "secreto-prueba-123")
    base = f"host=127.0.0.1 port={puerto} user={usuario} password={contrasena}"
    # Sin permiso para crear bases: esquema propio dentro de la base demo
    # del kit, que se borra al terminar.
    try:
        with psycopg.connect(f"{base} dbname=demo", connect_timeout=2) as conexion:
            conexion.autocommit = True
            conexion.execute("DROP SCHEMA IF EXISTS etlmaster_migracion_test CASCADE")
            conexion.execute("CREATE SCHEMA etlmaster_migracion_test")
    except Exception as error:  # servidor ausente o sin permiso: se salta
        pytest.skip(f"Postgres de pruebas no disponible: {error}")
    url = (
        f"postgresql+psycopg://{usuario}:{contrasena}"
        f"@127.0.0.1:{puerto}/demo"
        "?options=-csearch_path%3Detlmaster_migracion_test"
    )
    try:
        repo = crear_repositorio(url)
        assert repo.listar_proyectos() == []
        repo.cerrar()
        # Reabrir sobre la base ya migrada no rompe ni pierde nada.
        repo = crear_repositorio(url)
        assert repo.listar_proyectos() == []
        repo.cerrar()
    finally:
        with psycopg.connect(f"{base} dbname=demo", connect_timeout=2) as conexion:
            conexion.autocommit = True
            conexion.execute("DROP SCHEMA IF EXISTS etlmaster_migracion_test CASCADE")
