from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading

from PIL import Image

from epaperctl import cli
from epaperctl import config
from epaperctl.constants import FRAME_BYTES, FRAME_FORMAT, HEIGHT, WIDTH
from epaperctl.frame import image_to_packed_frame, pack_indices
from epaperctl.image_convert import convert_image
from epaperctl.network import post_display
from epaperctl.palette import DEFAULT_PALETTE_RGB, EpaperPalette


def test_palette_contract_has_only_documented_display_colors() -> None:
    palette = EpaperPalette()

    assert [(name, index, rgb) for name, index, rgb in DEFAULT_PALETTE_RGB] == [
        ("black", 0x0, (0, 0, 0)),
        ("white", 0x1, (255, 255, 255)),
        ("green", 0x2, (0, 255, 0)),
        ("blue", 0x3, (0, 0, 255)),
        ("red", 0x4, (255, 0, 0)),
        ("yellow", 0x5, (255, 255, 0)),
        ("orange", 0x6, (255, 128, 0)),
    ]
    assert 0x7 not in palette.by_index


def test_lab_delta_e_nearest_color_maps_key_samples() -> None:
    palette = EpaperPalette()

    assert palette.nearest((250, 10, 10)).name == "red"
    assert palette.nearest((250, 140, 10)).name == "orange"
    assert palette.nearest((245, 245, 20)).name == "yellow"
    assert palette.nearest((10, 20, 230)).name == "blue"


def test_convert_supports_contain_cover_stretch_and_outputs_fixed_frame_size() -> None:
    source = Image.new("RGB", (120, 240), (255, 0, 0))

    for fit in ("contain", "cover", "stretch"):
        result = convert_image(source, fit=fit, dither="none", rotate="0")

        assert result.resized.size == (WIDTH, HEIGHT)
        assert result.converted.size == (WIDTH, HEIGHT)
        assert len(result.indices) == WIDTH * HEIGHT
        assert len(result.frame) == FRAME_BYTES


def test_packed_frame_uses_two_horizontal_pixels_per_byte() -> None:
    indices = [0, 1, 2, 3] + [4, 5] * ((WIDTH * HEIGHT - 4) // 2)

    frame = pack_indices(indices)

    assert len(frame) == FRAME_BYTES
    assert frame[0] == 0x01
    assert frame[1] == 0x23
    assert frame[2] == 0x45


def test_image_to_packed_frame_rejects_wrong_size() -> None:
    image = Image.new("RGB", (WIDTH - 1, HEIGHT), (255, 255, 255))

    try:
        image_to_packed_frame(image)
    except ValueError as exc:
        assert "image size must be 800x480" in str(exc)
    else:
        raise AssertionError("wrong-sized image was accepted")


def test_cli_convert_writes_bmp_preview_and_raw_frame(tmp_path: Path) -> None:
    source_path = tmp_path / "source.png"
    out_dir = tmp_path / "out"
    frame_path = tmp_path / "frame.bin"
    Image.new("RGB", (64, 64), (0, 255, 0)).save(source_path)

    rc = cli.main(
        [
            "convert",
            str(source_path),
            "--output-dir",
            str(out_dir),
            "--fit",
            "stretch",
            "--dither",
            "none",
            "--rotate",
            "0",
            "--frame",
            str(frame_path),
        ]
    )

    assert rc == 0
    bmp_path = out_dir / "source.epaper-800x480.stretch.none.bmp"
    preview_path = out_dir / "source.epaper-800x480.stretch.none.preview.png"
    assert bmp_path.exists()
    assert preview_path.exists()
    assert frame_path.read_bytes().__len__() == FRAME_BYTES
    assert Image.open(bmp_path).size == (WIDTH, HEIGHT)
    assert Image.open(preview_path).size == (WIDTH * 2, HEIGHT)


def test_token_priority_cli_env_config(monkeypatch) -> None:
    monkeypatch.setattr(config, "load_config", lambda: {"token": "from-config"})
    monkeypatch.delenv("EPAPER_AUTH_TOKEN", raising=False)

    assert config.resolve_token(None) == "from-config"

    monkeypatch.setenv("EPAPER_AUTH_TOKEN", "from-env")
    assert config.resolve_token(None) == "from-env"
    assert config.resolve_token("from-cli") == "from-cli"


class _DisplayCaptureHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        self.server.captured = {  # type: ignore[attr-defined]
            "path": self.path,
            "headers": dict(self.headers),
            "body": body,
        }
        response_code = self.server.response_code  # type: ignore[attr-defined]
        response_payload = self.server.response_payload  # type: ignore[attr-defined]
        self.send_response(response_code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(response_payload).encode("utf-8"))

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


def _run_display_stub(response_code: int = 202, response_payload: dict | None = None) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _DisplayCaptureHandler)
    server.response_code = response_code  # type: ignore[attr-defined]
    server.response_payload = response_payload or {"job_id": "test-job", "state": "queued"}  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def test_post_display_sends_protocol_headers_and_frame_body() -> None:
    frame = bytes([0x12]) * FRAME_BYTES
    server = _run_display_stub()
    try:
        code, payload = post_display("127.0.0.1", frame, "secret-token", port=server.server_port)
        captured = server.captured  # type: ignore[attr-defined]
    finally:
        server.shutdown()
        server.server_close()

    assert code == 202
    assert payload == {"job_id": "test-job", "state": "queued"}
    assert captured["path"] == "/api/v1/display"
    assert captured["body"] == frame
    assert captured["headers"]["Content-Type"] == "application/octet-stream"
    assert captured["headers"]["X-Epaper-Width"] == str(WIDTH)
    assert captured["headers"]["X-Epaper-Height"] == str(HEIGHT)
    assert captured["headers"]["X-Epaper-Format"] == FRAME_FORMAT
    assert captured["headers"]["X-Epaper-Token"] == "secret-token"
    assert len(captured["headers"]["X-Epaper-Sha256"]) == 64


def test_post_display_surfaces_busy_error_response() -> None:
    server = _run_display_stub(409, {"state": "refreshing", "error_code": "busy", "error_message": "busy"})
    try:
        code, payload = post_display("127.0.0.1", bytes(FRAME_BYTES), "secret-token", port=server.server_port)
    finally:
        server.shutdown()
        server.server_close()

    assert code == 409
    assert payload["error_code"] == "busy"
