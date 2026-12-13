"""Semilla Firebird con la ruta real de isql (0.10.66).

En la imagen jacobalberty/firebird:3.0 el cliente se llama ``isql``
y vive en ``/usr/local/firebird/bin``, fuera del PATH del
contenedor; ``isql-fb`` no existe y el comando documentado fallaba
en el PC de Angel. El comando de siembra lleva la ruta completa.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
COMANDO = (
    "exec firebird /usr/local/firebird/bin/isql -user sysdba "
    "-password masterkey localhost:/firebird/data/demo.fdb "
    "-i /semilla/semilla-firebird.sql"
)


def test_comando_semilla_firebird_con_ruta_completa():
    for ruta in (
        RAIZ / "bd-pruebas" / "README.md",
        RAIZ / "bd-pruebas" / "semilla-firebird.sql",
    ):
        texto = ruta.read_text(encoding="utf-8")
        assert COMANDO in texto, ruta
        assert "exec firebird isql-fb" not in texto, ruta
