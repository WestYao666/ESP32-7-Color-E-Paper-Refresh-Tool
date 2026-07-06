import copy
import tempfile
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import generate_board_config


class BoardConfigGeneratorTests(unittest.TestCase):
    def test_known_good_manifest_generates_header(self):
        manifest = generate_board_config.load_manifest(
            generate_board_config.find_board_manifest("waveshare_esp32_s3_zero")
        )
        generate_board_config.validate_manifest(manifest)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            generate_board_config.write_outputs(manifest, out)

            header = (out / "include" / "board_config.h").read_text(encoding="utf-8")
            self.assertIn('#define EPAPER_BOARD_ID "waveshare_esp32_s3_zero"', header)
            self.assertIn("#define EPAPER_PIN_RST GPIO_NUM_10", header)
            self.assertIn("#define EPAPER_USE_RST 1", header)
            self.assertTrue((out / "sdkconfig.board.defaults").exists())

    def test_rst_is_mandatory(self):
        manifest = generate_board_config.load_manifest(
            generate_board_config.find_board_manifest("waveshare_esp32_s3_zero")
        )
        bad = copy.deepcopy(manifest)
        bad["signals"]["rst_required"] = False

        with self.assertRaises(generate_board_config.ManifestError):
            generate_board_config.validate_manifest(bad)

    def test_avoid_pin_requires_waiver(self):
        manifest = generate_board_config.load_manifest(
            generate_board_config.find_board_manifest("waveshare_esp32_s3_zero")
        )
        bad = copy.deepcopy(manifest)
        bad["pins"]["busy"] = 8

        with self.assertRaises(generate_board_config.ManifestError):
            generate_board_config.validate_manifest(bad)

    def test_generic_c3_template_validates(self):
        manifest = generate_board_config.load_manifest(
            generate_board_config.find_board_manifest("generic_esp32c3_epaper_7in3f")
        )

        generate_board_config.validate_manifest(manifest)
        self.assertFalse(manifest["acceptance"]["known_good"])


if __name__ == "__main__":
    unittest.main()
