from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PIL import Image
from PySide6.QtCore import QTimer, Qt, QThreadPool
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from epaperctl.config import load_config, save_config
from epaperctl.constants import HEIGHT, WIDTH
from epaperctl.palette import load_palette

from .models import CandidateItem, ConversionArtifact, DeviceInfo, ImageOptions
from .preferences import load_gui_config, remember_recent, save_gui_config
from .services import (
    estimated_tuning_count,
    frame_from_converted_bmp,
    is_strict_converted_bmp,
    load_candidates,
)
from .workers import (
    FunctionWorker,
    clear_task,
    convert_task,
    discover_task,
    generate_tuning_task,
    send_task,
    status_task,
    test_pattern_task,
)


class MainWindow(QMainWindow):
    def __init__(self, auto_scan: bool = True) -> None:
        super().__init__()
        self.setWindowTitle("七色墨水屏刷新工具")
        self.resize(1280, 780)
        self.thread_pool = QThreadPool.globalInstance()
        self.config = load_config()
        self.gui_config = load_gui_config()
        self.devices: list[DeviceInfo] = []
        self.current_device: DeviceInfo | None = None
        self.current_source: Path | None = None
        self.current_artifact: ConversionArtifact | None = None
        self.current_frame: bytes | None = None
        self.current_metadata: Path | None = None
        self.current_bmp_direct = False
        self.candidates: list[CandidateItem] = []
        self.device_busy = False
        self._workers: list[FunctionWorker] = []
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(400)
        self.preview_timer.timeout.connect(self.refresh_preview)
        self._build_ui()
        self._load_config_to_ui()
        if auto_scan:
            self.scan_devices()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter, stretch=1)
        splitter.addWidget(self._build_left_panel())
        splitter.addWidget(self._build_right_panel())
        splitter.setSizes([780, 500])

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(150)
        root.addWidget(self.log_text)

    def _build_left_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        buttons = QHBoxLayout()
        self.open_image_btn = QPushButton("打开图片/BMP")
        self.open_image_btn.clicked.connect(self.open_image)
        self.open_candidates_btn = QPushButton("打开候选集")
        self.open_candidates_btn.clicked.connect(self.open_candidate_dir)
        buttons.addWidget(self.open_image_btn)
        buttons.addWidget(self.open_candidates_btn)
        layout.addLayout(buttons)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, stretch=1)

        preview_page = QWidget()
        preview_layout = QGridLayout(preview_page)
        self.source_label = QLabel("原图")
        self.source_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.source_label.setMinimumSize(360, 240)
        self.source_label.setStyleSheet("border: 1px solid #aaa; background: #f8f8f8;")
        self.converted_label = QLabel("转换预览")
        self.converted_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.converted_label.setMinimumSize(360, 240)
        self.converted_label.setStyleSheet("border: 1px solid #aaa; background: #f8f8f8;")
        preview_layout.addWidget(QLabel("输入"), 0, 0)
        preview_layout.addWidget(QLabel("7 色预览"), 0, 1)
        preview_layout.addWidget(self.source_label, 1, 0)
        preview_layout.addWidget(self.converted_label, 1, 1)
        self.mode_label = QLabel("未选择图片")
        preview_layout.addWidget(self.mode_label, 2, 0, 1, 2)
        self.tabs.addTab(preview_page, "单张图片")

        candidates_page = QWidget()
        candidates_layout = QVBoxLayout(candidates_page)
        self.candidate_list = QListWidget()
        self.candidate_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.candidate_list.currentRowChanged.connect(self.on_candidate_selected)
        candidates_layout.addWidget(self.candidate_list)
        candidate_buttons = QHBoxLayout()
        self.send_selected_candidate_btn = QPushButton("发送当前")
        self.send_selected_candidate_btn.clicked.connect(self.send_selected_candidate)
        self.send_next_candidate_btn = QPushButton("下一张并发送")
        self.send_next_candidate_btn.clicked.connect(self.send_next_candidate)
        candidate_buttons.addWidget(self.send_selected_candidate_btn)
        candidate_buttons.addWidget(self.send_next_candidate_btn)
        candidates_layout.addLayout(candidate_buttons)
        self.tabs.addTab(candidates_page, "候选集")
        return panel

    def _build_right_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.addWidget(self._build_device_group())
        layout.addWidget(self._build_options_group())
        layout.addWidget(self._build_actions_group())
        layout.addWidget(self._build_tuning_group())
        layout.addStretch(1)
        return panel

    def _build_device_group(self) -> QGroupBox:
        group = QGroupBox("设备")
        layout = QVBoxLayout(group)
        self.device_combo = QComboBox()
        self.device_combo.currentIndexChanged.connect(self.on_device_changed)
        self.host_edit = QLineEdit()
        self.host_edit.setPlaceholderText("手动输入 IP")
        row = QHBoxLayout()
        self.scan_btn = QPushButton("重新扫描")
        self.scan_btn.clicked.connect(self.scan_devices)
        self.status_btn = QPushButton("读取状态")
        self.status_btn.clicked.connect(self.read_status)
        self.default_btn = QPushButton("设为默认")
        self.default_btn.clicked.connect(self.save_default_device)
        row.addWidget(self.scan_btn)
        row.addWidget(self.status_btn)
        row.addWidget(self.default_btn)
        layout.addWidget(self.device_combo)
        layout.addWidget(self.host_edit)
        layout.addLayout(row)
        self.status_label = QLabel("未连接")
        layout.addWidget(self.status_label)
        return group

    def _build_options_group(self) -> QGroupBox:
        group = QGroupBox("转换参数")
        form = QFormLayout(group)
        self.fit_combo = QComboBox()
        self.fit_combo.addItems(["cover", "contain", "stretch"])
        self.dither_combo = QComboBox()
        self.dither_combo.addItems(["none", "floyd", "ordered", "atkinson", "sierra"])
        self.rotate_combo = QComboBox()
        self.rotate_combo.addItems(["auto", "0", "90", "180", "270"])
        self.brightness_slider, self.brightness_value_label, brightness_row = self._create_factor_slider()
        self.contrast_slider, self.contrast_value_label, contrast_row = self._create_factor_slider()
        self.saturation_slider, self.saturation_value_label, saturation_row = self._create_factor_slider()
        self.gamma_slider, self.gamma_value_label, gamma_row = self._create_factor_slider()
        self.palette_edit = QLineEdit()
        self.palette_btn = QPushButton("选择 palette")
        self.palette_btn.clicked.connect(self.choose_palette)
        palette_row = QHBoxLayout()
        palette_row.addWidget(self.palette_edit)
        palette_row.addWidget(self.palette_btn)
        for widget in [self.fit_combo, self.dither_combo, self.rotate_combo, self.palette_edit]:
            if isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(self.schedule_preview)
            else:
                widget.textChanged.connect(self.schedule_preview)
        for slider, value_label in [
            (self.brightness_slider, self.brightness_value_label),
            (self.contrast_slider, self.contrast_value_label),
            (self.saturation_slider, self.saturation_value_label),
            (self.gamma_slider, self.gamma_value_label),
        ]:
            slider.valueChanged.connect(lambda value, label=value_label: label.setText(f"{value / 100.0:.2f}"))
            slider.valueChanged.connect(self.schedule_preview)
        form.addRow("适配", self.fit_combo)
        form.addRow("抖动", self.dither_combo)
        form.addRow("旋转", self.rotate_combo)
        form.addRow("亮度", brightness_row)
        form.addRow("对比度", contrast_row)
        form.addRow("饱和度", saturation_row)
        form.addRow("Gamma", gamma_row)
        form.addRow("Palette", palette_row)
        return group

    def _create_factor_slider(self) -> tuple[QSlider, QLabel, QWidget]:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(50, 150)
        slider.setSingleStep(1)
        slider.setPageStep(5)
        slider.setValue(100)
        value_label = QLabel("1.00")
        value_label.setMinimumWidth(44)
        value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(slider, stretch=1)
        layout.addWidget(value_label)
        return slider, value_label, row

    def _build_actions_group(self) -> QGroupBox:
        group = QGroupBox("操作")
        layout = QVBoxLayout(group)
        self.token_edit = QLineEdit()
        self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_edit.setPlaceholderText("token")
        self.show_token_check = QCheckBox("显示 token")
        self.show_token_check.toggled.connect(lambda checked: self.token_edit.setEchoMode(QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password))
        self.save_token_btn = QPushButton("保存 token")
        self.save_token_btn.clicked.connect(self.save_token)
        token_row = QHBoxLayout()
        token_row.addWidget(self.token_edit)
        token_row.addWidget(self.save_token_btn)
        layout.addLayout(token_row)
        layout.addWidget(self.show_token_check)

        action_row = QHBoxLayout()
        self.send_btn = QPushButton("发送到屏幕")
        self.send_btn.clicked.connect(self.send_current)
        self.clear_btn = QPushButton("清屏")
        self.clear_btn.clicked.connect(self.clear_screen)
        self.test_btn = QPushButton("测试图案")
        self.test_btn.clicked.connect(self.test_pattern)
        action_row.addWidget(self.send_btn)
        action_row.addWidget(self.clear_btn)
        action_row.addWidget(self.test_btn)
        layout.addLayout(action_row)
        return group

    def _build_tuning_group(self) -> QGroupBox:
        group = QGroupBox("高级调优")
        form = QFormLayout(group)
        self.profile_combo = QComboBox()
        self.profile_combo.addItems(["focused", "wide"])
        self.tune_brightness = QLineEdit("1.0")
        self.tune_contrast = QLineEdit("1.0")
        self.tune_saturation = QLineEdit("1.0")
        self.tune_gamma = QLineEdit("1.0")
        self.estimate_btn = QPushButton("估算候选数量")
        self.estimate_btn.clicked.connect(self.estimate_tuning)
        self.generate_tuning_btn = QPushButton("生成候选")
        self.generate_tuning_btn.clicked.connect(self.generate_tuning)
        form.addRow("Profile", self.profile_combo)
        form.addRow("亮度列表", self.tune_brightness)
        form.addRow("对比度列表", self.tune_contrast)
        form.addRow("饱和度列表", self.tune_saturation)
        form.addRow("Gamma 列表", self.tune_gamma)
        form.addRow(self.estimate_btn)
        form.addRow(self.generate_tuning_btn)
        return group

    def _load_config_to_ui(self) -> None:
        token = self.config.get("token", "")
        if token:
            self.token_edit.setText(token)
        last_options = self.gui_config.get("last_options", {})
        self.fit_combo.setCurrentText(str(last_options.get("fit", "cover")))
        self.dither_combo.setCurrentText(str(last_options.get("dither", "floyd")))
        self.rotate_combo.setCurrentText(str(last_options.get("rotate", "auto")))
        self._set_factor_slider(self.brightness_slider, float(last_options.get("brightness", 1.0)))
        self._set_factor_slider(self.contrast_slider, float(last_options.get("contrast", 1.0)))
        self._set_factor_slider(self.saturation_slider, float(last_options.get("saturation", 1.0)))
        self._set_factor_slider(self.gamma_slider, float(last_options.get("gamma", 1.0)))
        self.palette_edit.setText(str(last_options.get("palette") or ""))
        tuning = self.gui_config.get("tuning_lists", {})
        self.tune_brightness.setText(str(tuning.get("brightness", "1.0")))
        self.tune_contrast.setText(str(tuning.get("contrast", "1.0")))
        self.tune_saturation.setText(str(tuning.get("saturation", "1.0")))
        self.tune_gamma.setText(str(tuning.get("gamma", "1.0")))

    def image_options(self) -> ImageOptions:
        return ImageOptions(
            fit=self.fit_combo.currentText(),
            dither=self.dither_combo.currentText(),
            rotate=self.rotate_combo.currentText(),
            brightness=self._factor_slider_value(self.brightness_slider),
            contrast=self._factor_slider_value(self.contrast_slider),
            saturation=self._factor_slider_value(self.saturation_slider),
            gamma=self._factor_slider_value(self.gamma_slider),
            palette=self.palette_edit.text().strip() or None,
        )

    def _set_factor_slider(self, slider: QSlider, value: float) -> None:
        bounded = max(0.5, min(1.5, value))
        slider.setValue(int(round(bounded * 100)))

    def _factor_slider_value(self, slider: QSlider) -> float:
        return slider.value() / 100.0

    def token(self) -> str:
        return self.token_edit.text().strip() or str(load_config().get("token", ""))

    def log(self, message: str) -> None:
        self.log_text.append(message)

    def set_busy(self, busy: bool) -> None:
        self.device_busy = busy
        self.send_btn.setEnabled(not busy)
        self.clear_btn.setEnabled(not busy)
        self.test_btn.setEnabled(not busy)
        self.send_selected_candidate_btn.setEnabled(not busy)
        self.send_next_candidate_btn.setEnabled(not busy)

    def run_worker(self, func, on_result, *args, **kwargs) -> None:
        worker = FunctionWorker(func, *args, **kwargs)
        self._workers.append(worker)
        worker.signals.result.connect(on_result)
        worker.signals.error.connect(lambda message: self.show_error(message))
        worker.signals.finished.connect(lambda: self._forget_worker(worker))
        self.thread_pool.start(worker)

    def _forget_worker(self, worker: FunctionWorker) -> None:
        try:
            self._workers.remove(worker)
        except ValueError:
            pass

    def show_error(self, message: str) -> None:
        self.log(f"错误：{message}")
        QMessageBox.warning(self, "错误", message)
        self.set_busy(False)

    def open_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "打开图片", "", "Images (*.jpg *.jpeg *.png *.webp *.bmp);;All files (*.*)")
        if not path:
            return
        self.load_image(Path(path))

    def load_image(self, path: Path) -> None:
        self.current_source = path
        self.current_artifact = None
        self.current_frame = None
        self.current_metadata = None
        self.display_image(path, self.source_label)
        if is_strict_converted_bmp(path):
            self.current_bmp_direct = True
            self.mode_label.setText("已转换 BMP 直发模式：不执行二次调参")
            self.set_options_enabled(False)
            self.display_image(path, self.converted_label)
            try:
                self.current_frame = frame_from_converted_bmp(path, self.palette_edit.text().strip() or None)
            except Exception as exc:
                self.show_error(str(exc))
        else:
            if path.suffix.lower() == ".bmp":
                QMessageBox.information(self, "BMP 尺寸不匹配", f"BMP 不是 {WIDTH}x{HEIGHT}，将按普通图片重新转换。")
            self.current_bmp_direct = False
            self.mode_label.setText("普通图片转换模式")
            self.set_options_enabled(True)
            self.schedule_preview()
        self.gui_config["recent_images"] = remember_recent(self.gui_config.get("recent_images", []), str(path))
        save_gui_config(self.gui_config)

    def set_options_enabled(self, enabled: bool) -> None:
        for widget in [self.fit_combo, self.dither_combo, self.rotate_combo, self.brightness_slider, self.contrast_slider, self.saturation_slider, self.gamma_slider]:
            widget.setEnabled(enabled)

    def display_image(self, path: Path, label: QLabel) -> None:
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            label.setText(str(path))
            return
        label.setPixmap(pixmap.scaled(label.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def schedule_preview(self) -> None:
        if self.current_source and not self.current_bmp_direct:
            self.preview_timer.start()

    def refresh_preview(self) -> None:
        if not self.current_source:
            return
        try:
            options = self.image_options()
            load_palette(options.palette)
        except Exception as exc:
            self.log(f"参数错误：{exc}")
            return
        self.send_btn.setEnabled(False)
        self.run_worker(convert_task, self.on_preview_ready, self.current_source, options, Path("out") / "gui", True)

    def on_preview_ready(self, artifact: ConversionArtifact) -> None:
        self.current_artifact = artifact
        self.current_frame = artifact.frame
        self.current_metadata = artifact.metadata_json
        if artifact.preview_png:
            self.display_image(artifact.preview_png, self.converted_label)
        self.send_btn.setEnabled(not self.device_busy)
        self.log(f"预览已生成：{artifact.converted_bmp}")

    def scan_devices(self) -> None:
        self.status_label.setText("扫描中...")
        self.run_worker(discover_task, self.on_devices_found, 3.0)

    def on_devices_found(self, devices: list[DeviceInfo]) -> None:
        self.devices = devices
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        for device in devices:
            self.device_combo.addItem(device.label(), device)
        self.device_combo.blockSignals(False)
        if len(devices) == 1:
            self.device_combo.setCurrentIndex(0)
            self.current_device = devices[0]
            self.host_edit.setText(devices[0].host)
            self.read_status()
        elif len(devices) > 1:
            self.status_label.setText("发现多台设备，请选择")
        else:
            self.status_label.setText("未发现设备，可手动输入 IP")
        self.log(f"发现设备数量：{len(devices)}")

    def on_device_changed(self) -> None:
        device = self.device_combo.currentData()
        if isinstance(device, DeviceInfo):
            self.current_device = device
            self.host_edit.setText(device.host)

    def selected_device(self) -> DeviceInfo:
        if self.current_device:
            return self.current_device
        host = self.host_edit.text().strip()
        if not host:
            raise RuntimeError("未选择设备，也未输入手动 IP")
        return DeviceInfo(host=host)

    def read_status(self) -> None:
        self.run_worker(status_task, self.on_status, self.selected_device())

    def on_status(self, payload: dict[str, Any]) -> None:
        self.status_label.setText(json.dumps(payload, ensure_ascii=False))
        self.log(f"状态：{json.dumps(payload, ensure_ascii=False)}")

    def save_default_device(self) -> None:
        device = self.selected_device()
        self.config["default_device"] = device.device_id or device.device_name or device.host
        save_config(self.config)
        self.log("默认设备已保存")

    def save_token(self) -> None:
        token = self.token_edit.text().strip()
        if not token:
            self.show_error("token 不能为空")
            return
        self.config["token"] = token
        save_config(self.config)
        self.log("token 已保存到本机配置")

    def choose_palette(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择 palette JSON", "", "JSON (*.json);;All files (*.*)")
        if path:
            self.palette_edit.setText(path)

    def send_current(self) -> None:
        if not self.current_frame:
            self.show_error("没有可发送的图片")
            return
        self._send_frame(self.current_frame, self.current_metadata)

    def _send_frame(self, frame: bytes, metadata_path: Path | None) -> None:
        token = self.token()
        if not token:
            self.show_error("缺少 token")
            return
        device = self.selected_device()
        self.set_busy(True)
        self.log(f"发送到屏幕：{device.host}")
        self.run_worker(send_task, self.on_send_done, frame, device, token, metadata_path, 300.0)

    def on_send_done(self, payload: dict[str, Any]) -> None:
        self.set_busy(False)
        self.log(f"发送完成：{json.dumps(payload, ensure_ascii=False)}")
        if payload.get("error_code") == "auth_failed" or payload.get("http_status") == 401:
            self.show_error("token 不匹配或未授权")

    def clear_screen(self) -> None:
        token = self.token()
        if not token:
            self.show_error("缺少 token")
            return
        self.set_busy(True)
        self.run_worker(clear_task, self.on_simple_write_done, self.selected_device(), token, "white")

    def test_pattern(self) -> None:
        token = self.token()
        if not token:
            self.show_error("缺少 token")
            return
        self.set_busy(True)
        self.run_worker(test_pattern_task, self.on_simple_write_done, self.selected_device(), token)

    def on_simple_write_done(self, result: tuple[int, dict[str, Any]]) -> None:
        self.set_busy(False)
        code, payload = result
        message = json.dumps(payload, ensure_ascii=False)
        if code not in {200, 202}:
            error_code = payload.get("error_code") if isinstance(payload, dict) else None
            if error_code == "auth_failed" or code == 401:
                self.log(f"设备操作失败：HTTP {code} token 不匹配或未授权 {message}")
            else:
                self.log(f"设备操作失败：HTTP {code} {message}")
            return
        self.log(f"设备操作完成：HTTP {code} {message}")

    def open_candidate_dir(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "打开候选集目录")
        if not directory:
            return
        self.load_candidate_dir(Path(directory))

    def load_candidate_dir(self, directory: Path) -> None:
        try:
            self.candidates = load_candidates(directory)
        except Exception as exc:
            self.show_error(str(exc))
            return
        self.candidate_list.clear()
        for candidate in self.candidates:
            item = QListWidgetItem(
                f"{candidate.index:02d} rank={candidate.rank or '-'} score={candidate.score} "
                f"hash={candidate.short_hash} {candidate.fit} {candidate.dither} {candidate.path.name}"
            )
            self.candidate_list.addItem(item)
        if self.candidates:
            self.candidate_list.setCurrentRow(0)
            self.tabs.setCurrentIndex(1)
        self.gui_config["recent_candidate_dirs"] = remember_recent(self.gui_config.get("recent_candidate_dirs", []), str(directory))
        save_gui_config(self.gui_config)
        self.log(f"候选集已加载：{len(self.candidates)} 张")

    def on_candidate_selected(self, row: int) -> None:
        if row < 0 or row >= len(self.candidates):
            return
        candidate = self.candidates[row]
        self.current_source = candidate.path
        self.current_metadata = None
        if candidate.preview:
            self.display_image(candidate.preview, self.converted_label)
        else:
            self.display_image(candidate.path, self.converted_label)
        self.display_image(candidate.path, self.source_label)
        if is_strict_converted_bmp(candidate.path):
            self.current_bmp_direct = True
            self.set_options_enabled(False)
            self.current_frame = frame_from_converted_bmp(candidate.path, self.palette_edit.text().strip() or None)
            self.mode_label.setText(f"候选 BMP 直发模式：{candidate.path.name}")
        else:
            self.current_bmp_direct = False
            self.set_options_enabled(True)
            self.mode_label.setText(f"候选普通图片：{candidate.path.name}")
            self.schedule_preview()

    def send_selected_candidate(self) -> None:
        row = self.candidate_list.currentRow()
        if row < 0:
            self.show_error("未选择候选图")
            return
        self.on_candidate_selected(row)
        self.send_current()

    def send_next_candidate(self) -> None:
        if not self.candidates:
            self.show_error("未加载候选集")
            return
        row = self.candidate_list.currentRow()
        row = 0 if row < 0 else (row + 1) % len(self.candidates)
        self.candidate_list.setCurrentRow(row)
        self.send_selected_candidate()

    def estimate_tuning(self) -> None:
        count = self._estimated_tuning_count_or_error()
        if count is None:
            return
        QMessageBox.information(self, "候选数量", f"预计生成 {count} 张候选图。超过 200 张时实现应二次确认。")

    def generate_tuning(self) -> None:
        if not self.current_source:
            self.show_error("请先打开一张图片")
            return
        if self.current_bmp_direct:
            self.show_error("已转换 BMP 直发模式不生成调优矩阵，请打开原图")
            return
        count = self._estimated_tuning_count_or_error()
        if count is None:
            return
        if count > 200:
            answer = QMessageBox.question(self, "候选数量较多", f"预计生成 {count} 张候选图，可能耗时较久。是否继续？")
            if answer != QMessageBox.StandardButton.Yes:
                return
        output_dir = Path("out") / "gui_tuning" / self.current_source.stem
        self.log(f"开始生成调优候选：{count} 张")
        self.run_worker(
            generate_tuning_task,
            self.on_tuning_generated,
            self.current_source,
            output_dir,
            self.profile_combo.currentText(),
            self.tune_brightness.text(),
            self.tune_contrast.text(),
            self.tune_saturation.text(),
            self.tune_gamma.text(),
        )

    def on_tuning_generated(self, selected_dir: Path) -> None:
        self.log(f"调优候选已生成：{selected_dir}")
        self.load_candidate_dir(selected_dir)

    def _estimated_tuning_count_or_error(self) -> int | None:
        algorithm_count = 18 if self.profile_combo.currentText() == "focused" else 26
        try:
            return estimated_tuning_count(
                algorithm_count,
                self.tune_brightness.text(),
                self.tune_contrast.text(),
                self.tune_saturation.text(),
                self.tune_gamma.text(),
            )
        except Exception as exc:
            self.show_error(str(exc))
            return None

    def closeEvent(self, event) -> None:  # noqa: N802
        try:
            self.gui_config["last_options"] = self.image_options().to_dict()
        except Exception:
            pass
        self.gui_config["tuning_lists"] = {
            "brightness": self.tune_brightness.text(),
            "contrast": self.tune_contrast.text(),
            "saturation": self.tune_saturation.text(),
            "gamma": self.tune_gamma.text(),
        }
        self.gui_config["last_device"] = self.host_edit.text().strip()
        save_gui_config(self.gui_config)
        super().closeEvent(event)
