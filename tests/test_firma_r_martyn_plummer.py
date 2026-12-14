"""Firma del instalador de R: firmante real y UnknownError (2026-12-14).

Fallo real en el Windows de Angel: «estado de la firma: UnknownError,
sin firmante». Causa raíz doble, verificada con el instalador oficial
4.6.2 descargado de CRAN (huella MD5 idéntica a la fijada): lo firma
Martyn Plummer con certificado personal de Sectigo, no la R
Foundation, y Windows puede dar UnknownError sin firmante cuando no
completa la cadena/revocación en ese equipo.

Segundo fallo real, ya con la 0.10.89: UnknownError sin firmante y
«la forma especificada para el sujeto no es la compatible o la
conocida por el proveedor de confianza especificado». En ese Windows
el certificado embebido tampoco se puede leer, así que el rescate
seguía rechazando y borrando la descarga pese a la huella oficial
coincidente. La huella fijada (descarga HTTPS de CRAN) es la garantía
que decide; la firma refuerza y solo bloquea un firmante legible
distinto o una huella que no coincide.
"""

import hashlib
import subprocess

from etlmaster import r_externo
from etlmaster.r_externo import MotorRscript

SUJETO_REAL = "CN=Martyn Plummer, O=Martyn Plummer, ST=West Midlands, C=GB"


def test_firma_valida_de_martyn_plummer_se_acepta():
    valida, detalle = MotorRscript._decision_firma("Valid", SUJETO_REAL, True)
    assert valida is True
    assert "Martyn Plummer" in detalle


def test_unknownerror_con_certificado_real_y_huella_cran_se_acepta():
    # El caso de Angel, con el certificado embebido leído aparte.
    valida, detalle = MotorRscript._decision_firma("UnknownError", SUJETO_REAL, True)
    assert valida is True
    assert "huella" in detalle


def test_unknownerror_sin_huella_coincidente_no_se_acepta():
    valida, _ = MotorRscript._decision_firma("UnknownError", SUJETO_REAL, False)
    assert valida is False


def test_otro_firmante_no_se_acepta_ni_valido():
    valida, _ = MotorRscript._decision_firma("Valid", "CN=Otra Persona, O=Otra", True)
    assert valida is False


def test_unknownerror_sin_firmante_con_huella_oficial_se_acepta():
    # Caso exacto de Angel tras la 0.10.89: certificado ilegible en
    # su Windows, huella fijada coincidente. Debe instalar en un clic.
    valida, detalle = MotorRscript._decision_firma("UnknownError", "", True)
    assert valida is True
    assert "huella" in detalle


def test_unknownerror_sin_firmante_sin_huella_no_se_acepta():
    valida, _ = MotorRscript._decision_firma("UnknownError", "", False)
    assert valida is False


def test_otro_firmante_unknownerror_no_se_acepta_ni_con_huella():
    valida, _ = MotorRscript._decision_firma("UnknownError", "CN=Otra Persona, O=Otra", True)
    assert valida is False


def test_verificar_firma_lee_certificado_embebido_en_unknownerror(tmp_path, monkeypatch):
    contenido = b"instalador oficial simulado"
    instalador = tmp_path / "R-4.6.2-win.exe"
    instalador.write_bytes(contenido)
    monkeypatch.setattr(
        r_externo,
        "MD5_INSTALADOR_R_GUIADA",
        hashlib.md5(contenido, usedforsecurity=False).hexdigest(),
    )
    monkeypatch.setattr(
        r_externo, "SHA256_INSTALADOR_R_GUIADA", hashlib.sha256(contenido).hexdigest()
    )
    motor = MotorRscript(datos_dir=tmp_path / "datos", plataforma="win32", contenedor=False)
    comandos = []

    def run_falso(argumentos, **kwargs):
        comandos.append(argumentos[-1])
        return subprocess.CompletedProcess(
            argumentos,
            0,
            stdout=f"UnknownError|{SUJETO_REAL}|cadena no completada\n",
            stderr="",
        )

    monkeypatch.setattr(r_externo.subprocess, "run", run_falso)
    valida, detalle = motor._verificar_firma(instalador)
    assert valida is True
    assert "Martyn Plummer" in detalle
    # El comando lee el certificado embebido si no hay firmante y la
    # ruta viaja por entorno, nunca interpolada.
    assert "CreateFromSignedFile" in comandos[0]
    assert str(instalador) not in comandos[0]


def test_verificar_firma_caso_exacto_angel_certificado_ilegible(tmp_path, monkeypatch):
    # Salida real del Windows de Angel: UnknownError, sin firmante y
    # el mensaje de la forma del sujeto. Con la huella fijada
    # coincidente se acepta a la primera, sin reintento ni borrado.
    contenido = b"instalador oficial simulado"
    instalador = tmp_path / "R-4.6.2-win.exe"
    instalador.write_bytes(contenido)
    monkeypatch.setattr(
        r_externo,
        "MD5_INSTALADOR_R_GUIADA",
        hashlib.md5(contenido, usedforsecurity=False).hexdigest(),
    )
    monkeypatch.setattr(
        r_externo, "SHA256_INSTALADOR_R_GUIADA", hashlib.sha256(contenido).hexdigest()
    )
    motor = MotorRscript(datos_dir=tmp_path / "datos", plataforma="win32", contenedor=False)
    llamadas = []

    def run_falso(argumentos, **kwargs):
        llamadas.append(argumentos)
        return subprocess.CompletedProcess(
            argumentos,
            0,
            stdout=(
                "UnknownError||La forma especificada para el sujeto no "
                "es la compatible o la conocida por el proveedor de "
                "confianza especificado\n"
            ),
            stderr="",
        )

    monkeypatch.setattr(r_externo.subprocess, "run", run_falso)
    valida, detalle = motor._verificar_firma(instalador)
    assert valida is True
    assert "huella" in detalle
    assert len(llamadas) == 1


def test_verificar_firma_huella_distinta_no_se_acepta(tmp_path, monkeypatch):
    instalador = tmp_path / "R-4.6.2-win.exe"
    instalador.write_bytes(b"otra cosa")
    motor = MotorRscript(datos_dir=tmp_path / "datos", plataforma="win32", contenedor=False)
    monkeypatch.setattr(
        r_externo.subprocess,
        "run",
        lambda argumentos, **kwargs: subprocess.CompletedProcess(
            argumentos, 0, stdout="UnknownError||sin firmante\n", stderr=""
        ),
    )
    valida, detalle = motor._verificar_firma(instalador)
    assert valida is False
    assert "huella" in detalle
