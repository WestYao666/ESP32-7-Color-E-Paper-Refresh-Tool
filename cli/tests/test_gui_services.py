import csv
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from epaperctl.constants import FRAME_BYTES, HEIGHT, WIDTH
from epaperctl.gui.models import ImageOptions
from epaperctl.gui.preferences import load_gui_config, remember_recent, save_gui_config
from epaperctl.gui.services import (
    convert_source_image,
    estimated_tuning_count,
    frame_from_converted_bmp,
    generate_tuning_candidates,
    is_strict_converted_bmp,
    load_candidates,
    parse_float_list,
)


class GuiServiceTests(unittest.TestCase):
    def test_strict_converted_bmp_requires_panel_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good.bmp"
            bad = Path(tmp) / "bad.bmp"
            Image.new("RGB", (WIDTH, HEIGHT), (255, 255, 255)).save(good)
            Image.new("RGB", (100, 100), (255, 255, 255)).save(bad)

            self.assertTrue(is_strict_converted_bmp(good))
            self.assertFalse(is_strict_converted_bmp(bad))
            self.assertEqual(len(frame_from_converted_bmp(good)), FRAME_BYTES)
            with self.assertRaises(ValueError):
                frame_from_converted_bmp(bad)

    def test_convert_source_image_writes_artifacts_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source.png"
            out = tmp_path / "out"
            Image.new("RGB", (120, 80), (0, 0, 255)).save(source)

            artifact = convert_source_image(source, ImageOptions(fit="contain", dither="none", rotate="0"), out)

            self.assertEqual(len(artifact.frame), FRAME_BYTES)
            self.assertTrue(artifact.converted_bmp.exists())
            self.assertTrue(artifact.preview_png.exists())
            self.assertTrue(artifact.metadata_json.exists())
            metadata = json.loads(artifact.metadata_json.read_text(encoding="utf-8"))
            self.assertEqual(metadata["options"]["fit"], "contain")
            self.assertEqual(metadata["input_mode"], "image")

    def test_load_candidates_from_selected_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            bmp = tmp_path / "candidate.bmp"
            preview = tmp_path / "candidate.preview.png"
            Image.new("RGB", (WIDTH, HEIGHT), (255, 255, 255)).save(bmp)
            Image.new("RGB", (WIDTH, HEIGHT), (255, 255, 255)).save(preview)
            csv_path = tmp_path / "selected.csv"
            with csv_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=["rank", "score", "fit", "dither", "brightness", "contrast", "saturation", "gamma", "bmp", "preview"])
                writer.writeheader()
                writer.writerow(
                    {
                        "rank": "3",
                        "score": "12.3",
                        "fit": "contain",
                        "dither": "nearest",
                        "brightness": "1.0",
                        "contrast": "1.0",
                        "saturation": "1.0",
                        "gamma": "1.0",
                        "bmp": str(bmp),
                        "preview": str(preview),
                    }
                )

            items = load_candidates(tmp_path)

            self.assertEqual(len(items), 1)
            self.assertEqual(items[0].rank, 3)
            self.assertEqual(items[0].dither, "nearest")
            self.assertEqual(len(items[0].short_hash), 12)

    def test_float_list_parsing_and_count(self):
        self.assertEqual(parse_float_list("0.95, 1.0\n1.05"), [0.95, 1.0, 1.05])
        self.assertEqual(estimated_tuning_count(5, "1,2", "1", "1,1.2", "1"), 20)
        with self.assertRaises(ValueError):
            parse_float_list("0")

    def test_gui_preferences_roundtrip_and_recent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gui_config.json"
            config = load_gui_config(path)
            config["last_device"] = "192.168.31.243"
            save_gui_config(config, path)

            loaded = load_gui_config(path)

            self.assertEqual(loaded["last_device"], "192.168.31.243")
            self.assertEqual(remember_recent(["a", "b"], "b"), ["b", "a"])

    def test_generate_tuning_candidates_with_custom_lists(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source.png"
            output = tmp_path / "tuning"
            Image.new("RGB", (64, 64), (120, 160, 220)).save(source)

            selected = generate_tuning_candidates(source, output, "focused", "1.0", "1.0", "1.0", "1.0", limit=1)

            self.assertTrue((selected / "selected.csv").exists())
            self.assertGreaterEqual(len(load_candidates(selected)), 1)


if __name__ == "__main__":
    unittest.main()
