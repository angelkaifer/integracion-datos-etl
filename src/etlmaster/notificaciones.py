"""Notificación del sistema operativo, best-effort (G1.1, D4/D10).

Cuando una pasada programada no puede importar todo y no se ejecuta,
se intenta avisar con la notificación del propio sistema: toast de
Windows vía PowerShell, ``notify-send`` en Linux y ``osascript`` en
macOS. Nunca correo (D10) y nunca rompe la pasada: si no hay
notificación disponible, se declara el motivo y la pasada sigue su
curso (historial y aviso en el proyecto mandan).

En modo servidor no se intenta: la notificación saldría en el
servidor, donde no hay nadie mirando, y se declara no disponible.
"""

import platform
import shutil
import subprocess
from collections.abc import Callable

# Tope de espera del comando de notificación: avisar nunca puede
# colgar la pasada programada.
ESPERA_SEGUNDOS = 5


def _comando_windows(titulo: str, mensaje: str) -> list[str]:
    """Toast de Windows con PowerShell, textos escapados en comilla simple."""
    def esc(texto: str) -> str:
        return "'" + str(texto).replace("'", "''") + "'"

    guion = (
        "[Windows.UI.Notifications.ToastNotificationManager, "
        "Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null; "
        "$plantilla = [Windows.UI.Notifications.ToastNotificationManager]::"
        "GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::"
        "ToastText02); "
        "$textos = $plantilla.GetElementsByTagName('text'); "
        f"$textos.Item(0).AppendChild($plantilla.CreateTextNode({esc(titulo)})) "
        "| Out-Null; "
        f"$textos.Item(1).AppendChild($plantilla.CreateTextNode({esc(mensaje)})) "
        "| Out-Null; "
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($plantilla); "
        "[Windows.UI.Notifications.ToastNotificationManager]::"
        "CreateToastNotifier('ETLMaster').Show($toast)"
    )
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command", guion]


def _comando_macos(titulo: str, mensaje: str) -> list[str]:
    """Notificación de macOS con osascript, textos escapados."""
    def esc(texto: str) -> str:
        return '"' + str(texto).replace("\\", "\\\\").replace('"', '\\"') + '"'

    return [
        "osascript",
        "-e",
        f"display notification {esc(mensaje)} with title {esc(titulo)}",
    ]


def comando_notificacion(
    titulo: str, mensaje: str, sistema: str | None = None
) -> list[str] | None:
    """Comando de notificación de este sistema, o ``None`` si no hay.

    Args:
        titulo: título corto de la notificación.
        mensaje: cuerpo en llano.
        sistema: ``platform.system()`` inyectable para tests.

    Returns:
        Lista de argumentos lista para ejecutar sin shell, o ``None``
        en un sistema sin vía conocida.
    """
    sistema = sistema or platform.system()
    if sistema == "Windows":
        return _comando_windows(titulo, mensaje)
    if sistema == "Darwin":
        return _comando_macos(titulo, mensaje)
    if sistema == "Linux":
        return ["notify-send", "--app-name=ETLMaster", titulo, mensaje]
    return None


def notificar_sistema(
    titulo: str,
    mensaje: str,
    *,
    modo_servidor: bool = False,
    sistema: str | None = None,
    ejecutar: Callable[..., object] | None = None,
    buscar: Callable[[str], str | None] | None = None,
) -> dict:
    """Intenta la notificación del sistema sin romper nada.

    Args:
        titulo: título corto.
        mensaje: cuerpo en llano, sin secretos.
        modo_servidor: en servidor no se intenta y se declara.
        sistema: sistema operativo inyectable para tests.
        ejecutar: ejecutor de comandos inyectable (``subprocess.run``).
        buscar: localizador de ejecutables inyectable (``shutil.which``).

    Returns:
        Dict {intentada, entregada, motivo}: motivo en llano cuando
        no se pudo, para declararlo en el historial de la pasada.
    """
    if modo_servidor:
        return {
            "intentada": False,
            "entregada": False,
            "motivo": (
                "en el servidor no hay notificación del sistema "
                "disponible para ti"
            ),
        }
    comando = comando_notificacion(titulo, mensaje, sistema)
    if comando is None:
        return {
            "intentada": False,
            "entregada": False,
            "motivo": "este sistema no tiene notificación conocida",
        }
    buscar = buscar or shutil.which
    if buscar(comando[0]) is None:
        return {
            "intentada": False,
            "entregada": False,
            "motivo": f"no se ha encontrado «{comando[0]}» en este equipo",
        }
    ejecutar = ejecutar or subprocess.run
    try:
        resultado = ejecutar(
            comando,
            timeout=ESPERA_SEGUNDOS,
            check=False,
            capture_output=True,
        )
    except Exception:
        return {
            "intentada": True,
            "entregada": False,
            "motivo": "la notificación del sistema ha fallado al lanzarla",
        }
    if getattr(resultado, "returncode", 1) != 0:
        return {
            "intentada": True,
            "entregada": False,
            "motivo": "el sistema no ha aceptado la notificación",
        }
    return {"intentada": True, "entregada": True, "motivo": ""}
