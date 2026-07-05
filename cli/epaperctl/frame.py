from __future__ import annotations

from PIL import Image

from .constants import FRAME_BYTES, HEIGHT, WIDTH
from .palette import EpaperPalette


def image_to_indices(image: Image.Image, palette: EpaperPalette | None = None) -> list[int]:
    palette = palette or EpaperPalette()
    if image.size != (WIDTH, HEIGHT):
        raise ValueError(f"image size must be {WIDTH}x{HEIGHT}, got {image.size[0]}x{image.size[1]}")
    rgb = image.convert("RGB")
    pixels = rgb.load()
    indices: list[int] = []
    for y in range(HEIGHT):
        for x in range(WIDTH):
            indices.append(palette.nearest(pixels[x, y]).index)
    return indices


def pack_indices(indices: list[int] | tuple[int, ...]) -> bytes:
    if len(indices) != WIDTH * HEIGHT:
        raise ValueError(f"expected {WIDTH * HEIGHT} pixels, got {len(indices)}")
    out = bytearray(FRAME_BYTES)
    for i in range(0, len(indices), 2):
        left = int(indices[i])
        right = int(indices[i + 1])
        if not (0 <= left <= 0x7 and 0 <= right <= 0x7):
            raise ValueError("color indices must be 0..7")
        out[i // 2] = (left << 4) | right
    return bytes(out)


def image_to_packed_frame(image: Image.Image, palette: EpaperPalette | None = None) -> bytes:
    return pack_indices(image_to_indices(image, palette))

