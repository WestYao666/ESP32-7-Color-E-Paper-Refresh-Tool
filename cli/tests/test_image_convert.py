import tempfile
import unittest
from pathlib import Path

from PIL import Image

from epaperctl.constants import FRAME_BYTES, HEIGHT, WIDTH
from epaperctl.image_convert import convert_image, default_output_paths, save_preview


class ImageConvertTests(unittest.TestCase):
    def test_convert_contain_outputs_expected_size_and_frame(self):
        image = Image.new("RGB", (100, 200), (255, 0, 0))
        result = convert_image(image, fit="contain", dither="none", rotate="0")
        self.assertEqual(result.converted.size, (WIDTH, HEIGHT))
        self.assertEqual(len(result.frame), FRAME_BYTES)

    def test_outputs_bmp_and_preview(self):
        image = Image.new("RGB", (WIDTH, HEIGHT), (0, 255, 0))
        result = convert_image(image, fit="stretch", dither="none", rotate="0")
        with tempfile.TemporaryDirectory() as tmp:
            bmp, preview = default_output_paths(Path(tmp) / "x.jpg", Path(tmp), "stretch", "none")
            result.converted.save(bmp)
            save_preview(result.resized, result.converted, preview)
            self.assertTrue(bmp.exists())
            self.assertTrue(preview.exists())


if __name__ == "__main__":
    unittest.main()

