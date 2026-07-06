from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
BOARDS_DIR = REPO_ROOT / "firmware" / "boards"

REQUIRED_TOP_LEVEL = [
    "schema",
    "board_id",
    "board_name",
    "chip",
    "idf_target",
    "display",
    "device_identity",
    "build",
    "console",
    "epaper_bus",
    "pins",
    "signals",
    "timing",
    "chip_capabilities",
    "gpio_rules",
    "wiring",
    "diagnostics",
    "acceptance",
]

SIGNAL_KEYS = ["mosi", "sck", "cs", "dc", "rst", "busy"]
OUTPUT_SIGNALS = ["mosi", "sck", "cs", "dc", "rst"]
INPUT_SIGNALS = ["busy"]


class ManifestError(ValueError):
    pass


def _require_mapping(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key)
    if not isinstance(value, dict):
        raise ManifestError(f"{key} must be an object")
    return value


def _require_list(data: dict[str, Any], key: str) -> list[Any]:
    value = data.get(key)
    if not isinstance(value, list):
        raise ManifestError(f"{key} must be a list")
    return value


def _require_int(data: dict[str, Any], key: str) -> int:
    value = data.get(key)
    if not isinstance(value, int):
        raise ManifestError(f"{key} must be an integer")
    return value


def _require_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise ManifestError(f"{key} must be a non-empty string")
    return value


def _c_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _bool_macro(value: Any) -> str:
    return "1" if value is True else "0"


def _pin_macro(pin: int) -> str:
    return f"GPIO_NUM_{pin}"


def _normalize_board_id(board_id: str) -> str:
    if not re.fullmatch(r"[a-z0-9_]+", board_id):
        raise ManifestError("board_id must contain only lowercase letters, numbers, and underscores")
    return board_id


def find_board_manifest(board: str) -> Path:
    candidates = [
        BOARDS_DIR / f"{board}.json",
        BOARDS_DIR / f"{board}_epaper_7in3f.json",
    ]
    for path in candidates:
        if path.exists():
            return path
    matches = sorted(BOARDS_DIR.glob(f"{board}*.json"))
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ManifestError(f"board name {board!r} matched multiple manifests: {', '.join(str(p) for p in matches)}")
    raise ManifestError(f"board manifest not found for {board!r}")


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"{path}: invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ManifestError("manifest root must be an object")
    return data


def _validate_required_fields(manifest: dict[str, Any]) -> None:
    missing = [key for key in REQUIRED_TOP_LEVEL if key not in manifest]
    if missing:
        raise ManifestError(f"missing top-level fields: {', '.join(missing)}")


def _validate_display(manifest: dict[str, Any]) -> None:
    display = _require_mapping(manifest, "display")
    width = _require_int(display, "width")
    height = _require_int(display, "height")
    frame_bytes = _require_int(display, "frame_bytes")
    if frame_bytes != width * height // 2:
        raise ManifestError("display.frame_bytes must equal width * height / 2")
    if _require_str(display, "logic_voltage") != "3.3V":
        raise ManifestError("display.logic_voltage must be 3.3V")
    if _require_str(display, "frame_format") != "epd7in3f-4bpp-packed-v1":
        raise ManifestError("display.frame_format must be epd7in3f-4bpp-packed-v1")
    if _require_str(display, "id") != "waveshare_7in3f":
        raise ManifestError("only display.id=waveshare_7in3f is supported")


def _validate_pins(manifest: dict[str, Any]) -> None:
    pins = _require_mapping(manifest, "pins")
    capabilities = _require_mapping(manifest, "chip_capabilities")
    rules = _require_mapping(manifest, "gpio_rules")
    console = _require_mapping(manifest, "console")
    signals = _require_mapping(manifest, "signals")

    for key in SIGNAL_KEYS:
        _require_int(pins, key)
    selected = {key: int(pins[key]) for key in SIGNAL_KEYS}
    if len(set(selected.values())) != len(selected):
        raise ManifestError(f"pins must be unique: {selected}")

    gpio_min = _require_int(capabilities, "gpio_min")
    gpio_max = _require_int(capabilities, "gpio_max")
    output_capable = set(int(p) for p in _require_list(capabilities, "output_capable"))
    input_capable = set(int(p) for p in _require_list(capabilities, "input_capable"))
    avoid = set(int(p) for p in _require_list(rules, "avoid"))
    waivers = _require_list(rules, "waivers")
    waived = {(int(item["pin"]), str(item["signal"])) for item in waivers if isinstance(item, dict) and "pin" in item and "signal" in item}

    for signal, pin in selected.items():
        if pin < gpio_min or pin > gpio_max:
            raise ManifestError(f"pins.{signal}=GPIO{pin} is outside chip GPIO range {gpio_min}-{gpio_max}")
        if pin in avoid and (pin, signal) not in waived:
            raise ManifestError(f"pins.{signal}=GPIO{pin} is in gpio_rules.avoid and has no waiver")

    for signal in OUTPUT_SIGNALS:
        if selected[signal] not in output_capable:
            raise ManifestError(f"pins.{signal}=GPIO{selected[signal]} is not output-capable")
    for signal in INPUT_SIGNALS:
        if selected[signal] not in input_capable:
            raise ManifestError(f"pins.{signal}=GPIO{selected[signal]} is not input-capable")

    if signals.get("rst_required") is not True:
        raise ManifestError("signals.rst_required must be true; RST is mandatory")
    if signals.get("busy_idle_level") != 1 or signals.get("busy_active_level") != 0 or signals.get("busy_pull") != "none":
        raise ManifestError("BUSY must use idle=1 active=0 pull=none for waveshare_7in3f")

    required_output = set(str(item) for item in _require_list(rules, "required_output"))
    required_input = set(str(item) for item in _require_list(rules, "required_input"))
    if not set(OUTPUT_SIGNALS).issubset(required_output):
        raise ManifestError("gpio_rules.required_output must include mosi/sck/cs/dc/rst")
    if "busy" not in required_input:
        raise ManifestError("gpio_rules.required_input must include busy")

    reserved = set(int(p) for p in _require_list(console, "reserved_pins"))
    for signal, pin in selected.items():
        if pin in reserved and (pin, signal) not in waived:
            raise ManifestError(f"pins.{signal}=GPIO{pin} conflicts with console.reserved_pins")


def _validate_bus_and_build(manifest: dict[str, Any]) -> None:
    bus = _require_mapping(manifest, "epaper_bus")
    capabilities = _require_mapping(manifest, "chip_capabilities")
    build = _require_mapping(manifest, "build")
    console = _require_mapping(manifest, "console")

    if _require_str(bus, "spi_host") not in set(str(item) for item in _require_list(capabilities, "available_spi_hosts")):
        raise ManifestError("epaper_bus.spi_host must be listed in chip_capabilities.available_spi_hosts")
    if _require_int(bus, "spi_clock_hz") != 500000:
        raise ManifestError("epaper_bus.spi_clock_hz must be 500000 for the first multi-board release")
    if _require_int(bus, "spi_mode") != 0:
        raise ManifestError("epaper_bus.spi_mode must be 0")
    if bus.get("miso") is not None:
        raise ManifestError("epaper_bus.miso must be null; this panel uses write-only SPI")

    if _require_str(build, "flash_size") != "4MB":
        raise ManifestError("build.flash_size must be 4MB for the first multi-board release")
    if _require_str(build, "partition_table") != "partitions.csv":
        raise ManifestError("build.partition_table must be partitions.csv")
    _require_mapping(build, "sdkconfig_defaults")

    _require_str(console, "type")
    _require_str(console, "download")
    _require_str(console, "monitor")
    _require_mapping(console, "sdkconfig_defaults")


def validate_manifest(manifest: dict[str, Any]) -> None:
    _validate_required_fields(manifest)
    _normalize_board_id(_require_str(manifest, "board_id"))
    if _require_int(manifest, "schema") != 1:
        raise ManifestError("schema must be 1")
    _require_str(manifest, "chip")
    _require_str(manifest, "idf_target")
    _validate_display(manifest)
    _validate_pins(manifest)
    _validate_bus_and_build(manifest)


def normalized_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    return manifest


def spi_host_label(spi_host: str) -> str:
    return spi_host.replace("_HOST", "")


def generate_header(manifest: dict[str, Any]) -> str:
    display = manifest["display"]
    identity = manifest["device_identity"]
    build = manifest["build"]
    bus = manifest["epaper_bus"]
    pins = manifest["pins"]
    signals = manifest["signals"]
    timing = manifest["timing"]
    diagnostics = manifest["diagnostics"]
    acceptance = manifest["acceptance"]

    lines = [
        "#pragma once",
        "",
        "#include \"driver/gpio.h\"",
        "#include \"driver/spi_master.h\"",
        "",
        f"#define EPAPER_BOARD_ID {_c_string(manifest['board_id'])}",
        f"#define EPAPER_BOARD_NAME {_c_string(manifest['board_name'])}",
        f"#define EPAPER_CHIP_ID {_c_string(manifest['chip'])}",
        f"#define EPAPER_IDF_TARGET_NAME {_c_string(manifest['idf_target'])}",
        f"#define EPAPER_DEVICE_KIND {_c_string(identity['device_kind'])}",
        f"#define EPAPER_DEVICE_ID_PREFIX {_c_string(identity['device_id_prefix'])}",
        f"#define EPAPER_DEFAULT_DEVICE_NAME {_c_string(identity['default_device_name'])}",
        f"#define EPAPER_DISPLAY_ID {_c_string(display['id'])}",
        f"#define EPAPER_DISPLAY_NAME {_c_string(display['name'])}",
        f"#define EPAPER_DISPLAY_WIDTH {display['width']}",
        f"#define EPAPER_DISPLAY_HEIGHT {display['height']}",
        f"#define EPAPER_DISPLAY_COLORS {display['colors']}",
        f"#define EPAPER_FRAME_FORMAT {_c_string(display['frame_format'])}",
        f"#define EPAPER_FRAME_BYTES {display['frame_bytes']}",
        f"#define EPAPER_FRAME_PATH \"/spiffs/frame.bin\"",
        f"#define EPAPER_PIN_MOSI {_pin_macro(pins['mosi'])}",
        f"#define EPAPER_PIN_SCK {_pin_macro(pins['sck'])}",
        f"#define EPAPER_PIN_CS {_pin_macro(pins['cs'])}",
        f"#define EPAPER_PIN_DC {_pin_macro(pins['dc'])}",
        f"#define EPAPER_PIN_RST {_pin_macro(pins['rst'])}",
        f"#define EPAPER_PIN_BUSY {_pin_macro(pins['busy'])}",
        "#define EPAPER_USE_RST 1",
        f"#define EPAPER_RST_ACTIVE_LEVEL {signals['rst_active_level']}",
        f"#define EPAPER_BUSY_IDLE_LEVEL {signals['busy_idle_level']}",
        f"#define EPAPER_BUSY_ACTIVE_LEVEL {signals['busy_active_level']}",
        f"#define EPAPER_SPI_HOST {bus['spi_host']}",
        f"#define EPAPER_SPI_HOST_NAME {_c_string(spi_host_label(bus['spi_host']))}",
        f"#define EPAPER_SPI_MODE {bus['spi_mode']}",
        f"#define EPAPER_SPI_CLOCK_HZ {bus['spi_clock_hz']}",
        f"#define EPAPER_SPI_MAX_TRANSFER_SZ {bus['max_transfer_sz']}",
        f"#define EPAPER_SPI_CONTROL_BYTEWISE_DEBUG {_bool_macro(bus['control_bytewise_debug'])}",
        f"#define EPAPER_RESET_HIGH_MS {timing['reset_high_ms']}",
        f"#define EPAPER_RESET_LOW_MS {timing['reset_low_ms']}",
        f"#define EPAPER_AFTER_RESET_MS {timing['after_reset_ms']}",
        f"#define EPAPER_INIT_BUSY_TIMEOUT_MS {timing['init_busy_timeout_ms']}",
        f"#define EPAPER_REFRESH_BUSY_TIMEOUT_MS {timing['refresh_busy_timeout_ms']}",
        f"#define EPAPER_REFRESH_BUSY_ACTIVE_TIMEOUT_MS {timing['refresh_busy_active_timeout_ms']}",
        f"#define EPAPER_DIAGNOSTIC_EXPECTED_SPI_LOG {_c_string(diagnostics['expected_spi_log'])}",
        f"#define EPAPER_ACCEPTANCE_KNOWN_GOOD {_bool_macro(acceptance['known_good'])}",
        "",
        "_Static_assert(EPAPER_USE_RST == 1, \"RST is mandatory\");",
        "_Static_assert(EPAPER_FRAME_BYTES == (EPAPER_DISPLAY_WIDTH * EPAPER_DISPLAY_HEIGHT / 2), \"invalid frame byte count\");",
        "",
    ]
    return "\n".join(lines)


def generate_sdkconfig_defaults(manifest: dict[str, Any]) -> str:
    rows: list[tuple[str, Any]] = []
    rows.append(("CONFIG_IDF_TARGET", manifest["idf_target"]))
    for section in ("build", "console"):
        defaults = manifest[section]["sdkconfig_defaults"]
        for key in sorted(defaults):
            rows.append((key, defaults[key]))

    output = ["# Generated from board manifest; do not edit manually."]
    seen: set[str] = set()
    for key, value in rows:
        if key in seen:
            continue
        seen.add(key)
        if value == "y":
            output.append(f"{key}=y")
        elif value == "n":
            output.append(f"# {key} is not set")
        elif isinstance(value, int):
            output.append(f"{key}={value}")
        else:
            output.append(f'{key}="{value}"')
    output.append("")
    return "\n".join(output)


def write_outputs(manifest: dict[str, Any], output_dir: Path) -> None:
    include_dir = output_dir / "include"
    include_dir.mkdir(parents=True, exist_ok=True)
    (include_dir / "board_config.h").write_text(generate_header(manifest), encoding="utf-8", newline="\n")
    (output_dir / "sdkconfig.board.defaults").write_text(generate_sdkconfig_defaults(manifest), encoding="utf-8", newline="\n")
    (output_dir / "board_manifest.normalized.json").write_text(
        json.dumps(normalized_manifest(manifest), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def default_output_dir(manifest: dict[str, Any]) -> Path:
    return REPO_ROOT / "firmware" / "generated" / manifest["board_id"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a firmware board manifest and generate board config files.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--board", help="Board name under firmware/boards")
    group.add_argument("--manifest", type=Path, help="Path to a board manifest JSON")
    parser.add_argument("--output-dir", type=Path, help="Generated output directory")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--print-field", choices=["board_id", "idf_target", "known_good", "requires_ack"])
    args = parser.parse_args()

    manifest_path = find_board_manifest(args.board) if args.board else args.manifest
    assert manifest_path is not None
    manifest = load_manifest(manifest_path)
    validate_manifest(manifest)

    if args.print_field:
        if args.print_field == "known_good":
            print(str(bool(manifest["acceptance"]["known_good"])).lower())
        elif args.print_field == "requires_ack":
            print(str(bool(manifest["acceptance"].get("requires_ack", False))).lower())
        else:
            print(manifest[args.print_field])
        return 0

    output_dir = args.output_dir or default_output_dir(manifest)
    if not args.validate_only:
        write_outputs(manifest, output_dir)
        print(f"Generated board config for {manifest['board_id']} at {output_dir}")
    else:
        print(f"Validated board manifest {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
