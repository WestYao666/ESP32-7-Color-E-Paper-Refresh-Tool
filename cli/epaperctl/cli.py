from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from PIL import Image

from .config import load_config, resolve_token, save_config
from .constants import FRAME_BYTES
from .image_convert import convert_image, default_output_paths, save_preview
from .network import discover, format_devices, post_display, post_simple, select_device, status, wait_until_done
from .palette import load_palette


def add_image_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--fit", choices=["cover", "contain", "stretch"], default="cover")
    parser.add_argument("--dither", choices=["none", "floyd", "ordered", "atkinson", "sierra"], default="floyd")
    parser.add_argument("--rotate", choices=["auto", "0", "90", "180", "270"], default="auto")
    parser.add_argument("--brightness", type=float, default=1.0)
    parser.add_argument("--contrast", type=float, default=1.0)
    parser.add_argument("--saturation", type=float, default=1.0)
    parser.add_argument("--gamma", type=float, default=1.0)
    parser.add_argument("--palette", help="JSON palette override")


def convert_command(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    palette = load_palette(args.palette)
    result = convert_image(
        Image.open(input_path),
        palette=palette,
        fit=args.fit,
        dither=args.dither,
        rotate=args.rotate,
        brightness=args.brightness,
        contrast=args.contrast,
        saturation=args.saturation,
        gamma=args.gamma,
    )
    output_dir = Path(args.output_dir) if args.output_dir else None
    bmp_path = Path(args.out) if args.out else default_output_paths(input_path, output_dir, args.fit, args.dither, args.unique)[0]
    preview_path = Path(args.preview) if args.preview else default_output_paths(input_path, output_dir, args.fit, args.dither, args.unique)[1]
    bmp_path.parent.mkdir(parents=True, exist_ok=True)
    result.converted.save(bmp_path)
    if not args.no_preview:
        save_preview(result.resized, result.converted, preview_path)
    if args.frame:
        frame_path = Path(args.frame)
        frame_path.parent.mkdir(parents=True, exist_ok=True)
        frame_path.write_bytes(result.frame)
    print(f"bmp={bmp_path}")
    if not args.no_preview:
        print(f"preview={preview_path}")
    print(f"frame_bytes={len(result.frame)}")
    return 0


def send_command(args: argparse.Namespace) -> int:
    token = resolve_token(args.token)
    if not token:
        raise RuntimeError("missing token; pass --token, set EPAPER_AUTH_TOKEN, or store token in config")
    input_path = Path(args.input)
    palette = load_palette(args.palette)
    result = convert_image(
        Image.open(input_path),
        palette=palette,
        fit=args.fit,
        dither=args.dither,
        rotate=args.rotate,
        brightness=args.brightness,
        contrast=args.contrast,
        saturation=args.saturation,
        gamma=args.gamma,
    )
    if len(result.frame) != FRAME_BYTES:
        raise RuntimeError(f"internal frame size error: {len(result.frame)}")
    if not args.no_save_preview:
        output_dir = Path(args.output_dir) if args.output_dir else None
        bmp_path, preview_path = default_output_paths(input_path, output_dir, args.fit, args.dither, args.unique)
        bmp_path.parent.mkdir(parents=True, exist_ok=True)
        result.converted.save(bmp_path)
        save_preview(result.resized, result.converted, preview_path)
        print(f"bmp={bmp_path}")
        print(f"preview={preview_path}")
    device = select_device(args.host, args.device, args.timeout)
    host = device["host"]
    port = int(device.get("http", 47374))
    code, payload = post_display(host, result.frame, token, port)
    print(json.dumps(payload, ensure_ascii=False))
    if code != 202:
        return 1
    final = wait_until_done(host, port=port, timeout=args.wait_timeout)
    return 0 if final.get("state") in {"done", "idle"} else 1


def discover_command(args: argparse.Namespace) -> int:
    devices = discover(args.timeout)
    if args.json:
        print(json.dumps(devices, indent=2, ensure_ascii=False))
    else:
        print(format_devices(devices))
    return 0


def status_command(args: argparse.Namespace) -> int:
    device = select_device(args.host, args.device, args.timeout)
    payload = status(device["host"], int(device.get("http", 47374)))
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def clear_command(args: argparse.Namespace) -> int:
    token = resolve_token(args.token)
    if not token:
        raise RuntimeError("missing token")
    device = select_device(args.host, args.device, args.timeout)
    code, payload = post_simple(device["host"], "/api/v1/clear", token, args.color.encode("ascii"), int(device.get("http", 47374)))
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if code in {200, 202} else 1


def test_pattern_command(args: argparse.Namespace) -> int:
    token = resolve_token(args.token)
    if not token:
        raise RuntimeError("missing token")
    device = select_device(args.host, args.device, args.timeout)
    code, payload = post_simple(device["host"], "/api/v1/test-pattern", token, port=int(device.get("http", 47374)))
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if code in {200, 202} else 1


def config_command(args: argparse.Namespace) -> int:
    config = load_config()
    if args.config_action == "set-default":
        config["default_device"] = args.device
        if args.token:
            config["token"] = args.token
        save_config(config)
        print(f"default_device={args.device}")
    elif args.config_action == "clear":
        config.pop("default_device", None)
        save_config(config)
        print("default_device cleared")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="epaperctl")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("convert")
    p.add_argument("input")
    p.add_argument("--out")
    p.add_argument("--preview")
    p.add_argument("--frame")
    p.add_argument("--output-dir")
    p.add_argument("--unique", action="store_true")
    p.add_argument("--no-preview", action="store_true")
    add_image_options(p)
    p.set_defaults(func=convert_command)

    p = sub.add_parser("send")
    p.add_argument("input")
    p.add_argument("--host")
    p.add_argument("--device")
    p.add_argument("--token")
    p.add_argument("--timeout", type=float, default=2.0)
    p.add_argument("--wait-timeout", type=float, default=240.0)
    p.add_argument("--output-dir")
    p.add_argument("--unique", action="store_true")
    p.add_argument("--no-save-preview", action="store_true")
    add_image_options(p)
    p.set_defaults(func=send_command)

    p = sub.add_parser("discover")
    p.add_argument("--timeout", type=float, default=2.0)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=discover_command)

    p = sub.add_parser("status")
    p.add_argument("--host")
    p.add_argument("--device")
    p.add_argument("--timeout", type=float, default=2.0)
    p.set_defaults(func=status_command)

    p = sub.add_parser("clear")
    p.add_argument("--host")
    p.add_argument("--device")
    p.add_argument("--token")
    p.add_argument("--timeout", type=float, default=2.0)
    p.add_argument("--color", choices=["white", "black"], default="white")
    p.set_defaults(func=clear_command)

    p = sub.add_parser("test-pattern")
    p.add_argument("--host")
    p.add_argument("--device")
    p.add_argument("--token")
    p.add_argument("--timeout", type=float, default=2.0)
    p.set_defaults(func=test_pattern_command)

    p = sub.add_parser("config")
    config_sub = p.add_subparsers(dest="config_action", required=True)
    p_set = config_sub.add_parser("set-default")
    p_set.add_argument("--device", required=True)
    p_set.add_argument("--token")
    p_set.set_defaults(func=config_command)
    p_clear = config_sub.add_parser("clear")
    p_clear.set_defaults(func=config_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

