"""R en condiciones (0.10.34): detección, versiones fijadas y límites."""

import os
import shutil
import stat
import sys
from pathlib import Path

import pytest

from etlmaster.r_externo import (
    MD5_INSTALADOR_R_GUIADA,
    VERSION_R_GUIADA,
    MotorRscript,
    url_instalador_r,
    url_paquete_cran,
)
from etlmaster.tipos import Columna, Tabla

HAY_R = shutil.which("Rscript") is not None


def _falso_rscript(ruta: Path, cuerpo: str) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("#!/bin/sh\n" + cuerpo, encoding="utf-8")
    ruta.chmod(ruta.stat().st_mode | stat.S_IXUSR)
    return ruta


def test_instalador_guiado_fijado_con_huella():
    assert VERSION_R_GUIADA == "4.6.2"
    assert url_instalador_r() == (
        "https://cran.r-project.org/bin/windows/base/old/4.6.2/R-4.6.2-win.exe"
    )
    assert MD5_INSTALADOR_R_GUIADA == "d01b7413cce5540a35eaf8295ef32197"
    with pytest.raises(ValueError):
        url_paquete_cran("../malo", "1.0")
    with pytest.raises(ValueError):
        MotorRscript(paquetes={"malo;rm": "1.0"})
    with pytest.raises(ValueError):
        MotorRscript(tiempo_limite=0)


@pytest.mark.skipif(sys.platform == "win32", reason="guiones sh de prueba")
def test_portable_roto_no_tapa_al_sistema(tmp_path, monkeypatch):
    datos = tmp_path / "datos"
    _falso_rscript(datos / "r" / "bin" / "Rscript", "echo roto >&2\nexit 3\n")
    sistema = _falso_rscript(
        tmp_path / "sistema" / "Rscript",
        "echo 'R version 9.9.9 (prueba)'\n",
    )
    monkeypatch.setenv("PATH", str(sistema.parent))
    motor = MotorRscript(datos_dir=datos)
    estado = motor.estado()
    assert estado["estado"] == "listo"
    assert estado["origen"] == "del sistema"
    assert estado["ruta"] == str(sistema)


@pytest.mark.skipif(sys.platform == "win32", reason="guiones sh de prueba")
def test_portable_ejecutable_manda_sobre_sistema(tmp_path, monkeypatch):
    datos = tmp_path / "datos"
    portable = _falso_rscript(
        datos / "r" / "bin" / "Rscript", "echo 'R version 4.6.2 (portable)'\n"
    )
    sistema = _falso_rscript(tmp_path / "sistema" / "Rscript", "echo 'R version 4.3.3 (sistema)'\n")
    monkeypatch.setenv("PATH", str(sistema.parent))
    estado = MotorRscript(datos_dir=datos).estado()
    assert estado["origen"] == "portable de ETLMaster"
    assert estado["ruta"] == str(portable)
    assert "4.6.2" in estado["version"]


@pytest.mark.skipif(not HAY_R, reason="R no está instalado en esta máquina")
def test_version_de_paquete_distinta_a_la_fijada_cuenta_como_falta(tmp_path):
    # methods es paquete base de R: está, pero no en la versión fijada.
    motor = MotorRscript(datos_dir=tmp_path, paquetes={"methods": "0.0.1"})
    estado = motor.estado()
    assert estado["estado"] == "faltan_paquetes"
    assert estado["paquetes_faltantes"] == ["methods"]
    detalle = estado["paquetes_detalle"][0]
    assert detalle["version_fijada"] == "0.0.1"
    assert detalle["version_instalada"] not in (None, "0.0.1")
    assert "versión fijada" in estado["mensaje"]


@pytest.mark.skipif(sys.platform == "win32", reason="guiones sh de prueba")
def test_timeout_mata_y_dice_en_llano(tmp_path):
    lento = _falso_rscript(tmp_path / "Rscript", "sleep 5\n")
    motor = MotorRscript(rscript_path=str(lento), datos_dir=tmp_path, tiempo_limite=1)
    estado = motor.estado()
    assert estado["disponible"] is False
    assert "tardado demasiado" in estado["mensaje"]
    assert "funciona perfecto sin R" in estado["mensaje"]


def test_limite_de_filas_antes_de_llamar_a_r(tmp_path):
    motor = MotorRscript(rscript_path="/no/existe/Rscript", datos_dir=tmp_path)
    tabla = Tabla(
        (Columna("grupo", "texto"), Columna("importe", "numero")),
        [{"grupo": "a", "importe": "1"}] * 500_001,
    )
    with pytest.raises(ValueError, match="500,000|500.000"):
        motor.analizar(tabla, "grupo", "importe")


@pytest.mark.skipif(not HAY_R, reason="R no está instalado en esta máquina")
def test_r_real_sigue_calculando(tmp_path):
    motor = MotorRscript(datos_dir=tmp_path)
    tabla = Tabla(
        (Columna("canal", "texto"), Columna("importe", "numero")),
        [
            {"canal": "web", "importe": "10"},
            {"canal": "web", "importe": "20"},
            {"canal": "web", "importe": "1000"},
        ],
    )
    resultado, _avisos = motor.analizar(tabla, "canal", "importe")
    assert resultado.filas[0]["mediana de importe"] == 20
    assert os.access(motor.buscar_rscript(), os.X_OK)
