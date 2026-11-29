"""Punto de entrada principal de DKeyTag.exe."""

from __future__ import annotations

import ctypes
import faulthandler
import os
import sys
import traceback
from datetime import datetime

from PyQt6.QtWidgets import QApplication

from dkeytag import APP_NAME, APP_USER_MODEL_ID, APP_VERSION
from dkeytag.config import get_assets_dir, get_data_dir
from dkeytag.ui.main_window import MainWindow
from dkeytag.ui.theme import apply_dkeytag_theme


def _install_crash_logging() -> Path | None:
    """v1.1.4: si la app se cierra de golpe, deja la causa escrita.

    faulthandler escribe el rastro de un cierre duro (segfault) y el
    excepthook el de una excepción no controlada, ambos en
    DKeyTag-Data/dkeytag-error.log, junto al ejecutable. Si la app
    se vuelve a cerrar sola, ese archivo dice la línea exacta.
    Nunca rompe el arranque: si el registro falla, se sigue sin él.
    """
    try:
        log_path = get_data_dir() / "dkeytag-error.log"
        faulthandler.enable(
            file=log_path.open("a", encoding="utf-8"), all_threads=True
        )
        return log_path
    except Exception:
        return None


def _excepthook(exc_type, exc_value, exc_tb) -> None:
    try:
        log_path = get_data_dir() / "dkeytag-error.log"
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"\n[{datetime.now().isoformat()}] Excepción no controlada:\n")
            traceback.print_exception(exc_type, exc_value, exc_tb, file=fh)
    except Exception:
        pass
    sys.__excepthook__(exc_type, exc_value, exc_tb)


def _set_windows_app_id() -> None:
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    self_check = "--self-check" in args

    if self_check and not os.environ.get("QT_QPA_PLATFORM"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"

    _set_windows_app_id()
    _install_crash_logging()
    sys.excepthook = _excepthook
    app = QApplication([APP_NAME])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    apply_dkeytag_theme(app)

    window = MainWindow()

    if self_check:
        tab_texts = [btn.text().strip() for btn in window.nav_buttons]
        assets_ok = (get_assets_dir() / "dkeytag.ico").exists()
        print(
            f"SELF_CHECK_OK app={APP_NAME} version={APP_VERSION} "
            f"tabs={','.join(tab_texts)} assets_ok={assets_ok}"
        )
        window.close()
        return 0 if (tab_texts == list(MainWindow.TAB_TITLES) and assets_ok) else 1

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
