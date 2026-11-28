"""Punto de entrada principal de DKeyTag.exe."""

from __future__ import annotations

import ctypes
import os
import sys

from PyQt6.QtWidgets import QApplication

from dkeytag import APP_NAME, APP_USER_MODEL_ID, APP_VERSION
from dkeytag.config import get_assets_dir
from dkeytag.ui.main_window import MainWindow
from dkeytag.ui.theme import apply_dkeytag_theme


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
