import unittest
import numpy as np
from bandwagon.lane_geometry import fit_lane_widths_2d, signal_lane_spans, valid_lane_spans
from bandwagon.imaging import lane_boundary_signal


class MarkerWidthTest(unittest.TestCase):
    def test_bubble_rims_do_not_gain_lane_support_at_high_sensitivity(self):
        import cv2
        from bandwagon.imaging import suppress_lane_bubbles
        for scale in (1, 5):
            image = np.full((240, 320), 220, np.uint8)
            image[110:118, 115:145] = 50
            cv2.circle(image, (130, 114), 22, 140, 2)
            cv2.circle(image, (205, 70), 20, 185, 2)
            cv2.circle(image, (55, 190), 15, 125, -1)
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
            original = image.copy()
            cleaned = suppress_lane_bubbles(image, 4)
            np.testing.assert_array_equal(image, original)
            self.assertEqual(cleaned[114*scale, 130*scale], 50)
            self.assertEqual(cleaned[190*scale, 55*scale], 125)
            self.assertGreater(cleaned[92*scale, 130*scale], 200)
            for sensitivity in (10, 50, 100):
                region = slice(180*scale, 230*scale)
                before = lane_boundary_signal(image, 4, sensitivity=sensitivity)
                after = lane_boundary_signal(cleaned, 4, sensitivity=sensitivity)
                self.assertLess(after[region].max(), before[region].max() * .2)

    def test_marker_grid_tracks_occupied_region_without_filling_empty_margin(self):
        from bandwagon.lane_geometry import marker_grid_spans
        gray = np.full((120, 480), 225, dtype=np.uint8)
        centres = np.arange(8) * 47 + 22
        for x in centres:
            gray[40:50, x-15:x+16] = 20
        signal = lane_boundary_signal(gray, 8)
        initial = [(i*60, i*60+59) for i in range(8)]
        spans = marker_grid_spans(gray, signal, initial, {0: (5, 39)}, 0)
        self.assertTrue(valid_lane_spans(spans, 480, count=8))
        self.assertEqual(spans[0], (5, 39))
        np.testing.assert_allclose(np.mean(spans, axis=1), centres, atol=5)

    def test_marker_grid_preserves_multiple_markers_and_rejects_invalid_ranges(self):
        from bandwagon.lane_geometry import marker_grid_spans
        gray = np.full((100, 240), 220, dtype=np.uint8)
        for x in range(30, 240, 60):
            gray[25:35, x-12:x+12] = 10
        signal = lane_boundary_signal(gray, 4)
        initial = [(10, 50), (70, 110), (130, 170), (190, 230)]
        markers = {1: (68, 112), 3: (185, 229)}
        spans = marker_grid_spans(gray, signal, initial, markers, 1)
        self.assertTrue(valid_lane_spans(spans, 240, count=4))
        for i, bounds in markers.items():
            self.assertEqual(spans[i], bounds)
        self.assertIsNone(marker_grid_spans(gray, signal, initial, {0: (-1, 30)}, 0))

    def test_marker_width_is_used_without_left_background_or_overlap(self):
        signal = np.zeros(400)
        for left, right in ((30, 60), (120, 175), (235, 260), (320, 380)):
            signal[left:right] = 1
        parts = [(0, 99), (100, 199), (200, 299), (300, 399)]
        spans = signal_lane_spans(signal, parts, 0)
        self.assertTrue(valid_lane_spans(spans, 400, count=4))
        self.assertGreater(spans[0][0], 20)
        self.assertLess(spans[-1][1], 399)
        self.assertGreater(spans[1][1]-spans[1][0], spans[0][1]-spans[0][0])
        self.assertLessEqual(max(b-a+1 for a,b in spans), 40)
        self.assertLessEqual(spans[0][1]-spans[0][0]+1, 34)
        self.assertLessEqual(spans[0][0], 30)
        self.assertGreaterEqual(spans[0][1], 59)

    def test_marker_can_be_in_middle_or_right(self):
        signal = np.zeros(300)
        signal[20:80] = 1; signal[135:165] = 1; signal[235:265] = 1
        parts = [(0, 99), (100, 199), (200, 299)]
        for marker in (1, 2):
            spans = signal_lane_spans(signal, parts, marker)
            self.assertEqual(spans[marker][1]-spans[marker][0]+1, 32)
            self.assertEqual(spans[0][1]-spans[0][0]+1, 40)

    def test_dark_image_border_does_not_replace_marker_signal(self):
        signal = np.zeros(200)
        signal[:8] = 1.5
        signal[30:60] = 1
        signal[130:160] = .7
        spans = signal_lane_spans(signal, [(0, 99), (100, 199)], 0)
        self.assertGreater(spans[0][0], 20)
        self.assertLess(spans[0][1], 70)
        self.assertEqual({b-a+1 for a, b in spans}, {32})

    def test_flat_evidence_is_not_mistaken_for_full_width_band(self):
        parts = [(0, 49), (50, 99)]
        self.assertEqual(signal_lane_spans(np.ones(100), parts, 0), parts)
        self.assertIsNone(signal_lane_spans(np.full(100, np.nan), parts, 0))

    def test_real_signal_pipeline_excludes_background_margin(self):
        image = np.full((240, 320), 220, dtype=np.uint8)
        for x, width in ((25, 35), (105, 45), (185, 30), (265, 40)):
            for y in (30, 65, 110, 150, 190):
                image[y:y+6, x:x+width] = 40
        signal = lane_boundary_signal(image, 4)
        spans = signal_lane_spans(signal, [(0, 79), (80, 159), (160, 239), (240, 319)], 0)
        self.assertGreater(spans[0][0], 15)
        self.assertLess(spans[-1][1], 319)
        self.assertTrue(valid_lane_spans(spans, 320, count=4))
        self.assertGreater(len({b-a+1 for a, b in spans}), 1)
        self.assertTrue(25 <= spans[0][1]-spans[0][0]+1 <= 45)

    def test_missing_lane_keeps_count_and_common_width(self):
        signal = np.zeros(300); signal[30:60] = 1; signal[230:260] = .3
        spans = signal_lane_spans(signal, [(0, 99), (100, 199), (200, 299)], 0)
        self.assertEqual(len(spans), 3)
        self.assertEqual({b-a+1 for a, b in spans}, {32})
        self.assertTrue(valid_lane_spans(spans, 300))

    def test_one_narrow_partition_does_not_shrink_all_lanes(self):
        signal = np.zeros(240)
        signal[20:60] = 1; signal[110:150] = 1
        spans = signal_lane_spans(signal, [(0,99),(100,199),(200,239)], 0)
        self.assertEqual([b-a+1 for a,b in spans], [43,43,40])
        self.assertTrue(valid_lane_spans(spans, 240))

    def test_narrow_sample_band_does_not_shrink_lane_below_marker_prior(self):
        signal = np.zeros(300)
        signal[30:70] = 1
        signal[140:150] = 1
        signal[220:280] = 1
        spans = signal_lane_spans(signal, [(0, 99), (100, 199), (200, 299)], 0)
        widths = [b-a+1 for a, b in spans]
        self.assertEqual(widths[:2], [43, 43])
        self.assertGreater(widths[2], 43)
        self.assertLessEqual(widths[2], round(43 * 1.25))
        self.assertTrue(valid_lane_spans(spans, 300))

    def test_2d_width_measures_overloaded_normal_and_empty_lanes(self):
        gray = np.full((200, 240), 220, dtype=np.uint8)
        for y in (40, 90, 140):
            gray[y:y + 6, 28:52] = 40      # normal: 24px
            gray[y:y + 6, 102:138] = 40    # overloaded: 36px
        parts = [(0, 79), (80, 159), (160, 239)]
        spans = fit_lane_widths_2d(gray, parts)
        self.assertTrue(valid_lane_spans(spans, 240, count=3))
        widths = [b - a + 1 for a, b in spans]
        self.assertGreater(widths[1], widths[0])
        self.assertGreaterEqual(widths[2], int(widths[0] * .75))
        self.assertLess(widths[2], 60)

    def test_2d_width_handles_single_thin_band_without_all_row_dilution(self):
        gray = np.full((400, 160), 220, dtype=np.uint8)
        for y in (60, 130, 210, 280, 340):
            gray[y:y + 6, 25:55] = 40
        gray[197:203, 105:135] = 150       # single 6px faint band (1.5% of rows)
        parts = [(0, 79), (80, 159)]
        spans = fit_lane_widths_2d(gray, parts)
        self.assertTrue(valid_lane_spans(spans, 160, count=2))
        widths = [b - a + 1 for a, b in spans]
        self.assertGreaterEqual(widths[1], 24)
        self.assertLessEqual(widths[1], 40)
        self.assertLessEqual(spans[1][0], 108)
        self.assertGreaterEqual(spans[1][1], 132)

    def test_2d_width_ignores_dark_image_border_wall(self):
        gray = np.full((300, 240), 220, dtype=np.uint8)
        gray[:, :6] = 20
        gray[:, 234:] = 20
        for y in (60, 140, 220):
            gray[y:y + 6, 28:58] = 110
            gray[y:y + 6, 108:138] = 110
            gray[y:y + 6, 188:218] = 110
        parts = [(0, 79), (80, 159), (160, 239)]
        spans = fit_lane_widths_2d(gray, parts)
        self.assertTrue(valid_lane_spans(spans, 240, count=3))
        self.assertGreaterEqual(spans[0][0], 15)
        self.assertLessEqual(spans[2][1], 228)

    def test_2d_width_respects_yrange_and_flat_image(self):
        gray = np.full((220, 160), 220, dtype=np.uint8)
        gray[10:40, 10:70] = 20
        gray[10:40, 90:150] = 20
        for y in (80, 130, 170):
            gray[y:y + 6, 28:52] = 40
            gray[y:y + 6, 108:132] = 40
        parts = [(0, 79), (80, 159)]
        spans = fit_lane_widths_2d(gray, parts, yrange=(60, 200))
        self.assertTrue(valid_lane_spans(spans, 160, count=2))
        self.assertTrue(all(w <= 34 for w in (b - a + 1 for a, b in spans)))

        flat = np.full((120, 160), 200, dtype=np.uint8)
        self.assertEqual(fit_lane_widths_2d(flat, parts), parts)
        self.assertIsNone(fit_lane_widths_2d(np.zeros(160), parts))
        bad = flat.astype(float); bad[0, 0] = np.nan
        self.assertIsNone(fit_lane_widths_2d(bad, parts))

    def test_2d_width_prevents_faint_narrow_sliver_collapse(self):
        gray = np.full((200, 300), 220, dtype=np.uint8)
        for y in (40, 90, 140):
            gray[y:y + 6, 30:70] = 30
            gray[y:y + 6, 230:270] = 30
        gray[90:96, 144:156] = 195        # faint narrow 12px core
        parts = [(0, 99), (100, 199), (200, 299)]
        spans = fit_lane_widths_2d(gray, parts)
        self.assertTrue(valid_lane_spans(spans, 300, count=3))
        widths = [b - a + 1 for a, b in spans]
        self.assertGreaterEqual(widths[1], int(widths[0] * .70))

    @staticmethod
    def _synthetic_gel(n, pitch, bw, left_margin, right_margin, strengths, seed=7):
        rng = np.random.default_rng(seed)
        W = int(round(left_margin + right_margin + n * pitch))
        gray = np.clip(210 + rng.normal(0, 2.5, (300, W)), 0, 255).astype(np.float32)
        gt = []
        for i in range(n):
            c = left_margin + (i + .5) * pitch
            a = int(round(c - bw / 2)); b = int(round(c + bw / 2)) - 1
            gt.append((a, b))
            if strengths[i] > 0:
                for y in (50, 120, 190, 240):
                    gray[y:y + 8, max(0, a):min(W, b + 1)] -= strengths[i]
        return np.clip(gray, 0, 255).astype(np.uint8), gt

    @staticmethod
    def _mean_iou_and_max_err(pred, gt):
        ious = []
        errs = []
        for p, g in zip(pred, gt):
            inter = max(0, min(p[1], g[1]) - max(p[0], g[0]) + 1)
            union = max(p[1], g[1]) - min(p[0], g[0]) + 1
            ious.append(inter / union if union > 0 else 0.0)
            errs.append(abs((p[0] + p[1]) / 2 - (g[0] + g[1]) / 2))
        return float(np.mean(ious)), float(np.max(errs))

    def test_comb_detection_survives_missing_middle_lanes(self):
        from bandwagon.lanes import LanesMixin
        gray, gt = self._synthetic_gel(
            15, 50, 28, 0, 0,
            [90, 120, 80, 0, 0, 0, 0, 0, 70, 80, 90, 70, 80, 90, 85],
        )
        sm = lane_boundary_signal(gray, 15, sensitivity=50)
        parts = LanesMixin._split_lanes_by_count(sm, 15, gray.shape[1])
        pred = signal_lane_spans(sm, parts, independent=True, gray=gray, sensitivity=50, refine_comb=True)
        self.assertTrue(valid_lane_spans(pred, gray.shape[1], count=15))
        mean_iou, max_err = self._mean_iou_and_max_err(pred, gt)
        self.assertGreaterEqual(mean_iou, .78)
        self.assertLessEqual(max_err, 10.0)

    def test_comb_detection_survives_blank_or_faint_end_lanes(self):
        from bandwagon.lanes import LanesMixin
        for strengths in (
            [90, 110, 80, 75, 85, 80, 70, 85, 90, 75, 80, 70, 0, 0, 0],
            [0, 110, 80, 75, 85, 80, 70, 85, 90, 75, 80, 70, 85, 80, 0],
        ):
            with self.subTest(strengths=(strengths[0], strengths[-1])):
                gray, gt = self._synthetic_gel(15, 50, 28, 0, 0, strengths)
                sm = lane_boundary_signal(gray, 15, sensitivity=50)
                parts = LanesMixin._split_lanes_by_count(sm, 15, gray.shape[1])
                pred = signal_lane_spans(sm, parts, independent=True, gray=gray, sensitivity=50, refine_comb=True)
                self.assertTrue(valid_lane_spans(pred, gray.shape[1], count=15))
                mean_iou, max_err = self._mean_iou_and_max_err(pred, gt)
                self.assertGreaterEqual(mean_iou, .78)
                self.assertLessEqual(max_err, 10.0)

    def test_comb_detection_handles_outer_margins_and_specular_glare(self):
        from bandwagon.lanes import LanesMixin
        gray, gt = self._synthetic_gel(
            15, 50, 28, 95, 95,
            [90, 110, 80, 0, 0, 0, 0, 85, 90, 75, 80, 70, 85, 80, 85],
        )
        # Bright specular glare patches in empty outer margins must not inflate background.
        gray[40:120, 15:65] = 255
        gray[160:240, -65:-15] = 255
        sm = lane_boundary_signal(gray, 15, sensitivity=50)
        parts = LanesMixin._split_lanes_by_count(sm, 15, gray.shape[1])
        pred = signal_lane_spans(sm, parts, independent=True, gray=gray, sensitivity=50, refine_comb=True)
        self.assertTrue(valid_lane_spans(pred, gray.shape[1], count=15))
        mean_iou, max_err = self._mean_iou_and_max_err(pred, gt)
        self.assertGreaterEqual(mean_iou, .78)
        self.assertLessEqual(max_err, 10.0)

    def test_weak_lane_center_damping_prevents_noise_speck_jitter(self):
        gray = np.full((200, 300), 220, dtype=np.uint8)
        for y in (40, 90, 140):
            gray[y:y + 8, 30:70] = 40
            gray[y:y + 8, 230:270] = 40
        # Tiny faint off-center speck inside an otherwise blank middle partition.
        gray[95:100, 112:120] = 200
        parts = [(0, 99), (100, 199), (200, 299)]
        spans = fit_lane_widths_2d(gray, parts)
        self.assertTrue(valid_lane_spans(spans, 300, count=3))
        mid_center = (spans[1][0] + spans[1][1]) / 2
        self.assertLessEqual(abs(mid_center - 149.5), 12.0)
