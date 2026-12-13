"""Testeo 6, puntos 12 y 13: Db2 comprobado y Access incluido.

Db2 no arranca en la VM (sin demonio Docker, podman sin overlay y
la imagen exige privilegios): kit PC actualizado con la causa
exacta. Access: «sqlalchemy-access» va incluido en el extra
access/todas-bd solo en Windows (arrastra pywin32) para que
iniciar.bat lo instale sin pedir ayuda; si falta el controlador
ODBC de Microsoft, el aviso lo nombra en llano.
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from etlmaster.bases_datos import explicar_error_bd  # noqa: E402


def test_sqlalchemy_access_incluido_solo_en_windows():
    pyproject = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert pyproject.count("sqlalchemy-access>=2.0; sys_platform == 'win32'") == 2
    assert "access = [" in pyproject and "todas-bd = [" in pyproject
    lock = (RAIZ / "uv.lock").read_text(encoding="utf-8")
    assert 'name = "sqlalchemy-access"' in lock


def test_falta_paquete_access_dice_reabrir_con_iniciar_bat():
    error = ImportError("No module named 'sqlalchemy_access'")
    mensaje = explicar_error_bd(error, "access")
    if sys.platform == "win32":
        assert "iniciar.bat" in mensaje and "incluido" in mensaje
    else:
        assert "solo funciona en Windows" in mensaje


def test_falta_controlador_odbc_access_se_nombra_en_llano(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    error = Exception("[IM002] Data source name not found")
    mensaje = explicar_error_bd(error, "access")
    assert "Access Database Engine" in mensaje
    assert "64 bits" in mensaje
