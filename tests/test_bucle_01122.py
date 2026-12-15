"""Bucle 0.11.25: gráficos R, buscar con cuentas y SSRF sin rebinding."""

import shutil
import socket
import subprocess

import pytest

from etlmaster.banco import PiezaBanco, codigo_r_generado
from etlmaster.dominio import Columna, Tabla
from etlmaster.fuentes_web import _resolver_validado, leer_archivo_url
from etlmaster.nodos import ejecutar_accion


def _pieza(tipo, parametros):
    return PiezaBanco("p1", "proyecto", tipo, "Pieza", parametros)


def _ejecutar_r(tmp_path, pieza, datos_r, salida_r="cat('ok')"):
    rscript = shutil.which("Rscript")
    if rscript is None:
        pytest.skip("sin Rscript en esta máquina")
    guion = tmp_path / "pieza.R"
    guion.write_text(
        "pdf(NULL)\n" + datos_r + "\n" + codigo_r_generado(pieza) + "\n" + salida_r + "\n",
        encoding="utf-8",
    )
    proceso = subprocess.run([rscript, str(guion)], capture_output=True, text=True, timeout=60)
    assert proceso.returncode == 0, proceso.stderr
    return proceso.stdout.strip()


_DATOS_ES = (
    "datos <- data.frame(categoría = c('Málaga', 'A Coruña', 'Jaén'), "
    "`importe €` = c('1.234,56 €', '900,00 €', '2.000,00 €'), "
    "`coste €` = c('100,00 €', '200,00 €', '300,00 €'), "
    "`grupo ñ` = c('niños', '', 'sin valor'), "
    "check.names = FALSE, stringsAsFactors = FALSE)"
)


@pytest.mark.parametrize(
    ("tipo", "parametros"),
    [
        ("grafico", {"tipo_grafico": "barras", "columna_x": "categoría", "columna_y": "importe €"}),
        ("grafico", {"tipo_grafico": "linea", "columna_x": "categoría", "columna_y": "importe €"}),
        (
            "grafico",
            {"tipo_grafico": "dispersion", "columna_x": "coste €", "columna_y": "importe €"},
        ),
        (
            "grafico_investigacion",
            {
                "tipo_investigacion": "dispersion_recta",
                "columna_x": "coste €",
                "columna_y": "importe €",
            },
        ),
        (
            "grafico_investigacion",
            {"tipo_investigacion": "residuos", "columna_x": "coste €", "columna_y": "importe €"},
        ),
        ("grafico_investigacion", {"tipo_investigacion": "histograma", "columna_y": "importe €"}),
        ("grafico_investigacion", {"tipo_investigacion": "densidad", "columna_y": "importe €"}),
        (
            "grafico_investigacion",
            {
                "tipo_investigacion": "caja_grupo",
                "columna_y": "importe €",
                "columna_grupo": "grupo ñ",
            },
        ),
        (
            "grafico_investigacion",
            {
                "tipo_investigacion": "serie_prevision",
                "columna_x": "categoría",
                "columna_y": "importe €",
            },
        ),
    ],
)
def test_graficos_r_numero_espanol(tmp_path, tipo, parametros):
    assert _ejecutar_r(tmp_path, _pieza(tipo, parametros), _DATOS_ES) == "ok"


def test_filtrar_r_mayusculas_y_numero_espanol(tmp_path):
    datos = (
        "datos <- data.frame(ciudad = c('MÁLAGA', 'Málaga', 'málaga', 'Jaén'), "
        "importe = c('900,00 €', '1.234,56 €', '2.000,00 €', '10,00 €'), "
        "stringsAsFactors = FALSE)"
    )
    pieza = _pieza("filtrar", {"columna": "ciudad", "operador": "igual", "valor": "málaga"})
    assert _ejecutar_r(tmp_path, pieza, datos, "cat(nrow(resultado))") == "3"
    pieza = _pieza("filtrar", {"columna": "ciudad", "operador": "contiene", "valor": "MÁLA"})
    assert _ejecutar_r(tmp_path, pieza, datos, "cat(nrow(resultado))") == "3"
    pieza = _pieza("filtrar", {"columna": "importe", "operador": "igual", "valor": "1234,56"})
    assert _ejecutar_r(tmp_path, pieza, datos, "cat(nrow(resultado))") == "1"


def test_serie_r_fechas_desordenadas_y_ventana_automatica(tmp_path):
    meses = [f"01/{m:02d}/2025" for m in range(1, 13)] + ["01/01/2026", "01/02/2026"]
    valores = [f"{110 + 10 * i},00 €" for i in range(14)]
    pares = list(reversed(list(zip(meses, valores, strict=True))))
    datos = (
        "datos <- data.frame(mes = c("
        + ", ".join(f"'{m}'" for m, _ in pares)
        + "), ventas = c("
        + ", ".join(f"'{v}'" for _, v in pares)
        + "), stringsAsFactors = FALSE)"
    )
    pieza = _pieza(
        "serie_temporal",
        {
            "columna_tiempo": "mes",
            "columna_valor": "ventas",
            "periodo_estacional": 12,
            "pasos_prevision": 3,
            "ventana_media_movil": 0,
        },
    )
    salida = _ejecutar_r(
        tmp_path,
        pieza,
        datos,
        "cat(paste(resultado$previsión[!is.na(resultado$previsión)], collapse = ','))",
    )
    assert salida == "250,260,270"


def _tabla(columnas, filas):
    return Tabla(tuple(Columna(n, t) for n, t in columnas), filas)


def test_buscar_cuentas_secundaria_cuadran():
    principal = _tabla([("k", "entero")], [{"k": 1}, {"k": 9}])
    secundaria = _tabla(
        [("k", "entero"), ("v", "texto")],
        [{"k": 1, "v": "a"}, {"k": 1, "v": "b"}, {"k": 2, "v": "c"}, {"k": None, "v": "d"}],
    )
    resultado = ejecutar_accion(
        "buscar_en_otra",
        {"clave_principal": "k", "clave_secundaria": "k", "columnas_a_traer": ["v"]},
        [principal, secundaria],
    )
    aviso = " ".join(resultado.avisos)
    assert "De las 4 filas de la otra tabla: 1 se ha usado" in aviso
    assert "1 no se ha traído por clave repetida" in aviso
    assert "2 no tienen pareja en la principal (1 con la clave vacía)" in aviso


def test_buscar_sin_pareja_y_tipos():
    principal = _tabla([("k", "porcentaje")], [{"k": "50%"}])
    secundaria = _tabla([("k", "numero"), ("v", "texto")], [{"k": 50, "v": "a"}])
    resultado = ejecutar_accion(
        "buscar_en_otra",
        {"clave_principal": "k", "clave_secundaria": "k", "columnas_a_traer": ["v"]},
        [principal, secundaria],
    )
    assert resultado.tabla.filas[0]["v"] == "a"
    # sí/no contra entero no empareja en ningún sentido
    for tipo_p, valor_p, tipo_s, valor_s in [
        ("si_no", True, "entero", 1),
        ("entero", 1, "si_no", True),
    ]:
        resultado = ejecutar_accion(
            "buscar_en_otra",
            {"clave_principal": "k", "clave_secundaria": "k", "columnas_a_traer": ["v"]},
            [
                _tabla([("k", tipo_p)], [{"k": valor_p}]),
                _tabla([("k", tipo_s), ("v", "texto")], [{"k": valor_s, "v": "a"}]),
            ],
        )
        assert resultado.tabla.filas[0]["v"] is None


def test_ssrf_rebinding_no_conecta_a_interna(monkeypatch):
    for variable in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
        monkeypatch.delenv(variable, raising=False)
    respuestas = iter(["93.184.216.34", "127.0.0.1", "127.0.0.1"])
    destinos = []

    def getaddrinfo(host, puerto, *args, **kwargs):
        ip = host if host[0].isdigit() else next(respuestas)
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, puerto or 0))]

    def connect(self, direccion):
        destinos.append(direccion[0])
        raise ConnectionRefusedError(direccion)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", connect)
    with pytest.raises(ValueError, match="No se ha podido conectar"):
        leer_archivo_url("http://rebind.example:8103/datos.csv", bloquear_internas=True)
    assert destinos == ["93.184.216.34"]


def test_ssrf_resolver_mixto_y_fallo_cierran(monkeypatch):
    def mixto(host, puerto, *args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", puerto)),
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", puerto)),
        ]

    monkeypatch.setattr(socket, "getaddrinfo", mixto)
    with pytest.raises(ValueError, match="dirección interna"):
        _resolver_validado("rebind.example", 80, proteger=True)

    def falla(host, puerto, *args, **kwargs):
        raise socket.gaierror("sin DNS")

    monkeypatch.setattr(socket, "getaddrinfo", falla)
    with pytest.raises(ValueError, match="resolver"):
        _resolver_validado("rebind.example", 80, proteger=True)
