"""The window of the app: pywebview over WebView2, showing the UI that the core serves."""

import locale
import logging
import sys
from pathlib import Path

import webview

from lamacast.app.core import Core

log = logging.getLogger(__name__)
WEBVIEW2_DOWNLOAD = "https://developer.microsoft.com/microsoft-edge/webview2/"
WEBVIEW2_CLIENT = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"

TEXTS = {
    "en": {
        "close": "Lamacast is recording",
        "close_question": "Stop and save the recording?",
        "no_webview2": "Lamacast needs Microsoft Edge WebView2. "
        "Its download page opens now; install it and start Lamacast again.",
    },
    "ru": {
        "close": "Lamacast записывает матч",
        "close_question": "Остановить и сохранить запись?",
        "no_webview2": "Для Lamacast нужен Microsoft Edge WebView2. "
        "Сейчас откроется страница загрузки: установите WebView2 и запустите Lamacast снова.",
    },
}


def text(key: str) -> str:
    language = (locale.getlocale()[0] or "").lower()
    russian = language.startswith(("ru", "russian"))
    return TEXTS["ru" if russian else "en"][key]


def has_webview2() -> bool:
    """Without WebView2 pywebview falls back to Internet Explorer, where the UI stays blank."""
    if sys.platform != "win32":
        return True
    import winreg

    places = [
        (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\" + WEBVIEW2_CLIENT),
        (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\" + WEBVIEW2_CLIENT),
        (winreg.HKEY_CURRENT_USER, "Software\\" + WEBVIEW2_CLIENT),
    ]
    for root, key in places:
        try:
            with winreg.OpenKey(root, key) as opened:
                version = str(winreg.QueryValueEx(opened, "pv")[0])
        except OSError:
            continue
        if version and version != "0.0.0.0":
            return True
    return False


def show(url: str, core: Core, storage: Path) -> None:
    """Show the window until it is closed; closing during a recording asks first."""
    window = webview.create_window(
        "Lamacast", url, width=1360, height=860, min_size=(900, 600), background_color="#12161c"
    )
    assert window is not None

    def on_closing() -> bool:
        if not core.recording:
            return True
        return bool(window.create_confirmation_dialog(text("close"), text("close_question")))

    window.events.closing += on_closing
    # Without this the window drops the logs and videos saved from the page.
    webview.settings["ALLOW_DOWNLOADS"] = True
    # Not private, so the UI keeps its settings (the language) from one start to the next.
    webview.start(private_mode=False, storage_path=str(storage))
    log.info("window closed")
