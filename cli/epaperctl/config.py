from __future__ import annotations

import json
import os
from pathlib import Path


def config_path() -> Path:
    return Path.home() / ".epaperctl" / "config.json"


def load_config() -> dict:
    path = config_path()
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_config(config: dict) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2, sort_keys=True), encoding="utf-8")


def resolve_token(cli_token: str | None) -> str | None:
    if cli_token:
        return cli_token
    if os.environ.get("EPAPER_AUTH_TOKEN"):
        return os.environ["EPAPER_AUTH_TOKEN"]
    return load_config().get("token")


def default_device() -> str | None:
    return load_config().get("default_device")

