import unittest

import numpy as np
from scipy.integrate import quad

from bandwagon.quantitation import (
    FIT_METHODS, PeakAreaSettings, SourceQuantitation, _peak_shape, integrate_peak,
)


class PeakAreaTest(unittest.TestCase):
    def test_direct_methods_have_distinct_expected_areas(self):
        signal = np.array([0., 1., 4., 1., 0.])
        self.assertEqual(integrate_peak(signal, 0), 6)
        self.assertEqual(integrate_peak(signal + 1, 0, PeakAreaSettings(method='trapezoid')), 10)
        self.assertAlmostEqual(integrate_peak(signal, 0, PeakAreaSettings(method='simpson')), 16/3)
        self.assertAlmostEqual(integrate_peak([0., 2., 4., 1., 0.], 0,
                                              PeakAreaSettings(method='pchip')), 43/6)

    def test_each_fitted_shape_recovers_known_area_inside_band_only(self):
        x = np.arange(41)
        for method in FIT_METHODS:
            with self.subTest(method=method):
                def shape(y):
                    return 20*_peak_shape(method, y, 19.4, 6.5, .28)
                signal = shape(x)
                reference = quad(shape, -.5, 40.5)[0]
                trace = {}
                area = integrate_peak(signal, np.zeros_like(signal),
                                      PeakAreaSettings(method=method), peak=19, trace=trace)
                self.assertAlmostEqual(area, reference, places=5)
                self.assertGreater(trace['fit_r2'], .9999)
                np.testing.assert_allclose(trace['fitted'], signal, atol=1e-6)

    def test_fixed_center_and_quality_gate_do_not_silently_fall_back(self):
        x = np.arange(35)
        signal = _peak_shape('gaussian', x, 18.5, 4.)
        fixed = PeakAreaSettings(method='gaussian', center_shift=0, min_r2=.99)
        self.assertTrue(np.isnan(integrate_peak(signal, 0, fixed, peak=16)))
        free = PeakAreaSettings(method='gaussian', center_shift=3, min_r2=.99)
        self.assertTrue(np.isfinite(integrate_peak(signal, 0, free, peak=16)))
        self.assertTrue(np.isnan(integrate_peak(signal[:3], 0, free, peak=1)))

    def test_pseudo_voigt_can_use_a_fixed_height_fraction_and_robust_scale(self):
        x = np.arange(61)
        signal = 15*_peak_shape('pseudo_voigt', x, 30, 7., .7)
        fixed = PeakAreaSettings(method='pseudo_voigt', mix_percent=70, min_r2=.99,
                                 loss='soft_l1', robust_percent=14)
        trace = {}
        self.assertTrue(np.isfinite(integrate_peak(signal, 0, fixed, peak=30, trace=trace)))
        np.testing.assert_allclose(trace['fitted'], signal, atol=1e-5)
        wrong = PeakAreaSettings(method='pseudo_voigt', mix_percent=0, min_r2=.9999)
        self.assertTrue(np.isnan(integrate_peak(signal, 0, wrong, peak=30)))

    def test_source_integration_preserves_raw_pixels_including_fit_failure(self):
        gray = np.tile(np.array([245, 195, 165, 220, 215], dtype=np.uint8)[:, None], (1, 6))
        source = SourceQuantitation(gray, [])
        for method in ('sum', 'trapezoid', 'simpson', 'pchip', *FIT_METHODS):
            with self.subTest(method=method):
                settings = PeakAreaSettings(method=method, min_width=20)
                area, raw = source.measure(1, 4, 0, 4, raw=True, integration=settings, peak=2)
                self.assertEqual(raw, gray[:, 1:5].sum())
                self.assertEqual(np.isnan(area), method in FIT_METHODS)
