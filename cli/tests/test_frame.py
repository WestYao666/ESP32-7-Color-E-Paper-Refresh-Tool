import unittest

from epaperctl.constants import HEIGHT, WIDTH
from epaperctl.frame import pack_indices


class FrameTests(unittest.TestCase):
    def test_pack_indices_two_pixels_per_byte(self):
        indices = [0, 1] * (WIDTH * HEIGHT // 2)
        frame = pack_indices(indices)
        self.assertEqual(len(frame), 192000)
        self.assertEqual(frame[0], 0x01)


if __name__ == "__main__":
    unittest.main()

