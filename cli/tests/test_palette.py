import unittest

from epaperctl.palette import EpaperPalette, delta_e, srgb_to_lab


class PaletteTests(unittest.TestCase):
    def test_nearest_color_uses_expected_indices(self):
        palette = EpaperPalette()
        self.assertEqual(palette.nearest((250, 0, 0)).index, 0x4)
        self.assertEqual(palette.nearest((255, 255, 240)).index, 0x1)

    def test_delta_e_zero_for_same_color(self):
        lab = srgb_to_lab((255, 128, 0))
        self.assertAlmostEqual(delta_e(lab, lab), 0.0)


if __name__ == "__main__":
    unittest.main()

