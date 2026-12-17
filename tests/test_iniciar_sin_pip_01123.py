"""iniciar.bat/sh arrancan aunque el .venv se creara con uv sin pip.

Defecto real en Windows (0.11.122): «No module named pip».
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def test_bat_comprueba_pip_y_siembra_antes_de_instalar() -> None:
    bat = (RAIZ / "iniciar.bat").read_text(encoding="utf-8")
    assert bat.index("-m pip --version") < bat.index("-m ensurepip")
    assert bat.index("-m ensurepip") < bat.index("-m pip install")
    assert 'uv pip install --python ".venv\\Scripts\\python.exe"' in bat
    assert "borra la carpeta .venv" in bat


def test_sh_comprueba_pip_y_siembra_antes_de_instalar() -> None:
    sh = (RAIZ / "iniciar.sh").read_text(encoding="utf-8")
    assert sh.index("-m pip --version") < sh.index("-m ensurepip")
    assert sh.index("-m ensurepip") < sh.index("-m pip install")
    assert "uv pip install --python .venv/bin/python" in sh
    assert "Borra la carpeta .venv" in sh
