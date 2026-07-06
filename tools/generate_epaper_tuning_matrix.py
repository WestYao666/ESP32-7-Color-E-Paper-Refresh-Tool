from __future__ import annotations

import argparse
import csv
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageEnhance, ImageOps

ROOT = Path(__file__).resolve().parents[1]
CLI_DIR = ROOT / "cli"
if str(CLI_DIR) not in sys.path:
    sys.path.insert(0, str(CLI_DIR))

from epaperctl.constants import HEIGHT, WIDTH  # noqa: E402
from epaperctl.palette import EpaperPalette, delta_e, linear_to_srgb, srgb_to_lab, srgb_to_linear  # noqa: E402


@dataclass(frozen=True)
class Variant:
    fit: str
    dither: str
    brightness: float
    contrast: float
    saturation: float
    gamma: float

    @property
    def key(self) -> str:
        return (
            f"{self.fit}.{self.dither}."
            f"b{self.brightness:.2f}.c{self.contrast:.2f}."
            f"s{self.saturation:.2f}.g{self.gamma:.2f}"
        ).replace(".", "p")


@dataclass(frozen=True)
class Score:
    variant: Variant
    bmp: Path
    preview: Path
    mae_rgb: float
    rmse_rgb: float
    mean_delta_e: float
    score: float
    colors_used: int
    white_pct: float
    black_pct: float
    file_size: int


DITHER_KERNELS: dict[str, tuple[tuple[int, int, float], ...]] = {
    "floyd": ((1, 0, 7 / 16), (-1, 1, 3 / 16), (0, 1, 5 / 16), (1, 1, 1 / 16)),
    "false-floyd": ((1, 0, 3 / 8), (0, 1, 3 / 8), (1, 1, 2 / 8)),
    "jarvis": (
        (1, 0, 7 / 48),
        (2, 0, 5 / 48),
        (-2, 1, 3 / 48),
        (-1, 1, 5 / 48),
        (0, 1, 7 / 48),
        (1, 1, 5 / 48),
        (2, 1, 3 / 48),
        (-2, 2, 1 / 48),
        (-1, 2, 3 / 48),
        (0, 2, 5 / 48),
        (1, 2, 3 / 48),
        (2, 2, 1 / 48),
    ),
    "stucki": (
        (1, 0, 8 / 42),
        (2, 0, 4 / 42),
        (-2, 1, 2 / 42),
        (-1, 1, 4 / 42),
        (0, 1, 8 / 42),
        (1, 1, 4 / 42),
        (2, 1, 2 / 42),
        (-2, 2, 1 / 42),
        (-1, 2, 2 / 42),
        (0, 2, 4 / 42),
        (1, 2, 2 / 42),
        (2, 2, 1 / 42),
    ),
    "burkes": (
        (1, 0, 8 / 32),
        (2, 0, 4 / 32),
        (-2, 1, 2 / 32),
        (-1, 1, 4 / 32),
        (0, 1, 8 / 32),
        (1, 1, 4 / 32),
        (2, 1, 2 / 32),
    ),
    "sierra": (
        (1, 0, 5 / 32),
        (2, 0, 3 / 32),
        (-2, 1, 2 / 32),
        (-1, 1, 4 / 32),
        (0, 1, 5 / 32),
        (1, 1, 4 / 32),
        (2, 1, 2 / 32),
        (-1, 2, 2 / 32),
        (0, 2, 3 / 32),
        (1, 2, 2 / 32),
    ),
    "sierra2": (
        (1, 0, 4 / 16),
        (2, 0, 3 / 16),
        (-2, 1, 1 / 16),
        (-1, 1, 2 / 16),
        (0, 1, 3 / 16),
        (1, 1, 2 / 16),
        (2, 1, 1 / 16),
    ),
    "sierra-lite": ((1, 0, 2 / 4), (-1, 1, 1 / 4), (0, 1, 1 / 4)),
    "atkinson": ((1, 0, 1 / 8), (2, 0, 1 / 8), (-1, 1, 1 / 8), (0, 1, 1 / 8), (1, 1, 1 / 8), (0, 2, 1 / 8)),
}

ORDERED_MATRICES: dict[str, tuple[tuple[int, ...], ...]] = {
    "ordered2": ((0, 2), (3, 1)),
    "ordered4": ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5)),
    "ordered8": (
        (0, 32, 8, 40, 2, 34, 10, 42),
        (48, 16, 56, 24, 50, 18, 58, 26),
        (12, 44, 4, 36, 14, 46, 6, 38),
        (60, 28, 52, 20, 62, 30, 54, 22),
        (3, 35, 11, 43, 1, 33, 9, 41),
        (51, 19, 59, 27, 49, 17, 57, 25),
        (15, 47, 7, 39, 13, 45, 5, 37),
        (63, 31, 55, 23, 61, 29, 53, 21),
    ),
}


def normalize_image(image: Image.Image, variant: Variant, adjust: bool) -> Image.Image:
    img = ImageOps.exif_transpose(image).convert("RGB")
    if adjust:
        if variant.brightness != 1.0:
            img = ImageEnhance.Brightness(img).enhance(variant.brightness)
        if variant.contrast != 1.0:
            img = ImageEnhance.Contrast(img).enhance(variant.contrast)
        if variant.saturation != 1.0:
            img = ImageEnhance.Color(img).enhance(variant.saturation)
        if variant.gamma != 1.0:
            lut = [max(0, min(255, int(round(((i / 255.0) ** (1.0 / variant.gamma)) * 255.0)))) for i in range(256)]
            img = img.point(lut * 3)
    if variant.fit == "cover":
        return ImageOps.fit(img, (WIDTH, HEIGHT), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    if variant.fit == "contain":
        scaled = ImageOps.contain(img, (WIDTH, HEIGHT), method=Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (WIDTH, HEIGHT), (255, 255, 255))
        canvas.paste(scaled, ((WIDTH - scaled.width) // 2, (HEIGHT - scaled.height) // 2))
        return canvas
    if variant.fit == "stretch":
        return img.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    raise ValueError(f"unknown fit: {variant.fit}")


class PaletteLookup:
    def __init__(self, palette: EpaperPalette, bits: int = 6):
        self.palette = palette
        self.bits = bits
        self.shift = 8 - bits
        size = 1 << bits
        self.rgb: list[tuple[int, int, int]] = [(0, 0, 0)] * (size * size * size)
        self.index: list[int] = [0] * (size * size * size)
        for r in range(size):
            rr = min(255, (r << self.shift) + (1 << max(0, self.shift - 1)))
            for g in range(size):
                gg = min(255, (g << self.shift) + (1 << max(0, self.shift - 1)))
                for b in range(size):
                    bb = min(255, (b << self.shift) + (1 << max(0, self.shift - 1)))
                    color = palette.nearest((rr, gg, bb))
                    key = self._key(rr, gg, bb)
                    self.rgb[key] = color.rgb
                    self.index[key] = color.index

    def _key(self, r: int, g: int, b: int) -> int:
        mask = (1 << self.bits) - 1
        return ((r >> self.shift) & mask) << (self.bits * 2) | ((g >> self.shift) & mask) << self.bits | ((b >> self.shift) & mask)

    def nearest_rgb(self, rgb: tuple[int, int, int]) -> tuple[int, int, int]:
        return self.rgb[self._key(rgb[0], rgb[1], rgb[2])]


def quantize(image: Image.Image, lookup: PaletteLookup, dither: str) -> Image.Image:
    if dither == "nearest":
        return quantize_nearest(image, lookup)
    if dither in DITHER_KERNELS:
        return quantize_error_diffusion(image, lookup, DITHER_KERNELS[dither], serpentine=False)
    if dither.endswith("-serpentine") and dither.removesuffix("-serpentine") in DITHER_KERNELS:
        return quantize_error_diffusion(image, lookup, DITHER_KERNELS[dither.removesuffix("-serpentine")], serpentine=True)
    if dither in ORDERED_MATRICES:
        return quantize_ordered(image, lookup, ORDERED_MATRICES[dither], strength=0.10)
    if dither.endswith("-soft") and dither.removesuffix("-soft") in ORDERED_MATRICES:
        return quantize_ordered(image, lookup, ORDERED_MATRICES[dither.removesuffix("-soft")], strength=0.06)
    if dither.endswith("-strong") and dither.removesuffix("-strong") in ORDERED_MATRICES:
        return quantize_ordered(image, lookup, ORDERED_MATRICES[dither.removesuffix("-strong")], strength=0.15)
    raise ValueError(f"unknown dither: {dither}")


def quantize_nearest(image: Image.Image, lookup: PaletteLookup) -> Image.Image:
    src = image.convert("RGB").load()
    out = Image.new("RGB", (WIDTH, HEIGHT))
    dst = out.load()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            dst[x, y] = lookup.nearest_rgb(src[x, y])
    return out


def quantize_error_diffusion(
    image: Image.Image,
    lookup: PaletteLookup,
    kernel: tuple[tuple[int, int, float], ...],
    serpentine: bool,
) -> Image.Image:
    rgb = image.convert("RGB")
    src = rgb.load()
    work = [[list(srgb_to_linear(src[x, y])) for x in range(WIDTH)] for y in range(HEIGHT)]
    out = Image.new("RGB", (WIDTH, HEIGHT))
    dst = out.load()
    for y in range(HEIGHT):
        reverse = serpentine and y % 2 == 1
        xs = range(WIDTH - 1, -1, -1) if reverse else range(WIDTH)
        direction = -1 if reverse else 1
        for x in xs:
            current = tuple(max(0.0, min(1.0, c)) for c in work[y][x])
            new_rgb = lookup.nearest_rgb(linear_to_srgb(current))
            dst[x, y] = new_rgb
            new_linear = srgb_to_linear(new_rgb)
            err = [current[i] - new_linear[i] for i in range(3)]
            for dx, dy, weight in kernel:
                nx, ny = x + dx * direction, y + dy
                if 0 <= nx < WIDTH and 0 <= ny < HEIGHT:
                    for channel in range(3):
                        work[ny][nx][channel] += err[channel] * weight
    return out


def quantize_ordered(
    image: Image.Image,
    lookup: PaletteLookup,
    matrix: tuple[tuple[int, ...], ...],
    strength: float,
) -> Image.Image:
    src = image.convert("RGB").load()
    out = Image.new("RGB", (WIDTH, HEIGHT))
    dst = out.load()
    n = len(matrix)
    denom = n * n
    for y in range(HEIGHT):
        for x in range(WIDTH):
            threshold = ((matrix[y % n][x % n] + 0.5) / denom - 0.5) * strength
            linear = tuple(max(0.0, min(1.0, c + threshold)) for c in srgb_to_linear(src[x, y]))
            dst[x, y] = lookup.nearest_rgb(linear_to_srgb(linear))
    return out


def image_stats(reference: Image.Image, converted: Image.Image) -> tuple[float, float, float, int, float, float]:
    ref = reference.convert("RGB").load()
    out = converted.convert("RGB").load()
    abs_sum = 0.0
    sq_sum = 0.0
    de_sum = 0.0
    samples = 0
    colors: set[tuple[int, int, int]] = set()
    white = 0
    black = 0
    total = WIDTH * HEIGHT
    for y in range(HEIGHT):
        for x in range(WIDTH):
            a = ref[x, y]
            b = out[x, y]
            colors.add(b)
            if b == (255, 255, 255):
                white += 1
            elif b == (0, 0, 0):
                black += 1
            for i in range(3):
                diff = a[i] - b[i]
                abs_sum += abs(diff)
                sq_sum += diff * diff
            if x % 4 == 0 and y % 4 == 0:
                de_sum += delta_e(srgb_to_lab(a), srgb_to_lab(b))
                samples += 1
    mae = abs_sum / (total * 3)
    rmse = math.sqrt(sq_sum / (total * 3))
    mean_de = de_sum / samples
    return mae, rmse, mean_de, len(colors), white * 100.0 / total, black * 100.0 / total


def save_preview(reference: Image.Image, adjusted: Image.Image, converted: Image.Image, path: Path) -> None:
    preview = Image.new("RGB", (WIDTH * 3, HEIGHT), (255, 255, 255))
    preview.paste(reference.convert("RGB"), (0, 0))
    preview.paste(adjusted.convert("RGB"), (WIDTH, 0))
    preview.paste(converted.convert("RGB"), (WIDTH * 2, 0))
    preview.save(path)


def variants_for_profile(
    profile: str,
    brightness_values: list[float] | None = None,
    contrast_values: list[float] | None = None,
    saturation_values: list[float] | None = None,
    gamma_values: list[float] | None = None,
) -> list[Variant]:
    if profile == "focused":
        fits = ["contain", "cover"]
        dithers = [
            "nearest",
            "floyd",
            "floyd-serpentine",
            "false-floyd",
            "jarvis",
            "stucki",
            "burkes",
            "sierra",
            "sierra-serpentine",
            "sierra2",
            "sierra-lite",
            "atkinson",
            "ordered2",
            "ordered4",
            "ordered4-soft",
            "ordered4-strong",
            "ordered8",
            "ordered8-soft",
        ]
        presets = [
            (1.00, 1.00, 1.00, 1.00),
            (1.00, 1.08, 1.10, 1.00),
            (1.02, 1.12, 1.18, 1.00),
            (0.98, 1.15, 1.25, 0.95),
            (1.05, 1.05, 1.30, 1.05),
        ]
    elif profile == "wide":
        fits = ["contain", "cover", "stretch"]
        dithers = [
            "nearest",
            "floyd",
            "floyd-serpentine",
            "false-floyd",
            "jarvis",
            "jarvis-serpentine",
            "stucki",
            "stucki-serpentine",
            "burkes",
            "burkes-serpentine",
            "sierra",
            "sierra-serpentine",
            "sierra2",
            "sierra2-serpentine",
            "sierra-lite",
            "sierra-lite-serpentine",
            "atkinson",
            "atkinson-serpentine",
            "ordered2",
            "ordered2-soft",
            "ordered4",
            "ordered4-soft",
            "ordered4-strong",
            "ordered8",
            "ordered8-soft",
            "ordered8-strong",
        ]
        presets = [
            (1.00, 1.00, 1.00, 1.00),
            (0.95, 1.00, 1.10, 0.95),
            (1.00, 1.08, 1.10, 1.00),
            (1.00, 1.12, 1.20, 0.95),
            (1.02, 1.12, 1.18, 1.00),
            (1.03, 1.18, 1.25, 1.00),
            (1.05, 1.05, 1.30, 1.05),
            (0.98, 1.20, 1.35, 0.90),
        ]
    else:
        raise ValueError("profile must be focused or wide")
    if brightness_values is not None or contrast_values is not None or saturation_values is not None or gamma_values is not None:
        brightness_values = brightness_values or [1.0]
        contrast_values = contrast_values or [1.0]
        saturation_values = saturation_values or [1.0]
        gamma_values = gamma_values or [1.0]
        presets = [(b, c, s, g) for b in brightness_values for c in contrast_values for s in saturation_values for g in gamma_values]
    return [Variant(fit, dither, b, c, s, g) for fit in fits for dither in dithers for b, c, s, g in presets]


def write_reports(scores: list[Score], out_dir: Path) -> None:
    csv_path = out_dir / "ranking.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "rank",
                "score",
                "mean_delta_e",
                "mae_rgb",
                "rmse_rgb",
                "colors_used",
                "white_pct",
                "black_pct",
                "fit",
                "dither",
                "brightness",
                "contrast",
                "saturation",
                "gamma",
                "bmp",
                "preview",
                "file_size",
            ]
        )
        for rank, item in enumerate(scores, 1):
            v = item.variant
            writer.writerow(
                [
                    rank,
                    f"{item.score:.4f}",
                    f"{item.mean_delta_e:.4f}",
                    f"{item.mae_rgb:.4f}",
                    f"{item.rmse_rgb:.4f}",
                    item.colors_used,
                    f"{item.white_pct:.2f}",
                    f"{item.black_pct:.2f}",
                    v.fit,
                    v.dither,
                    v.brightness,
                    v.contrast,
                    v.saturation,
                    v.gamma,
                    str(item.bmp),
                    str(item.preview),
                    item.file_size,
                ]
            )

    md_path = out_dir / "ranking.md"
    lines = [
        "# E-paper tuning ranking",
        "",
        "Score is an RGB/Lab proxy against the normalized original. Use preview images and real-panel inspection for the final pick.",
        "",
        "| rank | score | delta_e | mae | fit | dither | b | c | s | g | bmp | preview |",
        "| --- | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for rank, item in enumerate(scores[:30], 1):
        v = item.variant
        lines.append(
            f"| {rank} | {item.score:.2f} | {item.mean_delta_e:.2f} | {item.mae_rgb:.2f} | "
            f"{v.fit} | {v.dither} | {v.brightness:.2f} | {v.contrast:.2f} | {v.saturation:.2f} | {v.gamma:.2f} | "
            f"[bmp]({item.bmp.name}) | [preview]({item.preview.name}) |"
        )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def make_contact_sheet(scores: list[Score], out_dir: Path, count: int = 24) -> None:
    thumbs: list[Image.Image] = []
    for item in scores[:count]:
        img = Image.open(item.preview).convert("RGB")
        img.thumbnail((360, 72), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (360, 72), (255, 255, 255))
        canvas.paste(img, ((360 - img.width) // 2, 0))
        thumbs.append(canvas)
    cols = 2
    rows = math.ceil(len(thumbs) / cols)
    sheet = Image.new("RGB", (cols * 360, rows * 72), (255, 255, 255))
    for i, thumb in enumerate(thumbs):
        sheet.paste(thumb, ((i % cols) * 360, (i // cols) * 72))
    sheet.save(out_dir / "top_contact_sheet.png")


def run(
    input_path: Path,
    out_dir: Path,
    profile: str,
    limit: int | None,
    brightness_values: list[float] | None = None,
    contrast_values: list[float] | None = None,
    saturation_values: list[float] | None = None,
    gamma_values: list[float] | None = None,
) -> list[Score]:
    source = Image.open(input_path)
    palette = EpaperPalette()
    lookup = PaletteLookup(palette)
    variants = variants_for_profile(profile, brightness_values, contrast_values, saturation_values, gamma_values)
    if limit is not None:
        variants = variants[:limit]

    out_dir.mkdir(parents=True, exist_ok=True)
    scores: list[Score] = []
    total = len(variants)
    for index, variant in enumerate(variants, 1):
        print(f"[{index}/{total}] {variant.key}", flush=True)
        reference = normalize_image(source, variant, adjust=False)
        adjusted = normalize_image(source, variant, adjust=True)
        converted = quantize(adjusted, lookup, variant.dither)
        base = f"{input_path.stem}.{variant.key}"
        bmp_path = out_dir / f"{base}.bmp"
        preview_path = out_dir / f"{base}.preview.png"
        converted.save(bmp_path)
        save_preview(reference, adjusted, converted, preview_path)
        mae, rmse, mean_de, colors_used, white_pct, black_pct = image_stats(reference, converted)
        score = mean_de + mae * 0.08 + rmse * 0.03
        scores.append(
            Score(
                variant=variant,
                bmp=bmp_path,
                preview=preview_path,
                mae_rgb=mae,
                rmse_rgb=rmse,
                mean_delta_e=mean_de,
                score=score,
                colors_used=colors_used,
                white_pct=white_pct,
                black_pct=black_pct,
                file_size=bmp_path.stat().st_size,
            )
        )
    scores.sort(key=lambda s: s.score)
    write_reports(scores, out_dir)
    make_contact_sheet(scores, out_dir)
    return scores


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate many 7-color e-paper BMP tuning variants.")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "out" / "tuning")
    parser.add_argument("--profile", choices=["focused", "wide"], default="focused")
    parser.add_argument("--limit", type=int, help="Stop after N generated variants, useful for smoke tests.")
    parser.add_argument("--brightness-list", help="Comma-separated brightness values.")
    parser.add_argument("--contrast-list", help="Comma-separated contrast values.")
    parser.add_argument("--saturation-list", help="Comma-separated saturation values.")
    parser.add_argument("--gamma-list", help="Comma-separated gamma values.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    scores = run(
        args.input,
        args.output_dir,
        args.profile,
        args.limit,
        _parse_optional_float_list(args.brightness_list),
        _parse_optional_float_list(args.contrast_list),
        _parse_optional_float_list(args.saturation_list),
        _parse_optional_float_list(args.gamma_list),
    )
    print(f"generated={len(scores)}")
    print(f"output_dir={args.output_dir}")
    for rank, item in enumerate(scores[:10], 1):
        v = item.variant
        print(
            f"top{rank}: score={item.score:.2f} delta_e={item.mean_delta_e:.2f} "
            f"mae={item.mae_rgb:.2f} fit={v.fit} dither={v.dither} "
            f"b={v.brightness:.2f} c={v.contrast:.2f} s={v.saturation:.2f} g={v.gamma:.2f} "
            f"bmp={item.bmp.name}"
        )
    return 0


def _parse_optional_float_list(text: str | None) -> list[float] | None:
    if text is None:
        return None
    values = [float(item.strip()) for item in text.replace("\n", ",").split(",") if item.strip()]
    if not values:
        raise ValueError("value list cannot be empty")
    return values


if __name__ == "__main__":
    raise SystemExit(main())
