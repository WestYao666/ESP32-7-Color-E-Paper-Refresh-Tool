from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def gui_config_path() -> Path:
    return Path.home() / ".epaperctl" / "gui_config.json"


DEFAULT_GUI_CONFIG: dict[str, Any] = {
    "recent_images": [],
    "recent_candidate_dirs": [],
    "output_dir": "",
    "window": {},
    "last_options": {
        "fit": "cover",
        "dither": "floyd",
        "rotate": "auto",
        "brightness": 1.0,
        "contrast": 1.0,
        "saturation": 1.0,
        "gamma": 1.0,
        "palette": None,
    },
    "tuning_lists": {
        "brightness": "1.0",
        "contrast": "1.0",
        "saturation": "1.0",
        "gamma": "1.0",
    },
    "last_device": "",
}


def load_gui_config(path: Path | None = None) -> dict[str, Any]:
    config_path = path or gui_config_path()
    if not config_path.exists():
        return json.loads(json.dumps(DEFAULT_GUI_CONFIG))
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    merged = json.loads(json.dumps(DEFAULT_GUI_CONFIG))
    _deep_update(merged, payload)
    return merged


def save_gui_config(config: dict[str, Any], path: Path | None = None) -> None:
    config_path = path or gui_config_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def remember_recent(items: list[str], value: str, limit: int = 10) -> list[str]:
    value = str(value)
    result = [item for item in items if item != value]
    result.insert(0, value)
    return result[:limit]


def _deep_update(target: dict[str, Any], payload: dict[str, Any]) -> None:
    for key, value in payload.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_update(target[key], value)
        else:
            target[key] = value

