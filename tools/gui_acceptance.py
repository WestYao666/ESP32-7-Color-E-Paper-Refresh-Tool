from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
CLI_DIR = ROOT / "cli"
if str(CLI_DIR) not in sys.path:
    sys.path.insert(0, str(CLI_DIR))

from epaperctl.config import load_config  # noqa: E402
from epaperctl.gui.main_window import MainWindow  # noqa: E402
from epaperctl.gui.models import DeviceInfo  # noqa: E402


def _token() -> str:
    token = os.environ.get("EPAPER_AUTH_TOKEN") or load_config().get("token", "")
    if token:
        return str(token)
    secrets = ROOT / "firmware" / "main" / "secrets.h"
    if not secrets.exists():
        raise RuntimeError("missing token")
    import re

    match = re.search(r'(?m)^\s*#define\s+EPAPER_AUTH_TOKEN\s+"((?:\\.|[^"\\])*)"', secrets.read_text(encoding="utf-8"))
    if not match:
        raise RuntimeError("EPAPER_AUTH_TOKEN not found")
    return match.group(1).replace('\\"', '"').replace("\\\\", "\\")


def _wait_for(predicate, timeout: float, app: QApplication, label: str) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.05)
    raise TimeoutError(label)


def _status_ok(payload: dict) -> bool:
    return payload.get("state") in {"done", "idle"} and payload.get("error_code") in {None, ""}


def main() -> int:
    parser = argparse.ArgumentParser(description="Drive GUI workflows offscreen for hardware acceptance.")
    parser.add_argument("--host", default="192.168.31.243")
    parser.add_argument("--image", type=Path, default=Path(r"C:\Users\WEST\Downloads\photo_2025-11-23_11-32-34.jpg"))
    parser.add_argument("--candidates", type=Path, default=ROOT / "out" / "photo_2025-11-23_11-32-34_tuning" / "selected")
    parser.add_argument("--skip-send", action="store_true")
    args = parser.parse_args()

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication([])
    window = MainWindow(auto_scan=False)
    window.current_device = DeviceInfo(host=args.host)
    window.host_edit.setText(args.host)
    window.token_edit.setText(_token())
    results: dict[str, object] = {}

    window.load_image(args.image)
    _wait_for(lambda: window.current_frame is not None and window.current_artifact is not None, 90, app, "preview generation timed out")
    results["preview_generated"] = True
    results["preview_path"] = str(window.current_artifact.preview_png)

    if not args.skip_send:
        before = len(window.log_text.toPlainText())
        window.send_current()
        _wait_for(lambda: not window.device_busy and len(window.log_text.toPlainText()) > before, 360, app, "normal image send timed out")
        normal_log = window.log_text.toPlainText()
        results["normal_send_done"] = "发送完成" in normal_log and '"state": "done"' in normal_log

    window.load_candidate_dir(args.candidates)
    _wait_for(lambda: len(window.candidates) > 0, 10, app, "candidate load timed out")
    window.candidate_list.setCurrentRow(min(1, len(window.candidates) - 1))
    app.processEvents()
    results["candidate_count"] = len(window.candidates)
    results["candidate_selected"] = window.candidate_list.currentRow() + 1

    if not args.skip_send:
        before = len(window.log_text.toPlainText())
        window.send_selected_candidate()
        _wait_for(lambda: not window.device_busy and len(window.log_text.toPlainText()) > before, 360, app, "candidate send timed out")
        candidate_log = window.log_text.toPlainText()
        results["candidate_send_done"] = "发送完成" in candidate_log and '"state": "done"' in candidate_log

    good_token = window.token_edit.text()
    window.token_edit.setText("definitely-wrong-token")
    before = len(window.log_text.toPlainText())
    window.test_pattern()
    _wait_for(lambda: not window.device_busy and len(window.log_text.toPlainText()) > before, 60, app, "bad token path timed out")
    bad_token_log = window.log_text.toPlainText()
    results["bad_token_detected"] = "auth_failed" in bad_token_log or "未授权" in bad_token_log or "设备操作失败" in bad_token_log
    window.token_edit.setText(good_token)

    print(json.dumps(results, ensure_ascii=False, indent=2))
    if not results.get("preview_generated"):
        return 1
    if not args.skip_send and not (results.get("normal_send_done") and results.get("candidate_send_done")):
        return 1
    if not results.get("bad_token_detected"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
