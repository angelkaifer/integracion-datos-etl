"""Pruebas del rechazo sí o sí de filas que no encajan (0.9.3, backend).

La salida lleva solo filas buenas, sin opción de incluir tal cual ni
decisión registrada; las que no han pasado se descargan aparte con su
motivo. Ningún cálculo (informe, estadística, R, totales del panel,
agrupar/resumir) obvia valores presentando un total que no es el total:
bloquea con un error en llano y sin cifra. Los vacíos quedan fuera
contados como hasta ahora y contar/distintos/juntar textos no bloquean.
"""

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.estadistica import resumen_columna
from etlmaster.informes import calcular_informe
from etlmaster.nodos import ejecutar_accion
from etlmaster.panel_datos import consultar_panel, preparar_resultado
from etlmaster.persistencia import crear_repositorio
from etlmaster.r_externo import MotorRscript
from etlmaster.tipos import Columna, Tabla, ValorQueNoEncajaError

# 4 buenas (total 461,25) y 2 que no pasan: importe de texto y fecha mala.
VENTAS = (
    b"cliente,canal,importe,fecha\n"
    b"Ana,online,100.25,2026-01-05\n"
    b"Luis,tienda,200.50,2026-01-06\n"
    b"Marta,online,40.50,2026-01-07\n"
    b"Pedro,tienda,120,2026-01-08\n"
    b"Roto,online,NO ES NUMERO,2026-01-09\n"
    b"Fecha,tienda,10,31/02/2026\n"
)


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        Servicio listo para usar.
    """
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


@pytest.fixture()
def cliente(servicio):
    """Cliente HTTP sobre el servicio de la prueba.

    Args:
        servicio: servicio con SQLite temporal.

    Returns:
        TestClient de la aplicación.
    """
    return TestClient(crear_app(servicio))


def _proyecto(servicio, *, ejecutar=True):
    """Proyecto fuente → quitar filas con errores → salida.

    Args:
        servicio: servicio de la prueba.
        ejecutar: ejecutar la transformación o dejarla sin ejecutar.

    Returns:
        Par (id de proyecto, salida listada).
    """
    proyecto = servicio.crear_proyecto("Ventas del mes", "")
    servicio.subir_fuente(proyecto["id"], "ventas.csv", VENTAS)
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodo_fuente = next(nodo for nodo in flujo["nodos"] if nodo["tipo"] == "fuente")
    servicio.guardar_flujo(
        proyecto["id"],
        [
            nodo_fuente,
            {
                "id": "paso-errores",
                "tipo": "accion",
                "accion": "quitar_filas_con_errores",
                "fuente_id": None,
                "nombre": "Quitar filas con errores",
                "parametros": {},
                "x": 340,
                "y": 40,
            },
            {
                "id": "salida-ventas",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "Ventas limpias",
                "parametros": {},
                "x": 700,
                "y": 40,
            },
        ],
        [
            {
                "id": "c1",
                "origen_id": nodo_fuente["id"],
                "destino_id": "paso-errores",
                "salida": "correcta",
                "puerto": 0,
            },
            {
                "id": "c2",
                "origen_id": "paso-errores",
                "destino_id": "salida-ventas",
                "salida": "correcta",
                "puerto": 0,
            },
        ],
    )
    if ejecutar:
        servicio.ejecutar_transformacion(proyecto["id"])
    return proyecto["id"], servicio.listar_salidas(proyecto["id"])[0]


def test_salida_solo_filas_buenas_sin_claves_de_decision(servicio, cliente):
    """Sin decisión que registrar: tarjeta, informe y descarga limpios."""
    proyecto_id, salida = _proyecto(servicio)

    for clave in ("decision_apartadas", "incluir_apartadas", "filas_incluidas_tal_cual"):
        assert clave not in salida
    assert salida["num_filas"] == 4
    assert salida["filas_buenas"] == 4
    assert salida["filas_apartadas"] == 2
    assert salida["filas_apartadas_descargables"] == 2
    assert salida["informe_no_encajan"]["origen"] == "ejecucion"
    assert salida["informe_no_encajan"]["filas"] == 2
    assert any(
        "La salida lleva solo las 4 filas buenas" in aviso
        and "2 filas no han pasado a la salida" in aviso
        and "descargarlas aparte con su motivo" in aviso
        and "cambiar la columna a Texto" in aviso
        for aviso in salida["avisos"]
    )

    respuesta = cliente.get(
        f"/api/proyectos/{proyecto_id}/salidas/{salida['id']}/informe-no-encajan"
    )
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert set(cuerpo) == {"salida_id", "nombre", "informe"}
    assert cuerpo["informe"]["filas"] == 2

    # El endpoint de la decisión ya no existe.
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto_id}/salidas/{salida['id']}/decision-apartadas",
        json={"decision": "incluir"},
    )
    assert respuesta.status_code in (404, 405)
    assert not hasattr(servicio, "decidir_apartadas_salida")

    datos, _nombre, _mime = servicio.descargar_salida(proyecto_id, salida["id"], "csv")
    texto = datos.decode("utf-8-sig")
    assert "NO ES NUMERO" not in texto
    assert "31/02/2026" not in texto

    datos, nombre, _mime = servicio.descargar_apartadas_salida(proyecto_id, salida["id"], "csv")
    texto = datos.decode("utf-8-sig")
    assert "filas que no han pasado a la salida" in nombre
    assert "NO ES NUMERO" in texto
    assert "31/02/2026" in texto
    assert "motivo" in texto.splitlines()[0]
    assert "no_paso_en" in texto.splitlines()[0]


def test_informe_completo_correcto_con_salida_limpia(servicio):
    """El informe suma solo las buenas y dice cuántas no han pasado."""
    proyecto_id, salida = _proyecto(servicio)
    servicio.crear_informe(
        proyecto_id, "Ventas por canal", salida["id"], ["canal"], "sumar", "importe"
    )

    informe = servicio.dashboard(proyecto_id)["informes"][0]
    assert informe["total"] == pytest.approx(461.25)
    assert informe["filas_entrada"] == 4
    assert informe["filas_error"] == 2
    for clave in ("decision_apartadas", "incluir_apartadas", "filas_incluidas_tal_cual"):
        assert clave not in informe
    assert any(
        "resume solo las 4 filas buenas" in aviso and "2 filas no han pasado a la salida" in aviso
        for aviso in informe["avisos"]
    )

    datos, _nombre, _mime = servicio.exportar_copia_informe(proyecto_id, informe["id"], "pdf")
    assert b"no suman" not in datos
    assert b"incluidas tal cual" not in datos


def test_migracion_bd_antigua_con_incluir(servicio, tmp_path):
    """Una BD 0.9.2 con «incluir» migra al arrancar y la salida queda limpia."""
    proyecto_id, salida = _proyecto(servicio)
    servicio.crear_informe(
        proyecto_id, "Ventas por canal", salida["id"], ["canal"], "sumar", "importe"
    )
    servicio.repo.cerrar()

    ruta = tmp_path / "etlmaster.db"
    with sqlite3.connect(ruta) as bd:
        # Esquema 0.9.2: columna de decisión con «incluir» y revisión 0007.
        bd.execute(
            "ALTER TABLE salidas ADD COLUMN decision_apartadas VARCHAR NOT NULL DEFAULT 'incluir'"
        )
        bd.execute("UPDATE alembic_version SET version_num = '0007'")
        bd.commit()

    otro = Servicio(crear_repositorio(f"sqlite:///{ruta}"))
    with sqlite3.connect(ruta) as bd:
        columnas = {fila[1] for fila in bd.execute("PRAGMA table_info(salidas)")}
        version = bd.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    assert "decision_apartadas" not in columnas
    assert version == "0008"

    salida = otro.listar_salidas(proyecto_id)[0]
    assert salida["num_filas"] == 4
    # El informe que cuelga de la salida sobrevive a la migración.
    assert otro.dashboard(proyecto_id)["informes"][0]["total"] == pytest.approx(461.25)
    assert salida["filas_apartadas"] == 2
    datos, _nombre, _mime = otro.descargar_salida(proyecto_id, salida["id"], "csv")
    assert "NO ES NUMERO" not in datos.decode("utf-8-sig")
    datos, _nombre, _mime = otro.descargar_apartadas_salida(proyecto_id, salida["id"], "csv")
    assert "NO ES NUMERO" in datos.decode("utf-8-sig")

    # Arrancar otra vez es idempotente.
    tercero = Servicio(crear_repositorio(f"sqlite:///{ruta}"))
    assert tercero.listar_salidas(proyecto_id)[0]["num_filas"] == 4
    tercero.repo.cerrar()

    # Bajar a 0007 recrea la columna sin inventar ninguna elección.
    from alembic import command
    from sqlalchemy import create_engine

    from etlmaster.persistencia import _configuracion_alembic

    motor = create_engine(f"sqlite:///{ruta}")
    configuracion = _configuracion_alembic()
    with motor.begin() as conexion:
        configuracion.attributes["connection"] = conexion
        command.downgrade(configuracion, "0007")
    motor.dispose()
    with sqlite3.connect(ruta) as bd:
        valores = bd.execute("SELECT decision_apartadas FROM salidas").fetchall()
    assert valores == [("sin_decidir",)]

    # Y volver a arrancar la retira otra vez conservando el informe.
    cuarto = Servicio(crear_repositorio(f"sqlite:///{ruta}"))
    assert cuarto.dashboard(proyecto_id)["informes"][0]["total"] == pytest.approx(461.25)


def test_importar_proyecto_antiguo_con_incluir(servicio):
    """«decision_apartadas: incluir» en el archivo se ignora sin perder filas."""
    proyecto_id, _salida = _proyecto(servicio)
    datos, _nombre, _mime = servicio.exportar_proyecto(proyecto_id, con_datos=True)
    archivo = json.loads(datos)
    assert all("decision_apartadas" not in salida for salida in archivo["salidas"])
    for salida_archivo in archivo["salidas"]:
        salida_archivo["decision_apartadas"] = "incluir"

    importado = servicio.importar_proyecto(json.dumps(archivo).encode("utf-8"))
    servicio.ejecutar_transformacion(importado["id"])
    salida = servicio.listar_salidas(importado["id"])[0]
    assert "decision_apartadas" not in salida
    assert salida["num_filas"] == 4
    assert salida["filas_apartadas"] == 2
    datos, _nombre, _mime = servicio.descargar_salida(importado["id"], salida["id"], "csv")
    assert "NO ES NUMERO" not in datos.decode("utf-8-sig")

    # Duplicar tampoco resucita ninguna decisión.
    copia = servicio.duplicar_proyecto(proyecto_id)
    assert "decision_apartadas" not in servicio.listar_salidas(copia["id"])[0]


def _tabla_sucia():
    """Tabla con un importe de texto, un vacío y dos importes buenos."""
    return Tabla(
        (
            Columna("canal", "texto"),
            Columna("importe", "numero"),
            Columna("fecha", "fecha"),
            Columna("activo", "si_no"),
        ),
        [
            {"canal": "web", "importe": "10", "fecha": "2026-01-05", "activo": "sí"},
            {"canal": "web", "importe": "pendiente", "fecha": "31/02/2026", "activo": "quiza"},
            {"canal": "tienda", "importe": "20", "fecha": "2026-01-07", "activo": "no"},
            {"canal": "tienda", "importe": "", "fecha": "", "activo": ""},
            {"canal": "tienda", "importe": "OTRO", "fecha": "2026-01-08", "activo": "sí"},
        ],
    )


@pytest.mark.parametrize("medida", ["sumar", "media", "mediana", "minimo", "maximo"])
def test_informe_numerico_bloquea_sin_cifra(medida):
    """Sumar/media/mediana/mín/máx con texto en importe: error, no total parcial."""
    with pytest.raises(ValorQueNoEncajaError) as error:
        calcular_informe(_tabla_sucia(), ("canal",), medida, "importe")
    texto = str(error.value)
    assert "«importe»" in texto
    assert "2 valores" in texto
    assert "«pendiente»" in texto
    assert "ninguna cifra" in texto


@pytest.mark.parametrize(("campo", "ejemplo"), [("fecha", "31/02/2026"), ("activo", "quiza")])
def test_informe_minimo_maximo_fecha_y_si_no_bloquean(campo, ejemplo):
    """Mínimo/máximo de fecha y de sí/no bloquean si un valor no encaja."""
    with pytest.raises(ValorQueNoEncajaError) as error:
        calcular_informe(_tabla_sucia(), ("canal",), "minimo", campo)
    assert f"«{campo}»" in str(error.value)
    assert ejemplo in str(error.value)


def test_informe_contar_distintos_y_primero_no_bloquean():
    """Contar y distintos no bloquean; primero solo si el elegido no convierte."""
    tabla = _tabla_sucia()
    _resultado, _avisos, total = calcular_informe(tabla, ("canal",), "contar", None)
    assert total == 5
    resultado, _avisos, _total = calcular_informe(tabla, ("canal",), "distintos", "importe")
    distintos = {fila["canal"]: fila["valores distintos de importe"] for fila in resultado.filas}
    assert distintos == {"web": 2, "tienda": 2}
    # El primer importe de cada canal sí convierte: no bloquea por los demás.
    resultado, _avisos, _total = calcular_informe(tabla, ("canal",), "primero", "importe")
    primeros = {fila["canal"]: fila["primer valor de importe"] for fila in resultado.filas}
    assert primeros == {"web": 10, "tienda": 20}
    # El último de tienda es «OTRO»: bloquea sin cifra.
    with pytest.raises(ValorQueNoEncajaError):
        calcular_informe(tabla, ("canal",), "ultimo", "importe")


def test_estadistica_y_r_bloquean_sin_cifra(tmp_path):
    """Estadística y R bloquean ante un valor que no es número."""
    with pytest.raises(ValorQueNoEncajaError) as error:
        resumen_columna(_tabla_sucia(), "importe")
    assert "2 valores" in str(error.value)

    # R bloquea por tipado antes incluso de necesitar R instalado.
    motor = MotorRscript(rscript_path="/no/existe/Rscript", datos_dir=tmp_path)
    with pytest.raises(ValorQueNoEncajaError):
        motor.analizar(_tabla_sucia(), "canal", "importe")


def test_panel_totales_bloquean_sin_cifra_y_cuenta_sigue():
    """Totales del panel: suma/media a None con error llano; la cuenta sigue."""
    datos = preparar_resultado(
        (Columna("importe", "numero"),),
        [{"importe": "10"}, {"importe": "20"}, {"importe": ""}],
        [({"importe": "pendiente"}, ("importe",), "«importe» no es un número.")],
    )
    panel = consultar_panel(datos, limite=10, columna_total="importe")
    assert panel["totales"] == {
        "columna": "importe",
        "cuenta": 3,
        "suma": None,
        "media": None,
    }
    assert any(
        "No se ha calculado la suma ni la media" in aviso
        and "«pendiente»" in aviso
        and "La cuenta sí es correcta" in aviso
        for aviso in panel["avisos_totales"]
    )


@pytest.mark.parametrize("medida", ["sumar", "media", "minimo", "maximo"])
def test_agrupar_resumir_bloquea_sin_cifra(medida):
    """Agrupar/resumir numérico bloquea si un valor no encaja."""
    with pytest.raises(ValorQueNoEncajaError) as error:
        ejecutar_accion(
            "agrupar_resumir",
            {
                "agrupar": ["canal"],
                "medidas": [{"campo": "importe", "medida": medida, "nombre": "resultado"}],
            },
            [_tabla_sucia()],
        )
    assert "2 valores" in str(error.value)


def test_agrupar_resumir_fecha_si_no_y_no_bloqueantes():
    """Mínimo de fecha/sí-no bloquea; contar/distintos/juntar textos no."""
    for campo in ("fecha", "activo"):
        with pytest.raises(ValorQueNoEncajaError):
            ejecutar_accion(
                "agrupar_resumir",
                {
                    "agrupar": ["canal"],
                    "medidas": [{"campo": campo, "medida": "minimo", "nombre": "minimo"}],
                },
                [_tabla_sucia()],
            )
    resultado = ejecutar_accion(
        "agrupar_resumir",
        {
            "agrupar": ["canal"],
            "medidas": [
                {"campo": None, "medida": "contar", "nombre": "filas"},
                {"campo": "importe", "medida": "distintos", "nombre": "distintos"},
                {"campo": "importe", "medida": "juntar_textos", "nombre": "textos"},
                {"campo": "importe", "medida": "primero", "nombre": "primero"},
            ],
        },
        [_tabla_sucia()],
    )
    por_canal = {fila["canal"]: fila for fila in resultado.tabla.filas}
    assert por_canal["web"]["filas"] == 2
    assert por_canal["tienda"]["distintos"] == 2
    assert "pendiente" in por_canal["web"]["textos"]
    assert por_canal["web"]["primero"] == "10"
    with pytest.raises(ValorQueNoEncajaError):
        ejecutar_accion(
            "agrupar_resumir",
            {
                "agrupar": ["canal"],
                "medidas": [{"campo": "importe", "medida": "ultimo", "nombre": "ultimo"}],
            },
            [_tabla_sucia()],
        )


def test_dashboard_elemento_con_error_sin_cifra(servicio):
    """Una salida que recoge errores: el informe se ve con error, sin cifra."""
    proyecto = servicio.crear_proyecto("Errores", "")
    servicio.subir_fuente(proyecto["id"], "ventas.csv", VENTAS)
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodo_fuente = next(nodo for nodo in flujo["nodos"] if nodo["tipo"] == "fuente")
    # La salida recoge la salida de error de la fuente: trae los valores
    # que no encajan, y sumar sobre ellos debe bloquear, no obviarlos.
    servicio.guardar_flujo(
        proyecto["id"],
        [
            nodo_fuente,
            {
                "id": "salida-errores",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "Filas con errores",
                "parametros": {},
                "x": 700,
                "y": 40,
            },
        ],
        [
            {
                "id": "c1",
                "origen_id": nodo_fuente["id"],
                "destino_id": "salida-errores",
                "salida": "error",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    assert salida["num_filas"] == 2
    servicio.crear_informe(
        proyecto["id"], "Ventas por canal", salida["id"], ["canal"], "sumar", "importe"
    )
    servicio.crear_informe(
        proyecto["id"],
        "Resumen de importe",
        salida["id"],
        [],
        "resumen",
        "importe",
        tipo="estadistica",
    )

    informes = servicio.dashboard(proyecto["id"])["informes"]
    assert len(informes) == 2
    for informe in informes:
        assert informe["total"] is None
        assert informe["tabla"] == {"columnas": [], "filas": []}
        assert informe["estado_datos"]["codigo"] == "error_calculo"
        assert any("No se ha calculado" in aviso for aviso in informe["avisos"])
