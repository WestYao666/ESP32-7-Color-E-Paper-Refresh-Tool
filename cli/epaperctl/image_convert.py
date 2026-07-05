from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import time

from PIL import Image, ImageEnhance, ImageOps

from .constants import HEIGHT, WIDTH
from .frame import pack_indices
from .palette import EpaperPalette, linear_to_srgb, srgb_to_linear


@dataclass
class ConversionResult:
    original: Image.Image
    resized: Image.Image
    converted: Image.Image
    indices: list[int]
    frame: bytes


def normalize_image(
    image: Image.Image,
    fit: str = "cover",
    rotate: str = "auto",
    brightness: float = 1.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    gamma: float = 1.0,
) -> Image.Image:
    img = ImageOps.exif_transpose(image).convert("RGB")
    if rotate == "auto":
        if img.height > img.width:
            img = img.rotate(90, expand=True)
    elif rotate != "0":
        img = img.rotate(-int(rotate), expand=True)

    if brightness != 1.0:
        img = ImageEnhance.Brightness(img).enhance(brightness)
    if contrast != 1.0:
        img = ImageEnhance.Contrast(img).enhance(contrast)
    if saturation != 1.0:
        img = ImageEnhance.Color(img).enhance(saturation)
    if gamma != 1.0:
        lut = [max(0, min(255, int(round(((i / 255.0) ** (1.0 / gamma)) * 255.0)))) for i in range(256)]
        img = img.point(lut * 3)

    if fit == "cover":
        return ImageOps.fit(img, (WIDTH, HEIGHT), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    if fit == "contain":
        return _contain(img)
    if fit == "stretch":
        return img.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    raise ValueError("fit must be cover, contain, or stretch")


def _contain(img: Image.Image) -> Image.Image:
    scaled = ImageOps.contain(img, (WIDTH, HEIGHT), method=Image.Resampling.LANCZOS).convert("RGB")
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (255, 255, 255))
    canvas.paste(scaled, ((WIDTH - scaled.width) // 2, (HEIGHT - scaled.height) // 2))
    return canvas


def quantize_image(image: Image.Image, palette: EpaperPalette, dither: str = "floyd") -> tuple[Image.Image, list[int]]:
    if dither == "none":
        return _quantize_nearest(image, palette)
    if dither == "floyd":
        return _quantize_error_diffusion(image, palette, "floyd")
    if dither == "ordered":
        return _quantize_ordered(image, palette)
    if dither == "atkinson":
        return _quantize_error_diffusion(image, palette, "atkinson")
    if dither == "sierra":
        return _quantize_error_diffusion(image, palette, "sierra")
    raise ValueError("dither must be none, floyd, ordered, atkinson, or sierra")


def _quantize_nearest(image: Image.Image, palette: EpaperPalette) -> tuple[Image.Image, list[int]]:
    rgb = image.convert("RGB")
    src = rgb.load()
    out = Image.new("RGB", (WIDTH, HEIGHT))
    dst = out.load()
    indices: list[int] = []
    for y in range(HEIGHT):
        for x in range(WIDTH):
            color = palette.nearest(src[x, y])
            dst[x, y] = color.rgb
            indices.append(color.index)
    return out, indices


def _quantize_error_diffusion(image: Image.Image, palette: EpaperPalette, mode: str) -> tuple[Image.Image, list[int]]:
    rgb = image.convert("RGB")
    src = rgb.load()
    work = [[list(srgb_to_linear(src[x, y])) for x in range(WIDTH)] for y in range(HEIGHT)]
    out = Image.new("RGB", (WIDTH, HEIGHT))
    dst = out.load()
    indices = [0] * (WIDTH * HEIGHT)

    kernels = {
        "floyd": ((1, 0, 7 / 16), (-1, 1, 3 / 16), (0, 1, 5 / 16), (1, 1, 1 / 16)),
        "atkinson": ((1, 0, 1 / 8), (2, 0, 1 / 8), (-1, 1, 1 / 8), (0, 1, 1 / 8), (1, 1, 1 / 8), (0, 2, 1 / 8)),
        "sierra": ((1, 0, 5 / 32), (2, 0, 3 / 32), (-2, 1, 2 / 32), (-1, 1, 4 / 32), (0, 1, 5 / 32), (1, 1, 4 / 32), (2, 1, 2 / 32), (-1, 2, 2 / 32), (0, 2, 3 / 32), (1, 2, 2 / 32)),
    }[mode]

    for y in range(HEIGHT):
        for x in range(WIDTH):
            current = tuple(max(0.0, min(1.0, c)) for c in work[y][x])
            color = palette.nearest_from_linear(current)  # Lab/Delta E decision.
            indices[y * WIDTH + x] = color.index
            dst[x, y] = color.rgb
            err = [current[i] - color.linear_rgb[i] for i in range(3)]
            for dx, dy, weight in kernels:
                nx, ny = x + dx, y + dy
                if 0 <= nx < WIDTH and 0 <= ny < HEIGHT:
                    for channel in range(3):
                        work[ny][nx][channel] += err[channel] * weight
    return out, indices


def _quantize_ordered(image: Image.Image, palette: EpaperPalette) -> tuple[Image.Image, list[int]]:
    bayer = (
        (0, 8, 2, 10),
        (12, 4, 14, 6),
        (3, 11, 1, 9),
        (15, 7, 13, 5),
    )
    rgb = image.convert("RGB")
    src = rgb.load()
    out = Image.new("RGB", (WIDTH, HEIGHT))
    dst = out.load()
    indices: list[int] = []
    strength = 0.10
    for y in range(HEIGHT):
        for x in range(WIDTH):
            threshold = ((bayer[y % 4][x % 4] + 0.5) / 16.0 - 0.5) * strength
            linear = tuple(max(0.0, min(1.0, c + threshold)) for c in srgb_to_linear(src[x, y]))
            color = palette.nearest(linear_to_srgb(linear))
            dst[x, y] = color.rgb
            indices.append(color.index)
    return out, indices


def convert_image(
    image: Image.Image,
    palette: EpaperPalette | None = None,
    fit: str = "cover",
    dither: str = "floyd",
    rotate: str = "auto",
    brightness: float = 1.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    gamma: float = 1.0,
) -> ConversionResult:
    palette = palette or EpaperPalette()
    resized = normalize_image(image, fit, rotate, brightness, contrast, saturation, gamma)
    converted, indices = quantize_image(resized, palette, dither)
    return ConversionResult(
        original=image.convert("RGB"),
        resized=resized,
        converted=converted,
        indices=indices,
        frame=pack_indices(indices),
    )


def default_output_paths(input_path: Path, output_dir: Path | None, fit: str, dither: str, unique: bool = False) -> tuple[Path, Path]:
    directory = output_dir or input_path.parent
    suffix = f".{int(time.time())}" if unique else ""
    base = f"{input_path.stem}.epaper-{WIDTH}x{HEIGHT}.{fit}.{dither}{suffix}"
    return directory / f"{base}.bmp", directory / f"{base}.preview.png"


def save_preview(resized: Image.Image, converted: Image.Image, path: Path) -> None:
    preview = Image.new("RGB", (WIDTH * 2, HEIGHT), (255, 255, 255))
    preview.paste(resized.convert("RGB"), (0, 0))
    preview.paste(converted.convert("RGB"), (WIDTH, 0))
    path.parent.mkdir(parents=True, exist_ok=True)
    preview.save(path)
