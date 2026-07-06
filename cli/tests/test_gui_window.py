import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication

    from epaperctl.gui.main_window import MainWindow
except ImportError:  # pragma: no cover
    QApplication = None
    MainWindow = None


@unittest.skipIf(QApplication is None, "PySide6 is not installed")
class GuiWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_factor_sliders_drive_image_options(self):
        window = MainWindow(auto_scan=False)
        self.assertEqual(window.brightness_slider.minimum(), 50)
        self.assertEqual(window.brightness_slider.maximum(), 150)

        window.brightness_slider.setValue(50)
        window.contrast_slider.setValue(125)
        window.saturation_slider.setValue(150)
        window.gamma_slider.setValue(99)
        options = window.image_options()

        self.assertEqual(options.brightness, 0.5)
        self.assertEqual(options.contrast, 1.25)
        self.assertEqual(options.saturation, 1.5)
        self.assertEqual(options.gamma, 0.99)

    def test_factor_slider_setter_clamps_to_range(self):
        window = MainWindow(auto_scan=False)

        window._set_factor_slider(window.brightness_slider, 2.0)
        window._set_factor_slider(window.contrast_slider, 0.1)

        self.assertEqual(window.image_options().brightness, 1.5)
        self.assertEqual(window.image_options().contrast, 0.5)


if __name__ == "__main__":
    unittest.main()
