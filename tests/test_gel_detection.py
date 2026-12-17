import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import cv2
import numpy as np

from bandwagon.geometry import GeometryMixin
from bandwagon.imaging import find_gel_quad


def _photo(h=480, w=640, background=205):
    y, x = np.mgrid[:h, :w]
    light = np.clip(background - 22 * ((x - w / 2) / w) ** 2 * 4
                    - 20 * ((y - h / 2) / h) ** 2 * 4, 0, 255).astype(np.uint8)
    return np.repeat(light[:, :, None], 3, axis=2)


def _paint_gel(image, corners, body=(205, 222, 238), bands=((.2, 8), (.5, 8), (.78, 8))):
    """Faint gel body (low contrast) carrying a few very strong bands, like a
    lightly stained gel: a global Otsu threshold follows the bands, not the body."""
    corners = np.asarray(corners, np.float32)
    cv2.fillConvexPoly(image, corners.astype(np.int32), body)
    top, bottom = (corners[0] + corners[1]) / 2, (corners[3] + corners[2]) / 2
    left, right = (corners[0] + corners[3]) / 2, (corners[1] + corners[2]) / 2
    for fraction, thickness in bands:
        a = left + (right - left) * 0 + (bottom - top) * (fraction - .5) * 0
        p1 = corners[0] + (corners[3] - corners[0]) * fraction + (corners[1] - corners[0]) * .12
        p2 = corners[1] + (corners[2] - corners[1]) * fraction - (corners[1] - corners[0]) * .12
        cv2.line(image, tuple(map(int, p1)), tuple(map(int, p2)), (20, 70, 170), thickness)


def _error(quad, expected):
    ordered = GeometryMixin._order_corners(quad)
    return float(np.max(np.linalg.norm(ordered - np.asarray(expected, np.float32), axis=1)))


class GelRegionDetectionTest(unittest.TestCase):
    def test_faint_gel_body_is_kept_when_bands_are_much_stronger(self):
        image = _photo()
        expected = np.array([[170, 90], [470, 100], [460, 400], [160, 390]], np.float32)
        _paint_gel(image, expected)
        quad = find_gel_quad(image)
        self.assertIsNotNone(quad)
        self.assertLess(_error(quad, expected), 30)

    def test_trapezoid_gel_corners_follow_the_slanted_sides(self):
        image = _photo()
        expected = np.array([[230, 80], [400, 80], [490, 410], [140, 410]], np.float32)
        _paint_gel(image, expected, body=(170, 205, 235))
        quad = find_gel_quad(image)
        self.assertIsNotNone(quad)
        self.assertLess(_error(quad, expected), 30)
        ordered = GeometryMixin._order_corners(quad)
        # a bounding rectangle would make both widths equal
        self.assertGreater(np.linalg.norm(ordered[2] - ordered[3]) / np.linalg.norm(ordered[1] - ordered[0]), 1.4)

    def test_gel_filling_most_of_the_photo_is_not_mistaken_for_background(self):
        image = _photo(background=215)
        expected = np.array([[40, 30], [600, 36], [596, 448], [44, 442]], np.float32)
        _paint_gel(image, expected, body=(120, 165, 225))
        quad = find_gel_quad(image)
        self.assertIsNotNone(quad)
        self.assertLess(_error(quad, expected), 35)

    def test_gel_broken_into_two_groups_is_enclosed_as_one(self):
        image = _photo()
        expected = np.array([[170, 40], [470, 44], [466, 440], [166, 436]], np.float32)
        _paint_gel(image, expected, body=(215, 230, 244), bands=((.1, 10), (.2, 10), (.8, 10), (.9, 10)))
        quad = find_gel_quad(image)
        self.assertIsNotNone(quad)
        self.assertLess(_error(quad, expected), 35)

    def test_photo_cropped_to_the_gel_returns_none_for_manual_corners(self):
        image = np.full((300, 420, 3), (205, 222, 238), np.uint8)
        for fraction in (.2, .5, .78):
            y = int(300 * fraction)
            cv2.line(image, (10, y), (410, y), (20, 70, 170), 8)
        self.assertIsNone(find_gel_quad(image))

    def test_plain_background_returns_none(self):
        self.assertIsNone(find_gel_quad(_photo()))


if __name__ == "__main__":
    unittest.main()
