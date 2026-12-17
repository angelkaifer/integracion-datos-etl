"""Bucle 0.11.32: código Python, banco, caja, informes, PDF, formatos,
BD y servidor sin pérdidas mudas."""

import io
import sqlite3
import zipfile

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.banco import CableBanco, ErrorPiezaBanco, PiezaBanco, ejecutar_pieza
from etlmaster.banco_fase2 import ejecutar_fase2
from etlmaster.bases_datos import escribir_tabla_bd, previsualizar_tabla_bd
from etlmaster.codigo_python import ejecutar_codigo_python
from etlmaster.dominio import Conexion, Nodo
from etlmaster.estadistica import resumen_columna
from etlmaster.flujo import ejecutar_flujo
from etlmaster.formatos import escribir_avro, escribir_ods, escribir_pdf, escribir_xlsx
from etlmaster.informes import calcular_informe
from etlmaster.persistencia import crear_repositorio
from etlmaster.r_externo import MotorRscript
from etlmaster.servidor import ErrorServidor, GestorServidor
from etlmaster.tipos import Columna, Tabla


def test_version():
    assert __version__ == "0.11.103"


def _tabla(columnas, filas):
    return Tabla(tuple(Columna(n, t) for n, t in columnas), filas)


def _entrada(columnas, filas):
    return {
        "cable": CableBanco(id="c", proyecto_id="p", origen_id="o", destino_id="g"),
        "origen_id": "o",
        "resultado": {
            "tabla": {
                "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
                "filas": filas,
            }
        },
    }


def _pieza(tipo, parametros, contexto=None):
    return PiezaBanco(id="g", proyecto_id="p", tipo=tipo, nombre=tipo, parametros=parametros)


# -- 1: Mi código Python con formatos españoles y fechas -------------------


def test_codigo_python_formatos_espanoles_y_fechas():
    tabla = _tabla(
        [
            ("importe", "numero"),
            ("pct", "porcentaje"),
            ("dur", "duracion"),
            ("fecha", "fecha"),
            ("cuando", "fecha_hora"),
            ("hora", "hora"),
            ("activo", "si_no"),
        ],
        [
            {
                "importe": "1.234,56 €",
                "pct": "28,5 %",
                "dur": "7:30",
                "fecha": "05/02/2026",
                "cuando": "05/02/2026 09:30",
                "hora": "9:30",
                "activo": "sí",
            },
            {
                "importe": "(250,00 €)",
                "pct": 10,
                "dur": "90 min",
                "fecha": "5 de febrero de 2026",
                "cuando": "2026-02-05T10:00:00+01:00",
                "hora": "10:15:30",
                "activo": 0,
            },
        ],
    )
    codigo = (
        "resultado = datos.copy()\n"
        "resultado['mes'] = datos['fecha'].dt.month\n"
        "resultado['dia'] = datos['cuando'].dt.day\n"
    )
    salida = ejecutar_codigo_python(tabla, codigo)
    filas = salida["tabla"].filas
    assert salida["no_encajan"] == 0
    assert filas[0]["importe"] == pytest.approx(1234.56)
    assert filas[0]["pct"] == pytest.approx(28.5)
    assert filas[0]["dur"] == 450
    assert filas[0]["mes"] == 2 and filas[0]["dia"] == 5
    assert str(filas[0]["hora"]).startswith("09:30")
    assert filas[0]["activo"] is True
    assert filas[1]["importe"] == pytest.approx(-250.0)
    assert filas[1]["dur"] == 90
    assert filas[1]["activo"] is False


# -- 2: banco y fase 2 respetan porcentaje/duración -------------------------


def test_banco_descriptivos_porcentaje_y_duracion():
    for tipo, valores, media in (
        ("porcentaje", ["10 %", "20,5 %", 30], 20.1666667),
        ("duracion", ["1:00", "2:30", "90 min"], 100),
    ):
        entrada = _entrada([("v", tipo)], [{"v": v} for v in valores])
        pieza = _pieza("descriptivos", {"columna_valor": "v", "columna_grupo": ""})
        salida = ejecutar_pieza(pieza, [entrada])
        assert salida["cifra"]["media"] == pytest.approx(media, abs=1e-6), (tipo, salida)


def test_banco_comparar_y_correlacion_duracion_porcentaje():
    filas = [
        {"g": "a", "v": "1:00", "p": "10 %"},
        {"g": "a", "v": "2:00", "p": "20 %"},
        {"g": "b", "v": "3:00", "p": "30 %"},
        {"g": "b", "v": "4:00", "p": "40 %"},
    ]
    entrada = _entrada([("g", "texto"), ("v", "duracion"), ("p", "porcentaje")], filas)
    pieza = _pieza(
        "comparar_grupos",
        {"columna_grupo": "g", "columna_valor": "v", "grupo_a": "a", "grupo_b": "b"},
    )
    with pytest.raises(ErrorPiezaBanco) as fallo:  # sin R: descriptivos en datos
        ejecutar_pieza(pieza, [entrada])
    assert fallo.value.datos["cifra"]["diferencia"] == pytest.approx(120)
    pieza2 = _pieza("correlacion", {"columna_x": "v", "columna_y": "p"})
    try:
        salida = ejecutar_pieza(pieza2, [entrada])
        cifra = salida["cifra"]
    except ErrorPiezaBanco as error:
        cifra = error.datos["cifra"]
    assert cifra["pearson_r"] == pytest.approx(1.0)


def test_fase2_respeta_porcentaje_y_duracion():
    tabla = _tabla(
        [("g", "texto"), ("v", "duracion"), ("p", "porcentaje")],
        [
            {"g": "a", "v": "1:00", "p": "10 %"},
            {"g": "a", "v": "2:00", "p": "20 %"},
            {"g": "b", "v": "3:00", "p": "30 %"},
            {"g": "b", "v": "4:00", "p": "40 %"},
            {"g": "b", "v": "5:00", "p": "50 %"},
        ],
    )
    # ANOVA de la duración por grupo: validación sin R, sin «no son números».
    salida = ejecutar_fase2(
        tabla, "anova", {"columna_valor": "v", "columna_grupo": "g"}, motor_r=None
    )
    assert salida["estado"] == "espera_r" and salida["filas_usadas"] == 5
    salida = ejecutar_fase2(
        tabla, "anova", {"columna_valor": "p", "columna_grupo": "g"}, motor_r=None
    )
    assert salida["estado"] == "espera_r" and salida["filas_usadas"] == 5


# -- 3: caja Repetir, descartadas intermedias -------------------------------


def test_caja_repetir_descartadas_intermedias():
    tabla = _tabla(
        [("cliente", "texto"), ("importe", "numero")],
        [
            {"cliente": "Ana", "importe": 10},
            {"cliente": "Ana", "importe": 10},
            {"cliente": "Ana", "importe": 20},
            {"cliente": "Bruno", "importe": 5},
            {"cliente": "Bruno", "importe": 5},
        ],
    )
    nodos = [
        Nodo("f", "p", "fuente", None, "datos", "Datos", {}, 0, 0),
        Nodo(
            "caja",
            "p",
            "repetir",
            "repetir_por_cada",
            None,
            "Repetir",
            {"columna": "cliente", "entradas": [{"modo": "repartida"}]},
            300,
            0,
        ),
        Nodo(
            "dup",
            "p",
            "accion",
            "quitar_duplicados",
            None,
            "Sin repetidos",
            {"columnas": []},
            340,
            0,
            padre_id="caja",
        ),
        Nodo(
            "sel",
            "p",
            "accion",
            "seleccionar_renombrar",
            None,
            "Columnas",
            {
                "columnas": [
                    {"origen": "cliente", "destino": "cliente"},
                    {"origen": "importe", "destino": "importe"},
                ]
            },
            500,
            0,
            padre_id="caja",
        ),
        Nodo("salida", "p", "salida", None, None, "Resultado", {}, 900, 0),
    ]
    conexiones = [
        Conexion("c1", "p", "f", "caja", "correcta", 0),
        Conexion("c2", "p", "caja", "dup", "entrada_0", 0),
        Conexion("c3", "p", "dup", "sel", "correcta", 0),
        Conexion("c4", "p", "sel", "caja", "salida_caja", 0),
        Conexion("c5", "p", "caja", "salida", "correcta", 0),
    ]
    caja = ejecutar_flujo(nodos, conexiones, {"datos": tabla})["caja"]
    assert caja.estado == "completado"
    assert len(caja.tabla.filas) == 3
    assert caja.descartadas == 2


# -- 4: frecuencias/descriptivos/filtrar con clave canónica -----------------


def test_frecuencias_clave_canonica():
    entrada = _entrada(
        [("fecha", "fecha"), ("correo", "email")],
        [
            {"fecha": "05/02/2026", "correo": "Ana@Ejemplo.es"},
            {"fecha": "2026-02-05", "correo": "ana@ejemplo.es"},
            {"fecha": "06/02/2026", "correo": "luis@ejemplo.es"},
        ],
    )
    salida = ejecutar_pieza(_pieza("frecuencias", {"columna": "fecha"}), [entrada])
    filas = salida["tabla"]["filas"]
    assert sorted(f["filas"] for f in filas) == [1, 2], filas
    salida = ejecutar_pieza(_pieza("frecuencias", {"columna": "correo"}), [entrada])
    assert sorted(f["filas"] for f in salida["tabla"]["filas"]) == [1, 2]
    entrada_num = _entrada([("v", "numero")], [{"v": 1}, {"v": "1.0"}, {"v": "01"}, {"v": 2}])
    salida = ejecutar_pieza(_pieza("frecuencias", {"columna": "v"}), [entrada_num])
    assert sorted(f["filas"] for f in salida["tabla"]["filas"]) == [1, 3]


def test_descriptivos_grupo_clave_canonica():
    entrada = _entrada(
        [("fecha", "fecha"), ("v", "numero")],
        [
            {"fecha": "05/02/2026", "v": 10},
            {"fecha": "2026-02-05", "v": 20},
            {"fecha": "06/02/2026", "v": 30},
        ],
    )
    pieza = _pieza("descriptivos", {"columna_valor": "v", "columna_grupo": "fecha"})
    salida = ejecutar_pieza(pieza, [entrada])
    filas = salida["tabla"]["filas"]
    assert len(filas) == 2, filas
    assert sorted(f["filas usadas"] for f in filas) == [1, 2]


def test_filtrar_banco_clave_canonica():
    entrada = _entrada(
        [("correo", "email"), ("web", "url"), ("v", "numero")],
        [
            {"correo": "Ana@Ejemplo.es", "web": "https://Ejemplo.es/Ruta", "v": "1.0"},
            {"correo": "luis@ejemplo.es", "web": "https://ejemplo.es/ruta", "v": 2},
        ],
    )
    pieza = _pieza("filtrar", {"columna": "correo", "operador": "igual", "valor": "ana@ejemplo.es"})
    assert len(ejecutar_pieza(pieza, [entrada])["tabla"]["filas"]) == 1
    # La ruta de una URL distingue mayúsculas; el servidor no.
    pieza = _pieza(
        "filtrar",
        {"columna": "web", "operador": "igual", "valor": "https://ejemplo.es/Ruta"},
    )
    filas = ejecutar_pieza(pieza, [entrada])["tabla"]["filas"]
    assert len(filas) == 1 and filas[0]["correo"] == "Ana@Ejemplo.es"
    pieza = _pieza("filtrar", {"columna": "v", "operador": "igual", "valor": "1"})
    assert len(ejecutar_pieza(pieza, [entrada])["tabla"]["filas"]) == 1


# -- 5: comparar grupos con R y grupo «sin valor» ---------------------------


def test_comparar_grupos_r_grupo_sin_valor_escrito(monkeypatch):
    tabla = _tabla(
        [("g", "texto"), ("v", "numero")],
        [
            {"g": "sin valor", "v": 10},
            {"g": "sin valor", "v": 12},
            {"g": "norte", "v": 20},
            {"g": "norte", "v": 22},
        ],
    )
    capturado = {}

    def falso_ejecutar(self, rscript, plantilla, argumentos, limite):
        # Lee el CSV que viajaría a R: deben ir las 4 filas con su grupo.
        from pathlib import Path

        capturado["csv"] = Path(argumentos[0]).read_text(encoding="utf-8")
        Path(argumentos[1]).write_text(
            "intervalo_min=1\nintervalo_max=2\np_valor=0.5\n", encoding="utf-8"
        )

        class Proceso:
            returncode = 0

        return Proceso()

    motor = MotorRscript()
    monkeypatch.setattr(motor, "candidatos_rscript", lambda: [("prueba", "Rscript")])
    monkeypatch.setattr(MotorRscript, "_ejecutar", falso_ejecutar)
    contraste = motor.comparar_grupos(
        tabla, "g", "v", "sin valor (escrito así en los datos)", "norte"
    )
    assert contraste["p_valor"] == 0.5
    assert capturado["csv"].count("sin valor (escrito así en los datos)") == 2
    assert capturado["csv"].count("norte") == 2


# -- 6: informes ------------------------------------------------------------


def test_informe_normalizacion_no_cambia_importes():
    importe = 1234567890123.45
    tabla, _, total = calcular_informe(
        _tabla([("g", "texto"), ("x", "numero")], [{"g": "a", "x": importe}]),
        ("g",),
        "sumar",
        "x",
    )
    assert tabla.filas[0]["total de x"] == importe
    assert total == importe
    tabla, _, _ = calcular_informe(
        _tabla([("g", "texto"), ("x", "numero")], [{"g": "a", "x": importe}]),
        ("g",),
        "minimo",
        "x",
    )
    assert tabla.filas[0]["mínimo de x"] == importe


def test_resumen_sin_atipicos_falsos_por_redondeo():
    base = 1234567890123.45
    valores = [base + i for i in range(8)]
    tabla, avisos = resumen_columna(_tabla([("x", "numero")], [{"x": v} for v in valores]), "x")
    resumen = {f["concepto"]: f["valor"] for f in tabla.filas}
    assert resumen["Valores atípicos"] == 0, (resumen, avisos)
    assert resumen["Cuartil 1 (25 %)"] == pytest.approx(base + 1.75)
    assert resumen["Mínimo"] == base


def test_informe_porcentaje_pares_completos():
    # La fila sin ventas no puede aportar coste al numerador.
    tabla, _, total = calcular_informe(
        _tabla(
            [("g", "texto"), ("coste", "numero"), ("ventas", "numero")],
            [
                {"g": "a", "coste": 50, "ventas": 100},
                {"g": "a", "coste": 1000, "ventas": None},
                {"g": "a", "coste": None, "ventas": 1000},
            ],
        ),
        ("g",),
        "porcentaje",
        "coste",
        "ventas",
    )
    assert tabla.filas[0]["coste como % de ventas"] == pytest.approx(50)
    assert total == pytest.approx(50)


def test_resumen_respeta_tipo_porcentaje_duracion():
    for tipo, valores in (
        ("porcentaje", ["10 %", "20 %"]),
        ("duracion", ["1:00", "2:00"]),
    ):
        tabla, _ = resumen_columna(_tabla([("x", tipo)], [{"x": v} for v in valores]), "x")
        resumen = {f["concepto"]: f["valor"] for f in tabla.filas}
        assert resumen["Media"] == pytest.approx(15 if tipo == "porcentaje" else 90)


def test_informe_colision_nombre_medida():
    tabla, _, _ = calcular_informe(
        _tabla(
            [("total de x", "texto"), ("total de x (medida)", "texto"), ("x", "numero")],
            [{"total de x": "a", "total de x (medida)": "b", "x": 5}],
        ),
        ("total de x", "total de x (medida)"),
        "sumar",
        "x",
    )
    nombres = tabla.nombres()
    assert len(nombres) == len(set(nombres)) == 3
    assert list(tabla.filas[0].values())[-1] == 5


# -- 7: PDF -----------------------------------------------------------------


def test_pdf_texto_no_cp1252_rechazo_llano():
    tabla = _tabla([("nombre", "texto")], [{"nombre": "李雷"}])
    with pytest.raises(ValueError) as fallo:
        escribir_pdf(tabla, titulo="Informe")
    mensaje = str(fallo.value)
    assert "nombre" in mensaje and "PDF" in mensaje and "CSV" in mensaje


def test_pdf_cifras_exactas_y_diminutos():
    tabla = _tabla(
        [("importe", "numero"), ("pct", "porcentaje"), ("mini", "numero")],
        [{"importe": 1234567890123.45, "pct": 28.567, "mini": 1e-12}],
    )
    pdf = escribir_pdf(tabla, titulo="Informe").decode("cp1252", errors="replace")
    assert "1.234.567.890.123,45" in pdf
    assert "28,567 %" in pdf
    assert "0,000000000001" in pdf


def test_copia_pdf_lleva_avisos(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    proyecto = servicio.crear_proyecto("Ventas", "")
    servicio.subir_fuente(
        proyecto["id"],
        "ventas.csv",
        b"canal,coste,ventas\nonline,50,100\ntienda,10,0\n",
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    servicio.guardar_flujo(
        proyecto["id"],
        [
            fuente,
            {
                "id": "salida",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "Ventas",
                "parametros": {},
                "x": 700,
                "y": 40,
            },
        ],
        [
            {
                "id": "c1",
                "origen_id": fuente["id"],
                "destino_id": "salida",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    informe = servicio.crear_informe(
        proyecto["id"],
        "Coste %",
        salida["id"],
        ["canal"],
        "porcentaje",
        "coste",
        campo_base="ventas",
    )
    datos, _nombre, _mime = servicio.exportar_copia_informe(proyecto["id"], informe["id"], "pdf")
    texto = datos.decode("cp1252", errors="replace")
    assert "suma cero" in texto and "Aviso" in texto


# -- 8: XLSX/ODS zona y pre-1900, Avro entero grande ------------------------


def test_xlsx_ods_zona_horaria_no_se_descarta():
    tabla = _tabla([("cuando", "fecha_hora")], [{"cuando": "2026-01-01T10:00:00+02:00"}])
    from openpyxl import load_workbook

    libro = load_workbook(io.BytesIO(escribir_xlsx(tabla)))
    celda = libro.active["A2"].value
    assert "+02:00" in str(celda) or "08:00" in str(celda), celda
    with zipfile.ZipFile(io.BytesIO(escribir_ods(tabla))) as paquete:
        contenido = paquete.read("content.xml").decode("utf-8")
    assert "+02:00" in contenido or "08:00" in contenido


def test_xlsx_fecha_pre1900_rechazo_llano():
    tabla = _tabla([("fecha", "fecha")], [{"fecha": "1850-01-01"}])
    with pytest.raises(ValueError) as fallo:
        escribir_xlsx(tabla)
    assert "1900" in str(fallo.value) and "CSV" in str(fallo.value)


def test_avro_entero_grande_rechazo_llano():
    tabla = _tabla([("n", "entero")], [{"n": 2**70}])
    with pytest.raises(ValueError) as fallo:
        escribir_avro(tabla)
    assert "Avro" in str(fallo.value) and "CSV" in str(fallo.value)


# -- 9: BD actualizar -------------------------------------------------------


def _conexion_sqlite(tmp_path):
    return {
        "tipo": "sqlite",
        "servidor": "",
        "puerto": None,
        "base_datos": str(tmp_path / "destino.db"),
        "usuario": "",
        "contrasena": "",
    }


def test_bd_actualizar_clave_canonica(tmp_path):
    conexion = _conexion_sqlite(tmp_path)
    columnas = [
        {"nombre": "id", "tipo": "numero"},
        {"nombre": "correo", "tipo": "email"},
        {"nombre": "valor", "tipo": "numero"},
    ]
    escribir_tabla_bd(
        conexion,
        "t",
        columnas,
        [{"id": 1, "correo": "Ana@Ejemplo.es", "valor": 10}],
        "insertar",
        [],
    )
    resultado = escribir_tabla_bd(
        conexion,
        "t",
        columnas,
        [{"id": "1.0", "correo": "ana@ejemplo.es", "valor": 20}],
        "actualizar",
        ["id", "correo"],
    )
    assert resultado["actualizadas"] == 1 and resultado["insertadas"] == 0
    with sqlite3.connect(tmp_path / "destino.db") as bd:
        assert bd.execute("SELECT COUNT(*), MAX(valor) FROM t").fetchone() == (1, 20)


def test_bd_duplicada_destino_cuenta_real_y_aviso(tmp_path):
    conexion = _conexion_sqlite(tmp_path)
    columnas = [{"nombre": "id", "tipo": "entero"}, {"nombre": "valor", "tipo": "numero"}]
    escribir_tabla_bd(
        conexion,
        "t",
        columnas,
        [{"id": 1, "valor": 10}, {"id": 1, "valor": 11}],
        "insertar",
        [],
    )
    previa = previsualizar_tabla_bd(
        conexion, "t", columnas, [{"id": 1, "valor": 20}], "actualizar", ["id"]
    )
    assert previa["actualizarian"] == 2, previa
    assert any("duplicad" in a or "repetid" in a for a in previa.get("avisos", [])), previa
    resultado = escribir_tabla_bd(
        conexion, "t", columnas, [{"id": 1, "valor": 20}], "actualizar", ["id"]
    )
    assert resultado["actualizadas"] == 2, resultado
    assert any("duplicad" in a or "repetid" in a for a in resultado.get("avisos", []))


def test_bd_duracion_tipo_numerico(tmp_path):
    conexion = _conexion_sqlite(tmp_path)
    columnas = [{"nombre": "id", "tipo": "entero"}, {"nombre": "dur", "tipo": "duracion"}]
    escribir_tabla_bd(conexion, "t", columnas, [{"id": 1, "dur": "7:30"}], "insertar", [])
    with sqlite3.connect(tmp_path / "destino.db") as bd:
        tipo = bd.execute("SELECT type FROM pragma_table_info('t') WHERE name='dur'").fetchone()[0]
        valor, clase = bd.execute("SELECT dur, typeof(dur) FROM t").fetchone()
    assert tipo.upper() != "TEXT"
    assert valor == 450 and clase in ("integer", "real")


# -- 10: servidor -----------------------------------------------------------


def _gestor(tmp_path):
    return GestorServidor(tmp_path / "servidor", iniciar_programadores=False)


def test_servidor_correo_nfc_y_contrasena_espacios(tmp_path):
    gestor = _gestor(tmp_path)
    cuenta, _token = gestor.registrar("nin\u0303o@ejemplo.es", "frase larga segura")
    assert cuenta.correo == "niño@ejemplo.es"
    cuenta2, _ = gestor.iniciar_sesion("niño@ejemplo.es", "frase larga segura")
    assert cuenta2.id == cuenta.id
    with pytest.raises(ErrorServidor):
        gestor.registrar("otra@ejemplo.es", "          ")
    with pytest.raises(ErrorServidor):
        gestor.registrar("otra@ejemplo.es", "  frase larga  ")


def test_servidor_cambio_contrasena_atomico(tmp_path, monkeypatch):
    gestor = _gestor(tmp_path)
    cuenta, token = gestor.registrar("ana@ejemplo.es", "frase larga segura")
    # Otra sesión cambia la contraseña entre la comprobación y la escritura:
    # el segundo cambio con la actual ya vieja no puede pisar al primero.
    import etlmaster.servidor as servidor_mod

    original = servidor_mod._contrasena_valida
    llamadas = {"n": 0}

    def con_cambio_intermedio(contrasena, huella):
        llamadas["n"] += 1
        resultado = original(contrasena, huella)
        if llamadas["n"] == 1 and resultado:
            with gestor._conectar() as conexion:
                conexion.execute(
                    "UPDATE cuentas SET huella = ? WHERE id = ?",
                    (servidor_mod._huella_contrasena("otra frase distinta"), cuenta.id),
                )
        return resultado

    monkeypatch.setattr(servidor_mod, "_contrasena_valida", con_cambio_intermedio)
    with pytest.raises(ErrorServidor):
        gestor.cambiar_contrasena(cuenta, "frase larga segura", "nueva frase segura", token)
    monkeypatch.setattr(servidor_mod, "_contrasena_valida", original)
    gestor.iniciar_sesion("ana@ejemplo.es", "otra frase distinta")


def test_servidor_restaurar_rollback_preserva_token_y_paquetes(tmp_path, monkeypatch):
    gestor = _gestor(tmp_path)
    cuenta, _token = gestor.registrar("ana@ejemplo.es", "frase larga segura")
    carpeta = gestor.carpeta_cuenta(cuenta.id)
    datos = carpeta / "datos"
    (datos / "google_token.json").write_text('{"token": "secreto"}', encoding="utf-8")
    (datos / "r-paquetes").mkdir()
    (datos / "r-paquetes" / "paquete.txt").write_text("paquete", encoding="utf-8")
    copia = gestor.copia_cuenta(cuenta)
    # El servicio nuevo sobre la base restaurada falla: rollback entero.
    original = GestorServidor.servicio_de
    estado = {"fallar": True}

    def servicio_que_falla(self, cuenta_, **kwargs):
        if estado["fallar"] and not kwargs.get("permitir_inactiva"):
            estado["fallar"] = False
            raise RuntimeError("no arranca")
        return original(self, cuenta_, **kwargs)

    monkeypatch.setattr(GestorServidor, "servicio_de", servicio_que_falla)
    with pytest.raises(ErrorServidor):
        gestor.restaurar_cuenta(cuenta, copia, max_bytes=10 * 1024 * 1024)
    assert (datos / "google_token.json").read_text(encoding="utf-8") == '{"token": "secreto"}'
    assert (datos / "r-paquetes" / "paquete.txt").read_text(encoding="utf-8") == "paquete"


def test_servidor_validacion_copia_profunda(tmp_path):
    gestor = _gestor(tmp_path)
    cuenta, _token = gestor.registrar("ana@ejemplo.es", "frase larga segura")
    servicio = gestor.servicio_de(cuenta)
    proyecto = servicio.crear_proyecto("Ventas", "")
    servicio.subir_fuente(proyecto["id"], "ventas.csv", b"canal,importe\nonline,10\n")
    copia = gestor.copia_cuenta(cuenta)
    # Copia con una fuente de columnas JSON rotas: listar proyectos no lo ve,
    # pero restaurar dejaría el proyecto inutilizable.
    salida = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(copia)) as zin,
        zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as zout,
    ):
        for nombre in zin.namelist():
            datos = zin.read(nombre)
            if nombre == "etlmaster.db":
                ruta = tmp_path / "copia.db"
                ruta.write_bytes(datos)
                with sqlite3.connect(ruta) as bd:
                    bd.execute("UPDATE fuentes SET columnas_json = '{roto'")
                    bd.commit()
                    bd.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                datos = ruta.read_bytes()
            zout.writestr(nombre, datos)
    with pytest.raises(ErrorServidor):
        gestor.restaurar_cuenta(cuenta, salida.getvalue(), max_bytes=10 * 1024 * 1024)


def test_servidor_bd_corrupta_restaurar_por_interfaz(tmp_path):
    gestor = _gestor(tmp_path)
    cuenta, _token = gestor.registrar("ana@ejemplo.es", "frase larga segura")
    copia = gestor.copia_cuenta(cuenta)
    gestor._descartar_servicio(cuenta.id)
    carpeta = gestor.carpeta_cuenta(cuenta.id)
    (carpeta / "etlmaster.db").write_bytes(b"esto no es sqlite" * 100)
    for sufijo in ("-wal", "-shm"):
        (carpeta / f"etlmaster.db{sufijo}").unlink(missing_ok=True)
    cliente = TestClient(crear_app(servidor=gestor), raise_server_exceptions=False)
    acceso = cliente.post(
        "/api/cuenta/login",
        json={"correo": "ana@ejemplo.es", "contrasena": "frase larga segura"},
    )
    assert acceso.status_code == 200, acceso.text
    estado = cliente.get("/api/servidor/estado")
    assert estado.status_code == 200 and estado.json()["autenticado"] is True
    csrf = estado.json()["csrf"]
    respuesta = cliente.post(
        "/api/cuenta/restaurar",
        files={"archivo": ("copia.zip", copia, "application/zip")},
        headers={"x-csrf-token": csrf},
    )
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["restaurada"] is True


def test_ejecutar_ahora_finally_si_guardar_falla(tmp_path, monkeypatch):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    proyecto = servicio.crear_proyecto("Ventas", "")
    servicio.subir_fuente(proyecto["id"], "ventas.csv", b"canal,importe\nonline,10\n")
    programacion = servicio.crear_programacion(
        proyecto["id"],
        {"nombre": "Diaria", "frecuencia": "diaria", "hora": "08:00"},
    )

    def guardar_roto(_vez):
        raise RuntimeError("disco")

    monkeypatch.setattr(servicio.repo, "guardar_ejecucion_programada", guardar_roto)
    with pytest.raises((RuntimeError, ValueError)):
        servicio.ejecutar_programacion_ahora(proyecto["id"], programacion["id"])
    assert proyecto["id"] not in servicio._ejecuciones_en_curso


def test_fase2_con_r_real_duracion():
    motor = MotorRscript()
    if not motor.candidatos_rscript():
        pytest.skip("sin R en este equipo")
    tabla = _tabla(
        [("g", "texto"), ("v", "duracion")],
        [
            {"g": "a", "v": "1:00"},
            {"g": "a", "v": "2:00"},
            {"g": "b", "v": "3:00"},
            {"g": "b", "v": "4:00"},
            {"g": "b", "v": "5:00"},
        ],
    )
    salida = ejecutar_fase2(
        tabla, "anova", {"columna_valor": "v", "columna_grupo": "g"}, motor_r=motor
    )
    assert salida["estado"] == "al_dia", salida
    assert salida["filas_usadas"] == 5
