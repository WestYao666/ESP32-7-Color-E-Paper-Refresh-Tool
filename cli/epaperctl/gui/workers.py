from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from .models import DeviceInfo, ImageOptions
from .services import (
    clear_device,
    convert_source_image,
    discover_devices,
    frame_from_converted_bmp,
    generate_tuning_candidates,
    send_frame_to_device,
    status_for_device,
    test_pattern,
    update_send_metadata,
)


def qt_available() -> bool:
    try:
        import PySide6  # noqa: F401
    except ImportError:
        return False
    return True


try:
    from PySide6.QtCore import QObject, QRunnable, Signal, Slot
except ImportError:  # pragma: no cover - exercised only without PySide6 installed.
    QObject = object  # type: ignore[assignment]
    QRunnable = object  # type: ignore[assignment]

    class Signal:  # type: ignore[no-redef]
        def __init__(self, *args: object) -> None:
            pass

    def Slot(*args: object, **kwargs: object) -> Callable:
        def decorator(func: Callable) -> Callable:
            return func

        return decorator


class WorkerSignals(QObject):
    result = Signal(object)
    error = Signal(str)
    finished = Signal()
    log = Signal(str)


class FunctionWorker(QRunnable):
    def __init__(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self.func = func
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()

    @Slot()
    def run(self) -> None:
        try:
            result = self.func(*self.args, **self.kwargs)
        except Exception as exc:  # pragma: no cover - Qt integration path.
            self.signals.error.emit(str(exc))
        else:
            self.signals.result.emit(result)
        finally:
            self.signals.finished.emit()


def discover_task(timeout: float = 2.0) -> list[DeviceInfo]:
    return discover_devices(timeout)


def status_task(device: DeviceInfo) -> dict[str, Any]:
    return status_for_device(device)


def convert_task(source: Path, options: ImageOptions, output_root: Path | None, persist: bool):
    return convert_source_image(source, options, output_root, persist)


def frame_from_bmp_task(path: Path, palette: str | None = None) -> bytes:
    return frame_from_converted_bmp(path, palette)


def generate_tuning_task(input_path: Path, output_dir: Path, profile: str, brightness: str, contrast: str, saturation: str, gamma: str) -> Path:
    return generate_tuning_candidates(input_path, output_dir, profile, brightness, contrast, saturation, gamma)


def send_task(frame: bytes, device: DeviceInfo, token: str, metadata_path: Path | None, wait_timeout: float = 240.0) -> dict[str, Any]:
    final = send_frame_to_device(frame, device, token, wait_timeout)
    update_send_metadata(metadata_path, device, final)
    return final


def clear_task(device: DeviceInfo, token: str, color: str = "white") -> tuple[int, dict[str, Any]]:
    return clear_device(device, token, color)


def test_pattern_task(device: DeviceInfo, token: str) -> tuple[int, dict[str, Any]]:
    return test_pattern(device, token)
