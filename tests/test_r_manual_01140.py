"""Decisión Angel: R solo enlace oficial de la última versión + Comprobar R."""

from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.r_externo import ENLACE_OFICIAL_R, MotorRscript

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_interfaz_sin_instalacion_automatica_r_y_con_enlace_y_comprobar():
    assert "Instalación automática de R" not in INTERFAZ
    assert "data-instalar-r-automatico" not in INTERFAZ
    assert 'id="instalar-r"' not in INTERFAZ
    assert "Descargar la última versión de R desde CRAN (sitio oficial)" in INTERFAZ
    assert "https://cran.r-project.org/bin/windows/base/" in INTERFAZ
    assert ">Comprobar R</button>" in INTERFAZ or "Comprobar R</button>" in INTERFAZ
    assert "data-comprobar-r" in INTERFAZ


def test_estado_r_no_ofrece_automatica_y_enlace_es_ultima_version(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "sin-r"))
    motor = MotorRscript(datos_dir=tmp_path, plataforma="win32", contenedor=False)
    estado = motor.estado()
    assert ENLACE_OFICIAL_R == "https://cran.r-project.org/bin/windows/base/"
    assert estado["enlace_oficial"] == ENLACE_OFICIAL_R
    assert estado["instalacion_automatica"] is False
    assert estado["arreglo"] != "instalar_r"
    assert "Instalación automática de R" not in estado["mensaje"]
    assert "última versión" in estado["mensaje"]
    assert "Comprobar R" in estado["mensaje"]


def test_servicio_rechaza_instalar_r_automaticamente(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path / 'etlmaster.db'}"))
    with pytest.raises(ValueError, match="última versión.*enlace oficial.*Comprobar R"):
        servicio.iniciar_instalacion_r(True)
    with pytest.raises(ValueError, match="última versión.*enlace oficial.*Comprobar R"):
        servicio.instalar_r(True)
