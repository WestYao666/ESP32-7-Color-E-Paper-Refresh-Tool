from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class EpaperColor:
    index: int
    name: str
    rgb: tuple[int, int, int]
    lab: tuple[float, float, float]
    linear_rgb: tuple[float, float, float]


DEFAULT_PALETTE_RGB: tuple[tuple[str, int, tuple[int, int, int]], ...] = (
    ("black", 0x0, (0, 0, 0)),
    ("white", 0x1, (255, 255, 255)),
    ("green", 0x2, (0, 255, 0)),
    ("blue", 0x3, (0, 0, 255)),
    ("red", 0x4, (255, 0, 0)),
    ("yellow", 0x5, (255, 255, 0)),
    ("orange", 0x6, (255, 128, 0)),
)


def srgb_channel_to_linear(value: int | float) -> float:
    v = float(value) / 255.0 if value > 1 else float(value)
    if v <= 0.04045:
        return v / 12.92
    return ((v + 0.055) / 1.055) ** 2.4


def linear_channel_to_srgb(value: float) -> int:
    v = max(0.0, min(1.0, value))
    if v <= 0.0031308:
        srgb = 12.92 * v
    else:
        srgb = 1.055 * (v ** (1.0 / 2.4)) - 0.055
    return int(round(max(0.0, min(1.0, srgb)) * 255.0))


def srgb_to_linear(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    return tuple(srgb_channel_to_linear(c) for c in rgb)  # type: ignore[return-value]


def linear_to_srgb(rgb: tuple[float, float, float]) -> tuple[int, int, int]:
    return tuple(linear_channel_to_srgb(c) for c in rgb)  # type: ignore[return-value]


def srgb_to_xyz(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    r, g, b = srgb_to_linear(rgb)
    x = r * 0.4124564 + g * 0.3575761 + b * 0.1804375
    y = r * 0.2126729 + g * 0.7151522 + b * 0.0721750
    z = r * 0.0193339 + g * 0.1191920 + b * 0.9503041
    return x, y, z


def xyz_to_lab(xyz: tuple[float, float, float]) -> tuple[float, float, float]:
    xr = xyz[0] / 0.95047
    yr = xyz[1] / 1.00000
    zr = xyz[2] / 1.08883

    def f(t: float) -> float:
        if t > 0.008856:
            return t ** (1.0 / 3.0)
        return 7.787 * t + 16.0 / 116.0

    fx, fy, fz = f(xr), f(yr), f(zr)
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def srgb_to_lab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    return xyz_to_lab(srgb_to_xyz(rgb))


def delta_e(lab_a: tuple[float, float, float], lab_b: tuple[float, float, float]) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(lab_a, lab_b)))


class EpaperPalette:
    def __init__(self, entries: Iterable[tuple[str, int, tuple[int, int, int]]] = DEFAULT_PALETTE_RGB):
        colors = [
            EpaperColor(index=i, name=name, rgb=rgb, lab=srgb_to_lab(rgb), linear_rgb=srgb_to_linear(rgb))
            for name, i, rgb in entries
        ]
        self.colors = tuple(sorted(colors, key=lambda c: c.index))
        self.by_index = {c.index: c for c in self.colors}
        self.by_name = {c.name: c for c in self.colors}

    def nearest(self, rgb: tuple[int, int, int]) -> EpaperColor:
        lab = srgb_to_lab(rgb)
        return min(self.colors, key=lambda color: delta_e(lab, color.lab))

    def nearest_from_linear(self, linear_rgb: tuple[float, float, float]) -> EpaperColor:
        return self.nearest(linear_to_srgb(linear_rgb))

    def color_for_name(self, name: str) -> EpaperColor:
        try:
            return self.by_name[name.lower()]
        except KeyError as exc:
            raise ValueError(f"unknown color {name!r}; expected one of {', '.join(self.by_name)}") from exc

    def pillow_palette(self) -> list[int]:
        values: list[int] = []
        for index in range(256):
            color = self.by_index.get(index)
            values.extend(color.rgb if color else (0, 0, 0))
        return values


def load_palette(path: str | Path | None) -> EpaperPalette:
    if path is None:
        return EpaperPalette()
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    entries: list[tuple[str, int, tuple[int, int, int]]] = []
    for item in payload["colors"]:
        rgb = item["rgb"]
        if isinstance(rgb, str):
            rgb = rgb.lstrip("#")
            value = tuple(int(rgb[i : i + 2], 16) for i in (0, 2, 4))
        else:
            value = tuple(int(c) for c in rgb)
        entries.append((str(item["name"]), int(item["index"]), value))  # type: ignore[arg-type]
    return EpaperPalette(entries)

