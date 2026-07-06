from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ImageOptions:
    fit: str = "cover"
    dither: str = "floyd"
    rotate: str = "auto"
    brightness: float = 1.0
    contrast: float = 1.0
    saturation: float = 1.0
    gamma: float = 1.0
    palette: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DeviceInfo:
    host: str
    port: int = 47374
    device_id: str = ""
    device_name: str = ""
    busy: bool = False

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "DeviceInfo":
        return cls(
            host=str(payload.get("host", "")),
            port=int(payload.get("http", payload.get("port", 47374))),
            device_id=str(payload.get("device_id", "")),
            device_name=str(payload.get("device_name", payload.get("device", ""))),
            busy=bool(payload.get("busy", False)),
        )

    def label(self) -> str:
        name = self.device_name or "epaper"
        ident = f" {self.device_id}" if self.device_id else ""
        return f"{name}{ident} @ {self.host}:{self.port}"


@dataclass(frozen=True)
class ConversionArtifact:
    source_path: Path
    input_mode: str
    converted_bmp: Path | None
    preview_png: Path | None
    metadata_json: Path | None
    frame: bytes
    options: ImageOptions


@dataclass(frozen=True)
class CandidateItem:
    index: int
    path: Path
    preview: Path | None = None
    rank: int | None = None
    score: str = ""
    fit: str = ""
    dither: str = ""
    brightness: str = ""
    contrast: str = ""
    saturation: str = ""
    gamma: str = ""
    short_hash: str = ""

