from __future__ import annotations

import sys


def run() -> int:
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        raise SystemExit("PySide6 is not installed. Install GUI dependencies with: py -3 -m pip install -e .[gui]") from exc

    from .main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("七色墨水屏刷新工具")
    smoke_test = "--smoke-test" in sys.argv
    window = MainWindow(auto_scan=not smoke_test)
    if smoke_test:
        return 0
    window.show()
    return int(app.exec())
