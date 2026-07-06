from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image

from epaperctl.constants import FRAME_BYTES, HEIGHT, WIDTH
from epaperctl.frame import image_to_packed_frame
from epaperctl.image_convert import convert_image, save_preview
from epaperctl.network import discover, post_display, post_simple, status, wait_until_done
from epaperctl.palette import load_palette

from .models import CandidateItem, ConversionArtifact, DeviceInfo, ImageOptions


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def is_strict_converted_bmp(path: Path) -> bool:
    if path.suffix.lower() != ".bmp":
        return False
    with Image.open(path) as image:
        return image.size == (WIDTH, HEIGHT)


def frame_from_converted_bmp(path: Path, palette_path: str | None = None) -> bytes:
    with Image.open(path) as image:
        if image.size != (WIDTH, HEIGHT):
            raise ValueError(f"BMP must be {WIDTH}x{HEIGHT}, got {image.size[0]}x{image.size[1]}")
        frame = image_to_packed_frame(image, load_palette(palette_path))
    if len(frame) != FRAME_BYTES:
        raise RuntimeError(f"internal frame size error: {len(frame)}")
    return frame


def convert_source_image(
    source_path: Path,
    options: ImageOptions,
    output_root: Path | None = None,
    persist: bool = True,
) -> ConversionArtifact:
    palette = load_palette(options.palette)
    with Image.open(source_path) as image:
        result = convert_image(
            image,
            palette=palette,
            fit=options.fit,
            dither=options.dither,
            rotate=options.rotate,
            brightness=options.brightness,
            contrast=options.contrast,
            saturation=options.saturation,
            gamma=options.gamma,
        )
    if len(result.frame) != FRAME_BYTES:
        raise RuntimeError(f"internal frame size error: {len(result.frame)}")

    bmp_path: Path | None = None
    preview_path: Path | None = None
    metadata_path: Path | None = None
    if persist:
        directory = artifact_directory(source_path, output_root)
        directory.mkdir(parents=True, exist_ok=True)
        bmp_path = directory / "converted.bmp"
        preview_path = directory / "preview.png"
        metadata_path = directory / "metadata.json"
        result.converted.save(bmp_path)
        save_preview(result.resized, result.converted, preview_path)
        write_metadata(
            metadata_path,
            {
                "source_path": str(source_path),
                "input_mode": "image",
                "options": options.to_dict(),
                "generated_at": datetime.now().isoformat(),
                "converted_bmp": str(bmp_path),
                "preview_png": str(preview_path),
                "frame_sha256": hashlib.sha256(result.frame).hexdigest(),
            },
        )

    return ConversionArtifact(
        source_path=source_path,
        input_mode="image",
        converted_bmp=bmp_path,
        preview_png=preview_path,
        metadata_json=metadata_path,
        frame=result.frame,
        options=options,
    )


def artifact_directory(source_path: Path, output_root: Path | None = None) -> Path:
    root = output_root or Path("out") / "gui"
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return root / source_path.stem / timestamp


def write_metadata(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def update_send_metadata(path: Path | None, device: DeviceInfo, final_status: dict[str, Any]) -> None:
    if path is None or not path.exists():
        return
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["target_device"] = {
        "host": device.host,
        "port": device.port,
        "device_id": device.device_id,
        "device_name": device.device_name,
    }
    payload["send_result"] = final_status
    payload["sent_at"] = datetime.now().isoformat()
    write_metadata(path, payload)


def discover_devices(timeout: float = 2.0) -> list[DeviceInfo]:
    return [DeviceInfo.from_payload(payload) for payload in discover(timeout)]


def status_for_device(device: DeviceInfo) -> dict[str, Any]:
    return status(device.host, device.port)


def send_frame_to_device(
    frame: bytes,
    device: DeviceInfo,
    token: str,
    wait_timeout: float = 240.0,
) -> dict[str, Any]:
    code, payload = post_display(device.host, frame, token, device.port)
    if code != 202:
        payload = dict(payload)
        payload["http_status"] = code
        return payload
    final = wait_until_done(device.host, port=device.port, timeout=wait_timeout)
    final["http_status"] = code
    return final


def clear_device(device: DeviceInfo, token: str, color: str = "white") -> tuple[int, dict[str, Any]]:
    return post_simple(device.host, "/api/v1/clear", token, color.encode("ascii"), device.port)


def test_pattern(device: DeviceInfo, token: str) -> tuple[int, dict[str, Any]]:
    return post_simple(device.host, "/api/v1/test-pattern", token, port=device.port)


def load_candidates(directory: Path) -> list[CandidateItem]:
    selected = directory / "selected.csv"
    if selected.exists():
        return _load_selected_csv(selected)
    paths = sorted(path for path in directory.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS)
    return [
        CandidateItem(index=index + 1, path=path, preview=_matching_preview(path), short_hash=short_file_hash(path))
        for index, path in enumerate(paths)
    ]


def parse_float_list(text: str) -> list[float]:
    values: list[float] = []
    for raw in text.replace("\n", ",").split(","):
        item = raw.strip()
        if not item:
            continue
        value = float(item)
        if value <= 0:
            raise ValueError("values must be positive")
        values.append(value)
    if not values:
        raise ValueError("at least one value is required")
    return values


def estimated_tuning_count(algorithm_count: int, brightness: str, contrast: str, saturation: str, gamma: str) -> int:
    return algorithm_count * len(parse_float_list(brightness)) * len(parse_float_list(contrast)) * len(parse_float_list(saturation)) * len(parse_float_list(gamma))


def generate_tuning_candidates(
    input_path: Path,
    output_dir: Path,
    profile: str,
    brightness: str,
    contrast: str,
    saturation: str,
    gamma: str,
    limit: int | None = None,
) -> Path:
    generator_path = _tuning_generator_path()
    if not generator_path.exists():
        raise RuntimeError(f"tuning generator not found: {generator_path}")
    spec = importlib.util.spec_from_file_location("generate_epaper_tuning_matrix", generator_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("failed to load tuning generator")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    scores = module.run(
        input_path,
        output_dir,
        profile,
        limit,
        parse_float_list(brightness),
        parse_float_list(contrast),
        parse_float_list(saturation),
        parse_float_list(gamma),
    )
    selected_dir = output_dir / "selected"
    selected_dir.mkdir(parents=True, exist_ok=True)
    with (selected_dir / "selected.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["rank", "score", "fit", "dither", "brightness", "contrast", "saturation", "gamma", "bmp", "preview"])
        for rank, score in enumerate(scores[:24], 1):
            v = score.variant
            writer.writerow([rank, f"{score.score:.4f}", v.fit, v.dither, v.brightness, v.contrast, v.saturation, v.gamma, str(score.bmp), str(score.preview)])
    return selected_dir


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    for parent in path.parents:
        if (parent / "tools" / "generate_epaper_tuning_matrix.py").exists():
            return parent
    return path.parents[3]


def _tuning_generator_path() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "tools" / "generate_epaper_tuning_matrix.py"
        if bundled.exists():
            return bundled
    return _repo_root() / "tools" / "generate_epaper_tuning_matrix.py"


def short_file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12].upper()


def _load_selected_csv(path: Path) -> list[CandidateItem]:
    directory = path.parent
    items: list[CandidateItem] = []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row_index, row in enumerate(csv.DictReader(handle), 1):
            bmp = _resolve_candidate_path(directory, row["bmp"])
            preview = _resolve_candidate_path(directory, row["preview"]) if row.get("preview") else _matching_preview(bmp)
            rank = int(row["rank"]) if row.get("rank") else None
            items.append(
                CandidateItem(
                    index=row_index,
                    path=bmp,
                    preview=preview if preview and preview.exists() else None,
                    rank=rank,
                    score=row.get("score", ""),
                    fit=row.get("fit", ""),
                    dither=row.get("dither", ""),
                    brightness=row.get("brightness", ""),
                    contrast=row.get("contrast", ""),
                    saturation=row.get("saturation", ""),
                    gamma=row.get("gamma", ""),
                    short_hash=short_file_hash(bmp),
                )
            )
    return sorted(items, key=lambda item: (item.rank if item.rank is not None else 999999, item.index))


def _resolve_candidate_path(base_dir: Path, value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    root_candidate = Path.cwd() / path
    if root_candidate.exists():
        return root_candidate
    selected_candidate = base_dir / path.name
    if selected_candidate.exists():
        return selected_candidate
    return root_candidate


def _matching_preview(path: Path) -> Path | None:
    candidate = path.with_suffix(".preview.png")
    return candidate if candidate.exists() else None
