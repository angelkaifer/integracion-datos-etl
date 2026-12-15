"""Pruebas de la auditoría 0.7.2: fallos encontrados ejecutando y rendimiento."""

import io

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Columna, Tabla
from etlmaster.formatos import escribir_csv, escribir_tsv, escribir_xlsx, leer_archivo
from etlmaster.persistencia import crear_repositorio


def _cliente(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)), raise_server_exceptions=False)


def _proyecto_con_fuente(cliente, nombre="datos.csv", contenido=b"canal,importe\nweb,10\n"):
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Auditoría"}).json()
    fuente = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": (nombre, contenido, "text/csv")},
    ).json()
    return proyecto["id"], fuente


def test_csv_con_punto_y_coma_de_excel_espanol():
    columnas, filas = leer_archivo(
        "ventas.csv", "nombre;importe\nLucía;1.234,56\nAna;20,00\n".encode()
    )
    assert columnas == ["nombre", "importe"]
    assert filas[0] == {"nombre": "Lucía", "importe": "1.234,56"}


def test_csv_con_tabulador():
    columnas, filas = leer_archivo("datos.csv", b"nombre\timporte\nAna\t20\n")
    assert columnas == ["nombre", "importe"]
    assert filas == [{"nombre": "Ana", "importe": "20"}]


def test_exportar_no_ejecuta_formulas():
    tabla = Tabla(
        columnas=(Columna("texto", "texto"),),
        filas=({"texto": "=2+2"}, {"texto": "+SUMA(A1:A2)"}, {"texto": "normal"}),
    )
    csv_texto = escribir_csv(tabla).decode("utf-8-sig")
    assert "'=2+2" in csv_texto
    assert "'+SUMA(A1:A2)" in csv_texto
    assert "'=2+2" in escribir_tsv(tabla).decode("utf-8")
    from openpyxl import load_workbook

    libro = load_workbook(io.BytesIO(escribir_xlsx(tabla)))
    celda = libro.active["A2"]
    assert celda.value == "=2+2"
    assert celda.data_type == "s"  # texto, no fórmula ejecutable


def test_flujo_mal_formado_no_da_500(tmp_path):
    cliente = _cliente(tmp_path)
    pid, _fuente = _proyecto_con_fuente(cliente)
    for nodos in (
        [{"id": "n1"}],
        [{"id": "n1", "tipo": "accion", "accion": "filtrar", "parametros": 5}],
        [{"id": "n1", "tipo": "accion", "accion": "filtrar", "parametros": "hola"}],
        [{"id": "n1", "tipo": "accion", "accion": "filtrar", "x": "no-numero"}],
    ):
        respuesta = cliente.put(
            f"/api/proyectos/{pid}/flujo", json={"nodos": nodos, "conexiones": []}
        )
        assert respuesta.status_code in (400, 422), respuesta.text
        assert "Traceback" not in respuesta.text


def test_flujo_con_nan_no_da_500(tmp_path):
    cliente = _cliente(tmp_path)
    pid, _fuente = _proyecto_con_fuente(cliente)
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/flujo",
        content=b'{"nodos":[{"id":"n1","tipo":"accion","accion":"filtrar","x":NaN}],'
        b'"conexiones":[]}',
        headers={"Content-Type": "application/json"},
    )
    assert respuesta.status_code in (400, 422), respuesta.text


def test_vista_previa_avisa_filas_apartadas_aguas_arriba(tmp_path):
    cliente = _cliente(tmp_path)
    contenido = b"canal,importe\nweb,10\nweb,NO ES NUMERO\ntienda,5\n"
    # importe se detecta número solo si la mayoría encaja; se fuerza con más filas
    contenido = b"canal,importe\n" + b"web,10\n" * 5 + b"web,NO ES NUMERO\ntienda,5\n"
    pid, _fuente = _proyecto_con_fuente(cliente, contenido=contenido)
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    fuente_nodo = flujo["nodos"][0]
    nodos = [
        fuente_nodo,
        {
            "id": "agrupar",
            "tipo": "accion",
            "accion": "agrupar_resumir",
            "nombre": "Agrupar",
            "parametros": {
                "agrupar": ["canal"],
                "medidas": [{"campo": "importe", "medida": "sumar", "nombre": "total"}],
            },
            "fuente_id": None,
            "x": 300,
            "y": 40,
        },
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente_nodo["id"],
            "destino_id": "agrupar",
            "salida": "correcta",
            "puerto": 0,
        }
    ]
    assert (
        cliente.put(
            f"/api/proyectos/{pid}/flujo", json={"nodos": nodos, "conexiones": conexiones}
        ).status_code
        == 200
    )
    vista = cliente.get(f"/api/proyectos/{pid}/nodos/agrupar/vista-previa").json()
    assert any("pasado hasta aquí" in aviso for aviso in vista["avisos"]), vista["avisos"]


def test_exportar_actualizar_clave_repetida_o_vacia_avisa(tmp_path):
    from etlmaster.bases_datos import escribir_tabla_bd

    destino = tmp_path / "destino.db"
    datos = {
        "tipo": "sqlite",
        "servidor": str(destino),
        "puerto": None,
        "base_datos": str(destino),
        "usuario": None,
        "contrasena": None,
    }
    columnas = [{"nombre": "email", "tipo": "texto"}, {"nombre": "importe", "tipo": "numero"}]
    with pytest.raises(ValueError, match="clave se repite"):
        escribir_tabla_bd(
            datos,
            "clientes",
            columnas,
            [
                {"email": "a@example.com", "importe": "10"},
                {"email": "a@example.com", "importe": "99"},
            ],
            "actualizar",
            ["email"],
        )
    with pytest.raises(ValueError, match="clave vacía"):
        escribir_tabla_bd(
            datos,
            "clientes",
            columnas,
            [{"email": None, "importe": "10"}],
            "actualizar",
            ["email"],
        )


def test_filas_fuente_paginadas_y_total(tmp_path):
    cliente = _cliente(tmp_path)
    contenido = b"n\n" + b"\n".join(str(i).encode() for i in range(250)) + b"\n"
    pid, fuente = _proyecto_con_fuente(cliente, contenido=contenido)
    pagina = cliente.get(
        f"/api/proyectos/{pid}/fuentes/{fuente['id']}/filas?limite=10&desde=240"
    ).json()
    assert pagina["total"] == 250
    assert pagina["mostrando"] == 10
    assert pagina["filas"][0] == {"n": "240"}


def test_cache_no_sirve_datos_rancios_tras_recargar(tmp_path):
    cliente = _cliente(tmp_path)
    pid, fuente = _proyecto_con_fuente(cliente, contenido=b"canal,importe\nweb,10\n")
    detalle1 = cliente.get(f"/api/proyectos/{pid}").json()
    assert detalle1["fuentes"][0]["num_filas"] == 1
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/fuentes/{fuente['id']}/recargar",
        files={"archivo": ("datos.csv", b"canal,importe\nweb,10\ntienda,5\n", "text/csv")},
    )
    assert respuesta.status_code == 200, respuesta.text
    detalle2 = cliente.get(f"/api/proyectos/{pid}").json()
    assert detalle2["fuentes"][0]["num_filas"] == 2


def test_guardia_local_rechaza_webs_ajenas(tmp_path):
    cliente = _cliente(tmp_path)
    respuesta = cliente.post(
        "/api/proyectos",
        json={"nombre": "CSRF"},
        headers={"Origin": "https://evil.example", "Host": "evil.example"},
    )
    assert respuesta.status_code == 403
    respuesta = cliente.post(
        "/api/proyectos", json={"nombre": "CSRF"}, headers={"Origin": "https://evil.example"}
    )
    assert respuesta.status_code == 403
    assert cliente.get("/docs").status_code == 404
    cabeceras = cliente.get("/").headers
    assert cabeceras["x-content-type-options"] == "nosniff"
    assert cabeceras["x-frame-options"] == "DENY"


def test_subida_con_tope_de_tamano(tmp_path, monkeypatch):
    monkeypatch.setenv("ETLMASTER_MAX_SUBIDA_MB", "1")
    cliente = _cliente(tmp_path)
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Grande"}).json()
    contenido = b"n\n" + b"123456789\n" * 200_000
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("grande.csv", contenido, "text/csv")},
    )
    assert respuesta.status_code == 400
    assert "máximo de 1 MB" in respuesta.json()["detail"]


def test_csv_utf16_de_excel():
    columnas, filas = leer_archivo("unicode.csv", "nombre\timporte\nLucía\t10\n".encode("utf-16"))
    assert columnas == ["nombre", "importe"]
    assert filas == [{"nombre": "Lucía", "importe": "10"}]


def test_calculadora_potencia_anidada_no_cuelga(tmp_path):
    cliente = _cliente(tmp_path)
    pid, _fuente = _proyecto_con_fuente(cliente)
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    fuente_nodo = flujo["nodos"][0]
    nodos = [
        fuente_nodo,
        {
            "id": "calc",
            "tipo": "accion",
            "accion": "calculadora",
            "nombre": "Calc",
            "parametros": {
                "nombre_nueva": "x",
                "expresion": "((10**1000)**1000)**1000",
            },
            "fuente_id": None,
            "x": 300,
            "y": 40,
        },
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente_nodo["id"],
            "destino_id": "calc",
            "salida": "correcta",
            "puerto": 0,
        }
    ]
    assert (
        cliente.put(
            f"/api/proyectos/{pid}/flujo", json={"nodos": nodos, "conexiones": conexiones}
        ).status_code
        == 200
    )
    vista = cliente.get(f"/api/proyectos/{pid}/nodos/calc/vista-previa").json()
    # Panel fase 3: total cuenta buenas y errores juntos del conjunto.
    assert vista["total"] == 1
    assert vista["total_general"] == 1
    assert vista["total_filas_error"] == 1
    assert vista["filas_panel"][0]["es_error"] is True


def test_servidor_bd_con_arroba_rechazado():
    from etlmaster.bases_datos import construir_url_bd

    with pytest.raises(ValueError, match="nombre o una IP"):
        construir_url_bd("postgres", "victima@evil.example", 5432, "db", "u", "p")


def test_xlsx_segunda_hoja_y_formulas_avisan(tmp_path):
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Primera"
    hoja.append(["canal", "importe"])
    hoja.append(["web", 10])
    hoja["B3"] = "=SUMA(B2:B2)"
    segunda = libro.create_sheet("Segunda")
    segunda.append(["secreto"])
    segunda.append(["SOLO_SEGUNDA"])
    destino = io.BytesIO()
    libro.save(destino)
    cliente = _cliente(tmp_path)
    proyecto = cliente.post("/api/proyectos", json={"nombre": "XLSX"}).json()
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("libro.xlsx", destino.getvalue(), "application/octet-stream")},
    )
    # Varias hojas: se pide elegir (0.11.24), no se carga la primera.
    assert respuesta.status_code == 409, respuesta.text
    assert respuesta.json()["eleccion"]["opciones"] == ["Primera", "Segunda"]
    import json as _json

    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("libro.xlsx", destino.getvalue(), "application/octet-stream")},
        data={"opciones": _json.dumps({"hoja_excel": "Primera"})},
    )
    assert respuesta.status_code == 201, respuesta.text
    avisos = " ".join(respuesta.json().get("avisos_archivo") or [])
    assert "Primera" in avisos
    assert "fórmula" in avisos


def test_base_de_datos_corrupta_error_llano(tmp_path):
    ruta = tmp_path / "corrupta.db"
    ruta.write_bytes(b"esto no es sqlite" * 100)
    with pytest.raises(ValueError, match="No se ha podido abrir la base de datos"):
        crear_repositorio(f"sqlite:///{ruta}")
