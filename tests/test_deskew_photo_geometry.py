import math
import unittest

from tools.invoice_benchmark.review_deskew_photos import original_polygon


class DeskewPhotoGeometryTests(unittest.TestCase):
    def test_inverse_rotation_matches_the_original_landmark(self):
        width, height, angle = 200, 100, -4
        original_x, original_y = 170, 30
        radians = math.radians(angle)
        dx, dy = original_x - width / 2, original_y - height / 2
        rotated_x = width / 2 + dx * math.cos(radians) + dy * math.sin(radians)
        rotated_y = height / 2 - dx * math.sin(radians) + dy * math.cos(radians)
        box = (rotated_x / width, rotated_y / height, (rotated_x + 12) / width, (rotated_y + 8) / height)
        point = original_polygon(box, width, height, angle)[0]
        self.assertAlmostEqual(point[0], original_x)
        self.assertAlmostEqual(point[1], original_y)

    def test_zero_rotation_preserves_normalized_source_box(self):
        self.assertEqual(original_polygon((.25, .20, .75, .80), 200, 100, 0),
                         [(50, 20), (150, 20), (150, 80), (50, 80)])
